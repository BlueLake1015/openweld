# 05 — Motion control: steppers, profiles, latency, loads and layout

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- convert between joint angles, motor microsteps and step rates for every PAROL6 joint;
- explain why an open-loop stepper arm works, and exactly how it fails (lost steps);
- compute a trapezoidal velocity profile and know when it becomes triangular;
- explain constant-tool-speed "process moves" and why welding needs them;
- predict the touch-sense overshoot from loop latency;
- compute and check joint torques for the welding tool, with speed-dependent derating;
- use a layout study as a design method, and read the result map;
- reason about the thermal duty of the wrist motors.

---

## 1. Principles: steppers, gears and microsteps

Every PAROL6 joint is a NEMA 17 stepper motor driven by a TMC5160 driver,
followed by a gear stage. From `openweld/models/parol6.py` (sources: PAROL
docs `drives-and-ratios.md`, firmware `constants.h`, API `PAROL6_ROBOT.py`):

| Joint | Motor holding torque | Gearing | Ratio | Steps per joint turn | Step size |
|---|---|---|---|---|---|
| J1 | 65 N·cm | HTD3 belt 15→96 | 6.4 | 40 960 | 0.0088° |
| J2 | 65 N·cm | planetary | 20 | 128 000 | 0.0028° |
| J3 | 45 N·cm | planetary 20 + belt 38:42 | 18.095 | 115 810 | 0.0031° |
| J4 | 45 N·cm | HTD3 belt 12→48 | 4 | 25 600 | 0.0141° |
| J5 | 45 N·cm | HTD3 belt 12→48 | 4 | 25 600 | 0.0141° |
| J6 | 16 N·cm | planetary | 10 | 64 000 | 0.0056° |

```
steps per motor turn = 200 full steps × 32 microsteps = 6400
joint angle per step = 360° / (6400 × ratio)
```

**A microstep is not a guaranteed position.** At a fraction of a full step the
motor's holding torque is small, so the real resolution under load is coarser
than the table. That is why the PAROL6 repeatability is specified at 0.1 mm,
not at the step size.

**Why open loop works.** The motors have no encoders. The position is the
count of steps commanded since homing. This is correct as long as every motor
can always deliver the torque that the motion and the load demand. A stepper
that is not overloaded does not lose steps.

**How it fails.** If a joint is overloaded (a collision, a payload over the
limit, too high a speed, too much cable pull), it **loses steps silently**.
The arm is then not where the software thinks it is, and only re-homing
fixes it. For welding this is the worst kind of error: the torch drifts off
the joint without any alarm. OpenWeld defends against it in three ways: a
torque budget with margin (§5), touch sensing at each seam end, which
re-measures the true plate height every cycle (module 06), and the
verification touches of the dry run (module 06 §7).

## 2. Speed limits and the 100 Hz loop

The Python API limits joint speeds in steps/s; acceleration is 3 × speed per
second:

| Joint | Max speed (API) | Max acceleration |
|---|---|---|
| J1 | 15 000 steps/s = 131.8°/s | 395.5°/s² |
| J2 | 25 000 steps/s = 70.3°/s | 210.9°/s² |
| J3 | 32 000 steps/s = 99.5°/s | 298.4°/s² |
| J4 | 10 000 steps/s = 140.6°/s | 421.9°/s² |
| J5 | 10 000 steps/s = 140.6°/s | 421.9°/s² |
| J6 | 27 000 steps/s = 151.9°/s | 455.6°/s² |

The PC talks to the PAROL6 control board over USB at a **100 Hz command
cycle**. Every decision the PC makes is therefore at least 10 ms late, plus
UDP to `parol6-server`, plus the time the arm needs to stop. §4 shows what
that costs.

## 3. Trapezoidal profiles and constant tool speed

`openweld/trajectory.py: trapezoid_s(t, L, v, a)` is the rest-to-rest
profile: accelerate at a to speed v, cruise, decelerate.

```
speed ▲      ┌──────────────── v ────────────────┐
      │     ╱                                     ╲
      │    ╱ ta = v/a                         ta   ╲
      └───┴────────────────────────────────────────┴──► t
          T = L/v + ta          (if a·ta² < L; otherwise triangular:
                                  ta = √(L/a), T = 2ta, peak speed √(aL))
```

Worked examples with the simulator's linear acceleration a = 0.25 m/s²:

