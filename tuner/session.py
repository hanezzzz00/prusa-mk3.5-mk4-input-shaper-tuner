"""Uložení měření z aplikace do složky projektu (raw výstupy + project.json)."""
from __future__ import annotations

from .i18n import pick

import json
from datetime import datetime
from pathlib import Path

from .printer import ShaperBackup
from .tests_matrix import Position, TestDef

def factory_compare(model: str = "mk35") -> dict:
    from .criteria import FACTORY_SHAPER

    fac = FACTORY_SHAPER.get(model, FACTORY_SHAPER["mk35"])
    return {"Tovární": {ax: [t, f] for ax, (t, f) in fac.items()}}


DEFAULT_COMPARE = factory_compare("mk35")


def new_session_dir(base: Path) -> Path:
    d = base / datetime.now().strftime("%Y-%m-%d_%H%M")
    d.mkdir(parents=True, exist_ok=True)
    return d


def raw_name(test: TestDef, position: Position | None) -> str:
    return f"test_{test.id}.txt" if position is None else f"test_{test.id}_{position.slug}.txt"


def save_raw(folder: Path, test: TestDef, text: str, position: Position | None = None) -> Path:
    p = folder / raw_name(test, position)
    p.write_text(text, encoding="utf-8")
    return p


def write_project(folder: Path, tests: list[TestDef], printer_label: str, print_accel: float, smoothing: float,
                  backup: ShaperBackup | None, positions: list[Position] | None = None,
                  firmware: str = "", criteria=None, sensor_note: str = "", model: str = "mk35",
                  machine_accel: float = 0.0, preference: str = "vyvazeny") -> Path:
    compare = {}
    if backup:
        cur = {}
        for a in (backup.x, backup.y):
            if a.type:
                cur[a.axis] = [a.type, round(a.freq, 2)]
        if cur:
            compare["Původní v tiskárně"] = cur
    compare.update(factory_compare(model))
    cfg = {
        "name": pick(f"Měření {datetime.now().strftime('%d. %m. %Y %H:%M').lstrip('0')}",
                     f"Measurement {datetime.now().strftime('%Y-%m-%d %H:%M')}"),
        "printer": printer_label,
        "firmware": firmware,
        "sensor_note": sensor_note,
        "criteria": criteria.name if criteria else "",
        "model": model,
        "preference": preference,
        "machine_accel": (getattr(criteria, "machine_accel", 0) if criteria else 0) or machine_accel or 0,
        "accel_margin": criteria.accel_margin if criteria else 1.0,
        "perimeter_accel": criteria.perimeter_accel if criteria else 0,
        "infill_accel": getattr(criteria, "infill_accel", 0) if criteria else 0,
        "print_accel": print_accel,
        "target_smoothing": smoothing,
        "typical_print_mass_g": list(criteria.masses) if criteria else [100, 300],
        "weight_adjust_y": ({"frequency_delta": backup.weight_adjust[0], "mass_limit": backup.weight_adjust[1]}
                            if backup and backup.weight_adjust else {"frequency_delta": 0, "mass_limit": 0}),
        "compare": compare,
        "tests": [
            {"id": t.id, "file": raw_name(t, pos), "excited_axis": t.excited_axis,
             "sensor_location": t.sensor_location, "sensor_direction": t.sensor_direction,
             **({"position": pos.to_json()} if pos else {})}
            for t in tests for pos in (positions or [None]) if (folder / raw_name(t, pos)).exists()
        ],
    }
    p = folder / "project.json"
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return p
