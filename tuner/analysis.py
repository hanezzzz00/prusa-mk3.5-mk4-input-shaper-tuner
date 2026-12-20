"""Analýza: odezva osy z více testů, špičky, tlumení a hodnocení shaperů."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks

from . import shapers as S
from .project import Project, TestRun

SQRT2 = math.sqrt(2.0)


# ---------------------------------------------------------------------------
# Odezva
# ---------------------------------------------------------------------------
@dataclass
class Channel:
    """Jeden příspěvek do odezvy osy (jeden test, jedna veličina)."""

    test_id: str
    label: str
    freq: np.ndarray
    value: np.ndarray  # rezonanční zesílení nad pohyb motoru
    weight: float
    estimated: bool = False
    position: str = "střed"
    base_label: str = ""
    direct: bool = False


def _loc(t) -> str:
    return "podložka" if t.sensor_location == "podlozka" else "hlava"


def test_channels(t: TestRun, z_weight: float = 1.0, z_weight_direct: float = 0.0) -> list[Channel]:
    """Kanály jednoho testu.

    * Osa čipu: u přímého testu max(G−1, 0) (odečtení pohybu motoru, stejně jako firmware),
      u křížového testu G (pohyb motoru tam není).
    * Druhá osa čipu z „sloupce Z“: Z = 0,707·|a1 + a2|, takže dolní odhad |a2| ≥ √2·Z − |a1|.
      Bez fáze to víc nejde. U přímých testů vychází prakticky 0.
    """
    sw = t.sweep
    f = sw.freq
    g = t.main_gain()
    main = np.clip(g - 1.0, 0, None) if t.direct else g.copy()
    pos = t.position_name
    if t.xyz:
        # Tříosý senzor (MK4): směr buzení i kolmý směr jsou skutečně změřené, nic se neodhaduje.
        other = "Y" if t.excited_axis == "X" else "X"
        base = f"typ {t.id} ({_loc(t)}, {t.excited_axis})"
        b2 = f"typ {t.id} ({_loc(t)}, {other} kolmo)"
        return [Channel(t.id, base + (f" @ {pos}" if t.position else ""), f, main, t.weight, False, pos, base, t.direct),
                Channel(t.id, b2 + (f" @ {pos}" if t.position else ""), f, sw.axis_gain(other).copy(), t.weight,
                        False, pos, b2)]
    base = f"typ {t.id} ({_loc(t)}, {t.sensor_direction})"
    ch = [Channel(t.id, base + (f" @ {pos}" if t.position else ""), f, main, t.weight, False, pos, base, t.direct)]
    zw = z_weight_direct if t.direct else z_weight
    if zw > 0:
        sec = np.clip(SQRT2 * sw.z_column_gain - g, 0, None)
        if not t.direct:
            # U křížového testu leží druhá osa čipu ve směru buzení: obsahuje i pohyb motoru (≈ 1),
            # stejně jako přímý test. Bez odečtení by vznikaly falešné „špičky“ kolem 1.
            sec = np.clip(sec - 1.0, 0, None)
        b2 = f"typ {t.id} druhá osa čipu (odhad)"
        ch.append(Channel(t.id, b2 + (f" @ {pos}" if t.position else ""), f, sec, t.weight * zw, True, pos, b2))
    return ch


@dataclass
class AxisResponse:
    axis: str
    freq: np.ndarray
    combined: np.ndarray  # kvadratický součet kanálů v poloze, maximum přes polohy
    envelope: np.ndarray  # maximum přes kanály
    channels: list[Channel]
    per_position: dict[str, np.ndarray] = field(default_factory=dict)  # poloha -> kvadratický součet

    @property
    def multi_position(self) -> bool:
        return len(self.per_position) > 1

    @property
    def psd(self) -> np.ndarray:
        return self.combined**2


def axis_response(project: Project, axis: str) -> AxisResponse:
    tests = project.tests_for(axis)
    if not tests:
        raise ValueError(f"pro osu {axis} nejsou žádné testy")
    chans: list[Channel] = []
    for t in tests:
        chans += test_channels(t, project.z_column_weight, project.z_column_weight_direct)
    lo = max(c.freq.min() for c in chans)
    hi = min(c.freq.max() for c in chans)
    step = min(np.min(np.diff(c.freq)) for c in chans)
    f = np.round(np.arange(lo, hi + step / 2, step), 6)
    vals = np.array([np.interp(f, c.freq, c.value) for c in chans])
    w = np.array([c.weight for c in chans])[:, None]
    per_pos: dict[str, np.ndarray] = {}
    for pos in dict.fromkeys(c.position for c in chans):
        m = np.array([c.position == pos for c in chans])
        per_pos[pos] = np.sqrt((w[m] * vals[m] ** 2).sum(axis=0))
    # Shaper musí fungovat ve všech polohách: bereme nejhorší polohu na každé frekvenci
    combined = np.max(np.array(list(per_pos.values())), axis=0)
    envelope = (np.sqrt(w) * vals).max(axis=0)
    return AxisResponse(axis.upper(), f, combined, envelope, chans, per_pos)


@dataclass
class PositionPeak:
    test_id: str
    label: str
    position: str
    freq: float
    gain: float
    weak: bool = False  # křížový test bez výrazné rezonance


def position_peaks(project: Project, axis: str) -> list[PositionPeak]:
    """Hlavní špička měřené osy čipu v každém testu a poloze (rozptyl frekvence podle polohy)."""
    out = []
    for t in project.tests_for(axis):
        sw = t.sweep
        y = np.clip(t.main_gain() - 1.0, 0, None) if t.direct else t.main_gain()
        i = int(np.argmax(y))
        f0, h = _parabolic(sw.freq, y, i)
        out.append(PositionPeak(t.id, f"typ {t.id} ({_loc(t)}, {t.sensor_direction})", t.position_name, f0, h,
                                weak=(not t.direct and h < WEAK_CROSS_GAIN)))
    return out


# U křížového testu bez výrazné rezonance (zesílení < 1) je „hlavní špička“ jen šum, rozptyl se z ní nepočítá.
WEAK_CROSS_GAIN = 1.0


# ---------------------------------------------------------------------------
# Špičky a tlumení
# ---------------------------------------------------------------------------
@dataclass
class Peak:
    freq: float  # Hz, zpřesněno parabolou
    height: float
    damping: float | None  # odhad z šířky v polovině výkonu
    seen_in: list[str] = field(default_factory=list)  # kanály, kde je špička vidět


def merge_position_peaks(peaks: list[Peak], rel: float = 0.08) -> list[Peak]:
    """Více poloh: stejná rezonance posunutá polohou dá v maximu přes polohy několik blízkých vrcholů.
    Sloučí vrcholy bližší než `rel` (relativně) do nejvyššího; tlumení z něj, výskyty sjednotí."""
    out: list[Peak] = []
    for p in sorted(peaks, key=lambda p: -p.height):
        host = next((q for q in out if abs(q.freq - p.freq) <= rel * q.freq), None)
        if host is None:
            out.append(Peak(p.freq, p.height, p.damping, list(p.seen_in)))
        else:
            host.seen_in += [s for s in p.seen_in if s not in host.seen_in]
    return sorted(out, key=lambda p: p.freq)


def _parabolic(f: np.ndarray, y: np.ndarray, i: int) -> tuple[float, float]:
    if 0 < i < len(y) - 1:
        y0, y1, y2 = y[i - 1], y[i], y[i + 1]
        den = y0 - 2 * y1 + y2
        if den < 0:
            d = 0.5 * (y0 - y2) / den
            step = f[i + 1] - f[i]
            return float(f[i] + d * step), float(y1 - 0.25 * (y0 - y2) * d)
    return float(f[i]), float(y[i])


def _half_power_damping(f: np.ndarray, y: np.ndarray, i: int) -> float | None:
    """ζ ≈ (f2 − f1) / (2·f0) z bodů, kde odezva klesne na peak/√2. Jen pokud jsou obě strany."""
    lvl = y[i] / SQRT2
    j = i
    while j > 0 and y[j] > lvl:
        j -= 1
    k = i
    while k < len(y) - 1 and y[k] > lvl:
        k += 1
    if y[j] > lvl or y[k] > lvl:
        return None
    f1 = np.interp(lvl, [y[j], y[j + 1]], [f[j], f[j + 1]])
    f2 = np.interp(lvl, [y[k], y[k - 1]], [f[k], f[k - 1]])
    # Sousední mód může šířku nafouknout: vrátíme jen věrohodné hodnoty.
    z = (f2 - f1) / (2.0 * f[i])
    return float(z) if 0 < z < 0.5 else None


def find_axis_peaks(resp: AxisResponse, min_height: float = 0.5, rel_prominence: float = 0.12) -> list[Peak]:
    """Špičky v součtové odezvě i v jednotlivých kanálech (slabší mód může být v součtu schovaný)."""
    f = resp.freq
    found: list[tuple[float, float, float | None, str]] = []  # (f0, výška v kanálu, ζ, kanál)
    series = [("součet", resp.combined, 1.0, min_height)] + [
        (c.base_label or c.label, np.interp(f, c.freq, c.value), c.weight,
         min_height if c.direct else max(min_height, WEAK_CROSS_GAIN)) for c in resp.channels]
    for label, v, w, mh in series:
        if w <= 0 or v.max() <= mh:
            continue
        idx, _ = find_peaks(v, prominence=rel_prominence * v.max(), height=mh)
        for i in idx:
            f0, h = _parabolic(f, v, int(i))
            found.append((f0, h, _half_power_damping(f, v, int(i)), label))
    peaks: list[Peak] = []
    for f0, h, z, label in sorted(found, key=lambda x: -x[1]):
        for p in peaks:
            if abs(p.freq - f0) <= 2.0:
                if label != "součet" and label not in p.seen_in:
                    p.seen_in.append(label)
                if p.damping is None and z is not None:
                    p.damping = z
                break
        else:
            peaks.append(Peak(f0, float(np.interp(f0, f, resp.combined)), z, [] if label == "součet" else [label]))
    peaks = [p for p in peaks if p.height >= 0.15 * resp.combined.max()]
    # Špička jen v součtu, kterou žádný test sám nepotvrdí (slabé křížové kanály se sečtou), se nehodnotí.
    if resp.channels:
        peaks = [p for p in peaks if p.seen_in]
    peaks.sort(key=lambda p: p.freq)
    return peaks


# ---------------------------------------------------------------------------
# Hodnocení shaperů
# ---------------------------------------------------------------------------
@dataclass
class ShaperEval:
    shaper: S.Shaper
    vibrations: float  # Klipperova metrika (0–1)
    smoothing: float  # mm při akceleraci tisku (accel v evaluate)
    max_accel: float  # mm/s² pro cílové vyhlazení
    score: float  # Klipperovo skóre
    max_after: float  # nejvyšší zbytková odezva po filtru
    max_after_robust: float  # totéž, nejhorší přes posun rezonancí (SHIFTS)
    energy_left: float  # zbylá energie vibrací (0–1)
    peak_residuals: dict[float, float] = field(default_factory=dict)  # f špičky -> zbytek (0–1)
    m74: dict[float, dict] = field(default_factory=dict)  # hmotnost -> metriky po posunu (jen Y)
    smoothing_5000: float = 0.0  # mm při 5000 mm/s² (Klipperova definice, pro jeho skóre)


# Posun rezonancí proti měření (podklad, teplota, opakovatelnost): −8 % až +4 %
SHIFTS = (0.92, 0.96, 1.0, 1.04)


def _klipper_score(smoothing: float, vibr: float) -> float:
    return smoothing * (vibr**1.5 + vibr * 0.2 + 0.01)


def shifted(freq: np.ndarray, y: np.ndarray, s: float) -> np.ndarray:
    """Odezva, jejíž rezonance jsou posunuté o faktor s (f → s·f)."""
    return np.interp(freq / s, freq, y, left=y[0], right=y[-1])


def evaluate(shaper: S.Shaper, resp: AxisResponse, peaks: list[Peak], target_smoothing: float,
             dampings=S.TEST_DAMPING_RATIOS, m74_cfg: dict | None = None, masses=(), light: bool = False,
             accel: float = 5000.0) -> ShaperEval:
    f = resp.freq
    H = S.worst_response(shaper, f, dampings)
    after = resp.combined * H
    rob = max(float((shifted(f, resp.combined, s) * H).max()) for s in SHIFTS)
    sm = S.smoothing(shaper)
    vib = S.remaining_vibrations(shaper, f, resp.psd, dampings)
    ev = ShaperEval(
        shaper=shaper, vibrations=vib, smoothing=sm if accel == 5000.0 else S.smoothing(shaper, accel),
        smoothing_5000=sm,
        max_accel=S.max_accel(shaper, target_smoothing),
        score=_klipper_score(sm, vib),
        max_after=float(after.max()), max_after_robust=rob,
        energy_left=float((after**2).sum() / (resp.combined**2).sum()),
    )
    if light:
        return ev
    ev.peak_residuals = {p.freq: float(S.worst_response(shaper, np.array([p.freq]), dampings)[0]) for p in peaks}
    if m74_cfg and masses:
        for m in masses:
            fs = m74_frequency(shaper.freq, m, m74_cfg)
            sh2 = S.Shaper(shaper.type, fs, shaper.damping, shaper.vibration_reduction)
            ev.m74[m] = {
                "freq": fs,
                "max_after": float((resp.combined * S.worst_response(sh2, f, dampings)).max()),
            }
    return ev


def m74_frequency(base: float, mass: float, cfg: dict) -> float:
    """Frekvence shaperu osy Y po kompenzaci hmotnosti (M74.cpp get_weight_adjusted_frequency)."""
    lim = cfg.get("mass_limit", 800.0)
    target = base + cfg.get("frequency_delta", -20.0)
    if lim == 0:
        return base
    if mass > lim:
        return target
    return base + (target - base) * (mass / lim)


@dataclass
class TypeFit:
    type: str
    klipper: ShaperEval  # výběr podle Klipperu
    best: ShaperEval  # výběr podle naší metody
    sweep: list[ShaperEval]


def fit_type(kind: str, resp: AxisResponse, peaks: list[Peak], print_accel: float, target_smoothing: float,
             dampings=S.TEST_DAMPING_RATIOS, m74_cfg=None, masses=(), step: float = 0.2,
             accel_margin: float = 1.1, tolerance: float = 0.1) -> TypeFit:
    """Proladí frekvenci jednoho typu shaperu.

    Klipper (fit_shaper): nejnižší 'vibrations', pak nejnižší skóre mezi kandidáty s vibracemi do 1,1× minima.
    Naše metoda: mezi frekvencemi, které dovolí akceleraci tisku × accel_margin při cílovém vyhlazení,
    najdi nejnižší robustní zbytkovou odezvu; ze všech do (1 + tolerance)× tohoto minima vyber nejmenší vyhlazení.
    """
    fmax = float(resp.freq.max())
    freqs = np.round(np.arange(fmax, S.MIN_FREQ[kind] - 1e-9, -step), 3)
    evs = [evaluate(S.Shaper(kind, float(fr)), resp, peaks, target_smoothing, dampings, light=True, accel=print_accel)
           for fr in freqs]
    best = min(evs, key=lambda e: e.vibrations)
    sel = best
    for e in evs[::-1]:
        if e.vibrations < best.vibrations * 1.1 + 0.0005 and e.score < sel.score:
            sel = e
    ok = [e for e in evs if e.max_accel >= print_accel * accel_margin] or [max(evs, key=lambda e: e.max_accel)]
    lim = min(e.max_after_robust for e in ok) * (1 + tolerance)
    ours = min((e for e in ok if e.max_after_robust <= lim), key=lambda e: e.smoothing)

    def full(e: ShaperEval) -> ShaperEval:
        return evaluate(e.shaper, resp, peaks, target_smoothing, dampings, m74_cfg, masses, accel=print_accel)

    return TypeFit(kind, full(sel), full(ours), evs)


def pick_klipper(fits: list[TypeFit]) -> TypeFit:
    """Klipperův výběr přes typy (find_best_shaper)."""
    best = None
    for tf in fits:
        e = tf.klipper
        if best is None or e.score * 1.2 < best.klipper.score or (
            e.score * 1.05 < best.klipper.score and e.smoothing_5000 * 1.1 < best.klipper.smoothing_5000
        ):
            best = tf
    return best


def pick_ours(fits: list[TypeFit], tolerance: float = 0.1, prefer=S.MENU_TYPES) -> TypeFit:
    """Náš výběr přes typy: nejnižší robustní zbytková odezva, v toleranci nejmenší vyhlazení.

    Typy z menu tiskárny (ZVD, MZV, EI) mají přednost, pokud jsou v toleranci.
    """
    lim = min(tf.best.max_after_robust for tf in fits) * (1 + tolerance)
    cands = [tf for tf in fits if tf.best.max_after_robust <= lim]
    menu = [tf for tf in cands if tf.type in prefer]
    pool = menu or cands
    best = min(pool, key=lambda tf: tf.best.smoothing)
    # Při téměř stejném vyhlazení (do 5 %) vyhraje jednodušší typ (méně impulzů, menší zpoždění, stabilnější volba).
    close = [tf for tf in pool if tf.best.smoothing <= best.best.smoothing * 1.05]
    order = {k: i for i, k in enumerate(S.ALL_TYPES)}
    return min(close, key=lambda tf: (order.get(tf.type, 99), tf.best.smoothing))


# ---------------------------------------------------------------------------
# Emulace průvodce na displeji (M1959)
# ---------------------------------------------------------------------------
def firmware_wizard(t: TestRun) -> tuple[str, float]:
    """Co by vybral průvodce na displeji z jednoho přímého testu.

    M1959: spektrum 30–80 Hz po 1 Hz, psd = max(G−1, 0) (lineárně), typy ZVD/MZV/EI,
    frekvence shaperu 150 → 5 Hz po 0,2, tlumení systému 0,05/0,10/0,15, bez omezení vyhlazení,
    jen krok 'find_best_result' (nejnižší vibrace), výběr přes typy jako Klipper.
    """
    f = t.sweep.freq
    m = (f >= 30) & (f <= 80)
    f = f[m]
    psd = np.clip(t.main_gain()[m] - 1.0, 0, None)
    damp = (0.05, 0.10, 0.15)
    best_type = None
    for kind in S.FIRMWARE_WIZARD_TYPES:  # pořadí enumu: zvd, mzv, ei
        best = None
        for fr in np.arange(150.0, 5.0 - 0.01, -0.2):
            sh = S.Shaper(kind, float(fr))
            v = S.remaining_vibrations(sh, f, psd, damp)
            if best is None or v < best[1]:
                sm = S.smoothing(sh)
                best = (float(fr), v, _klipper_score(sm, v), sm)
        fr, v, sc, sm = best
        if best_type is None or sc * 1.2 < best_type[2] or (sc * 1.05 < best_type[2] and sm * 1.1 < best_type[3]):
            best_type = (kind, fr, sc, sm)
    return best_type[0], round(best_type[1], 1)


# ---------------------------------------------------------------------------
# Celá analýza
# ---------------------------------------------------------------------------
@dataclass
class AxisResult:
    axis: str
    response: AxisResponse
    peaks: list[Peak]
    dampings: tuple[float, ...]
    fits: list[TypeFit]
    klipper_pick: TypeFit
    recommended: TypeFit
    menu_pick: TypeFit
    compare: dict[str, ShaperEval]
    wizard: tuple[str, float] | None
    wizard_eval: ShaperEval | None
    zv_tune: dict | None
    position_peaks: list[PositionPeak] = field(default_factory=list)
    clips: list = field(default_factory=list)  # [(TestRun, ClipCheck)] s úrovní riziko/ořez
    variants: list = field(default_factory=list)  # [Variant] jemný / vyvážený / agresivní

    def variant(self, key: str):
        return next((v for v in self.variants if v.key == key), None)


@dataclass
class Variant:
    """Nejlepší volba pro jednu třídu vyhlazení (criteria.CLASSES) při akceleraci vnějších perimetrů."""

    key: str  # jemny | vyvazeny | agresivni
    limit: float  # mez vyhlazení, do které se hledalo (mm)
    pick: TypeFit
    menu: TypeFit
    same_as: str | None = None  # prakticky shodná s jinou variantou (v nabídce se nezobrazí zvlášť)
    fits: list = field(default_factory=list)  # [TypeFit] všechny typy pro tuto mez


VARIANT_KEYS = ("jemny", "vyvazeny", "agresivni")


def variant_limits(target: float | None = None) -> dict[str, float]:
    """Meze hledání pro třídy vyhlazení (target se už nepoužívá, třídy jsou pevné)."""
    from .criteria import CLASSES

    return {c.key: c.search for c in CLASSES}


def smoothing_verdict(mm: float) -> str:
    """Slovní hodnocení vyhlazení rohů (mm) podle třídy."""
    from .criteria import class_of

    c = class_of(mm)
    return f"{c.short}: {c.desc}"


def apply_preference(results: list, pref: str) -> None:
    """Nastaví doporučení všech os podle zvolené třídy vyhlazení (bez nového výpočtu)."""
    for r in results:
        v = r.variant(pref) or r.variant("vyvazeny")
        if v is None:
            continue
        r.recommended, r.menu_pick, r.fits = v.pick, v.menu, v.fits


def analyze_axis(project: Project, axis: str, types=S.ALL_TYPES) -> AxisResult:
    axis = axis.upper()
    resp = axis_response(project, axis)
    peaks = find_axis_peaks(resp)
    if resp.multi_position:
        peaks = merge_position_peaks(peaks)
    # Klipperova tlumení + naměřené tlumení nejsilnější špičky (je-li věrohodné)
    dampings = list(S.TEST_DAMPING_RATIOS)
    main = max(peaks, key=lambda p: p.height) if peaks else None
    if main and main.damping and 0.02 <= main.damping < 0.075:
        dampings.insert(0, round(main.damping, 3))
    dampings = tuple(dampings)
    m74 = project.weight_adjust_y if axis == "Y" else None
    masses = tuple(project.typical_print_mass_g) if m74 else ()
    variants = []
    fits = None
    pref = project.preference if project.preference in VARIANT_KEYS else "vyvazeny"
    for key, lim in variant_limits().items():
        vf = [fit_type(k, resp, peaks, project.print_accel, lim, dampings, m74, masses,
                       accel_margin=project.accel_margin) for k in types]
        if key == pref:
            fits = vf
        v = Variant(key, lim, pick_ours(vf), pick_ours([tf for tf in vf if tf.type in S.MENU_TYPES]), fits=vf)
        for o in variants:  # prakticky stejná volba jako už nalezená varianta -> sloučit
            a, b = o.pick.best, v.pick.best
            if (a.shaper.type == b.shaper.type and abs(a.shaper.freq - b.shaper.freq) <= 0.03 * a.shaper.freq
                    and abs(a.max_after_robust - b.max_after_robust) <= 0.05 * max(a.max_after_robust, 0.01)):
                v.same_as = o.key
                break
        variants.append(v)
    kp = pick_klipper(fits)
    rec = next(v for v in variants if v.key == pref).pick
    menu = next(v for v in variants if v.key == pref).menu
    compare = {}
    for name, cfg in project.current.items():
        if axis in cfg:
            kind, fr = cfg[axis]
            compare[name] = evaluate(S.Shaper(kind.upper(), float(fr)), resp, peaks, project.target_smoothing,
                                     dampings, m74, masses, accel=project.print_accel)
    direct = sorted((t for t in project.tests_for(axis) if t.direct), key=lambda t: t.position_name != "střed")
    wiz = firmware_wizard(direct[0]) if direct else None
    wiz_ev = (evaluate(S.Shaper(*wiz), resp, peaks, project.target_smoothing, dampings, m74, masses,
                       accel=project.print_accel) if wiz else None)
    zv = direct[0].sweep.zv_tune if direct else None
    return AxisResult(axis, resp, peaks, dampings, fits, kp, rec, menu, compare, wiz, wiz_ev, zv,
                      position_peaks(project, axis), clip_checks(project, axis), variants)


def clip_checks(project: Project, axis: str) -> list:
    """Testy, u kterých naměřená amplituda došla blízko rozsahu akcelerometru (podle verze firmwaru)."""
    from .firmware import check_clipping

    out = []
    for t in project.tests_for(axis):
        c = check_clipping(t.sweep, project.fw_profile(t))
        if c and c.level != "ok":
            out.append((t, c))
    return out
