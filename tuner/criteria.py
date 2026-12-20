"""Kritéria vyhodnocení: akcelerace z tiskového profilu a třídy vyhlazení.

Vyhlazení rohů se hodnotí při akceleraci VNĚJŠÍCH perimetrů z tiskového profilu (PrusaSlicer:
external_perimeter_acceleration). Limity stroje (machine_max_acceleration_x/y, M201) jsou jen horní strop.
Výplň a přejezdy se na povrchu neprojeví, proto se nehodnotí.

Pokud PrusaSlicer na PC není, použijí se tovární profily Prusa (PrusaResearch.ini 2.5.19, tryska 0.4):
  MK3.5:  stroj 4000 (tichý režim 2500); 0.20mm SPEED vnější perimetry 3000, 0.15mm SPEED 2500, STRUCTURAL 1500
  MK4/S:  stroj 4000 (tichý režim 2500); 0.20mm SPEED vnější perimetry 4000, 0.15mm SPEED 2500, STRUCTURAL 1500
"""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import pick


# ---------------------------------------------------------------------------
# Třídy vyhlazení (mm při akceleraci vnějších perimetrů)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SmoothingClass:
    key: str
    limit: float | None  # horní mez třídy (None = bez meze)
    search: float  # mez, do které se hledá nejlepší filtr třídy
    cs: str
    en: str
    desc_cs: str
    desc_en: str

    @property
    def name(self) -> str:
        return pick(self.cs, self.en)

    @property
    def short(self) -> str:
        return self.name.split()[0]

    @property
    def desc(self) -> str:
        return pick(self.desc_cs, self.desc_en)

    @property
    def range_text(self) -> str:
        from .i18n import num

        return f"≤ {num(self.limit)} mm" if self.limit else f"> {num(CLASSES[-2].limit)} mm"


CLASSES: list[SmoothingClass] = [
    SmoothingClass("jemny", 0.10, 0.10, "Jemný input shaper", "Gentle input shaper",
                   "vyhlazení prakticky nerozeznatelné", "smoothing practically indistinguishable"),
    SmoothingClass("vyvazeny", 0.20, 0.20, "Vyvážený input shaper", "Balanced input shaper",
                   "mírné zakulacení ostrých rohů, pro běžné tisky v pořádku",
                   "slight rounding of sharp corners, fine for common prints"),
    SmoothingClass("agresivni", None, 0.30, "Agresivní input shaper", "Aggressive input shaper",
                   "znatelné zaoblení rohů a jemných detailů, nejsilnější potlačení vibrací",
                   "noticeable rounding of corners and fine details, strongest vibration suppression"),
]
CLASS = {c.key: c for c in CLASSES}
DEFAULT_PREFERENCE = "vyvazeny"


def class_of(smoothing_mm: float) -> SmoothingClass:
    for c in CLASSES:
        if c.limit is not None and smoothing_mm <= c.limit + 1e-9:
            return c
    return CLASSES[-1]


def preference(key: str | None) -> SmoothingClass:
    return CLASS.get(key or DEFAULT_PREFERENCE, CLASS[DEFAULT_PREFERENCE])


# ---------------------------------------------------------------------------
# Profily akcelerace
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Criteria:
    key: str
    name: str
    print_accel: float  # akcelerace vnějších perimetrů (už oříznutá stropem stroje); podle ní se hodnotí vyhlazení
    perimeter_accel: float  # akcelerace vnějších perimetrů z profilu (před oříznutím)
    target_smoothing: float = 0.20  # mm, mez zvolené třídy (výchozí Vyvážený)
    accel_margin: float = 1.0
    masses: tuple[float, ...] = (100.0, 300.0)  # typické hmotnosti výtisků pro M74 (g)
    note: str = ""
    infill_accel: float = 0.0  # nejvyšší akcelerace výplně, jen pro informaci
    machine_accel: float = 0.0  # strop stroje (machine_max_acceleration_x/y), 0 = neznámý

    def to_json(self) -> dict:
        return {"key": self.key, "name": self.name, "print_accel": self.print_accel,
                "perimeter_accel": self.perimeter_accel, "target_smoothing": self.target_smoothing,
                "accel_margin": self.accel_margin, "masses": list(self.masses), "infill_accel": self.infill_accel,
                "machine_accel": self.machine_accel}


PRESETS: dict[str, Criteria] = {
    "mk35_speed": Criteria("mk35_speed", "MK3.5 – profily SPEED (výchozí)", 3000, 3000, infill_accel=4000,
                           machine_accel=4000,
                           note="Tovární profil 0.20mm SPEED: vnější perimetry 3000 mm/s², strop stroje 4000 mm/s²."),
    "mk35_structural": Criteria("mk35_structural", "MK3.5 – profily STRUCTURAL", 1500, 1500, infill_accel=4000,
                                machine_accel=4000,
                                note="Tovární profil STRUCTURAL: vnější perimetry 1500 mm/s², strop stroje 4000 mm/s²."),
    "mk35_stealth": Criteria("mk35_stealth", "MK3.5 – tichý režim (stealth)", 2500, 3000, machine_accel=2500,
                             note="Strop stroje v tichém režimu 2500 mm/s² omezí vnější perimetry profilu SPEED."),
    "klipper": Criteria("klipper", "Obecné (jako Klipper)", 4000, 4000, machine_accel=4000,
                        note="Bez vazby na profil: vnější perimetry 4000 mm/s²."),
}
PRESETS_MK4: dict[str, Criteria] = {
    "mk4_speed": Criteria("mk4_speed", "MK4/MK4S – profily SPEED (výchozí)", 4000, 4000, infill_accel=4000,
                          machine_accel=4000,
                          note="Tovární profil 0.20mm SPEED: vnější perimetry 4000 mm/s², strop stroje 4000 mm/s²."),
    "mk4_structural": Criteria("mk4_structural", "MK4/MK4S – profily STRUCTURAL", 1500, 1500, infill_accel=4000,
                               machine_accel=4000,
                               note="Tovární profil STRUCTURAL: vnější perimetry 1500 mm/s², strop stroje 4000 mm/s²."),
    "mk4_stealth": Criteria("mk4_stealth", "MK4/MK4S – tichý režim (stealth)", 2500, 4000, machine_accel=2500,
                            note="Strop stroje v tichém režimu 2500 mm/s² omezí vnější perimetry profilu SPEED."),
}

DEFAULT = "mk35_speed"
DEFAULT_MK4 = "mk4_speed"

# Tovární nastavení input shaperu (Prusa-Firmware-Buddy, input_shaper_config.hpp: axis_x/y_default)
FACTORY_SHAPER: dict[str, dict[str, tuple[str, float]]] = {
    "mk35": {"X": ("MZV", 50.7), "Y": ("MZV", 40.6)},
    "mk4": {"X": ("MZV", 50.7), "Y": ("MZV", 40.6)},
}


def presets_for(model: str = "mk35") -> dict[str, Criteria]:
    if model == "mk4" and PRESETS_MK4:
        return {**PRESETS_MK4, "klipper": PRESETS["klipper"]}
    return PRESETS


def get(key: str | None, model: str = "mk35") -> Criteria:
    ps = presets_for(model)
    default = DEFAULT_MK4 if model == "mk4" and DEFAULT_MK4 in ps else DEFAULT
    return ps.get(key or default, ps[default])
