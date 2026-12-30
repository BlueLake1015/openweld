# 02 — Mechanical design: a torch on a 3-D-printed arm

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

1. Read the PAROL6 drive train and turn it into a torque budget for each joint.
2. Compute the static load of a tool (gravity and cable) on every joint, by hand and with
   the project's two independent models, and explain why a stepper arm needs derating.
3. Justify the side-mounted torch with numbers: plume temperature, thermal stand-off, PETG
   limits.
4. Design an insulated, stiff tool stack: creepage, blind screws, cantilever stiffness.
5. Design a thin-sheet weld fixture: 3-2-1 location, clamping distance, backing bar.
6. Design a calibration datum: long baselines, coplanar faces made in one setup, and the
   electrode-flank offset.
7. Use a layout study as a design tool rather than guessing where the fixture goes.

Main files: `cad/README.md`, `cad/build_cad.py`, `cad/params.json`, `openweld/tool.py`,
`openweld/models/parol6.py`, `openweld/robot_model.py` (`gravity_torques`),
`openweld/sim/dynamics.py`, `openweld/sim/thermal.py`, `tools/layout_study.py`.

Prerequisites: [01 — Welding process](01-welding-process.md) (what the arc needs) and
[04 — Kinematics](04-kinematics.md) (frames, Jacobian).

---

## 1. The PAROL6 drive train

Each joint is a NEMA 17 stepper followed by a reduction. These numbers are from the PAROL
docs `03-technical-data/drives-and-ratios.md` and are coded in `openweld/models/parol6.py`.

| Joint | Motor holding torque | Reduction | Ratio | Motor × ratio (N·m) | URDF effort (N·m) |
|---|---|---|---|---|---|
| J1 | 65 N·cm | HTD3 belt 15→96 | 6.4 | 4.16 | 4.21 |
| J2 | 65 N·cm | EG planetary | 20 | 13.0 | 20.58 |
| J3 | 45 N·cm | EG planetary 20:1 + belt 38:42 | 18.095 | 8.14 | 14.44 |
| J4 | 45 N·cm | HTD3 belt 12→48 | 4 | 1.80 | 1.79 |
| J5 | 45 N·cm | HTD3 belt 12→48 | 4 | 1.80 | 1.79 |
| J6 | 16 N·cm | EG planetary | 10 | 1.60 | 1.72 |

Two observations matter for design:

- For **J2 and J3 the URDF "effort" exceeds what the motor can deliver** through its
  reduction (20.6 vs 13.0 N·m). The effort value is a model limit, not a motor capability, so
  OpenWeld checks against **min(effort, derated motor × ratio)**.
- The wrist (J4, J5, J6) has only **1.6–1.8 N·m**. Every gram on the flange and every
  millimetre of lever counts there. The PAROL6 docs say: "every millimetre past the flange
  is leverage against joints 4 and 5".

### Why derate a stepper?

PAROL6 runs open loop. The position is the count of steps commanded since homing, and there
are no encoders. A stepper asked for more torque than it has **loses steps silently**, and
from then on every pose is wrong until you home again. Its available (pull-out) torque also
falls with speed. `openweld/sim/dynamics.py` therefore allows:

```
usable = min( URDF effort ,  motor_holding × ratio × derate(v) )
derate(v) = 0.70 at standstill  →  0.40 at the Python API's joint speed limit (linear)
```

During a weld the joints barely move. The fastest joint while welding (J4) turns at about
0.03 rad/s, a few percent of its limit, so the 70 % applies. The planner also caps the
**static** use at 85 % of that limit (`process/path.py → choose_spin(max_util=0.85)`).

---

## 2. What the tool weighs and where (from the CAD)

`cad/build_cad.py` sums every part of the tool (`cad/README.md` §5.3) and writes the result
to `cad/params.json → torch_holder`:

| Quantity | Value |
|---|---|
| Tool mass carried by the J6 coupler (cable excluded, carried by the balancer) | **0.382 kg** (76 % of the 0.5 kg full-reach payload) |
| Centre of mass in the flange frame F | **(−24.2, 0.1, 35.2) mm** |
| TCP (tungsten tip) in F | (−128, 0, 47) mm: `tip_distance` 128, `axis_offset` 47 |
| Cable attach point (barrel top) | (40, 0, 47) mm |

`openweld/tool.py → TorchTool` carries the same values (defaults synced to the CAD;
`TorchTool.from_cad()` reads `params.json`).

### Worked example 1 — the tool's moment about J5, by hand

J5's axis passes through the wrist centre, 50.5 mm behind the flange face (a6 in the PAROL
docs). The COM is 24.2 mm off the J6 axis and 35.2 mm in front of the flange face, so its
lever about J5 is at most

```
r = sqrt(24.2² + (35.2 + 50.5)²) = sqrt(585.6 + 7344.5) = 89.1 mm
M = m g r = 0.382 × 9.81 × 0.0891 = 0.334 N·m   →  19 % of J5's 1.79 N·m effort
```

This is the worst case, with gravity perpendicular to that lever. In the weld pose the
tool's own share on J5 is smaller.

### Worked example 2 — every joint, in the weld pose, with the model

At the start of the weld the planner puts the arm at model joints
`[−17.3, 10.2, −16.3, 35.0, 31.3, −40.9]°`. `SerialChain.gravity_torques` sums
`−J_i(c_i)ᵀ m_i g` over every link (URDF masses and COMs), the tool, and `−Jᵀ F` for the
cable pull (3 N straight down, the design value):

| N·m | J1 | J2 | J3 | J4 | J5 | J6 |
|---|---|---|---|---|---|---|
| arm alone | 0 | −2.441 | 1.829 | −0.074 | 0.004 | 0 |
| + tool 0.382 kg | 0 | −1.087 | 0.968 | −0.099 | 0.276 | −0.015 |
| + cable 3 N down | 0 | −0.914 | 0.819 | −0.060 | 0.251 | 0.021 |
| **total static** | 0 | **−4.443** | **3.616** | −0.233 | 0.531 | 0.006 |
| static limit (70 %) | 2.912 | 9.10 | 5.70 | 1.26 | 1.26 | 1.12 |
| use | 0 % | 49 % | **63 %** | 18 % | 42 % | 0.5 % |

**J3 is the binding joint.** The arm itself is heavy when extended, and the cable costs
almost as much as the tool. That is why the balancer matters and why commissioning test C7
measures the real cable force.

### Worked example 3 — the dynamic check (`openweld plan`)

`openweld plan programs/butt_joint_100mm.yaml` runs MuJoCo inverse dynamics on the project's
own PAROL6 model along the planned weld path. The model includes the identified joint
friction (`frictionloss`) of `parol6_dynamics.xml`. The result:

```
   J2: peak  4.994 N m  limit  9.085  use  55.0 %
   J3: peak  4.262 N m  limit  5.692  use  74.8 %
   J5: peak  0.722 N m  limit  1.259  use  57.3 %
```

Compare with example 2. J3's static 3.616 N·m plus its dry friction of 0.591 N·m gives
4.207 N·m, within 0.06 N·m of the dynamic peak: at 3 mm/s, inertia hardly matters and
**friction is the "dynamic" load**. The two models (Jacobian-transpose statics and MuJoCo)
agree to 2.6 mN·m on random poses, which is checked by
`tests/test_spatial_kinematics.py::test_gravity_torques_match_mujoco`.

---

## 3. Side-mount vs coaxial: a thermal decision

A torch on the J6 axis is the obvious design, and it puts the printed wrist **straight above
the arc**. The PAROL docs (`operating-temperatures.md`) report J4 and J5 motor cases at
72–73 °C after 2 h of motion. PETG softens around 80 °C, and "a deformed forearm cannot be
straightened".

