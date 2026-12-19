"""PDF report (reportlab). Čeština přes DejaVu Sans z matplotlibu (funguje i na Windows)."""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from . import shapers as S
from .analysis import AxisResult, ShaperEval
from .project import Project
from .report import plot_selection, plot_shapers, plot_tests

_FONT_DIR = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
pdfmetrics.registerFont(TTFont("DejaVu", str(_FONT_DIR / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(_FONT_DIR / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFont(TTFont("DejaVuMono", str(_FONT_DIR / "DejaVuSansMono.ttf")))
pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold", italic="DejaVu", boldItalic="DejaVu-Bold")

INK = colors.HexColor("#191919")
INK2 = colors.HexColor("#666666")
RULE = colors.HexColor("#d9d9d9")
ACCENT = colors.HexColor("#257de0")
FILL = colors.HexColor("#f3f6fa")

ST = {
    "title": ParagraphStyle("title", fontName="DejaVu-Bold", fontSize=18, leading=22, textColor=INK, spaceAfter=4),
    "sub": ParagraphStyle("sub", fontName="DejaVu", fontSize=9.5, leading=13, textColor=INK2, spaceAfter=10),
    "h1": ParagraphStyle("h1", fontName="DejaVu-Bold", fontSize=13.5, leading=17, textColor=INK, spaceBefore=12, spaceAfter=6),
    "h2": ParagraphStyle("h2", fontName="DejaVu-Bold", fontSize=11, leading=14, textColor=INK, spaceBefore=8, spaceAfter=4),
    "p": ParagraphStyle("p", fontName="DejaVu", fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=5, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName="DejaVu", fontSize=8, leading=10.5, textColor=INK2, spaceAfter=4),
    "cell": ParagraphStyle("cell", fontName="DejaVu", fontSize=7.8, leading=9.6, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName="DejaVu-Bold", fontSize=7.8, leading=9.6, textColor=INK),
    "code": ParagraphStyle("code", fontName="DejaVuMono", fontSize=9, leading=12.5, textColor=INK,
                           backColor=FILL, borderPadding=6, leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=10),
}


def cz(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def czi(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def lab(sh: S.Shaper) -> str:
    return f"{sh.type} {cz(sh.freq, 1).rstrip('0').rstrip(',')} Hz"


def _p(text: str, style: str = "p") -> Paragraph:
    return Paragraph(text, ST[style])


def _table(rows: list[list], widths: list[float], header: bool = True, bold_rows=()) -> Table:
    data = []
    for i, r in enumerate(rows):
        st = "cellb" if (header and i == 0) or i in bold_rows else "cell"
        data.append([c if not isinstance(c, str) else Paragraph(c, ST[st]) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        style += [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK2), ("BACKGROUND", (0, 0), (-1, 0), FILL)]
    for i in bold_rows:
        style.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor("#eaf2fc")))
    t.setStyle(TableStyle(style))
    return t


def _img(path: Path, width: float = 180 * mm) -> Image:
    im = Image(str(path))
    ratio = im.imageHeight / im.imageWidth
    im.drawWidth, im.drawHeight = width, width * ratio
    return im


def _eval_rows(items: list[tuple[str, ShaperEval]]) -> list[list[str]]:
    rows = [["", "Filtr", "Zbytek na špičkách", "Max. odezva", "±posun", "Vyhlazení [mm]*", "Max. akcel. [mm/s²]"]]
    for name, e in items:
        res = "<br/>".join(f"{cz(f, 1)} Hz: {v*100:.0f} %" for f, v in e.peak_residuals.items())
        rows.append([name, lab(e.shaper), res, cz(e.max_after), cz(e.max_after_robust), cz(e.smoothing, 3), czi(e.max_accel)])
    return rows


EVAL_W = [36 * mm, 30 * mm, 34 * mm, 18 * mm, 16 * mm, 20 * mm, 24 * mm]


def _axis_section(r: AxisResult, project: Project, figdir: Path) -> list:
    out: list = [PageBreak(), _p(f"Osa {r.axis}", "h1")]
    tests = [t for t in project.tests_for(r.axis) if t.position_name == "střed"] or project.tests_for(r.axis)
    desc = "; ".join(
        f"test {t.id}: senzor na {'hlavě' if t.sensor_location == 'hlava' else 'podložce'}, směr {t.sensor_direction}"
        + (" (přímý)" if t.direct else "") for t in tests)
    out.append(_p(f"Buzení osou {r.axis}. {desc}. Nejvyšší odezva bez filtru: <b>{cz(r.response.combined.max())}</b>."))
    out.append(_img(plot_tests(r, figdir)))
    if r.response.multi_position:
        out.append(_p("Plná čára: měření ve středu. Pásmo: rozsah přes všechny polohy. Přerušovaná: dolní odhad druhé osy čipu "
                      "(jen křížové testy). U přímého testu je odečten pohyb motoru (zesílení − 1).", "small"))
        from .report import position_matrix

        poss, prow = position_matrix(r, project)
        out.append(_p("Frekvence hlavní špičky podle polohy", "h2"))
        rows = [["Test", *poss, "Rozsah"]]
        for label, cells, lo, hi, sp in prow:
            rng = "–" if lo is None else f"{cz(lo, 1)}–{cz(hi, 1)} Hz<br/>(±{cz(sp / 2, 1)} %)"
            rows.append([label, *[c.replace(".", ",") for c in cells], rng])
        w = 178 * mm
        out.append(_table(rows, [34 * mm] + [(w - 64 * mm) / len(poss)] * len(poss) + [30 * mm]))
        out.append(_p("V závorce zesílení. Hodnocení shaperů bere v každé frekvenci nejhorší polohu, "
                      "takže doporučení platí po celé ploše.", "small"))
    else:
        out.append(_p("Plné čáry: měřená osa čipu. Přerušované: dolní odhad druhé osy čipu ze sloupce Z (jen křížové testy). "
                      "U přímého testu je odečten pohyb motoru (zesílení − 1).", "small"))
    if r.clips:
        fw = project.fw_profile()
        from .firmware import summarize_clips

        items = "; ".join(f"{label}: {c.describe().replace('.', ',')}" for _, label, c, n in summarize_clips(r.clips))
        out.append(_p(f"<b>Rozsah akcelerometru.</b> {items}. Firmware {fw.label()}. "
                      + ("Blízko meze hrozí ořez, který zplošťuje vrchol a přidává falešné špičky. Pomůže měření se slabším "
                         "buzením nebo firmware 9.2.1+ (±4 g)." if fw.clip_risk else ""), "small"))

    out.append(_p("Rezonance", "h2"))
    rows = [["Frekvence", "Odezva (součet)", "Tlumení (odhad)", "Kde je vidět"]]
    for p in r.peaks:
        rows.append([f"{cz(p.freq, 1)} Hz", cz(p.height), cz(p.damping, 3) if p.damping else "–",
                     "; ".join(p.seen_in) or "součet testů"])
    out.append(_table(rows, [22 * mm, 26 * mm, 26 * mm, 104 * mm]))
    out.append(_p(f"Tlumení systému použitá při hodnocení: {', '.join(cz(d, 3) for d in r.dampings)}. "
                  "Odhad tlumení z šířky špičky je při kroku 1 Hz hrubý.", "small"))

    out.append(_p("Srovnání filtrů", "h2"))
    items = [("Doporučeno", r.recommended.best)]
    if r.menu_pick.type != r.recommended.type:
        items.append(("Nejlepší z menu", r.menu_pick.best))
    items.append(("Výběr Klipperu", r.klipper_pick.klipper))
    if r.wizard_eval:
        items.append(("Průvodce na displeji (emulace)", r.wizard_eval))
    items += list(r.compare.items())
    out.append(_table(_eval_rows(items), EVAL_W, bold_rows=(1,)))
    out.append(_p("Zbytek = kolik procent kmitání na dané frekvenci filtr propustí (nejhorší případ přes tlumení). "
                  "Max. odezva = nejvyšší zbytková odezva po filtru; ±posun = totéž, když se rezonance posunou o −8 až +4 %. "
                  f"Max. akcelerace = nejvyšší akcelerace, při které vyhlazení rohů nepřekročí {cz(project.target_smoothing)} mm. "
                  f"* Vyhlazení při akceleraci tisku {czi(project.print_accel)} mm/s².",
                  "small"))
    out.append(KeepTogether([_img(plot_shapers(r, figdir, plot_selection(r))),
                             _p("Svislá osa je logaritmická.", "small")]))

    out.append(_p("Nejlepší frekvence pro každý typ", "h2"))
    fits = sorted(r.fits, key=lambda t: t.best.max_after_robust)
    out.append(_table(_eval_rows([(tf.type + (" (menu)" if tf.type in S.MENU_TYPES else ""), tf.best) for tf in fits]), EVAL_W))

    m74_items = [(n, e) for n, e in [("Doporučeno", r.recommended.best), *r.compare.items()] if e.m74]
    if m74_items:
        block = [_p("Kompenzace hmotnosti (M74)", "h2")]
        block.append(_p("Firmware během tisku snižuje frekvenci shaperu Y podle hmotnosti výtisku (výchozí MK3.5: o 20 Hz při 800 g, "
                      "lineárně). Tabulka ukazuje posunutou frekvenci a nejvyšší odezvu v horším případě, kdy rezonance zůstane na "
                      "místě. Pokud rezonance s hmotností klesá stejně rychle, platí hodnoty bez posunu. Ověřit to jde měřením "
                      "se závažím na podložce."))
        masses = list(m74_items[0][1].m74)
        rows = [["Filtr", *[f"{m:g} g na podložce" for m in masses]]]
        for n, e in m74_items:
            rows.append([f"{n}: {lab(e.shaper)}",
                         *[f"{cz(d['freq'], 1)} Hz → {cz(d['max_after'])}" for d in e.m74.values()]])
        block.append(_table(rows, [70 * mm] + [54 * mm] * len(masses), bold_rows=(1,)))
        out.append(KeepTogether(block))
    return out


def _tower_suggestion(results: list[AxisResult]) -> list:
    out = [_p("Navržená validační věž", "h2"),
           _p("Před uložením do EEPROM ověř doporučení tiskem. Nasliceuj ringing věž nebo kostku (textový G-kód, ne .bgcode) "
              "a nech do ní vložit nastavení po pásmech. Testuj vždy jednu osu, druhou nech na doporučené hodnotě. "
              "Pásma pak ohodnoť 1–5 (příkaz <font name='DejaVuMono'>rate</font>) a hodnocení se objeví v reportu.")]
    for r in results:
        cands = [r.recommended.best.shaper]
        order = [r.menu_pick.best, *list(r.compare.values())[:1], r.klipper_pick.klipper, *list(r.compare.values())[1:]]
        for e in order:
            dup = any(e.shaper.type == c.type and abs(e.shaper.freq - c.freq) < 2.0 for c in cands)
            if not dup and len(cands) < 4:
                cands.append(e.shaper)
        other = [x for x in results if x.axis != r.axis]
        fixed = " ".join(f'--fixed {o.axis}={o.recommended.best.shaper.type}@{o.recommended.best.shaper.freq:g}' for o in other)
        bands = " ".join(f"--band {r.axis}={c.type}@{c.freq:g}" for c in cands)
        out.append(_p(f"<b>Osa {r.axis}:</b> " + ", ".join(lab(c) for c in cands) + "."))
        out.append(Preformatted(f"python -m tuner tower vez.gcode -o vez_{r.axis}.gcode \\\n  --start 2 --height 8 \\\n"
                                f"  {bands} \\\n  {fixed}", ST["code"]))
    return out


def _validation_section(validation: list[dict]) -> list:
    out = [_p("Ověření tiskem", "h2")]
    for v in validation:
        sch = v.get("schedule_data")
        out.append(_p(f"<b>{v['date']}</b>: {v.get('schedule')}" + (f". {v['note']}" if v.get("note") else "")))
        if not sch:
            out.append(_p("Rozvrh věže nebyl nalezen.", "small"))
            continue
        rows = [["Pásmo", "Výška [mm]", "Nastavení", "Hodnocení (1–5)"]]
        best_row = None
        for b in sch["bands"]:
            z = f"{cz(b['z_from'], 1)} – {cz(b['z_to'], 1)}" if b["z_to"] is not None else f"od {cz(b['z_from'], 1)}"
            score = v["scores"].get(str(b["index"]), "–")
            if b["index"] == v.get("best_band"):
                best_row = len(rows)
            rows.append([str(b["index"]), z, b["label"], str(score)])
        out.append(_table(rows, [16 * mm, 30 * mm, 100 * mm, 30 * mm], bold_rows=(best_row,) if best_row else ()))
        if sch.get("fixed"):
            out.append(_p("Pevně po celou věž: " + ", ".join(f"{f['axis']} {f['type']} {cz(f['freq'], 1)} Hz" for f in sch["fixed"])
                          + ". Kompenzace hmotnosti vypnutá (M74 W0).", "small"))
    return out


METHOD = [
    "<b>Data:</b> výstupy <font name='DejaVuMono'>M959</font> (rozmítání, buzení ~2,5 m/s², zesílení = naměřené zrychlení / budicí zrychlení). "
    "MK3.5 čte jen jednu vodorovnou osu čipu (sloupce X a Y jsou shodné), sloupec Z je směs 0,707·(osa 1 + osa 2).",
    "<b>Odezva osy:</b> kvadratický součet všech testů dané osy buzení. U přímého testu se odečte pohyb motoru, max(G − 1, 0). "
    "U křížových testů se bere G a navíc dolní odhad druhé osy čipu √2·Z − G.",
    "<b>Shapery:</b> pulzy podle firmwaru (shodné s Klipperem), tlumení shaperu 0,1, R = 20. Zbytek se počítá pro nejhorší tlumení systému "
    "(0,075 / 0,1 / 0,15 jako Klipper a naměřené tlumení hlavní špičky). Vyhlazení a max. akcelerace podle Klipperu (SCV 5 mm/s). "
    "Výpočet je ověřený proti příkladům z dokumentace Klipperu.",
    "<b>Výběr:</b> jen frekvence, které při cílovém vyhlazení dovolí akceleraci tisku navýšenou o rezervu. Z nich ty s nejnižší zbytkovou odezvou "
    "při posunu rezonancí −8 až +4 % (tolerance 10 %) a mezi nimi nejmenší vyhlazení. Typy z menu tiskárny mají v toleranci přednost.",
    "<b>Klipper</b> vybírá podle skóre vyhlazení × zbytkové vibrace nad prahem 5 %. Když jsou vibrace všude kolem 0 %, rozhoduje "
    "skoro jen vyhlazení a slabší mód může zůstat netlumený. <b>Průvodce na displeji</b> (M1959) je emulovaný: jen přímý test, 30–80 Hz, "
    "ZVD/MZV/EI, bez omezení vyhlazení.",
    "<b>Omezení:</b> každý test proběhl jednou s krokem 1 Hz. Bez fáze nejde spočítat pohyb trysky vůči podložce, sloučení testů je "
    "proto odhad shora. Výsledek je model. Rozhoduje zkušební tisk.",
]


def build_pdf(project: Project, results: list[AxisResult], out_pdf: Path, validation: list[dict] | None = None) -> Path:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    figdir = out_pdf.parent
    story: list = []
    story.append(_p("Input shaper: rezonance a doporučené nastavení", "title"))
    fwp = project.fw_profile()
    story.append(_p(f"{project.name} · {project.printer} · firmware {fwp.label()} · " + (f"senzor: {project.sensor_note} · " if project.sensor_note else "") + f"report vytvořen {date.today().strftime('%d. %m. %Y').lstrip('0')}", "sub"))

    story.append(_p("Doporučené nastavení", "h1"))
    rows = [["Osa", "Doporučeno", "Max. odezva<br/>bez filtru → po filtru", "Max. akcelerace", "Alternativa z menu"]]
    for r in results:
        e = r.recommended.best
        alt = lab(r.menu_pick.best.shaper) + f" ({cz(r.menu_pick.best.max_after)})" if r.menu_pick.type != r.recommended.type else "–"
        rows.append([r.axis, f"<b>{lab(e.shaper)}</b>", f"{cz(r.response.combined.max())} → {cz(e.max_after)}",
                     f"{czi(e.max_accel)} mm/s²", alt])
    story.append(_table(rows, [14 * mm, 40 * mm, 40 * mm, 32 * mm, 52 * mm]))
    story.append(Spacer(1, 4))
    code = [f"{r.recommended.best.shaper.gcode(r.axis):22s}; {r.axis}: {lab(r.recommended.best.shaper)}" for r in results]
    code.append("M593 W1                ; uložit do EEPROM (až po ověření tiskem)")
    story.append(Preformatted("\n".join(code), ST["code"]))
    notes = []
    for r in results:
        e = r.recommended.best
        if e.shaper.type not in S.MENU_TYPES:
            notes.append(f"{e.shaper.type} na ose {r.axis} není v menu tiskárny (jen ZVD, MZV, EI). Nastavuje se G-kódem a "
                         f"<font name='DejaVuMono'>M593 W1</font> ho uloží. V menu ho raději nepřepínej. Pokud chceš zůstat u menu, "
                         f"použij {lab(r.menu_pick.best.shaper)}.")
        kp = r.klipper_pick.klipper
        notes.append(f"Osa {r.axis}: Klipperova metoda by vybrala {lab(kp.shaper)} (max. odezva {cz(kp.max_after)}), "
                     + (f"emulovaný průvodce na displeji {lab(r.wizard_eval.shaper)} ({cz(r.wizard_eval.max_after)})."
                        if r.wizard_eval else ""))
    crit = (f"Kritéria: {project.criteria}. " if project.criteria else "")
    notes.append(crit + f"Shaper musí unést akceleraci {czi(project.print_accel)} mm/s² (rezerva "
                 f"{round((project.accel_margin - 1) * 100)} %) při vyhlazení nejvýš {cz(project.target_smoothing)} mm."
                 + ("" if not project.perimeter_accel else
                    " Vyhlazení při akceleraci vnějších perimetrů " + czi(project.perimeter_accel) + " mm/s²: "
                    + ", ".join(f"{r.axis} {cz(S.smoothing(r.recommended.best.shaper, project.perimeter_accel), 3)} mm" for r in results) + "."))
    for n in notes:
        story.append(_p(n))
    story += _validation_section(validation) if validation else _tower_suggestion(results)

    for r in results:
        story += _axis_section(r, project, figdir)

    story.append(PageBreak())
    story.append(_p("Metoda", "h1"))
    for m in METHOD:
        story.append(_p(m))
    story.append(_p("Měření", "h2"))
    rows = [["Test", "Poloha", "Příkaz", "Senzor", "Vzorkování", "Buzení / špička", "Hlášky"]]
    for t in project.tests:
        sw = t.sweep
        pos = t.position
        poss = f"{t.position_name}" + (f"<br/>X{pos['x']:g} Y{pos['y']:g}" if pos else "")
        exc = f"{cz(sw.excitation.mean(), 1)} / {cz(sw.accel[:, 0].max(), 1)} m/s²" if len(sw.freq) else "–"
        rows.append([t.id, poss, (sw.command or "–").replace(" (po bodech)", "<br/>(po bodech)"),
                     f"{t.sensor_location}, směr {t.sensor_direction}" + (f" ({t.note})" if t.note else ""),
                     f"{cz(sw.sample_freq, 0)} Hz" if sw.sample_freq else "–", exc,
                     "; ".join(sw.messages)[:100] or "–"])
    story.append(_table(rows, [10 * mm, 22 * mm, 36 * mm, 32 * mm, 18 * mm, 26 * mm, 34 * mm]))
    story.append(_p("Měření „po bodech“ (M958) nemění nastavení shaperu. Starší měření přes M959 na konci nastaví vlastní "
                    "výsledek (ZV) do paměti tiskárny a u křížových testů s malým zesílením může firmware spadnout "
                    "(tlumení ≥ 1).", "small"))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("DejaVu", 7.5)
        canvas.setFillColor(INK2)
        canvas.drawString(15 * mm, 10 * mm, "MK3.5 Input Shaper Tuner")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"strana {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(out_pdf), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title="Input shaper report", author="MK3.5 Input Shaper Tuner")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out_pdf


if os.environ.get("TUNER_DEBUG_FONTS"):
    print(_FONT_DIR)
