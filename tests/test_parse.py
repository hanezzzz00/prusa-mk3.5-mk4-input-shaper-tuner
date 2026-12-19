from conftest import PROJECT
from tuner.parse import parse_text
from tuner.project import Project

SAMPLE = """>>> M959 Y F15 G100 H1
SENDING:M959 Y F15 G100 H1
echo:Running: M959 Y F15 G100 H1
excitation_frequency[Hz] measurement_frequency[Hz] excitation[m/s^2] X[m/s^2] Y[m/s^2] Z[m/s^2] X_gain Y_gain Z_gain
Sample freq: 1321.18
15.00 15.00 2.51 2.55795 2.55795 1.67859 1.01937 1.01937 0.66894
16.00 16.00 2.50 2.60088 2.60088 1.75299 1.03979 1.03979 0.70082
ZV tune: Maximum resonant gain: 0.54 at frequency: 66.00 damping ratio: 1.40838
Error:damping ratio must be lower than 1
ok
"""


def test_parse_sample():
    sw = parse_text(SAMPLE)
    assert sw.command == "M959 Y F15 G100 H1"
    assert sw.excited_axis == "Y"
    assert sw.sample_freq == 1321.18
    assert list(sw.freq) == [15.0, 16.0]
    assert sw.x_equals_y()
    assert sw.zv_tune["damping_ratio"] == 1.40838
    assert any("damping ratio" in m for m in sw.messages)


def test_raw_files_jan():
    p = Project.load(PROJECT)
    assert len(p.tests) == 7
    for t in p.tests:
        assert len(t.sweep.freq) == 86
        assert t.sweep.freq[0] == 15 and t.sweep.freq[-1] == 100
        assert t.sweep.x_equals_y(), "MK3.5: sloupce X a Y musí být shodné"
        assert 1300 < t.sweep.sample_freq < 1350
    assert [t.id for t in p.tests if t.direct] == ["1", "2"]
