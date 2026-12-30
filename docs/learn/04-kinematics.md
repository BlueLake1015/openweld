# 04 — Kinematics: from a URDF file to a torch that lands on the seam

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- describe a robot pose with homogeneous transforms and compose frames;
- turn a URDF file into a kinematic chain (`openweld/robot_model.py`);
- compute forward kinematics (FK) of the PAROL6 **by hand** and check it with code;
- derive and verify the geometric Jacobian;
- explain damped-least-squares (DLS) inverse kinematics, singularities,
  manipulability and **IK branches**, and why a warm-started IK can silently
  flip the wrist;
- convert between Euler conventions (URDF rpy vs PAROL6 API intrinsic XYZ) and
  between flange frames (model vs API);
- explain the joint-limit intersection used by OpenWeld and the robot-angle
  offsets;
- use the torch's redundant 6th DOF (spin) as a design variable.

---

## 1. Frames and homogeneous transforms

A **frame** is an origin plus three orthonormal axes. The pose of frame b
expressed in frame a is the 4×4 matrix

```
        ┌ R_ab   p_ab ┐      R_ab : 3×3 rotation (columns = b's axes in a)
T_ab =  │             │      p_ab : origin of b, in a
        └ 0 0 0    1  ┘
```

Rules used everywhere in OpenWeld (`openweld/spatial.py`, top docstring):

- `p_a = T_ab @ [p_b, 1]`: a point known in b, expressed in a.
- `T_ac = T_ab @ T_bc`: chaining. Read the indices like dominoes.
- `inv_T(T)` uses Rᵀ and −Rᵀp. It is cheaper and better conditioned than
  `np.linalg.inv`.
- Internal units are **SI** (m, rad). Millimetres and degrees appear only at
  the I/O edges (job files, the PAROL6 API, reports).

The frames of the welding cell:

```
 base (B)  ── PAROL6 base, origin on the J1 axis at the mounting surface, Z up
   │ T_B,flange(q)        computed by forward kinematics
 flange (F) ── on the J6 axis at the flange face, +Z out of the flange
   │ T_F,TCP              the tool: torch holder geometry, then pivot calibration
 TCP (T)   ── tungsten tip, +Z along the electrode towards the work
 work (W)  ── seam centre on the coupon top, X along the seam, Z up
   T_B,W                  found by 3-2-1 calibration (module 06)

 weld pose in base:  T_B,TCP(target) = T_B,W @ T_W,TCP(seam point, torch angles)
```

## 2. From URDF to a chain

A URDF lists **links** (with inertials) and **joints**. Each joint has a
parent, a child, an `origin` (xyz + rpy, the pose of the joint frame in the
parent link), an `axis`, and limits. `SerialChain.from_urdf()` walks from the
tip link back to the base and keeps the joints in order. It also collects
links hanging off the chain by fixed joints (the `attached` dict, e.g. the
55.5 g `flange_link`), so their masses count in the statics.

Forward kinematics is one multiplication per joint:

```
T = I
for each joint j:  T = T @ T_origin(j) @ Rot(axis_j, q_j)     (revolute)
                                       @ Trans(axis_j · q_j)   (prismatic)
                                       @ I                     (fixed)
```

The PAROL6 joint origins from the vendored URDF
(`third_party/parol6_description/parol6_flange.urdf`, robot_descriptions
v3.1.0), printed by the chain:

| Joint | Origin xyz (mm) | Axis (local) | Docs name |
|---|---|---|---|
| base_joint (J1) | 0, 0, 0 | +Z | — |
| shoulder_joint (J2) | 23.421, 0, 110.5 | +Z (frame rotated −90° about X) | a2 = 23.42, a1 = 110.5 |
| elbow_joint (J3) | 0, −180, 0 | +Z | a3 = 180 |
| wrist_1_joint (J4) | 43.5, 0, 0 | +Z | a4 = 43.5 |
| wrist_2_joint (J5) | 0, 0, −177 | +Z | a5 = 177 |
| wrist_3_joint (J6) | 0, 0, 0 | −Z | — |
| flange_fixed_joint | 0, 0, 50.5 | — | a6 = 50.5 (bare flange) |

