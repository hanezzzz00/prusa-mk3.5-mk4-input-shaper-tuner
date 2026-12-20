# Prusa MK3.5/MK4 Input Shaper Tuner

**English** | [Čeština](README.cs.md)

> Unofficial community tool, not a product or tool of Prusa Research. Use at your own risk.

A Windows desktop wizard for the Prusa MK3.5 (MK4, MK4S and MK3.9 experimental) that:
1. connects to the printer over USB,
2. measures resonances with the accelerometer point by point (`M958`) at several head and bed positions,
3. evaluates all measurements together,
4. recommends input shaper settings that can be sent straight to the printer.

Optionally it creates a concise PDF report; a test tower is a separate, optional tool. The user interface is available in **English and Czech** (switch on the start page); the PDF and Markdown report follow the selected language.

## Download and run

A ready-made `InputShaperTuner.exe` (single file, no Python needed) is on the [Releases](https://github.com/hanezzzz00/prusa-mk3.5-mk4-input-shaper-tuner/releases) page.

**Build the .exe yourself**
1. Install Python 3.11+ from https://www.python.org/downloads/ (tick "Add python.exe to PATH").
2. Run `build_exe.bat` in the source folder.
3. After about 5 minutes `InputShaperTuner.exe` (~110 MB) appears one folder up, next to the source folder. The Python environment lives in `%LOCALAPPDATA%\InputShaperTuner\buildenv` and temporary files in `%TEMP%`, so nothing extra is created in the source folder.

**Run from source:** double-click `run_app.bat` (installs packages on first run into the same environment).

## Wizard

| Step | What happens |
|---|---|
| Connect | Pick the COM port. `M115` checks the model and firmware (up to 9.2.0 the accelerometer range is ±2 g, from 9.2.1 ±4 g), backs up the current `M593` and reads the machine acceleration limit (`M201`). **Simulation** replays a real MK3.5 measurement without a printer. **Open saved measurement** jumps to results. |
| Settings | Tests: quick (1, 2), standard (1, 6, 2), thorough (1–7). Positions: centre only, cross (5, default), 3×3 grid. Criteria: external perimeter acceleration from the print profile selected in PrusaSlicer (if installed), otherwise the Prusa factory profiles (MK3.5 SPEED 3000 mm/s², STRUCTURAL, stealth or generic). Machine limits (`machine_max_acceleration_x/y`, `M201`) are only an upper bound. Optional sensor note. Time estimate. |
| Measure | For each test: how to mount and orient the sensor → **Check orientation** (`M958` at 20 Hz) → **Start**: all positions in a row (`G1` to the position, point-by-point `M958` sweep, live plot). Unlike `M959`, `M958` does not change the shaper and cannot crash the firmware on cross-axis tests (ZV damping ≥ 1 → error screen). If the signal gets close to the sensor range, the position is re-measured with lower excitation. After a printer reset or disconnect the app reconnects and finishes the remaining positions. **STOP** = `M112`. Tests with the sensor on the bed run at Z 60 mm so the head cannot hit the sensor. Tests are named by what they measure (e.g. "Bed · excitation Y"); the number is only the test type, not the order, and each test has an explanation of how to read it. A QR code and link point to the Prusa Knowledge Base guide with photos of the correct accelerometer placement (MK3.5 or MK4). |
| Results | Choose the **smoothing criterion** at the external perimeter acceleration: **gentle** ≤ 0.10 mm (practically indistinguishable), **balanced** ≤ 0.20 mm (slight rounding of sharp corners, fine for common prints, default) or **aggressive** > 0.20 mm (noticeable rounding, strongest vibration suppression). The *Setting options* tab shows cards: the recommended setting (filter, frequency, G-code), alternatives that really differ, the factory and original (pre-tuning) settings, each with X+Y residual vibration and smoothing-vs-acceleration plots on the same scale and colour-coded impact vs. the recommendation. The axis tabs show the measured data. A splitter lets you give the plots more room. |
| Apply | **Send to printer** (until restart), **Save permanently** (`M593 W1`), **Restore original**. Plus **PDF report**: measured-data extract, procedure, criteria and the setting cards; settings available only via the menu appear just as a note at the end. |

Each session is saved to `Documents\InputShaperTuner\<date_time>\`: raw outputs `test_N_<position>.txt` (with a header: firmware, excitation, position, sensor note), `project.json` and results in `vysledky\`.

**Terminal** (side panel, after connecting): shows all communication with the printer, also during measurement, and lets you send your own G-code (blocked while measuring).

**Test tower** (side panel, optional, any time): inserts shaper settings band by band into a sliced tower (text `.gcode`). After a measurement the bands are prefilled from the setting cards; without one you enter them yourself.

## MK4, MK4S, MK3.9 (experimental)
The model is detected from `M115`. MK4 has a three-axis accelerometer, so the sensor does not need to be rotated and the perpendicular direction is measured at the same time. Tests: 1 (head, X excitation), 3 (head, Y), 4 (bed, X), 2 (bed, Y). Criteria follow the PrusaSlicer MK4IS/MK4S profiles (SPEED: 4000 mm/s² including external perimeters, STRUCTURAL: external perimeters 1500). Not yet verified on a real MK4; the MK4 simulation is assembled from MK3.5 data.

## Command line (optional)

```
pip install -r requirements.txt
python -m tuner analyze data/2026-12-07/project.json      # plots + summary
python -m tuner report  data/2026-12-07/project.json --accel 3000 --preference vyvazeny   # PDF
python -m tuner tower tower.gcode -o tower_X.gcode --band X=EI@58 --band X=EI@55 --fixed Y=EI@49.2
python -m pytest tests                                     # 40 tests
```

## Structure

| File | Purpose |
|---|---|
| `tuner/app.py` | GUI wizard (PySide6) |
| `tuner/printer.py` | serial communication, M115/M593/M503/M958/M959, simulator |
| `tuner/firmware.py` | firmware versions, sensor range, clipping check |
| `tuner/criteria.py`, `tuner/prusaslicer.py` | evaluation criteria, PrusaSlicer profile reader |
| `tuner/tests_matrix.py` | tests 1–7, sensor instructions, modes, positions |
| `tuner/parse.py`, `tuner/analysis.py` | parser, axis response, peaks, damping, shaper selection |
| `tuner/shapers.py` | shapers (formulas from the firmware), Klipper-style metrics |
| `tuner/scenarios.py` | setting cards: recommended, alternatives, factory/original, menu-only |
| `tuner/report.py`, `tuner/pdf.py` | plots, summary, PDF |
| `tuner/tower.py`, `tuner/validation.py` | optional test tower and its rating |
| `sim_data/` | reference MK3.5 measurement used for simulation and tests |

## Status
- 0.4: correct acceleration limit from PrusaSlicer profiles (uses M201 X/Y instead of the inherited 1250 "extruding" value), cross-axis tests no longer add false peaks, smoothing shown at print acceleration, priority options, CZ/EN, terminal, safe Z for bed tests. Validated on a real 5-position MK3.5 measurement: X 2HUMP_EI 63 Hz, Y EI 53 Hz (balanced) / 2HUMP_EI 58 Hz (more suppression).
- 0.4.1: PDF report, summary and plots in the selected language (English or Czech); the priority table fits the window.
- 0.4.2: switching the language no longer crashes the app (the window is rebuilt in place instead of restarting the exe).
- 0.4.3: corner smoothing is judged at external perimeter acceleration (infill and travel do not count); a lower M201 limit reported by the printer is shown as a visible choice instead of silently lowering the profile; the printer settings (M503) are saved with each measurement.
- 0.5: smoothing criterion in three classes (gentle / balanced / aggressive) chosen by the user; evaluation at external perimeter acceleration from the profile, machine limit only as an upper bound; new concise PDF report with setting cards (recommended, alternatives, factory and original settings, colour-coded impacts, same plot scales, labels not overlapping curves); larger plot area in the app; test tower as a separate optional tool; QR code and link to the Prusa accelerometer placement guide; no references to personal profiles.
- 0.3.2: fixed an occasional crash after a measurement or on close; `project.json` is saved after every measurement.
- Verified on Windows 11 (build and simulation) and on a real MK3.5 with firmware 9.2.0 (point-by-point `M958` measurement). Not yet verified on a real MK4.
