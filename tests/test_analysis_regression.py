"""Regrese na referenčním měření MK3.5 ze 7. 12. 2026 (sim_data/test_1–7.txt)."""
import pytest

from conftest import PROJECT
from tuner.analysis import analyze_axis
from tuner.project import Project


@pytest.fixture(scope="module")
def results():
    p = Project.load(PROJECT)
    return {ax: analyze_axis(p, ax) for ax in "XY"}


def _has_peak(res, f, tol=1.5):
    return any(abs(p.freq - f) <= tol for p in res.peaks)


def test_peaks_match_manual_analysis(results):
    x, y = results["X"], results["Y"]
    assert _has_peak(x, 65.3) and _has_peak(x, 44.5) and _has_peak(x, 47.8)
    assert _has_peak(y, 44.0) and _has_peak(y, 47.7)
    assert max(x.peaks, key=lambda p: p.height).freq == pytest.approx(65.2, abs=1)
    assert max(y.peaks, key=lambda p: p.height).freq == pytest.approx(44.0, abs=1)


def test_pdf_proposal_residuals(results):
    """EI 55 na X: zbytky na 44,5 / 48 / 65,5 Hz v jednotkách procent jako v PDF."""
    e = results["X"].compare["Návrh z PDF 7. 12."]
    res = {round(f): v for f, v in e.peak_residuals.items()}
    assert res[45] < 0.10 and res[48] < 0.08 and res[65] < 0.08
    assert e.max_accel == pytest.approx(5630, rel=0.02)  # PDF uvádělo ~6 400–6 500, Klipperův vzorec dává 5 630


def test_recommendation_not_worse_than_pdf(results):
    for ax in "XY":
        r = results[ax]
        pdf = r.compare["Návrh z PDF 7. 12."]
        assert r.recommended.best.max_after_robust <= pdf.max_after_robust + 1e-9
        assert r.recommended.best.max_accel >= 4000 * 1.1


def test_old_settings_are_worse(results):
    for ax in "XY":
        r = results[ax]
        assert r.compare["Ruční 2024"].max_after > r.recommended.best.max_after
        assert r.compare["Akcelerometr 2024"].max_after > r.recommended.best.max_after
