import numpy as np
import pytest

from tuner import shapers as S

# Příklad z dokumentace Klipperu (Measuring Resonances): smoothing a suggested max_accel
KLIPPER_DOC = [
    ("ZV", 34.4, 0.132, 4500),
    ("MZV", 34.6, 0.170, 3500),
    ("EI", 41.4, 0.188, 3200),
    ("2HUMP_EI", 51.8, 0.201, 3000),
    ("3HUMP_EI", 61.8, 0.215, 2800),
]


@pytest.mark.parametrize("kind,f,smooth,accel", KLIPPER_DOC)
def test_matches_klipper_doc(kind, f, smooth, accel):
    sh = S.Shaper(kind, f)
    assert S.smoothing(sh) == pytest.approx(smooth, abs=0.0015)
    assert S.max_accel(sh) == pytest.approx(accel, rel=0.03)


@pytest.mark.parametrize("kind", S.ALL_TYPES)
def test_unit_gain_and_suppression(kind):
    sh = S.Shaper(kind, 50.0)
    A, T = sh.pulses
    assert T[0] == 0 and np.all(np.diff(T) > 0)
    # Na nízkých frekvencích shaper nic neutlumí
    assert S.response(sh, np.array([1.0]), 0.1)[0] == pytest.approx(1.0, abs=0.03)
    # Na návrhové frekvenci a tlumení 0,1 zbyde nejvýš 5 % (EI rodina) / skoro 0 (ZV rodina)
    assert S.response(sh, np.array([50.0]), 0.1)[0] < 0.051


def test_gcode():
    assert S.Shaper("EI", 55).gcode("x") == "M593 X1 T3 F55"
    assert S.Shaper("ZVD", 48).gcode("Y") == "M593 Y1 T1 F48"
