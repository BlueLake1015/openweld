# 08 — Software integration: HAL, sequencer, supervisor, simulation, tests

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- explain the OpenWeld software architecture and why it is split the way it is;
- read the weld sequencer as a state machine and trace one weld through it;
- list every interlock, which layer enforces it (hardware, firmware, host),
  and how a fault ends in a safe state;
- speak the Weld I/O Supervisor protocol by hand;
- explain the "host-testable firmware core" pattern;
- use the simulator as a test harness, including fault injection;
- read and write job and calibration files and use the CLI;
- say what each test file proves;
- add a backend for a different robot.

---

## 1. Architecture

```
                         openweld CLI (openweld/cli.py)
           plan │ simulate │ run │ calibrate │ gcode
                ▼
   ┌──────── planner (process/path.py, trajectory.py) ────────┐
   │  seam geometry · torch orientation · spin choice ·        │
   │  program replay with warm-started IK · q_first            │
   └──────────────────────────┬───────────────────────────────┘
                              ▼
   ┌──────── WeldSequencer (sequencer.py) ────────────────────┐
   │ phases · interlocks every 10 ms · touch search · lift arc │
   │ · drag check · fault → SAFE_STOP · event log · metrics    │
   └──────┬──────────────────────┬────────────────────┬────────┘
          │ RobotBackend          │ WeldIO              │ Clock
   ┌──────┴───────┐       ┌───────┴────────┐      ┌─────┴──────┐
   │ SimRobot      │       │ SimWeldIO      │      │ SimClock   │
   │ Parol6Backend │       │ SupervisorWeldIO│      │ RealClock  │
   │ (your robot)  │       │  (USB → Pico)  │      └────────────┘
   └──────────────┘       └────────────────┘
   G-code exporter (io/gcode.py): the same seam + WPS for a Cartesian gantry
```

The split follows one rule: **the sequencer never knows which robot or which
supervisor it is talking to.** It uses three small abstract interfaces from
`openweld/io/base.py`:

| Interface | Methods | Notes |
|---|---|---|
| `RobotBackend` | `set_tool(T_flange_tcp)`, `tcp_pose()`, `flange_pose()`, `move_joint(T)`, `move_joints(q)` (optional), `move_linear(T, speed)`, `stop()`, `estop_ok()`, `close()` | All poses are 4×4 in the robot base frame, metres. Moves return a `Motion` with `done()`/`cancel()`, so the sequencer can supervise while the arm moves. |
| `WeldIO` | `status() → WeldIOStatus`, `arm()`, `disarm()`, `set_sense(on)`, `set_trigger(on)`, `heartbeat()`, `reset_faults()` | The contract in the docstring is the same set of rules the firmware enforces. |
| `Clock` | `now()`, `sleep(dt)` | `RealClock` for hardware; `SimClock` advances simulated time and runs the simulator. |

Why non-blocking motion? A weld travel lasts 31 s. During that time the
sequencer must check the arc, the E-stop, the door and the heartbeat every
10 ms. A blocking `move()` call would leave the host blind for 31 s.

## 2. The sequencer as a state machine

```mermaid
stateDiagram-v2
    [*] --> PREFLIGHT
    PREFLIGHT --> DONE: problems (fault=PREFLIGHT)
    PREFLIGHT --> ARM
    ARM --> APPROACH_END: supervisor armed
    APPROACH_END --> TOUCH_END: move_joints(q_first), linear to search_end
    TOUCH_END --> APPROACH_START: h_end measured, retract
    APPROACH_START --> TOUCH_START
    TOUCH_START --> LIFT: DRY_RUN (sense stays on)
    TOUCH_START --> TRIGGER: LIVE / SIM_ARC (sense off, 60 ms gap)
    TRIGGER --> PREFLOW
    PREFLOW --> LIFT
    LIFT --> ARC_WAIT: LIVE / SIM_ARC
    LIFT --> START_DWELL: DRY_RUN (touch must have released)
    ARC_WAIT --> START_DWELL: arc_ok
    START_DWELL --> TRAVEL
    TRAVEL --> CRATER
    CRATER --> ARC_OFF
    ARC_OFF --> POSTFLOW_HOLD
    POSTFLOW_HOLD --> RETRACT
    RETRACT --> APPROACH_END: next seam
    RETRACT --> PARK: last seam
    PARK --> DISARM
    DISARM --> DONE
    ARM --> SAFE_STOP: any WeldFault / backend exception
    TRAVEL --> SAFE_STOP: ESTOP, DOOR, ARC_LOST, DRAG, KEY, ...
    SAFE_STOP --> DONE
```

