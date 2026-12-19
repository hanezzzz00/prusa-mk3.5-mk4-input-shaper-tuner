"""Validační věž: do nasliceovaného G-kódu (PrusaSlicer, textový .gcode) vloží M593 po pásmech výšky.

* Pásmo k začíná ve výšce start + k·band_height. Změna se vloží hned za značku změny vrstvy
  (;LAYER_CHANGE + ;Z:), tedy před první pohyb nové vrstvy. M593 ve firmwaru čeká na dojetí
  fronty pohybů (planner.synchronize), na stěně může být v místě změny malá značka.
* Kompenzace hmotnosti: všechny M74 se zakomentují a na začátek se vloží M74 W0, aby testované
  frekvence osy Y platily přesně.
* Firmware MK3.5 omezí frekvenci na 10–100 Hz (input_shaper_config.hpp), mimo rozsah to hlásíme.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import shapers as S

FW_FREQ_MIN, FW_FREQ_MAX = 10.0, 100.0
_Z_RE = re.compile(r"^;Z:\s*([-+]?\d+(?:\.\d+)?)")
_G1Z_RE = re.compile(r"^G[01]\b[^;]*\bZ([-+]?\d+(?:\.\d+)?)")
_M74_RE = re.compile(r"^\s*M74\b", re.IGNORECASE)


@dataclass
class AxisSetting:
    axis: str
    type: str
    freq: float

    @classmethod
    def parse(cls, text: str) -> "AxisSetting":
        """'X=EI@58' nebo 'Y=ZVD@48'"""
        m = re.fullmatch(r"\s*([XYxy])\s*=\s*([A-Za-z0-9_]+)\s*@\s*([\d.]+)\s*", text)
        if not m:
            raise ValueError(f"neplatné nastavení '{text}', čekám např. X=EI@58")
        kind = m.group(2).upper()
        if kind not in S.M593_TYPE:
            raise ValueError(f"neznámý typ {kind}, povolené: {', '.join(S.M593_TYPE)}")
        f = float(m.group(3))
        if not FW_FREQ_MIN <= f <= FW_FREQ_MAX:
            raise ValueError(f"{f} Hz je mimo rozsah firmwaru MK3.5 ({FW_FREQ_MIN:g}–{FW_FREQ_MAX:g} Hz)")
        return cls(m.group(1).upper(), kind, f)

    def gcode(self) -> str:
        return S.Shaper(self.type, self.freq).gcode(self.axis)

    def label(self) -> str:
        return f"{self.axis} {self.type} {self.freq:g} Hz"


@dataclass
class Band:
    index: int
    z_from: float
    z_to: float | None
    settings: list[AxisSetting]


@dataclass
class TowerPlan:
    start_z: float
    band_height: float
    fixed: list[AxisSetting]
    bands: list[Band] = field(default_factory=list)

    def band_for(self, z: float) -> int:
        k = int(math.floor((z - self.start_z) / self.band_height + 1e-6))
        return max(0, min(k, len(self.bands) - 1))


def make_plan(bands: list[list[AxisSetting]], start_z: float, band_height: float,
              fixed: list[AxisSetting] | None = None) -> TowerPlan:
    if not bands:
        raise ValueError("zadej aspoň jedno pásmo")
    if band_height <= 0:
        raise ValueError("výška pásma musí být > 0")
    plan = TowerPlan(start_z, band_height, fixed or [])
    for i, b in enumerate(bands):
        z0 = start_z + i * band_height if i else 0.0
        z1 = start_z + (i + 1) * band_height if i < len(bands) - 1 else None
        plan.bands.append(Band(i + 1, round(z0, 3), None if z1 is None else round(z1, 3), b))
    return plan


def sweep_bands(axis: str, kind: str, f_from: float, f_to: float, step: float) -> list[list[AxisSetting]]:
    n = int(round((f_to - f_from) / step)) + 1
    return [[AxisSetting.parse(f"{axis}={kind}@{f_from + i * step:g}")] for i in range(n)]


def _band_block(plan: TowerPlan, k: int) -> list[str]:
    b = plan.bands[k]
    rng = f"Z {b.z_from:g}–{b.z_to:g} mm" if b.z_to is not None else f"Z od {b.z_from:g} mm"
    out = [f"; ==== IS TOWER: pásmo {b.index} ({rng}): " + ", ".join(s.label() for s in b.settings)]
    out += [s.gcode() + f" ; pásmo {b.index}" for s in b.settings]
    out.append(f"M117 IS pasmo {b.index}")
    return out


def apply(gcode: str, plan: TowerPlan) -> tuple[str, dict]:
    """Vrátí upravený G-kód a statistiku."""
    if gcode.startswith("GCDE"):
        raise ValueError("binární .bgcode není podporovaný: v PrusaSliceru vypni binární G-kód a exportuj znovu")
    lines = gcode.splitlines()
    out: list[str] = []
    header = [
        "; ==== IS TOWER (MK3.5 Input Shaper Tuner) ====",
        f"; start {plan.start_z:g} mm, pásmo {plan.band_height:g} mm, pásem {len(plan.bands)}",
        "M74 W0 ; kompenzace hmotnosti: hmotnost 0 g po celý tisk (frekvence Y platí přesně)",
    ] + [s.gcode() + " ; pevné nastavení" for s in plan.fixed] + _band_block(plan, 0)
    stats = {"layers": 0, "changes": 1, "m74_removed": 0, "max_z": 0.0, "bands_reached": 1}
    inserted_header = False
    current = 0
    pending_layer = False
    for line in lines:
        s = line.strip()
        if _M74_RE.match(s):
            out.append("; [IS TOWER vypnuto] " + line)
            stats["m74_removed"] += 1
            continue
        if not inserted_header and (s.startswith(";LAYER_CHANGE") or _G1Z_RE.match(s)):
            out += header
            inserted_header = True
        if s.startswith(";LAYER_CHANGE"):
            pending_layer = True
            stats["layers"] += 1
            out.append(line)
            continue
        m = _Z_RE.match(s)
        if m and pending_layer:
            pending_layer = False
            z = float(m.group(1))
            stats["max_z"] = max(stats["max_z"], z)
            out.append(line)
            k = plan.band_for(z)
            if k != current:
                current = k
                out += _band_block(plan, k)
                stats["changes"] += 1
                stats["bands_reached"] = max(stats["bands_reached"], k + 1)
            continue
        out.append(line)
    if not inserted_header:
        raise ValueError("v G-kódu není žádná změna vrstvy ani pohyb v Z")
    if stats["layers"] == 0:
        raise ValueError("nenašel jsem značky ;LAYER_CHANGE / ;Z: (PrusaSlicer je vkládá vždy)")
    out += ["; ==== IS TOWER konec: nastavení platí do restartu tiskárny, restart vrátí hodnoty z EEPROM ===="]
    return "\n".join(out) + "\n", stats


def schedule(plan: TowerPlan) -> dict:
    return {
        "start_z": plan.start_z,
        "band_height": plan.band_height,
        "fixed": [asdict(s) for s in plan.fixed],
        "bands": [{"index": b.index, "z_from": b.z_from, "z_to": b.z_to,
                   "settings": [asdict(s) for s in b.settings], "label": ", ".join(s.label() for s in b.settings)}
                  for b in plan.bands],
    }


def write_tower(src: Path, dst: Path, plan: TowerPlan) -> dict:
    text = src.read_bytes()
    if text[:4] == b"GCDE":
        raise ValueError("binární .bgcode není podporovaný: v PrusaSliceru vypni binární G-kód a exportuj znovu")
    new, stats = apply(text.decode("utf-8", errors="replace"), plan)
    dst.write_text(new, encoding="utf-8")
    sch = schedule(plan) | {"source": src.name, "output": dst.name, "stats": stats}
    dst.with_suffix(".rozvrh.json").write_text(json.dumps(sch, ensure_ascii=False, indent=2), encoding="utf-8")
    return sch
