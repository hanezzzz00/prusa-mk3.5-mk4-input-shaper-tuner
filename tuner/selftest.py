"""Automatický průchod průvodcem v simulaci (TUNER_SELFTEST=1). Ukládá snímky obrazovky."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox


def run_selftest(w):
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
        print("SELFTEST OK", st.project_json)
        QApplication.exit(0)

    QTimer.singleShot(300, s_intro)