**One simulated cycle** (SIM_ARC, nominal fixture; the times come from the
event log of `WeldSequencer.run`):

```
  0.00 PREFLIGHT, ARM, APPROACH_END
  7.38 TOUCH_END            9.99  touch h = −0.050 mm
 11.89 APPROACH_START
 15.74 TOUCH_START         18.36  touch h = −0.054 mm
 18.36 TRIGGER  18.42 PREFLOW  18.92 LIFT          (supervisor: TRIG 1 at 18.42, ARC ignited 18.95)
 19.45 ARC_WAIT → arc ok 45.0 A → START_DWELL
 20.25 TRAVEL (94 mm @ 3 mm/s)
 51.60 CRATER  52.20 ARC_OFF (TRIG 0)  52.20 POSTFLOW_HOLD
 55.20 RETRACT  56.71 PARK  62.75 DISARM, DONE
```

## 3. Modes and interlocks

| Mode | Key switch | Arc | Sense during travel | Who may run it |
|---|---|---|---|---|
| `DRY_RUN` (default) | must be DRY | impossible (hardware) | **on** (drag check) | anyone trained on modules 00–08 |
| `LIVE` | must be LIVE, plus `operator_ack=True` | real | off | a qualified welding operator after the module 09 gate |
| `SIM_ARC` | simulated LIVE | simulated | off | simulator only (preflight rejects it with real I/O) |

**Who enforces what.** Three layers, each sufficient on its own for the
most important rule ("no arc unless intended"):

| Rule | Hardware | Firmware (WIS) | Host (sequencer) |
|---|---|---|---|
| No arc without E-stop chain closed | K1 coil fed only from 24V_SAFE | `ESTOP` fault | `_check()` → ESTOP |
| No arc in DRY | key contact in K1's coil chain | `ERR TRIG KEY_DRY`, `KEY` fault | preflight + `_check()` (INTERLOCK if the trigger is on in DRY_RUN) |
| Trigger and sense never together | K2 NC aux in K1's chain, K1 NC aux in K2's | `INTERLOCK` latch, break-before-make 50 ms | `set_sense(False)` + 60 ms wait before `set_trigger(True)` |
| Arc stops if the host dies | — | heartbeat > 300 ms → `HB_TIMEOUT` | `heartbeat()` every 10 ms tick |
| Arc must exist / persist | — | `NO_ARC` 3000 ms, `ARC_LOST` 200 ms | `ARC_WAIT` timeout; `_check()` ARC_LOST at the next poll |
| Door closed | optional, in the safety chain | `DOOR` | `_check()` → DOOR |
| Robot E-stop | PAROL6 NC input (software-mediated) | — | `robot.estop_ok()` in `_check()` |

**Safe stop** (`WeldSequencer._safe_stop`). Any `WeldFault`, and any other
exception from a backend (converted to fault code `BACKEND`), leads to the
same steps. Each step is attempted even if the one before it raised:

1. log the fault;
2. trigger off, sense off, robot stop;
3. for *process* faults only (`ARC_LOST`, `NO_ARC`, `DRAG`, `NO_CONTACT`,
   `SENSE_PLAUSIBILITY`), and only if both E-stop signals are healthy: lift
   the tungsten 10 mm along the electrode at 5 mm/s (out of the puddle),
   with a 10 s timeout;
4. disarm the supervisor.

If the USB link to the supervisor is dead, step 2 fails, but the
supervisor's own heartbeat watchdog opens K1 within 300 ms. That is why the
watchdog lives in the firmware and not in Python.

## 4. The Weld I/O Supervisor protocol

The full specification is in `firmware/weld_supervisor/PROTOCOL.md`. In
short: ASCII lines over USB CDC, at most 80 characters, one reply per command
(`OK <CMD> ...` or `ERR <CMD> <REASON>`), and asynchronous lines starting with
`EV `.

An illustrative session (the `t=` value and input states will differ on your bench):

```
> HELLO                     < OK HELLO openweld-wis 0.1.0 proto=1
> ARM                       < OK ARM
> SENSE 1                   < OK SENSE 1           (EV TOUCH 0 about 30 ms later: circuit proven)
> HB 17                     (no reply; heartbeat, at least every 100 ms while active)
> TRIG 1                    < ERR TRIG INTERLOCK   (sense is on: this LATCHES the INTERLOCK fault)
> STATUS                    < OK STATUS state=FAULT estop=1 key=DRY door=1 gas=1 touch=1 arc=0
                              i=0 v=0 trig=0 sense=0 fault=INTERLOCK t=12345
> RESET                     < OK RESET
```

