"""Matice testů 1–7 (podklady, kap. 3) a režimy měření."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TestDef:
    id: str
    excited_axis: str
    sensor_location: str  # hlava | podlozka
    sensor_direction: str  # X | Y; "XY" = tříosý senzor (MK4)
    mount: str  # pokyn k montáži
    purpose: str

    @property
    def direct(self) -> bool:
        moving = {"X": "hlava", "Y": "podlozka"}[self.excited_axis]
        return self.excited_axis in self.sensor_direction and self.sensor_location == moving

    @property
    def expected_low_gain(self) -> str:
        return "asi 1 (díl kopíruje pohyb motoru)" if self.direct else "blízko 0 (díl se s motorem nehýbe)"

    @property
    def loc_label(self) -> str:
        return "hlava" if self.sensor_location == "hlava" else "podložka"

    def short(self) -> str:
        """Krátký popis bez čísla: „Hlava · buzení X“."""
        return f"{self.loc_label.capitalize()} · buzení {self.excited_axis}" + ("" if self.direct else " · kolmo")

    def title(self) -> str:
        d = "" if self.sensor_direction == "XY" else f", senzor ve směru {self.sensor_direction}"
        return f"{self.short()}{d} (typ testu {self.id})"

    def explanation(self) -> str:
        """Co test měří a jak číst výsledek (zobrazí se v průvodci)."""
        what = {"hlava": "hlavy (extruderu)", "podlozka": "podložky"}[self.sensor_location]
        if self.direct:
            return (f"Přímý test: motor osy {self.excited_axis} kmitá na jednotlivých frekvencích a senzor měří pohyb {what} "
                    f"ve stejném směru. Zesílení 1 znamená, že díl jen kopíruje motor. Špička nad 1 je rezonance, "
                    f"kterou má input shaper osy {self.excited_axis} potlačit. Tohle je hlavní podklad pro doporučení.")
        return (f"Křížový test: budí se osa {self.excited_axis}, ale senzor měří {what} v jiném směru. Zjišťuje, jestli se "
                f"kmitání přenáší napříč (rám, převislý motor, vůle). Zesílení blízko 0 je v pořádku. Špičky nad 1 "
                f"se při výběru shaperu osy {self.excited_axis} berou v úvahu, slabší se ignorují jako šum.")


TESTS = {
    "1": TestDef("1", "X", "hlava", "X", "Senzor na hlavě (extruderu) v oficiálním směru: měřená osa čipu míří ve směru X.",
                 "hlavní rezonance osy X"),
    "6": TestDef("6", "Y", "hlava", "X", "Senzor nech na hlavě, jak je (směr X). Budí se ale osa Y.",
                 "kývání hlavy od pohybu podložky"),
    "5": TestDef("5", "X", "hlava", "Y", "Senzor na hlavě otoč o 90°, aby měřená osa čipu mířila ve směru Y.",
                 "kývání hlavy přes převislý motor extruderu"),
    "3": TestDef("3", "Y", "hlava", "Y", "Senzor nech na hlavě otočený (směr Y). Budí se osa Y.",
                 "kmitá hlava od pohybu podložky?"),
    "4": TestDef("4", "X", "podlozka", "X", "Senzor přesuň na podložku (jazýček mezi plát a podložku) otočený tak, aby měřil ve směru X.",
                 "přenáší se kmitání osy X na podložku?"),
    "2": TestDef("2", "Y", "podlozka", "Y", "Senzor na podložce v oficiálním směru: měřená osa čipu míří ve směru Y.",
                 "hlavní rezonance podložky (osa Y)"),
    "7": TestDef("7", "X", "podlozka", "Y", "Senzor nech na podložce ve směru Y. Budí se osa X.",
                 "rozkmitá pohyb hlavy podložku přes rám?"),
}

# Pořadí s co nejmenším přendáváním senzoru: hlava X (1, 6), hlava Y (5, 3), podložka X (4), podložka Y (2, 7)
ORDER = ["1", "6", "5", "3", "4", "2", "7"]

MODES = {
    "rychly": ("Rychlý (2 testy: hlava X, podložka Y)", ["1", "2"]),
    "standard": ("Standardní (3 testy: + hlava při buzení Y) – doporučeno", ["1", "6", "2"]),
    "dukladny": ("Důkladný (všech 7 typů testů)", ORDER),
}


# ---------------------------------------------------------------------------
# MK4 / MK4S / MK3.9 (experimentální): tříosý akcelerometr, změří směr buzení i kolmý směr naráz,
# takže se senzor neotáčí. Montáž podle návodu Prusa: X zespodu na topný blok, Y mezi plát a podložku.
# ---------------------------------------------------------------------------
TESTS_MK4 = {
    "1": TestDef("1", "X", "hlava", "XY", "Akcelerometr na hlavě: nasaď ho zespodu na topný blok podle návodu Prusa, "
                 "kabel veď volně.", "hlavní rezonance osy X a kývání hlavy ve směru Y"),
    "3": TestDef("3", "Y", "hlava", "XY", "Akcelerometr nech na hlavě (topný blok). Budí se ale osa Y.",
                 "kmitá hlava od pohybu podložky přes rám?"),
    "4": TestDef("4", "X", "podlozka", "XY", "Akcelerometr přesuň na podložku: jazýček mezi plát a podložku, "
                 "v orientaci podle návodu Prusa. Budí se osa X.", "přenáší se kmitání osy X na podložku?"),
    "2": TestDef("2", "Y", "podlozka", "XY", "Akcelerometr nech na podložce (mezi plátem a podložkou).",
                 "hlavní rezonance podložky (osa Y) a její boční kmitání"),
}
ORDER_MK4 = ["1", "3", "4", "2"]
MODES_MK4 = {
    "rychly": ("Rychlý (2 testy: hlava X, podložka Y)", ["1", "2"]),
    "standard": ("Standardní (3 testy: + hlava při buzení Y) – doporučeno", ["1", "3", "2"]),
    "dukladny": ("Důkladný (všechny 4 typy testů)", ORDER_MK4),
}


def modes_for(model: str = "mk35") -> dict:
    return MODES_MK4 if model == "mk4" else MODES


def plan(mode: str, model: str = "mk35") -> list[TestDef]:
    if model == "mk4":
        ids = MODES_MK4[mode][1]
        return [TESTS_MK4[i] for i in ORDER_MK4 if i in ids]
    ids = MODES[mode][1]
    return [TESTS[i] for i in ORDER if i in ids]


# ---------------------------------------------------------------------------
# Polohy měření (M959 D měří na aktuální poloze, viz M958.cpp GcodeSuite::M959)
# Souřadnice trysky [mm]. MK3.5: X 0–250, Y 0–210. Okraje 35 / 25 mm kvůli kabelu senzoru a MMU.
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Position:
    name: str
    x: float
    y: float
    z: float = 20.0

    @property
    def slug(self) -> str:
        return f"x{self.x:g}_y{self.y:g}_z{self.z:g}"

    def label(self) -> str:
        return f"{self.name} (X {self.x:g}, Y {self.y:g}, Z {self.z:g})"

    def to_json(self) -> dict:
        return {"name": self.name, "x": self.x, "y": self.y, "z": self.z}


CENTER = Position("střed", 125, 105)

# Senzor na okraji podložky: hlava musí jet tak vysoko, aby se o něj nemohla zachytit ani v krajních polohách
# (vpředu/vzadu je tryska přímo nad okrajem podložky). Výška osy X rezonanci podložky prakticky nemění.
BED_SENSOR_Z = 60.0


def safe_position(test: "TestDef", pos: Position) -> Position:
    """Poloha, do které se skutečně jede: u senzoru na podložce zvednutá hlava."""
    from dataclasses import replace

    if test.sensor_location == "podlozka" and pos.z < BED_SENSOR_Z:
        return replace(pos, z=BED_SENSOR_Z)
    return pos
_XL, _XR, _YF, _YB = 35, 215, 25, 185

POSITION_SETS = {
    "stred": ("Jen střed (1 poloha, jako průvodce na displeji)", [CENTER]),
    "kriz": ("Kříž: střed + kraje X a Y (5 poloh) – doporučeno", [
        CENTER,
        Position("vlevo", _XL, 105), Position("vpravo", _XR, 105),
        Position("vpředu", 125, _YF), Position("vzadu", 125, _YB),
    ]),
    "mrizka": ("Mřížka 3×3 (9 poloh)", [
        Position(f"{yn}-{xn}" if (xn, yn) != ("střed", "střed") else "střed", x, y)
        for yn, y in (("vpředu", _YF), ("střed", 105), ("vzadu", _YB))
        for xn, x in (("vlevo", _XL), ("střed", 125), ("vpravo", _XR))
    ]),
}


def positions(key: str) -> list[Position]:
    ps = POSITION_SETS[key][1]
    return [CENTER] + [p for p in ps if p != CENTER]  # střed vždy první
