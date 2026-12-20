"""Karty nastavení (doporučené, alternativy, reference) na referenčním měření."""
import pytest

from conftest import PROJECT
from tuner import criteria as C
from tuner import scenarios as SC
from tuner import shapers as S
from tuner.analysis import analyze_axis, apply_preference
from tuner.project import Project


@pytest.fixture(scope="module")
def data():
    p = Project.load(PROJECT)
    p.print_accel = 3000
    return p, [analyze_axis(p, ax) for ax in "XY"]


def test_recommended_respects_class_limit(data):
    p, res = data
    for key in ("jemny", "vyvazeny"):
        sset = SC.build(p, res, key)
        lim = C.CLASS[key].limit
        assert all(sm <= lim + 1e-6 for sm in sset.recommended.smoothing.values())


def test_alternatives_differ_and_factory_reference(data):
    p, res = data
    sset = SC.build(p, res, "vyvazeny")
    for a in sset.alternatives:
        assert not SC.same_settings(a.shapers, sset.recommended.shapers)
    keys = [r.key for r in sset.references]
    assert "factory" in keys
    fac = next(r for r in sset.references if r.key == "factory")
    assert fac.shapers["X"].type == "MZV" and fac.shapers["X"].freq == pytest.approx(50.7)
    # ruční / osobní srovnání z project.json se do karet nedostanou
    assert all(r.key in ("orig", "factory", "orig_factory") for r in sset.references)


def test_menu_card_only_when_gcode_needed(data):
    p, res = data
    sset = SC.build(p, res, "vyvazeny")
    if sset.recommended.gcode_only():
        assert sset.menu is not None and all(sh.type in S.MENU_TYPES for sh in sset.menu.shapers.values())
    else:
        assert sset.menu is None


def test_deltas():
    assert SC.delta_rel(1.2, 1.0).sign == 1 and SC.delta_rel(0.8, 1.0).sign == -1
    assert SC.delta_rel(1.01, 1.0).sign == 0
    assert SC.delta_mm(0.15, 0.10).sign == 1 and SC.delta_mm(0.101, 0.10).sign == 0


def test_apply_preference_switches_recommendation(data):
    p, res = data
    apply_preference(res, "jemny")
    assert all(S.smoothing(r.recommended.best.shaper, 3000) <= 0.10 + 1e-6 for r in res)
    apply_preference(res, "vyvazeny")


def test_pdf_builds(data, tmp_path):
    from tuner.pdf import build_pdf

    p, res = data
    out = build_pdf(p, res, tmp_path / "r.pdf", pref="vyvazeny")
    assert out.exists() and out.stat().st_size > 50_000
