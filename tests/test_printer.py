from pathlib import Path

from tuner.printer import Link, Printer, SimulatedTransport, parse_m593
from tuner.tests_matrix import MODES, plan

RAW = {str(i): Path(__file__).resolve().parents[1] / "sim_data" / f"test_{i}.txt" for i in range(1, 8)}


def test_parse_m593_firmware_format():
    b = parse_m593(["echo:axis X type=EI_2HUMP freq=64.599998 damp=0.100000 vr=20.000000",
                    "echo:axis Y type=MZV freq=40.599998 damp=0.100000 vr=20.000000",
                    "echo:axis Z disabled", "echo:weight_adjust y freq_delta=-20.000000 mass_limit=800.000000"])
    assert b.x.type == "2HUMP_EI" and abs(b.x.freq - 64.6) < 1e-3
    assert b.restore_gcode() == ["M593 X1 T4 F64.60 D0.100 R20", "M593 Y1 T2 F40.60 D0.100 R20", "M593 A-20 M800"]


def test_simulated_session_restores_shaper():
    pr = Printer(Link(SimulatedTransport(RAW, speed=1000)))
    info = pr.identify()
    assert info.is_mk35
    backup = pr.read_shaper()
    assert pr.read_print_accel() == 4000
    assert 0.9 < pr.check_orientation("X") < 1.2
    sw, text = pr.run_m959("X", 15, 100, 1, None, test_id="1")
    assert len(sw.freq) == 86 and text.startswith(">>> M959 X F15 G100 H1")
    assert pr.read_shaper().x.type == "ZV"  # M959 přepsal shaper
    pr.restore(backup)
    assert pr.read_shaper().label() == backup.label()


def test_modes():
    assert [t.id for t in plan("standard")] == ["1", "6", "2"]
    assert len(plan("dukladny")) == 7 and set(MODES) == {"rychly", "standard", "dukladny"}
    assert [t.id for t in plan("dukladny") if t.direct] == ["1", "2"]


def test_positions_move_and_use_d(tmp_path):
    from tuner.analysis import analyze_axis
    from tuner.project import Project
    from tuner.session import save_raw, write_project
    from tuner.tests_matrix import TESTS, positions

    tr = SimulatedTransport(RAW, speed=1000)
    pr = Printer(Link(tr))
    pr.identify()
    backup = pr.read_shaper()
    pos = positions("kriz")
    t1 = TESTS["1"]
    peaks = {}
    for p in pos:
        sw, text = pr.run_m959("X", 15, 100, 1, p, test_id="1")
        assert ">>> M959 X F15 G100 H1 D" in text and text.startswith("; poloha")
        assert tr.pos["X"] == p.x and tr.pos["Y"] == p.y
        save_raw(tmp_path, t1, text, p)
        peaks[p.name] = float(sw.freq[sw.chip_gain.argmax()])
    log = "\n".join(pr.link.log)
    assert log.count("> G28") == 1  # homing jen jednou
    assert peaks["vlevo"] > peaks["střed"] > peaks["vpravo"]  # simulace posouvá frekvenci podle X
    pj = write_project(tmp_path, [t1], "sim", 4000, 0.12, backup, pos)
    proj = Project.load(pj)
    assert len(proj.tests) == 5 and proj.positions_for("X")[0] == "střed"
    r = analyze_axis(proj, "X")
    assert r.response.multi_position and len(r.position_peaks) == 5
    import numpy as np
    for v in r.response.per_position.values():
        assert np.all(r.response.combined >= v - 1e-12)


def test_sweep_m958_matches_m959_and_keeps_shaper():
    from tuner.firmware import check_clipping

    pr = Printer(Link(SimulatedTransport(RAW, speed=1000)))
    info = pr.identify()
    assert info.fw.accel_range_g == 2 and str(info.fw.version) == "9.2.0+17496"
    before = pr.read_shaper().label()
    sw, text = pr.run_sweep("X", 15, 100, 1, None, test_id="1")
    assert len(sw.freq) == 86 and sw.sample_freq and sw.meta["firmware"].startswith("Prusa-Firmware-Buddy 9.2.0")
    assert pr.read_shaper().label() == before  # M958 shaper nemění
    ref, _ = pr.run_m959("X", 15, 100, 1, None, test_id="1")
    assert abs(sw.chip_gain.max() - ref.chip_gain.max()) < 1e-6
    c = check_clipping(sw, info.fw)
    assert c.level == "riziko" and 1000 <= c.suggested_accel_mm() < 2500
    low, _ = pr.run_sweep("X", 15, 100, 1, None, test_id="1", accel_mm=c.suggested_accel_mm())
    assert check_clipping(low, info.fw).level == "ok"
    assert abs(low.chip_gain.max() - sw.chip_gain.max()) < 1e-6  # zesílení nezávisí na buzení


def test_cross_test_m959_crash_and_sweep_recovery():
    import pytest
    from tuner.printer import ConnectionLost

    tr = SimulatedTransport(RAW, speed=1000)
    pr = Printer(Link(tr))
    pr.identify()
    with pytest.raises(ConnectionLost):
        pr.run_m959("X", 15, 100, 1, None, test_id="5")  # křížový test s G < 0,68: firmware spadne
    tr.crash_at = ("6", 40.0)
    with pytest.raises(ConnectionLost) as e:
        pr.run_sweep("Y", 15, 100, 1, None, test_id="6")
    assert "; neuplne: ano" in e.value.partial and not pr.homed
    pr.after_reset(0.2)
    sw, _ = pr.run_sweep("Y", 15, 100, 1, None, test_id="6")  # po restartu znovu: homing a měření
    assert len(sw.freq) == 86


def test_mk4_simulation_three_axis():
    from tuner.analysis import test_channels
    from tuner.project import TestRun
    from tuner.tests_matrix import plan

    pr = Printer(Link(SimulatedTransport(RAW, speed=4000, model="mk4")))
    info = pr.identify()
    assert info.model == "mk4"
    t = plan("standard", "mk4")[0]
    sw, _ = pr.run_sweep(t.excited_axis, 15, 100, 1, None, test_id=t.id)
    assert sw.full_xyz and abs(sw.axis_gain("X").max() - 6.12) < 0.05
    tr = TestRun(t.id, "", t.excited_axis, t.sensor_location, t.sensor_direction, sweep=sw)
    ch = test_channels(tr)
    assert tr.direct and len(ch) == 2 and not ch[1].estimated  # kolmý směr je skutečně změřený
