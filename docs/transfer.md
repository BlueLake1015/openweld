# What transfers to other robots

OpenWeld is split so that **only two small pieces are PAROL6-specific**:

- `openweld/models/parol6.py` (data);
- `openweld/io/parol6_backend.py` (161 lines).

Everything else runs unchanged on another arm, a gantry or a positioner once you supply a URDF (or a
G-code dialect) and a backend.

```mermaid
flowchart TB
  subgraph Robot-agnostic
    SP[spatial.py<br/>SE3, Euler conventions, Kabsch]
    RM[robot_model.py<br/>SerialChain from ANY URDF:<br/>FK, Jacobian, IK, statics]
    TR[trajectory.py<br/>trapezoid profile, IK branch tracking]
    PR[process/<br/>WPS, seams, torch orientation,<br/>spin + program planning]
    CA[calibration/<br/>pivot TCP, 3-2-1 frame,<br/>latency, error-budget MC]
    SQ[sequencer.py<br/>interlocked weld state machine]
    HAL[io/base.py<br/>RobotBackend · WeldIO · Clock]
    SIM[io/sim.py + sim/<br/>simulator, MuJoCo loads, thermal]
    GC[io/gcode.py<br/>RRF G-code export]
    WIS[firmware/weld_supervisor + electrical/<br/>Weld I/O Supervisor board]
  end
  subgraph PAROL6-specific
    MD[models/parol6.py<br/>ratios, limits, offsets, sources]
    AD[io/parol6_backend.py<br/>161 lines]
  end
  SQ --> HAL
  HAL --> AD
  HAL --> SIM
  RM --> MD
```

## 1. Module by module

| Module | What you reuse | What you change for another machine |
|---|---|---|
| `robot_model.SerialChain` | URDF parsing (revolute, prismatic, fixed; fixed-joint descendants carry mass), FK, geometric Jacobian, damped-least-squares IK with limits, manipulability, gravity, payload and external-force torques | Point `SerialChain.from_urdf(path, base, tip)` at your URDF. Override joint limits if the controller enforces different ones; PAROL6 needed the intersection of three sets (`models/parol6.safe_limits_deg`). |
| `io/base.py` HAL | The sequencer, calibration and simulator only talk to `RobotBackend`, `WeldIO` and `Clock` | Write one backend (below) |
| `trajectory.track_linear` | Detects IK branch flips along straight moves *before* the robot tries them | Nothing |
| `process/` | WPS (heat input per EN 1011-1, arc-voltage model, sanity checks), `Seam`, torch orientation (push/work angle + free spin), `program_motions`, `evaluate_spin`/`choose_spin` (joint margin, manipulability, plume offset, static torque) | Process constants per welding process (e.g. GMAW k = 0.8), and seam types beyond straight lines (arcs, circumferential) |
| `calibration/tcp.py` | Pivot TCP calibration (linear least squares, RMS, conditioning), latency from two speeds, overshoot compensation | Nothing. It needs N ≥ 4 flange poses from *your* controller. |
| `calibration/frames.py` | 3-2-1 work-frame calibration from touch points, with probe radius | Datum geometry (`DatumFace`s) of your fixture |
| `calibration/procedure.py` | Automatic 3-2-1 touch program, latency measurement, guided pivot routine, all under the sequencer's interlocks | Nothing, if your backend implements `move_joints` (optional) |
| `calibration/error_budget.py` | Monte Carlo that perturbs a URDF into a "true" robot and runs the real calibration through the nominal one | Error magnitudes in `ErrorModel` for your arm |
| `sequencer.py` | DRY_RUN / LIVE / SIM_ARC modes; preflight; touch-end-then-start; lift-arc start; arc supervision; drag check in dry runs; safe stop with process retract; backend exceptions become faults | The arc-start phase for other processes (see §3a) |
| `io/sim.py`, `sim/` | Kinematic simulator with conductive surfaces and fault injection, MuJoCo inverse dynamics with tool and cable, plume, radiation and Rosenthal models | A MuJoCo model of your robot for `sim/dynamics.py` |
| `tools/layout_study.py` | Grid search over fixture placement × torch spin, scored by worst joint margin over the *whole program*, robust to ±20 mm, with a torque cap | The grid and your robot |
| `io/gcode.py` | Seam + WPS → RepRapFirmware G-code with `G38.2` touch, lift-arc, travel between touched heights, dry-run variant | Dialect details for grblHAL, FluidNC or LinuxCNC |
| **Weld I/O Supervisor** (`firmware/`, `electrical/`) | A standalone board: force-guided K1/K2 with hardware interlock, isolated touch sense, Hall current, key switch, heartbeat watchdog, NO_ARC / ARC_LOST, ASCII USB protocol. It works with any motion system that can speak serial. | Wiring to your welder's remote socket. Optionally a hardware TRIG_REQ input (below). |