| Move | L | v | ta | Accel. distance | T | Shape |
|---|---|---|---|---|---|---|
| weld travel | 94 mm | 3 mm/s | 0.012 s | 0.018 mm | **31.345 s** | trapezoid |
| approach | 30 mm | 20 mm/s | 0.080 s | 0.80 mm | 1.580 s | trapezoid |
| short approach | 5 mm | 20 mm/s | 0.080 s | 0.80 mm | 0.330 s | trapezoid |
| lift | 1.5 mm | 3 mm/s | 0.012 s | 0.018 mm | 0.512 s | trapezoid |

At weld speed the ramps last 12 ms and cover 18 µm. For the weld that
matters, because the arc dwells at the ramps. OpenWeld adds explicit
`start_dwell_s` and `crater_dwell_s` instead of relying on ramp timing.

**Constant tool speed.** A weld bead depends on travel speed. For a straight
line, the *tool* must move at a constant 3 mm/s while every joint follows
whatever non-linear curve the IK demands. The PAROL6 API offers this as a
"process move", `move_p` (`parol6/commands/curved_commands.py`, class
`MovePCommand`, `constant_tool_speed = True`). `Parol6Backend.move_linear`
uses `move_p` with `duration = L / v` whenever v ≤ 10 mm/s, and `move_l` for
faster air moves. The simulator records the achieved speed: the dry run
reports `mean_speed_mm_s=2.998` over `travel_length_mm=93.988`.

**Joint speeds during the weld are tiny.** From the planned joint path of
OW-JOB-001 (94 mm at 3 mm/s):

| Joint | Max speed | Fraction of API max | Step rate | Travel over the seam |
|---|---|---|---|---|
| J1 | 0.77°/s | 0.6 % | 88 steps/s | 23.6° |
| J2 | 0.27°/s | 0.4 % | 96 steps/s | −2.9° |
| J3 | 0.32°/s | 0.3 % | 102 steps/s | −3.3° |
| J4 | 1.70°/s | 1.2 % | 121 steps/s | −48.6° |
| J5 | 0.31°/s | 0.2 % | 22 steps/s | −3.7° |
| J6 | 1.52°/s | 1.0 % | 269 steps/s | 43.0° |

Two consequences follow. (1) The steppers run at very low step rates, where
32× microstepping keeps the motion smooth. Coarse full-stepping at 22 steps/s
would make the torch visibly judder. (2) At such low speed a stepper's
available torque is close to its holding torque, which justifies the 70 %
low-speed derating in §5.

## 4. Latency and touch overshoot

A touch search moves the tungsten towards the plate at `search_speed_mm_s`
(2 mm/s) until the supervisor reports TOUCH. Between contact and standstill
the arm keeps moving for the whole **stop latency** τ:

```
overshoot = v × τ
contact ─┐ poll (≤ 10 ms) ─┐ stop command ─┐ arm decelerates ─┐
         ▼                 ▼               ▼                  ▼
  ───────●─────────────────●───────────────●──────────────────● time
         |←──────────────── τ ───────────────────────────────→|
```

The simulator models τ as the sequencer's 10 ms poll (`WeldSequencer.POLL`)
plus a 20 ms stop latency (`SimRobot(stop_latency_s=0.02)`). Contact can
happen anywhere inside a poll period, so a single touch sees between 20 and
30 ms. The two-speed method of module 06, with 3 repeats per speed, measured
**28.67 ms** at one datum point and **18.67 ms** at another, in the same
simulator. The poll phase is effectively random, and three repeats do not
average it out. Lesson: measure latency with many repeats and report the
spread, not one number. With the dry run's observed overshoot:

```
dry run h_start = −0.054 mm at 2 mm/s  →  effective τ ≈ 27 ms
overshoot at 2 mm/s, τ = 20…30 ms  =  0.04 … 0.06 mm
overshoot at 5 mm/s, τ = 30 ms     =  0.15 mm        (why check() rejects searches > 5 mm/s)
```

On the real robot τ includes USB, UDP, `parol6-server` and the firmware, so it
must be **measured** (`openweld calibrate latency`, module 06 §3). The
compensation is a subtraction: `calibration.tcp.compensate_overshoot`.

## 5. Joint loads: will the steppers hold the torch?

**Worked example: J3 at the weld start (static, CAD tool 0.382 kg).**
`SerialChain.gravity_torques` gives the torque J3 must supply, added up piece
by piece:

| Load case | J2 (N·m) | J3 (N·m) | J5 (N·m) |
|---|---|---|---|
| arm only | −2.44 | 1.83 | 0.00 |
| + torch (0.382 kg) | −3.53 | 2.80 | 0.28 |
| + 3 N cable pull, straight down | −4.44 | 3.62 | 0.53 |

MuJoCo inverse dynamics along the whole weld path adds the joint friction
from the model (J2 0.547, J3 0.591, J5 0.104 N·m) and the (negligible)
inertial terms. `openweld plan` reports the result:

```
   J1: peak  0.203 N m  limit  2.905  use   7.0 %
   J2: peak  4.994 N m  limit  9.085  use  55.0 %
   J3: peak  4.262 N m  limit  5.692  use  74.8 %
   J4: peak  0.353 N m  limit  1.253  use  28.1 %
   J5: peak  0.722 N m  limit  1.259  use  57.3 %
   J6: peak  0.088 N m  limit  1.115  use   7.9 %
```

**Where the limit comes from** (`openweld/sim/dynamics.py`):

```
limit = min( URDF effort ,  motor holding torque × ratio × derate(speed) )
derate(f) = 0.70 − 0.30·f,   f = joint speed / API max speed  (0.70 at rest … 0.40 at max)
J3:  0.45 N·m × 18.095 = 8.14 N·m;  × 0.70 = 5.70 N·m  (URDF effort 14.44 is higher, so not binding)
```

The URDF efforts (J2 20.58, J3 14.44 N·m) exceed what the motors can
deliver (13.0 and 8.14 N·m), so OpenWeld checks against the motor-derived
value. The derating keeps at least 30 % margin, because a stepper loses torque
as it speeds up (its pull-out torque curve falls with step rate), and an
overloaded open-loop stepper fails silently.

**Reading the result.** J3 is the binding joint at 74.8 %: the arm reaches
320 mm forward, and the arm's own weight makes up about half of the J3 load.
The cable pull is a design value (3 N residual with the spring balancer).
Measure it with a spring scale at commissioning. If it is higher, J3's margin
shrinks first.

## 6. The layout study: designing where the fixture goes

Where should the fixture sit? `tools/layout_study.py` answers it as an
optimisation over a grid. For each candidate seam position (x 160–400 mm,
z −40…160 mm, seam left-right; plus a coarse radial grid) it:

1. replays the whole seam program (approach, touches, lift, weld, retract)
   with controller-like warm-started IK for every torch spin from −180° to
   165° in 15° steps (`process/path.evaluate_spin`);
2. rejects spins with an IK failure or branch flip, a wrist closer than 60 mm
   to the plume axis, a joint margin under 5°, or a static torque use over 85 %;
3. keeps the best spin per cell, then picks the cell whose **worst neighbour**
   (±20 mm) still has the largest margin, so a fixture placed 2 cm off still
   works.

Result with the safe joint limits (106 of 163 cells feasible; 42 s on 16 cores):

```
seam centre (x, z) = (320, 120) mm, seam left-right, torch spin 90°
worst joint margin 45.9°, worst neighbour 39.2°, static torque use 0.673,
wrist 100 mm from the plume axis
```

`docs/results/figures/layout_margin_map.png` shows the map. The best region
is a plateau around x ≈ 300–340 mm, z ≈ 80–140 mm. A radial seam (running
away from the robot) is barely feasible anywhere: 2 cells, margins 8–14°.

**The method transfers.** The study found two design changes during
development. (1) When the API/docs joint limits replaced the URDF limits, the
optimum moved 40 mm closer to the robot (from x = 360 mm to x = 320 mm).
(2) Adding torque utilisation to the score showed that J3 loads, not joint
margins, decide how far forward the fixture can go. For another robot, swap
the URDF and rerun.

## 7. Thermal duty of the wrist motors

The PAROL docs (`operating-temperatures.md`) measured motor case
temperatures after 2 h of continuous motion: **J4 73 °C, J5 72 °C**, with PETG
softening at about 80 °C. The wrist motors sit inside the printed forearm, so
their margin is only 7–8 K before any welding heat. Module 02 shows how the
side-mounted torch keeps the arc plume off the wrist (plume adds 0.00 K at
100 mm lateral distance, versus 133 K for a coaxial torch). Motion control
helps too:

- the wrist barely moves during a weld (≤ 1.2 % of max speed), but it
  **holds** torque the whole time, and holding current heats the motor;
- park the arm (`Q_PARK`) between batches;
- if long runs are planned, reduce the holding current in firmware
  (`hold_multiplier` in `motor_init.cpp`). This lowers the available torque,
  so recheck §5.

---

## Hands-on exercises

1. **Paper: step rates.** J1 must turn 23.6° during the 31.3 s weld. Compute
   the mean step rate. (Expected: 23.6/360 × 40 960 / 31.3 ≈ 86 steps/s; the
   table shows a peak of 88.)
2. **Paper: triangular profile.** For a = 0.25 m/s² and v = 20 mm/s, what is
   the longest move that never reaches full speed? (Expected:
   L = v²/a = 1.6 mm.)