The plume model (`openweld/sim/thermal.py`, Heskestad point-source form) gives the excess
temperature on the plume axis at height z above a convective source Qc:

```
ΔT0 = 9.1 · (T∞ / (g cp² ρ²))^(1/3) · Qc^(2/3) · z^(−5/3)      ΔT(r) = ΔT0 · exp(−(r / 0.12 z)²)
```

With OW-WPS-001 the arc power is 488 W. Taking 30 % convected, Qc = 146 W:

| Design | Wrist position relative to the arc | Plume adds |
|---|---|---|
| Coaxial torch | 170 mm straight above | **+133 K** |
| Side-mount (chosen) | 126 mm above, **100 mm sideways** | **≈ 0 K** (r is about 6.6 plume half-widths) |

The geometry of the side mount comes from the torch axis being perpendicular to J6, crossing
it 47 mm from the flange face. The wrist centre is then 47 + 50.5 = **97.5 mm** from the
torch axis (`params.json → torch_holder.wrist_to_torch_axis_mm`). J6 now sets the torch's
travel angle directly, and its rotation about the electrode (the "spin") is the planner's
free variable ([04-kinematics.md](04-kinematics.md)).

Radiation is the other path. At the wrist, `radiant_flux` gives about **300 W/m²**, a third
of full sunlight, before any shield. The 1 mm aluminium shield TH-05 stands as a vertical
wall between torch and wrist, parallel to the plume so it does not deflect hot gas sideways.
On sampled lines of sight from the arc it blocks **100 %** of those reaching the printed
holder and **43 %** of those reaching the wrist housing (`cad/README.md` §5.7).

---

## 4. The tool stack: insulated and stiff

```
  torch (live, at welding potential)
  ─────────────────────────────────────
  TH-04 6061 bracket + split clamp ring      "B" screws M4, from ABOVE, blind in G10
  TH-03 G10/FR4 6 mm insulator               <- no hole goes through
  TH-02 printed adapter + TH-01 holder       "A" screws M3, from BELOW, blind in G10
  ─────────────────────────────────────
  J6 coupler (robot, earthed through the arm)
```

### Insulation: why blind screws from opposite faces

If the insulation fails, welding current can return through the robot's bearings, its PE
conductors and the USB shield ("stray welding current", IEC 60974-9). The rule is: **two
separate screw sets, each blind in the G10, entering from opposite faces**. The closest
approach is then 2.8 mm of solid G10 between the A-screw tips and the bracket. G10's
dielectric strength is about 20 kV/mm.

**Creepage** is the shortest path *along surfaces*. With no through-holes it must go along
the bottom face to an edge, up the 6 mm edge, and along the top face. The worst edge (−X,
where the shield overhangs) gives 7.0 + 6.0 + 0 = **13.0 mm**, against a 10 mm requirement.
The requirement is generous: IEC 60664-1 asks for single-digit millimetres at ≈ 113 V peak
(DC welder open-circuit voltage), and the margin covers soot and moisture. Count printed
parts as conductive. Soot makes them so.

### Stiffness: a cantilever check

The bracket is a cantilever from the G10 (Z_F = 29.6) to the clamp centre (Z_F = 47),
loaded by the 3 N cable pull at the barrel top plus the 1.96 N torch weight. The hand bound
in `cad/README.md` §5.4 treats the two 4.5 mm ring walls as open sections:

```
torsion  θ = F·41·L/(G·J) = 4.96·41·17.4/(25 940·1286) = 1.06e-4 rad
bending  θ = 6.0e-6 rad
tip      δ = (1.06e-4 + 0.06e-4) · 127 mm = 0.014 mm      (< 0.05 mm target)
```

The numerical model in `build_cad.py → beam_tip_deflection` integrates bending,
Saint-Venant torsion and shear over the real cross-section and gives **0.0035 mm** worst
case. **Aluminium is not the weak link.** The coupler's set screws on the 8 mm shaft, the
printed holder and J6's gearbox are softer, and calibration and touch sensing measure their
combined effect.

