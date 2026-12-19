"""Rozpoznání verze Prusa Buddy firmwaru a co z ní plyne pro měření a analýzu.

Zdroj rozdílů: poznámky k vydání 9.2.1-alpha (18. 12. 2026):
* akcelerometr měří do ±4 g místo ±2 g; dřív se měření v rezonanci nad 2 g ořezávalo
  a na MK3.5 / CORE One to v datech dělalo velké špičky,
* průvodce Input Shaper Calibration přijímá rezonance do 80 Hz (dřív 70 Hz), měří do 100 Hz,
* shaper se v průvodci počítá i z celé odezvy osy (dřív o něm u tuhé osy rozhodovaly hlavně
  vibrace druhé osy).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

G = 9.80665
CHANGE_4G = (9, 2, 1)  # od této verze (včetně alfa/beta) je rozsah ±4 g


@dataclass(frozen=True)
class FwVersion:
    major: int
    minor: int
    patch: int
    pre: str = ""  # "alpha", "beta1", "RC1"… ; "" = stabilní
    build: int | None = None
    text: str = ""

    @property
    def triple(self) -> tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def __str__(self) -> str:
        return self.text or f"{self.major}.{self.minor}.{self.patch}"


_VER_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.]+))?(?:\+(\d+))?")


def parse_version(text: str | None) -> FwVersion | None:
    """'Prusa-Firmware-Buddy 9.2.0+17496 (Github)' → FwVersion(9,2,0,build=17496)."""
    if not text:
        return None
    m = re.search(r"Prusa-Firmware-Buddy\s+(" + _VER_RE.pattern + ")", text) or re.search("(" + _VER_RE.pattern + ")", text)
    if not m:
        return None
    g = m.groups()
    return FwVersion(int(g[1]), int(g[2]), int(g[3]), g[4] or "", int(g[5]) if g[5] else None, g[0])


@dataclass(frozen=True)
class FwProfile:
    version: FwVersion | None
    accel_range_g: float  # rozsah akcelerometru
    wizard_max_freq: float  # nejvyšší rezonance, kterou přijme průvodce ve firmwaru
    wizard_whole_response: bool  # průvodce počítá z celé odezvy osy (9.2.1+)

    @property
    def known(self) -> bool:
        return self.version is not None

    @property
    def clip_limit(self) -> float:
        """Mez ořezu v m/s²."""
        return self.accel_range_g * G

    @property
    def clip_risk(self) -> bool:
        """Starší firmware: rezonance na MK3.5 může přesáhnout rozsah čipu."""
        return self.accel_range_g < 4

    def label(self) -> str:
        v = str(self.version) if self.version else "neznámá verze"
        return f"{v} (akcelerometr ±{self.accel_range_g:g} g)"


def profile(version: FwVersion | str | None) -> FwProfile:
    if isinstance(version, str) or version is None:
        version = parse_version(version)
    new = version is not None and version.triple >= CHANGE_4G
    # Neznámá verze: předpokládáme horší případ (±2 g), aby se ořez spíš hlídal než přehlédl.
    return FwProfile(version, 4.0 if new else 2.0, 80.0 if new else 70.0, new)


# ---------------------------------------------------------------------------
# Ořez měření
# ---------------------------------------------------------------------------
# Vzorky v souboru jsou amplitudy základní harmonické, ne surové vzorky. Ořezaná sinusovka má
# základní harmonickou blízko meze, a k vibraci se navíc přičítá statická složka tíže v měřené
# ose čipu (neznámá, čip je natočený). Proto hlídáme podíl meze, ne mez samotnou.
RISK_RATIO = 0.70  # nad tím hrozí ořez (při ~0,3 g tíže v ose čipu)
CLIP_RATIO = 0.90  # nad tím je ořez téměř jistý
TARGET_RATIO = 0.45  # cíl při opakování se slabším buzením


@dataclass
class ClipCheck:
    peak: float  # největší naměřená amplituda v ose čipu, m/s²
    freq: float  # na jaké frekvenci
    limit: float  # mez rozsahu, m/s²
    excitation: float  # průměrné buzení, m/s²

    @property
    def ratio(self) -> float:
        return self.peak / self.limit if self.limit else 0.0

    @property
    def level(self) -> str:
        """'ok' | 'riziko' | 'orez'"""
        return "orez" if self.ratio >= CLIP_RATIO else "riziko" if self.ratio >= RISK_RATIO else "ok"

    def suggested_accel_mm(self, current_mm: float = 2500.0, floor_mm: float = 800.0) -> int:
        """Buzení (parametr A v mm/s²), při kterém by špička vyšla na TARGET_RATIO meze."""
        if self.peak <= 0:
            return int(current_mm)
        a = current_mm * TARGET_RATIO * self.limit / self.peak
        return int(max(floor_mm, min(current_mm, a)) // 100 * 100)

    def describe(self) -> str:
        return (f"špička {self.peak:.1f} m/s² ({self.peak / G:.2f} g) na {self.freq:.0f} Hz, "
                f"{self.ratio * 100:.0f} % rozsahu ±{self.limit / G:.0f} g")


def check_clipping(sweep, prof: FwProfile) -> ClipCheck | None:
    if sweep is None or not len(sweep.freq):
        return None
    a = sweep.accel[:, :2].max(axis=1)  # vodorovné osy (na MK3.5 jsou oba sloupce stejná osa čipu)
    if sweep.full_xyz:  # MK4: svislá osa nese navíc statickou tíži 1 g
        a = np.maximum(a, sweep.accel[:, 2] + G)
    i = int(a.argmax())
    exc = float(sweep.excitation.mean()) if len(sweep.excitation) else 0.0
    return ClipCheck(float(a[i]), float(sweep.freq[i]), prof.clip_limit, exc)


def summarize_clips(clips) -> list[tuple[str, str, ClipCheck, int]]:
    """[(TestRun, ClipCheck)] → po testech: (id, popis testu, nejhorší kontrola, počet poloh)."""
    by: dict[str, list] = {}
    for t, c in clips:
        by.setdefault(t.id, []).append((t, c))
    out = []
    for tid, items in by.items():
        t, worst = max(items, key=lambda tc: tc[1].ratio)
        out.append((tid, worst_label(t, len(items)), worst, len(items)))
    return out


def worst_label(t, n: int) -> str:
    return f"test {t.id}" + (f" ({t.position_name})" if n == 1 else f" (v {n} polohách, nejvíc {t.position_name})")
