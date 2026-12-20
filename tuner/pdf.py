"""PDF report (reportlab): stručný protokol měření s kartami nastavení.

Obsah: doporučené nastavení (rámec s filtrem, frekvencí a G-kódem), kritérium vyhlazení, alternativy a referenční
nastavení s barevnými dopady, extrakt naměřených dat, postup a metoda. Čeština přes DejaVu Sans z matplotlibu.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import matplotlib
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import criteria as C
from . import i18n
from . import scenarios as SC
from . import shapers as S
from .analysis import AxisResult
from .i18n import num, pick, thousands, tr
from .project import Project
from .report import plot_card_smooth, plot_card_vibr, plot_raw, position_matrix, shaper_label

_FONT_DIR = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVu", str(_FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(_FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuMono", str(_FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")

INK, INK2, RULE = colors.HexColor("#191919"), colors.HexColor("#5f5f5f"), colors.HexColor("#d4d4d4")
ACC, FILL, HIL = colors.HexColor("#257de0"), colors.HexColor("#f3f6fa"), colors.HexColor("#e7f0fb")
ALTC, REFC = colors.HexColor("#8a8a8a"), colors.HexColor("#6b7280")
GOOD, BAD = "#1b8a3a", "#c62828"
ST = {
    "title": ParagraphStyle("t", fontName="DejaVu-Bold", fontSize=16, leading=19, textColor=INK),
    "sub": ParagraphStyle("s", fontName="DejaVu", fontSize=8.5, leading=11, textColor=INK2),
    "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=11.5, leading=14, textColor=INK, spaceBefore=8, spaceAfter=4),
    "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=9.2, leading=12, textColor=INK, spaceBefore=5, spaceAfter=3),
    "p": ParagraphStyle("p", fontName="DejaVu", fontSize=8.5, leading=11.5, textColor=INK, spaceAfter=3),
    "note": ParagraphStyle("n", fontName="DejaVu", fontSize=7.2, leading=9.2, textColor=INK2, spaceBefore=2, spaceAfter=3),
    "c": ParagraphStyle("c", fontName="DejaVu", fontSize=7.6, leading=9.4, textColor=INK),
    "cb": ParagraphStyle("cb", fontName="DejaVu-Bold", fontSize=7.6, leading=9.4, textColor=INK),
    "ch": ParagraphStyle("ch", fontName="DejaVu-Bold", fontSize=7.2, leading=8.8, textColor=INK2),
    "kt": ParagraphStyle("kt", fontName="DejaVu-Bold", fontSize=12, leading=15, textColor=colors.white),
    "ks": ParagraphStyle("ks", fontName="DejaVu", fontSize=8, leading=10, textColor=colors.white),
    "kf": ParagraphStyle("kf", fontName="DejaVu-Bold", fontSize=10, leading=13.5, textColor=INK),
    "code": ParagraphStyle("code", fontName="DejaVuMono", fontSize=8, leading=11, textColor=INK),
    "warn": ParagraphStyle("w", fontName="DejaVu", fontSize=7.2, leading=9.2, textColor=colors.HexColor("#8a5a00")),
    "imp": ParagraphStyle("imp", fontName="DejaVu", fontSize=7.6, leading=10.5, textColor=INK),
}
W = 180 * mm


def cz(x: float, d: int = 2) -> str:
    return num(x, d).replace("-", "−")


def czi(x: float) -> str:
    return thousands(x)


lab = shaper_label


def P(t: str, s: str = "p") -> Paragraph:
    return Paragraph(t, ST[s])


def table(rows: list[list], widths: list[float], hl=()) -> Table:
    data = [[c if not isinstance(c, str) else P(c, "ch" if i == 0 else ("cb" if i in hl else "c")) for c in row]
            for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    cmds = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
            ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE), ("TOPPADDING", (0, 0), (-1, -1), 2.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2), ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3)]
    for i in hl:
        cmds.append(("BACKGROUND", (0, i), (-1, i), HIL))
    t.setStyle(TableStyle(cmds))
    return t


def img(path: Path, w: float) -> Image:
    iw, ih = ImageReader(str(path)).getSize()
    return Image(str(path), width=w * mm, height=w * mm * ih / iw)


def colored(d: SC.Delta) -> str:
    if d.sign == 0:
        return f'<font color="#5f5f5f">{d.text}</font>'
    return f'<font color="{GOOD if d.sign < 0 else BAD}"><b>{d.text}</b></font>'


# ---------------------------------------------------------------------------
# Karta nastavení
# ---------------------------------------------------------------------------
def _metrics(sc: SC.Scenario, accel: float) -> Table:
    head = ["", pick("Filtr", "Filter"), pick("Zbytková<br/>odezva*", "Residual<br/>response*"),
            pick(f"Vyhlazení<br/>@ {czi(accel)}", f"Smoothing<br/>@ {czi(accel)}"), pick("Třída", "Class"),
            pick("Max. akcel.<br/>pro 0,20 mm", "Max. accel.<br/>for 0.20 mm")]
    rows = [head]
    for ax, sh in sc.shapers.items():
        e = sc.evals[ax]
        rows.append([f"<b>{ax}</b>", lab(sh), cz(e.max_after_robust), f"{cz(sc.smoothing[ax], 3)} mm",
                     C.class_of(sc.smoothing[ax]).short, f"{czi(S.max_accel(sh, 0.20))} mm/s²"])
    t = Table([[P(c, "ch" if i == 0 else "c") for c in r] for i, r in enumerate(rows)],
              colWidths=[w * mm for w in (9, 40, 27, 27, 27, 41)])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 0.6, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
                           ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    return t


def _impact(sc: SC.Scenario, ref: SC.Scenario) -> Table:
    axes = sc.axes
    rows = [[P(pick("<b>Dopad oproti doporučenému</b>", "<b>Impact vs. recommended</b>"), "imp")] + [""] * len(axes),
            [P("", "ch")] + [P(ax, "ch") for ax in axes],
            [P(pick("vibrace", "vibration"), "imp")]
            + [P(colored(SC.delta_rel(sc.evals[a].max_after_robust, ref.evals[a].max_after_robust)), "imp") for a in axes],
            [P(pick("vyhl. [mm]", "smooth. [mm]"), "imp")]
            + [P(colored(SC.delta_mm(sc.smoothing[a], ref.smoothing[a])).replace(" mm", ""), "imp") for a in axes]]
    t = Table(rows, colWidths=[20 * mm] + [16 * mm] * len(axes))
    t.setStyle(TableStyle([("SPAN", (0, 0), (-1, 0)), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.8)]))
    return t


def card(sc: SC.Scenario, sset: SC.ScenarioSet, results: list[AxisResult], figdir: Path,
         ref: SC.Scenario | None = None) -> KeepTogether:
    color = ACC if ref is None else (REFC if sc.reference else ALTC)
    head = Table([[[P(sc.title, "kt"), P(sc.subtitle, "ks")]]], colWidths=[W])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), color), ("LEFTPADDING", (0, 0), (-1, -1), 7),
                              ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    blocks = [P("<br/>".join(f"{ax}: {lab(sh)}" for ax, sh in sc.shapers.items()), "kf")]
    go = sc.gcode_only()
    if go and not sc.reference:
        blocks += [Spacer(1, 2), P(pick(f"⚠ Filtr {', '.join(lab(sc.shapers[a]) for a in go)} nelze nastavit přes menu "
                                        "tiskárny, nutno použít G-kód. Přepnutí v menu jej přepíše.",
                                        f"⚠ Filter {', '.join(lab(sc.shapers[a]) for a in go)} cannot be set in the printer "
                                        "menu, use G-code. Changing it in the menu overwrites it."), "warn")]
    code = P("<br/>".join(sc.gcode(save=True)), "code")
    if ref is None:
        info = Table([[blocks, code]], colWidths=[92 * mm, 88 * mm])
    else:
        info = Table([[blocks, code, _impact(sc, ref)]], colWidths=[62 * mm, 58 * mm, 60 * mm])
    st = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 7),
          ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
          ("BACKGROUND", (1, 0), (1, 0), FILL)]
    if ref is not None:
        st += [("BOX", (2, 0), (2, 0), 0.4, RULE), ("BACKGROUND", (2, 0), (2, 0), colors.HexColor("#fafafa"))]
    info.setStyle(TableStyle(st))
    fv = plot_card_vibr(sc.shapers, results, figdir / f"karta_{sc.key}_vibrace.png")
    fs = plot_card_smooth(sc.shapers, sset.accel, sset.machine_accel, figdir / f"karta_{sc.key}_vyhlazeni.png")
    graphs = Table([[img(fv, 88), img(fs, 88)]], colWidths=[90 * mm, 90 * mm])
    graphs.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 1), ("RIGHTPADDING", (0, 0), (-1, -1), 1),
                                ("TOPPADDING", (0, 0), (-1, -1), 2)]))
    outer = Table([[head], [info], [graphs], [_metrics(sc, sset.accel)], [Spacer(1, 2)]], colWidths=[W])
    outer.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.0, color), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("LEFTPADDING", (0, 3), (0, 3), 5)]))
    return KeepTogether([outer, Spacer(1, 7)])


# ---------------------------------------------------------------------------
# Oddíly
# ---------------------------------------------------------------------------
def _criteria_table(sset: SC.ScenarioSet) -> list:
    rows = [[pick("Preference", "Preference"), pick("Třída", "Class"),
             pick(f"Vyhlazení @ {czi(sset.accel)} mm/s²", f"Smoothing @ {czi(sset.accel)} mm/s²"),
             pick("Projev na výtisku", "Effect on the print")]]
    for c in C.CLASSES:
        dot = ('<font size="10">●</font>' if c.key == sset.preference.key
               else '<font color="#bdbdbd" size="10">○</font>')
        rows.append([dot, c.name, c.range_text, c.desc])
    hl = [1 + [c.key for c in C.CLASSES].index(sset.preference.key)]
    return [P(pick("Kritérium vyhlazení", "Smoothing criterion"), "h2"), table(rows, [18, 44, 36, 82], hl=hl),
            P(pick("● = preference zvolená v aplikaci (výchozí Vyvážený).",
                   "● = preference chosen in the app (default Balanced)."), "note")]


def _menu_note(sset: SC.ScenarioSet) -> list:
    m, rec = sset.menu, sset.recommended
    if m is None:
        return []
    rows = [[pick("Osa", "Axis"), pick("Filtr", "Filter"), pick("Menu tiskárny", "Printer menu"),
             pick("Zbytková<br/>odezva", "Residual<br/>response"), pick(f"Vyhlazení<br/>@ {czi(sset.accel)}",
                                                                        f"Smoothing<br/>@ {czi(sset.accel)}"),
             pick("Dopad:<br/>vibrace", "Impact:<br/>vibration"), pick("Dopad:<br/>vyhlazení", "Impact:<br/>smoothing")]]
    for ax, sh in m.shapers.items():
        e = m.evals[ax]
        rows.append([ax, lab(sh), f"Input Shaper → {ax} → {sh.type}, {cz(sh.freq, 1)} Hz", cz(e.max_after_robust),
                     f"{cz(m.smoothing[ax], 3)} mm",
                     colored(SC.delta_rel(e.max_after_robust, rec.evals[ax].max_after_robust)),
                     colored(SC.delta_mm(m.smoothing[ax], rec.smoothing[ax]))])
    return [CondPageBreak(45 * mm),
            P(pick("Pokud lze tiskárnu nastavit jen přes menu", "If the printer can only be set via the menu"), "h2"),
            table(rows, [10, 26, 54, 18, 20, 26, 26])]


def _tests_desc(project: Project, axis: str) -> str:
    groups: dict[str, list] = {}
    for t in project.tests_for(axis):
        groups.setdefault(t.id, []).append(t)
    parts = []
    for tid, ts in groups.items():
        t = ts[0]
        loc = pick("hlava" if t.sensor_location == "hlava" else "podložka", "head" if t.sensor_location == "hlava" else "bed")
        kind = pick("přímý" if t.direct else "křížový", "direct" if t.direct else "cross")
        parts.append(pick(f"typ {tid}: {loc}, směr {t.sensor_direction} ({kind})",
                          f"type {tid}: {loc}, direction {t.sensor_direction} ({kind})"))
    n = len(project.positions_for(axis))
    return pick(f"Buzení {axis} · ", f"Excitation {axis} · ") + " · ".join(parts) + (
        pick(f" · {n} poloh", f" · {n} positions") if n > 1 else "")


def _data_section(project: Project, results: list[AxisResult], figdir: Path) -> list:
    out: list = [CondPageBreak(110 * mm), P(pick("Naměřená data", "Measured data"), "h1")]
    for r in results:
        blk = [KeepTogether([P(pick(f"Osa {r.axis}", f"Axis {r.axis}"), "h2"),
                             P(_tests_desc(project, r.axis) + pick(" · max. odezva bez filtru ",
                                                                   " · max. response without filter ")
                               + cz(r.response.combined.max()), "note"),
                             img(plot_raw(r, figdir / f"data_{r.axis}.png"), 178)]), Spacer(1, 3)]
        rz = [[pick("f [Hz]", "f [Hz]"), pick("Zesílení", "Gain"), pick("Tlumení ζ", "Damping ζ"),
               pick("Viditelné v testu", "Seen in test")]]
        for p in r.peaks:
            rz.append([cz(p.freq, 1), cz(p.height), cz(p.damping, 3) if p.damping else "–",
                       "; ".join(tr(s) for s in p.seen_in) or pick("součet testů", "sum of tests")])
        blk.append(table(rz, [18, 18, 18, 126]))
        if r.response.multi_position:
            poss, prow = position_matrix(r, project)
            rows = [[pick("Test", "Test"), *[tr(p) for p in poss], pick("Rozsah", "Range")]]
            for label, cells, lo, hi, sp in prow:
                rng = "–" if lo is None else f"{cz(lo, 1)}–{cz(hi, 1)}"
                cells = [tr(c) if i18n.LANG == "en" else c.replace(".", ",") for c in cells]
                cells = [c.replace(" Hz", "") for c in cells]
                rows.append([tr(label), *cells, rng])
            wp = (180 - 34 - 26) / len(poss)
            blk += [Spacer(1, 3), table(rows, [34] + [wp] * len(poss) + [26])]
        if r.clips:
            from .firmware import summarize_clips

            items = "; ".join(f"{tr(label)}: " + (tr(c.describe()) if i18n.LANG == "en" else c.describe().replace(".", ","))
                              for _, label, c, n in summarize_clips(r.clips))
            blk += [Spacer(1, 3), P(pick("<b>Rozsah akcelerometru:</b> ", "<b>Accelerometer range:</b> ") + items + ".", "warn")]
        out += blk
    if any(r.response.multi_position for r in results):
        out.append(P(pick("Hlavní špička podle polohy: frekvence [Hz] (zesílení). Hodnocení bere na každé frekvenci "
                          "nejhorší polohu.", "Main peak by position: frequency [Hz] (gain). The evaluation takes the "
                          "worst position at each frequency."), "note"))
    return out


def _m74_section(project: Project, sset: SC.ScenarioSet) -> list:
    cards = [c for c in [sset.recommended, *sset.references] if "Y" in c.evals and c.evals["Y"].m74]
    if not cards:
        return []
    masses = list(cards[0].evals["Y"].m74)
    rows = [[pick("Filtr Y", "Filter Y"), *[f"{m:g} g" for m in masses]]]
    for c in cards:
        e = c.evals["Y"]
        rows.append([f"{c.title}: {lab(c.shapers['Y'])}",
                     *[f"{cz(d['freq'], 1)} Hz → {cz(d['max_after'])}" for d in e.m74.values()]])
    wa = project.weight_adjust_y
    return [CondPageBreak(40 * mm), P(pick("Kompenzace hmotnosti M74 (osa Y)", "Mass compensation M74 (axis Y)"), "h2"),
            table(rows, [80] + [100 / len(masses)] * len(masses), hl=[1]),
            P(pick(f"Firmware snižuje frekvenci Y o {abs(wa.get('frequency_delta', 0)):g} Hz při "
                   f"{wa.get('mass_limit', 0):g} g (lineárně). Frekvence filtru → zbytková odezva, horší případ "
                   "(rezonance se s hmotností neposouvá).",
                   f"The firmware lowers the Y frequency by {abs(wa.get('frequency_delta', 0)):g} Hz at "
                   f"{wa.get('mass_limit', 0):g} g (linear). Filter frequency → residual response, worse case "
                   "(the resonance does not shift with mass)."), "note")]


def _methods_section(results: list[AxisResult], sset: SC.ScenarioSet, project: Project) -> list:
    rec = sset.recommended
    rows = [[pick("Metoda", "Method"), "X", pick("odezva", "response"), pick("vyhl.", "smooth."), "Y",
             pick("odezva", "response"), pick("vyhl.", "smooth.")]]
    by = {r.axis: r for r in results}
    items = [(pick("Doporučeno", "Recommended"), {a: rec.evals[a] for a in rec.axes}),
             (pick("Výběr Klipperu", "Klipper's pick"), {a: by[a].klipper_pick.klipper for a in by})]
    if all(by[a].wizard_eval for a in by):
        items.append((pick("Průvodce firmwaru (M1959)", "Firmware wizard (M1959)"), {a: by[a].wizard_eval for a in by}))
    for name, evs in items:
        row = [name]
        for a in ("X", "Y"):
            e = evs.get(a)
            row += ([lab(e.shaper), cz(e.max_after_robust), cz(S.smoothing(e.shaper, sset.accel), 3)]
                    if e else ["–", "–", "–"])
        rows.append(row)
    return [CondPageBreak(30 * mm), P(pick("Srovnání s jinými metodami výběru", "Comparison with other selection methods"),
                                      "h2"), table(rows, [40, 30, 15, 15, 30, 15, 15], hl=[1])]


def _procedure_section(project: Project) -> list:
    pos = []
    for t in project.tests:
        if t.position_name not in pos:
            pos.append(t.position_name)
    f = [t.sweep.freq for t in project.tests if t.sweep is not None and len(t.sweep.freq)]
    f0 = min(float(x.min()) for x in f) if f else 0
    f1 = max(float(x.max()) for x in f) if f else 0
    step = min(float(min(x[1:] - x[:-1])) for x in f if len(x) > 1) if f else 0
    cmd = next((t.sweep.command for t in project.tests if t.sweep and t.sweep.command), "") or "M958"
    cmd = cmd.split()[0]
    pos_txt = ", ".join(tr(p) for p in pos)
    steps = [[pick("Krok", "Step"), pick("Úkon", "Action")],
             ["1", pick("Kontrola tiskárny: firmware (M115), rozsah akcelerometru, záloha nastavení input shaperu.",
                        "Printer check: firmware (M115), accelerometer range, backup of the input shaper settings.")],
             ["2", pick("Upevnění senzoru podle typu testu, ověření natočení.",
                        "Sensor mounted per test type, orientation verified.")],
             ["3", pick(f"Rozmítání {cmd} {cz(f0, 0)}–{cz(f1, 0)} Hz, krok {cz(step, 2).rstrip('0').rstrip(',.')} Hz, "
                        f"{len(pos)} poloh ({pos_txt}).",
                        f"Sweep {cmd} {cz(f0, 0)}–{cz(f1, 0)} Hz, step {cz(step, 2).rstrip('0').rstrip(',.')} Hz, "
                        f"{len(pos)} positions ({pos_txt}).")],
             ["4", pick("Kontrola dat: úplnost, ořez rozsahu senzoru.", "Data check: completeness, sensor range clipping.")],
             ["5", pick("Výpočet odezvy os, rezonancí a hodnocení všech typů filtrů.",
                        "Axis response, resonances and evaluation of all filter types.")],
             ["6", pick(f"Výběr filtru podle preference vyhlazení při akceleraci vnějších perimetrů "
                        f"{czi(project.print_accel)} mm/s².",
                        f"Filter selection by smoothing preference at external perimeter acceleration "
                        f"{czi(project.print_accel)} mm/s².")]]
    tt = [[pick("Typ", "Type"), pick("Buzená osa", "Excited axis"), pick("Senzor", "Sensor"), pick("Směr", "Direction"),
           pick("Druh", "Kind"), pick("Buzení [m/s²]", "Excitation [m/s²]"), pick("Běhů", "Runs")]]
    seen: dict[str, list] = {}
    for t in project.tests:
        seen.setdefault(t.id, []).append(t)
    for tid, ts in seen.items():
        t = ts[0]
        exc = [float(x.sweep.excitation.mean()) for x in ts if x.sweep is not None and len(x.sweep.excitation)]
        tt.append([tid, t.excited_axis,
                   pick("hlava" if t.sensor_location == "hlava" else "podložka",
                        "head" if t.sensor_location == "hlava" else "bed"),
                   t.sensor_direction, pick("přímý" if t.direct else "křížový", "direct" if t.direct else "cross"),
                   cz(sum(exc) / len(exc), 1) if exc else "–", str(len(ts))])
    return [CondPageBreak(70 * mm), P(pick("Postup měření", "Measurement procedure"), "h1"), table(steps, [14, 166]),
            Spacer(1, 4), table(tt, [14, 22, 26, 26, 24, 34, 34])]


def _method_table(project: Project) -> list:
    rows = [[pick("Veličina", "Quantity"), pick("Definice", "Definition")],
            [pick("Odezva osy", "Axis response"),
             pick("Kvadratický součet testů buzené osy v každé poloze, pro hodnocení maximum přes polohy. Přímý test "
                  "max(G − 1, 0), křížový G (jen špičky se zesílením ≥ 1).",
                  "Root sum of squares of the tests of the excited axis at each position, maximum over positions for "
                  "the evaluation. Direct test max(G − 1, 0), cross test G (only peaks with gain ≥ 1).")],
            [pick("Filtry", "Filters"),
             pick("ZV, MZV, ZVD, EI, 2HUMP_EI, 3HUMP_EI podle vzorců firmwaru (shodné s Klipperem), ζ filtru 0,1.",
                  "ZV, MZV, ZVD, EI, 2HUMP_EI, 3HUMP_EI per the firmware formulas (same as Klipper), filter ζ 0.1.")],
            [pick("Zbytková odezva", "Residual response"),
             pick("max(odezva × přenos filtru); nejhorší přes ζ systému (0,075 / 0,1 / 0,15 + naměřené) a posun "
                  "rezonancí −8 / −4 / 0 / +4 %. 1,00 = stejně velká jako buzení.",
                  "max(response × filter transfer); worst over system ζ (0.075 / 0.1 / 0.15 + measured) and resonance "
                  "shift −8 / −4 / 0 / +4 %. 1.00 = as large as the excitation.")],
            [pick("Vyhlazení", "Smoothing"),
             pick(f"Klipperova definice (SCV 5 mm/s) při akceleraci vnějších perimetrů z tiskového profilu "
                  f"({czi(project.print_accel)} mm/s²)"
                  + (f"; strop stroje {czi(project.machine_accel)} mm/s² je horní mez." if project.machine_accel else "."),
                  f"Klipper definition (SCV 5 mm/s) at the external perimeter acceleration from the print profile "
                  f"({czi(project.print_accel)} mm/s²)"
                  + (f"; the machine limit {czi(project.machine_accel)} mm/s² is the upper bound."
                     if project.machine_accel else "."))],
            [pick("Výběr", "Selection"),
             pick("Frekvence s vyhlazením v mezích třídy; nejnižší zbytková odezva (tolerance 10 %), pak nejmenší "
                  "vyhlazení. Typy z menu (ZVD, MZV, EI) mají v toleranci přednost.",
                  "Frequencies with smoothing within the class limit; lowest residual response (10 % tolerance), then "
                  "smallest smoothing. Menu types (ZVD, MZV, EI) are preferred within the tolerance.")],
            [pick("Alternativy", "Alternatives"),
             pick("Nejlepší volba ostatních tříd a druhý nejlepší typ filtru; varianty shodné s doporučením se neuvádí.",
                  "Best choice of the other classes and the second best filter type; variants equal to the "
                  "recommendation are not listed.")],
            [pick("Omezení", "Limitations"),
             pick("Každý test proběhl jednou. Bez fáze nejde spočítat pohyb trysky vůči podložce, sloučení testů je odhad "
                  "shora. Výsledek je model.",
                  "Each test ran once. Without phase the nozzle motion relative to the bed cannot be computed; combining "
                  "tests is an upper estimate. The result is a model.")]]
    return [KeepTogether([P(pick("Metoda vyhodnocení", "Evaluation method"), "h1"), table(rows, [32, 148])])]


def _validation_section(validation: list[dict]) -> list:
    out = [CondPageBreak(40 * mm), P(pick("Ověření tiskem", "Print validation"), "h2")]
    for v in validation:
        sch = v.get("schedule_data")
        out.append(P(f"<b>{v['date']}</b>: {v.get('schedule')}" + (f". {v['note']}" if v.get("note") else ""), "note"))
        if not sch:
            continue
        rows = [[pick("Pásmo", "Band"), pick("Výška [mm]", "Height [mm]"), pick("Nastavení", "Setting"),
                 pick("Hodnocení (1–5)", "Rating (1–5)")]]
        best = None
        for b in sch["bands"]:
            z = f"{cz(b['z_from'], 1)} – {cz(b['z_to'], 1)}" if b["z_to"] is not None else pick("od ", "from ") + cz(b["z_from"], 1)
            if b["index"] == v.get("best_band"):
                best = len(rows)
            rows.append([str(b["index"]), z, b["label"], str(v["scores"].get(str(b["index"]), "–"))])
        out.append(table(rows, [16, 30, 100, 34], hl=(best,) if best else ()))
    return out


# ---------------------------------------------------------------------------
def build_pdf(project: Project, results: list[AxisResult], out_pdf: Path, validation: list[dict] | None = None,
              pref: str | None = None) -> Path:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    figdir = out_pdf.parent
    sset = SC.build(project, results, pref)
    rec = sset.recommended
    fwp = project.fw_profile()
    created = (date.today().isoformat() if i18n.LANG == "en" else date.today().strftime("%d. %m. %Y").lstrip("0"))
    n_pos = max((len(project.positions_for(r.axis)) for r in results), default=1)
    n_types = len({t.id for t in project.tests})
    sub = [project.printer or "Prusa", pick("firmware ", "firmware ") + tr(fwp.label()), project.name,
           pick(f"{len(project.tests)} rozmítání ({n_types} typy testu × {n_pos} poloh)",
                f"{len(project.tests)} sweeps ({n_types} test types × {n_pos} positions)"),
           pick(f"hodnoceno při akceleraci vnějších perimetrů {czi(project.print_accel)} mm/s²",
                f"evaluated at external perimeter acceleration {czi(project.print_accel)} mm/s²")
           + (pick(f" (strop stroje {czi(project.machine_accel)})", f" (machine limit {czi(project.machine_accel)})")
              if project.machine_accel else ""),
           pick("report ", "report ") + created]
    if project.sensor_note:
        sub.insert(3, pick("senzor: ", "sensor: ") + project.sensor_note)
    story: list = [P(pick("Input shaper – protokol měření", "Input shaper – measurement report"), "title"), Spacer(1, 2),
                   P(" · ".join(s for s in sub if s), "sub"), Spacer(1, 7)]
    story.append(card(rec, sset, results, figdir))
    story.append(P(pick("* Zbytková odezva: maximum po filtru, nejhorší případ přes tlumení systému, posun rezonancí "
                        "−8 až +4 % a všechny polohy; 1,00 = stejně velká jako buzení. Tečka = vyhlazení při akceleraci "
                        "vnějších perimetrů. Všechny karty mají stejné měřítko os.",
                        "* Residual response: maximum after the filter, worst case over system damping, resonance shift "
                        "−8 to +4 % and all positions; 1.00 = as large as the excitation. Dot = smoothing at external "
                        "perimeter acceleration. All cards use the same axis scales."), "note"))
    story += _criteria_table(sset)

    if sset.alternatives:
        story.append(CondPageBreak(150 * mm))
        story.append(P(pick("Alternativní nastavení", "Alternative settings"), "h1"))
        skipped = [c.name for c in sset.skipped]
        story.append(P(pick("Jen varianty, které se od doporučení liší. Dopad: zelená = zlepšení, červená = zhoršení.",
                            "Only variants that differ from the recommendation. Impact: green = better, red = worse.")
                       + (pick(f" Bez samostatné varianty: {', '.join(skipped)}.",
                               f" No separate variant: {', '.join(skipped)}.") if skipped else ""), "note"))
        for sc in sset.alternatives:
            story.append(card(sc, sset, results, figdir, rec))
    if sset.references:
        story.append(CondPageBreak(150 * mm))
        story.append(P(pick("Referenční nastavení", "Reference settings"), "h1"))
        for sc in sset.references:
            story.append(card(sc, sset, results, figdir, rec))
    story += _menu_note(sset)
    story += _data_section(project, results, figdir)
    story += _m74_section(project, sset)
    story += _methods_section(results, sset, project)
    story += _procedure_section(project)
    story += _method_table(project)
    if validation:
        story += _validation_section(validation)

    def footer(c, d):
        c.saveState()
        c.setFont("DejaVu", 7)
        c.setFillColor(INK2)
        c.drawString(15 * mm, 9 * mm, "Input Shaper Tuner · Prusa MK3.5 / MK4")
        c.drawRightString(195 * mm, 9 * mm, pick("strana ", "page ") + str(d.page))
        c.setStrokeColor(RULE)
        c.line(15 * mm, 12 * mm, 195 * mm, 12 * mm)
        c.restoreState()

    doc = SimpleDocTemplate(str(out_pdf), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=13 * mm,
                            bottomMargin=17 * mm, title=pick("Input shaper – protokol měření", "Input shaper report"),
                            author="Input Shaper Tuner")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out_pdf
