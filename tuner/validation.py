"""Hodnocení vytištěné věže: uloží se do project.json a přejde do reportu."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path


def add_rating(project_json: Path, schedule_json: Path, scores: dict[int, int], best: int | None,
               note: str = "", photo: str | None = None) -> dict:
    cfg = json.loads(project_json.read_text(encoding="utf-8"))
    sch = json.loads(schedule_json.read_text(encoding="utf-8"))
    n = len(sch["bands"])
    for k, v in scores.items():
        if not 1 <= k <= n:
            raise ValueError(f"pásmo {k} neexistuje (věž má {n} pásem)")
        if not 1 <= v <= 5:
            raise ValueError("hodnocení je 1 (nejhorší) až 5 (nejlepší)")
    if best is None and scores:
        best = max(scores, key=lambda k: scores[k])
    try:
        sched_ref = str(schedule_json.resolve().relative_to(project_json.parent.resolve()))
    except ValueError:
        sched_ref = str(schedule_json.resolve())
    entry = {
        "date": date.today().isoformat(),
        "schedule": sched_ref,
        "scores": {str(k): v for k, v in sorted(scores.items())},
        "best_band": best,
        "note": note,
    }
    if photo:
        entry["photo"] = photo
    cfg.setdefault("validation", []).append(entry)
    project_json.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def load_validation(project_json: Path) -> list[dict]:
    cfg = json.loads(Path(project_json).read_text(encoding="utf-8"))
    out = []
    for v in cfg.get("validation", []):
        p = Path(v["schedule"])
        if not p.is_absolute():
            p = Path(project_json).parent / p
        sch = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        out.append(v | {"schedule_data": sch})
    return out
