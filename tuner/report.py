"""Výstupy analýzy: grafy (PNG), souhrn (Markdown), data (CSV, JSON)."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from . import shapers as S  # noqa: E402
from .analysis import AxisResult, ShaperEval  # noqa: E402
from .project import Project  # noqa: E402
from .i18n import pick, thousands, tr  # noqa: E402

# Referenční paleta (dataviz skill, světlý režim), sloty v pevném pořadí
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
NEUTRAL = "#8a8a8a"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"


def _style(ax, title: str, ylabel: str):
    ax.set_title(tr(title), loc="left", fontsize=11, color=TEXT, pad=10)
    ax.set_xlabel(pick("frekvence [Hz]", "frequency [Hz]"), color=TEXT2)
    ax.set_ylabel(ylabel, color=TEXT2)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#bdbdbd")
    ax.tick_params(colors=TEXT2)


def plot_tests(res: AxisResult, out: Path) -> Path:
    if res.response.multi_position:
        return plot_tests_positions(res, out)
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=150)
    color_of: dict[str, str] = {}
    for c in res.response.channels:
        col = color_of.setdefault(c.test_id, SERIES[len(color_of) % len(SERIES)])
        ax.plot(c.freq, c.value, color=col, linewidth=1.2 if c.estimated else 2.0,
                linestyle=(0, (4, 3)) if c.estimated else "-",
                label=tr(c.label))
    ax.set_ylim(0, ax.get_ylim()[1] * 1.12)
    top = ax.get_ylim()[1]
    for k, p in enumerate(res.peaks):
        ax.axvline(p.freq, color=NEUTRAL, linewidth=0.8, linestyle=":")
        ax.annotate(f"{p.freq:.1f} Hz", (p.freq, top), xytext=(3, -11 - 11 * (k % 3)), textcoords="offset points",
                    fontsize=8, color=TEXT2)
    _style(ax, pick(f"Osa {res.axis}: rezonanční zesílení v jednotlivých testech", f"Axis {res.axis}: resonance gain in each test"),
           pick("zesílení nad pohyb motoru [–]", "gain above motor motion [–]"))
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
    _zero_note(fig, res)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_testy.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def _zero_note(fig, res: AxisResult) -> None:
    if any(not c.estimated and c.direct for c in res.response.channels):
        fig.text(0.99, 0.005, pick("Přímý test: od zesílení je odečten pohyb motoru (G − 1). Hodnota 0 = díl nekmitá víc, "
                 "než ho motor táhne, nejde o chybějící data.", "Direct test: motor motion is subtracted from the gain (G − 1). "
                 "A value of 0 means the part does not vibrate more than the motor moves it, not missing data."), ha="right", va="bottom", fontsize=7, color=TEXT2)


def plot_tests_positions(res: AxisResult, out: Path) -> Path:
    """Více poloh: jeden graf na test. Pásmo = rozsah přes polohy, čára = střed, přerušovaná = odhad druhé osy (střed)."""
    chans = res.response.channels
    ids = list(dict.fromkeys(c.test_id for c in chans))
    fig, axes = plt.subplots(len(ids), 1, figsize=(10, 2.6 * len(ids) + 0.8), dpi=150, sharex=True, squeeze=False)
    f = res.response.freq
    for k, (tid, ax) in enumerate(zip(ids, axes[:, 0])):
        col = SERIES[k % len(SERIES)]
        main = [c for c in chans if c.test_id == tid and not c.estimated]
        vals = np.array([np.interp(f, c.freq, c.value) for c in main])
        ax.fill_between(f, vals.min(axis=0), vals.max(axis=0), color=col, alpha=0.22, linewidth=0,
                        label=pick(f"rozsah přes {len(main)} poloh", f"range over {len(main)} positions"))
        center = next((c for c in main if c.position == "střed"), main[0])
        ax.plot(center.freq, center.value, color=col, linewidth=2.0, label=tr(f"{center.base_label} – {center.position}"))
        est = next((c for c in chans if c.test_id == tid and c.estimated and c.position == center.position), None)
        if est is not None and est.value.max() > 0.2:
            ax.plot(est.freq, est.value, color=col, linewidth=1.2, linestyle=(0, (4, 3)), label=pick("druhá osa čipu (odhad)", "second chip axis (estimate)"))
        pk = [p for p in res.position_peaks if p.test_id == tid and not p.weak]
        if pk:
            fs = [p.freq for p in pk]
            ax.annotate(pick("hlavní špička", "main peak") + f" {min(fs):.1f}–{max(fs):.1f} Hz", (0.99, 0.92), xycoords="axes fraction",
                        ha="right", fontsize=8, color=TEXT2)
        _style(ax, center.base_label, pick("zesílení [–]", "gain [–]"))
        ax.set_xlabel("")
        ax.set_ylim(bottom=0)
        ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    axes[-1, 0].set_xlabel(pick("frekvence [Hz]", "frequency [Hz]"), color=TEXT2)
    _zero_note(fig, res)
    fig.suptitle(pick(f"Osa {res.axis}: rezonanční zesílení podle testu a polohy", f"Axis {res.axis}: resonance gain by test and position"), x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_testy.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_shapers(res: AxisResult, out: Path, extra: dict[str, ShaperEval]) -> Path:
    f = res.response.freq
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=150)
    floor = 0.011  # logaritmická osa: nuly (pod pohybem motoru) kreslit u spodního okraje
    ax.plot(f, np.maximum(res.response.combined, floor), color=NEUTRAL, linewidth=2.0, label=pick("bez filtru (součet testů", "no filter (sum of tests") + (pick(", nejhorší poloha)", ", worst position)") if res.response.multi_position else ")"))
    for i, (name, ev) in enumerate(extra.items()):
        y = res.response.combined * S.worst_response(ev.shaper, f, res.dampings)
        ax.plot(f, np.maximum(y, floor), color=SERIES[i], linewidth=2.0, label=f"{tr(name)}: {ev.shaper.label()} (max {ev.max_after:.2f})")
    _style(ax, pick(f"Osa {res.axis}: odezva po filtru (nejhorší případ přes tlumení)", f"Axis {res.axis}: response after filter (worst case over damping)"),
           pick("zbytková odezva [–]", "residual response [–]"))
    ax.set_yscale("log")
    ax.set_ylim(0.01, max(10, res.response.combined.max() * 1.3))
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_filtry.png"
    fig.savefig(path)
    plt.close(fig)
    return path


REF_NAMES = ("Původní v tiskárně", "Tovární")


def ref_items(res: AxisResult) -> list:
    """Srovnávací nastavení do výstupů: jen původní v tiskárně a tovární (ne vlastní pojmenovaná nastavení)."""
    return [(n, e) for n, e in res.compare.items() if n in REF_NAMES]


def _ev_row(name: str, e: ShaperEval) -> str:
    res = " · ".join(f"{f:.1f}: {v*100:.0f} %" for f, v in e.peak_residuals.items())
    return (f"| {tr(name)} | **{e.shaper.label()}** | {res} | {e.max_after:.2f} | {e.max_after_robust:.2f} | "
            f"{e.energy_left*100:.1f} % | {e.vibrations*100:.1f} % | {e.smoothing:.3f} | {thousands(e.max_accel)} |")


def table_head(accel: float) -> str:
    sm = pick(f"Vyhlazení při {thousands(accel)} mm/s² [mm]", f"Smoothing at {thousands(accel)} mm/s² [mm]")
    cols = pick(["Filtr", "Zbytek na špičkách (Hz: %)", "Max. odezva", "Max. odezva ±posun", "Zbylá energie",
                 "Klipper vibrations", sm, "Max. akcelerace [mm/s²]"],
                ["Filter", "Residual at peaks (Hz: %)", "Max. response", "Max. response ±shift", "Energy left",
                 "Klipper vibrations", sm, "Max. acceleration [mm/s²]"])
    return "| | " + " | ".join(cols) + " |\n|---|---|---|---|---|---|---|---|---|"


def clip_md(res: AxisResult, project: Project) -> list[str]:
    L = [pick("### Rozsah akcelerometru", "### Accelerometer range")]
    from .firmware import summarize_clips

    for tid, label, c, n in summarize_clips(res.clips):
        what = (pick("měření bylo nejspíš ořezané", "the measurement was most likely clipped") if c.level == "orez"
                else pick("hrozí ořez měření", "the measurement is close to clipping"))
        label = tr(label)
        L.append(f"- {label[0].upper() + label[1:]}: {tr(c.describe())}, {what}.")
    fw = project.fw_profile()
    if fw.clip_risk:
        L.append("")
        L.append(pick(f"Firmware {fw.label()}. Ořez zplošťuje vrchol rezonance a může přidat falešné špičky. "
                      "Zesílení na buzení nezávisí, proto pomůže změřit test znovu se slabším buzením (aplikace to dělá sama) "
                      "nebo firmware 9.2.1 a novější, kde má akcelerometr rozsah ±4 g.",
                      f"Firmware {tr(fw.label())}. Clipping flattens the resonance peak and can add false peaks. "
                      "The gain does not depend on the excitation, so measuring again with weaker excitation helps (the app "
                      "does this itself), as does firmware 9.2.1 or newer, where the accelerometer range is ±4 g."))
    L.append("")
    return L


def position_matrix(res: AxisResult, project: Project):
    """(hlavička poloh, řádky [popis testu, buňky 'f (zesílení)'], rozptyl na test)"""
    poss = project.positions_for(res.axis)
    rows = []
    for tid in project.test_ids_for(res.axis):
        pk = {p.position: p for p in res.position_peaks if p.test_id == tid}
        if not pk:
            continue
        label = next(iter(pk.values())).label
        if not any(t.direct for t in project.tests_for(res.axis) if t.id == tid):
            label += " – křížový, orientačně"
        fs = [p.freq for p in pk.values() if not p.weak]
        cells = [("–" if n not in pk else f"bez výrazné špičky ({pk[n].gain:.1f})" if pk[n].weak
                  else f"{pk[n].freq:.1f} Hz ({pk[n].gain:.1f})") for n in poss]
        if not fs:
            rows.append((label, cells, None, None, None))
            continue
        spread = (max(fs) - min(fs)) / (sum(fs) / len(fs)) * 100
        rows.append((label, cells, min(fs), max(fs), spread))
    return poss, rows


def position_table_md(res: AxisResult, project: Project) -> list[str]:
    poss, rows = position_matrix(res, project)
    L = [pick("### Frekvence hlavní špičky podle polohy", "### Main peak frequency by position"),
         pick("| Test | ", "| Test | ") + " | ".join(tr(p) for p in poss) + pick(" | Rozsah |", " | Range |"),
         "|---|" + "---|" * (len(poss) + 1)]
    for label, cells, lo, hi, sp in rows:
        rng = "–" if lo is None else f"{lo:.1f}–{hi:.1f} Hz (±{sp/2:.1f} %)"
        L.append(f"| {tr(label)} | " + " | ".join(tr(c) for c in cells) + f" | {rng} |")
    L += ["", pick("V závorce je zesílení. Hodnocení shaperů bere v každé frekvenci nejhorší polohu. Špičky, které se "
                   "objeví jen v některých polohách, jsou skutečné vibrace (např. prohnutí desky podložky na okraji nebo "
                   "vyložení hlavy) a hodnocení je zahrnuje.",
                   "Gain in brackets. The shaper evaluation takes the worst position at each frequency. Peaks that appear "
                   "only at some positions are real vibrations (e.g. bed plate flex at the edge or head overhang) and are "
                   "included in the evaluation."), ""]
    return L


def _test_desc(t, n: int) -> str:
    loc = pick(t.sensor_location, "head" if t.sensor_location == "hlava" else "bed")
    return pick(f"{t.id} ({loc}, směr {t.sensor_direction}{', přímý' if t.direct else ''}" + (f", {n} poloh" if n > 1 else "") + ")",
                f"{t.id} ({loc}, direction {t.sensor_direction}{', direct' if t.direct else ''}" + (f", {n} positions" if n > 1 else "") + ")")


def axis_markdown(res: AxisResult, project: Project, figs: list[Path]) -> str:
    r = res.response
    L = [pick(f"## Osa {res.axis}", f"## Axis {res.axis}"), ""]
    groups: dict[str, list] = {}
    for t in project.tests_for(res.axis):
        groups.setdefault(t.id, []).append(t)
    tests = ", ".join(_test_desc(ts[0], len(ts)) for ts in groups.values())
    L.append(pick(f"Testy: {tests}. Nejvyšší odezva bez filtru: **{r.combined.max():.2f}**.",
                  f"Tests: {tests}. Highest response without filter: **{r.combined.max():.2f}**."))
    L.append("")
    L.append(pick("### Rezonance", "### Resonances"))
    L.append(pick("| Frekvence | Odezva (součet) | Tlumení (odhad) | Kde je vidět |",
                  "| Frequency | Response (sum) | Damping (estimate) | Seen in |"))
    L.append("|---|---|---|---|")
    for p in res.peaks:
        z = f"{p.damping:.3f}" if p.damping else "–"
        L.append(f"| {p.freq:.1f} Hz | {p.height:.2f} | {z} | {'; '.join(tr(s) for s in p.seen_in) or pick('součet', 'sum')} |")
    L.append("")
    if res.response.multi_position:
        L += position_table_md(res, project)
    if res.clips:
        L += clip_md(res, project)
    L.append(pick("Tlumení systému použitá při hodnocení: ", "System damping values used in the evaluation: ")
             + ", ".join(f"{d:g}" for d in res.dampings) + ".")
    L.append("")
    rec = res.recommended.best
    kp = res.klipper_pick.klipper
    L.append(pick("### Doporučení", "### Recommendation"))
    L.append(f"**{rec.shaper.label()}** → `{rec.shaper.gcode(res.axis)}`")
    if rec.shaper.type not in S.MENU_TYPES:
        m = res.menu_pick.best
        L.append("")
        L.append(pick(f"{rec.shaper.type} není v menu tiskárny (tam jsou jen ZVD, MZV, EI). Nastavuje se G-kódem a `M593 W1` ho uloží, "
                      f"jen ho v menu raději nepřepínej. Nejlepší volba z menu: **{m.shaper.label()}** → `{m.shaper.gcode(res.axis)}`.",
                      f"{rec.shaper.type} is not in the printer menu (only ZVD, MZV, EI are). It is set by G-code and `M593 W1` saves "
                      f"it; better not to switch it in the menu. Best choice from the menu: **{m.shaper.label()}** → "
                      f"`{m.shaper.gcode(res.axis)}`."))
    L.append("")
    L.append(table_head(project.print_accel))
    L.append(_ev_row("Doporučeno", rec))
    if res.menu_pick.type != res.recommended.type:
        L.append(_ev_row(pick("Nejlepší z menu tiskárny", "Best from printer menu"), res.menu_pick.best))
    L.append(_ev_row(pick("Výběr Klipperu", "Klipper's pick"), kp))
    if res.wizard_eval:
        L.append(_ev_row(pick("Průvodce na displeji (emulace)", "On-printer wizard (emulated)"), res.wizard_eval))
    for name, e in ref_items(res):
        L.append(_ev_row(name, e))
    L.append("")
    L.append(pick(f"### Nejlepší frekvence pro každý typ (vyhlazení do {project.target_smoothing:g} mm)",
                  f"### Best frequency for each type (smoothing up to {project.target_smoothing:g} mm)"))
    L.append(table_head(project.print_accel))
    for tf in sorted(res.fits, key=lambda t: t.best.max_after_robust):
        L.append(_ev_row(tf.type + (" (menu)" if tf.type in S.MENU_TYPES else ""), tf.best))
    L.append("")
    if any(e.m74 for e in [rec, *dict(ref_items(res)).values()]):
        L.append(pick("### Kompenzace hmotnosti (M74)", "### Mass compensation (M74)"))
        L.append(pick("Firmware během tisku snižuje frekvenci shaperu Y podle hmotnosti výtisku. "
                      "Tabulka ukazuje frekvenci a nejvyšší odezvu, **kdyby rezonance zůstala na místě** (horší případ). "
                      "Pokud rezonance s hmotností klesá stejně, platí hodnoty bez posunu.",
                      "During printing the firmware lowers the Y shaper frequency according to the print's mass. "
                      "The table shows the frequency and highest response **if the resonance stayed in place** (worse case). "
                      "If the resonance drops with mass at the same rate, the unshifted values apply."))
        L.append("")
        masses = list(rec.m74)
        L.append(pick("| Filtr | ", "| Filter | ") + " | ".join(f"{m:g} g" for m in masses) + " |")
        L.append("|---|" + "---|" * len(masses))
        for name, e in [("Doporučeno", rec), *ref_items(res)]:
            if e.m74:
                L.append(f"| {tr(name)}: {e.shaper.label()} | " + " | ".join(
                    f"{d['freq']:.1f} Hz → {d['max_after']:.2f}" for d in e.m74.values()) + " |")
        L.append("")
    for fp in figs:
        L.append(f"![{fp.stem}]({fp.name})")
        L.append("")
    return "\n".join(L)


METHOD = """## Metoda (stručně)
- **Odezva osy** = kvadratický součet všech testů dané osy buzení. U přímého testu (senzor na díle, který motor pohání, ve směru buzení) se odečte pohyb motoru: max(G − 1, 0). U křížových testů se bere G.
- **Druhá osa čipu (odhad):** MK3.5 posílá ve sloupci Z směs 0,707·(osa1 + osa2). Bez fáze jde určit jen dolní mez |osa2| ≥ √2·Z − |osa1|. Odhad je hrubý, a proto se ve výchozím stavu nepočítá (z_column_weight = 0).
- **Křížové testy:** špička z křížového testu se počítá, jen když má zesílení aspoň 1. Slabší je spíš šum a do rozptylu podle polohy se nezapočítá.
- **Třídy vyhlazení:** jemný ≤ 0,10 mm (prakticky nerozeznatelné), vyvážený ≤ 0,20 mm (mírné zakulacení rohů, výchozí), agresivní > 0,20 mm (znatelné zaoblení). Vyhlazení se hodnotí při akceleraci vnějších perimetrů z tiskového profilu, strop stroje je jen horní mez.
- **Shapery** podle vzorců firmwaru (stejné jako Klipper), tlumení shaperu 0,1, R = 20.
- **Zbytek a odezva po filtru:** nejhorší případ přes tlumení systému (Klipper 0,075 / 0,1 / 0,15 + naměřené tlumení hlavní špičky).
- **Robustnost:** odezva po filtru i při posunu rezonancí o −8 až +4 % (podklad, teplota, opakovatelnost).
- **Výběr (naše metoda):** jen frekvence, jejichž vyhlazení při akceleraci vnějších perimetrů nepřekročí mez zvolené třídy. Z nich ty s nejnižší robustní zbytkovou odezvou (tolerance 10 %) a mezi nimi nejmenší vyhlazení. Typy z menu tiskárny (ZVD, MZV, EI) mají v toleranci přednost.
- **Výběr Klipperu:** Klipperovo skóre (vyhlazení × funkce zbytkových vibrací nad prahem 5 %). Silně upřednostňuje malé vyhlazení, a když jsou zbytkové vibrace všude kolem 0 %, rozhoduje skoro jen vyhlazení.
- **Průvodce na displeji:** emulace M1959 (spektrum 30–80 Hz jen z přímého testu, ZVD/MZV/EI, bez omezení vyhlazení).
"""

METHOD_EN = """## Method (brief)
- **Axis response** = root sum of squares of all tests for the excited axis. For a direct test (sensor on the part the motor drives, in the excitation direction) the motor motion is subtracted: max(G − 1, 0). Cross tests use G.
- **Second chip axis (estimate):** the MK3.5 sends a mix 0.707·(axis1 + axis2) in column Z. Without phase only a lower bound |axis2| ≥ √2·Z − |axis1| can be found. The estimate is rough and is therefore off by default (z_column_weight = 0).
- **Cross tests:** a peak from a cross test counts only when its gain is at least 1. Weaker ones are more likely noise and are left out of the spread across positions.
- **Smoothing classes:** gentle ≤ 0.10 mm (practically indistinguishable), balanced ≤ 0.20 mm (slight corner rounding, default), aggressive > 0.20 mm (noticeable rounding). Smoothing is evaluated at the external perimeter acceleration from the print profile; the machine limit is only an upper bound.
- **Shapers** use the firmware formulas (same as Klipper), shaper damping 0.1, R = 20.
- **Residual and response after filter:** worst case over system damping (Klipper 0.075 / 0.1 / 0.15 + measured damping of the main peak).
- **Robustness:** response after filter also with resonances shifted by −8 to +4 % (surface, temperature, repeatability).
- **Selection (our method):** only frequencies whose smoothing at the external perimeter acceleration stays within the chosen class limit. Of those, the ones with the lowest robust residual response (10 % tolerance), and among them the smallest smoothing. Printer menu types (ZVD, MZV, EI) are preferred within the tolerance.
- **Klipper's pick:** Klipper's score (smoothing × function of residual vibrations above a 5 % threshold). It strongly favours low smoothing, and when residual vibrations are around 0 % everywhere, smoothing alone almost decides.
- **On-printer wizard:** emulation of M1959 (spectrum 30–80 Hz from the direct test only, ZVD/MZV/EI, no smoothing limit).
"""


def plot_selection(r: AxisResult, limit: int = 4) -> dict[str, ShaperEval]:
    """Filtry do grafu: doporučený, nejlepší z menu, Klipper a první srovnávací nastavení."""
    extra = {"Doporučeno": r.recommended.best}
    if r.menu_pick.type != r.recommended.type:
        extra["Nejlepší z menu"] = r.menu_pick.best
    extra["Klipper"] = r.klipper_pick.klipper
    for name, e in ref_items(r):
        if e.shaper.label() not in {x.shaper.label() for x in extra.values()} and len(extra) < limit:
            extra[name] = e
    return extra


def write_outputs(project: Project, results: list[AxisResult], out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    fw = project.fw_profile()
    crit = (pick("Kritéria: ", "Criteria: ") + tr(project.criteria) + ". ") if project.criteria else ""
    from .criteria import preference as _pref

    pc = _pref(project.preference)
    md = [pick(f"# Analýza input shaperu: {project.name}", f"# Input shaper analysis: {project.name}"), "", project.printer, "",
          f"Firmware: {tr(fw.label())}." + ("" if fw.known else pick(" Verze nebyla zaznamenaná, počítá se s horším případem.",
                                                                    " The version was not recorded, the worse case is assumed.")), "",
          *([pick("Senzor: ", "Sensor: ") + f"{project.sensor_note}.", ""] if project.sensor_note else []),
          crit + pick(f"Vyhlazení rohů se hodnotí při akceleraci vnějších perimetrů {thousands(project.print_accel)} mm/s². "
                      f"Kritérium: {pc.name} ({pc.range_text}).",
                      f"Corner smoothing is evaluated at the external perimeter acceleration {thousands(project.print_accel)} "
                      f"mm/s². Criterion: {pc.name} ({pc.range_text})."), ""]
    md.append(pick("## Výsledek", "## Result"))
    md.append("```gcode")
    for r in results:
        md.append(f"{r.recommended.best.shaper.gcode(r.axis)}   ; {r.axis}: {r.recommended.best.shaper.label()}")
    md.append(pick("M593 W1   ; uložit do EEPROM (až po ověření tiskem)", "M593 W1   ; save to EEPROM (only after a test print)"))
    md.append("```")
    md.append("")
    js = {"project": project.name, "print_accel": project.print_accel, "axes": {}}
    for r in results:
        extra = plot_selection(r)
        figs = [plot_tests(r, out), plot_shapers(r, out, extra)]
        md.append(axis_markdown(r, project, figs))
        with open(out / f"osa_{r.axis}_odezva.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            names = list(extra)
            w.writerow(["f_hz", "bez_filtru", *[f"po_{extra[n].shaper.type}_{extra[n].shaper.freq:g}" for n in names]])
            f = r.response.freq
            cols = [r.response.combined * S.worst_response(extra[n].shaper, f, r.dampings) for n in names]
            for i, fr in enumerate(f):
                w.writerow([f"{fr:g}", f"{r.response.combined[i]:.4f}", *[f"{c[i]:.4f}" for c in cols]])
        js["axes"][r.axis] = {
            "peaks": [{"freq": p.freq, "height": p.height, "damping": p.damping, "seen_in": p.seen_in} for p in r.peaks],
            "dampings": r.dampings,
            "recommended": _ev_json(r.recommended.best),
            "klipper": _ev_json(r.klipper_pick.klipper),
            "wizard": _ev_json(r.wizard_eval) if r.wizard_eval else None,
            "per_type": {tf.type: {"ours": _ev_json(tf.best), "klipper": _ev_json(tf.klipper)} for tf in r.fits},
            "compare": {n: _ev_json(e) for n, e in r.compare.items()},
        }
    md.append(pick(METHOD, METHOD_EN))
    path = out / "souhrn.md"
    path.write_text(localize_md("\n".join(md)), encoding="utf-8")
    (out / "vysledky.json").write_text(json.dumps(js, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _ev_json(e: ShaperEval) -> dict:
    return {
        "type": e.shaper.type, "freq": e.shaper.freq, "gcode": None,
        "vibrations": e.vibrations, "smoothing": e.smoothing, "max_accel": e.max_accel,
        "max_after": e.max_after, "max_after_robust": e.max_after_robust, "energy_left": e.energy_left,
        "peak_residuals": {f"{k:.2f}": v for k, v in e.peak_residuals.items()},
        "m74": {f"{k:g}": v for k, v in e.m74.items()},
    }


def localize_md(text: str) -> str:
    """Čeština: desetinné čárky. Angličtina: přeložit řádky (mimo odkazy na obrázky)."""
    from . import i18n

    if i18n.LANG == "cs":
        return _czech_decimals(text)
    return text


def _czech_decimals(text: str) -> str:
    """Desetinná čárka v tabulkách a v textu mimo G-kód a odkazy."""
    import re

    out, in_code = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or line.startswith("!["):
            out.append(line)
            continue
        parts = re.split(r"(`[^`]*`)", line)
        parts = [p if p.startswith("`") else re.sub(r"(?<![\d.])(?<!MK)(\d+)\.(\d+)(?![\d]*\.\d)", r"\1,\2", p) for p in parts]
        out.append("".join(parts))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Grafy karet nastavení (PDF report i aplikace): stejné měřítko na všech kartách
# ---------------------------------------------------------------------------
AXIS_COLOR = {"X": "#257de0", "Y": "#e8590c"}
BANDS = [(0.0, 0.10, "#e3f2e6"), (0.10, 0.20, "#fcf3dc"), (0.20, 1.0, "#fbe4e0")]


def _card_style(ax):
    ax.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bdbdbd")
    ax.tick_params(colors=TEXT2, labelsize=7)


def _hz(x: float) -> str:
    from .i18n import num

    return num(x, 1).rstrip("0").rstrip(",.") if abs(x - round(x)) < 0.05 else num(x, 1)


def shaper_label(sh) -> str:
    return f"{sh.type} {_hz(sh.freq)} Hz"


def vib_ylim(results: list[AxisResult]) -> tuple[float, float]:
    top = max(float(r.response.combined.max()) for r in results)
    return 0.01, max(5.0, top * 1.4)


def accel_xlim(accel: float, machine: float) -> tuple[float, float]:
    hi = max(5000.0, accel * 1.25, (machine or 0) * 1.15)
    return 500.0, float(np.ceil(hi / 1000.0) * 1000.0)


def plot_card_vibr(shapers: dict, results: list[AxisResult], path: Path, size=(3.55, 2.35), dpi=220) -> Path:
    """Zbytkové vibrace po filtru: osy X a Y v jednom grafu, tečkovaně bez filtru."""
    by_axis = {r.axis: r for r in results}
    ylim = vib_ylim(results)
    fig, a = plt.subplots(figsize=size, dpi=dpi)
    floor = ylim[0] * 1.05
    fmax = 15.0
    for ax_name, sh in shapers.items():
        r = by_axis[ax_name]
        f = r.response.freq
        fmax = max(fmax, float(f.max()))
        col = AXIS_COLOR.get(ax_name, NEUTRAL)
        a.plot(f, np.maximum(r.response.combined, floor), color=col, lw=0.8, ls=(0, (1.2, 1.4)), alpha=0.6)
        y = r.response.combined * S.worst_response(sh, f, r.dampings)
        a.plot(f, np.maximum(y, floor), color=col, lw=1.6, label=f"{ax_name}: {shaper_label(sh)}")
    a.plot([], [], color=TEXT2, lw=0.9, ls=(0, (1.2, 1.4)), label=pick("bez filtru", "no filter"))
    a.set_yscale("log")
    a.set_ylim(*ylim)
    f0 = min(float(r.response.freq.min()) for r in results)
    a.set_xlim(f0, fmax)
    a.set_xlabel(pick("frekvence [Hz]", "frequency [Hz]"), color=TEXT2)
    a.set_ylabel(pick("zbytková odezva [–]", "residual response [–]"), color=TEXT2)
    a.set_title(pick("Zbytkové vibrace po filtru", "Residual vibration after filter"), loc="left", fontsize=8,
                color=TEXT, pad=32)
    a.legend(frameon=False, fontsize=6.5, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, handlelength=1.6,
             columnspacing=1.0, borderaxespad=0.1)
    _card_style(a)
    fig.subplots_adjust(left=0.15, right=0.88, bottom=0.2, top=0.70)
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_card_smooth(shapers: dict, accel: float, machine: float, path: Path, size=(3.55, 2.35), dpi=220) -> Path:
    """Vyhlazení podle akcelerace s pásmy tříd. Tečka = vyhlazení při akceleraci vnějších perimetrů."""
    import matplotlib.transforms as mtrans

    from .criteria import CLASSES

    xlim = accel_xlim(accel, machine)
    acc = np.linspace(*xlim, 120)
    sm_all = [S.smoothing(sh, xlim[1]) for sh in shapers.values()]
    ytop = max(0.32, min(0.6, max(sm_all) * 1.05)) if sm_all else 0.32
    fig, a = plt.subplots(figsize=size, dpi=dpi)
    for lo, hi, c in BANDS:
        a.axhspan(lo, hi, color=c, lw=0)
    for ax_name, sh in shapers.items():
        col = AXIS_COLOR.get(ax_name, NEUTRAL)
        a.plot(acc, [S.smoothing(sh, x) for x in acc], color=col, lw=1.5, label=f"{ax_name}: {shaper_label(sh)}")
        a.plot([accel], [S.smoothing(sh, accel)], "o", ms=4.5, color=col, mec="white", mew=0.8, zorder=5)
    a.axvline(accel, color=TEXT, lw=0.8, ls="--")
    # popisky svislých čar dole ve volném pásmu pod křivkami (nepřekrývají křivky)
    a.text(accel + (xlim[1] - xlim[0]) * 0.011, ytop * 0.02, pick("vnější\nperimetry", "external\nperimeters"),
           ha="left", va="bottom", fontsize=5.8, color=TEXT, linespacing=0.95)
    if machine and xlim[0] < machine < xlim[1] and abs(machine - accel) > 1:
        a.axvline(machine, color=TEXT2, lw=0.7, ls=":")
        a.text(machine + (xlim[1] - xlim[0]) * 0.011, ytop * 0.02, pick("strop\nstroje", "machine\nlimit"),
               ha="left", va="bottom", fontsize=5.8, color=TEXT2, linespacing=0.95)
    a.set_xlim(*xlim)
    a.set_ylim(0, ytop)
    tr2 = mtrans.blended_transform_factory(a.transAxes, a.transData)
    for (lo, hi, _), c in zip(BANDS, CLASSES):
        mid = (lo + min(hi, ytop)) / 2
        a.text(1.015, mid, c.short, transform=tr2, ha="left", va="center", fontsize=6, color=TEXT2)
    a.set_xlabel(pick("akcelerace [mm/s²]", "acceleration [mm/s²]"), color=TEXT2)
    a.set_ylabel(pick("vyhlazení [mm]", "smoothing [mm]"), color=TEXT2)
    a.set_title(pick("Vyhlazení podle akcelerace", "Smoothing vs. acceleration"), loc="left", fontsize=8, color=TEXT,
                pad=32)
    a.legend(frameon=False, fontsize=6.5, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, handlelength=1.6,
             columnspacing=1.0, borderaxespad=0.1)
    _card_style(a)
    fig.subplots_adjust(left=0.15, right=0.84, bottom=0.2, top=0.70)
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_raw(res: AxisResult, path: Path, size=(7.2, 2.5), dpi=220) -> Path:
    """Extrakt naměřených dat osy: vstup hodnocení (nejhorší poloha), rozsah přes polohy, špičky."""
    import matplotlib.transforms as mtrans

    from .i18n import num

    f = res.response.freq
    col = AXIS_COLOR.get(res.axis, NEUTRAL)
    fig, a = plt.subplots(figsize=size, dpi=dpi)
    pos = res.response.per_position
    if len(pos) > 1:
        arr = np.array(list(pos.values()))
        a.fill_between(f, arr.min(0), arr.max(0), color=col, alpha=0.18, lw=0,
                       label=pick(f"rozsah přes {len(pos)} poloh", f"range over {len(pos)} positions"))
        if "střed" in pos:
            a.plot(f, pos["střed"], color=col, lw=1.0, alpha=0.9, label=pick("střed", "centre"))
        main_label = pick("nejhorší poloha (vstup hodnocení)", "worst position (evaluation input)")
    else:
        main_label = pick("odezva osy (vstup hodnocení)", "axis response (evaluation input)")
    a.plot(f, res.response.combined, color=TEXT, lw=1.4, label=main_label)
    tr_ = mtrans.blended_transform_factory(a.transData, a.transAxes)
    span = float(f.max() - f.min()) or 1.0
    last, row = -1e9, 0
    for p in sorted(res.peaks, key=lambda p: p.freq):
        a.axvline(p.freq, color="#9a9a9a", lw=0.6, ls=":")
        row = (row + 1) % 2 if (p.freq - last) < span * 0.045 else 0  # blízké špičky: popisek o řádek výš
        last = p.freq
        a.text(p.freq, 1.01 + 0.075 * row, num(p.freq, 1), transform=tr_, ha="center", va="bottom", fontsize=6.5,
               color=TEXT2)
    a.set_ylim(0, float(res.response.combined.max()) * 1.08)
    a.set_xlim(float(f.min()), float(f.max()))
    a.set_xlabel(pick("frekvence [Hz]", "frequency [Hz]"), color=TEXT2)
    a.set_ylabel(pick("zesílení [–]", "gain [–]"), color=TEXT2)
    a.legend(frameon=False, fontsize=6.5, loc="upper left", bbox_to_anchor=(0, -0.22), ncol=3)
    _card_style(a)
    fig.tight_layout(pad=0.4)
    fig.savefig(path)
    plt.close(fig)
    return path