Nothing in `robot_model.py` is PAROL6-specific. Point it at another arm's
URDF and you get FK, the Jacobian, IK and statics for that arm. That is the
first thing that transfers to other robots.

## 3. Worked example: FK by hand at q = 0

At q = 0 (the DH reference pose) the upper arm is vertical and the forearm
horizontal, pointing forward (+X). Add up the dimensions from the PAROL docs
(`docs/03-technical-data/kinematics.md`):

```
 z ▲            a4 = 43.5 ─┐ forearm a5 = 177    flange a6 = 50.5
   │        ┌───────────────●━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┫  ← flange, Z_F → +X
   │   a3 = │180           J3/J4                    J5/J6
   │        │
   │        ● J2
   │ a1=110.5│ a2 = 23.42
   ●────────┘
  J1 (base)                                                   x ►

 x = a2 + a5 + a6 = 23.42 + 177 + 50.5   = 250.92 mm
 y = 0
 z = a1 + a3 + a4 = 110.5 + 180 + 43.5   = 334.00 mm
 flange Z axis = +X (forward), flange X axis = +Z (up)
```

Check with code:

```bash
.venv/bin/python -c "
import numpy as np; from openweld.models import parol6
T = parol6.load().fk(np.zeros(6))
print(np.round(T[:3,3]*1000,3), T[:3,2].round(6), T[:3,0].round(6))"
# [250.921  -0.    334.   ] [ 1. -0.  0.] [-0.  0.  1.]
```

The standby keyframe of the MJCF, q = (0, −15°, −15°, 0, −40°, 0), puts the
flange at (192.52, 0, 295.41) mm with its Z axis at (0.766, 0, −0.643): the
tool points 40° below horizontal.

## 4. The Jacobian

The geometric Jacobian J(q) (6×N) maps joint velocities to TCP velocity:
`[v; ω] = J q̇`. For a revolute joint i with axis zᵢ through point oᵢ, and the
TCP at p:

```
J_v,i = zᵢ × (p − oᵢ)        J_ω,i = zᵢ
```

`SerialChain.jacobian(q, point, n_joints)` builds it this way. The
`n_joints` argument matters. For a point fixed to an intermediate link, the
joints *after* that link do not move it, so their columns must be zero. An
earlier version of the code forgot this. Its gravity torques disagreed with
MuJoCo by 13.8 N·m until the per-link Jacobian was fixed. A finite-difference
check would have caught it at once.

**Finite-difference check** (central differences, ε = 10⁻⁷ rad) at
q = standby + 0.1 rad: max |J_v − J_fd| = 2.2 × 10⁻¹⁰ m/rad.

Translational part at standby, in mm/rad (rows x, y, z; columns J1..J6):

```
[[   0.   184.9  -11.    -0.    32.5   -0. ]
 [ 192.5   -0.     0.   -32.5   -0.     0. ]
 [  -0.  -169.1  215.7    0.    38.7   -0. ]]
```

Read it physically. J1 swings the flange sideways (y) at 192.5 mm/rad, which
is its horizontal distance from the J1 axis. J6's column is zero because the
bare-flange TCP lies on the J6 axis.

## 5. Inverse kinematics: damped least squares

IK finds q for a target pose T*. OpenWeld uses an iterative
Levenberg-Marquardt / DLS solver (`SerialChain.ik`):

```
e  = [p* − p ; rotvec(R* Rᵀ)]               6-vector pose error
W  = diag(1,1,1, w,w,w), w = 0.2 m/rad      1° of orientation ≈ 3.5 mm of position
Δq = Jᵀ (J Jᵀ + λ² I)⁻¹ W e,   λ² = 10⁻⁶ + 10⁻² |W e|²     (adaptive damping)
q  ← clip(q + Δq, lower, upper)            joint limits enforced every step
```

