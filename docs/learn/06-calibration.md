# 06 — Calibration: making an imperfect arm hit a 1 mm joint

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- explain what homing and mastering do on the PAROL6, including the J5
  homing feature of the tool holder;
- calibrate the TCP with the pivot method, and judge the result;
- measure the touch-sense stop latency with the two-speed method;
- calibrate the fixture (work-object) frame with a 3-2-1 touch program,
  including the electrode-flank correction;
- explain, with numbers, **why OpenWeld calibrates in the weld orientation**
  and **why the datum faces are far apart**;
- quantify what a kinematic model error (176.35 mm vs 177 mm forearm) does to
  a weld, and why the calibration absorbs most of it;
- build an error budget with a Monte Carlo simulation.

---

## 1. Principles: accuracy vs repeatability

- **Repeatability**: going back to the same pose gives the same position.
  PAROL6 specifies 0.1 mm.
- **Absolute accuracy**: the position the controller *thinks* the arm has
  matches the real one. A 3-D printed arm with a nominal model is typically
  off by **millimetres**: printed link lengths, assembly, homing offsets, belt
  stretch.

A weld needs the tungsten within about ±0.3 mm of the joint line (on 1 mm
sheet) and the arc length within a few tenths of a millimetre. OpenWeld gets
there without an accurate arm by following one principle:

> **Measure the things that matter, with the robot itself, as close as
> possible to where and how it welds.**

Errors that are the same during calibration and during welding cancel. Only
the *differences* reach the weld.

```
             what is calibrated            how                          what it absorbs
 homing   →  joint zeros                  limit switches + mastering   gross joint offsets
 TCP      →  tip in the flange frame      pivot in a dimple            holder/torch/tungsten geometry,
                                                                        model flange offsets (13.5 mm!)
 latency  →  touch overshoot              two-speed touch              controller + USB + UDP delays
 3-2-1    →  fixture frame in the base    touches on datum faces,      fixture placement, most kinematic
                                          in the WELD orientation      error near the seam
 seam end →  plate height at each end     touch before every weld      fixture tilt, plate flatness,
                                                                        tungsten wear, step loss in Z
```

## 2. Homing, mastering and the J5 homing feature

Homing drives each joint to its switch, then a fixed number of steps to the
after-homing pose. Robot angles are (90, −90, 180, 0, 0, 180); in model angles
that is J1 = 90° with all other joints at 0. Mastering corrects that fixed
number so a homed robot lines up with the **witness marks** (PAROL docs
`05-operation/mastering.md`): home, jog until a pin fits the marks, convert
the jogged angle to steps with the ratios of module 05, and add them to
`homed_position` in `motor_init.cpp`.

**Joint 5 homes against the tool holder**, not against the robot. Its
reference is `j5_homing_offset` in `main.cpp`: 8900 steps for the pneumatic
gripper holder and 8035 for the SSG-48. A torch holder that reproduces the
pneumatic holder's homing surface (see `cad/` and module 02) starts from 8900.
Master it again after the torch is mounted.

Mastering improves absolute accuracy by a fraction of a degree per joint. For
welding it is **optional**, because the 3-2-1 and seam-end touches absorb
these offsets (§6, §8). It is **not** optional to home after every power-up,
and after any suspected lost step.

## 3. The pivot TCP calibration

**Setup.** The tungsten tip sits in a 90° conical dimple. The dimple is in
the CAD at W (−118, 2, 0) mm, which is base (318, −118, 120) mm. Without
moving the tip, record the controller's **flange** pose in N ≥ 4 clearly
different orientations.

**Math** (`openweld/calibration/tcp.py`). For each pose i the tip is at the
same point b:

```
R_i t + p_i = b          t: tip in the flange frame (unknown, 3)
                         b: dimple in the base frame (unknown, 3)
⇒  [ R_i  −I ] [t; b] = −p_i        stack all i → 3N × 6 least squares
```

The results also report residuals per pose, RMS, max error, the condition
number of the stacked matrix, and the smallest angle between any two
orientations. `PivotResult.ok` requires RMS ≤ 0.75 mm, max ≤ 1.5 mm and
condition < 50; `PivotResult.quality` reports GOOD for RMS ≤ 0.3 mm (see the
next paragraphs for why the limit is not 0.1 mm).