3. **Code: profile plot.** Plot `trapezoid_s(t, 0.005, 0.02, 0.25)` for
   t in 0…0.4 s and mark ta and T.
4. **Code: overshoot.** Run the simulated dry run (`openweld simulate`) with
   `SimRobot(stop_latency_s=0.05)` by editing a copy of `sim/scenario.py`.
   Predict the new `h_start_mm` before you run it. (Prediction:
   −2 × (0.05 + ~0.01) ≈ −0.12 mm.)
5. **Code: torque budget.** Change the cable force to 6 N
   (`TorchTool(cable_force_n=6.0)`) and run `joint_loads` along the weld
   path. Which joint fails first? Then move the fixture 40 mm closer
   (`layout["seam_centre_m"][0] = 0.28`) and repeat.
6. **Code: rerun the layout study.** Run `.venv/bin/python tools/layout_study.py`
   (about 45 s on 16 cores). Then change the planning cap `max_util` in
   `choose_spin` to 0.6 and explain how the map changes.
7. **Bench: lost steps on purpose (arm only, no torch).** With the robot
   homed, command a slow J5 move while you gently resist it by hand. Then
   re-home and compare the reported angle before and after homing. Write down
   what you observe. Never do this with the torch mounted.
8. **Bench: cable force.** With the torch and spring balancer mounted, hook a
   spring scale at the torch cable exit and read the residual pull in three
   arm poses. It should stay ≤ 3 N, the design value.

## Tests with expected results

**Simulated / computed:**

| Command | Expected |
|---|---|
| `.venv/bin/python -c "from openweld.trajectory import trapezoid_s; print(trapezoid_s(0, 0.094, 0.003, 0.25))"` | `(0.0, 31.345333333333333)` (= 94/3 + 0.012) |
| `.venv/bin/python -c "import numpy as np; from openweld.models import parol6; print(np.degrees(parol6.max_joint_speed()).round(1))"` | `[131.8  70.3  99.5 140.6 140.6 151.9]` |
| `.venv/bin/python -c "from openweld.models import parol6; print(parol6.rated_joint_torque().round(2))"` | `[ 4.16 13.    8.14  1.8   1.8   1.6 ]` |
| `.venv/bin/python -c "import numpy as np; from openweld.sim.dynamics import derate; print(derate(np.array([0, .5, 1.0])))"` | `[0.7  0.55 0.4 ]` |
| `.venv/bin/openweld plan programs/butt_joint_100mm.yaml` | `PLAN OK`; J3 `use  74.8 %` (CAD tool 0.382 kg) |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml` | `success=True`, `h_start_mm=-0.054`, `travel_time_s=31.35`, `mean_speed_mm_s=2.998` |
| `.venv/bin/python -m pytest tests/test_process_sequencer.py -k layout_is_reachable` | `1 passed` (margin > 30°, plume > 60 mm, static use < 0.85) |
| `.venv/bin/python -m pytest tests/test_spatial_kinematics.py -k gravity_torques_match_mujoco` | `1 passed` |

**Physical** (commissioning and dry run):

| Check | Expectation |
|---|---|
| Home → move 1000 times between two poses → home again | joint angles agree within the homing repeatability; no lost steps |
| Weld-speed traverse with the torch (dry run) | smooth, no visible judder at 3 mm/s |
| Touch latency measured with `openweld calibrate latency` | a stable value (repeatable to a few ms); expect tens of ms (USB + UDP + 100 Hz loop) |
| Motor case temperature J4/J5 after 10 dry-run cycles | record it; stop if it approaches 70 °C |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| Weld drifts off the joint after a while; touch heights creep | lost steps (overload, collision) | compare touch heights cycle by cycle; re-home and re-touch | reduce load or speed; check cable force; re-home |
| Judder at weld speed | low step rate with insufficient microstepping or a slack belt | belt tension; driver settings (32 µsteps) | tension the belts; keep 32 µsteps |
| Touch overshoot larger than expected | latency higher than measured; search too fast | `openweld calibrate latency`; `search_speed_mm_s` | re-measure; keep searches ≤ 2 mm/s |
| `ERROR: joint torque above the derated limit` from `plan` | fixture too far forward, tool too heavy, high cable force | the J2/J3 rows of `plan` | move the fixture into the plateau; lighten the tool; rebalance the cable |
| A joint stalls on a fast air move | speed fraction too high for a loaded joint | which joint; joint speed vs the table in §2 | lower `speed_fraction` for `move_joint(s)` |
| Wrist warm to the touch after a batch | holding current plus radiant heat | case temperature | park between batches; check the heat shield |
