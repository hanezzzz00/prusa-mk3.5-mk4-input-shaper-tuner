"""Desktopová aplikace: průvodce měřením a laděním input shaperu pro Prusa MK3.5.

Spuštění: python -m tuner.app   (nebo InputShaperTuner.exe)
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QHeaderView, QApplication, QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QSizePolicy, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QWizard,
                               QWizardPage)

import matplotlib

matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from . import __version__  # noqa: E402
from . import criteria as C  # noqa: E402
from . import shapers as S  # noqa: E402
from .i18n import tr  # noqa: E402
from .firmware import FwProfile, check_clipping, profile  # noqa: E402
from .printer import (Aborted, ConnectionLost, Link, Printer, PrinterError, SerialTransport,  # noqa: E402
                      ShaperBackup, SimulatedTransport, list_ports)
from .session import new_session_dir, raw_name, save_raw, write_project  # noqa: E402
from .tests_matrix import POSITION_SETS, Position, TestDef, modes_for, plan, positions, safe_position  # noqa: E402

APP_NAME = "Prusa MK3.5/MK4 Input Shaper Tuner"
SIM_KEY = "__SIM__"
SIM_MK4_KEY = "__SIM_MK4__"
MODEL_NAMES = {"mk35": "MK3.5", "mk4": "MK4 / MK4S / MK3.9"}
CONN_LOST = "\x00CONN:"
EVENT = "\x00EV:"
SERIES = ["#0f766e", "#f97316", "#2563eb", "#a855f7", "#e11d48", "#65a30d", "#0891b2", "#ca8a04", "#64748b"]
DATA_LINE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s+\d+(?:\.\d+)?\s+[\d.]+\s+[-\d.eE+]+\s+[-\d.eE+]+\s+[-\d.eE+]+\s+([-\d.eE+]+)\s")
DEFAULT_ACCEL_MM = 2500.0  # buzení M958 (stejné jako výchozí M959)

OK = "#15803d"
BAD = "#b91c1c"
WARN = "#b45309"

STYLE = """
QWidget { font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 10pt; color: #1f2937; }
QWizard, QWizardPage, QScrollArea > QWidget > QWidget { background: #f5f7fa; }
QLabel { background: transparent; }
QGroupBox { background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; margin-top: 14px; padding: 12px 10px 10px 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; color: #0f766e; font-weight: 600; }
QPushButton { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px; padding: 6px 14px; }
QPushButton:hover { border-color: #0f766e; background: #f0fdfa; }
QPushButton:pressed { background: #ccfbf1; }
QPushButton:disabled { color: #94a3b8; background: #f1f5f9; border-color: #e2e8f0; }
QPushButton[primary="true"] { background: #0f766e; color: white; border: 1px solid #0f766e; font-weight: 600; }
QPushButton[primary="true"]:hover { background: #115e59; }
QPushButton[primary="true"]:disabled { background: #99c7c2; border-color: #99c7c2; color: #f1f5f9; }
QPushButton[danger="true"] { background: #b91c1c; color: white; border: 1px solid #991b1b; font-weight: 700; }
QPushButton[danger="true"]:disabled { background: #e5b4b4; border-color: #e5b4b4; }
QComboBox, QLineEdit { background: white; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px 6px; }
QComboBox:focus, QLineEdit:focus { border-color: #0f766e; }
QDoubleSpinBox { padding: 3px 4px; min-height: 22px; }
QListWidget { background: white; border: 1px solid #e2e8f0; border-radius: 10px; padding: 4px; }
QListWidget::item { padding: 8px 6px; border-radius: 6px; }
QListWidget::item:selected { background: #ccfbf1; color: #134e4a; }
QPlainTextEdit { background: #0f172a; color: #cbd5e1; border-radius: 8px; padding: 4px; }
QTabWidget::pane { border: 1px solid #e2e8f0; border-radius: 8px; background: white; }
QTabBar::tab { padding: 6px 16px; border: 1px solid #e2e8f0; border-bottom: none; border-top-left-radius: 6px;
               border-top-right-radius: 6px; background: #eef2f7; margin-right: 2px; }
QTabBar::tab:selected { background: white; color: #0f766e; font-weight: 600; }
QTableWidget { background: white; gridline-color: #eef2f7; border: 1px solid #e2e8f0; border-radius: 8px; }
QHeaderView::section { background: #f1f5f9; border: none; border-bottom: 1px solid #e2e8f0; padding: 5px; font-weight: 600; }
QRadioButton { spacing: 8px; padding: 2px 0; }
QFrame#card { background: white; border: 1px solid #e2e8f0; border-radius: 12px; }
QFrame#reccard { background: #f0fdfa; border: 1px solid #99f6e4; border-radius: 12px; }
QWidget#side { background: #0f1b2d; }
QWidget#side QLabel { color: #cbd5e1; }
"""


def resource_dir() -> Path:
    """Složka s přibalenými daty (PyInstaller: sys._MEIPASS)."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parent.parent


def icon_path() -> Path:
    for p in (resource_dir() / "tuner" / "assets" / "icon.png", Path(__file__).resolve().parent / "assets" / "icon.png"):
        if p.exists():
            return p
    return Path()


def sim_raw_files() -> dict[str, Path]:
    for d in (resource_dir() / "sim_data", resource_dir().parent / "podklady" / "data" / "raw",
              Path("/mnt/project-files/podklady/data/raw")):
        files = {str(i): d / f"test_{i}.txt" for i in range(1, 8)}
        if all(p.exists() for p in files.values()):
            return files
    return {}


def sweep_seconds(f0: float, f1: float, step: float, cycles: int = 50) -> float:
    """Odhad doby jednoho rozmítání M958 (buzení + měření + režie na bod)."""
    n = int(round((f1 - f0) / step)) + 1
    return sum(cycles * 1.25 / (f0 + k * step) + 0.5 for k in range(n)) + 6.0


def fmt_minutes(sec: float) -> str:
    m = sec / 60
    return f"{m:.0f} min" if m < 90 else f"{m / 60:.1f} h".replace(".", ",")


# ---------------------------------------------------------------------------
# Pomocné třídy
# ---------------------------------------------------------------------------
class Worker(QObject):
    line = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs

    def run(self):
        try:
            res = self.fn(*self.args, **self.kwargs)
            self.done.emit(res)
        except Aborted:
            self.failed.emit("Přerušeno.")
        except ConnectionLost as e:
            self.failed.emit(CONN_LOST + str(e))
        except PrinterError as e:
            self.failed.emit(str(e))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self.failed.emit(f"{type(e).__name__}: {e}")


class Bridge(QObject):
    """Žije v hlavním vlákně: signály workeru sem přicházejí frontou a volají callbacky bezpečně pro GUI."""

    def __init__(self, on_done, on_fail, on_line):
        super().__init__()
        self.cb_done, self.cb_fail, self.cb_line = on_done, on_fail, on_line

    @Slot(object)
    def done(self, r):
        if self.cb_done:
            self.cb_done(r)

    @Slot(str)
    def failed(self, m):
        if self.cb_fail:
            self.cb_fail(m)

    @Slot(str)
    def line(self, ln):
        if self.cb_line:
            self.cb_line(ln)


def run_async(owner, fn, *args, on_done=None, on_fail=None, on_line=None, **kwargs):
    """Spustí fn ve vlákně. Callbacky běží v hlavním vlákně."""
    th = QThread()
    w = Worker(fn, *args, **kwargs)
    w.moveToThread(th)
    br = Bridge(on_done, on_fail, on_line)
    th.started.connect(w.run)
    w.done.connect(br.done, Qt.QueuedConnection)
    w.failed.connect(br.failed, Qt.QueuedConnection)
    w.line.connect(br.line, Qt.QueuedConnection)
    w.done.connect(th.quit)
    w.failed.connect(th.quit)
    jobs = owner.__dict__.setdefault("_jobs", [])
    item = (th, w, br)
    jobs.append(item)
    _ALL_THREADS.append(th)

    def cleanup():
        # finished přichází ještě z běžícího vlákna: QThread se nesmí uvolnit, dokud opravdu neskončí,
        # jinak Qt aplikaci tvrdě ukončí („QThread: Destroyed while thread is still running“).
        th.wait(5000)
        if item in jobs:
            jobs.remove(item)
        if th in _ALL_THREADS:
            _ALL_THREADS.remove(th)

    th.finished.connect(lambda: QTimer.singleShot(50, cleanup))
    th.start()
    return w


_ALL_THREADS: list = []


def wait_for_threads(timeout_ms: int = 15000):
    """Při zavření aplikace počká, než doběhnou vlákna (měření se mezitím přeruší zavřením portu)."""
    for th in list(_ALL_THREADS):
        th.quit()
        th.wait(timeout_ms)


class LiveCanvas(FigureCanvasQTAgg):
    """Živý graf: jedna čára na polohu."""

    def __init__(self):
        self.fig = Figure(figsize=(6, 3), dpi=100, tight_layout=True)
        self.fig.patch.set_facecolor("white")
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.reset("")

    def reset(self, title: str):
        ax = self.ax
        ax.clear()
        ax.set_title(tr(title), loc="left", fontsize=10, color="#1f2937")
        ax.set_xlabel(tr("frekvence [Hz]"), color="#64748b")
        ax.set_ylabel(tr("zesílení [–]"), color="#64748b")
        ax.grid(True, color="#eef2f7")
        ax.tick_params(colors="#64748b")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color("#cbd5e1")
        self.series: list = []
        self.ymax = 1.5
        self.new_series("")
        self.draw_idle()

    def new_series(self, label: str):
        label = tr(label)
        if self.series and not self.series[-1][1]:
            ln, xs, ys = self.series.pop()
            ln.remove()
        k = len(self.series)
        if self.series:
            for ln, _, _ in self.series:
                ln.set_alpha(0.45)
                ln.set_linewidth(1.4)
        (ln,) = self.ax.plot([], [], color=SERIES[k % len(SERIES)], linewidth=2.2, label=label or None)
        self.series.append((ln, [], []))
        if label:
            self.ax.legend(frameon=False, fontsize=8, loc="upper left")

    def add(self, f: float, g: float):
        ln, xs, ys = self.series[-1]
        xs.append(f)
        ys.append(g)
        ln.set_data(xs, ys)
        self.ymax = max(self.ymax, g * 1.1)
        self.ax.set_ylim(0, self.ymax)
        lo, hi = self.ax.get_xlim()
        if not (lo <= f <= hi) or hi - lo < 5:
            self.ax.set_xlim(min(xs) - 1, max(xs) + 1)
        self.draw_idle()


def big_label(text: str, size: int = 14, bold: bool = True, color: str | None = None) -> QLabel:
    lb = QLabel(text)
    f = QFont()
    f.setPointSize(size)
    f.setBold(bold)
    lb.setFont(f)
    lb.setWordWrap(True)
    if color:
        lb.setStyleSheet(f"color:{color}")
    return lb


def info_label(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setTextFormat(Qt.RichText)
    lb.setOpenExternalLinks(True)
    return lb


def card(obj: str = "card") -> tuple[QFrame, QVBoxLayout]:
    fr = QFrame()
    fr.setObjectName(obj)
    lay = QVBoxLayout(fr)
    lay.setContentsMargins(16, 12, 16, 12)
    return fr, lay


def primary(btn: QPushButton) -> QPushButton:
    btn.setProperty("primary", True)
    return btn


# ---------------------------------------------------------------------------
# Stav průvodce
# ---------------------------------------------------------------------------
class State:
    def __init__(self):
        self.printer: Printer | None = None
        self.dev: str | None = None
        self.sim_transport: SimulatedTransport | None = None
        self.printer_label = ""
        self.firmware = ""
        self.fw: FwProfile = profile(None)
        self.backup: ShaperBackup | None = None
        self.machine_accel: float | None = None
        self.m503: list[str] = []  # výpis M503 při připojení (uloží se k měření)
        self.model = "mk35"  # mk35 | mk4 (podle M115)
        self.criteria: C.Criteria = C.get(None)
        self.slicer = None  # prusaslicer.SlicerProfile, je-li na PC
        self.print_accel = self.criteria.print_accel
        self.smoothing = self.criteria.target_smoothing
        self.mode = "standard"
        self.pos_key = "kriz"
        self.variant = "potlaceni"  # ostre | vyvazene | potlaceni; výchozí co nejvíc potlačit rezonance (volba na stránce výsledků)
        self.sensor_note = ""  # kde je senzor upevněný (volitelná poznámka, uloží se k měření)
        self.f_from, self.f_to, self.f_step = 15.0, 100.0, 1.0
        self.out_base = Path.home() / "Documents" / "InputShaperTuner"
        self.session_dir: Path | None = None
        self.tests: list[TestDef] = []
        self.positions: list[Position] = []
        self.done: set[tuple[str, str]] = set()  # (test, poloha)
        self.accel_for: dict[str, float] = {}  # buzení na test po případném snížení kvůli ořezu
        self.project_json: Path | None = None
        self.results = None
        self.project = None

    @property
    def connected(self) -> bool:
        return self.printer is not None

    def test_done(self, t: TestDef) -> bool:
        return all((t.id, p.name) for p in self.positions) and all((t.id, p.name) in self.done for p in self.positions)

    def open_printer(self) -> tuple[Printer, object]:
        """Otevře spojení na self.dev (při opakovaném připojení po pádu se volá znovu)."""
        if self.dev in (SIM_KEY, SIM_MK4_KEY):
            if self.sim_transport is None:
                self.sim_transport = SimulatedTransport(sim_raw_files(), model="mk4" if self.dev == SIM_MK4_KEY else "mk35")
                crash = os.environ.get("TUNER_SIM_CRASH")  # např. "6:40" – simulovaný pád při testu 6 na 40 Hz
                if crash:
                    tid, f = crash.split(":")
                    self.sim_transport.crash_at = (tid, float(f))
            tr = self.sim_transport
        else:
            tr = SerialTransport(self.dev)
        pr = Printer(Link(tr))
        try:
            info = pr.identify()
            pr.setup()
        except Exception:
            pr.close()
            raise
        return pr, info


# ---------------------------------------------------------------------------
# Boční panel s kroky
# ---------------------------------------------------------------------------
P_INTRO, P_CONNECT, P_SETTINGS, P_MEASURE, P_RESULTS, P_APPLY = range(6)
STEPS = [(P_INTRO, "Úvod"), (P_CONNECT, "Připojení"), (P_SETTINGS, "Nastavení"), (P_MEASURE, "Měření"),
         (P_RESULTS, "Výsledky"), (P_APPLY, "Použít")]


class _LineRelay(QObject):
    line = Signal(str)


class TerminalDialog(QDialog):
    """Terminál: zobrazuje veškerou komunikaci s tiskárnou a dovolí poslat vlastní G-kód."""

    QUICK = (("M115", "firmware"), ("M105", "teploty"), ("M114", "poloha"), ("M593", "input shaper"), ("M503", "nastavení"))

    def __init__(self, st, parent=None):
        super().__init__(parent)
        self.st = st
        self.setWindowTitle("Terminál tiskárny")
        self.resize(760, 520)
        lay = QVBoxLayout(self)
        lay.addWidget(info_label("<small>Zobrazuje všechno, co aplikace s tiskárnou vyměňuje, i během měření. Vlastní příkazy "
                                 "jdou rovnou do tiskárny, posílej jen ty, kterým rozumíš. Během měření se posílání "
                                 "zablokuje.</small>"))
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setFont(QFont("Consolas", 9))
        self.view.setMaximumBlockCount(5000)
        lay.addWidget(self.view, 1)
        q = QHBoxLayout()
        for cmd, hint in self.QUICK:
            b = QPushButton(cmd)
            b.setToolTip(hint)
            b.clicked.connect(lambda _=False, c=cmd: self.send(c))
            q.addWidget(b)
        q.addStretch(1)
        lay.addLayout(q)
        row = QHBoxLayout()
        self.inp = QLineEdit()
        self.inp.setPlaceholderText("G-kód, např. M105")
        self.inp.setFont(QFont("Consolas", 10))
        self.inp.returnPressed.connect(lambda: self.send(self.inp.text()))
        row.addWidget(self.inp, 1)
        self.b_send = primary(QPushButton("Odeslat"))
        self.b_send.clicked.connect(lambda: self.send(self.inp.text()))
        row.addWidget(self.b_send)
        lay.addLayout(row)
        self.relay = _LineRelay()
        self.relay.line.connect(self.view.appendPlainText, Qt.QueuedConnection)
        self._emit = self.relay.line.emit
        self._link = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(500)
        self.refresh()

    def refresh(self):
        pr = self.st.printer
        link = pr.link if pr else None
        if link is not self._link:
            if self._link and self._emit in self._link.listeners:
                self._link.listeners.remove(self._emit)
            self._link = link
            if link:
                for s in link.log[-300:]:
                    self.view.appendPlainText(s)
                link.listeners.append(self._emit)
            else:
                self.view.appendPlainText("— tiskárna není připojená —")
        ok = link is not None and not link.busy
        self.inp.setEnabled(ok)
        self.b_send.setEnabled(ok)

    def send(self, cmd: str):
        cmd = cmd.strip()
        pr = self.st.printer
        if not cmd or pr is None or pr.link.busy:
            return
        if cmd.upper().startswith(("M112", "M502", "M500")) and QMessageBox.question(
                self, APP_NAME, f"Opravdu poslat {cmd}?") != QMessageBox.Yes:
            return
        self.inp.clear()
        run_async(self, pr.link.command, cmd, idle_timeout=60,
                  on_fail=lambda m: self.view.appendPlainText(f"! {m}"))

    def closeEvent(self, e):
        if self._link and self._emit in self._link.listeners:
            self._link.listeners.remove(self._emit)
        self._link = None
        self.timer.stop()
        super().closeEvent(e)


class SidePanel(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("side")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(200)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 22, 18, 18)
        logo = QLabel()
        pm = QPixmap(str(icon_path()))
        if not pm.isNull():
            logo.setPixmap(pm.scaledToWidth(72, Qt.SmoothTransformation))
        lay.addWidget(logo)
        t = big_label("Input Shaper\nTuner", 13, color="#f8fafc")
        lay.addWidget(t)
        sub = QLabel("pro Prusa MK3.5 a MK4")
        sub.setStyleSheet("color:#5eead4")
        lay.addWidget(sub)
        lay.addSpacing(26)
        self.items = {}
        for pid, name in STEPS:
            lb = QLabel(name)
            lb.setStyleSheet("color:#64748b; padding:6px 8px; border-radius:6px")
            lay.addWidget(lb)
            self.items[pid] = lb
        lay.addStretch(1)
        self.b_term = QPushButton("Terminál")
        self.b_term.setToolTip("Komunikace s tiskárnou a vlastní G-kód")
        self.b_term.setEnabled(False)
        lay.addWidget(self.b_term)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#94a3b8; font-size:9pt")
        lay.addWidget(self.status)
        v = QLabel(f"verze {__version__}")
        v.setStyleSheet("color:#475569; font-size:8pt")
        lay.addWidget(v)

    def set_current(self, pid: int):
        order = [p for p, _ in STEPS]
        for p, lb in self.items.items():
            if p == pid:
                lb.setStyleSheet("color:#0f1b2d; background:#5eead4; padding:6px 8px; border-radius:6px; font-weight:600")
            elif pid in order and order.index(p) < order.index(pid):
                lb.setStyleSheet("color:#cbd5e1; padding:6px 8px")
            else:
                lb.setStyleSheet("color:#64748b; padding:6px 8px")


# ---------------------------------------------------------------------------
# Stránky
# ---------------------------------------------------------------------------
class IntroPage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.setTitle("Ladění input shaperu pro Prusa MK3.5")
        self.setSubTitle("Průvodce změří rezonance tiskárny akcelerometrem a doporučí nastavení input shaperu.")
        lay = QVBoxLayout(self)
        fr, cl = card()
        cl.addWidget(info_label(
            "<p style='margin-top:0'><b>Co se bude dít</b></p><ol style='margin-left:-20px'>"
            "<li>Připojíš tiskárnu USB kabelem. Aplikace zjistí verzi firmwaru a zazálohuje nastavení input shaperu.</li>"
            "<li>Podle režimu provedeš 2–7 testů. Před každým ti aplikace řekne, kam a jak natočit akcelerometr. "
            "Každý test proběhne v několika polohách hlavy a podložky na jedno kliknutí.</li>"
            "<li>Aplikace vyhodnotí všechna měření najednou a doporučí typ a frekvenci filtru pro osy X a Y "
            "podle kritérií pro tiskové profily MK3.5.</li>"
            "<li>Doporučení můžeš poslat do tiskárny, uložit natrvalo a vytvořit PDF report.</li></ol>"))
        lay.addWidget(fr)
        fr, cl = card()
        cl.addWidget(info_label(
            "<p style='margin-top:0'><b>Než začneš</b></p>"
            "<p>Tiskárna má být studená (senzor se upevňuje u trysky), na podložce nic neleží a v dráze os nejsou předměty. "
            "Nech kabel senzoru volný, aby dosáhl do všech rohů. Aplikace udělá homing a jezdí ve výšce Z 20 mm, u testů se senzorem na podložce ve výšce Z 60 mm, aby se hlava nezachytila o senzor na okraji podložky.</p>"
            "<p>Měří se po jednotlivých bodech příkazem <code>M958</code>. Na rozdíl od <code>M959</code> nemění nastavení "
            "shaperu a nemůže shodit firmware u testů, kde senzor měří kolmo na buzení. Kdyby se tiskárna přesto "
            "restartovala, aplikace se znovu připojí a test zopakuje.</p>"
            "<p><b>MK4, MK4S a MK3.9</b> jsou podporované experimentálně: jejich akcelerometr měří obě vodorovné osy naráz, "
            "takže se senzor neotáčí. Na skutečné MK4 zatím aplikace neběžela.</p>"
            "<p>Bez tiskárny můžeš aplikaci vyzkoušet v režimu <b>Simulace</b> nebo otevřít dřív uložené měření.</p>"))
        lay.addWidget(fr)
        lay.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(QLabel("Jazyk / Language:"))
        self.lang = QComboBox()
        self.lang.addItem("Čeština", "cs")
        self.lang.addItem("English", "en")
        from . import i18n

        self.lang.setCurrentIndex(1 if i18n.LANG == "en" else 0)
        self.lang.currentIndexChanged.connect(self.lang_changed)
        row.addWidget(self.lang)
        lay.addLayout(row)

    def lang_changed(self, *_):
        from PySide6.QtCore import QSettings

        lang = self.lang.currentData()
        QSettings("InputShaperTuner", "tuner").setValue("lang", lang)
        # Okno se postaví znovu v novém jazyce, ve stejném procesu. (Nové spuštění exe z běžícího exe
        # padalo: PyInstaller onefile předal dítěti dočasnou složku, kterou rodič při ukončení smazal.)
        QTimer.singleShot(0, lambda: switch_language(lang))


class ConnectPage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.st = st
        self.loaded = False
        self.setTitle("Připojení tiskárny")
        self.setSubTitle("Vyber sériový port tiskárny (USB) a připoj se.")
        lay = QVBoxLayout(self)
        fr, cl = card()
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setMinimumWidth(380)
        row.addWidget(self.combo, 1)
        b = QPushButton("Obnovit seznam")
        b.clicked.connect(self.refresh)
        row.addWidget(b)
        self.btn = primary(QPushButton("Připojit"))
        self.btn.clicked.connect(self.connect_printer)
        row.addWidget(self.btn)
        cl.addLayout(row)
        self.status = info_label("")
        cl.addWidget(self.status)
        lay.addWidget(fr)
        g = QGroupBox("Bez tiskárny")
        gl = QHBoxLayout(g)
        gl.addWidget(info_label("Máš už měření uložené? Otevři jeho <code>project.json</code> a přeskoč rovnou na výsledky."))
        ob = QPushButton("Otevřít uložené měření…")
        ob.clicked.connect(self.open_saved)
        gl.addWidget(ob)
        lay.addWidget(g)
        lay.addStretch(1)
        self.refresh()

    def refresh(self):
        self.combo.clear()
        for dev, label in list_ports():
            self.combo.addItem(label, dev)
        if sim_raw_files():
            self.combo.addItem("Simulace MK3.5 – přehrát měření ze 7. 12. 2026 (bez tiskárny)", SIM_KEY)
            self.combo.addItem("Simulace MK4 – data složená z měření MK3.5 (jen na vyzkoušení)", SIM_MK4_KEY)
        if self.combo.count() == 0:
            self.combo.addItem("Žádný port nenalezen – připoj tiskárnu a klikni na Obnovit", None)

    def connect_printer(self):
        dev = self.combo.currentData()
        if not dev:
            return
        st = self.st
        if st.printer:
            st.printer.close()
            st.printer = None
        st.dev = dev
        self.btn.setEnabled(False)
        self.status.setText("Připojuji…")

        def work():
            pr, info = st.open_printer()
            try:
                backup = pr.read_shaper()
                cap = pr.read_machine_accel()
            except Exception:
                pr.close()
                raise
            return pr, info, backup, cap

        def done(res):
            pr, info, backup, cap = res
            st.printer, st.backup, st.machine_accel = pr, backup, cap
            st.m503 = list(getattr(pr, "m503", []) or [])
            st.firmware, st.fw = info.firmware, info.fw
            st.model = info.model if info.model != "?" else "mk35"
            st.printer_label = f"{info.machine}, {info.firmware}" + (tr(" (simulace)") if pr.simulated else "")
            if info.model == "mk35":
                warn = ""
            elif info.model == "mk4":
                warn = (f"<br><b style='color:{WARN}'>MK4 / MK4S / MK3.9: experimentální podpora.</b> Tříosý akcelerometr "
                        "(volitelný doplněk) musí být připojený. Test na skutečné MK4 zatím neproběhl, výsledky si ověř tiskem.")
            else:
                warn = f"<br><b style='color:{BAD}'>Pozor: tiskárna se nehlásí jako MK3.5 ani MK4. Pokračuj jen na vlastní riziko.</b>"
            fw = st.fw
            if fw.clip_risk:
                fwnote = (f"Firmware {fw.version or '?'}: akcelerometr měří jen do ±2 g. Rezonance hlavy MK3.5 se k této mezi "
                          "blíží a měření se pak ořízne. Aplikace to hlídá a v takovém případě test v dané poloze zopakuje "
                          "se slabším buzením. Od firmwaru 9.2.1 je rozsah ±4 g.")
            else:
                fwnote = f"Firmware {fw.version}: akcelerometr ±4 g, ořez měření nehrozí."
            self.status.setText(
                f"<b style='color:{OK}'>Připojeno.</b> {info.machine} · {info.firmware}{warn}<br>"
                f"Aktuální input shaper: <b>{backup.label()}</b>"
                + (f", kompenzace hmotnosti {backup.weight_adjust[0]:g} Hz při {backup.weight_adjust[1]:g} g"
                   if backup.weight_adjust else ", kompenzace hmotnosti vypnutá")
                + f"<br><small>{fwnote}</small>"
                + "<br><small>Měření nastavení shaperu nemění. Záloha se použije, kdybys chtěl na konci vrátit původní stav.</small>")
            self.wizard().side.status.setText(f"{info.machine}" + (" (experimentální)" if st.model == "mk4" else "")
                                              + f"\nfirmware {fw.version or '?'}\n±{fw.accel_range_g:g} g")
            self.btn.setEnabled(True)
            self.completeChanged.emit()

        def fail(msg):
            msg = msg.replace(CONN_LOST, "")
            self.status.setText(f"<b style='color:{BAD}'>Připojení selhalo:</b> {msg}<br>"
                                "Zkontroluj kabel a jestli port nedrží jiný program (PrusaSlicer, Pronterface, OctoPrint).")
            self.btn.setEnabled(True)

        run_async(self, work, on_done=done, on_fail=fail)

    def open_saved(self):
        fn, _ = QFileDialog.getOpenFileName(self, "Otevřít měření", str(self.st.out_base), "Projekt (project.json)")
        if not fn:
            return
        self.st.project_json = Path(fn)
        self.st.session_dir = Path(fn).parent
        try:
            cfg = json.loads(Path(fn).read_text(encoding="utf-8"))
            self.st.print_accel = float(cfg.get("print_accel", self.st.print_accel))
            self.st.smoothing = float(cfg.get("target_smoothing", self.st.smoothing))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Soubor nejde načíst: {e}")
            return
        self.loaded = True
        self.completeChanged.emit()
        self.wizard().next()

    def isComplete(self):
        return self.st.connected or self.loaded

    def nextId(self):
        return P_RESULTS if self.loaded and not self.st.connected else P_SETTINGS


class SettingsPage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.st = st
        self._filling = False
        self.setTitle("Nastavení měření")
        self.setSubTitle("Zvol testy, polohy a kritéria, podle kterých se bude vybírat shaper.")
        outer = QVBoxLayout(self)
        top = QHBoxLayout()
        g = QGroupBox("Testy")
        gl = QVBoxLayout(g)
        self.modes = QButtonGroup(self)
        self.mode_box = QVBoxLayout()
        gl.addLayout(self.mode_box)
        self._build_modes("mk35")
        gl.addWidget(info_label("<small>Standardní režim stačí na běžnou kalibraci. Důkladný použij po změně mechaniky "
                                "nebo když výsledek nesedí s výtiskem.</small>"))
        gl.addStretch(1)
        top.addWidget(g, 1)
        g = QGroupBox("Polohy hlavy a podložky")
        gl = QVBoxLayout(g)
        self.pos = QButtonGroup(self)
        for key, (label, ps) in POSITION_SETS.items():
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            self.pos.addButton(rb)
            gl.addWidget(rb)
            if key == st.pos_key:
                rb.setChecked(True)
        gl.addWidget(info_label("<small>Rezonance se mění s polohou (délka řemenu, vyložení hlavy). Shaper se vybere tak, "
                                "aby fungoval ve všech polohách. Senzor se mezi polohami nepřendává.</small>"))
        gl.addStretch(1)
        top.addWidget(g, 1)
        outer.addLayout(top)

        g = QGroupBox("Kritéria vyhodnocení")
        form = QFormLayout(g)
        self.crit = QComboBox()
        self.crit.currentIndexChanged.connect(self.crit_changed)
        form.addRow("Profil:", self.crit)
        self.acc = self._spin(500, 20000, st.print_accel, 0, " mm/s²")
        self.acc.valueChanged.connect(self.edited)
        form.addRow("Akcelerace vnějších perimetrů:", self.acc)
        self.sm = self._spin(0.05, 0.3, st.smoothing, 3, " mm")
        self.sm.setSingleStep(0.01)
        self.sm.valueChanged.connect(self.edited)
        form.addRow("Max. vyhlazení rohů:", self.sm)
        self.crit_note = info_label("")
        form.addRow("", self.crit_note)
        # Tiskárna hlásí nižší strop M201 než profil: uživatel vybere, podle čeho hodnotit (výchozí je profil)
        self.capbox = QGroupBox("Tiskárna hlásí nižší strop akcelerace než profil")
        cb = QVBoxLayout(self.capbox)
        self.cap_printer = QRadioButton("")
        self.cap_profile = QRadioButton("")
        self.cap_profile.setChecked(True)  # G-kód z PrusaSliceru na začátku tisku M201 přepíše (ověřeno na tisku)
        for b in (self.cap_printer, self.cap_profile):
            b.toggled.connect(self.crit_changed)
            cb.addWidget(b)
        self.capbox.setToolTip(
            "Firmware nikdy nejede rychleji, než dovolí M201. Hodnotu nastavuje G-kód tisku (profil ji může posílat "
            "před každou vrstvou), tichý režim nebo výchozí nastavení firmwaru. Zjistíš ji v Terminálu příkazem M201: "
            "pošli ho po zapnutí tiskárny a po dokončení tisku. Ručně ji zvedne M201 X4000 Y4000 (bez M500 platí do vypnutí).")
        cb.setContentsMargins(10, 6, 10, 6)
        cb.setSpacing(4)
        self.capbox.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.capbox.setMinimumHeight(96)
        cb_pad = 'QRadioButton { padding: 2px 0px; }'
        self.capbox.setStyleSheet(cb_pad)
        self.capbox.setVisible(False)
        self._low = False
        form.addRow("", self.capbox)
        outer.addWidget(g)

        g = QGroupBox("Rozsah a ukládání")
        form = QFormLayout(g)
        self.f0 = self._spin(5, 140, st.f_from, 0, " Hz")
        self.f1 = self._spin(20, 150, st.f_to, 0, " Hz")
        self.fs = self._spin(0.25, 5, st.f_step, 2, " Hz")
        rng = QHBoxLayout()
        for w, t in ((self.f0, "od"), (self.f1, "do"), (self.fs, "krok")):
            rng.addWidget(QLabel(t))
            rng.addWidget(w)
        rng.addStretch(1)
        form.addRow("Frekvence:", rng)
        out = QHBoxLayout()
        self.outdir = QLineEdit(str(st.out_base))
        out.addWidget(self.outdir, 1)
        b = QPushButton("Vybrat…")
        b.clicked.connect(lambda: self.outdir.setText(
            QFileDialog.getExistingDirectory(self, "Složka pro výsledky", self.outdir.text()) or self.outdir.text()))
        out.addWidget(b)
        form.addRow("Ukládat do:", out)
        self.note = QComboBox()
        self.note.setEditable(True)
        self.note.addItems(["", "podložka: senzor vepředu", "podložka: senzor vzadu", "podložka: senzor uprostřed"])
        self.note.setCurrentText(st.sensor_note)
        self.note.lineEdit().setPlaceholderText("nepovinné, např. „podložka: senzor vzadu“")
        form.addRow("Poznámka k senzoru:", self.note)
        form.addRow("", info_label("<small>Uloží se k měření a objeví se v reportu. Hodí se pro porovnání dvou měření, "
                                   "např. senzor na podložce vepředu vs. vzadu.</small>"))
        outer.addWidget(g)
        self.estimate = info_label("")
        outer.addWidget(self.estimate)
        outer.addStretch(1)
        for grp in (self.modes, self.pos):
            grp.buttonToggled.connect(lambda *_: self.update_estimate())
        for sp in (self.f0, self.f1, self.fs):
            sp.valueChanged.connect(lambda *_: self.update_estimate())

    def _build_modes(self, model: str):
        for b in self.modes.buttons():
            self.modes.removeButton(b)
            self.mode_box.removeWidget(b)
            b.hide()
            b.deleteLater()
        for key, (label, ids) in modes_for(model).items():
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            self.modes.addButton(rb)
            self.mode_box.addWidget(rb)
            if key == self.st.mode:
                rb.setChecked(True)

    @staticmethod
    def _spin(lo, hi, val, dec, suffix):
        s = QDoubleSpinBox()
        s.setRange(lo, hi)
        s.setDecimals(dec)
        s.setValue(val)
        s.setSuffix(suffix)
        return s

    def initializePage(self):
        from . import prusaslicer

        st = self.st
        try:
            st.slicer = prusaslicer.load_selected()
        except Exception:  # noqa: BLE001
            st.slicer = None
        self._build_modes(st.model)
        self._filling = True
        self.crit.clear()
        presets = list(C.presets_for(st.model).values())
        if st.slicer:
            c = prusaslicer.criteria_from(st.slicer)
            if prusaslicer.matches_model(st.slicer, st.model):
                presets.insert(0, c)  # vybraný profil v PrusaSliceru pro tuto tiskárnu má přednost
            else:
                from dataclasses import replace

                presets.append(replace(c, name=c.name + " (jiná tiskárna)"))
        for c in presets:
            self.crit.addItem(c.name, c)
        self.crit.addItem("Vlastní", None)
        self._filling = False
        self.crit.setCurrentIndex(0)
        self.crit_changed()
        self.update_estimate()

    def crit_changed(self, *_):
        c = self.crit.currentData()
        if self._filling:
            return
        if c is None:
            self.crit_note.setText("<small>Vlastní hodnoty, rezerva akcelerace 5 %.</small>")
            return
        self._filling = True
        acc = c.print_accel
        cap = self.st.machine_accel
        low = self._low = bool(cap and cap + 0.5 < acc)
        self.capbox.setVisible(low)
        if low:
            self.cap_printer.setText(f"Podle stropu tiskárny: {cap:.0f} mm/s² (rychleji nepojede)")
            self.cap_profile.setText(f"Podle profilu: {acc:.0f} mm/s² (když tisk strop zvedne; ověř v Terminálu: M201)")
            if self.cap_printer.isChecked():
                acc = cap
        self.acc.setValue(acc)
        self.sm.setValue(c.target_smoothing)
        self._filling = False
        if low:
            extra = (f" <b style='color:{WARN}'>Tiskárna teď hlásí strop M201 {cap:.0f} mm/s², nižší než profil "
                     f"({c.print_accel:.0f} mm/s²).</b>")
        elif cap:
            extra = f" Strop stroje z tiskárny (M201): {cap:.0f} mm/s²."
        else:
            extra = ""
        self.crit_note.setText(f"<small>{c.note}{extra} Vyhlazení 0,12 mm je výchozí hodnota Klipperu.</small>")

    def edited(self, *_):
        if self._filling:
            return
        c = self.crit.currentData()
        capped = self._low and self.cap_printer.isChecked()
        target = self.st.machine_accel if capped else (c.print_accel if c is not None else 0)
        if c is not None and (abs(self.acc.value() - target) > 0.5 or abs(self.sm.value() - c.target_smoothing) > 1e-4):
            self._filling = True
            self.crit.setCurrentIndex(self.crit.count() - 1)
            self._filling = False
            self.crit_note.setText("<small>Vlastní hodnoty, rezerva akcelerace 5 %.</small>")

    def update_estimate(self):
        mb, pb = self.modes.checkedButton(), self.pos.checkedButton()
        if not mb or not pb:
            return
        n_tests = len(modes_for(self.st.model)[mb.property("key")][1])
        n_pos = len(POSITION_SETS[pb.property("key")][1])
        sec = sweep_seconds(self.f0.value(), self.f1.value(), self.fs.value()) * n_tests * n_pos
        self.estimate.setText(f"<b>{n_tests} testy × {n_pos} poloh = {n_tests * n_pos} rozmítání</b>, čistý čas měření "
                              f"asi {fmt_minutes(sec)} (bez přendávání senzoru).")

    def validatePage(self):
        if self.f1.value() <= self.f0.value() + 5:
            QMessageBox.warning(self, APP_NAME, "Rozsah frekvencí je příliš malý.")
            return False
        st = self.st
        st.mode = self.modes.checkedButton().property("key")
        st.pos_key = self.pos.checkedButton().property("key")
        st.f_from, st.f_to, st.f_step = self.f0.value(), self.f1.value(), self.fs.value()
        st.print_accel, st.smoothing = self.acc.value(), self.sm.value()
        c = self.crit.currentData()
        if c is None:
            c = C.Criteria("vlastni", "Vlastní", st.print_accel, 0, st.smoothing, 1.05)
        elif abs(c.print_accel - st.print_accel) > 0.5:  # vybraný strop tiskárny M201 (viditelná volba)
            from dataclasses import replace

            c = replace(c, name=c.name + f" (strop tiskárny M201 {st.print_accel:.0f} mm/s², profil {c.print_accel:.0f})",
                        print_accel=st.print_accel)
        st.criteria = c
        st.out_base = Path(self.outdir.text())
        st.sensor_note = self.note.currentText().strip()
        try:
            st.session_dir = new_session_dir(st.out_base)
            if st.m503:
                (st.session_dir / "tiskarna_M503.txt").write_text("\n".join(st.m503) + "\n", encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Složku nejde vytvořit: {e}")
            return False
        st.tests = plan(st.mode, st.model)
        st.positions = positions(st.pos_key)
        st.done = set()
        st.accel_for = {}
        return True


class MeasurePage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.st = st
        self.busy = False
        self.setTitle("Měření")
        self.setSubTitle("Postupně proveď všechny testy ze seznamu. Před každým nastav senzor podle pokynu.")
        lay = QHBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedWidth(300)
        self.list.currentRowChanged.connect(self.show_test)
        lay.addWidget(self.list)
        right = QVBoxLayout()
        fr, cl = card()
        self.title = big_label("", 13)
        cl.addWidget(self.title)
        self.instr = info_label("")
        cl.addWidget(self.instr)
        self.b_expl = QPushButton("Co tento test měří a jak číst výsledek?")
        self.b_expl.setCheckable(True)
        self.b_expl.setStyleSheet("text-align:left; border:none; color:#0f766e; padding:2px 0; background:transparent;")
        self.expl = info_label("")
        self.expl.setVisible(False)
        self.b_expl.toggled.connect(self.expl.setVisible)
        cl.addWidget(self.b_expl)
        cl.addWidget(self.expl)
        btns = QHBoxLayout()
        self.b_check = QPushButton("1. Zkontrolovat natočení senzoru")
        self.b_check.clicked.connect(self.check)
        self.b_run = primary(QPushButton("2. Spustit měření"))
        self.b_run.clicked.connect(self.measure)
        self.b_reconnect = QPushButton("Znovu připojit")
        self.b_reconnect.clicked.connect(lambda: self.reconnect(auto=False))
        self.b_reconnect.hide()
        self.b_stop = QPushButton("STOP")
        self.b_stop.setProperty("danger", True)
        self.b_stop.clicked.connect(self.stop)
        self.b_stop.setEnabled(False)
        for b in (self.b_check, self.b_run, self.b_reconnect):
            btns.addWidget(b)
        btns.addStretch(1)
        btns.addWidget(self.b_stop)
        cl.addLayout(btns)
        self.msg = info_label("")
        cl.addWidget(self.msg)
        right.addWidget(fr)
        self.canvas = LiveCanvas()
        self.canvas.setMinimumHeight(260)
        right.addWidget(self.canvas, 1)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(100)
        self.log.setFont(QFont("Consolas", 8))
        right.addWidget(self.log)
        lay.addLayout(right, 1)

    # -- seznam ---------------------------------------------------------------
    def initializePage(self):
        self.list.clear()
        for t in self.st.tests:
            self.list.addItem(QListWidgetItem(self._item_text(t)))
        self.list.setCurrentRow(0)

    def _item_text(self, t: TestDef) -> str:
        n = sum((t.id, p.name) in self.st.done for p in self.st.positions)
        mark = "✓" if n == len(self.st.positions) else ("◐" if n else "○")
        cnt = f"   ({n}/{len(self.st.positions)})" if len(self.st.positions) > 1 else ""
        k = self.st.tests.index(t) + 1 if t in self.st.tests else 0
        return f"{mark}  {k}. {t.short()}  ·  typ {t.id}{cnt}"

    def refresh_items(self):
        for i, t in enumerate(self.st.tests):
            self.list.item(i).setText(self._item_text(t))

    def cur(self) -> TestDef | None:
        i = self.list.currentRow()
        return self.st.tests[i] if 0 <= i < len(self.st.tests) else None

    def show_test(self, _=None):
        t = self.cur()
        if not t:
            return
        st = self.st
        self.title.setText(t.title())
        done = (f" <b style='color:{OK}'>Hotovo, můžeš ho zopakovat.</b>" if st.test_done(t) else "")
        pos = ", ".join(p.name for p in st.positions)
        self.instr.setText(
            f"<p><b>Senzor:</b> {t.mount}</p><p><b>Účel:</b> {t.purpose}.{done}</p>"
            + (f"<p><b>Polohy:</b> {pos}. Proběhnou za sebou bez zásahu, nech kabel senzoru volný.</p>"
               if len(st.positions) > 1 else "")
            + f"<p><small>Kontrola natočení vybudí osu {t.excited_axis} na 20 Hz. Očekávané zesílení: "
              f"{t.expected_low_gain}.</small></p>")
        self.expl.setText(f"<small>{t.explanation()}</small>")
        self.msg.setText("")
        self.canvas.reset(t.title())
        if st.session_dir:
            from .parse import parse_file

            for p in st.positions:
                f = st.session_dir / raw_name(t, p)
                if f.exists():
                    sw = parse_file(f)
                    self.canvas.new_series(p.name if len(st.positions) > 1 else "")
                    for fr, g in zip(sw.freq, sw.axis_gain(t.excited_axis)):
                        self.canvas.add(float(fr), float(g))

    def _set_busy(self, b: bool):
        self.busy = b
        self.b_check.setEnabled(not b)
        self.b_run.setEnabled(not b)
        self.b_reconnect.setEnabled(not b)
        self.list.setEnabled(not b)
        self.b_stop.setEnabled(b)
        self.completeChanged.emit()
        w = self.wizard()
        if w:
            w.button(QWizard.BackButton).setEnabled(not b)
            w.button(QWizard.CancelButton).setEnabled(not b)

    def append_log(self, s: str):
        self.log.appendPlainText(tr(s))

    # -- kontrola natočení ----------------------------------------------------
    def check(self):
        t = self.cur()
        self._set_busy(True)
        self.msg.setText("Kontroluji natočení…")
        pr = self.st.printer

        def done(g):
            self._set_busy(False)
            ok = (0.7 <= g <= 1.4) if t.direct else (g <= 0.35)
            color = OK if ok else BAD
            verdict = "odpovídá" if ok else "NEODPOVÍDÁ – zkontroluj natočení a upevnění senzoru"
            self.msg.setText(f"<b style='color:{color}'>Zesílení při 20 Hz: {g:.2f} ({verdict}).</b> "
                             f"Očekáváno {t.expected_low_gain}.")
            self.append_log(f"kontrola testu {t.id}: zesílení {g:.3f}")

        run_async(self, pr.check_orientation, t.excited_axis, on_done=done, on_fail=self.failed)

    # -- měření ---------------------------------------------------------------
    def measure(self):
        t = self.cur()
        st = self.st
        if st.printer is None:
            self.reconnect(auto=False)
            return
        todo = [p for p in st.positions if (t.id, p.name) not in st.done]
        if not todo:  # opakování celého testu
            todo = list(st.positions)
            for p in todo:
                st.done.discard((t.id, p.name))
            st.accel_for.pop(t.id, None)
            self.canvas.reset(t.title())
        self._set_busy(True)
        self.canvas.ax.set_xlim(st.f_from, st.f_to)
        self.msg.setText(f"Měřím osu {t.excited_axis}, {st.f_from:g}–{st.f_to:g} Hz. Tiskárna se rozvibruje, nesahej na ni.")
        pr, fw = st.printer, st.fw
        ref = {}

        def emit(s: str):
            ref["w"].line.emit(s)

        def work():
            a = st.accel_for.get(t.id, DEFAULT_ACCEL_MM)
            for k, p in enumerate(todo):
                emit(f"{EVENT}pos|{k + 1}|{len(todo)}|{p.name}|{a:g}")
                sw, text = pr.run_sweep(t.excited_axis, st.f_from, st.f_to, st.f_step, safe_position(t, p),
                                        on_line=emit, test_id=t.id, accel_mm=a)
                c = check_clipping(sw, fw)
                if c and c.level != "ok":
                    a2 = c.suggested_accel_mm(a)
                    if a2 < a:
                        emit(f"{EVENT}clip|{p.name}|{c.peak:.1f}|{c.ratio * 100:.0f}|{a2}")
                        a = a2
                        sw, text = pr.run_sweep(t.excited_axis, st.f_from, st.f_to, st.f_step, safe_position(t, p),
                                                on_line=emit, test_id=t.id, accel_mm=a)
                if st.sensor_note:
                    text = f"; senzor: {st.sensor_note}\n" + text
                save_raw(st.session_dir, t, text, p)
                try:  # project.json průběžně, aby se data i poznámka daly vyhodnotit i po předčasném zavření
                    write_project(st.session_dir, st.tests, st.printer_label, st.print_accel, st.smoothing,
                                  st.backup, st.positions, firmware=st.firmware, criteria=st.criteria,
                                  sensor_note=st.sensor_note)
                except OSError:
                    pass
                st.accel_for[t.id] = a
                g = sw.axis_gain(t.excited_axis)
                i = int(g.argmax())
                emit(f"{EVENT}done|{p.name}|{g[i]:.2f}|{sw.freq[i]:g}")
            return True

        def line(ln: str):
            if ln.startswith(EVENT):
                ev = ln[len(EVENT):].split("|")
                if ev[0] == "pos":
                    self.canvas.new_series(ev[4 - 1] if len(st.positions) > 1 else "")
                    self.msg.setText(f"Měřím osu {t.excited_axis} v poloze <b>{ev[3]}</b> ({ev[1]}/{ev[2]}), "
                                     f"buzení {ev[4]} mm/s². Nesahej na tiskárnu.")
                elif ev[0] == "clip":
                    self.append_log(f"! poloha {ev[1]}: špička {ev[2]} m/s² = {ev[3]} % rozsahu čipu, "
                                    f"opakuji se slabším buzením A{ev[4]}")
                    self.canvas.series[-1][0].set_linestyle(":")
                    self.canvas.new_series(f"{ev[1]} (A{ev[4]})")
                elif ev[0] == "done":
                    st.done.add((t.id, ev[1]))
                    self.refresh_items()
                    self.append_log(f"poloha {ev[1]}: nejvyšší zesílení {ev[2]} na {ev[3]} Hz")
                return
            m = DATA_LINE.match(ln)
            if m:
                cols = ln.split()
                self.canvas.add(float(cols[0]), float(cols[6 if t.excited_axis == "X" else 7]))
            elif ln.strip() and not ln.startswith("excitation_frequency"):
                self.append_log(ln)

        def done(_):
            self._set_busy(False)
            self.refresh_items()
            a = st.accel_for.get(t.id, DEFAULT_ACCEL_MM)
            low = f" Kvůli rozsahu akcelerometru se měřilo se slabším buzením ({a:g} mm/s²)." if a < DEFAULT_ACCEL_MM else ""
            self.msg.setText(f"<b style='color:{OK}'>Test „{t.short()}“ hotový.</b>{low}")
            nxt = next((i for i, x in enumerate(st.tests) if not st.test_done(x)), None)
            if nxt is not None:
                self.list.setCurrentRow(nxt)
                self.msg.setText(self.msg.text() + " Pokračuj dalším testem.")
            else:
                self.msg.setText(self.msg.text() + " Všechno je změřené, klikni na Další.")

        ref["w"] = run_async(self, work, on_done=done, on_fail=self.failed, on_line=line)

    def failed(self, m: str):
        self._set_busy(False)
        self.refresh_items()
        if m.startswith(CONN_LOST):
            self.append_log("! " + m[len(CONN_LOST):])
            self.msg.setText(f"<b style='color:{WARN}'>Tiskárna se odpojila nebo restartovala.</b> Hotové polohy zůstaly "
                             "uložené. Zkouším se znovu připojit…")
            self.reconnect(auto=True)
            return
        self.msg.setText(f"<b style='color:{BAD}'>Chyba:</b> {m}")

    def reconnect(self, auto: bool):
        st = self.st
        if st.printer:
            try:
                st.printer.close()
            except Exception:  # noqa: BLE001
                pass
            st.printer = None
        self._set_busy(True)
        self.b_stop.setEnabled(False)

        def work():
            deadline = time.time() + (90 if auto else 20)
            last = None
            while time.time() < deadline:
                try:
                    return st.open_printer()
                except Exception as e:  # noqa: BLE001 – port ještě není zpět
                    last = e
                    time.sleep(2)
            raise PrinterError(f"tiskárna se neozývá ({last})")

        def done(res):
            st.printer, info = res
            self._set_busy(False)
            self.b_reconnect.hide()
            t = self.cur()
            rest = sum((t.id, p.name) not in st.done for p in st.positions) if t else 0
            self.msg.setText(f"<b style='color:{OK}'>Znovu připojeno.</b> Tiskárna udělá při dalším měření homing. "
                             + (f"Klikni na Spustit měření, dokončí se zbývající polohy ({rest})." if rest else ""))
            self.append_log("znovu připojeno: " + info.firmware)

        def fail(m):
            self._set_busy(False)
            self.b_reconnect.show()
            self.msg.setText(f"<b style='color:{BAD}'>Nepodařilo se znovu připojit.</b> {m.replace(CONN_LOST, '')}<br>"
                             "Pokud tiskárna ukazuje chybovou obrazovku, restartuj ji (otoč knoflíkem nebo vypni a zapni), "
                             "počkej na hlavní obrazovku a klikni na Znovu připojit.")

        run_async(self, work, on_done=done, on_fail=fail)

    def stop(self):
        r = QMessageBox.warning(
            self, APP_NAME, "Nouzově zastavit tiskárnu (M112)?\n\nTiskárna se zastaví okamžitě a bude potřeba ji restartovat. "
            "Aplikace se pak musí znovu připojit.", QMessageBox.Yes | QMessageBox.No)
        if r == QMessageBox.Yes and self.st.printer:
            self.st.printer.emergency_stop()
            self.append_log("> M112 (nouzové zastavení)")

    def isComplete(self):
        return not self.busy and bool(self.st.tests) and all(self.st.test_done(t) for t in self.st.tests)

    def validatePage(self):
        st = self.st
        st.project_json = write_project(st.session_dir, st.tests, st.printer_label, st.print_accel, st.smoothing,
                                        st.backup, st.positions, firmware=st.firmware, criteria=st.criteria,
                                        sensor_note=st.sensor_note)
        return True


class ResultsPage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.st = st
        self.ready = False
        self.setTitle("Výsledky a doporučené nastavení")
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Akcelerace vnějších perimetrů:"))
        self.acc = QDoubleSpinBox()
        self.acc.setRange(500, 20000)
        self.acc.setDecimals(0)
        self.acc.setSuffix(" mm/s²")
        top.addWidget(self.acc)
        top.addWidget(QLabel("Max. vyhlazení:"))
        self.sm = QDoubleSpinBox()
        self.sm.setRange(0.05, 0.3)
        self.sm.setDecimals(3)
        self.sm.setSingleStep(0.01)
        self.sm.setSuffix(" mm")
        top.addWidget(self.sm)
        self.b_re = QPushButton("Přepočítat")
        self.b_re.clicked.connect(self.analyze)
        top.addWidget(self.b_re)
        top.addStretch(1)
        lay.addLayout(top)
        self.status = info_label("")
        lay.addWidget(self.status)
        self.rec, _ = card("reccard")
        self.rec_lay = QGridLayout()
        self.rec.layout().addLayout(self.rec_lay)
        self.rec_lay.setColumnStretch(3, 1)
        lay.addWidget(self.rec)
        vrow = QHBoxLayout()
        vrow.addWidget(QLabel("<b>Priorita:</b>"))
        self.vgroup = QButtonGroup(self)
        self.vbtn = {}
        for key, label in (("ostre", "Ostřejší rohy"), ("vyvazene", "Vyvážené"),
                           ("potlaceni", "Víc potlačení vibrací (výchozí)")):
            rb = QRadioButton(label)
            rb.setProperty("key", key)
            self.vgroup.addButton(rb)
            self.vbtn[key] = rb
            vrow.addWidget(rb)
        self.vbtn["vyvazene"].setChecked(True)
        self.vgroup.buttonToggled.connect(self.variant_changed)
        vrow.addStretch(1)
        lay.addLayout(vrow)
        self.vtable = QTableWidget()
        self.vtable.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.vtable)
        self.notes = info_label("")
        lay.addWidget(self.notes)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

    def initializePage(self):
        self.acc.setValue(self.st.print_accel)
        self.sm.setValue(self.st.smoothing)
        self.analyze()

    def analyze(self):
        from .analysis import analyze_axis
        from .project import Project
        from .report import write_outputs

        self.ready = False
        self.completeChanged.emit()
        self.status.setText("Počítám… (asi 10–30 s)")
        self.b_re.setEnabled(False)
        st = self.st
        acc, sm = self.acc.value(), self.sm.value()

        def work():
            p = Project.load(st.project_json)
            if abs(p.print_accel - acc) > 0.5 or abs(p.target_smoothing - sm) > 1e-6:
                p.criteria = (p.criteria + " (upraveno)") if p.criteria and "upraveno" not in p.criteria else p.criteria
            p.print_accel, p.target_smoothing = acc, sm
            res = [analyze_axis(p, ax) for ax in sorted({t.excited_axis for t in p.tests})]
            write_outputs(p, res, st.project_json.parent / "vysledky")
            return p, res

        def done(r):
            st.project, st.results = r
            st.print_accel, st.smoothing = acc, sm
            self.show_results()
            self.b_re.setEnabled(True)
            self.ready = True
            self.completeChanged.emit()

        def fail(m):
            self.status.setText(f"<b style='color:{BAD}'>Analýza selhala:</b> {m}")
            self.b_re.setEnabled(True)

        run_async(self, work, on_done=done, on_fail=fail)

    def show_results(self):
        from .firmware import summarize_clips

        st = self.st
        p = st.project
        while self.rec_lay.count():
            w = self.rec_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        fw = p.fw_profile()
        self.status.setText(f"{p.name} · firmware {fw.label()} · <a href='{QUrl.fromLocalFile(str(st.project_json.parent)).toString()}'>"
                            f"otevřít složku</a>"
                            + (f"<br><small>Kritéria: {p.criteria}. Rezerva akcelerace {round((p.accel_margin - 1) * 100)} %.</small>"
                               if p.criteria else "")
                            + (f"<br><small>Senzor: {p.sensor_note}</small>" if p.sensor_note else ""))
        self._fill_variants()
        for row, r in enumerate(st.results):
            v = r.variant(st.variant) or r.variant("vyvazene")
            e = v.pick.best if v else r.recommended.best
            menu_e = v.menu.best if v else r.menu_pick.best
            self.rec_lay.addWidget(big_label(f"Osa {r.axis}", 15, color="#0f766e"), row, 0)
            self.rec_lay.addWidget(big_label(e.shaper.label(), 15), row, 1)
            gc = QLineEdit(e.shaper.gcode(r.axis))
            gc.setReadOnly(True)
            gc.setFixedWidth(240)
            gc.setFont(QFont("Consolas", 11))
            self.rec_lay.addWidget(gc, row, 2)
            note = (f"odezva {r.response.combined.max():.1f} → {e.max_after:.2f}, max. akcelerace {e.max_accel:,.0f} mm/s²"
                    .replace(",", " "))
            if p.perimeter_accel:
                note += f", vyhlazení při {p.perimeter_accel:.0f} mm/s² {S.smoothing(e.shaper, p.perimeter_accel):.3f} mm"
            if e.shaper.type not in S.MENU_TYPES:
                note += f"<br>Typ není v menu tiskárny. Varianta z menu: <b>{menu_e.shaper.label()}</b> " \
                        f"(odezva {menu_e.max_after:.2f})"
            cur = r.compare.get("Původní v tiskárně")
            if cur and e.max_after_robust >= 0.9 * cur.max_after_robust:
                note += (f"<br><span style='color:{WARN}'>Proti současnému nastavení ({cur.shaper.label()}, zbytek "
                         f"{cur.max_after_robust:.2f}) je zlepšení malé. Ponechat současné nastavení je v pořádku.</span>")
            self.rec_lay.addWidget(info_label(note), row, 3)
        notes = []
        for r in st.results:
            if r.position_peaks:
                direct_ids = {t.id for t in st.project.tests_for(r.axis) if t.direct}
                strong = [x for x in r.position_peaks if not x.weak and x.test_id in direct_ids]
                fs = [x.freq for x in strong]
                if fs and len({x.position for x in strong}) > 1:
                    lo, hi = min(fs), max(fs)
                    notes.append(f"Osa {r.axis}: hlavní rezonance se mezi polohami mění v rozsahu {lo:.1f}–{hi:.1f} Hz.")
            for _, label, c, n in summarize_clips(r.clips):
                notes.append(f"<span style='color:{WARN}'>Osa {r.axis}, {label}: {c.describe()}"
                             + (", měření mohlo být ořezané." if c.level == "orez" else ", blízko meze akcelerometru.") + "</span>")
        self.notes.setText("<br>".join(notes))
        self.tabs.clear()
        out = st.project_json.parent / "vysledky"
        for r in st.results:
            w = QWidget()
            v = QVBoxLayout(w)
            v.addWidget(self._table(r))
            if r.response.multi_position:
                v.addWidget(self._pos_table(r))
            for name in (f"osa_{r.axis}_filtry.png", f"osa_{r.axis}_testy.png"):
                lb = QLabel()
                pm = QPixmap(str(out / name))
                lb.setPixmap(pm.scaledToWidth(900, Qt.SmoothTransformation))
                v.addWidget(lb)
            sc = QScrollArea()
            sc.setWidget(w)
            sc.setWidgetResizable(True)
            self.tabs.addTab(sc, f"Osa {r.axis}")

    def variant_changed(self, *_):
        b = self.vgroup.checkedButton()
        if b is None or not self.st.results:
            return
        self.st.variant = b.property("key")
        self.show_results()

    def _fill_variants(self):
        from .analysis import smoothing_verdict

        st, p = self.st, self.st.project
        pa = p.perimeter_accel or 3000.0
        ia = p.infill_accel or p.print_accel  # výplň: jen pro informaci, vyhlazení tam není vidět
        keys = ("ostre", "vyvazene", "potlaceni")
        names = {"ostre": "Ostřejší rohy", "vyvazene": "Vyvážené", "potlaceni": "Víc potlačení"}
        # Varianta, která je u všech os stejná jako jiná, se nenabízí zvlášť
        for k in keys:
            dup = all((r.variant(k) is None) or r.variant(k).same_as for r in st.results) and k != "vyvazene"
            self.vbtn[k].setEnabled(not dup)
            self.vbtn[k].setToolTip("Vychází stejně jako jiná varianta." if dup else "")
        if not self.vbtn.get(st.variant, self.vbtn["vyvazene"]).isEnabled():
            st.variant = "vyvazene"
        self.vgroup.blockSignals(True)
        self.vbtn[st.variant].setChecked(True)
        self.vgroup.blockSignals(False)
        rows = [(r, r.variant(k), k) for r in st.results for k in keys if r.variant(k) and not r.variant(k).same_as]
        cols = ["Osa", "Varianta", "Filtr", "Zbytek\nvibrací", f"Vyhlazení\nperimetry ({pa:.0f})",
                f"Vyhlazení\nvýplň ({ia:.0f})", "Hodnocení"]
        t = self.vtable
        t.clear()
        t.setColumnCount(len(cols))
        t.setRowCount(len(rows))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        for i, (r, v, k) in enumerate(rows):
            e = v.pick.best
            s_per, s_pr = S.smoothing(e.shaper, pa), S.smoothing(e.shaper, ia)
            same = [names[o.key] for o in r.variants if o.same_as == k]
            vals = [r.axis, names[k] + (f" (= {', '.join(same)})" if same else ""), e.shaper.label(),
                    f"{e.max_after_robust:.2f}", f"{s_per:.3f} mm", f"{s_pr:.3f} mm", smoothing_verdict(s_per)]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if k == st.variant or st.variant in [o.key for o in r.variants if o.same_as == k]:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                t.setItem(i, j, it)
        # Úzké sloupce podle obsahu, varianta a hodnocení se dělí o zbytek šířky a zalamují se (nic se neořízne)
        t.setWordWrap(True)
        hh = t.horizontalHeader()
        for j in range(len(cols)):
            hh.setSectionResizeMode(j, QHeaderView.Stretch if j in (1, len(cols) - 1) else QHeaderView.ResizeToContents)
        t.resizeRowsToContents()
        h = t.horizontalHeader().height() + sum(t.rowHeight(i) for i in range(len(rows))) + 6
        t.setFixedHeight(max(h, 60))
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def _pos_table(self, r) -> QTableWidget:
        from .report import position_matrix

        poss, rows = position_matrix(r, self.st.project)
        t = QTableWidget(len(rows), len(poss) + 2)
        t.setHorizontalHeaderLabels(["Test", *poss, "Rozsah"])
        t.verticalHeader().setVisible(False)
        for i, (label, cells, lo, hi, sp) in enumerate(rows):
            rng = "–" if lo is None else f"{lo:.1f}–{hi:.1f} Hz (±{sp / 2:.1f} %)"
            for j, v in enumerate([label, *cells, rng]):
                t.setItem(i, j, QTableWidgetItem(v))
        t.resizeColumnsToContents()
        t.setMinimumHeight(34 + 28 * len(rows))
        t.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return t

    def _table(self, r) -> QTableWidget:
        items = [("Doporučeno", r.recommended.best)]
        if r.menu_pick.type != r.recommended.type:
            items.append(("Nejlepší z menu", r.menu_pick.best))
        items.append(("Klipper", r.klipper_pick.klipper))
        if r.wizard_eval:
            items.append(("Průvodce na displeji", r.wizard_eval))
        items += list(r.compare.items())
        cols = ["", "Filtr", "Zbytek na špičkách", "Max. odezva", "±posun",
                f"Vyhlazení při {self.st.project.print_accel:.0f} mm/s²", "Max. akcelerace"]
        t = QTableWidget(len(items), len(cols))
        t.setHorizontalHeaderLabels(cols)
        t.verticalHeader().setVisible(False)
        for i, (name, e) in enumerate(items):
            vals = [name, e.shaper.label(),
                    " · ".join(f"{f:.1f}: {v*100:.0f} %" for f, v in e.peak_residuals.items()),
                    f"{e.max_after:.2f}", f"{e.max_after_robust:.2f}", f"{e.smoothing:.3f} mm", f"{e.max_accel:,.0f}".replace(",", " ")]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if i == 0:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                t.setItem(i, j, it)
        t.resizeColumnsToContents()
        t.setMinimumHeight(30 + 28 * len(items))
        t.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return t

    def isComplete(self):
        return self.ready


class ApplyPage(QWizardPage):
    def __init__(self, st: State):
        super().__init__()
        self.st = st
        self.setTitle("Použít nastavení")
        self.setSubTitle("Pošli doporučení do tiskárny, ulož ho natrvalo a vytvoř report.")
        lay = QVBoxLayout(self)
        g = QGroupBox("Tiskárna")
        gl = QVBoxLayout(g)
        self.choice = QButtonGroup(self)
        self.rb_rec = QRadioButton("Doporučené nastavení")
        self.rb_menu = QRadioButton("Jen typy z menu tiskárny (ZVD, MZV, EI)")
        self.rb_rec.setChecked(True)
        for rb in (self.rb_rec, self.rb_menu):
            self.choice.addButton(rb)
            gl.addWidget(rb)
            rb.toggled.connect(self.update_preview)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(QFont("Consolas", 10))
        self.preview.setMaximumHeight(80)
        gl.addWidget(self.preview)
        row = QHBoxLayout()
        self.b_send = QPushButton("Odeslat do tiskárny (do restartu)")
        self.b_send.clicked.connect(lambda: self.send(save=False))
        self.b_save = primary(QPushButton("Uložit do tiskárny natrvalo (M593 W1)"))
        self.b_save.clicked.connect(lambda: self.send(save=True))
        self.b_restore = QPushButton("Vrátit původní nastavení")
        self.b_restore.clicked.connect(self.restore)
        for b in (self.b_send, self.b_save, self.b_restore):
            row.addWidget(b)
        gl.addLayout(row)
        self.pstatus = info_label("")
        gl.addWidget(self.pstatus)
        lay.addWidget(g)

        g2 = QGroupBox("Report")
        g2l = QHBoxLayout(g2)
        b = QPushButton("Vytvořit PDF report")
        b.clicked.connect(self.make_pdf)
        g2l.addWidget(b)
        b = QPushButton("Otevřít složku s výsledky")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.st.project_json.parent))))
        g2l.addWidget(b)
        g2l.addStretch(1)
        lay.addWidget(g2)
        self.rstatus = info_label("")
        lay.addWidget(self.rstatus)

        g3 = QGroupBox("Volitelně: ověřit tiskem")
        g3l = QHBoxLayout(g3)
        g3l.addWidget(info_label("Do nasliceované ringing věže (textový .gcode) vloží po pásmech doporučené nastavení "
                                 "a alternativy, aby šly porovnat na výtisku."))
        b = QPushButton("Vytvořit testovací věž…")
        b.clicked.connect(self.tower)
        g3l.addWidget(b)
        lay.addWidget(g3)
        lay.addStretch(1)

    def chosen(self):
        out = []
        for r in self.st.results:
            v = r.variant(self.st.variant) or r.variant("vyvazene")
            if v:
                e = v.menu.best if self.rb_menu.isChecked() else v.pick.best
            else:
                e = r.menu_pick.best if self.rb_menu.isChecked() else r.recommended.best
            out.append((r.axis, e.shaper))
        return out

    def update_preview(self):
        if not self.st.results:
            return
        self.preview.setPlainText("\n".join(f"{sh.gcode(ax)}   ; {ax}: {sh.label()}" for ax, sh in self.chosen()))

    def initializePage(self):
        self.update_preview()
        c = self.st.connected
        for b in (self.b_send, self.b_save, self.b_restore):
            b.setEnabled(c)
        self.pstatus.setText("" if c else "Tiskárna není připojená (otevřené uložené měření). G-kód výše můžeš zkopírovat "
                             "do terminálu nebo do počátečního G-kódu ve slicer profilu.")

    def send(self, save: bool):
        if save and QMessageBox.question(
                self, APP_NAME, "Uložit nastavení do tiskárny natrvalo (EEPROM)?\n\nDoporučení je model. "
                "Pokud chceš mít jistotu, nejdřív ho ověř testovacím tiskem.") != QMessageBox.Yes:
            return
        cmds = [sh.gcode(ax) for ax, sh in self.chosen()] + (["M593 W1"] if save else [])
        pr = self.st.printer

        def work():
            for c in cmds:
                pr.send(c)
            return pr.read_shaper()

        def done(b):
            self.pstatus.setText(f"<b style='color:#15803d'>{'Uloženo natrvalo' if save else 'Odesláno (platí do restartu)'}.</b> "
                                 f"Tiskárna hlásí: {b.label()}")

        run_async(self, work, on_done=done, on_fail=lambda m: self.pstatus.setText(f"<b style='color:#b91c1c'>Chyba:</b> {m}"))

    def restore(self):
        pr, b = self.st.printer, self.st.backup
        if not b:
            return

        def work():
            pr.restore(b)
            return pr.read_shaper()

        run_async(self, work, on_done=lambda x: self.pstatus.setText(f"Vráceno původní nastavení: {x.label()} (bez uložení do EEPROM)."),
                  on_fail=lambda m: self.pstatus.setText(f"<b style='color:#b91c1c'>Chyba:</b> {m}"))

    def make_pdf(self):
        from .pdf import build_pdf
        from .validation import load_validation

        st = self.st
        out = st.project_json.parent / "vysledky" / "input_shaper_report.pdf"
        self.rstatus.setText("Vytvářím PDF…")

        def work():
            return build_pdf(st.project, st.results, out, load_validation(st.project_json))

        def done(p):
            self.rstatus.setText(f"<b style='color:#15803d'>Report uložen:</b> <a href='{QUrl.fromLocalFile(str(p)).toString()}'>{p}</a>")
            if not os.environ.get("TUNER_SELFTEST"):
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

        run_async(self, work, on_done=done, on_fail=lambda m: self.rstatus.setText(f"<b style='color:#b91c1c'>Chyba:</b> {m}"))

    def tower(self):
        from .tower import AxisSetting, make_plan, write_tower

        fn, _ = QFileDialog.getOpenFileName(self, "Nasliceovaná věž", str(self.st.project_json.parent), "G-kód (*.gcode)")
        if not fn:
            return
        axes = [r.axis for r in self.st.results]
        axis = axes[0]
        if len(axes) > 1:
            box = QMessageBox(self)
            box.setText("Kterou osu chceš na věži porovnat? Druhá zůstane na doporučené hodnotě.")
            btns = {box.addButton(f"Osa {a}", QMessageBox.AcceptRole): a for a in axes}
            box.exec()
            axis = btns.get(box.clickedButton(), axis)
        r = next(x for x in self.st.results if x.axis == axis)
        cands = [r.recommended.best.shaper]
        for e in [r.menu_pick.best, r.klipper_pick.klipper, *r.compare.values()]:
            if not any(e.shaper.type == c.type and abs(e.shaper.freq - c.freq) < 2 for c in cands) and len(cands) < 4:
                cands.append(e.shaper)
        bands = [[AxisSetting(axis, c.type, round(c.freq, 1))] for c in cands]
        fixed = [AxisSetting(o.axis, o.recommended.best.shaper.type, round(o.recommended.best.shaper.freq, 1))
                 for o in self.st.results if o.axis != axis]
        dst = Path(fn).with_name(Path(fn).stem + f"_IS_{axis}.gcode")
        try:
            sch = write_tower(Path(fn), dst, make_plan(bands, 2.0, 8.0, fixed))
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, str(e))
            return
        txt = "\n".join(f"pásmo {b['index']}: " + (f"{b['z_from']:g}–{b['z_to']:g} mm" if b['z_to'] is not None
                                                   else f"od {b['z_from']:g} mm") + f"  {b['label']}" for b in sch["bands"])
        warn = "" if sch["stats"]["bands_reached"] == len(sch["bands"]) else "\n\nPOZOR: model je nižší než poslední pásmo."
        QMessageBox.information(self, APP_NAME, f"Uloženo: {dst}\n\n{txt}{warn}\n\nKompenzace hmotnosti je ve věži vypnutá (M74 W0).")


class TunerWizard(QWizard):
    def __init__(self):
        super().__init__()
        self.st = State()
        self.setWindowTitle(APP_NAME)
        ip = icon_path()
        if ip.exists():
            self.setWindowIcon(QIcon(str(ip)))
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnStartPage, True)
        self.setButtonText(QWizard.NextButton, "Další  ›")
        self.setButtonText(QWizard.BackButton, "‹  Zpět")
        self.setButtonText(QWizard.FinishButton, "Dokončit")
        self.setButtonText(QWizard.CancelButton, "Zavřít")
        self.button(QWizard.NextButton).setProperty("primary", True)
        self.button(QWizard.FinishButton).setProperty("primary", True)
        self.side = SidePanel()
        self.setSideWidget(self.side)
        self.setPage(P_INTRO, IntroPage(self.st))
        self.setPage(P_CONNECT, ConnectPage(self.st))
        self.setPage(P_SETTINGS, SettingsPage(self.st))
        self.setPage(P_MEASURE, MeasurePage(self.st))
        self.setPage(P_RESULTS, ResultsPage(self.st))
        self.setPage(P_APPLY, ApplyPage(self.st))
        self.currentIdChanged.connect(self.side.set_current)
        self.side.set_current(P_INTRO)
        self.term = None
        self.side.b_term.clicked.connect(self.open_terminal)
        self._tt = QTimer(self)
        self._tt.timeout.connect(lambda: self.side.b_term.setEnabled(self.st.printer is not None))
        self._tt.start(700)
        self.resize(1240, 880)

    def open_terminal(self):
        if self.term is None or not self.term.isVisible():
            self.term = TerminalDialog(self.st, self)
        self.term.show()
        self.term.raise_()

    def done(self, result):
        if self.st.printer:
            try:
                self.st.printer.close()
            except Exception:  # noqa: BLE001
                pass
        wait_for_threads()
        super().done(result)


WINDOWS: list = []  # hlavní okno (po přepnutí jazyka nové)


def switch_language(lang: str) -> None:
    """Přepne jazyk a postaví hlavní okno znovu (na místě starého)."""
    from . import i18n

    i18n.set_lang(lang)
    i18n.install()
    old = WINDOWS[-1] if WINDOWS else None
    w = TunerWizard()
    if old is not None:
        w.setGeometry(old.geometry())
    w.show()
    WINDOWS.append(w)
    if old is not None:
        WINDOWS.remove(old)
        old.done(0)
        old.deleteLater()


def light_palette():
    """Vlastní světlá paleta: tmavý režim Windows by jinak dal bílý text na světlé karty."""
    from PySide6.QtGui import QColor, QPalette

    p = QPalette()
    roles = {
        QPalette.Window: "#f5f7fa", QPalette.WindowText: "#1f2937", QPalette.Base: "#ffffff",
        QPalette.AlternateBase: "#f8fafc", QPalette.ToolTipBase: "#ffffff", QPalette.ToolTipText: "#1f2937",
        QPalette.Text: "#1f2937", QPalette.Button: "#ffffff", QPalette.ButtonText: "#1f2937",
        QPalette.BrightText: "#b91c1c", QPalette.Highlight: "#0f766e", QPalette.HighlightedText: "#ffffff",
        QPalette.Link: "#0f766e", QPalette.LinkVisited: "#115e59", QPalette.PlaceholderText: "#94a3b8",
    }
    for r, c in roles.items():
        p.setColor(r, QColor(c))
    for r in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, r, QColor("#94a3b8"))
    return p


def main() -> int:
    if sys.platform == "win32":
        try:  # vlastní ikona na hlavním panelu místo ikony Pythonu
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("InputShaperTuner.MK35")
        except Exception:  # noqa: BLE001
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    from PySide6.QtCore import QLocale, QSettings

    from . import i18n

    lang = os.environ.get("TUNER_LANG") or QSettings("InputShaperTuner", "tuner").value("lang", "")
    if not lang:
        lang = "cs" if QLocale.system().name().startswith(("cs", "sk")) else "en"
    i18n.set_lang(str(lang))
    i18n.install()
    app.setStyle("Fusion")
    app.setPalette(light_palette())
    app.setStyleSheet(STYLE)
    ip = icon_path()
    if ip.exists():
        app.setWindowIcon(QIcon(str(ip)))
    app.aboutToQuit.connect(wait_for_threads)
    w = TunerWizard()
    w.show()
    WINDOWS.append(w)
    if os.environ.get("TUNER_SELFTEST_LANGSWITCH"):
        from .selftest import run_langswitch

        run_langswitch()
    elif os.environ.get("TUNER_SELFTEST"):
        from .selftest import run_selftest

        run_selftest(w)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
