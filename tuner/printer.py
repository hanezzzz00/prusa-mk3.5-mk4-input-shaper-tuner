"""Komunikace s Prusa MK3.5 (Buddy firmware) přes USB sériovou linku.

Protokol Marlinu: pošle se řádek G-kódu, tiskárna vypisuje řádky a na konci odpoví `ok`.
Během dlouhých příkazů (G28, M959) posílá `busy: processing`, proto se timeout počítá od
posledního přijatého řádku, ne od začátku příkazu.
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .parse import Sweep, parse_text

LineCallback = Callable[[str], None]


class PrinterError(RuntimeError):
    pass


class Aborted(PrinterError):
    pass


class ConnectionLost(PrinterError):
    """Spojení spadlo nebo se tiskárna restartovala (např. chybová obrazovka firmwaru)."""


# Řádky, které tiskárna vypíše po restartu. Když přijdou uprostřed příkazu, tiskárna spadla.
_RESET_MARKERS = ("start", "echo: external reset", "echo:external reset", "echo: watchdog reset",
                  "echo:watchdog reset", "echo: software reset", "echo:software reset")


# ---------------------------------------------------------------------------
# Transport: skutečný port nebo simulátor
# ---------------------------------------------------------------------------
class SerialTransport:
    def __init__(self, port: str, baud: int = 115200):
        import serial  # pyserial

        self.ser = serial.Serial(port, baud, timeout=0.2, write_timeout=2)
        self.port = port

    def write_line(self, line: str) -> None:
        try:
            self.ser.write((line.strip() + "\n").encode("ascii", errors="replace"))
            self.ser.flush()
        except Exception as e:  # odpojený kabel, reset tiskárny
            raise ConnectionLost(str(e)) from e

    def read_line(self) -> str | None:
        try:
            raw = self.ser.readline()
        except Exception as e:
            raise ConnectionLost(str(e)) from e
        if not raw:
            return None
        return raw.decode("utf-8", errors="replace").rstrip("\r\n")

    def close(self) -> None:
        try:
            self.ser.close()
        except Exception:
            pass


class SimulatedTransport:
    """Simulace tiskárny: M959/M958 přehrává naměřená data (výchozí: referenční měření MK3.5 ze 7. 12.).

    Data vybírá podle 'test_id' z metody hint(), jinak podle osy buzení.
    """

    # MK4 (simulace): sloupce X a Y složené ze dvou měření MK3.5 (test → (zdroj X, zdroj Y))
    MK4_SOURCES = {"1": ("1", "5"), "2": ("6", "2"), "3": ("6", "3"), "4": ("4", "7")}

    def __init__(self, raw_files: dict[str, Path], speed: float = 40.0, model: str = "mk35"):
        self.model = model
        self.raw = {k: Path(v) for k, v in raw_files.items()}
        if model == "mk4":
            self.raw = {k: v for k, v in ((k, self._synth_mk4(a, b)) for k, (a, b) in self.MK4_SOURCES.items()) if v}
        self.speed = speed  # kolikrát rychleji než skutečnost
        self.out: deque[str] = deque()
        self.lock = threading.Lock()
        self.hint_id: str | None = None
        self.shaper = {"X": ("MZV", 50.7), "Y": ("MZV", 40.6)}
        self.port = "SIMULACE"
        self._worker: threading.Thread | None = None
        self.pos = {"X": 125.0, "Y": 105.0, "Z": 20.0}
        self.firmware = "9.2.0+17496"
        self.crash_at: tuple[str, float] | None = None  # (test_id, frekvence) pro test zotavení po pádu

    def _synth_mk4(self, ida: str, idb: str) -> Path | None:
        import tempfile

        if ida not in self.raw or idb not in self.raw:
            return None
        A = self.raw[ida].read_text(encoding="utf-8", errors="replace").splitlines()
        B = self.raw[idb].read_text(encoding="utf-8", errors="replace").splitlines()
        rows_b = {ln.split()[0]: ln.split() for ln in B if re.match(r"^\d+\.\d+ \d+\.\d+ ", ln)}
        out = []
        for ln in A:
            if re.match(r"^\d+\.\d+ \d+\.\d+ ", ln):
                a = ln.split()
                b = rows_b.get(a[0], a)
                exc = float(a[2])
                gx, gy = float(a[6]), float(b[7])
                gz = 0.15 + 0.05 * gx
                ln = " ".join([a[0], a[1], a[2], f"{gx * exc:.5f}", f"{gy * exc:.5f}", f"{gz * exc:.5f}",
                               f"{gx:.5f}", f"{gy:.5f}", f"{gz:.5f}"])
            elif ln.startswith(("ZV tune", "mimochodem")):
                continue
            out.append(ln)
        p = Path(tempfile.gettempdir()) / f"tuner_sim_mk4_{ida}_{idb}.txt"
        p.write_text("\n".join(out), encoding="utf-8")
        return p

    def hint(self, test_id: str | None) -> None:
        self.hint_id = test_id

    def _emit(self, lines, delay=0.0):
        for ln in lines:
            with self.lock:
                self.out.append(ln)
            if delay:
                time.sleep(delay)

    def _pick(self, axis: str) -> Path | None:
        if self.hint_id and self.hint_id in self.raw:
            return self.raw[self.hint_id]
        for k, p in self.raw.items():
            if p.exists() and f"M959 {axis}" in p.read_text(encoding="utf-8", errors="replace"):
                return p
        return None

    def write_line(self, line: str) -> None:
        cmd = line.split(";")[0].strip()
        up = cmd.upper()
        if up.startswith("M115"):
            self._emit([f"FIRMWARE_NAME:Prusa-Firmware-Buddy {self.firmware} (Github) SOURCE_CODE_URL:https://github.com/prusa3d/Prusa-Firmware-Buddy "
                        f"PROTOCOL_VERSION:1.0 MACHINE_TYPE:Prusa-{'MK4' if self.model == 'mk4' else 'MK3.5'} EXTRUDER_COUNT:1 UUID:00000000-0000-0000-0000-000000000000",
                        "Cap:INPUT_SHAPER:1", "ok"])
        elif up.startswith("M593") and len(up.split()) == 1:
            self._emit([f"echo:axis X type={self.shaper['X'][0]} freq={self.shaper['X'][1]:f} damp=0.100000 vr=20.000000",
                        f"echo:axis Y type={self.shaper['Y'][0]} freq={self.shaper['Y'][1]:f} damp=0.100000 vr=20.000000",
                        "echo:axis Z disabled", "echo:weight_adjust y freq_delta=-20.000000 mass_limit=800.000000", "ok"])
        elif up.startswith("M593"):
            m = re.search(r"\b([XY])1\b.*\bT(\d)\b.*\bF([\d.]+)", up)
            if m:
                names = ["ZV", "ZVD", "MZV", "EI", "EI_2HUMP", "EI_3HUMP"]
                self.shaper[m.group(1)] = (names[int(m.group(2))], float(m.group(3)))
            self._emit(["ok"])
        elif up.startswith("M503"):
            m201 = os.environ.get("TUNER_SIM_M201", "4000")  # simulace: strop M201 X/Y hlášený tiskárnou
            self._emit(["echo:; Max Acceleration (units/s2):", f"echo:  M201 X{m201}.00 Y{m201}.00 Z200.00 E2500.00",
                        "echo:; Acceleration (units/s2): P<print_accel> R<retract_accel> T<travel_accel>",
                        "echo:  M204 P4000.00 R1250.00 T4000.00", "ok"])
        elif up.startswith("M959") or up.startswith("M958"):
            axis = "X" if re.search(r"\bX", up[4:]) else "Y"
            src = self._pick(axis)
            if not src:
                self._emit(["Error:simulace nemá data", "ok"])
                return
            text = src.read_text(encoding="utf-8", errors="replace").splitlines()
            data = [ln for ln in text if not ln.startswith((">>>", "SENDING", "echo:Running"))]
            # Simulace vlivu polohy: rezonance se posune až o ±4 % podle polohy v ose buzení
            rel = (self.pos[axis] - (125.0 if axis == "X" else 105.0)) / (90.0 if axis == "X" else 80.0)
            data = _shift_rows(data, 1.0 - 0.04 * rel)
            if up.startswith("M958"):
                f = float(re.search(r"F([\d.]+)", up).group(1)) if "F" in up else 35.0
                a = re.search(r"\bA([\d.]+)", up)
                scale = float(a.group(1)) / 2500.0 if a else 1.0
                if self.crash_at and self.crash_at == (self.hint_id, f):
                    self.crash_at = None
                    self._emit(["start", "echo: External Reset"], 0.05)  # simulovaný pád
                    return
                rows = [ln for ln in data if re.match(r"^\d+\.\d+ \d+\.\d+ ", ln)]
                best = min(rows, key=lambda r: abs(float(r.split()[0]) - f)).split()
                for c in (2, 3, 4, 5):
                    best[c] = f"{float(best[c]) * scale:.5f}"
                hdr = data[next(i for i, l in enumerate(data) if l.startswith("excitation"))]
                out = ([hdr] + (["Sample freq: 1321.18"] if re.search(r"\bC\b", up) else [])
                       + [" ".join(best), "ok"])
                self._emit(out, 0.6 / self.speed)
                return
            if not re.search(r"\bD\b", up):
                self._emit(["echo:Running: " + cmd, "busy: processing"], 0.05)
            gains = [float(ln.split()[6 if axis == "X" else 7]) for ln in data if re.match(r"^\d+\.\d+ \d+\.\d+ ", ln)]
            crash = bool(gains) and max(gains) < 0.7  # stejně jako firmware: tlumení ZV ≥ 1 → pád

            def run():
                for ln in data:
                    if re.match(r"^\d", ln):
                        time.sleep(1.4 / self.speed)
                    if ln.startswith("mimochodem"):
                        ln = "Error:damping ratio must be lower than 1"
                    self._emit([ln])
                if crash:
                    self._emit(["start"])  # firmware: bsod "Damping ration must always be less than 1." a restart
                    return
                zv = self.shaper[axis]
                self.shaper[axis] = ("ZV", zv[1])
                self._emit(["ok"])

            self._worker = threading.Thread(target=run, daemon=True)
            self._worker.start()
        elif re.match(r"^G[01]\b", up):
            for ax, v in re.findall(r"\b([XYZ])([-\d.]+)", up):
                self.pos[ax] = float(v)
            self._emit(["ok"])
        elif up.startswith("G28"):
            self.pos = {"X": 125.0, "Y": 105.0, "Z": 20.0}
            self._emit(["echo:Precise Homing (simulace)", "busy: processing"], 0.02)
            self._emit(["ok"])
        elif up.startswith("M112"):
            self._emit(["echo:Emergency stop (simulace)"])
        else:
            self._emit(["ok"])

    def read_line(self) -> str | None:
        with self.lock:
            if self.out:
                return self.out.popleft()
        time.sleep(0.01)
        return None

    def close(self) -> None:
        pass


def _shift_rows(lines: list[str], s: float) -> list[str]:
    """Posune rezonanční křivku o faktor s (gain(f) -> gain(f/s)). Jen pro simulaci."""
    import numpy as np

    idx = [i for i, ln in enumerate(lines) if re.match(r"^\d+\.\d+ \d+\.\d+ ", ln)]
    if not idx or abs(s - 1) < 1e-9:
        return lines
    rows = np.array([[float(v) for v in lines[i].split()] for i in idx])
    f = rows[:, 0]
    out = list(lines)
    for k, i in enumerate(idx):
        r = rows[k].copy()
        for c in range(3, 9):
            r[c] = np.interp(f[k] / s, f, rows[:, c])
        out[i] = " ".join(f"{v:.2f}" if c < 3 else f"{v:.5f}" for c, v in enumerate(r))
    return out


# ---------------------------------------------------------------------------
# Link: posílání příkazů a čekání na ok
# ---------------------------------------------------------------------------
class Link:
    def __init__(self, transport):
        self.t = transport
        self.log: list[str] = []
        self.listeners: list = []  # funkce (řádek) volané pro každý odeslaný ("> ") i přijatý ("< ") řádek
        self._abort = threading.Event()
        self._lock = threading.Lock()

    def _log(self, s: str) -> None:
        self.log.append(s)
        if len(self.log) > 20000:
            del self.log[:5000]
        for fn in list(self.listeners):
            try:
                fn(s)
            except Exception:  # noqa: BLE001
                pass

    @property
    def busy(self) -> bool:
        return self._lock.locked()

    def abort(self) -> None:
        self._abort.set()

    def drain(self, seconds: float = 0.5) -> list[str]:
        end = time.time() + seconds
        got = []
        while time.time() < end:
            ln = self.t.read_line()
            if ln is not None:
                got.append(ln)
                self._log("< " + ln)
        return got

    def command(self, line: str, on_line: LineCallback | None = None, idle_timeout: float = 30.0,
                total_timeout: float | None = None) -> list[str]:
        """Pošle příkaz a vrátí řádky až do `ok`."""
        with self._lock:
            self._abort.clear()
            self._log("> " + line)
            self.t.write_line(line)
            lines: list[str] = []
            start = last = time.time()
            while True:
                if self._abort.is_set():
                    raise Aborted("přerušeno uživatelem")
                ln = self.t.read_line()
                now = time.time()
                if ln is None:
                    if now - last > idle_timeout:
                        raise PrinterError(f"tiskárna neodpovídá ({line})")
                    if total_timeout and now - start > total_timeout:
                        raise PrinterError(f"příkaz trvá příliš dlouho ({line})")
                    continue
                last = now
                self._log("< " + ln)
                s = ln.strip()
                if s.lower() in _RESET_MARKERS:
                    raise ConnectionLost(f"tiskárna se během příkazu restartovala ({line})")
                if s == "ok" or s.startswith("ok "):
                    return lines
                if s.startswith(("busy:", "echo:busy:")):
                    continue
                lines.append(ln)
                if on_line:
                    on_line(ln)

    def close(self) -> None:
        self.t.close()


# ---------------------------------------------------------------------------
# Vyšší API
# ---------------------------------------------------------------------------
@dataclass
class AxisShaper:
    axis: str
    type: str | None  # ZV, ZVD, MZV, EI, 2HUMP_EI, 3HUMP_EI; None = vypnuto
    freq: float = 0.0
    damping: float = 0.1
    vr: float = 20.0

    def gcode(self) -> str:
        from .shapers import M593_TYPE

        if self.type is None:
            return f"M593 {self.axis}1 F0"
        return (f"M593 {self.axis}1 T{M593_TYPE[self.type]} F{self.freq:.2f} D{self.damping:.3f} "
                f"R{self.vr:g}")


_FW_TYPE = {"ZV": "ZV", "ZVD": "ZVD", "MZV": "MZV", "EI": "EI", "EI_2HUMP": "2HUMP_EI", "EI_3HUMP": "3HUMP_EI"}


@dataclass
class ShaperBackup:
    x: AxisShaper
    y: AxisShaper
    weight_adjust: tuple[float, float] | None  # (freq_delta, mass_limit) nebo None = vypnuto
    raw: list[str]

    def restore_gcode(self) -> list[str]:
        out = [self.x.gcode(), self.y.gcode()]
        if self.weight_adjust:
            out.append(f"M593 A{self.weight_adjust[0]:g} M{self.weight_adjust[1]:g}")
        else:
            out.append("M593 M0")
        return out

    def label(self) -> str:
        def one(a: AxisShaper):
            return f"{a.axis}: vypnuto" if a.type is None else f"{a.axis}: {a.type} {a.freq:.1f} Hz"

        return f"{one(self.x)}, {one(self.y)}"


def parse_m593(lines: list[str]) -> ShaperBackup:
    axes = {"X": AxisShaper("X", None), "Y": AxisShaper("Y", None)}
    wa = None
    for ln in lines:
        m = re.search(r"axis ([XYZ]) type=(\w+) freq=([\d.]+) damp=([\d.]+) vr=([\d.]+)", ln)
        if m and m.group(1) in axes:
            axes[m.group(1)] = AxisShaper(m.group(1), _FW_TYPE.get(m.group(2).upper(), m.group(2).upper()),
                                          float(m.group(3)), float(m.group(4)), float(m.group(5)))
        m = re.search(r"weight_adjust y freq_delta=([-\d.]+) mass_limit=([\d.]+)", ln)
        if m:
            wa = (float(m.group(1)), float(m.group(2)))
    return ShaperBackup(axes["X"], axes["Y"], wa, lines)


@dataclass
class PrinterInfo:
    firmware: str
    machine: str
    raw: str

    @property
    def fw(self):
        from .firmware import profile

        return profile(self.firmware)

    @property
    def model(self) -> str:
        """'mk35' | 'mk4' (MK4, MK4S, MK3.9, MK3.9S – stejná rodina firmwaru a tříosý akcelerometr) | '?'"""
        m = self.machine.upper().replace("_", ".")
        if "MK3.5" in m:
            return "mk35"
        if "MK4" in m or "MK3.9" in m:
            return "mk4"
        return "?"

    @property
    def is_mk35(self) -> bool:
        return "MK3.5" in self.machine.upper() or "MK3_5" in self.machine.upper()


class Printer:
    def __init__(self, link: Link):
        self.link = link
        self.homed = False
        self.firmware = ""  # vyplní identify()

    @property
    def simulated(self) -> bool:
        return isinstance(self.link.t, SimulatedTransport)

    def identify(self) -> PrinterInfo:
        self.link.drain(1.0)  # uvítací výpis po připojení
        lines = self.link.command("M115", idle_timeout=5)
        raw = " ".join(lines)
        fw = re.search(r"FIRMWARE_NAME:(.*?)(?: SOURCE_CODE_URL| PROTOCOL_VERSION|$)", raw)
        mt = re.search(r"MACHINE_TYPE:(\S+)", raw)
        info = PrinterInfo(fw.group(1).strip() if fw else "?", mt.group(1) if mt else "?", raw)
        self.firmware = info.firmware
        return info

    def setup(self) -> None:
        self.link.command("M155 S0")  # vypnout automatické hlášení teplot

    def read_shaper(self) -> ShaperBackup:
        return parse_m593(self.link.command("M593", idle_timeout=5))

    def read_machine_accel(self) -> float | None:
        """Strop akcelerace stroje M201 (menší z X a Y). Výpis M503 zůstane v self.m503 (ukládá se k měření).

        Pozor: M201 je aktuální stav tiskárny. G-kód z PrusaSliceru ho nastavuje (start a před každou vrstvou),
        takže po tisku tu může zůstat hodnota z posledního tisku. Akceleraci profilu proto jen ukazujeme vedle.
        """
        try:
            lines = self.link.command("M503", idle_timeout=5)
        except PrinterError:
            return None
        self.m503 = list(lines)
        for ln in lines:
            m = re.search(r"M201 X([\d.]+) Y([\d.]+)", ln)
            if m:
                return min(float(m.group(1)), float(m.group(2)))
        return None

    def read_print_accel(self) -> float | None:
        try:
            lines = self.link.command("M503", idle_timeout=5)
        except PrinterError:
            return None
        for ln in lines:
            m = re.search(r"M204 P([\d.]+)", ln)
            if m:
                return float(m.group(1))
        for ln in lines:
            m = re.search(r"M201 X([\d.]+) Y([\d.]+)", ln)
            if m:
                return min(float(m.group(1)), float(m.group(2)))
        return None

    def send(self, gcode: str) -> list[str]:
        return self.link.command(gcode, idle_timeout=20)

    def restore(self, backup: ShaperBackup) -> None:
        for g in backup.restore_gcode():
            self.send(g)

    def check_orientation(self, axis: str, freq: float = 20.0, accel_mm: float = 2500.0) -> float:
        """Krátké M958 na nízké frekvenci. Vrátí zesílení v měřené ose čipu."""
        lines = self.link.command(f"M958 {axis}1 F{freq:g} A{accel_mm:g} N30 C", idle_timeout=30)
        sw = parse_text("\n".join(lines))
        if not len(sw.freq):
            raise PrinterError("M958 nevrátil data. Je akcelerometr připojený? " + " ".join(lines[-3:]))
        return float(sw.axis_gain(axis)[0])

    def home(self) -> None:
        self.link.command("G28", idle_timeout=180)
        self.homed = True

    def move_to(self, x: float, y: float, z: float) -> None:
        """Přejezd do polohy měření: nejdřív Z (bezpečná výška), pak XY, počkat na dojetí."""
        if not self.homed:
            self.home()
        self.link.command("G90")
        self.link.command(f"G1 Z{z:g} F720")
        self.link.command(f"G1 X{x:g} Y{y:g} F6000")
        self.link.command("M400", idle_timeout=60)

    def run_m959(self, axis: str, f_from: float, f_to: float, step: float, position=None,
                 on_line: LineCallback | None = None, test_id: str | None = None) -> tuple[Sweep, str]:
        """Rozmítání M959. S polohou: přejede na ni a měří s D (bez homingu a návratu do středu).

        Bez polohy: M959 bez D, firmware sám udělá homing a přejede do středu na Z 20.
        Pozor: u křížových testů může firmware spadnout (viz run_sweep). Aplikace proto používá run_sweep.
        """
        if self.simulated:
            self.link.t.hint(test_id)
        pre = []
        if position is not None:
            self.move_to(position.x, position.y, position.z)
            pre = [f"; poloha {position.name}: X{position.x:g} Y{position.y:g} Z{position.z:g}"]
        cmd = f"M959 {axis} F{f_from:g} G{f_to:g} H{step:g}" + (" D" if position is not None else "")
        lines = self.link.command(cmd, on_line=on_line, idle_timeout=120)
        if position is None:
            self.homed = True
        text = "\n".join(pre + [">>> " + cmd] + lines)
        sw = parse_text(text)
        if not len(sw.freq):
            raise PrinterError("M959 nevrátil žádná data: " + " ".join(lines[-3:]))
        return sw, text

    def run_sweep(self, axis: str, f_from: float, f_to: float, step: float, position=None,
                  on_line: LineCallback | None = None, test_id: str | None = None,
                  accel_mm: float = 2500.0, cycles: int = 50) -> tuple[Sweep, str]:
        """Rozmítání po jednotlivých bodech přes M958 (výchozí cesta aplikace).

        Proč ne M959: na konci si M959 sám spočítá ZV shaper z největšího zesílení. U křížových testů
        (senzor měří kolmo na buzení) je zesílení malé, vyjde tlumení ≥ 1 a firmware spadne na chybovou
        obrazovku „Damping ratio must always be less than 1“ (input_shaper.cpp) a restartuje se.
        M958 měří stejnou funkcí (measure_repeat), ale shaper nemění. Navíc tak víme, kolik bodů už
        proběhlo, a jde přidat vlastní buzení (A).
        """
        from .tests_matrix import CENTER

        if self.simulated:
            self.link.t.hint(test_id)
        pos = position or CENTER
        self.move_to(pos.x, pos.y, pos.z)
        head = [f"; firmware: {self.firmware or '?'}", f"; buzeni: {accel_mm:g}",
                f"; poloha: {pos.name} X{pos.x:g} Y{pos.y:g} Z{pos.z:g}",
                f">>> M958 {axis} F{f_from:g} G{f_to:g} H{step:g} A{accel_mm:g} (po bodech)"]
        body: list[str] = []
        n = int(round((f_to - f_from) / step)) + 1
        try:
            for k in range(n):
                f = f_from + k * step
                cmd = f"M958 {axis}1 F{f:g} A{accel_mm:g} N{cycles}" + (" C" if k == 0 else "")
                lines = self.link.command(cmd, idle_timeout=60)
                for ln in lines:
                    if k and ln.startswith("excitation_frequency"):
                        continue
                    body.append(ln)
                    if on_line:
                        on_line(ln)
        except ConnectionLost as e:
            self.homed = False
            text = "\n".join(head + ["; neuplne: ano"] + body)
            e.partial = text  # type: ignore[attr-defined]
            raise
        text = "\n".join(head + body)
        sw = parse_text(text)
        if not len(sw.freq):
            raise PrinterError("M958 nevrátil žádná data: " + " ".join(body[-3:]))
        return sw, text

    def after_reset(self, wait: float = 1.0) -> None:
        """Po restartu tiskárny: zahodit uvítací výpis, zapomenout homing, vypnout hlášení teplot."""
        self.link.drain(wait)
        self.homed = False
        self.setup()

    def emergency_stop(self) -> None:
        self.link.abort()
        try:
            self.link.t.write_line("M112")
        except Exception:
            pass

    def close(self) -> None:
        self.link.close()


def list_ports() -> list[tuple[str, str]]:
    try:
        from serial.tools import list_ports as lp
    except ImportError:
        return []
    out = []
    for p in lp.comports():
        desc = p.description or ""
        out.append((p.device, f"{p.device} – {desc}"))
    # Prusa (VID 0x2C99) nahoru
    out.sort(key=lambda x: (0 if "prusa" in x[1].lower() else 1, x[0]))
    return out