Why damping? Near a singularity J Jᵀ becomes nearly singular and a plain
pseudo-inverse produces huge Δq. Damping trades a little accuracy for
stability. Clipping to the limits keeps every iterate legal, but it can also
**stall** the solver against a limit. That is one way IK fails (§7).

## 6. Singularities and manipulability

Yoshikawa's manipulability `w = √det(J Jᵀ)` (`SerialChain.manipulability`) is
zero at a singularity:

| Configuration | w |
|---|---|
| q = 0 (arm stretched, wrist straight) | 0.0 |
| standby | 0.00324 |
| standby with J5 = 0 (J4 and J6 aligned: **wrist singularity**) | 0.0 |
| standby with J5 = 0.05 rad | 0.00025 |
| weld start (current layout) | 0.0040; the minimum along the 94 mm weld is 0.0033 (the planner's `min_manipulability`) |

The wrist singularity is the one a welding program meets most often. When J5
passes through 0, J4 and J6 must spin quickly and in opposite directions to
keep the torch steady.

## 7. IK branches, and why a warm-started IK flips

A 6-axis arm usually has several joint solutions for one pose: elbow up or
down, shoulder front or back, wrist flipped or not. Search the weld-start pose
of OW-JOB-001 from 300 random seeds:

| Limits used | Distinct solutions found |
|---|---|
| v3.1 URDF limits | 4: (−17.3, 10.2, −16.3, 35.0, 31.3, −40.9), the flipped wrist (−17.3, 10.2, −16.3, −145.0, −31.3, 139.1), and two shoulder-back solutions with J1 = 162.7° |
| OpenWeld safe limits (§9) | 1: (−17.3, 10.2, −16.3, 35.0, 31.3, −40.9), worst margin 47.1° |

Numerical IK converges to the solution "downhill" of its seed. Controllers,
including the PAROL6 Python API, seed it from the **current** joints. Two
things follow, and both happened while building OpenWeld:

1. **A Cartesian joint move can land on the wrong branch.** Seeded from
   standby, the IK to the first datum touch converged with J4 = 140°, 5° from
   its (URDF) limit. The next straight move down would have needed J4 beyond
   the limit, so it failed. With the safe limits, IK from standby to the
   weld-start pose does not converge at all (it stops 56 mm away).
2. **A straight line can cross between branches.** `trajectory.track_linear`
   samples the line every 2 mm / 0.02 rad, warm-starts each IK from the
   previous sample, and reports a **branch flip** if any joint jumps more than
   0.25 rad.

The cure is the one industrial cells use: **plan the configuration and move
there in joint space.** The planner (`process/path.evaluate_spin`) replays the
whole seam program in motion order, warm-started exactly like a controller. It
returns `q_first`, the joint angles of the first approach. The sequencer then
calls `robot.move_joints(q_first)` (`sequencer._approach`), and every later
straight move starts on the verified branch.

## 8. Euler conventions and the PAROL6 API frames

The same rotation has different angle triples in different conventions:

| Convention | Formula | Used by |
|---|---|---|
| URDF rpy (fixed X, then Y, then Z) | R = Rz(yaw) Ry(pitch) Rx(roll) | URDF origins, `spatial.rpy_to_matrix` |
| intrinsic XYZ | R = Rx(a) Ry(b) Rz(c) | PAROL6 API poses and `set_tcp_transform`, `spatial.xyz_intrinsic_to_matrix` |

Example: the API's "after homing" orientation [90, 0, 90] has axes
x = (0, 0, 1), y = (−1, 0, 0), z = (0, −1, 0). The **same** matrix in URDF
rpy is (90°, −90°, 0°): a different triple for the same orientation.
`matrix_to_rpy` and `matrix_to_xyz_intrinsic` invert each convention.

**Flange frames.** The PAROL docs (`docs/theory/reference-frames.md`, known
issue KI-11) state that the Python API's flange frame has Y and Z flipped (its
+Z points back into the wrist). The API's bare-flange point is 37 mm from the
wrist centre, where the v3.1 model puts the flange face at 50.5 mm.
`openweld/io/parol6_backend.py` encodes this:

```
T_modelflange_apiflange = Rot_x(π) with origin 13.5 mm back along J6
tip 120 mm out of the model flange  →  (0, 0, −133.5) mm in the API flange
OpenWeld torch TCP → set_tcp_transform(−128, 0, −60.5, −180, −90, 0)   (mm, intrinsic XYZ deg)
```

Both numbers come from documentation, not measurement. Pivot calibration
(module 06) measures the TCP **in the controller's own flange frame**, so a
13.5 mm modelling disagreement cannot reach the weld. Commissioning step C4
checks the orientation convention on the real robot.

## 9. Joint limits: three sources, one intersection

In December 2026 three published limit sets disagreed. OpenWeld plans inside
their intersection (`models/parol6.safe_limits_deg()`), in model angles:

| Joint | v3.1 URDF | API (converted) | PAROL docs table | **Used** |
|---|---|---|---|---|
| J1 | −163…164 | ±123.05 | ±97.40 | **±97.40** |
| J2 | −46…82 | −55.0…86.6 | −56.15…57.30 | **−46…57.30** |
| J3 | −66…196 | −72.1…107.9 | −74.5…114.6 | **−66…107.87** |
| J4 | −150…145 | ±105.47 | ±114.59 | **±105.47** |
| J5 | −96…91 | ±90 | ±120.32 | **±90** |
| J6 | ±190 | ±180 | none | **±180** |

The API and firmware count three joints from a different zero (robot_descriptions
`docs/LIMITS_AND_POSES.md`):

```
robot angle = model angle + [0, −90, 180, 0, 0, 180] deg
standby model (0, −15, −15, 0, −40, 0)  →  robot (0, −105, 165, 0, −40, 180)
```

`model_to_robot_deg` is what `Parol6Backend.move_joints` sends to the API's
`move_j(angles)`.

## 10. Cross-check against an independent implementation

Two different files from the PAROL6 project describe the same robot: the URDF
and the MJCF. OpenWeld computes FK from the URDF with its own code. MuJoCo, a
completely separate implementation, computes it from the MJCF. Over 500
random configurations the flange positions agree to **2.86 µm** (max). The
residual comes from the MJCF's quaternions being rounded to six digits
(0.707105 instead of 0.707107). An agreement like this is the strongest
evidence you can get without hardware that the kinematic code is right.

## 11. The torch's free spin: a design variable

The torch is axisymmetric: rotating it about its own electrode axis does not
change the weld. The 6-DOF arm therefore has one **redundant** degree of
freedom for welding. `process/path.torch_rotation(..., spin_deg)` exposes it,
and `choose_spin()` picks the value that maximises the worst joint margin over
the whole program, subject to load and plume constraints. A sweep at the
chosen layout (seam centre 320 mm in front of J1, z = 120 mm):

| Spin | Result |
|---|---|
| −180 … 60 (every 30°) | infeasible: IK fails at an approach pose, or a branch problem on `search_end` (30°) |
| **90** | feasible, worst margin **45.9°**, wrist 100 mm off the plume axis, static load 0.67 |
| 120 | infeasible: `clear_start` linear move fails at s = 0.79 |
| 150 | feasible, but margin only 9.5°, wrist 78 mm off the plume |

Only two of twelve spins work, and they differ by 36° of margin. Spin is not
cosmetic.

---

## Hands-on exercises