**Why it is done in the controller's frame.** The flange poses come from the
controller's own kinematic model, so t is the tip **in the controller's
flange frame**. That is exactly what `set_tcp_transform` needs. The 13.5 mm
disagreement between the PAROL6 API and the v3.1 model about where the flange
is (module 04 §8) simply ends up inside t.

**Worked example (computed).** True tip t = (−128, 0, 47) mm (the CAD values
in `cad/params.json`), dimple b = (200, −120, 120) mm, six orientations:
vertical, ±20° about X, ±20° about Y, 40° about Z.

| Case | Tip error | RMS | Condition | `ok` |
|---|---|---|---|---|
| perfect poses | 0 | 1.4 × 10⁻¹⁶ m | 6.98 | yes |
| 20 µm noise on each flange position | (35.6, 14.9, −15.2) µm | 18.3 µm | 6.98 | yes |
| only ±3° tilts, 20 µm noise | (0.21, −0.53, −0.20) mm | 19.6 µm | 60.4 | **no** |

The last row is the lesson. With small tilts the residuals still look fine,
but the tip estimate is half a millimetre off. Small tilts make the system
ill-conditioned: the data cannot separate "tip further out" from "pivot point
lower". **Always check the condition number, not only the RMS.**

**Why the acceptance limit is 0.75 mm, not 0.1 mm.** In the Monte Carlo of
§9, a PAROL6 with realistic kinematic errors gives pivot RMS values with
p95 = 0.64 mm even with perfect seating: the kinematic errors change with
orientation, and a ±20° pivot exposes them. An early version of the code
required 0.1 mm and would have rejected such data (the simulation found it).
The limit is now RMS ≤ 0.75 mm, max ≤ 1.5 mm (`openweld/calibration/tcp.py`),
with RMS ≤ 0.3 mm reported as GOOD and anything between as "ACCEPTABLE
(kinematic error dominated)". This is safe because the TCP error left over is
common to calibration and weld when the 3-2-1 touches are made in the weld
orientation (§6): the Monte Carlo's across-joint error stays at p95 0.18 mm
with these pivot residuals. If the RMS is above 0.3 mm you can still (a) pivot
with smaller tilts (±10–15°) while watching the condition number, or (b)
improve mastering. Record the value and the quality in the physical results.

## 4. Touch latency (two-speed method)

The touch overshoot is v × τ (module 05 §4). Touch the same surface at two
speeds; overshoot is the only thing that changes:

```
h(v) = h0 − v τ      ⇒      τ = (h_slow − h_fast) / (v_fast − v_slow)
```

`calibration/tcp.touch_latency()` is the formula and
`calibration/procedure.measure_touch_latency()` runs it on a backend (3
repeats at 1 and 4 mm/s by default).

- Formula check: h_slow = −0.0287 mm at 1 mm/s and h_fast = −0.1148 mm at
  4 mm/s give τ = 0.0287 s.
- In the simulator (20 ms stop latency + 10 ms poll), the procedure measured
  18.67 ms and 28.67 ms at two different datum points. The poll phase makes
  each touch differ by up to 10 ms. On the real robot, use more repeats and
  record the spread.

`compensate_overshoot()` moves each contact back along the search direction
by v × τ. The 3-2-1 program applies it.

## 5. The 3-2-1 work-frame calibration

**Principle.** A rigid frame has 6 degrees of freedom. Touch **3** points on
a top face (a plane gives Z and two tilts), **2** on a side face (the
direction of X, plus Y), and **1** on an end face (X). That makes 3 + 2 + 1 =
6. It is the 3-2-1 locating rule of fixture design, used in reverse to locate
the fixture in the robot.

**Closed form** (`openweld/calibration/frames.py: calibrate_321`):

1. Fit a plane to the top points (SVD), so Z_W = its normal, pointing up.
2. Take the direction of the side-point line, projected into that plane, as
   X_W (sign from `x_hint`). Then Y_W = Z_W × X_W.
