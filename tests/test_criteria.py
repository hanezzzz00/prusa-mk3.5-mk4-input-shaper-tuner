from tuner import criteria as C
from tuner.prusaslicer import criteria_from, load_selected


def test_default_is_mk35_speed():
    c = C.get(None)
    assert c.key == "mk35_speed" and c.print_accel == 3000 and c.infill_accel == 4000 and c.accel_margin == 1.0 and c.machine_accel == 4000


def test_prusaslicer_user_preset_inherits_vendor(tmp_path):
    (tmp_path / "vendor").mkdir()
    (tmp_path / "print").mkdir()
    (tmp_path / "vendor" / "PrusaResearch.ini").write_text(
        "[print:*MK3.5*]\ndefault_acceleration = 2500\ninfill_acceleration = 4000\n"
        "[print:0.20mm SPEED @MK3.5 0.4]\ninherits = *MK3.5*\nexternal_perimeter_acceleration = 3000\n"
        "[printer:*MK35*]\nmachine_max_acceleration_extruding = 4000,2500\nmachine_max_acceleration_x = 4000,2500\n"
        "[printer:Original Prusa MK3.5 0.4 nozzle]\ninherits = *MK35*\n", encoding="utf-8")
    (tmp_path / "print" / "Moje.ini").write_text("inherits = 0.20mm SPEED @MK3.5 0.4\ninfill_speed = 200\n", encoding="utf-8")
    (tmp_path / "PrusaSlicer.ini").write_text("[presets]\nprint = Moje\nprinter = Original Prusa MK3.5 0.4 nozzle\n",
                                              encoding="utf-8")
    sp = load_selected(tmp_path)
    assert sp.max_print_accel == 4000 and sp.perimeter_accel == 3000
    c = criteria_from(sp)
    assert c.print_accel == 3000 and c.infill_accel == 4000 and "Moje" in c.name


def test_smoothing_classes():
    assert C.class_of(0.05).key == "jemny" and C.class_of(0.10).key == "jemny"
    assert C.class_of(0.15).key == "vyvazeny" and C.class_of(0.20).key == "vyvazeny"
    assert C.class_of(0.21).key == "agresivni"
    assert C.preference(None).key == "vyvazeny" and C.preference("neznamy").key == "vyvazeny"


def test_machine_cap_limits_external_perimeters(tmp_path):
    (tmp_path / "print").mkdir()
    (tmp_path / "printer").mkdir()
    (tmp_path / "print" / "P.ini").write_text("external_perimeter_acceleration = 5000\ninfill_acceleration = 6000\n",
                                             encoding="utf-8")
    (tmp_path / "printer" / "T.ini").write_text("machine_max_acceleration_x = 4000,2500\n"
                                               "machine_max_acceleration_y = 4000,2500\n", encoding="utf-8")
    (tmp_path / "PrusaSlicer.ini").write_text("[presets]\nprint = P\nprinter = T\n", encoding="utf-8")
    c = criteria_from(load_selected(tmp_path))
    assert c.print_accel == 4000 and c.perimeter_accel == 5000 and c.machine_accel == 4000