### The clamp ring: a flexure

The bore is Ø16.0 for a Ø15.9 barrel. A 1.2 mm slit and one M4 pinch screw (2 N·m) close
the 0.1 mm clearance elastically: there are no loose parts and the ring centres itself. Two
slots give ±10 mm along the torch, and `tip_distance = 128 + d`. Redo the pivot calibration
after any adjustment.

---

## 5. The fixture: locating and clamping thin sheet

### 3-2-1 location

A rigid part has 6 degrees of freedom. Three points on a plane remove three of them, two on
a line remove two, and one point removes the last. Fewer points leave the part free; more
over-constrain it, and it rocks or bends. For coupon A (`cad/README.md` §6.1):

| Datum | Feature |
|---|---|
| 3 (primary plane) | underside on the copper bar and side supports |
| 2 (secondary line) | joint edge against the **centring blade** FX-08 |
| 1 (tertiary point) | sheet end against an end-stop pin |

Coupon B is then pushed against A's edge (zero gap) and its own stop. The blade must come out
first, or it leaves a 1.5 mm gap.

### Why clamp 7.5 mm from the joint

A heated band of sheet is compressed by the cold metal around it, yields, and shrinks on
cooling. A free strip of width b then buckles if its critical stress is below the yield
stress. With one edge free (k = 0.43, E = 193 GPa, ν = 0.3, t = 1 mm):

```
σcr = k π² E / (12(1−ν²)) · (t/b)²
b = 7.5 mm → 1333 MPa  (>> 205 MPa yield of annealed 304: no buckling)
b = 25 mm  →  120 MPa  (< 205 MPa: the familiar wavy edge)
```

The required clamp line load is about 6.8 N/mm, or 340 N per M6 screw. An M6 at 2–3 N·m
gives 1.7–2.5 kN, so do not over-tighten. The bars are **crowned 0.1 mm** so that they press
in the middle, and their lip is low enough that the #6 cup (R 9.5 mm) clears it by 2.38 mm
at the seam ends with the torch tilted 10°.

### The copper backing bar

Copper (≈ 390 W/m·K against 16 W/m·K for 304) pulls heat out of the 1 mm sheet and supports
the root. The **3 × 1 mm groove** under the joint lets the root penetrate without fusing to
the bar. It is also why the Rosenthal model in [01-welding-process.md](01-welding-process.md)
over-predicts the bead width: the model has no copper in it.

---

## 6. The datum: designing for calibration

The robot does not know where the fixture is. It finds out by touching steel faces with the
tungsten ([06-calibration.md](06-calibration.md)). Four design rules come from the error
analysis:

1. **Long baselines.** The yaw error of the measured frame is about √2·σ/B. With touch noise
   σ = 0.05 mm and side faces at the two ends of the seam, B = **187 mm**, this is 0.38 mrad,
   which moves the seam ends (±47 mm) by **0.018 mm**. One small block with B = 20 mm gives
   0.17 mm. The calibration Monte Carlo agrees: see
   ../results/simulated_results.md §6.
2. **Coplanar faces made in one setup.** The two side faces are on one steel piece, FX-06,
   ground together to a common-zone flatness of **0.02 mm**. Two separate blocks would add
   their alignment error directly to the result.
3. **Faces the tungsten can reach.** The pads sit beyond the seam ends, where the arm has
   about 60° of joint margin, rather than in front of or behind the coupons. The end face
   looks **away** from the coupons (+X_W), because a face looking toward them would put the
   cup over the clamp bars.