### Writing a backend (~150–200 lines)

A new `RobotBackend` implements these methods (`openweld/io/base.py`). The PAROL6 one is the worked
example.

| Method | Contract |
|---|---|
| `set_tool(T_flange_tcp)` | Tell the controller the TCP. OpenWeld tool frame: +Z out of the torch along the electrode. |
| `tcp_pose()`, `flange_pose()` | 4×4 poses in the robot base frame (m). `flange_pose` feeds pivot calibration, so it must be in the *controller's* flange frame. |
| `move_joint(T, speed_fraction)` | Air moves; the controller chooses the IK |
| `move_joints(q, speed_fraction)` *(optional, recommended)* | Joint move to planned angles, to stay on the IK branch the planner verified |
| `move_linear(T, speed)` | Straight TCP line at `speed` m/s; returns a `Motion` with non-blocking `done()` |
| `stop()` | Fastest controller stop (not a safety function) |
| `estop_ok()` | The robot's own E-stop state |

Rules learned on PAROL6 that apply to any arm:

1. Find the controller's **pose Euler convention** and **tool-frame axes** in its source. Do not assume
   them. The PAROL6 API uses intrinsic XYZ and a flange Z that points *into* the wrist.
2. Never sequence the arc through robot outputs that are not synchronised with motion. The supervisor
   owns the arc; the sequencer waits for `Motion.done()`.
3. Use non-blocking motion, and poll at about 100 Hz so heartbeats and arc supervision run during
   every move.

A new `WeldIO` is only needed if you replace the supervisor hardware. Keep its contract: trigger only
when armed, key LIVE, E-stop OK, door closed and sense off ≥ 50 ms; heartbeat ≤ 100 ms; latched faults.

### Idea: a hardware TRIG_REQ input on the supervisor

G-code controllers (Duet, FluidNC, LinuxCNC) switch the welder with an output pin, not over USB. A
future WIS firmware revision could accept a 24 V opto input TRIG_REQ that is treated exactly like
`TRIG 1` / `TRIG 0`: same interlocks and same NO_ARC/ARC_LOST supervision, with the heartbeat replaced
by "TRIG_REQ must drop within the job's maximum weld time". Until then, wire the controller's weld
output *in series* inside the K1 coil chain after the safety relay and key switch. That keeps the
hardware layer but loses the firmware supervision. This is not implemented; it is listed as an
exercise in docs/learn/08-software.md.

## 2. What does *not* transfer automatically

- **Numbers.** Joint limits, gear ratios, payload, thermal limits and identified friction are per
  robot. `models/parol6.py` shows the pattern: every constant carries its source file.
- **Process physics.** MIG and MAG start differently (no lift), and need wire-feed speed,
  contact-tip-to-work distance and different heat-input efficiency.
- **Safety integration.** Every machine's stop categories, brakes and guarding differ. Redo the risk
  assessment in docs/build/06-safety.md.

## 3. Worked mini-examples: OW-JOB-001 elsewhere

### (a) A UR-class cobot with a MIG torch