Points that trip people up:

- `touch=0` means "circuit proven and **not** touching". Everything else reads 1.
- Any well-formed known command refreshes the heartbeat, even a refused one.
  Unknown or malformed lines do not.
- `TRIG 0` is accepted in every state; `DISARM` never clears a fault; only
  `RESET` does, and only with the trigger off and the safety chain closed.

`openweld/io/supervisor.py` (`SupervisorWeldIO`) implements `WeldIO` over
pyserial. A reader thread parses `EV` lines into a cache. `status()` sends
`STATUS` and maps the fields onto `WeldIOStatus`, for example
`current_a = i / 10`.

## 5. The host-testable firmware core

The firmware's logic lives in `src/wis_core.h/.cpp`: pure C++17, no Arduino,
no heap, **no clock of its own**.

```cpp
class Core {
  void step(uint32_t now_ms, const Inputs& in);            // evaluate inputs + timers
  bool feed(char c, uint32_t now_ms, char* resp, size_t);  // bytes in, replies out
  bool pop_event(char* out, size_t len);                   // "EV ..." lines
  const Outputs& outputs() const;                          // trigger, sense, lamps, PLC links
};
```

`weld_supervisor.ino` is only glue: read pins and ADC into `Inputs`, call
`step()`, write `Outputs` to the pins, shuttle bytes. Because time is a
**parameter**, the tests can jump to 2999 ms and 3000 ms to check a timeout
boundary exactly, and can replay 10 000 random command/input sequences while
asserting the safety invariants after every step:

- trigger and sense are never on together;
- the trigger is never on unless E-stop OK, key LIVE, door closed, armed and
  no fault.

`make -C firmware/weld_supervisor test` runs 55 tests (4 070 378 checks,
including the fuzz run), plus a smoke test that compiles the real `.ino`
against a tiny Arduino stub. `test/wis_host_sim.cpp` wraps the same core in a
stdin/stdout program, so the **Python client is tested against the real
firmware logic** through a pipe (`tests/test_supervisor_client.py`).

## 6. Simulation as a test harness

`openweld/io/sim.py` and `openweld/sim/scenario.py`:

| Piece | Role |
|---|---|
| `SimClock` | simulated time in 2 ms steps; `sleep()` advances time and calls the robot's and the supervisor's update hooks |
| `World`, `Surface` | conductive rectangles (coupons, datum patches); `tip_height()` for contact. The electrode is modelled as a cone, so flank contact at step edges is realistic |
| `SimRobot` | trapezoidal straight moves with IK tracked along the line (`track_linear`), joint moves, stop latency 20 ms, joint and TCP traces |
| `SimWeldIO` | the WIS rules (arming, break-before-make, heartbeat, latching faults, 30 ms sense settling, INTERLOCK) plus a lift-arc welder: contact during the trigger, then lift → ignition, upslope, arc blows out if too long |
| `FaultInjection(t, kind)` | `estop`, `door`, `key_dry`, `arc_lost`, `no_arc` at a chosen simulated time |
| `scenario.build(mode, FixtureError(...))` | the whole cell with a *true* fixture pose different from the nominal one |

Because the clock is simulated, a 62 s weld cycle runs in about a second, and
every run is deterministic: `test_repeatability_of_ten_simulated_dry_runs`
checks that 10 runs give identical results. Fault drills
(`openweld simulate ... --fault estop@12`) are free and repeatable, unlike
pressing a real E-stop mid-weld.

## 7. Job and calibration files

**Job** (`programs/butt_joint_100mm.yaml`), loaded by `openweld/job.py: load_job`:

```yaml
job: OW-JOB-001
calibration_file: ../calibration/cell_calibration.json
spin_deg: auto                 # the planner chooses
robot:      {backend: sim, host: 127.0.0.1, port: 5001}
supervisor: {backend: sim, port: /dev/ttyACM0}
wps:        {current_a: 45.0, arc_length_mm: 1.5, travel_speed_mm_s: 3.0, ...}
seams:
  - {name: butt_100, start_mm: [-47, 0, 0], end_mm: [47, 0, 0], normal: [0, 0, 1]}
```

Seams live in the **work frame**. A job contains no robot coordinates, so the
same job runs on any calibrated cell.

**Calibration** (`CellCalibration` JSON, written by `openweld calibrate`):
`T_flange_tcp` (4×4), `T_base_work` (4×4), `touch_latency_s`, `tcp_frame`
(`model` or `api`), `source`, `residuals`, `date`. Without a file,
`CellCalibration.nominal()` uses the CAD tool and the layout study, with
`source` "nominal ... NOT CALIBRATED". `openweld run` refuses to start on
hardware until a real calibration exists.

