import pytest

from tuner.tower import AxisSetting, apply, make_plan, sweep_bands

GCODE = "\n".join(
    ["M862.3 P \"MK3.5\"", "M74 W0", "G28", "G1 Z0.2 F720"]
    + sum([[";LAYER_CHANGE", f";Z:{z/10:.1f}", ";HEIGHT:0.2", f"M74 W{z}", "G1 X10 Y10 E1"] for z in range(2, 122, 2)], [])
    + ["M84"]
)


def test_parse_setting():
    s = AxisSetting.parse("x=ei@58")
    assert s.gcode() == "M593 X1 T3 F58"
    with pytest.raises(ValueError):
        AxisSetting.parse("X=EI@120")  # firmware MK3.5 max 100 Hz
    with pytest.raises(ValueError):
        AxisSetting.parse("X=FOO@50")


def test_sweep_bands():
    b = sweep_bands("Y", "EI", 45, 53, 2)
    assert [x[0].freq for x in b] == [45, 47, 49, 51, 53]


def test_apply_inserts_bands_and_strips_m74():
    plan = make_plan(sweep_bands("X", "EI", 52, 61, 3), start_z=2.0, band_height=2.0,
                     fixed=[AxisSetting.parse("Y=EI@49.2")])
    out, st = apply(GCODE, plan)
    lines = out.splitlines()
    assert st["changes"] == 4 and st["bands_reached"] == 4
    # Před první vrstvou: M74 W0, pevné Y, pásmo 1
    first_layer = lines.index(";LAYER_CHANGE")
    head = "\n".join(lines[:first_layer])
    assert "M74 W0 ;" in head and "M593 Y1 T3 F49.2" in head and "M593 X1 T3 F52" in head
    # Pásmo 2 začíná na Z 4,0 (start 2 + 1·2)
    i = lines.index(";Z:4.0")
    assert lines[i + 2].startswith("M593 X1 T3 F55")
    assert "M593 X1 T3 F55" not in "\n".join(lines[:i])
    # Žádné aktivní M74 W<n> kromě našeho W0
    active = [l for l in lines if l.startswith("M74")]
    assert active == ["M74 W0 ; kompenzace hmotnosti: hmotnost 0 g po celý tisk (frekvence Y platí přesně)"]
    assert st["m74_removed"] == 61


def test_bgcode_rejected():
    plan = make_plan(sweep_bands("X", "EI", 52, 55, 3), 1, 5)
    with pytest.raises(ValueError):
        apply("GCDE\x01binary", plan)