1. **Paper: compose frames.** A datum point is at (0.08, −0.01, 0) m in W.
   W's origin is at (0.32, 0, 0.12) m in B, rotated +90° about Z. Compute the
   point in B by hand. Check with
   `openweld.sim.scenario.work_frame_nominal(load_layout()) @ [0.08,-0.01,0,1]`.
   (Expected: (0.330, 0.080, 0.120) m.)
2. **Paper: FK at standby.** Using only a1…a6 and the standby angles, find
   the flange height. Hint: the upper arm leans forward 15°, the forearm is
   tilted by J2 + J3. Compare with 295.41 mm.
3. **Code: Jacobian check.** Reproduce the finite-difference check at any
   random legal q. Then deliberately pass `n_joints=3` for the TCP and explain
   why columns 4–6 become zero.
4. **Code: find the branches.** Seed `ch.ik()` from 300 random configurations
   for the weld-start pose (`evaluate_spin(...).q_path[0]` gives it). Count the
   distinct solutions with `limits="urdf"` and `limits="safe"`. Expected: 4
   and 1.
5. **Code: a flip on purpose.** Use `trajectory.track_linear` on a straight
   line that passes close to J5 = 0 and watch the `reason` string. Then shrink
   `flip_rad` and see the detection change.
6. **Code: conventions.** Show that `xyz_intrinsic_to_matrix(*radians([90,0,90]))`
   equals `rpy_to_matrix(*radians([90,-90,0]))`.
7. **Bench (after the arm is built):** home the PAROL6, select tool `NONE`,
   read `pose()` and compare the orientation with the docs' "[90, 0, 90] after
   homing". This is commissioning step C4. Write down what you see.

## Tests with expected results

**Simulated / computed:**

| Command | Expected |
|---|---|
| `.venv/bin/python -m pytest tests/test_spatial_kinematics.py` | `11 passed` |
| `... -k fk_dimensions_at_zero_pose` | flange at (250.92, 0, 334.0) mm, Z along +X |
| `... -k fk_matches_mujoco_model` | passes with max error < 10 µm (2.86 µm measured over 500 poses) |
| `... -k jacobian_matches_finite_differences` | passes (max diff 2.2e-10 m/rad) |
| `... -k ik_roundtrip_random_reachable_poses` | ≥ 45 of 50 random poses solved from a nearby seed |
| `.venv/bin/python -c "from openweld.models import parol6; print(parol6.safe_limits_deg())"` | the "Used" column of §9 |
| `.venv/bin/python -m pytest tests/test_calibration_misc.py -k "api_pose_roundtrip or api_tool_frame"` | `2 passed` (−133.5 mm for a 120 mm tip) |

**Physical** (commissioning, recorded in `docs/results/physical_results.md`):

| Check | Expectation |
|---|---|
| After homing, `pose()` orientation with tool `NONE` | the documented [90, 0, 90] (± jog error) |
| `move_joints(standby)` | robot angles (0, −105, 165, 0, −40, 180) reported by the API |
| TRF jog +Z with the OpenWeld TCP set | the torch moves **along the electrode towards the work** |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| FK disagrees with MuJoCo by mm | wrong URDF file, or a modified chain | which file `parol6.URDF_PATH` points to | use the vendored v3.1.0 URDF |
| `IKResult.success == False` with `pos_err` of tens of mm | target outside the safe limits from this seed | try `limits="urdf"`; seed from a planned q | use planned joints (`move_joints`), or move the fixture |
| IK converges, but the joints jump between consecutive samples | branch flip | `track_linear(...).reason` | change the torch spin; avoid J5 ≈ 0 |
| The robot turns the torch the wrong way on hardware | Euler convention or API flange flip | commissioning step C4 | fix `parol6_backend.py` conversions, never the job |
| Gravity torques wildly off | Jacobian includes joints after the link | `jacobian(..., n_joints=...)` | use `gravity_torques()`, which does this |
| Planner finds no feasible spin | layout too far or too close | `tools/layout_study.py` map | move the fixture into the plateau (module 05 §6) |
