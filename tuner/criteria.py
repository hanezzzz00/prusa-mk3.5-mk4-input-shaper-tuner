"""Kritéria vyhodnocení podle tiskových profilů MK3.5.

Hodnoty z PrusaSlicer vendor profilu PrusaResearch.ini 2.5.19 (MK3.5 & MK3.5S, tryska 0.4):
  stroj: machine_max_acceleration_x/y/extruding/travel = 4000 (stealth 2500), jerk 8
  0.20mm SPEED:      perimetry 3000, vnější perimetry 3000, výplň 4000, plné 3000, horní 1500, přejezdy 4000
  0.15mm SPEED:      perimetry 3000, vnější 2500, výplň 4000
  0.20mm STRUCTURAL: perimetry 2500, vnější 1500, výplň 4000
Žádný profil nenastavuje M593 ani M74, platí tedy shaper uložený ve firmwaru.

Co z toho plyne pro hodnocení:
* shaper musí unést nejvyšší akceleraci, kterou profil použije (výplň a přejezdy, strop stroje),
  při cílovém vyhlazení 0,12 mm. Strop stroje je pevný (M201), proto rezerva jen 5 %.
* na vzhled má vliv hlavně vyhlazení při akceleraci vnějších perimetrů.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Criteria:
    key: str
    name: str
    print_accel: float  # akcelerace viditelných ploch (vnější perimetry, horní plochy), podle ní se hlídá vyhlazení
    perimeter_accel: float  # akcelerace vnějších perimetrů (pro informaci o vyhlazení)
    target_smoothing: float = 0.12  # mm
    accel_margin: float = 1.05
    masses: tuple[float, ...] = (100.0, 300.0)  # typické hmotnosti výtisků pro M74 (g)
    note: str = ""
    infill_accel: float = 0.0  # nejvyšší akcelerace vnitřní extruze (výplň), jen pro informaci; přejezdy se nepočítají

    def to_json(self) -> dict:
        return {"key": self.key, "name": self.name, "print_accel": self.print_accel,
                "perimeter_accel": self.perimeter_accel, "target_smoothing": self.target_smoothing,
                "accel_margin": self.accel_margin, "masses": list(self.masses), "infill_accel": self.infill_accel}


PRESETS: dict[str, Criteria] = {
    "mk35_speed": Criteria("mk35_speed", "MK3.5 – profily SPEED (výchozí)", 3000, 3000, infill_accel=4000,
                           note="0.15/0.20mm SPEED: vnější perimetry 2500–3000 mm/s², výplň 4000 mm/s². Vyhlazení se "
                                "hlídá při akceleraci viditelných ploch, výplň a přejezdy ho na povrchu neovlivní."),
    "mk35_structural": Criteria("mk35_structural", "MK3.5 – profily STRUCTURAL", 1500, 1500, infill_accel=4000,
                                note="Vnější perimetry 1500 mm/s², výplň 4000 mm/s²."),
    "mk35_stealth": Criteria("mk35_stealth", "MK3.5 – tichý režim (stealth)", 2500, 1500,
                             note="Strop stroje v tichém režimu 2500 mm/s²."),
    "klipper": Criteria("klipper", "Obecné (jako Klipper)", 4000, 4000, accel_margin=1.1,
                        note="Bez vazby na profil: akcelerace tisku 4000 mm/s² s rezervou 10 %."),
}
# MK4 / MK4S (experimentální). PrusaResearch.ini 2.5.19, MK4IS a MK4S mají stejné hodnoty:
#   stroj: machine_max_acceleration_x/y/extruding/travel = 4000 (stealth 2500), jerk 8
#   0.20mm SPEED:      perimetry i vnější perimetry 4000, výplň 4000, přejezdy 4000
#   0.15mm SPEED:      perimetry 3500, vnější 2500, výplň 4000
#   0.20mm STRUCTURAL: perimetry 2500, vnější 1500, výplň 4000
#   Před každou vrstvou M201 X/Y klesá podle hmotnosti výtisku ze 4000 (0 g) na 2500 (od 1400 g), M74 W<hmotnost>.
PRESETS_MK4: dict[str, Criteria] = {
    "mk4_speed": Criteria("mk4_speed", "MK4/MK4S – profily SPEED (výchozí)", 4000, 4000,
                          note="0.15/0.20mm SPEED: výplň a přejezdy 4000 mm/s², vnější perimetry 2500–4000 mm/s². "
                               "U těžkých výtisků slicer snižuje strop až na 2500 mm/s²."),
    "mk4_structural": Criteria("mk4_structural", "MK4/MK4S – profily STRUCTURAL", 1500, 1500, infill_accel=4000,
                               note="Výplň 4000 mm/s², vnější perimetry 1500 mm/s²."),
    "mk4_stealth": Criteria("mk4_stealth", "MK4/MK4S – tichý režim (stealth)", 2500, 1500,
                            note="Strop stroje v tichém režimu 2500 mm/s²."),
}

DEFAULT = "mk35_speed"
DEFAULT_MK4 = "mk4_speed"


def presets_for(model: str = "mk35") -> dict[str, Criteria]:
    if model == "mk4" and PRESETS_MK4:
        return {**PRESETS_MK4, "klipper": PRESETS["klipper"]}
    return PRESETS


def get(key: str | None, model: str = "mk35") -> Criteria:
    ps = presets_for(model)
    default = DEFAULT_MK4 if model == "mk4" and DEFAULT_MK4 in ps else DEFAULT
    return ps.get(key or default, ps[default])