4. **Mind the electrode flank.** A side or end touch is made 1.5 mm below the face's top
   edge. A sharpened tungsten is a cone with a 15° half-angle, and its flank reaches the
   edge before the point does. At contact the TCP is still

   ```
   vertical electrode:          1.5 · tan 15° = 0.402 mm  outside the face
   weld orientation (10° push): 0.409 mm on the side face, 0.699 mm on the +X end face
   ```

   The calibration program subtracts it, per face and orientation
   (`calibration/frames.py → electrode_flank_offset`). Uncorrected, the frame shifts by
   0.36–0.77 mm, more than the whole 0.3 mm budget. It also touches each step **1.5 mm
   below the locally measured top**, because a tilted fixture would otherwise change the
   touch depth, and therefore the offset, from one end of the baseline to the other.

---

## 7. The layout study: a design method

Where should the fixture go? `tools/layout_study.py` treats it as an optimisation. It runs
over a grid of seam positions (x 0.16–0.40 m, plate height −0.04 to 0.16 m, seam left-right
or radial), and for each one:

1. Try every torch spin in 15° steps.
2. Replay the **whole program** (approach, touches, lift, weld, retract) with
   controller-like warm-started IK, and reject spins that fail or flip branch.
3. Score by the worst joint-limit margin. Require the wrist ≥ 60 mm from the plume axis and
   static load ≤ 85 %.
4. Pick the cell whose **worst neighbour** (±20 mm) is best, so that a misplaced fixture
   still works.

Result (`cad/cell_layout.json`): seam centre **(0.320, 0, 0.120) m**, left-right, spin 90°,
45.9° worst margin. A radial seam is barely feasible (≤ 17°). The coupon top at 120 mm then
fixes the riser legs FX-02 at 94 mm.

The tolerance chain from layout to weld is: fixture placement on dowels (±0.01 mm repeat) →
3-2-1 calibration (frame) → touch at both seam ends (height) → robot repeatability (0.1 mm).
The error budget in [06-calibration.md](06-calibration.md) closes it.

---

## Hands-on exercises

1. **Paper: J5 moment.** Recompute worked example 1 for a heavier 7/8" torch: +80 g at the
   torch body's COM (−31, 0, 47) mm in F. What fraction of J5's effort is it now?
2. **Code: the static table.** Reproduce worked example 2 with `SerialChain.gravity_torques`
   (template in *Tests*, T3). Then set the cable force to 0 N and to 6 N. Which joint crosses
   85 % first?
3. **Paper: coaxial with a longer stand-off.** How far straight above the arc must the wrist
   be for the plume to add less than 5 K? Use `plume_excess_temperature` to check.
4. **CAD: another barrel.** Change `torch.barrel_d` in `cad/params_input.json` to 22.2 mm.
   The build stops and tells you the required `axis_offset` (51 mm, `cad/README.md` §11).
   Set it, rebuild, and run `pytest tests/test_cad.py`. Then **restore** the file.
5. **Bench: stiffness.** Do the optional bracket test of ../build/02-assembly.md
   checkpoint 2b and compare with 0.0035 mm. Explain the difference: set screws, printed
   parts, the dial-indicator stand.
6. **Paper: datum baseline.** For σ = 0.03 mm, what baseline gives ≤ 0.01 mm at the seam
   ends? Is it reachable in this cell?

## Tests with expected results

Run from the repository root with the project's virtual environment. Every expected value
below was obtained by running the command.

| # | Command | Expected |
|---|---|---|
| T1 | `.venv/bin/python cad/build_cad.py` | ends with `creepage 13.0 mm \| robot-torch metal distance 2.8 mm \| pivot B [0.318, -0.118, 0.12] m \| hook B [0.32, 0.0, 0.811] m` and `done` (≈ 30 s); `params.json` shows `"mass_kg": 0.3821`, `"com_flange_mm": [-24.06, 0.1, 35.18]`, `"deflection_mm": 0.003507` |
| T2 | `.venv/bin/python -m pytest tests/test_cad.py` | `17 passed` |
| T3 | snippet below | `total static [0, -4.443, 3.616, -0.233, 0.531, 0.006]` |
| T4 | `.venv/bin/openweld plan programs/butt_joint_100mm.yaml` | `J3: peak 4.262 N m limit 5.692 use 74.8 %`, `wrist thermal: plume +0.00 K`, `PLAN OK` |
| T5 | flank snippet below | `0.402 0.409 0.699` |
| T6 | `.venv/bin/python -c "from openweld.sim import thermal as T; print(round(T.plume_excess_temperature(0.3*488.25,0.17),1))"` | `132.8` |

