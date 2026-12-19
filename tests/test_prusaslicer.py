from pathlib import Path

from tuner import prusaslicer

FIX = Path(__file__).parent / "fixtures" / "prusaslicer" / "PrusaSlicer"


def test_profile_accel_ignores_retract_and_uses_xy():
    sp = prusaslicer.load_selected(FIX)
    assert sp is not None
    assert sp.max_print_accel == 4000  # výplň; přejezdy se nepočítají
    assert sp.visible_accel == 3000  # vnější perimetry (horní plochy 1500)
    assert sp.perimeter_accel == 3000
    assert prusaslicer.matches_model(sp, "mk35")
