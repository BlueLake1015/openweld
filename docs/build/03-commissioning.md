# 03 — Commissioning: from an assembled cell to a calibrated cell

> **Status.** This procedure has **not yet been executed on hardware** (no OpenWeld cell has been built;
> see [physical_results.md](../results/physical_results.md)). Every "expected" value below is a design
> calculation or a simulation result, and is labelled as such. Record what you *measure* in
> `docs/results/physical_results.md`; never copy an expected value into it.
>
> **Key switch in DRY and key removed for the whole of this document.** Welder mains unplugged unless a
> step says otherwise. Gas cylinder valve closed until step 8. No arc is struck during commissioning.

## How to read this document

* Test IDs **E1–E10, C1–C7, D1–D7** are rows in [physical_results.md](../results/physical_results.md).
  IDs marked **(new)** — C8, C9, C10, C11 — were added by this document; add matching rows to the record
  sheet.
* **EL-C1 … EL-C33** are the board-level tests in
  [electrical/README.md §13](../../electrical/README.md#13-commissioning-tests). (The electrical README
  numbers its own tests C1–C33; they are a different list from the record sheet's C1–C7, hence the
  `EL-` prefix here.) Copy their results into the electrical results log, and the ones that map to an E-ID
  into physical_results.md as well.
* Commands assume the repository root as working directory and the venv activated
  (`source .venv/bin/activate`), so `openweld` is on the path.

```mermaid
flowchart LR
  M[1 Mechanical &<br/>PAROL6 homing] --> S[2 Software &<br/>firmware]
  S --> A[3 Adapter vs<br/>real API C8]
  A --> O[4 Orientation<br/>C2 C3]
  O --> W[5 WIS bench<br/>EL-C1..C21]
  W --> E[6 E-stop chain<br/>E4 E5]
  E --> WD[7 Welder idle<br/>impedance E2 E3]
  WD --> T[8 Torch, gas,<br/>cable C7]
  T --> P[9 Pivot TCP C4]
  P --> PC[10 Pose check C9]
  PC --> L[11 Latency C5]
  L --> F[12 3-2-1 frame C6]
  F --> SM[13 First dry run]
  SM --> TH[14 30-min thermal C10]
  TH --> LS[15 Lost-step check C11]
  LS --> V[04-validation.md]
```

## Tools and materials

| Item | Used in |
|---|---|
| Multimeter, 500 V insulation tester, clamp or bench supply (0–30 V, ≥ 5 A) | 5, 6, 7 |
| Oscilloscope (or a timer input) | E4 |
| Serial terminal (`python -m serial.tools.miniterm /dev/ttyACM0 115200`) | 5, 6, 7 |
| Contact (or IR) thermometer | 14 |
| Spring scale 0–10 N | 8 |
| Tungsten stickout gauge (cad/), clean 1.0 mm AISI 304 coupons, the OpenWeld fixture | 8–15 |
| Hall stub (two 10 kΩ resistors, or a 10 kΩ pot) for bench work without the transducer | 5 |

---

## Step 1 — PAROL6 build check and homing (C1)

**Purpose.** Make sure the arm is mechanically sound and references its joints the same way every time.
Every later calibration rests on this.

**Preconditions.** PAROL6 assembled per the official building instructions
(Source-Robotics/PAROL6-Desktop-robot-arm @ bfa5555, `Building instructions/`); OpenWeld torch holder
fitted; robot base bolted to the cell base plate (cad/: 860 × 400 × 15 mm plate, robot holes at
x = −40/0/+40 mm, y = ±52.5 mm in the base frame).

**Actions.**