3. The origin solves one linear equation per touch, nᵢ · o = nᵢ · pᵢ − nᵢ · (R wᵢ).
   Each touched point must lie on its face, whose position wᵢ in W comes from
   the CAD.

With exactly 3 + 2 + 1 points the fit has zero residual; it cannot detect a
bad touch. Add a fourth top point as a check if you want a meaningful RMS.

**The OpenWeld datum** (`cad/params.json`, fixture → datum, W frame in mm):

```
            −X_W end block                                +X_W end block
   pivot ◎ (−118, 2)                                                  end face x=100 (normal +X)
   top ● (−97,−10)                                         top ● (85,−20)   top ● (95, 4)
   ════ side ●(−97,10) ═══════════ coupons (seam y=0) ═══════ side ● (90,10) ════
        ◄──────────────────── 187 mm side baseline ───────────────────►
   side faces: 3 mm steps, coplanar at y_W = 10 mm, normal +Y_W; touched 1.5 mm below the top
```

**Procedure** (`calibrate_work_frame`):

- all touches in the **weld torch orientation** (§6);
- the top points first; the step touches are then placed 1.5 mm below the
  **measured** top plane, not the nominal one. A 3 mm step is smaller than
  the arm's uncalibrated error, so aiming at a nominal height could miss it;
- each contact gets latency compensation;
- **electrode-flank correction.** A ground tungsten is a cone (30° included).
  Touching a vertical face 1.5 mm below its top edge, the cone's flank meets
  the edge *before* the point reaches the face plane.
  `frames.electrode_flank_offset()` computes the remaining distance:

  | Electrode | Face normal | Offset |
  |---|---|---|
  | vertical | any horizontal | 1.5 × tan 15° = **0.402 mm** |
  | weld orientation (10° push) | +Y_W (side) | **0.409 mm** |
  | weld orientation | +X_W (end face) | **0.699 mm** |
  | weld orientation | −X_W | 0.131 mm |

  The push angle tilts the cone, so the offset depends on the face. That is
  why it is computed, not tabulated.

**Worked example (simulated).** Fixture error injected:
dx = 0.6, dy = −0.8, dz = 0.7 mm, tilts 0.2° and −0.3°. Simulator with the
electrode cone modelled, CAD datum:

| Variant | Frame position error (mm) | Rotation error |
|---|---|---|
| latency + flank correction (default) | (−0.021, −0.049, −0.008) | 0.53 arcmin |
| no flank correction | (0.679, 0.360, −0.008) | 0.53 arcmin |
| flank correction, no latency compensation | (−0.058, −0.086, −0.046) | 0.53 arcmin |

Without the flank correction the frame shifts by the 0.4–0.7 mm offsets, most
of the error budget. The test `test_calibration_procedure_in_simulation`
guards the default case (< 0.05 mm, < 0.05°).

## 6. Why calibrate in the weld orientation?

The arm's kinematic errors (link lengths, joint offsets) produce a position
error that depends on the **configuration**. If the datum is touched in one
configuration and the weld runs in another, the calibration measures the
wrong error. From the Monte Carlo (§9):

| Strategy | Across-joint error p50 / p95 / max (mm) |
|---|---|
| no calibration | 1.01 / 2.35 / 4.07 |
| 3-2-1, touched in **another** torch orientation | 0.81 / **3.64** / 5.25 |
| 3-2-1 in the weld orientation, 20 mm side baseline | 0.27 / 0.60 / 0.92 |
| **3-2-1 in the weld orientation, 187 mm baseline (adopted)** | **0.10 / 0.18 / 0.25** |

Touching in another orientation is **worse than not calibrating at all** at
p95. The calibration "corrects" for an error the weld never sees. Touching in
the weld orientation keeps the arm within a few degrees of its weld
configuration, so its errors are nearly common-mode and cancel.

## 7. Why long baselines?

The yaw of the frame (rotation about Z_W) comes from two side touches. An
error δ in either touch tilts the line by about δ/b, where b is the distance
between them, and that tilt grows along the seam:

```
lateral error at the seam end ≈ (√2 · σ / b) × (seam half-length)
σ = 0.05 mm, half-length 47 mm:
   b =  20 mm  →  3.5 mrad  →  0.17 mm
   b = 187 mm  →  0.38 mrad →  0.018 mm
```

The same holds for kinematic errors that vary across the workspace. Datum
faces at **both ends** of the seam bracket the weld, so the calibration
interpolates instead of extrapolating. In the Monte Carlo, going from a 20 mm
to a long baseline cut the p95 across-joint error from 0.62 to 0.15 mm. The
two side faces must be **coplanar**; the CAD specifies how they are machined
or checked.

## 8. A kinematic model error, followed through

The PAROL6 Python API still computes with forearm a5 = 176.35 mm; the v3.1
model says 177 mm (module 04). What does a 0.65 mm link error do to the weld?
Evaluate the TCP with both values along the planned weld path:

```
TCP shift magnitude along the whole seam:   0.65 mm (constant)
shift vector at the seam start:            (0.555, −0.173, −0.290) mm   (base frame)
shift vector at the seam end:              (0.576,  0.063, −0.295) mm
change from start to end:                  (0.021,  0.237, −0.005) mm
```

The seam runs along base +Y, so the component across the joint is base X.
The **constant** 0.65 mm is absorbed completely by the 3-2-1 frame, which
moves with it. The part that *changes* along the seam is 0.021 mm across the
joint and 0.005 mm in height. The 0.24 mm change is **along** the seam, where
it only shifts the start and stop by a fraction of a millimetre. A 0.65 mm
model error becomes about 0.02 mm at the joint. This is the "local
calibration" principle in one number.

## 9. The error budget, by Monte Carlo

`openweld/calibration/error_budget.py` asks the whole question at once. Each
trial:

1. builds a **true** PAROL6 by perturbing the nominal model (`ErrorModel`):
   0.3 mm and 0.15° per joint frame, 0.05° homing error on J1–J3 and 0.1° on
   J4–J6, repeatability noise, a ±1 mm TCP error, and fixture errors of
   ±1 mm / 0.3°;
2. runs the pivot calibration with the true tip in the dimple, recording the
   **nominal** flange poses the controller would report;
3. runs the 3-2-1 touches: guarded moves commanded through the nominal model
   stop where the true tip meets the true face;
4. touches both seam ends, commands the weld line, and measures the **true**
   tip path against the **true** seam.

A zero-error trial (all σ = 0) gives < 0.001 mm, so the machinery itself adds
no error (`test_error_budget_zero_error_trial_is_exact`).

**Results** (`docs/results/simulated_results.md`; 16 trials per strategy in
the run quoted here): arc-length error p95 0.13 mm with seam-end touch versus
3.02 mm without calibration, plus the across-joint numbers in §6. These are
**simulated** numbers. They tell you the procedure is sound *if* the error
model is realistic. The physical dry run (§10) tests that assumption.

## 10. Verification touches in the dry run

Calibration is only as good as its last check. The physical dry run
(`openweld run ... --mode DRY_RUN`) repeats the full program with the sense
circuit on:

- the seam-end touch heights, cycle after cycle, show drift (step loss,
  thermal growth, a loose tungsten);
- the drag check (sense on during travel at 1.5 mm) proves the arc-length
  path is clear;
- a lateral check, with the tungsten 0.5 mm above the joint and a camera or
  your eye, shows whether the tip follows the joint line.

---

## Hands-on exercises

1. **Paper: pivot equations.** Write the 3 equations of one pivot pose with
   R = I and p = (300, 0, 200) mm, then for R = Rx(20°). Why can't one pose
   determine t?
2. **Code: conditioning.** Reproduce the table in §3. Then vary the tilt
   angle from 3° to 30° and plot the tip error against the condition number.
3. **Code: 3-2-1 by hand.** Build a known `T` (any rotation and offset),
   transform the default touch points into the base frame, add 20 µm noise,
   and call `calibrate_321`. Expect position errors of tens of µm and a
   rotation error of about 100 arcsec (one run gave (40.5, 28.2, −13.7) µm and
   104.6 arcsec).
