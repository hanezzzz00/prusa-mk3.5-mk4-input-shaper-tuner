"""Příkazová řádka.

  python -m tuner analyze <project.json> [-o složka]         grafy + souhrn.md + data
  python -m tuner report  <project.json> [-o report.pdf]     PDF report (včetně analýzy)
  python -m tuner tower   <vstup.gcode> -o <výstup.gcode> --start 2 --height 8 --band X=EI@58 ...
  python -m tuner rate    <project.json> --schedule <věž.rozvrh.json> --score 1=3 2=5 ...
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .analysis import analyze_axis
from .project import Project


def _load(args) -> Project:
    p = Project.load(args.project)
    if getattr(args, "accel", None):
        p.print_accel = args.accel
    if getattr(args, "preference", None):
        p.preference = args.preference
    if getattr(args, "machine", None):
        p.machine_accel = args.machine
    if getattr(args, "perimeter", None):
        p.perimeter_accel = args.perimeter
    if getattr(args, "margin", None):
        p.accel_margin = args.margin
    return p


def _analyze(p: Project):
    return [analyze_axis(p, ax) for ax in sorted({t.excited_axis for t in p.tests})]


def _print_summary(results, project=None):
    from . import criteria as C
    from . import shapers as S

    for r in results:
        e = r.recommended.best
        print(f"{r.axis}: {e.shaper.label():18s} {e.shaper.gcode(r.axis)}  (max. odezva {e.max_after_robust:.2f})")
        if project is not None:
            pa = project.print_accel
            for v in r.variants:
                b = v.pick.best
                sm = S.smoothing(b.shaper, pa)
                print(f"   {v.key:9s} ≤{v.limit:.2f} mm: {b.shaper.label():18s} zbytek {b.max_after_robust:.2f}, "
                      f"vyhlazení {sm:.3f} mm @ {pa:.0f} ({C.class_of(sm).short}); z menu {v.menu.best.shaper.label()}"
                      + (f"  [= {v.same_as}]" if v.same_as else ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tuner", description="MK3.5 Input Shaper Tuner")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, hlp in (("analyze", "analyzovat naměřená data (grafy, souhrn.md)"), ("report", "PDF report")):
        a = sub.add_parser(name, help=hlp)
        a.add_argument("project", type=Path, help="project.json s popisem testů")
        a.add_argument("-o", "--out", type=Path, help="výstup (analyze: složka, report: soubor .pdf)")
        a.add_argument("--accel", type=float, help="akcelerace vnějších perimetrů [mm/s²] (přepíše project.json)")
        a.add_argument("--preference", choices=("jemny", "vyvazeny", "agresivni"),
                       help="třída vyhlazení: jemny ≤0,10 / vyvazeny ≤0,20 (výchozí) / agresivni >0,20 mm")
        a.add_argument("--machine", type=float, help="strop stroje [mm/s²], jen do grafu a hlavičky")
        a.add_argument("--perimeter", type=float, help="akcelerace vnějších perimetrů z profilu před oříznutím [mm/s²]")
        a.add_argument("--margin", type=float, help="rezerva akcelerace, např. 1.05 (přepíše project.json)")
        a.add_argument("--lang", choices=("cs", "en"), help="jazyk výstupu (výchozí TUNER_LANG, jinak cs)")

    t = sub.add_parser("tower", help="vložit M593 po pásmech do nasliceované věže")
    t.add_argument("gcode", type=Path, help="textový .gcode z PrusaSliceru")
    t.add_argument("-o", "--out", type=Path, required=True)
    t.add_argument("--start", type=float, default=2.0, help="výška [mm], kde začíná pásmo 1 (podstava pod ní má nastavení pásma 1)")
    t.add_argument("--height", type=float, default=8.0, help="výška pásma [mm]")
    t.add_argument("--band", action="append", default=[],
                   help="pásmo, např. X=EI@58 (víc os oddělit čárkou: X=EI@58,Y=ZVD@48); opakuj pro další pásma")
    t.add_argument("--sweep", nargs=5, metavar=("OSA", "TYP", "OD", "DO", "KROK"),
                   help="frekvenční rozmítání, např. --sweep X EI 52 64 3")
    t.add_argument("--fixed", action="append", default=[], help="nastavení platné po celou věž, např. Y=EI@49.2")

    r = sub.add_parser("rate", help="zapsat hodnocení vytištěné věže do projektu")
    r.add_argument("project", type=Path)
    r.add_argument("--schedule", type=Path, required=True, help="soubor .rozvrh.json vedle upraveného G-kódu")
    r.add_argument("--score", nargs="+", default=[], help="hodnocení pásem 1–5, např. 1=2 2=4 3=5")
    r.add_argument("--best", type=int, help="nejlepší pásmo (výchozí: nejvyšší hodnocení)")
    r.add_argument("--note", default="")
    r.add_argument("--photo", help="cesta k fotce věže")

    sub.add_parser("slicer", help="vypsat kritéria z profilu vybraného v PrusaSliceru")

    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # ², ≤ a čeština i při výstupu do souboru nebo roury (cp1250)
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    import os

    from .i18n import set_lang
    set_lang(getattr(args, "lang", None) or os.environ.get("TUNER_LANG", "cs"))

    if args.cmd == "slicer":
        from . import prusaslicer

        sp = prusaslicer.load_selected()
        if not sp:
            print("PrusaSlicer nenalezen")
            return 1
        c = prusaslicer.criteria_from(sp)
        print(f"tisk: {sp.print_name}\ntiskárna: {sp.printer_name}\nakcelerace: {sp.accels}\nstroj: {sp.machine}")
        print(f"kritéria: vnější perimetry {c.perimeter_accel:.0f} mm/s², hodnoceno při {c.print_accel:.0f} mm/s², "
              f"strop stroje {c.machine_accel:.0f} mm/s²")
        return 0

    if args.cmd == "analyze":
        from .report import write_outputs

        p = _load(args)
        results = _analyze(p)
        path = write_outputs(p, results, args.out or (args.project.parent / "vysledky"))
        _print_summary(results, p)
        print(f"Souhrn: {path}")

    elif args.cmd == "report":
        from .pdf import build_pdf
        from .report import write_outputs
        from .validation import load_validation

        p = _load(args)
        results = _analyze(p)
        write_outputs(p, results, (args.out.parent if args.out else args.project.parent / "vysledky"))
        out = args.out or (args.project.parent / "vysledky" / "input_shaper_report.pdf")
        build_pdf(p, results, out, load_validation(args.project))
        _print_summary(results, p)
        print(f"Report: {out}")

    elif args.cmd == "tower":
        from .tower import AxisSetting, make_plan, sweep_bands, write_tower

        bands = [[AxisSetting.parse(x) for x in b.split(",")] for b in args.band]
        if args.sweep:
            ax, kind, f0, f1, st = args.sweep
            bands += sweep_bands(ax, kind, float(f0), float(f1), float(st))
        plan = make_plan(bands, args.start, args.height, [AxisSetting.parse(x) for x in args.fixed])
        sch = write_tower(args.gcode, args.out, plan)
        st = sch["stats"]
        for b in sch["bands"]:
            z = f"{b['z_from']:g}–{b['z_to']:g} mm" if b["z_to"] is not None else f"od {b['z_from']:g} mm"
            print(f"pásmo {b['index']}: {z:14s} {b['label']}")
        print(f"Vrstev {st['layers']}, výška tisku {st['max_z']:g} mm, dosažených pásem {st['bands_reached']}/{len(sch['bands'])}, "
              f"vypnutých M74: {st['m74_removed']}")
        if st["bands_reached"] < len(sch["bands"]):
            print("POZOR: výtisk je nižší než poslední pásmo. Zvětši model nebo zmenši výšku pásma.")
        print(f"Uloženo: {args.out} a {args.out.with_suffix('.rozvrh.json')}")

    elif args.cmd == "rate":
        from .validation import add_rating

        scores = {}
        for s in args.score:
            k, v = s.split("=")
            scores[int(k)] = int(v)
        e = add_rating(args.project, args.schedule, scores, args.best, args.note, args.photo)
        print(f"Uloženo do {args.project}: nejlepší pásmo {e['best_band']}")
    return 0