| Step | Change |
|---|---|
| Model | `SerialChain.from_urdf("<ur description>.urdf", "base_link", "tool0")`. Use the controller's limits. |
| Backend | `URBackend(RobotBackend)` over the robot's real-time interface: `move_linear` → linear move at the TCP speed, `stop` → stop command, `flange_pose` → actual tool flange pose with a zero TCP. Same ~150 lines as PAROL6. |
| Process | New WPS fields: wire feed speed, set voltage, CTWD (≈ 12–15 mm), GMAW k = 0.8. Replace the `LIFT`/`ARC_WAIT` phases: position at the CTWD, trigger, wait for arc OK, travel. There is no lift-arc. |
| Touch sensing | Wire touch-sense through K2 with the wire stick-out cut to length first, *or* the welder's built-in wire-touch feature if it has one. Same 3-2-1 and seam-end logic. |
| Layout and loads | Rerun `tools/layout_study.py` with the cobot URDF; `sim/dynamics.py` needs its MJCF. A metal wrist relaxes the plume constraint (`min_plume_offset_m`), but keep the cable-force check. |
| Unchanged | Seam definition in W, job file, calibration procedures, sequencer interlocks, supervisor board |

### (b) The arcResearch Arc One gantry

The gantry runs a Duet 3 6HC with RepRapFirmware; the welder is on `io1.out` via `M42 P1`
([config.g](https://github.com/vishnu-ramasamy/arcResearch/blob/main/arcOne/repRapFiles/config.g)).

```bash
openweld gcode programs/butt_joint_100mm.yaml --out arcone_dry.g --work-origin-mm 200,300,10   # dry run
openweld gcode programs/butt_joint_100mm.yaml --out arcone_live.g --work-origin-mm 200,300,10 --live
```

| Step | Change |
|---|---|
| Work frame | Touch three points on the fixture with `G38.2` to get `T_machine_work`; pass the origin with `--work-origin-mm`. A rotation needs a small script calling `export_rrf` directly. |
| Torch | Fixed orientation: push angle 0, or the mount angle. Gantries cannot tilt, so the exporter refuses non-horizontal seams. |
| Touch sense | Supervisor TOUCH output → a Duet probe input (`M558 K0 P8 …`). Probing replaces the guarded move. |
| Arc | The `M42 P1` output must pass through the supervisor's hardware interlocks (TRIG_REQ idea above). For MIG on the Arc One, replace the lift with a trigger at CTWD, as in (a). |
| Syntax | Verify the RRF meta-commands (`var`, `move.axes[2].userPosition`) on your firmware version. The exporter is unit-tested for structure only. |

### (c) The DIY ESP32 positioner as a rotary axis (circumferential welds)

[DIY-Welding-Positioner-ESP32-P4](https://github.com/catorendal-a11y/DIY-Welding-Positioner-ESP32-P4)
v2.4.1 (MIT) is a standalone single-axis TIG/MIG rotator controller rated 0.001–3.0 RPM. It runs open
loop with no encoder; RPM comes from calibration.

| Step | Change |
|---|---|
| Kinematics | The robot holds the torch still near 12 o'clock, slightly past top dead centre, at arc length above the touched surface. The part turns. |
| Speed | RPM = v / (π D) × 60. For a 50 mm tube at 3 mm/s: **1.15 RPM**, inside the positioner's range. Calibrate RPM against a real measurement, as its README requires. |
| Start/stop | A supervisor output (dry contact) starts rotation through the positioner's start input, e.g. its pedal input. **Verify the input semantics in its wiring docs first**; this was not checked here. Sequence: touch → trigger → lift → arc OK → start rotation → after 360° + overlap stop rotation → crater → arc off. |
| Software | New seam type "circumferential" (constant torch pose, duration = πD / v), a positioner `WeldIO`-side output, and a sequencer phase that waits for the rotation time instead of a linear move. |
| Safety | Its E-STOP is a GPIO input and "not a safety relay" (its own warning). Put its motor enable in the cell's safety chain. Keep its controller, driver and PSU in a grounded metal enclosure even with lift-arc. |
