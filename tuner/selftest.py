"""Automatický průchod průvodcem v simulaci (TUNER_SELFTEST=1). Ukládá snímky obrazovky."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QWizard


def _utf8_stdout() -> None:
    import sys

    for stream in (sys.stdout, sys.stderr):  # exe na Windows má cp1250, výpis obsahuje ² a ≤
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def run_selftest(w):
    _utf8_stdout()
    out = Path(os.environ.get("TUNER_SELFTEST_OUT", "selftest_out"))
    out.mkdir(parents=True, exist_ok=True)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
    st = w.st
    log = []

    def shot(name):
        QApplication.processEvents()
        w.grab().save(str(out / f"{name}.png"))
        log.append(name)

    def wait_until(cond, then, timeout=240.0):
        import time

        t0 = time.time()

        def poll():
            if cond():
                then()
            elif time.time() - t0 > timeout:
                print("SELFTEST TIMEOUT", log)
                QApplication.exit(2)
            else:
                QTimer.singleShot(100, poll)

        poll()

    def nxt():
        w.next()

    def s_intro():
        shot("01_uvod")
        nxt()
        page = w.currentPage()
        i = page.combo.findData("__SIM_MK4__" if os.environ.get("TUNER_SELFTEST_SIM") == "mk4" else "__SIM__")
        page.combo.setCurrentIndex(i)
        page.connect_printer()
        wait_until(lambda: st.connected, s_connected)

    def s_connected():
        shot("02_pripojeni")
        nxt()
        page = w.currentPage()
        page.outdir.setText(str(out / "mereni"))
        for b in page.modes.buttons():
            if b.property("key") == os.environ.get("TUNER_SELFTEST_MODE", "standard"):
                b.setChecked(True)
        for b in page.pos.buttons():
            if b.property("key") == os.environ.get("TUNER_SELFTEST_POSITIONS", "kriz"):
                b.setChecked(True)
        if os.environ.get("TUNER_SELFTEST_NOTE"):
            page.note.setCurrentText(os.environ["TUNER_SELFTEST_NOTE"])
        cap = os.environ.get("TUNER_SELFTEST_CAP")  # "printer" / "profile": volba při nižším stropu M201
        if cap:
            if not page.capbox.isVisible():
                print("SELFTEST FAIL: volba stropu M201 se neukázala")
                QApplication.exit(4)
                return
            (page.cap_profile if cap == "profile" else page.cap_printer).setChecked(True)
        print(f"NASTAVENI: profil {page.crit.currentText()} | akcelerace {page.acc.value():.0f}")
        shot("03_nastaveni")
        nxt()
        measure_next()

    def measure_next():
        page = w.currentPage()
        if page.b_reconnect.isVisible():
            print("SELFTEST: reconnect failed")
            QApplication.exit(3)
            return
        if st.printer is None:  # probíhá znovupřipojení po pádu
            wait_until(lambda: st.printer is not None and not page.busy, measure_next)
            return
        todo = [t for t in st.tests if not st.test_done(t)]
        if not todo:
            shot("05_mereni_hotovo")
            nxt()
            wait_until(lambda: w.currentPage().ready, s_results)
            return
        if ("Znovu připojeno" in page.msg.text() or "Reconnected" in page.msg.text()):
            shot("04b_znovu_pripojeno")
        page.list.setCurrentRow(st.tests.index(todo[0]))
        page.check()
        wait_until(lambda: not page.busy, lambda: run_measure(page, todo[0]))

    def run_measure(page, t):
        if ("Znovu připojeno" in page.msg.text() or "Reconnected" in page.msg.text()):
            shot("04b_znovu_pripojeno")
        page.measure()
        if len(st.done) == 0:
            QTimer.singleShot(150, lambda: shot("04_mereni_bezi"))
        wait_until(lambda: not page.busy, measure_next)

    def s_results():
        shot("06_vysledky")
        page = w.currentPage()
        page.vbtn["jemny"].setChecked(True)
        wait_until(lambda: page.ready, s_results_pref)

    def s_results_pref():
        page = w.currentPage()
        print("PREFERENCE jemny:", ", ".join(f"{ax} {sh.label()}" for ax, sh in page.sset.recommended.shapers.items()),
              "| alternativ:", len(page.sset.alternatives), "| referencí:", len(page.sset.references))
        shot("06b_vysledky_jemny")
        page.tabs.setCurrentIndex(1)
        shot("06c_osa_x")
        page.tabs.setCurrentIndex(0)
        from .app import TowerDialog

        dlg = TowerDialog(st, w)
        dlg.show()
        QApplication.processEvents()
        dlg.grab().save(str(out / "06d_vez.png"))
        print("VEZ pásma:", dlg.table.rowCount(), "| druhá osa:", dlg.fixed.text())
        dlg.close()
        page.vbtn["vyvazeny"].setChecked(True)
        wait_until(lambda: page.ready, s_apply)

    def s_apply():
        nxt()
        page = w.currentPage()
        shot("07_pouzit")
        page.send(save=False)
        wait_until(lambda: any(k in page.pstatus.text() for k in ("Odesláno", "Chyba", "Sent", "Error")), s_pdf)

    def s_pdf():
        page = w.currentPage()
        print("PRINTER:", page.pstatus.text())
        page.make_pdf()
        wait_until(lambda: any(k in page.rstatus.text() for k in ("uložen", "Chyba", "saved", "Error")), s_end)

    def s_end():
        page = w.currentPage()
        shot("08_hotovo")
        print("PDF:", page.rstatus.text())
        for r in st.results:
            print(f"{r.axis}: {r.recommended.best.shaper.label()} {r.recommended.best.shaper.gcode(r.axis)}")
        mlog = w.page(3).log.toPlainText()
        print("RECONNECTS:", mlog.count("znovu připojeno") + mlog.count("reconnected"), "| CLIP RERUNS:",
              mlog.count("slabším buzením") + mlog.count("weaker excitation"))
        print(f"ACCEL: {st.print_accel:.0f} | M201: {st.machine_accel} | KRITERIA: {st.criteria.name if st.criteria else '-'}")
        exp = os.environ.get("TUNER_SELFTEST_EXPECT_ACCEL")
        if exp and abs(st.print_accel - float(exp)) > 0.5:
            print(f"SELFTEST FAIL: akcelerace {st.print_accel:.0f}, čekáno {exp}")
            QApplication.exit(4)
            return
        if st.m503 and not (st.session_dir / "tiskarna_M503.txt").exists():
            print("SELFTEST FAIL: chybí tiskarna_M503.txt")
            QApplication.exit(4)
            return
        print("SELFTEST OK", st.project_json)
        QApplication.exit(0)

    QTimer.singleShot(300, s_intro)


def run_langswitch():
    """Přepne jazyk na úvodní stránce tam a zpátky stejně jako uživatel (výběrem v rozbalovacím seznamu)."""
    _utf8_stdout()
    from PySide6.QtCore import QSettings

    from . import app, i18n

    settings = QSettings("InputShaperTuner", "tuner")
    saved = settings.value("lang", None)
    start = i18n.LANG
    other = "en" if start == "cs" else "cs"
    expect = {"cs": "Další  ›", "en": "Next  ›"}
    steps = [other, start]
    seen = []

    def check_and_next(prev):
        try:
            _check(prev)
        except Exception as e:  # noqa: BLE001
            print("LANGSWITCH FAIL:", repr(e))
            finish(3)

    def _check(prev):
        w = app.WINDOWS[-1]
        if w is prev or len(app.WINDOWS) != 1:
            print("LANGSWITCH FAIL: okno se nevyměnilo")
            return finish(3)
        lang = steps[len(seen)]
        btn = w.button(QWizard.NextButton).text()
        if i18n.LANG != lang or btn != expect[lang]:
            print(f"LANGSWITCH FAIL: jazyk {i18n.LANG}, tlačítko {btn!r}")
            return finish(3)
        w.grab().save(str(out / f"langswitch_{len(seen) + 1}_{lang}.png"))
        seen.append(lang)
        if len(seen) == len(steps):
            print("LANGSWITCH OK", " -> ".join([start, *seen]))
            return finish(0)
        QTimer.singleShot(300, lambda: switch(steps[len(seen)]))

    def switch(lang):
        w = app.WINDOWS[-1]
        page = w.currentPage()
        page.lang.setCurrentIndex(page.lang.findData(lang))
        QTimer.singleShot(500, lambda: check_and_next(w))

    def finish(code):
        if saved is None:
            settings.remove("lang")
        else:
            settings.setValue("lang", saved)
        QApplication.exit(code)

    out = Path(os.environ.get("TUNER_SELFTEST_OUT", "selftest_out"))
    out.mkdir(parents=True, exist_ok=True)
    QTimer.singleShot(500, lambda: switch(other))
