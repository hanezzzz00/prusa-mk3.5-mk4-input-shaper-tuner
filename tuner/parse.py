"""Parser textového výstupu M959 / M958 (bez parametru K) z Prusa Buddy firmwaru.

Řádek dat (viz M958.cpp, serial_echo_header):
  excitation_frequency measurement_frequency excitation[m/s^2] X Y Z[m/s^2] X_gain Y_gain Z_gain
Ostatní řádky (echo:, homing, ZV tune, chybové hlášky, poznámky uživatele) se uloží zvlášť.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

_NUM = r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_DATA_RE = re.compile(rf"^\s*(?:echo:)?\s*((?:{_NUM}\s+){{8}}{_NUM})\s*$")
_CMD_RE = re.compile(r"\b(M95[89])\b[^\n]*", re.IGNORECASE)
_SAMPLE_RE = re.compile(rf"Sample freq:\s*({_NUM})")
_ZV_RE = re.compile(
    rf"ZV tune: Maximum resonant gain:\s*({_NUM}) at frequency:\s*({_NUM}) damping ratio:\s*({_NUM})"
)


@dataclass
class Sweep:
    """Jedno rozmítání (výstup jednoho M959, nebo série M958)."""

    command: str | None = None
    sample_freq: float | None = None
    excitation_freq: np.ndarray = field(default_factory=lambda: np.empty(0))
    measurement_freq: np.ndarray = field(default_factory=lambda: np.empty(0))
    excitation: np.ndarray = field(default_factory=lambda: np.empty(0))  # m/s^2
    accel: np.ndarray = field(default_factory=lambda: np.empty((0, 3)))  # m/s^2, sloupce X Y Z
    gain: np.ndarray = field(default_factory=lambda: np.empty((0, 3)))  # sloupce X_gain Y_gain Z_gain
    zv_tune: dict | None = None
    messages: list[str] = field(default_factory=list)  # chyby a ostatní nedatové řádky
    meta: dict = field(default_factory=dict)  # z komentářů aplikace: firmware, buzeni, poloha, neuplne

    @property
    def freq(self) -> np.ndarray:
        return self.excitation_freq

    @property
    def excited_axis(self) -> str | None:
        if not self.command:
            return None
        m = re.search(r"M95[89]\s+([XYZ])", self.command, re.IGNORECASE)
        return m.group(1).upper() if m else None

    @property
    def chip_gain(self) -> np.ndarray:
        """Zesílení v měřené ose čipu. Na MK3.5 jsou sloupce X a Y shodné (accelerometer.h)."""
        return self.gain[:, 0]

    @property
    def z_column_gain(self) -> np.ndarray:
        """Sloupec Z: na MK3.5 směs 0,707·(osa1 + osa2) čipu, ne svislá osa."""
        return self.gain[:, 2]

    def axis_gain(self, axis: str) -> np.ndarray:
        """Zesílení ve směru osy tiskárny. MK4/MK3.9 měří X i Y zvlášť, na MK3.5 jsou oba sloupce stejné."""
        return self.gain[:, {"X": 0, "Y": 1}[axis.upper()]]

    @property
    def full_xyz(self) -> bool:
        """Akcelerometr dává tři nezávislé osy (MK4, MK3.9). MK3.5 čte jen jednu osu čipu."""
        return bool(len(self.gain)) and not self.x_equals_y(1e-6)

    def x_equals_y(self, tol: float = 1e-9) -> bool:
        return bool(len(self.gain)) and bool(np.all(np.abs(self.gain[:, 0] - self.gain[:, 1]) <= tol))


def parse_text(text: str) -> Sweep:
    sw = Sweep()
    rows: list[list[float]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(";"):
            # komentář aplikace, např. "; firmware: 9.2.0+17496" nebo "; buzeni: 1400"
            mm = re.match(r";\s*([a-z_]+):\s*(.*)$", line)
            if mm:
                sw.meta[mm.group(1)] = mm.group(2).strip()
            continue
        m = _DATA_RE.match(line)
        if m:
            rows.append([float(v) for v in m.group(1).split()])
            continue
        if sw.command is None:
            c = _CMD_RE.search(line)
            if c and not line.lower().startswith("echo:running"):
                sw.command = c.group(0).strip()
                continue
        m = _SAMPLE_RE.search(line)
        if m:
            sw.sample_freq = float(m.group(1))
            continue
        m = _ZV_RE.search(line)
        if m:
            sw.zv_tune = {
                "gain": float(m.group(1)),
                "frequency": float(m.group(2)),
                "damping_ratio": float(m.group(3)),
            }
            continue
        low = line.lower()
        if low.startswith(("echo:", "sending:", ">>>", "excitation_frequency", "ok", "busy:")):
            if "error" in low:
                sw.messages.append(line)
            continue
        sw.messages.append(line)
    if rows:
        a = np.asarray(rows, dtype=float)
        # Při opakovaném měření stejné frekvence (measure_repeat) bereme poslední hodnotu.
        _, last_idx = np.unique(a[::-1, 0], return_index=True)
        a = a[::-1][last_idx]
        a = a[np.argsort(a[:, 0])]
        sw.excitation_freq = a[:, 0]
        sw.measurement_freq = a[:, 1]
        sw.excitation = a[:, 2]
        sw.accel = a[:, 3:6]
        sw.gain = a[:, 6:9]
    return sw


def parse_file(path: str | Path) -> Sweep:
    return parse_text(Path(path).read_text(encoding="utf-8", errors="replace"))
