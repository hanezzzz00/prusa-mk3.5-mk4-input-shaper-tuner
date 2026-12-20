"""Načtení akcelerací z PrusaSliceru nainstalovaného na tomto PC (jen čtení).

Hledá %APPDATA%/PrusaSlicer: PrusaSlicer.ini (vybrané presety), print/*.ini (uživatelské presety)
a vendor/PrusaResearch.ini (systémové presety s dědičností přes `inherits`).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

KEYS = ("default_acceleration", "perimeter_acceleration", "external_perimeter_acceleration", "infill_acceleration",
        "solid_infill_acceleration", "top_solid_infill_acceleration", "bridge_acceleration", "travel_acceleration",
        "first_layer_acceleration")
MACHINE = ("machine_max_acceleration_x", "machine_max_acceleration_y", "machine_max_acceleration_extruding",
           "machine_max_acceleration_travel")


def config_dir() -> Path | None:
    for base in (os.environ.get("APPDATA"), str(Path.home() / ".config"), str(Path.home() / "Library/Application Support")):
        if base and (Path(base) / "PrusaSlicer").is_dir():
            return Path(base) / "PrusaSlicer"
    return None


def _read_flat(path: Path) -> dict[str, str]:
    out = {}
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", ln)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def _read_sections(path: Path) -> dict[str, dict[str, str]]:
    secs: dict[str, dict[str, str]] = {}
    cur = None
    for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            cur = secs.setdefault(s[1:-1], {})
        elif cur is not None:
            m = re.match(r"([A-Za-z0-9_]+)\s*=\s*(.*)$", s)
            if m:
                cur[m.group(1)] = m.group(2).strip()
    return secs


def _resolve(kind: str, name: str, vendor: dict, depth: int = 0) -> dict[str, str]:
    sec = vendor.get(f"{kind}:{name}")
    if sec is None or depth > 20:
        return {}
    out: dict[str, str] = {}
    for parent in [p.strip() for p in sec.get("inherits", "").split(";") if p.strip()]:
        out.update(_resolve(kind, parent, vendor, depth + 1))
    out.update({k: v for k, v in sec.items() if k != "inherits"})
    return out


def _num(v: str | None) -> float | None:
    if not v:
        return None
    m = re.match(r"[-\d.]+", v.split(",")[0])
    return float(m.group(0)) if m else None


@dataclass
class SlicerProfile:
    print_name: str
    printer_name: str
    accels: dict[str, float]
    machine: dict[str, float]

    @property
    def machine_cap(self) -> float | None:
        """Strop stroje při tisku: M201 X/Y z profilu tiskárny (machine_max_acceleration_x/_y)."""
        xy = [x for k in ("machine_max_acceleration_x", "machine_max_acceleration_y") if (x := self.machine.get(k))]
        return min(xy) if xy else None

    def _cap(self, v: float) -> float:
        cap = self.machine_cap
        return min(v, cap) if cap else v

    @property
    def max_print_accel(self) -> float:
        """Nejvyšší akcelerace extruze (bez přejezdů a první vrstvy), jen pro informaci."""
        vals = [v for k, v in self.accels.items() if k not in ("first_layer_acceleration", "travel_acceleration") and v]
        return self._cap(max(vals) if vals else 4000.0)

    @property
    def visible_accel(self) -> float:
        """Akcelerace vnějších perimetrů oříznutá stropem stroje. Podle ní se hodnotí vyhlazení rohů."""
        return self._cap(self.perimeter_accel) if self.perimeter_accel else self.max_print_accel

    @property
    def perimeter_accel(self) -> float:
        return (self.accels.get("external_perimeter_acceleration") or self.accels.get("perimeter_acceleration")
                or self.accels.get("default_acceleration") or 0.0)


def _preset(kind: str, name: str, base: Path, vendor: dict) -> dict[str, str]:
    user = base / kind / f"{name}.ini"
    if user.exists():
        d = _read_flat(user)
        par = d.get("inherits", "")
        out = _resolve(kind, par, vendor) if par else {}
        out.update(d)
        return out
    return _resolve(kind, name, vendor)


def load_selected(base: Path | None = None) -> SlicerProfile | None:
    base = base or config_dir()
    if not base or not (base / "PrusaSlicer.ini").exists():
        return None
    ini = _read_sections(base / "PrusaSlicer.ini")
    pres = ini.get("presets", {})
    vendor_path = base / "vendor" / "PrusaResearch.ini"
    vendor = _read_sections(vendor_path) if vendor_path.exists() else {}
    pname, prname = pres.get("print", ""), pres.get("printer", "")
    p = _preset("print", pname, base, vendor)
    pr = _preset("printer", prname, base, vendor)
    if not p:
        return None
    acc = {k: v for k in KEYS if (v := _num(p.get(k))) is not None}
    mach = {k: v for k in MACHINE if (v := _num(pr.get(k))) is not None}
    return SlicerProfile(pname, prname, acc, mach)


def matches_model(sp: SlicerProfile, model: str) -> bool:
    n = sp.printer_name.upper()
    if model == "mk4":
        return "MK4" in n or "MK3.9" in n
    return "MK3.5" in n


def criteria_from(sp: SlicerProfile):
    from .criteria import Criteria

    cap = sp.machine_cap
    ext = sp.perimeter_accel or 3000
    capped = cap is not None and ext > cap + 0.5
    note = (f"Tiskárna „{sp.printer_name}“. Vnější perimetry {ext:.0f} mm/s²"
            + (f", strop stroje {cap:.0f} mm/s²" if cap else "")
            + (" (omezí vnější perimetry)." if capped else "."))
    return Criteria("prusaslicer", f"Z PrusaSliceru: {sp.print_name}", sp.visible_accel, ext,
                    infill_accel=sp.max_print_accel, machine_accel=cap or 0.0, note=note)
