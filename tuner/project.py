"""Popis měřicího projektu: které testy, kde byl senzor, jak byl natočený."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .parse import Sweep, parse_file


@dataclass
class TestRun:
    id: str
    file: str
    excited_axis: str  # "X" | "Y"
    sensor_location: str  # "hlava" | "podlozka"
    sensor_direction: str  # "X" | "Y" – směr měřené osy čipu (MK3.5); "XY" = tříosý senzor (MK4)
    weight: float = 1.0
    note: str = ""
    position: dict | None = None  # {"name", "x", "y", "z"}; None = střed (M959 bez D)
    sweep: Sweep | None = None

    @property
    def position_name(self) -> str:
        return self.position["name"] if self.position else "střed"

    @property
    def direct(self) -> bool:
        """Přímý test: senzor sedí na díle, který motor přímo pohání (X → hlava, Y → podložka),
        a měří ve směru buzení. Jen tady je v zesílení obsažen pohyb motoru (G ≈ 1 na nízkých frekvencích)."""
        moving = {"X": "hlava", "Y": "podlozka"}.get(self.excited_axis.upper())
        return self.excited_axis.upper() in self.sensor_direction.upper() and self.sensor_location == moving

    @property
    def xyz(self) -> bool:
        return self.sensor_direction.upper() == "XY" or bool(self.sweep and self.sweep.full_xyz)

    def main_gain(self):
        """Zesílení v hlavním měřeném směru: osa buzení (MK4) nebo měřená osa čipu (MK3.5)."""
        sw = self.sweep
        return sw.axis_gain(self.excited_axis) if self.xyz else sw.chip_gain

    def describe(self) -> str:
        return (f"test {self.id}: buzení {self.excited_axis}, senzor {self.sensor_location} směr {self.sensor_direction}, "
                f"poloha {self.position_name}")


@dataclass
class Project:
    path: Path
    name: str
    printer: str = ""
    print_accel: float = 3000.0  # mm/s², akcelerace vnějších perimetrů z profilu (oříznutá stropem stroje)
    target_smoothing: float = 0.20  # mez zvolené třídy vyhlazení (informace, třídy viz criteria.CLASSES)
    accel_margin: float = 1.0  # rezerva max. akcelerace shaperu nad akcelerací vnějších perimetrů
    perimeter_accel: float = 0.0  # akcelerace vnějších perimetrů z profilu před oříznutím, 0 = neuvedeno
    machine_accel: float = 0.0  # strop stroje (M201 / machine_max_acceleration), 0 = neznámý
    preference: str = "vyvazeny"  # zvolená třída vyhlazení: jemny | vyvazeny | agresivni
    model: str = ""  # mk35 | mk4 (prázdné = odhad z názvu tiskárny)
    infill_accel: float = 0.0  # nejvyšší akcelerace výplně (informace), 0 = neuvedeno
    typical_print_mass_g: list[float] = field(default_factory=lambda: [100.0, 300.0])
    weight_adjust_y: dict = field(default_factory=lambda: {"frequency_delta": -20.0, "mass_limit": 800.0})
    z_column_weight: float = 0.0  # váha odhadu druhé osy čipu u křížových testů (odhad je hrubý, výchozí vypnuto)
    z_column_weight_direct: float = 0.0  # totéž u přímých testů (odhad je tam nespolehlivý)
    current: dict = field(default_factory=dict)  # aktuální/srovnávací nastavení
    firmware: str = ""  # verze z M115 (prázdné = neznámá)
    sensor_note: str = ""  # volitelná poznámka, kde byl senzor upevněný
    criteria: str = ""  # název profilu kritérií (např. "MK3.5 – PrusaSlicer")
    tests: list[TestRun] = field(default_factory=list)

    @classmethod
    def load(cls, project_json: str | Path) -> "Project":
        p = Path(project_json)
        cfg = json.loads(p.read_text(encoding="utf-8"))
        base = p.parent
        tests = []
        for t in cfg["tests"]:
            tr = TestRun(
                id=str(t["id"]),
                file=t["file"],
                excited_axis=t["excited_axis"].upper(),
                sensor_location=t["sensor_location"],
                sensor_direction=t["sensor_direction"].upper(),
                weight=float(t.get("weight", 1.0)),
                note=t.get("note", ""),
                position=t.get("position"),
            )
            fp = Path(tr.file)
            if not fp.is_absolute():
                fp = (base / fp).resolve()
            tr.sweep = parse_file(fp)
            ax = tr.sweep.excited_axis
            if ax and ax != tr.excited_axis:
                raise ValueError(f"{tr.describe()}: soubor obsahuje příkaz pro osu {ax}")
            tests.append(tr)
        return cls(
            path=base,
            name=cfg.get("name", base.name),
            printer=cfg.get("printer", ""),
            print_accel=float(cfg.get("print_accel", 3000.0)),
            target_smoothing=float(cfg.get("target_smoothing", 0.20)),
            accel_margin=float(cfg.get("accel_margin", 1.0)),
            perimeter_accel=float(cfg.get("perimeter_accel", 0.0)),
            machine_accel=float(cfg.get("machine_accel", 0.0)),
            preference=cfg.get("preference", "vyvazeny"),
            model=cfg.get("model", ""),
            infill_accel=float(cfg.get("infill_accel", 0.0)),
            typical_print_mass_g=list(cfg.get("typical_print_mass_g", [100.0, 300.0])),
            weight_adjust_y=cfg.get("weight_adjust_y", {"frequency_delta": -20.0, "mass_limit": 800.0}),
            z_column_weight=float(cfg.get("z_column_weight", 0.0)),
            z_column_weight_direct=float(cfg.get("z_column_weight_direct", 0.0)),
            current=cfg.get("compare", {}),
            firmware=cfg.get("firmware", ""),
            sensor_note=cfg.get("sensor_note", ""),
            criteria=cfg.get("criteria", ""),
            tests=tests,
        )

    @property
    def printer_model(self) -> str:
        if self.model:
            return self.model
        n = self.printer.upper()
        return "mk4" if ("MK4" in n or "MK3.9" in n) else "mk35"

    def fw_profile(self, t: TestRun | None = None):
        from .firmware import profile

        fw = (t.sweep.meta.get("firmware") if t and t.sweep else None) or self.firmware
        if not fw:
            fw = next((x.sweep.meta.get("firmware") for x in self.tests if x.sweep and x.sweep.meta.get("firmware")), "")
        return profile(fw or None)

    def tests_for(self, axis: str) -> list[TestRun]:
        return [t for t in self.tests if t.excited_axis == axis.upper()]

    def positions_for(self, axis: str) -> list[str]:
        out: list[str] = []
        for t in self.tests_for(axis):
            if t.position_name not in out:
                out.append(t.position_name)
        return out

    def test_ids_for(self, axis: str) -> list[str]:
        out: list[str] = []
        for t in self.tests_for(axis):
            if t.id not in out:
                out.append(t.id)
        return out