4. **Code: flank offsets.** Call `electrode_flank_offset` for a vertical
   electrode and for the weld orientation (`torch_rotation(..., push=10,
   spin=90)[:, 2]`) against all four horizontal normals. Explain the
   asymmetry.
5. **Code: a5 error.** Copy the chain (`copy.deepcopy`), set the
   `wrist_2_joint` origin z to −0.17635, and reproduce §8.
6. **Code: Monte Carlo.** Run `tools/run_simulated_validation.py --quick`,
   then double `ErrorModel.link_pos_sigma_m` and rerun. Which strategy
   degrades most?
7. **Bench: pivot.** `openweld calibrate tcp programs/butt_joint_100mm.yaml`
   (operator-guided, 6 poses). Record the tip, RMS, condition and your seating
   method.
8. **Bench: latency and 3-2-1.** `openweld calibrate latency ...`, then
   `openweld calibrate work ...` in DRY mode. Repeat the 3-2-1 five times
   without touching the fixture and record the spread of the frame origin.

## Tests with expected results

**Simulated / computed:**

| Command | Expected |
|---|---|
| `.venv/bin/python -m pytest tests/test_calibration_misc.py` | `15 passed` at the time of writing (pivot exact and noisy, 3-2-1 exact, procedure in simulation, zero-error Monte Carlo, …) |
| `.venv/bin/python -m pytest tests/test_calibration_misc.py -k pivot` | all pivot tests pass; noisy pivot within 0.2 mm |
| `.venv/bin/python -m pytest tests/test_calibration_misc.py -k calibration_procedure_in_simulation` | `1 passed` (frame error < 0.05 mm, < 0.05°) |
| `.venv/bin/python -c "from openweld.calibration.tcp import touch_latency; print(touch_latency(-0.0000287,0.001,-0.0001148,0.004))"` | `0.0287` |
| `.venv/bin/python -c "import numpy as np; from openweld.calibration.frames import electrode_flank_offset as f; print(round(f(np.array([0,0,-1.]), np.array([0,1.,0]), 0.0015)*1000,3))"` | `0.402` |
| `.venv/bin/python tools/run_simulated_validation.py --quick` | §6 of the report lists the four strategies; the adopted one has p95 ≈ 0.15 mm across the joint |

**Physical** (recorded in `docs/results/physical_results.md`):

| Check | Acceptance / expectation |
|---|---|
| Mastering (optional) | pin fits the witness marks after homing |
| Pivot TCP | condition < 50; RMS ≤ 0.75 mm, max ≤ 1.5 mm (GOOD ≤ 0.3 mm), §3 |
| Touch latency | repeatable within a few ms over ≥ 10 repeats |
| 3-2-1, repeated 5× | frame origin spread ≤ 0.05 mm (target) |
| Seam-end touch heights over 10 dry-run cycles | no drift beyond about 0.05 mm |
| Visual lateral check, 0.5 mm above the joint | the tip stays on the joint line along the whole 94 mm |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| Pivot RMS small, but the welds miss | ill-conditioned pivot (small tilts) | `PivotResult.condition`, `min_tilt_deg` | use ≥ 20° tilts about two axes plus a spin |
| Pivot RMS large (> 0.3 mm) | tip slipping in the dimple, or kinematic errors | reseat; repeat one pose 3× | sharpen and seat the tungsten; accept per §3 and rely on the 3-2-1 |
| 3-2-1 `NO_CONTACT` on the side face | the step touch missed the step (wrong height) | the top plane fit; datum CAD values | re-touch the top; check `cad/params.json` |
| Frame off by about 0.4–0.7 mm | flank correction off, or the wrong grind angle | `flank_correction`, `grind_angle_deg` | match the real grind (30° default) |
| Frame yaw wrong, lateral error grows along the seam | side faces not coplanar, or touches too close together | dial-indicate the side faces | use both end blocks; re-machine or shim |
| Touch heights drift between cycles | lost steps, tungsten wear, thermal growth | re-home and re-touch | find the overload; regrind and reset the stick-out |
| Everything was fine, then all welds shifted | the fixture or robot moved on the base plate | dowels and bolts | re-run `openweld calibrate work` |
