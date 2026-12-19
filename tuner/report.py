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

# Referenční paleta (dataviz skill, světlý režim), sloty v pevném pořadí
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
NEUTRAL = "#8a8a8a"
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"


def _style(ax, title: str, ylabel: str):
    ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=10)
    ax.set_xlabel("frekvence [Hz]", color=TEXT2)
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
                label=c.label + ("" if c.estimated else ""))
    ax.set_ylim(0, ax.get_ylim()[1] * 1.12)
    top = ax.get_ylim()[1]
    for k, p in enumerate(res.peaks):
        ax.axvline(p.freq, color=NEUTRAL, linewidth=0.8, linestyle=":")
        ax.annotate(f"{p.freq:.1f} Hz", (p.freq, top), xytext=(3, -11 - 11 * (k % 3)), textcoords="offset points",
                    fontsize=8, color=TEXT2)
    _style(ax, f"Osa {res.axis}: rezonanční zesílení v jednotlivých testech", "zesílení nad pohyb motoru [–]")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
    _zero_note(fig, res)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_testy.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def _zero_note(fig, res: AxisResult) -> None:
    if any(not c.estimated and c.direct for c in res.response.channels):
        fig.text(0.99, 0.005, "Přímý test: od zesílení je odečten pohyb motoru (G − 1). Hodnota 0 = díl nekmitá víc, "
                 "než ho motor táhne, nejde o chybějící data.", ha="right", va="bottom", fontsize=7, color=TEXT2)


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
                        label=f"rozsah přes {len(main)} poloh")
        center = next((c for c in main if c.position == "střed"), main[0])
        ax.plot(center.freq, center.value, color=col, linewidth=2.0, label=f"{center.base_label} – {center.position}")
        est = next((c for c in chans if c.test_id == tid and c.estimated and c.position == center.position), None)
        if est is not None and est.value.max() > 0.2:
            ax.plot(est.freq, est.value, color=col, linewidth=1.2, linestyle=(0, (4, 3)), label="druhá osa čipu (odhad)")
        pk = [p for p in res.position_peaks if p.test_id == tid and not p.weak]
        if pk:
            fs = [p.freq for p in pk]
            ax.annotate(f"hlavní špička {min(fs):.1f}–{max(fs):.1f} Hz", (0.99, 0.92), xycoords="axes fraction",
                        ha="right", fontsize=8, color=TEXT2)
        _style(ax, center.base_label, "zesílení [–]")
        ax.set_xlabel("")
        ax.set_ylim(bottom=0)
        ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    axes[-1, 0].set_xlabel("frekvence [Hz]", color=TEXT2)
    _zero_note(fig, res)
    fig.suptitle(f"Osa {res.axis}: rezonanční zesílení podle testu a polohy", x=0.01, ha="left", fontsize=11, color=TEXT)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_testy.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def plot_shapers(res: AxisResult, out: Path, extra: dict[str, ShaperEval]) -> Path:
    f = res.response.freq
    fig, ax = plt.subplots(figsize=(10, 5.4), dpi=150)
    floor = 0.011  # logaritmická osa: nuly (pod pohybem motoru) kreslit u spodního okraje
    ax.plot(f, np.maximum(res.response.combined, floor), color=NEUTRAL, linewidth=2.0, label="bez filtru (součet testů" + (", nejhorší poloha)" if res.response.multi_position else ")"))
    for i, (name, ev) in enumerate(extra.items()):
        y = res.response.combined * S.worst_response(ev.shaper, f, res.dampings)
        ax.plot(f, np.maximum(y, floor), color=SERIES[i], linewidth=2.0, label=f"{name}: {ev.shaper.label()} (max {ev.max_after:.2f})")
    _style(ax, f"Osa {res.axis}: odezva po filtru (nejhorší případ přes tlumení)", "zbytková odezva [–]")
    ax.set_yscale("log")
    ax.set_ylim(0.01, max(10, res.response.combined.max() * 1.3))
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    fig.tight_layout()
    path = out / f"osa_{res.axis}_filtry.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def _ev_row(name: str, e: ShaperEval) -> str:
    res = " · ".join(f"{f:.1f}: {v*100:.0f} %" for f, v in e.peak_residuals.items())
    return (f"| {name} | **{e.shaper.label()}** | {res} | {e.max_after:.2f} | {e.max_after_robust:.2f} | "
            f"{e.energy_left*100:.1f} % | {e.vibrations*100:.1f} % | {e.smoothing:.3f} | {e.max_accel:,.0f} |").replace(",", " ")


def table_head(accel: float) -> str:
    return TABLE_HEAD.replace("Vyhlazení [mm]", f"Vyhlazení při {accel:,.0f} mm/s² [mm]".replace(",", " "))


