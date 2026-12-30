# 00 — Roadmap: learning to build a welding robot from scratch

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

This curriculum teaches you to design, build and integrate a robotic welding
cell **using the real files of this repository**: the PAROL6 arm model, the
OpenWeld Python package, the Weld I/O Supervisor firmware, the electrical
design and the CAD. Every number in these modules comes from those files or
from running their code. When a number is an assumption, the text says so.

## Who it is for

- **You can program in Python.** You have written a class and run `pytest`.
- **You have built something electrical.** You have soldered, used a
  multimeter, and know what a relay and a MOSFET are. You need not have
  designed a safety circuit; module 03 teaches that.
- **You have no welding qualification.** That is expected. You will run every
  exercise in dry-run mode. A qualified welding operator strikes the first arc,
  after the safety validation (module 09, step L).

Helpful but not required: high-school vectors and matrices, a first course in
statics, and having used a 3-D printer.

## What you will be able to do at the end

1. Explain every design decision of the OpenWeld cell with a number behind it.
   Examples: why the torch is mounted sideways, why the fixture sits 320 mm in
   front of the robot, why the datum side faces are 187 mm apart.
2. Build the cell: arm, torch holder, fixture, Weld I/O Supervisor and safety
   chain.
3. Commission and calibrate it: TCP, work frame, touch latency.
4. Run and validate the repeatable task, the dry-run 100 mm butt joint.
5. Transfer the stack to another robot. That means a new kinematic model, a
   new backend and a new cell layout.

## The modules

| # | Module | You learn | Main project files |
|---|---|---|---|
| 00 | Roadmap (this page) | how the course is organised | — |
| 01 | [Welding process](01-welding-process.md) | GTAW physics, lift-arc, heat input, the WPS, process models | `openweld/process/wps.py`, `openweld/sim/thermal.py` |
| 02 | [Mechanical design](02-mechanical-design.md) *(separate author)* | torque budgets, torch holder, fixture, insulation, thermal stand-off | `cad/`, `openweld/tool.py` |
| 03 | [Electronics](03-electronics.md) *(separate author)* | safety chain, relays, touch-sense and Hall circuits, grounding | `electrical/` |
| 04 | [Kinematics](04-kinematics.md) | frames, URDF, FK, Jacobian, IK, branches, conventions | `openweld/spatial.py`, `openweld/robot_model.py`, `openweld/models/parol6.py` |
| 05 | [Motion control](05-motion-control.md) | steppers, profiles, loop latency, joint loads, layout design | `openweld/trajectory.py`, `openweld/sim/dynamics.py`, `tools/layout_study.py` |
| 06 | [Calibration](06-calibration.md) | homing, pivot TCP, touch latency, 3-2-1 frames, error budgets | `openweld/calibration/` |
| 07 | [Sensing](07-sensing.md) | touch sensing, arc current, drag detection, seam sensors | `electrical/README.md`, `openweld/sequencer.py` |
| 08 | [Software integration](08-software.md) | HAL, sequencer, interlocks, protocol, simulation, tests | `openweld/sequencer.py`, `openweld/io/`, `firmware/weld_supervisor/` |
| 09 | [Build lab](09-build-lab.md) *(separate author)* | step-by-step build, commissioning, dry run, live gate | `docs/build/` |
| 10 | [Troubleshooting](10-troubleshooting.md) *(separate author)* | symptom → cause → check → fix across the cell | all |

## How the modules depend on each other

```mermaid
graph TD
    M00[00 Roadmap] --> M01[01 Welding process]
    M00 --> M04[04 Kinematics]
    M01 --> M02[02 Mechanical design]
    M04 --> M02
    M01 --> M03[03 Electronics]
    M04 --> M05[05 Motion control]
    M02 --> M05
    M05 --> M06[06 Calibration]
    M03 --> M07[07 Sensing]
    M06 --> M07
    M05 --> M08[08 Software integration]
    M07 --> M08
    M02 --> M09[09 Build lab]
    M03 --> M09
    M08 --> M09
    M06 --> M09
    M09 --> M10[10 Troubleshooting]
```

The two entry points are **01** (process) and **04** (kinematics). You can do
them in parallel. Everything converges on **09**, where you build and
commission the real cell.

## The system you are building

```
                       ┌───────────── PC (Python 3.11+) ─────────────┐
   job YAML ─────────► │ openweld CLI → planner → WeldSequencer      │
   calibration JSON ─► │        │ RobotBackend           │ WeldIO    │
                       └────────┼────────────────────────┼───────────┘
                         UDP    │ parol6-server           │ USB CDC
                                ▼                         ▼
                   PAROL6 control board        Weld I/O Supervisor (RP2040)
                   (STM32, 6x TMC5160)          K1 trigger ─┐  K2 sense ─┐
                          │ steppers                       │            │
                          ▼                                ▼            ▼
         6-axis PAROL6 ── side-mount torch ◄────── TIG welder (lift-arc) │
                              │ tungsten  ╲                              │
                              ▼            ╲ touch-sense 12 V (isolated) ┘
                   fixture: coupons on copper bar, datum blocks, pivot dimple
   safety relay: E-stop / door ──► 24V_SAFE ──► K1 coil chain (arc impossible without it)
```

## A suggested 10-week schedule (about 6–8 h per week)