1. Check every metal-to-metal screw joint has blue threadlocker, especially the **J6 coupler set screws**
   (PAROL docs `07-maintenance/couplers.md`: J6 slipping on its shaft is the first thing to check when a
   tool's orientation drifts).
2. Check belt tension on J1, J3, J4, J5 per the PAROL manual.
3. Power up, start the PAROL6 software, **home** (`RobotClient().home(wait=True)`, or the commander).
4. **J5 homing feature.** Joint 5 references by driving the forearm limit switch against a surface of the
   tool holder. The OpenWeld torch holder reuses the official `Pneumatic_gripper_holder.STL`
   (cad/vendor/parol6/), so the homing surface — and therefore the firmware's `j5_homing_offset` — is the
   pneumatic-gripper value. Verify: after homing, jog J5 until the pin fits the witness marks (PAROL docs
   `05-operation/mastering.md`). If your holder is *not* the reused one, re-master J5 and set
   `j5_homing_offset` in `PAROL6 control board main software/src/main.cpp`.
5. Jog J5 and J6 slowly through their ranges with the torch mounted and the torch cable hung from the
   balancer.

**Expected.** Homing completes; J5 witness marks align (C1); torch, holder and cable never touch the
forearm (PAROL docs `end-effectors/custom-tools.md`: "the software's joint limits do not know the tool's
shape").

**If it fails.** Homing stalls or overshoots → limit switch/inductive sensor wiring per PAROL
`08-troubleshooting`. Witness marks off by a constant → re-master J5. Collision in the J5/J6 sweep → note
the joint angle; the planner uses the safe limits of `openweld/models/parol6.py:safe_limits_deg()`
(J4 ±105.47°, J5 ±90°, J6 ±180° in model angles); if the torch collides inside them, the holder geometry
is wrong — stop and fix it.

---

## Step 2 — Software and firmware

**Purpose.** Install the OpenWeld stack, the official PAROL6 Python API, and the Weld I/O Supervisor (WIS)
firmware; prove they pass their own tests before touching hardware.

**Actions.**

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
pytest                                   # OpenWeld suite (simulation)
make -C firmware/weld_supervisor test    # 55 firmware host tests incl. 10 000-sequence fuzz
python electrical/make_schematics.py     # regenerates electrical/schematics/*.svg

# PAROL6 Python API (GPL-3.0, separate project). Pin the commit OpenWeld was written against:
pip install "git+https://github.com/PCrnjak/PAROL6-python-API@6f17f41"
parol6-server --log-level=INFO           # in its own terminal; the API speaks UDP on port 5001
```

Flash the WIS (firmware/weld_supervisor/PROTOCOL.md §2): Arduino IDE 2.x, board package
"Raspberry Pi Pico/RP2040" (Earle F. Philhower III), board *Raspberry Pi Pico*, open
`weld_supervisor.ino`, upload.

**Expected.** All tests pass. A serial terminal on the WIS port answers `HELLO` with
`OK HELLO openweld-wis 0.1.0 proto=1`.

**If it fails.** API install fails → check Python ≥ 3.11 and the API README's supported platforms.
`parol6-server` cannot open the robot → USB serial permissions (`dialout` group on Linux).
A bare Pico shows `EV FAULT INTERLOCK` ~50 ms after boot → expected without relays (PROTOCOL.md §2);
jumper GP7/GP8 to GND or `CFG relay_fb 0` + `RESET` for bench work only.

---

## Step 3 — Adapter against the real PAROL6 API (C8, new)

**Purpose.** `openweld/io/parol6_backend.py` was written against the API source and tested only against
a **fake client** (`tests/test_calibration_misc.py::FakeClient`). This step runs the same call sequence
against the real API, in its simulator mode (no motion), to confirm the facts the adapter relies on:
`select_tool("NONE")` + `set_tcp_transform(x,y,z,roll,pitch,yaw)` (mm, intrinsic XYZ degrees), `pose()`
in mm/deg, `move_l`/`move_p` with `duration` and `wait=False`, `wait_command(index, timeout)`.

**Preconditions.** `parol6-server` running (step 2).

**Actions.**

```python
import numpy as np
from parol6 import RobotClient
from openweld.io.parol6_backend import Parol6Backend, api_tcp_transform_args, model_tool_to_api_tool
from openweld.tool import TorchTool

c = RobotClient(host="127.0.0.1", port=5001)
c.simulator(True)                       # API simulator: no motor moves
assert c.is_simulator()
c.home(wait=True)
b = Parol6Backend(client=c)             # tcp_in_api_flange=False: nominal model-frame TCP
b.set_tool(TorchTool().T_flange_tcp)
print("sent  :", np.round(api_tcp_transform_args(model_tool_to_api_tool(TorchTool().T_flange_tcp)), 3))
print("echoed:", np.round(c.tcp_transform(), 3))
T0 = b.tcp_pose()
T1 = T0.copy(); T1[:3, 3] += [0.0, 0.010, 0.0]          # 10 mm along base Y
m = b.move_linear(T1, 0.003)                             # weld speed -> move_p, duration 3.33 s
while not m.done():
    pass
print("moved :", np.round((b.tcp_pose()[:3, 3] - T0[:3, 3]) * 1000, 3), "mm")
```

**Expected.** `echoed` equals `sent` (to rounding; with the nominal torch the arguments are
x = −128.0, y = 0.0, z = −60.5 mm, roll/pitch/yaw = −180, −90, 0° — the tip 128 mm along −X of the flange
and 47 + 13.5 mm along the API's flange −Z, because the API's flange Z points back into the wrist).
An equivalent Euler triple (e.g. 180 instead of −180) is fine if the API re-normalises it. `moved` ≈ [0, 10, 0] mm; the move takes ≈ 3.3 s.
Record C8 = pass/fail plus the printed numbers.

**If it fails.** A `TypeError`/`AttributeError` means the API changed after 6f17f41: compare its
`parol6/client/sync_client.py` signatures with the adapter and update the adapter (and FakeClient)
before going on. `echoed` differs by a sign/rotation → the API's Euler convention differs from
intrinsic XYZ; fix `api_tcp_transform_args`. `moved` not along +Y → the WRF axes differ from the model
base frame; stop and investigate (C2).

---

## Step 4 — API orientation checks (C2, C3)

**Purpose.** Confirm the frame conventions the adapter assumes on the **real** robot: the API flange
frame has Y and Z flipped relative to the model and its Z points back into the wrist (PAROL docs known
issue KI-11), and poses use intrinsic XYZ angles.

**C2 — after homing, tool NONE.**

```python
c.simulator(False); c.home(wait=True); c.select_tool("NONE"); print(c.pose("WRF"))
```

Expected (computed with the model, `openweld/io/parol6_backend.py` conventions): after homing the robot
stands at robot angles [90, −90, 180, 0, 0, 180] = model angles [90, 0, 0, 0, 0, 0], and the API flange
point is

| | x | y | z | Rx | Ry | Rz |
|---|---|---|---|---|---|---|
| Expected (model v3.1 + 13.5 mm API flange offset) | 0 | 237.4 | 334.0 | 90 | 0 | 90 |

The angles 90, 0, 90 are also what the PAROL docs state for "after homing". The API's own model uses
a5 = 176.35 mm instead of 177 mm, so y may read ≈ 236.8; accept ±1.5 mm and ±0.5°. A larger position
offset that is the same everywhere means the API's world frame origin differs from the model base frame —
record it; calibration (C6) absorbs it, but the pose check C9 must then still pass.

**C3 — TRF jog with the OpenWeld tool set.** Set the OpenWeld TCP (`b.set_tool(TorchTool().T_flange_tcp)`
from step 3, simulator off), put a coupon under the torch with ≥ 30 mm clearance, and jog **+5 mm along
the tool Z in TRF** (`c.jog_l` in TRF, or the commander's TRF jog if it uses the API tool).

Expected: the torch moves **towards the plate** along the electrode. With tool NONE the same jog would move
into the wrist (KI-11); with the OpenWeld TCP transform the API tool frame is the OpenWeld tool frame
(+Z out of the torch along the electrode).

**If it fails.** Torch moves away from the plate → the rotation part of `set_tcp_transform` is not
being applied as assumed; do **not** continue to C4 — fix `model_tool_to_api_tool`.

---

## Step 5 — WIS bench tests (EL-C1 … EL-C21; E1, E6–E10)

**Purpose.** Prove the Weld I/O Supervisor and its relays before they are connected to a welder.

**Preconditions.** WIS in its enclosure, wired per `electrical/pinout.md`; welder **not** connected to K1;
Hall stub fitted (electrical/README.md §13) if the transducer is not yet installed.

Run groups A and B of electrical/README.md §13 in order. The ones that are also record-sheet rows:

| Record ID | Electrical test | Command / action | Expected (design) |
|---|---|---|---|
| E1 | EL-C2 | insulation tester 500 V DC, tungsten ↔ robot flange | > 10 MΩ (expect > 100 MΩ; same limit in electrical README EL-C2, cad/README.md and the record sheet) |
| E6 | EL-C12 | key DRY: `ARM`, `TRIG 1` | `OK ARM`, `ERR TRIG KEY_DRY`; K1 silent; amber lamp |
| E7 | EL-C16 | `ARM`, then send nothing | `EV FAULT HB_TIMEOUT` after 300 ms (301 ms boundary in the firmware tests) |
| E8 | EL-C14 + forced sequence | key DRY: `ARM`, `SENSE 1`, `TRIG 1` | `ERR TRIG INTERLOCK` and `EV FAULT INTERLOCK` (a request for both relays latches the fault — PROTOCOL.md §5); measure K1 coil A1 = 0 V while K2 is on |
| E9 | (protocol) | `ARM`, open the door switch | `EV FAULT DOOR`, K1/K2 off |
| E10 | EL-C18 | Hall: zero reading at idle, then bench supply 5.0 A through 10 turns (= 50 A-turns) | idle `i` = 0 ± 5 (±0.5 A); 50 A-turns → `i=500 ± 20` |

Also run EL-C5…EL-C11, EL-C13, EL-C15, EL-C19, EL-C20 and log them in the electrical results log.

Typical terminal session (key DRY):

```
HELLO            -> OK HELLO openweld-wis 0.1.0 proto=1
STATUS           -> OK STATUS state=IDLE estop=1 key=DRY door=1 gas=… touch=1 arc=0 i=0 v=0 trig=0 sense=0 fault=NONE t=…
ARM              -> OK ARM
TRIG 1           -> ERR TRIG KEY_DRY
SENSE 1          -> OK SENSE 1        (then, sense leads open: touch stays 1 -> this is the "not proven" state)
SENSE 0          -> OK SENSE 0
DISARM           -> OK DISARM
```

**If it fails.** Use the troubleshooting table in electrical/README.md §14 (first rows: INTERLOCK after
boot, `ERR ARM ESTOP` with E-stop released, `ERR … I_SENSOR`).

---

## Step 6 — E-stop chain tests (E4, E5; EL-C9, EL-C10, EL-C17, EL-C21)

**Purpose.** The E-stop must (a) cut the arc in hardware through 24V_SAFE and (b) stop the robot through
the PAROL6 E-stop input. Note what it does **not** do: it does not cut robot motor power (PAROL6 has no
brakes and would fall), so the robot stop is **software-mediated** (06-safety.md).

| Record ID | Test | How | Expected (design) |
|---|---|---|---|
| — | EL-C9 | press E-stop; measure 24V_SAFE; `STATUS` | 0 V; `estop=0`; red lamp. Released + RESET: 24 V, `estop=1` |
| — | EL-C10 | disconnect **one** E-stop channel wire, try RESET | safety relay refuses to reset |
| E4 | EL-C17 | key LIVE, welder still disconnected: `ARM`, `TRIG 1`, press E-stop; scope on the K1 feedback opto or the trigger contacts | K1 opens ≤ 50 ms after the press (electrical README budget: relay module ≤ 20–30 ms + K1 release 5–10 ms with the Zener suppressor). **Note:** the record sheet lists "< 30 ms"; the design budget is ≤ 50 ms — use 50 ms as the acceptance limit and record the measured value |
| E5 | EL-C21 | robot moving slowly (jog), press E-stop | the PAROL6 software stops the arm; the arm **holds** its position (does not fall) |

After E4, put the key back to DRY and remove it.

**If it fails.** Robot does not stop → safety relay contact 23-24 not in series with the PAROL6 E-STOP
input, or the PAROL6 PC software not running (the stop is done by the PC). Never "fix" a failing E-stop
test in software.

---

## Step 7 — Welder connection and idle impedance (E2, E3; EL-C22 … EL-C27)

**Purpose.** The touch-sense circuit works only if the welder's output, with the trigger open, looks like a
high resistance **Rw** with the correct polarity (electrical/README.md §6).

**Preconditions.** Welder in **TIG lift-arc, 2T, DCEN, remote trigger**, HF **off**, downslope 0, mains
plugged in and switched ON, trigger open, gas still closed. K1 wired to the welder's remote trigger socket;
sense leads S+ → **WORK** (welder +), S− → **TORCH** (welder −).

| Record ID | Test | How | Expected (design) |
|---|---|---|---|
| — | EL-C22 | welder ON, trigger open: DMM torch ↔ work | < 1 V (if full OCV is present the welder is in stick mode: **stop**) |
| E3 | §6 step 2 | bench, before connecting to the welder (Rw = ∞): ammeter in series with the opto LED, or V(R2)/1.5 kΩ | 4.32 mA nominal; design range 3.77–5.00 mA (worst-case supply/forward-voltage spread). The record sheet lists 3.8–4.5 mA; accept 3.77–5.00 mA |
| E2 | EL-C23 | `ARM`, `SENSE 1`, torch in free air: DMM across X6 (S+/S−) | ≥ 5.9 V ⇔ Rw ≥ 2 kΩ (7.0–8.0 V ideal); `EV TOUCH 0` within 40 ms. Compute Rw = V / ((Vs − V)/R1' − (V − V_F)/R2) |
| — | EL-C24 | jog the tungsten onto a clean spot of a coupon | `EV TOUCH 1`; V(S+,S−) < 0.3 V; PAROL6 IN1 = 1 |
| — | EL-C25 | unplug S+ at the work clamp, `SENSE 1` | touch never clears (stays 1) — this is what step 12 relies on |
| — | EL-C26 | swap S+/S− temporarily | ≈ 0.5–1 V, touch never clears. **Swap back.** |
| — | EL-C27 | 20 touch-offs on the same spot (step 11 does this) | spread ≤ ±0.05 mm |

**If it fails.** < 1 V → reversed polarity. 1–5.9 V → low Rw (welder bleeder); the design still detects
down to Rw ≈ 0.41 kΩ worst case but with too little margin — talk to the welder manufacturer or choose
another welder. Touch on rusty/painted spots unreliable → contact resistance must stay < 43 Ω: touch on
the ground datum pads.

---

## Step 8 — Torch, tungsten, gas and cable (C7)

**Purpose.** Make the TCP repeatable and the load on the wrist what the plan assumed.

1. Grind the tungsten (EWLa-2, 1.6 mm, 30° included, 0.2 mm flat — OW-WPS-001) and set the stickout with
   the **stickout gauge** (4.0 mm). Every tungsten change from now on: gauge, then re-run C4 if the TCP
   check point (step 12, 4th point) moves by more than 0.1 mm.
2. Hang the torch cable from the spring balancer on the cable boom (cad/: hook at ≈ (0.32, 0, 0.81) m in
   the base frame). Adjust the balancer so the torch hangs neutral.
3. **C7 — cable force.** Hook the spring scale to the torch body at the cable entry and read the force the
   cable exerts in the weld pose (robot at the planned start, step 13 or `openweld plan`).
   **Expected: ≤ 3 N** — the planning assumption in `openweld/tool.py` (`cable_force_n = 3.0`) behind the
   joint-load result J3 76 % of its derated limit (simulated_results.md §2). More than 3 N → re-balance;
   do not raise the number in software without re-running `openweld plan`.
4. Open the gas cylinder, set 8 l/min, leak-check every joint with leak-detection fluid, close the valve
   again until live welding. (The welder's internal valve opens only with the trigger, which is impossible
   while the key is DRY.)

---

## Step 9 — Pivot TCP calibration (C4)

**Purpose.** Measure where the tungsten tip really is, in the **controller's own flange frame**
(`openweld/calibration/tcp.py`). This makes the 13.5 mm disagreement between the API's flange point and the
model's (and any holder build error) irrelevant.

**Preconditions.** Pivot block in place (cad/: dimple at W = (−118, 2, 0) mm ≈ base (0.318, −0.118, 0.120) m);
tungsten freshly gauged.

**Action.**

```bash
openweld calibrate tcp programs/butt_joint_100mm.yaml -n 6
```

The program asks you to jog the tip into the dimple in six orientations (vertical, ±20° towards/away from
the robot, ±20° left/right, vertical spun ~40°) and press Enter each time; it records `flange_pose()` and
solves `R_i t + p_i = b` by least squares.

**Expected / acceptance** (`PivotResult.ok`): RMS ≤ 0.75 mm, worst pose ≤ 1.5 mm, condition number < 50; RMS ≤ 0.3 mm is reported as GOOD. Larger residuals on a printed arm come from its kinematic errors, not from seating (docs/learn/06-calibration.md §3).
The printed tip position is in the API flange frame and should be close to the nominal
x ≈ −128, y ≈ 0, z ≈ −60.5 mm (step 3) — a difference of a few mm is normal (holder build tolerance);
more than ~5 mm means a wrong holder or a slipped J6 coupler.
Simulated reference: in the calibration Monte Carlo the pivot RMS p95 is 0.64 mm because the *simulated*
arm has deliberately large kinematic errors (simulated_results.md §6); a real arm that gives > 0.10 mm
RMS should be re-homed and re-tried before suspecting the model.

**If it fails** (`REJECTED`): reseat the tip in the dimple more carefully, use more clearly different
orientations (the program prints the condition number), check the J6 coupler set screws.

---

## Step 10 — Planned-versus-reported pose check (C9, new)

**Purpose.** Catch frame mistakes between the OpenWeld planner (model frames) and the PAROL6 API (its own
frames) **before** the robot moves near the fixture under Cartesian control. The planner sends the first
approach of every seam as joint angles (`move_joints`, robot angle = model angle + [0, −90, 180, 0, 0, 180]°);
everything after that is Cartesian. Both must describe the same physical torch pose.

**Action.**

```python
import numpy as np
from openweld.cli import _hardware, _job_from_spec
from openweld.job import load_job, load_calibration
from openweld.models import parol6
from openweld.sequencer import Mode
from openweld.spatial import inv_T, rotation_angle

spec = load_job("programs/butt_joint_100mm.yaml"); cal = load_calibration(spec)
robot, io, clock = _hardware(spec, cal, Mode.DRY_RUN)
chain = parol6.load(cal.T_flange_tcp)
job = _job_from_spec(spec, cal, chain)
robot.set_tool(cal.T_flange_tcp)
m = robot.move_joints(job.q_first[0], 0.2)          # planned approach: 30 mm above the seam end
while not m.done(): pass
E = inv_T(chain.fk(job.q_first[0])) @ robot.tcp_pose()
print(f"position diff {np.linalg.norm(E[:3, 3])*1000:.2f} mm, orientation diff {np.degrees(rotation_angle(E[:3, :3])):.2f} deg")
robot.close(); io.close()
```

**Expected.** Position difference ≤ 1.5 mm (the API's a5 = 176.35 mm vs the model's 177 mm and the
world-frame question of C2 are the only expected contributions), orientation difference ≤ 1°.

**If it fails.** A difference of ≈ 180° in orientation, or ≈ 13.5 mm in position, is a frame-convention
error between `tcp_frame = "api"` calibration data and the model-frame planner — **stop**, do not run any
Cartesian program, and see *Known issues* at the end of this document.

---

## Step 11 — Touch latency (C5)

**Purpose.** A touch search stops a little late: overshoot = speed × latency. The latency is measured by
touching the same datum pad at two speeds (`openweld/calibration/procedure.py:measure_touch_latency`,
1 and 4 mm/s, 3 repeats each) and is then compensated in the 3-2-1 calibration.

```bash
openweld calibrate latency programs/butt_joint_100mm.yaml
```

**Expected.** 10–60 ms. Simulated reference: 28.7 ms for the simulated controller (20 ms stop latency +
10 ms poll; simulated_results.md §3 shows the resulting −0.05 mm overshoot at 2 mm/s). The value is
stored in `calibration/cell_calibration.json` (`touch_latency_s`).

**If it fails.** `SENSE_PLAUSIBILITY` → the sense circuit never proved itself (step 7, EL-C25).
`NO_CONTACT` → the datum is further than the 12 mm search: check C6's nominal fixture placement (dowels)
and C9. Negative or > 100 ms latency → noisy touches; clean the pad and the tungsten, repeat.

---

## Step 12 — 3-2-1 work-frame calibration with a 4th check point (C6)

**Purpose.** Measure where the fixture is, in the robot's own coordinates, by touching the ground steel
datum pads in the **weld torch orientation** (3 points on the tops, 2 on the coplanar step faces of both
pads — a ≈ 190 mm baseline — and 1 on the end face). Why the weld orientation and the long baseline:
simulated_results.md §6 (across-joint error p95 0.15 mm, versus 4.36 mm when touching in another
orientation and 0.62 mm with a 20 mm baseline).

```bash
cp calibration/cell_calibration.json calibration/cell_calibration.after_C5.json   # keep the history
openweld calibrate work programs/butt_joint_100mm.yaml
```

The datum geometry comes from `cad/params.json` (`fixture.datum`): top touches at W = (85, −20, 0),
(95, 4, 0), (−97, −10, 0) mm, side touches at (90, 10, −1.5) and (−97, 10, −1.5) mm, end touch at
(100, −8, −1.5) mm. The step touches are made 1.5 mm below the **measured** top (the program adapts after
the three top touches).

**4th check point.** With exactly 3 + 2 + 1 touches the fit is exact, so its residual is always 0 and proves
nothing. Touch one more top point that was **not** used and check that it lies on the calibrated top plane:

```python
import numpy as np
from openweld.calibration.procedure import _guarded          # internal helper, supervised guarded move
from openweld.cli import _hardware, _job_from_spec
from openweld.job import load_job, load_calibration
from openweld.models import parol6
from openweld.process.path import torch_rotation
from openweld.sequencer import Mode, WeldSequencer
from openweld.spatial import inv_T, make_T

spec = load_job("programs/butt_joint_100mm.yaml"); cal = load_calibration(spec)
robot, io, clock = _hardware(spec, cal, Mode.DRY_RUN)
seq = WeldSequencer(robot, io, clock, Mode.DRY_RUN); seq._t0 = clock.now()
robot.set_tool(cal.T_flange_tcp); assert io.arm()
job = _job_from_spec(spec, cal, parol6.load(cal.T_flange_tcp))
Tbw = cal.T_base_work
R = Tbw[:3, :3] @ torch_rotation(spec.seams[0].direction, spec.seams[0].normal, spec.wps.push_angle_deg, 0.0, job.spin_deg)
p4 = np.array([0.090, -0.008, 0.0])          # +X pad top, >= 10 mm from the three calibration touches
above = make_T(R, (Tbw @ np.append(p4 + [0, 0, 0.020], 1))[:3])
start = make_T(R, (Tbw @ np.append(p4 + [0, 0, 0.006], 1))[:3])
q = parol6.load(cal.T_flange_tcp).ik(above, job.q_first[0]).q
seq._run_motion(robot.move_joints(q, 0.3)); seq._run_motion(robot.move_linear(start, 0.02))
p = _guarded(seq, start, -Tbw[:3, 2], 0.016, 0.002) + Tbw[:3, 2] * 0.002 * cal.touch_latency_s
print(f"4th point height in W: {(inv_T(Tbw) @ np.append(p, 1))[2]*1000:+.3f} mm")
seq._run_motion(robot.move_linear(above, 0.02)); io.disarm(); robot.close(); io.close()
```

**Expected / acceptance (C6).** |4th-point height| ≤ 0.10 mm. Simulated reference: the same script run
against the simulator after a 3-2-1 calibration of a fixture displaced by 0.3/0.5 mm and tilted 0.2° gave
**+0.005 mm**, with a frame error ≤ 0.012 mm (simulation only).

**If it fails.** > 0.10 mm → a pad has a burr, scale or spatter (clean and re-grind), the tungsten flat is
too large, or the robot lost steps between touches (re-home, repeat). A consistent offset on the step
faces only → the electrode flank touches the step edge before the point does (a conical electrode); the
current code has an option for this (`calibrate_321(..., face_offsets=...)`,
`frames.electrode_flank_offset`), compare with the nominal 1.5 mm × tan 15° ≈ 0.40 mm for a vertical 30°
electrode.

---

## Step 13 — First dry run (smoke test)

```bash
openweld plan programs/butt_joint_100mm.yaml           # must print PLAN OK
openweld run  programs/butt_joint_100mm.yaml --mode DRY_RUN --log runs/first_dry.json
```

**Expected.** `PLAN OK` (simulated: worst joint margin 45.9°, J3 at 75 % of its derated torque); the run
reports `success=True`, cycle ≈ 60–63 s (simulated 60.5–62.9 s), `h_start_mm` and `h_end_mm` within a
few tenths of a mm of 0 (after C6 the fixture is where the program expects it). Watch the whole cycle
from outside the reach envelope with a hand on the E-stop.

**If it fails.** Use the fault code: `DRAG` (tungsten touched during travel — see D4 in
04-validation.md), `NO_CONTACT`, `SENSE_PLAUSIBILITY`, `BACKEND` (an adapter/API exception — read the log's
`detail`).

---

## Step 14 — 30-minute thermal check of the wrist (C10, new)

**Purpose.** The PAROL6 docs measured the J4/J5 motor cases at 72–73 °C after 2 h of continuous motion,
within 7–8 °C of PETG's ≈ 80 °C softening point. The torch adds load on the wrist; welding later adds
radiant heat (300 W/m² at the wrist before the heat shield, simulated_results.md §2).

**Action.** Cycle the dry run for 30 minutes (≈ 30 cycles):

```bash
mkdir -p runs; for i in $(seq 1 30); do openweld run programs/butt_joint_100mm.yaml --mode DRY_RUN --log runs/thermal_$i.json || break; done
```

Measure the J4 and J5 motor cases and the forearm plastic next to them with the contact thermometer at
0, 10, 20 and 30 min.

**Acceptance.** Motor cases ≤ 70 °C after 30 min (≥ 10 °C below PETG softening; the docs' 2-hour value
was 72–73 °C), no visible deformation. Above that: reduce the wrist currents
(`MOTOR4/5_MAX_CURRENT` in the PAROL6 firmware `constants.h`), add rest time between cycles, and re-check.
Record the temperature curve with C10.

---

## Step 15 — Lost-step check by datum re-touch (C11, new; also D6)

**Purpose.** PAROL6 runs open loop: an overloaded stepper loses steps **silently** (PAROL docs
`03-technical-data/drives-and-ratios.md`). Re-touching the datum after many cycles shows whether the arm
still is where it believes.

```bash
cp calibration/cell_calibration.json calibration/cell_calibration.before_retouch.json
openweld calibrate work programs/butt_joint_100mm.yaml
python - <<'EOF'
import numpy as np
from openweld.job import CellCalibration
from openweld.spatial import inv_T, rotation_angle
a = CellCalibration.from_json(open("calibration/cell_calibration.before_retouch.json").read())
b = CellCalibration.from_json(open("calibration/cell_calibration.json").read())
E = inv_T(a.T_base_work) @ b.T_base_work
print(f"frame moved {np.linalg.norm(E[:3, 3])*1000:.3f} mm, rotated {np.degrees(rotation_angle(E[:3, :3]))*60:.2f} arcmin")
EOF
```

**Acceptance.** ≤ 0.10 mm (record as C11 after the 30-minute run, and as D6 after the 10-cycle repeat
task). More → re-home and repeat once; if it is still out, find the overloaded joint (speeds, cable force
C7, belt tension) before continuing. Keep the *before* file if the check fails so the drift can be
analysed.

---

## Known issues found while writing this procedure (2026-12-20)

These were found by reading the code; they are reported to the maintainers. Step 10 (C9) is designed to
catch both on the robot. Remove this box once fixed.

1. `openweld calibrate tcp` stores the pivot-measured tip position (API flange frame) together with the
   **model**-frame nominal tool orientation (`TorchTool().with_calibrated_tip`) and labels the result
   `tcp_frame: "api"`. The API flange frame is the model frame rotated 180° about X, so the stored tool
   orientation is spun 180° about the electrode. The electrode direction and tip position stay correct,
   but the arm configuration the controller chooses no longer matches the plan.
2. After a TCP calibration (`tcp_frame == "api"`), `openweld run`/`calibrate` plan with
   `parol6.load(cal.T_flange_tcp)`, i.e. they treat the API-frame TCP as a model-frame TCP (13.5 mm and
   180° about X apart). The planned `q_first` approach joints are then computed for the wrong tool.

Until fixed: if C9 fails, stop. Do not work around it by editing the calibration file by hand.