TABLE_HEAD = ("| | Filtr | Zbytek na špičkách (Hz: %) | Max. odezva | Max. odezva ±posun | Zbylá energie | "
              "Klipper vibrations | Vyhlazení [mm] | Max. akcelerace [mm/s²] |\n|---|---|---|---|---|---|---|---|---|")


def clip_md(res: AxisResult, project: Project) -> list[str]:
    L = ["### Rozsah akcelerometru"]
    from .firmware import summarize_clips

    for tid, label, c, n in summarize_clips(res.clips):
        what = "měření bylo nejspíš ořezané" if c.level == "orez" else "hrozí ořez měření"
        L.append(f"- {label[0].upper() + label[1:]}: {c.describe()}, {what}.")
    fw = project.fw_profile()
    if fw.clip_risk:
        L.append("")
        L.append(f"Firmware {fw.label()}. Ořez zplošťuje vrchol rezonance a může přidat falešné špičky. "
                 "Zesílení na buzení nezávisí, proto pomůže změřit test znovu se slabším buzením (aplikace to dělá sama) "
                 "nebo firmware 9.2.1 a novější, kde má akcelerometr rozsah ±4 g.")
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
    L = ["### Frekvence hlavní špičky podle polohy",
         "| Test | " + " | ".join(poss) + " | Rozsah |", "|---|" + "---|" * (len(poss) + 1)]
    for label, cells, lo, hi, sp in rows:
        rng = "–" if lo is None else f"{lo:.1f}–{hi:.1f} Hz (±{sp/2:.1f} %)"
        L.append(f"| {label} | " + " | ".join(cells) + f" | {rng} |")
    L += ["", "V závorce je zesílení. Hodnocení shaperů bere v každé frekvenci nejhorší polohu.", ""]
    return L