| Week | Theory | Hands-on (no arc) | Checkpoint |
|---|---|---|---|
| 1 | 00, 01 §1–4 | Install the venv, run `pytest`; read the arcResearch weld log | `pytest tests` passes (count in §"Tests with expected results" below) |
| 2 | 01 §5–8, 04 §1–4 | FK by hand at q = 0; check against `parol6.load().fk` | flange at (250.92, 0, 334.00) mm |
| 3 | 04 §5–9 | IK branches exercise; Euler-convention exercise | find the 4 IK branches of the weld-start pose |
| 4 | 02, 05 §1–3 | Order parts (see BOM); print the PAROL6 and holder parts | J3 torque budget recomputed by hand |
| 5 | 05 §4–7, 03 | Assemble the arm, wire the PAROL6 board; bench-test the WIS with `make test` | arm homes; firmware 55 tests pass |
| 6 | 06 §1–4 | Build the torch holder and fixture; mastering and J5 homing offset | homing repeatable |
| 7 | 06 §5–8, 07 | Wire the touch-sense circuit; measure the welder idle resistance; latency measurement | touch reads 0 with the torch in air, 1 on contact |
| 8 | 08 | Pivot TCP and 3-2-1 calibration on hardware | pivot RMS ≤ 0.75 mm (GOOD ≤ 0.3 mm), condition < 50 |
| 9 | 09 | Physical dry runs (10 cycles), fault-injection drills | dry-run acceptance table filled |
| 10 | 09 live gate, 10 | Handover to a qualified welding operator; qualification coupons (operator) | live results recorded separately |

You can stretch the schedule. Do not reorder weeks 8–10: calibration comes
before validation, and validation comes before any arc.

## How every module is structured

Each module (01–08) follows the same six-part pattern:

1. **Goals**: what you can do afterwards.
2. **Principles**: the physics or mathematics, kept to what you need.
3. **Worked example from the project files**: real numbers. Each comes with
   the command that reproduces it.
4. **Hands-on exercises**: paper, code (`.venv/bin/python`), and bench where
   relevant.
5. **Tests with expected results**: an exact command and the output you should
   get. Simulated expectations and physical expectations are always in
   separate tables.
6. **Troubleshooting**: symptom → likely cause → check → fix.

## Getting the software ready

```bash
cd openweld                       # the repository root
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]" scipy
.venv/bin/python tools/make_dynamics_model.py      # mesh-free MuJoCo model (already committed)
.venv/bin/python -m pytest tests                # Python tests
make -C firmware/weld_supervisor test              # firmware core tests (needs g++)
```

## Tests with expected results (environment check)

| Command | Expected (simulated / host) |
|---|---|
| `.venv/bin/python -m pytest tests` | ends with `N passed`, no failures. At the time of writing the five test files collect 11 + 21 + 15 + 30 + 17 = 94 tests (kinematics, sequencer, calibration/misc, supervisor client, CAD); the number grows as the project grows. |
| `make -C firmware/weld_supervisor test` | `55 tests, 4070378 checks, 0 failed checks, 0 failed tests` and `ino_smoke: 36 checks, 0 failed` |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml` | `OW-JOB-001 butt joint 100 mm [DRY_RUN] success=True fault=None cycle=62.2 s` and a seam line with `travel_length_mm=93.988, mean_speed_mm_s=2.998` |
| `.venv/bin/openweld plan programs/butt_joint_100mm.yaml` | ends with `PLAN OK`; J3 is the most loaded joint (`use  74.8 %` with the 0.382 kg CAD tool mass; the number moves if `openweld/tool.py` changes) |

There is no physical expectation for this module.

## Safety rules for learners (read before touching hardware)

1. **No arc until the live gate of module 09.** Every exercise in modules
   01–08 runs in simulation or in DRY_RUN. In DRY_RUN the key switch is in DRY
   and the weld-trigger relay K1 has no coil supply, so the arc is impossible
   in hardware.
2. **The welder stays switched off at the mains** during all dry-run work. The
   one exception is the welder idle-resistance measurement in module 07: the
   welder is ON but the trigger is open, exactly as described in
   `electrical/README.md` §13 C.
3. **Never use HF start.** OpenWeld uses lift-arc only. High-frequency
   ignition can destroy the PAROL6 electronics and the WIS (module 01 §3).
4. **The PAROL6 E-stop is software-mediated.** The PC stops the arm when it
   reads the contact open. It is not a safety-rated stop, so stay out of the
   arm's reach while it moves under program control. The arm has no brakes:
   it drops if motor power is cut.
5. **Stainless steel fume contains hexavalent chromium** (module 01 §8). Fume
   extraction and respiratory protection are part of the live gate, not
   optional extras.
6. **Mains wiring** (welder supply, contactor) is done or checked by a
   qualified electrician.
7. If anything in a module contradicts the safety warnings of PAROL6
   (`SAFETY_WARNING_AND_DISCLAIMER.md` in the PAROL6 repository) or of your
   welder's manual, those documents win.

## Troubleshooting the setup

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| `ModuleNotFoundError: mujoco` | dev extras not installed | `.venv/bin/pip show mujoco` | `.venv/bin/pip install -e ".[dev]"` |
| `ModuleNotFoundError: scipy` in thermal tests | scipy is not in the base dependencies | `.venv/bin/python -c "import scipy"` | `.venv/bin/pip install scipy` |
| `make: g++: not found` | no C++ toolchain | `g++ --version` | install `build-essential` (Debian/Ubuntu) |
| `FileNotFoundError: parol6_dynamics.xml` | derived model not generated | `ls third_party/parol6_description` | `.venv/bin/python tools/make_dynamics_model.py` |
| Tests pass but `openweld` command not found | package not installed editable | `ls .venv/bin/openweld` | `.venv/bin/pip install -e .` |