## 8. The CLI

| Command | What it does | Hardware? |
|---|---|---|
| `openweld plan JOB` | WPS check, spin choice, joint margins, MuJoCo joint loads, wrist thermal check → `PLAN OK` / errors | no |
| `openweld simulate JOB [--mode DRY_RUN\|SIM_ARC] [--dz --dx --dy --tilt] [--fault KIND@T] [--log F]` | full sequence on the simulated cell | no |
| `openweld run JOB --mode DRY_RUN` | real PAROL6 + WIS, dry run | yes |
| `openweld run JOB --mode LIVE --qualified-operator NAME` | live arc, after typing the job name at the prompt | yes, gated |
| `openweld calibrate tcp\|latency\|work JOB` | guided pivot; two-speed latency; 3-2-1 program | yes |
| `openweld gcode JOB --out F [--live]` | RepRapFirmware G-code for a 3-axis gantry | no |

Exit codes: 0 success, 1 plan errors, 2 run/simulation fault, 3 rejected
calibration.

## 9. What the tests prove

| File | Tests | Proves |
|---|---|---|
| `tests/test_spatial_kinematics.py` | 11 | rotation conventions round-trip; FK matches the docs' dimensions and MuJoCo (< 10 µm); the Jacobian matches finite differences; IK round-trips; gravity torques match MuJoCo (< 5 mN·m) |
| `tests/test_process_sequencer.py` | 21 | heat input; WPS checks; push angle geometry; the layout is reachable with margin; dry run, touch accuracy, simulated arc; **7 fault-injection cases end safe**; drag detection; preflight refusals; 10-run repeatability; safe stop survives a dead supervisor link (fault `BACKEND`, then the WIS watchdog's `HB_TIMEOUT` opens the trigger); key turned LIVE during a dry run → `KEY`; WPS thresholds pushed to the supervisor |
| `tests/test_calibration_misc.py` | 15 | pivot (exact, noisy, too few poses); latency formula; 3-2-1 exact; calibration procedure in simulation; zero-error Monte Carlo; thermal model; PAROL6 adapter conversions and call sequence (fake client); G-code structure; job + CLI |
| `tests/test_supervisor_client.py` | 30 | the Python client against the real C++ core (dry cycle never triggers, live cycle, break-before-make, INTERLOCK latch, heartbeat timeout, E-stop during arc, key change disarms, relay feedback) and against a fake serial port (timeouts, garbage, split lines) |
| `firmware/weld_supervisor/test/` | 55 (+ smoke) | every refusal path, timing boundaries ±1 ms, fault latch/reset, parser robustness, 10 000-sequence fuzz with safety invariants |
| `tests/test_cad.py` | 17 | generated CAD solids valid, exports present, masses and TCP consistent with `params.json` |

A test only proves what it checks. None of these tests proves the real
welder's idle resistance, the real latency, or that the arm does not lose
steps. Those are physical checks (module 09).

## 10. How to add a new robot backend

The stack was built to transfer. To run OpenWeld on another arm (say a UR or
an AR4):

1. **Model.** Get the URDF. Write `openweld/models/<robot>.py` with
   `load(tool_T)` returning `SerialChain.from_urdf(urdf, base, tip)`, the safe
   joint limits (intersect every published source, as `parol6.safe_limits_deg`
   does), drive data and named poses.
2. **Cross-check.** Compare FK with an independent implementation (MuJoCo,
   the vendor's FK, or a measured pose). Expect micrometre agreement between
   models.
3. **Adapter.** Subclass `RobotBackend` in `openweld/io/<robot>_backend.py`.
   Put all convention conversions in small pure functions (pose ↔ vendor
   format, tool frame ↔ vendor flange, model ↔ vendor joint angles), exactly
   like `parol6_backend.py`. Moves must return non-blocking `Motion` objects;
   slow moves must hold a constant tool speed.
4. **Unit-test the adapter** with a fake client that records calls with the
   vendor API's real signatures (see `FakeClient` in
   `tests/test_calibration_misc.py`).
5. **Tool and layout.** Update `TorchTool` geometry, then run
   `tools/layout_study.py` with your model to place the fixture.
6. **Simulate.** Build a `SimRobot` from your chain and run the scenario:
   dry run, SIM_ARC and the fault matrix must pass.
7. **Commission.** Check the orientation convention on hardware (TRF +Z jog
   moves along the electrode), then calibrate TCP, latency and work frame,
   and run the physical dry-run acceptance (module 09).

For a Cartesian machine, no `RobotBackend` is needed at all:
`openweld gcode` exports the same seam with probing (`G38.2`) and lift-arc
for a RepRapFirmware gantry like arcResearch's Arc One. The welder relay must
still pass through the WIS hardware interlocks.

---

## Hands-on exercises

1. **Trace a weld.** Run
   `openweld simulate programs/butt_joint_100mm.yaml --mode SIM_ARC --log /tmp/run.json`
   and draw the phase timeline from the JSON `events`. Compare with §2.
2. **Fault drills.** Inject each of `estop`, `door`, `key_dry`, `arc_lost`,
   `no_arc` with `--fault KIND@T` at three different times (during the touch,
   during the lift, during travel). Tabulate the fault code and phase. Which
   injections produce a 10 mm retract?
3. **Protocol by hand.** Build `firmware/weld_supervisor/test/wis_host_sim`
   (`make -C firmware/weld_supervisor test` builds it) and type the session of
   §4. Then make the heartbeat expire (see `PROTOCOL.md` for the `@T` time
   control) and observe `HB_TIMEOUT`.
4. **Write a test.** Add a pytest case: a SIM_ARC run with a door opening
   during PREFLOW must end with `fault == "DOOR"` and the trigger off.
5. **A null backend.** Write `LoggingRobot(RobotBackend)` that prints every
   call and completes every motion instantly. Run the sequencer with it and a
   `SimWeldIO` and read the call sequence. Which call comes first?
6. **G-code.** Export the job with and without `--live` and diff the two
   files. Explain each extra line in the live version.
7. **Bench.** Connect the real WIS with no welder. Run `HELLO`, `STATUS`,
   `DIAG` from a serial terminal. Then run
   `openweld run programs/butt_joint_100mm.yaml --mode DRY_RUN` only after
   modules 06 and 09 say you may.

## Tests with expected results

**Simulated / host:**

| Command | Expected |
|---|---|
| `.venv/bin/python -m pytest tests` | all pass (11 + 21 + 15 + 30 + 17 = 94 tests at the time of writing) |
| `make -C firmware/weld_supervisor test` | `55 tests, 4070378 checks, 0 failed checks, 0 failed tests` and `ino_smoke: 36 checks, 0 failed` |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml` | `[DRY_RUN] success=True fault=None` |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml --mode SIM_ARC --fault arc_lost@30; echo $?` | `[SIM_ARC] success=False fault=ARC_LOST`, exit code `2` |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml --fault estop@12; echo $?` | `[DRY_RUN] success=False fault=ESTOP cycle=12.1 s`, exit code `2` |
| `.venv/bin/python -m pytest tests/test_process_sequencer.py -k fault_injection` | `7 passed, 14 deselected` |

**Physical** (with the real WIS and PAROL6, no welder power; module 09):

| Check | Expectation |
|---|---|
| `HELLO` | `OK HELLO openweld-wis 0.1.0 proto=1` |
| Unplug USB while ARMED | within about 300 ms the WIS latches `HB_TIMEOUT` (red lamp) |
| Press E-stop during a dry run | the sequencer logs `ESTOP`, the robot stops, `trig=0 sense=0` |
| `TRIG 1` with the key in DRY | `ERR TRIG KEY_DRY`, and K1 does not click |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| `SupervisorTimeout` at start | wrong serial port, or the WIS not flashed | `ls /dev/ttyACM*`; `HELLO` in a terminal | fix the port in the job file; flash the firmware |
| `ERR TRIG NOT_ARMED` mid-job | key turned (it disarms), or a fault was reset | `STATUS`, `EV KEY` events | re-arm; do not touch the key during a job |
| `HB_TIMEOUT` during long moves | host loop blocked (a blocking call, GC pause, slow USB) | event log timing; CPU load | keep motions non-blocking; heartbeat every tick |
| `INTERLOCK` latched | the host asked for the trigger while sense was on, or relay feedback disagrees | `DIAG k1fb= k2fb=` | fix the host order (sense off, wait, trigger); check the relays |
| `BACKEND` fault | an exception in the robot adapter (unreachable target, comms) | `detail` in the event log | fix the target or the connection; plan with `q_first` |
| `PREFLIGHT` fault | key position wrong, WPS errors, missing operator ack, latched fault | the `preflight` events | follow the message |
| Simulation and hardware disagree on reachability | the vendor IK picks another branch | was `move_joints(q_first)` used? | implement `move_joints` in the adapter |