def axis_markdown(res: AxisResult, project: Project, figs: list[Path]) -> str:
    r = res.response
    L = [f"## Osa {res.axis}", ""]
    groups: dict[str, list] = {}
    for t in project.tests_for(res.axis):
        groups.setdefault(t.id, []).append(t)
    tests = ", ".join(f"{ts[0].id} ({ts[0].sensor_location}, směr {ts[0].sensor_direction}{', přímý' if ts[0].direct else ''}"
                      + (f", {len(ts)} poloh" if len(ts) > 1 else "") + ")" for ts in groups.values())
    L.append(f"Testy: {tests}. Nejvyšší odezva bez filtru: **{r.combined.max():.2f}**.")
    L.append("")
    L.append("### Rezonance")
    L.append("| Frekvence | Odezva (součet) | Tlumení (odhad) | Kde je vidět |")
    L.append("|---|---|---|---|")
    for p in res.peaks:
        z = f"{p.damping:.3f}" if p.damping else "–"
        L.append(f"| {p.freq:.1f} Hz | {p.height:.2f} | {z} | {'; '.join(p.seen_in) or 'součet'} |")
    L.append("")
    if res.response.multi_position:
        L += position_table_md(res, project)
    if res.clips:
        L += clip_md(res, project)
    L.append(f"Tlumení systému použitá při hodnocení: {', '.join(f'{d:g}' for d in res.dampings)}.")
    L.append("")
    rec = res.recommended.best
    kp = res.klipper_pick.klipper
    L.append("### Doporučení")
    L.append(f"**{rec.shaper.label()}** → `{rec.shaper.gcode(res.axis)}`")
    if rec.shaper.type not in S.MENU_TYPES:
        m = res.menu_pick.best
        L.append("")
        L.append(f"{rec.shaper.type} není v menu tiskárny (tam jsou jen ZVD, MZV, EI). Nastavuje se G-kódem a `M593 W1` ho uloží, "
                 f"jen ho v menu raději nepřepínej. Nejlepší volba z menu: **{m.shaper.label()}** → `{m.shaper.gcode(res.axis)}`.")
    L.append("")
    L.append(table_head(project.print_accel))
    L.append(_ev_row("Doporučeno", rec))
    if res.menu_pick.type != res.recommended.type:
        L.append(_ev_row("Nejlepší z menu tiskárny", res.menu_pick.best))
    L.append(_ev_row("Výběr Klipperu", kp))
    if res.wizard_eval:
        L.append(_ev_row("Průvodce na displeji (emulace)", res.wizard_eval))
    for name, e in res.compare.items():
        L.append(_ev_row(name, e))
    L.append("")
    L.append(f"### Nejlepší frekvence pro každý typ (varianta vyvážená, vyhlazení do {project.target_smoothing:g} mm)")
    L.append(table_head(project.print_accel))
    for tf in sorted(res.fits, key=lambda t: t.best.max_after_robust):
        L.append(_ev_row(tf.type + (" (menu)" if tf.type in S.MENU_TYPES else ""), tf.best))
    L.append("")
    if any(e.m74 for e in [rec, *res.compare.values()]):
        L.append("### Kompenzace hmotnosti (M74)")
        L.append("Firmware během tisku snižuje frekvenci shaperu Y podle hmotnosti výtisku. "
                 "Tabulka ukazuje frekvenci a nejvyšší odezvu, **kdyby rezonance zůstala na místě** (horší případ). "
                 "Pokud rezonance s hmotností klesá stejně, platí hodnoty bez posunu.")
        L.append("")
        masses = list(rec.m74)
        L.append("| Filtr | " + " | ".join(f"{m:g} g" for m in masses) + " |")
        L.append("|---|" + "---|" * len(masses))
        for name, e in [("Doporučeno", rec), *res.compare.items()]:
            if e.m74:
                L.append(f"| {name}: {e.shaper.label()} | " + " | ".join(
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
- **Varianty:** ostřejší rohy, vyvážená a víc potlačení se liší mezí vyhlazení při akceleraci tisku (cíl − 0,03 / cíl / cíl + 0,03 mm). Vyhlazení v tabulkách je při akceleraci tisku.
- **Shapery** podle vzorců firmwaru (stejné jako Klipper), tlumení shaperu 0,1, R = 20.
- **Zbytek a odezva po filtru:** nejhorší případ přes tlumení systému (Klipper 0,075 / 0,1 / 0,15 + naměřené tlumení hlavní špičky).
- **Robustnost:** odezva po filtru i při posunu rezonancí o −8 až +4 % (podklad, teplota, opakovatelnost).
- **Výběr (naše metoda):** jen frekvence, které při cílovém vyhlazení dovolí akceleraci tisku navýšenou o rezervu (viz hlavička). Z nich ty s nejnižší robustní zbytkovou odezvou (tolerance 10 %) a mezi nimi nejmenší vyhlazení. Typy z menu tiskárny (ZVD, MZV, EI) mají v toleranci přednost.
- **Výběr Klipperu:** Klipperovo skóre (vyhlazení × funkce zbytkových vibrací nad prahem 5 %). Silně upřednostňuje malé vyhlazení, a když jsou zbytkové vibrace všude kolem 0 %, rozhoduje skoro jen vyhlazení.
- **Průvodce na displeji:** emulace M1959 (spektrum 30–80 Hz jen z přímého testu, ZVD/MZV/EI, bez omezení vyhlazení).
"""


def plot_selection(r: AxisResult, limit: int = 4) -> dict[str, ShaperEval]:
    """Filtry do grafu: doporučený, nejlepší z menu, Klipper a první srovnávací nastavení."""
    extra = {"Doporučeno": r.recommended.best}
    if r.menu_pick.type != r.recommended.type:
        extra["Nejlepší z menu"] = r.menu_pick.best
    extra["Klipper"] = r.klipper_pick.klipper
    for name, e in r.compare.items():
        if e.shaper.label() not in {x.shaper.label() for x in extra.values()} and len(extra) < limit:
            extra[name] = e
    return extra


def write_outputs(project: Project, results: list[AxisResult], out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    fw = project.fw_profile()
    md = [f"# Analýza input shaperu: {project.name}", "", project.printer, "",
          f"Firmware: {fw.label()}." + ("" if fw.known else " Verze nebyla zaznamenaná, počítá se s horším případem."), "",
          *([f"Senzor: {project.sensor_note}.", ""] if project.sensor_note else []),
          (f"Kritéria: {project.criteria}. " if project.criteria else "")
          + f"Shaper musí unést akceleraci {project.print_accel:,.0f}".replace(",", " ")
          + f" mm/s² (rezerva {round((project.accel_margin - 1) * 100):d} %) při vyhlazení nejvýš {project.target_smoothing:g} mm.", ""]
    if project.perimeter_accel:
        sm = "; ".join(f"{r.axis} {S.smoothing(r.recommended.best.shaper, project.perimeter_accel):.3f} mm" for r in results)
        md += [f"Vyhlazení doporučeného nastavení při akceleraci vnějších perimetrů {project.perimeter_accel:,.0f} mm/s²: ".replace(",", " ")
               + sm + ".", ""]
    md.append("## Výsledek")
    md.append("```gcode")
    for r in results:
        md.append(f"{r.recommended.best.shaper.gcode(r.axis)}   ; {r.axis}: {r.recommended.best.shaper.label()}")
    md.append("M593 W1   ; uložit do EEPROM (až po ověření tiskem)")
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
    md.append(METHOD)
    path = out / "souhrn.md"
    path.write_text(_czech_decimals("\n".join(md)), encoding="utf-8")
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