T3 (paste into `.venv/bin/python`):

```python
import numpy as np
from openweld.models import parol6
from openweld.tool import TorchTool
from openweld.sim.scenario import load_layout, work_frame_nominal, seam_for
from openweld.process.path import evaluate_spin
from openweld.process.wps import WeldProcedure
tool = TorchTool(); ch = parol6.load(tool.T_flange_tcp); lay = load_layout()
q = evaluate_spin(ch, work_frame_nominal(lay), seam_for(0.1), WeldProcedure(), lay["torch_spin_deg"], parol6.Q_STANDBY).q_path[0]
R, p = tool.T_flange_tcp[:3, :3], tool.T_flange_tcp[:3, 3]
tau = ch.gravity_torques(q, tool.mass_kg, R.T @ (tool.com_flange_m - p), np.array([0, 0, -3.0]), R.T @ (tool.cable_attach_flange_m - p))
print("total static", tau.round(3))
```

T5:

```python
import numpy as np
from openweld.calibration.frames import electrode_flank_offset as f
from openweld.process.path import torch_rotation
R = torch_rotation(np.array([1., 0, 0]), np.array([0, 0, 1.]), 10, 0, 90)
print(round(f(np.array([0, 0, -1.]), np.array([0, 1., 0]), 0.0015)*1e3, 3), round(f(R[:, 2], np.array([0, 1., 0]), 0.0015)*1e3, 3), round(f(R[:, 2], np.array([1., 0, 0]), 0.0015)*1e3, 3))
```

These are simulated or calculated values. The physical counterparts (tool mass 382 ± 15 g,
insulation, coplanarity, cable force) are measured during assembly and commissioning and
recorded in ../results/physical_results.md.

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| `openweld plan` reports a joint over its limit | heavier torch, longer stand-off, cable force higher than 3 N | the per-joint table; `TorchTool` mass/COM | lighter torch or shorter cable loop; measure the cable force (C7); rerun `tools/layout_study.py` |
| TCP drifts over a day of running | coupler set screws slipping on the 8 mm shaft; printed holder creeping when warm | re-touch a datum point (C11); mark the coupler/shaft with paint | blue threadlocker; ASA holder at 100 % infill; re-torque after 10 h |
| Insulation test < 10 MΩ | through-screw, graphite marks or soot on the G10, a too-long A screw | inspect, clean with IPA, measure each screw set separately | replace screws with the correct length; never mark G10 with pencil |
| Wrist housing warm after welding | shield bent or missing, torch spun wrong, coaxial-like pose | J4/J5 case temperature (C10); torch spin in the plan | re-bend TH-05; use the planner's spin |
| Coupon edge wavy after the weld | clamp too far from the joint or too little force; bar not crowned | measure the free strip width; check bar crown | clamp 7–8 mm from the joint at 2–3 N·m; re-machine the crown |
| Calibration frame shifted 0.4–0.7 mm sideways | electrode-flank offset not subtracted, or a different grind angle | event log `3-2-1 fit … flank_offsets_mm` | keep `flank_correction=True`; regrind to 30°; for a different grind pass `grind_angle_deg` |
| Datum pads disagree by > 0.02 mm | pads not ground in one setup, burr, frame distorted on its dowels | dial indicator along a straight edge | regrind; deburr; check the dowel fits |
| Robot touches the boom | boom post placed inside the reach | post at 0.60 m from J1 vs tool reach 0.545 m | move the post per CL-01 |

Next: [03 — Electronics](03-electronics.md).
