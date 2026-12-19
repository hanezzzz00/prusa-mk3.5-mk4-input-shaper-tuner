"""Definice input shaperů a Klipperovy metriky.

Vzorce pulzů jsou shodné v Prusa Buddy firmwaru (feature/input_shaper/input_shaper.cpp)
i v Klipperu (klippy/extras/shaper_defs.py). Implementace je napsaná znovu podle nich.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

# Číslo typu pro M593 T<n>
M593_TYPE = {"ZV": 0, "ZVD": 1, "MZV": 2, "EI": 3, "2HUMP_EI": 4, "3HUMP_EI": 5}
ALL_TYPES = ["ZV", "MZV", "ZVD", "EI", "2HUMP_EI", "3HUMP_EI"]  # pořadí jako v Klipperu
FIRMWARE_WIZARD_TYPES = ["ZVD", "MZV", "EI"]  # input_shaper_config.hpp: filter_list
MENU_TYPES = ["ZVD", "MZV", "EI"]  # typy, které jde vybrat v menu tiskárny

# Nejnižší rozumná frekvence shaperu (Klipper shaper_defs min_freq)
MIN_FREQ = {"ZV": 21.0, "MZV": 23.0, "ZVD": 29.0, "EI": 29.0, "2HUMP_EI": 39.0, "3HUMP_EI": 48.0}

DEFAULT_DAMPING = 0.1  # M593 D, výchozí MK3.5
DEFAULT_VIBRATION_REDUCTION = 20.0  # M593 R, výchozí
TEST_DAMPING_RATIOS = (0.075, 0.1, 0.15)  # Klipper TEST_DAMPING_RATIOS
TARGET_SMOOTHING = 0.12  # mm, Klipper TARGET_SMOOTHING
SCV = 5.0  # square corner velocity, mm/s (Klipper výchozí)


@dataclass(frozen=True)
class Shaper:
    type: str
    freq: float
    damping: float = DEFAULT_DAMPING
    vibration_reduction: float = DEFAULT_VIBRATION_REDUCTION

    @property
    def pulses(self) -> tuple[np.ndarray, np.ndarray]:
        return shaper_pulses(self.type, self.freq, self.damping, self.vibration_reduction)

    def gcode(self, axis: str) -> str:
        return f"M593 {axis.upper()}1 T{M593_TYPE[self.type]} F{self.freq:g}"

    def label(self) -> str:
        return f"{self.type} {self.freq:g} Hz"


def shaper_pulses(kind: str, f: float, zeta: float = DEFAULT_DAMPING, vr: float = DEFAULT_VIBRATION_REDUCTION):
    """Vrátí (A, T): amplitudy a časy pulzů."""
    if f <= 0:
        raise ValueError("frekvence shaperu musí být > 0")
    if not 0 <= zeta < 1:
        raise ValueError("tlumení musí být v intervalu <0, 1)")
    df = math.sqrt(1.0 - zeta * zeta)
    K = math.exp(-zeta * math.pi / df)
    td = 1.0 / (f * df)
    v_tol = 1.0 / vr
    k = kind.upper()
    if k == "ZV":
        A, T = [1.0, K], [0.0, 0.5 * td]
    elif k == "ZVD":
        A, T = [1.0, 2.0 * K, K * K], [0.0, 0.5 * td, td]
    elif k == "MZV":
        K = math.exp(-0.75 * zeta * math.pi / df)
        a1 = 1.0 - 1.0 / math.sqrt(2.0)
        a2 = (math.sqrt(2.0) - 1.0) * K
        a3 = a1 * K * K
        A, T = [a1, a2, a3], [0.0, 0.375 * td, 0.75 * td]
    elif k == "EI":
        a1 = 0.25 * (1.0 + v_tol)
        a2 = 0.5 * (1.0 - v_tol) * K
        A, T = [a1, a2, a1 * K * K], [0.0, 0.5 * td, td]
    elif k == "2HUMP_EI":
        V2 = v_tol * v_tol
        X = (V2 * (math.sqrt(1.0 - V2) + 1.0)) ** (1.0 / 3.0)
        a1 = (3.0 * X * X + 2.0 * X + 3.0 * V2) / (16.0 * X)
        a2 = (0.5 - a1) * K
        A, T = [a1, a2, a2 * K, a1 * K**3], [0.0, 0.5 * td, td, 1.5 * td]
    elif k == "3HUMP_EI":
        K2 = K * K
        a1 = 0.0625 * (1.0 + 3.0 * v_tol + 2.0 * math.sqrt(2.0 * (v_tol + 1.0) * v_tol))
        a2 = 0.25 * (1.0 - v_tol) * K
        a3 = (0.5 * (1.0 + v_tol) - 2.0 * a1) * K2
        A, T = [a1, a2, a3, a2 * K2, a1 * K2 * K2], [0.0, 0.5 * td, td, 1.5 * td, 2.0 * td]
    else:
        raise ValueError(f"neznámý typ shaperu {kind}")
    return np.asarray(A, float), np.asarray(T, float)


def response(shaper: Shaper, freqs: np.ndarray, zeta_system: float) -> np.ndarray:
    """Zbytková amplituda vibrací (0–1) systému s tlumením zeta_system po shaperu.

    Klipper: _estimate_shaper(). 1 = bez potlačení, 0 = úplné potlačení.
    """
    A, T = shaper.pulses
    inv_D = 1.0 / A.sum()
    freqs = np.asarray(freqs, float)
    omega = 2.0 * math.pi * freqs
    damping = zeta_system * omega
    omega_d = omega * math.sqrt(1.0 - zeta_system**2)
    W = A[None, :] * np.exp(-damping[:, None] * (T[-1] - T)[None, :])
    S = (W * np.sin(omega_d[:, None] * T[None, :])).sum(axis=1)
    C = (W * np.cos(omega_d[:, None] * T[None, :])).sum(axis=1)
    return np.sqrt(S * S + C * C) * inv_D


def worst_response(shaper: Shaper, freqs: np.ndarray, dampings=TEST_DAMPING_RATIOS) -> np.ndarray:
    """Nejhorší případ přes testovaná tlumení systému."""
    return np.max([response(shaper, freqs, z) for z in dampings], axis=0)


def remaining_vibrations(shaper: Shaper, freqs: np.ndarray, psd: np.ndarray, dampings=TEST_DAMPING_RATIOS) -> float:
    """Klipperova metrika 'vibrations': podíl energie nad prahem 5 % maxima, který zbyde po shaperu.

    Klipper: _estimate_remaining_vibrations(), nejhorší přes tlumení.
    """
    psd = np.asarray(psd, float)
    thr = psd.max() / DEFAULT_VIBRATION_REDUCTION
    all_vibr = np.clip(psd - thr, 0, None).sum()
    if all_vibr <= 0:
        return 0.0
    worst = 0.0
    for z in dampings:
        vals = response(shaper, freqs, z)
        rem = np.clip(vals * psd - thr, 0, None).sum()
        worst = max(worst, rem / all_vibr)
    return float(worst)


def smoothing(shaper: Shaper, accel: float = 5000.0, scv: float = SCV) -> float:
    """Vyhlazení (mm) při dané akceleraci. Klipper _get_shaper_smoothing, firmware smoothing()."""
    A, T = shaper.pulses
    half_accel = accel * 0.5
    inv_D = 1.0 / A.sum()
    ts = (A * T).sum() * inv_D
    dt = T - ts
    mask = T >= ts
    offset_90 = (A[mask] * (scv + half_accel * dt[mask]) * dt[mask]).sum() * inv_D * math.sqrt(2.0)
    offset_180 = (A * half_accel * dt * dt).sum() * inv_D
    return float(max(offset_90, offset_180))


def max_accel(shaper: Shaper, target_smoothing: float = TARGET_SMOOTHING, scv: float = SCV) -> float:
    """Nejvyšší akcelerace (mm/s²), při které vyhlazení nepřekročí cíl. Klipper find_shaper_max_accel."""
    lo, hi = 1.0, 1.0
    while smoothing(shaper, hi, scv) <= target_smoothing:
        lo, hi = hi, hi * 2.0
        if hi > 1e6:
            return hi
    while hi - lo > 1e-3 * lo:
        mid = 0.5 * (lo + hi)
        if smoothing(shaper, mid, scv) <= target_smoothing:
            lo = mid
        else:
            hi = mid
    return lo
