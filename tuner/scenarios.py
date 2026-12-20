"""Karty nastavení pro report a aplikaci: doporučené, alternativy, reference (tovární, původní), jen z menu.

Každá karta má filtr pro osu X i Y a jejich hodnocení. Alternativy jsou jen ty, které se od doporučení
skutečně liší: nejlepší volba v ostatních třídách vyhlazení a nejlepší jiný typ filtru ve zvolené třídě.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import criteria as C
from . import shapers as S
from .analysis import AxisResult, ShaperEval, evaluate, pick_ours
from .i18n import pick
from .project import Project

ORIGINAL = "Původní v tiskárně"
FACTORY = "Tovární"


@dataclass
class Scenario:
    key: str  # rec | jemny | vyvazeny | agresivni | typ | orig | factory | orig_factory | menu
    title: str
    subtitle: str
    shapers: dict[str, S.Shaper]
    evals: dict[str, ShaperEval] = field(default_factory=dict)
    smoothing: dict[str, float] = field(default_factory=dict)  # mm při akceleraci vnějších perimetrů
    reference: bool = False  # tovární / původní (pro srovnání, ne doporučení)

    @property
    def axes(self) -> list[str]:
        return list(self.shapers)

    def gcode_only(self) -> list[str]:
        """Osy, jejichž filtr nejde vybrat v menu tiskárny."""
        return [ax for ax, sh in self.shapers.items() if sh.type not in S.MENU_TYPES]

    def gcode(self, save: bool = True) -> list[str]:
        return [sh.gcode(ax) for ax, sh in self.shapers.items()] + (["M593 W1"] if save else [])

    def worst_class(self) -> C.SmoothingClass:
        return C.class_of(max(self.smoothing.values())) if self.smoothing else C.CLASS["vyvazeny"]


def same_shaper(a: S.Shaper, b: S.Shaper, tol: float = 0.05) -> bool:
    return a.type == b.type and abs(a.freq - b.freq) < tol


def same_settings(a: dict, b: dict) -> bool:
    return set(a) == set(b) and all(same_shaper(a[k], b[k]) for k in a)


@dataclass
class ScenarioSet:
    preference: C.SmoothingClass
    accel: float  # akcelerace vnějších perimetrů (hodnocení vyhlazení)
    machine_accel: float  # strop stroje (0 = neznámý)
    recommended: Scenario
    alternatives: list[Scenario]
    references: list[Scenario]
    menu: Scenario | None  # nastavení jen přes menu (jen když doporučení potřebuje G-kód)
    skipped: list[C.SmoothingClass]  # třídy bez samostatné varianty (shodné s doporučením nebo neexistují)

    @property
    def all_cards(self) -> list[Scenario]:
        return [self.recommended, *self.alternatives, *self.references]


def _ev(project: Project, res: AxisResult, sh: S.Shaper, limit: float) -> ShaperEval:
    m74 = project.weight_adjust_y if res.axis == "Y" else None
    masses = tuple(project.typical_print_mass_g) if m74 else ()
    return evaluate(sh, res.response, res.peaks, limit, res.dampings, m74, masses, accel=project.print_accel)


def _make(project: Project, results: list[AxisResult], key: str, title: str, sub: str, shapers: dict,
          limit: float, reference: bool = False) -> Scenario:
    by_axis = {r.axis: r for r in results}
    sc = Scenario(key, title, sub, shapers, reference=reference)
    for ax, sh in shapers.items():
        sc.evals[ax] = _ev(project, by_axis[ax], sh, limit)
        sc.smoothing[ax] = S.smoothing(sh, project.print_accel)
    return sc


def factory_settings(project: Project) -> dict[str, tuple[str, float]]:
    fac = project.current.get(FACTORY)
    if fac:
        return {ax: (v[0].upper(), float(v[1])) for ax, v in fac.items()}
    return dict(C.FACTORY_SHAPER.get(project.printer_model, C.FACTORY_SHAPER["mk35"]))


def build(project: Project, results: list[AxisResult], pref: str | None = None) -> ScenarioSet:
    pc = C.preference(pref or project.preference)
    limit = pc.search
    axes = [r.axis for r in results]

    def picks(key: str) -> dict[str, S.Shaper] | None:
        out = {}
        for r in results:
            v = r.variant(key)
            if v is None:
                return None
            out[r.axis] = v.pick.best.shaper
        return out

    rec_sh = picks(pc.key) or {r.axis: r.recommended.best.shaper for r in results}
    rec = _make(project, results, "rec", pick("Doporučené nastavení", "Recommended settings"), pc.name, rec_sh, limit)

    alts: list[Scenario] = []
    for c in C.CLASSES:
        if c.key == pc.key:
            continue
        sh = picks(c.key)
        if sh:
            alts.append(_make(project, results, c.key, pick("Alternativa: ", "Alternative: ") + c.name,
                              pick(f"nejlepší volba pro třídu {c.short.lower()} ({c.range_text})",
                                   f"best choice for the {c.short.lower()} class ({c.range_text})"), sh, limit))
    # druhý nejlepší typ filtru ve zvolené třídě
    sh2 = {}
    for r in results:
        v = r.variant(pc.key)
        fits = v.fits if v and v.fits else r.fits
        others = [tf for tf in fits if tf.type != rec_sh[r.axis].type]
        sh2[r.axis] = pick_ours(others).best.shaper if others else rec_sh[r.axis]
    alts.append(_make(project, results, "typ", pick("Alternativa: jiný typ filtru", "Alternative: different filter type"),
                      pick(f"druhý nejlepší typ filtru, {pc.name.lower()}", f"second best filter type, {pc.name.lower()}"),
                      sh2, limit))
    uniq: list[Scenario] = []
    for a in alts:
        if same_settings(a.shapers, rec.shapers) or any(same_settings(a.shapers, u.shapers) for u in uniq):
            continue
        # Alternativa jiné třídy, jejíž vyhlazení spadá do stejné třídy jako doporučení, nic nového nepřináší.
        if a.key in C.CLASS and a.worst_class().key == rec.worst_class().key:
            continue
        uniq.append(a)
    skipped = [c for c in C.CLASSES if c.key != pc.key and c.key not in [u.key for u in uniq]]

    refs: list[Scenario] = []
    orig_cfg = project.current.get(ORIGINAL)
    orig = {ax: S.Shaper(str(v[0]).upper(), float(v[1])) for ax, v in (orig_cfg or {}).items() if ax in axes}
    fac = {ax: S.Shaper(t, f) for ax, (t, f) in factory_settings(project).items() if ax in axes}
    if orig and len(orig) == len(axes) and same_settings(orig, fac):
        refs.append(_make(project, results, "orig_factory",
                          pick("Původní nastavení = tovární", "Original settings = factory"),
                          pick("v tiskárně před laděním, shodné s továrním", "in the printer before tuning, same as factory"),
                          orig, limit, True))
    else:
        if orig and len(orig) == len(axes):
            refs.append(_make(project, results, "orig", pick("Původní nastavení", "Original settings"),
                              pick("v tiskárně před laděním (načteno při měření)",
                                   "in the printer before tuning (read during measurement)"), orig, limit, True))
        if len(fac) == len(axes):
            model = "MK4/MK4S" if project.printer_model == "mk4" else "MK3.5"
            refs.append(_make(project, results, "factory", pick("Tovární nastavení", "Factory settings"),
                              pick(f"výchozí hodnoty firmwaru Prusa {model}", f"Prusa {model} firmware defaults"),
                              fac, limit, True))

    menu = None
    if rec.gcode_only():
        msh = {}
        for r in results:
            v = r.variant(pc.key)
            msh[r.axis] = (v.menu if v else r.menu_pick).best.shaper
        menu = _make(project, results, "menu", pick("Nastavení jen přes menu tiskárny", "Settings via printer menu only"),
                     pick("nejlepší typy dostupné v menu (ZVD, MZV, EI)", "best types available in the menu (ZVD, MZV, EI)"),
                     msh, limit)
    return ScenarioSet(pc, project.print_accel, project.machine_accel, rec, uniq, refs, menu, skipped)


# ---------------------------------------------------------------------------
# Dopady oproti doporučení
# ---------------------------------------------------------------------------
@dataclass
class Delta:
    text: str
    sign: int  # −1 zlepšení, +1 zhoršení, 0 beze změny


def delta_rel(val: float, ref: float, thr: float = 3.0) -> Delta:
    """Relativní změna v %, nižší = lepší (zbytková odezva)."""
    d = (val / ref - 1) * 100 if ref > 0 else 0.0
    if abs(d) < thr:
        return Delta(pick("beze změny", "no change"), 0)
    return Delta(f"{'+' if d > 0 else '−'}{abs(d):.0f} %", 1 if d > 0 else -1)


def delta_mm(val: float, ref: float, thr: float = 0.003) -> Delta:
    """Rozdíl vyhlazení v mm, nižší = lepší."""
    from .i18n import num

    d = val - ref
    if abs(d) < thr:
        return Delta(pick("beze změny", "no change"), 0)
    return Delta(f"{'+' if d > 0 else '−'}{num(abs(d), 3)} mm", 1 if d > 0 else -1)
