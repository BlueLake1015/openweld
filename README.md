# OpenWeld

**Arc One · Recorded joint review** · [Results dashboard](docs/results/evidence/review.html) · [Image review, streaming and clearance guide](docs/build/39-evidence.md) · [Photograph benchmark](docs/results/evidence/junction.csv)

A local reviewer now checks reference marks against image detections. The streaming observer compares the seam with motion in two surrounding regions. A shared error can still pass both checks. Simulation and recorded data only.

**Arc One · Failure review** · [Virtual cell](docs/results/twin/review.html) · [Limits and unresolved failures](docs/build/38-limits.md) · [R150 CAD](cad/arc_one/r150/) · [Supplier forms](docs/results/sourcing/)

The new simulation checks clearance before deposition and plans five exposures together. Large or unbounded height excursions block the proposed route. A persistent false line still passes the optical check. R150 fits the sampled travel but lacks a drive and retention. All hardware and welding work remains on hold.

**Arc One · Batches 35–38** · [Virtual cell](docs/results/twin/review.html) · [Tracking](docs/build/34-control.md) · [Frame and rotary CAD](docs/build/35-mechanics.md) · [Electronics](docs/build/36-electronics.md) · [Installation](docs/build/37-twin.md)

The virtual cell compares tracking, structural displacement, recorder timing and cabinet heat. Abrupt growth and biased measurements still cause simulated interference. The alternate input carrier and rotary mechanism are unbuilt studies. Supplier review, physical commissioning and welding remain open.

**Arc One · Batches 30–32** · [Engineering dashboard](docs/results/production/review.html) · [Head inspection drawings](docs/results/production/inspection.pdf) · [Assembly, diagnostics and recovery](docs/build/31-production.md) · [Adaptive tracking](docs/build/32-adaptive.md) · [Supplier checks](docs/build/33-sourcing.md)

Engineering hold. The 64 nominal CAD contacts have zero modeled clearance. New simulations cover accelerating drift, glare, unpredictable encoder changes and multipass surveys. The supplier register has 56 missing inputs. Physical commissioning and welding remain unexecuted.

**Arc One · Batch 29** · [Paired tracking dashboard](docs/results/paired/review.html) · [Method and limits](docs/build/30-paired.md) · [Motion errors](docs/results/paired/motion.csv) · [Joint comparison](docs/results/paired/joints.csv)

All 950 simulated optical exposures matched the passive recorder replay. Four joint shapes completed the tracking study. Accelerating workpiece drift and false optical features remain unresolved. The orientation preview has no rotary motion output.

**Arc One · Batch 28** · [Clearance dashboard](docs/results/clearance/review.html) · [Method and limits](docs/build/29-clearance.md) · [Route comparisons](docs/results/clearance/cases.csv) · [M92 geometry checks](cad/arc_one/m92/)

The simulated multipass planner removed the original high-buildup interference in both replays. The revised nominal gap is 0.700 mm. Changes to clamp placement or actual buildup can still cause interference. Sixty-four donor pairs and physical validation remain open.

**Arc One · Batch 27** · [Zero-gap dashboard](docs/results/zero_gap/review.html) · [Method and limits](docs/build/28-zero-gap.md) · [Line comparison](docs/results/zero_gap/comparison.csv) · [Recovery trials](docs/results/zero_gap/held_out.csv)

In simulation, the optical reviewer rejected all 240 scratches at a 90 µm offset with five independent survey readings. Smaller offsets and shared survey errors still fooled it. Reacquisition starts a new review section and leaves the virtual controller fault latched.

**Arc One · Batch 26** · [Timing dashboard](docs/results/synchronization/review.html) · [Method and limits](docs/build/27-synchronization.md) · [Clock comparison](docs/results/synchronization/clock.csv) · [Stress trials](docs/results/synchronization/stress.csv)

The simulated scheduler completed all 200 earlier timing cases and 93 of 96 jitter and mixed-speed cases. Three unstable histories stopped scheduling. The recorder guard is unchanged. Physical synchronization and optical profile pairing remain open.

**Arc One · Independent position checks** · [Interactive results](docs/results/datum/review.html) · [Method and limits](docs/build/26-datum.md) · [Offset comparisons](docs/results/datum/correction.csv) · [24 passes](docs/results/datum/repeated.csv) · [Fault trials](docs/results/datum/faults.csv)

A separate simulated position measurement reduces shared encoder offset errors in both scan and follow. When that measurement shares the same bias, the error still escapes. Physical validation remains open.

**Arc One · Batch 24 rehearsal** · [Interactive results](docs/results/commissioning/review.html) · [Guide](docs/build/25-rehearsal.md) · [Physical checklist](docs/results/commissioning/phases.csv) · [Private templates](docs/results/commissioning/blank/)

The virtual follower missed a shared Y encoder bias. Independent reference comparison exposes the resulting path error. Physical commissioning and all 34 factory and site checks remain unexecuted.

**Arc One · Batch 23** · [Supplier review](docs/build/24-suppliers.md) · [Four review sheets](docs/results/intake/review.pdf) · [Phase checklist](docs/results/intake/phases.csv) · [Coupling comparisons](cad/arc_one/coupling/)

The full-height scanner study now has a separate 250 Hz simulation. The historical 500 Hz repeat exceeds the 1,088-row matrix limit. All nine supplier and site phases remain on hold.

**Arc One · Batches 16–22** · [Engineering guide](docs/build/23-product.md) · [70-phase register](docs/results/product/phases.csv) · [Downloadable dashboard](docs/results/product/dashboard.html) · [M92 assembly](docs/results/product/assembly.csv) · [PCB checks](docs/results/product/boards.csv) · [Purchasing schedule](docs/results/product/takeoff.csv)

Simulation and engineering review only. The new glare and stripe experiments improve pixel benchmarks. Near scratches still fool the optical detector, and free-running encoder edges can invalidate a capture. All commissioning holds remain open.

**OWLAT3 encoder recorder · v71** · [Timing viewer](docs/results/encoder/inspect.html) · [Firmware and limits](docs/build/22-encoder.md) · [80-case comparison](docs/results/encoder/comparison.csv) · [Buffer tests](docs/results/encoder/staggered.csv)

The new passive recorder reproduced all 80 earlier alias cases at 5 MHz in simulation. The 100 kHz version counted 22 correctly. The hardware throughput and timing checks are still open.

**Arc One vendor review · v70** · [Build guide and open inputs](docs/build/21-vendor.md) · [Interface drawings](docs/results/vendor/interfaces.pdf) · [CAD fit results](cad/arc_one/vendor/fit.json) · [Candidate components](docs/results/vendor/selection.csv) · [Independent review register](docs/results/vendor/independent.csv)

The local CAD generator fits the manufacturer’s MB25 scanner family and four EM542S drives into the existing studies. The passive recorder can miss closely spaced encoder transitions. The torch interface, vendor software, site data and independent review remain open.

**Arc One engineering review · v64** · [Build guide and limitations](docs/build/20-engineering.md) · [Phases 29–64](docs/results/review/phases.csv) · [Mechanical drawings](cad/arc_one/service/service.pdf) · [Harness drawings](hardware/arc_one/cell/CAB3/harness.pdf) · [KiCad DC study](hardware/arc_one/cell/OW-CAB3/) · [Materials](docs/results/review/materials.csv)

The desktop now supports variable-feed simulation with LinuxCNC offset planners. Image experiments found severe glare sensitivity. Extra buildup and bow can cause interference even on the revised trajectory. All 17 commissioning records remain unresolved.

**Arc One moving profile review · v28** · [Guide](docs/build/19-moving.md) · [Offline inspector](docs/results/moving/inspect.html) · [Controller trials](docs/results/moving/runs.json) · [Clearance study](docs/results/moving/clearance.json) · [STEP comparisons](cad/arc_one/buildup/)

Download the inspector and open it locally to compare 950 simulated exposures across the reference and follow passes. The original three-pass path intersects a modeled 3 mm buildup. An alternative path is included for review. All commissioning holds remain in place.

**Arc One digital engineering review · v24** · [Guide and limits](docs/build/18-digital.md) · [Interactive gantry replay](docs/results/digital/twin.html) · [Assembly and placement drawings](cad/arc_one/extension/E24.pdf) · [CAD](cad/arc_one/extension/) · [KiCad](hardware/arc_one/cell/README.md) · [Equipment](docs/results/digital/equipment.csv) · [Phase coverage](docs/results/digital/coverage.csv)

Download the replay and open it locally to compare variable-feed tracking and two three-layer plans. The controller and sensor inputs are simulated. All commissioning holds remain in place.

**Arc One station review · v9–v12** · [Build and operation](docs/build/16-station.md) · [Offline results](docs/results/station/station.html) · [Software acceptance and remaining evidence](docs/build/17-acceptance.md) · [Priorities](docs/results/priorities.csv)

The dry station connects paired scan observations, four simulated encoders, Y/Z corrections and a virtual process PLC. The Linux desktop manages review jobs and local histories. Download the HTML to inspect the coupled trials and the separate curved-seam study without a build. No physical machinery is needed for either demonstration. The 17 commissioning checks remain unresolved.


**T30 head conversion study** · [Travel findings](docs/build/15-head-conversion.md) · [3D replay](docs/results/travel/viewer.html) · [Head STEP](cad/arc_one/conversion/T30-head.step) · [Drawings](cad/arc_one/conversion/T30-review.pdf) · [Source parts list](cad/arc_one/conversion/source-bom.csv) · [Stock discrepancies](cad/arc_one/conversion/stock.csv)

The full simulated Y stroke extends beyond the modeled rail span with this head. The T30 replay uses a smaller study volume, with no machine connection. Download the HTML for local viewing. The flange and torch still require OEM geometry.

**Arc One integrated dry replay** · [Engineering guide](docs/build/14-dry-acceptance.md) · [Interactive replay](docs/results/integration/replay.html) · [220 software trials](docs/results/integration/matrix.csv) · [Mechanical drawings](cad/arc_one/bench/review.pdf) · [Alarm circuit](hardware/arc_one/cell/OW-EA4/) · [Recorder test source](hardware/arc_one/cell/OW-SIM/) · [Remaining work](docs/results/priorities.csv)

The new simulation combines joint identification, two-pass tracking, path checks against the F10 fixture, virtual PLC feedback and local trace storage. All 17 commissioning checks remain open or on hold. The PC now has a separate candidate supply. Download the HTML and open it locally for playback.

**Drive and tracking bench** · [Build guide and open decisions](docs/build/13-drive-bench.md) · [Station observer](docs/results/bench/station.html) · [STEP/DIR board](hardware/arc_one/cell/OW-PD2/) · [Exposure recorder board](hardware/arc_one/cell/OW-LAT/) · [Motor studies](cad/arc_one/drivetrain/)

**Motion scale unresolved.** Arc One describes an 8 mm screw lead while its STEP names 4 mm parts. Confirm all four screws independently. The LinuxCNC configuration in this repository uses simulated switches and feedback. Keep all physical equipment disconnected.

**Arc One XYZ development update** · [Streaming test and fixture guide](docs/build/12-streaming-station.md) · [Feedback schematic](hardware/arc_one/cell/OW-FB4/OW-FB4.pdf) · [Fixture and bracket drawings](cad/arc_one/station/station-review.pdf) · [Loopback results](docs/results/shadow/results.json)

The ROS 2 receiver processes paired profiles and position records as they arrive. A synthetic V-groove trial closes the Y/Z feedback loop through a separate LinuxCNC simulation. Physical exposure registration, live drive control and zero-gap tracking remain unverified. The F10 fixture replaces the calibration stack in the optional cell variant.

**Arc One cell engineering package** · [Design decisions and remaining work](docs/build/11-cell-review.md) · [Combined STEP](cad/arc_one/cell/OpenWeld-cell.step.zip) · [KiCad boards](hardware/arc_one/cell/README.md) · [Offline console](docs/results/metric/console.html) · [Priority ledger](docs/results/priorities.csv)

![Integrated layout](cad/arc_one/cell/assembly.png)

> **Arc One commissioning hold** — The stock Y endstop configuration overwrites the first switch assignment in the referenced firmware. Keep the system off hardware until the [homing and cabinet review](hardware/arc_one/pilot/cabinet/README.md) is resolved.

[Two-way motion and calibration bench](docs/build/10-feedback-bench.md) · [Passive encoder recorder](firmware/recorder/) · [Calibration coupon drawing](cad/arc_one/out/OW-G01.pdf) · [STEP model](cad/arc_one/out/OW-G01.step)

[LinuxCNC motion simulation](motion/README.md) · [Isolated test PCB](hardware/arc_one/pilot/outputs/README.md) · [Seven cabinet sheets](hardware/arc_one/pilot/cabinet/cabinet-review.pdf) · [Validation register](hardware/arc_one/pilot/validation.csv)

## Separate PAROL6 prototype

**An open, teachable robotic TIG welding cell built on the [PAROL6](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm) 6-axis arm.**

OpenWeld adds what a maintained open-source arm needs in order to weld real joints:

- a side-mounted lift-arc TIG torch holder;
- a fixture with a long-baseline calibration datum;
- a proposed Weld I/O Supervisor circuit with hardware interlocks and host-tested firmware;
- a safety chain;
- software for kinematics, planning, touch sensing, calibration, weld sequencing and simulation;
- step-by-step build, validation and learning material.

The reference task, **OW-JOB-001**, is an autogenous TIG square butt joint between two
100 × 50 × 1.0 mm AISI 304 coupons, made repeatably with touch-sensed arc length.

> [!WARNING]
> **Dry run first. Live welding only by a qualified welding operator, after the safety validation in
> [docs/build/04-validation.md](docs/build/04-validation.md) and the hand-over in
> [docs/build/05-live-welding-handover.md](docs/build/05-live-welding-handover.md).**
> Arc welding involves lethal voltages, UV radiation, fumes, fire and burns. This is a learning and
> research design: no safety Performance Level (ISO 13849) is claimed. The PAROL6 E-stop is
> software-mediated and the arm has no brakes. Read [docs/build/06-safety.md](docs/build/06-safety.md).

## Status

**Arc One engineering pilot** · [Start here](docs/build/09-arc-one-pilot.md) · [30/60 mm mounting study](cad/arc_one/out/comparison.png) · [OW-MON KiCad project](hardware/arc_one/pilot/monitor/) · [Open the offline viewer](docs/results/pilot/viewer.html)

The pilot adds a sensor mounting plate, a passive Pico carrier and firmware, feedback recording readers for scanCONTROL and Fronius RI FB PRO/i, and a queue timing simulation. It has no controller or power-source output. Its reference purchases, physical validation and cabinet engineering remain open.

**Arc One electrical references** include [nine projects, eight PCB layouts and a cabinet wiring example](hardware/arc_one/electrical/README.md).
The [recorded-image workflow](docs/build/08-electrical-and-imaging.md) feeds monochrome laser stripes into the tracker.
The imported TIG controller and switching board have unresolved layout errors. Never connect them to a live welder as supplied.

**Arc One + weldscan** now supports measured profile input, offline planning and sensor-driven
lateral correction in a separate **dry-run simulator**. It outputs JSON only. The PAROL6 hardware
path still probes surface height at the seam ends and follows a straight line. No controller has
been connected to the new tracker. The zero-gap reference joint is unvalidated.

```bash
pip install -e ".[tracking]"
openweld track demo --out tracking_runs/example
openweld track demo --reflections 1 --burst 5 --out tracking_runs/reflected
```

[Tracking guide and results](docs/build/07-arc-one-tracking.md) ·
[Hardware and source files](hardware/arc_one/README.md) ·
[Project audit](docs/research/tracking_audit/README.md)

| | State |
|---|---|
| **Simulated results** | **Done.** See [docs/results/simulated_results.md](docs/results/simulated_results.md): model cross-checks, reach and loads, thermal, 10-cycle repeatable dry run, full simulated arc cycle, fault injection, calibration Monte Carlo. |
| **Firmware logic** | 55 WIS tests include a 10,000-sequence fuzz test. The Pico SDK diagnostic firmware was cross-compiled. No device was flashed. |
| **Physical results** | **Not yet performed.** No hardware was available. The procedures and blank records are in [docs/results/physical_results.md](docs/results/physical_results.md) and [docs/build/04-validation.md](docs/build/04-validation.md). |
| **PAROL6 API integration** | Adapter written against PAROL6-python-API @ `6f17f41` and tested against a signature-faithful fake client. Real-API and hardware integration is commissioning step C4. |

Headline **simulated** numbers. The authoritative source is
[docs/results/simulated_results.md](docs/results/simulated_results.md), which regenerates with
`tools/run_simulated_validation.py`:

| Quantity | Simulated value |
|---|---|
| FK vs MuJoCo on the project's own model | max 2.9 µm over 500 poses |
| Statics vs MuJoCo inverse dynamics (torch + cable) | max 2.5 mN·m |
| Worst joint-limit margin over the whole program | 45.9° (safe limits) |
| Highest joint load during the weld | J3, 75 % of its speed-derated limit |
| Wrist plume heating, side-mounted torch (coaxial would be ≈ 133 K) | ≈ 0 K |
| Touch-sensed surface offset error | −0.048 mm mean (stop overshoot, compensable), σ 0.007 mm |
| 10-cycle dry run | 10/10 success, 94 mm at 2.998 mm/s, cycle ≈ 62 s |
| Fault injection (arc lost, no arc, E-stop, door, key) | all end with trigger and sense off; trigger and sense never on together |
| Across-joint torch error, calibrated as adopted (Monte Carlo, 64 perturbed arms) | p95 0.18 mm, max 0.25 mm (uncalibrated p95: 2.35 mm) |
| Arc-length error with seam-end touch (Monte Carlo) | p95 0.14 mm (uncalibrated p95: 3.39 mm) |
| 3-2-1 frame error with electrode-flank correction (cone-contact sim) | ≤ 0.05 mm at the seam ends (0.38–0.40 mm without the correction) |

## Architecture

```mermaid
flowchart LR
  subgraph PC["PC (Python)"]
    JOB["Job file<br/>programs/*.yaml"] --> SEQ["openweld sequencer<br/>interlocks · touch sensing · lift-arc · supervision"]
    CAL["Calibration<br/>pivot TCP · 3-2-1 work frame · latency"] --> SEQ
    SEQ --> HAL{{"HAL<br/>RobotBackend · WeldIO"}}
  end
  HAL -- "UDP (PAROL6-python-API)" --> CTRL["PAROL6 controller<br/>parol6-server"]
  CTRL -- "USB serial 3 Mbaud" --> BOARD["PAROL6 control board<br/>STM32 · 6× TMC5160"]
  BOARD --> ARM["PAROL6 arm<br/>+ side-mount TIG torch"]
  HAL -- "USB CDC, ASCII protocol<br/>heartbeat ≤ 100 ms" --> WIS["Weld I/O Supervisor<br/>RP2040 firmware"]
  WIS --> K1["K1 force-guided relay<br/>weld trigger"]
  WIS --> K2["K2 force-guided relay<br/>touch sense"]
  K1 -- "remote 2T trigger" --> WELDER["DC TIG inverter<br/>lift-arc, internal gas valve"]
  K2 -- "isolated 12 V sense" --> TORCH["tungsten ↔ work"]
  WELDER --> TORCH
  HALL["Hall current transducer<br/>on the work lead"] --> WIS
  ESTOP["2-NC E-stop · door"] --> SR["Safety relay"]
  SR -- "24V_SAFE<br/>(only supply of K1 coil)" --> K1
  SR -- "NC contact" --> BOARD
  KEY["Key switch DRY / LIVE"] --> K1
  KEY --> WIS
```

There are two independent layers. **Hardware** makes the arc impossible without the safety relay's
24V_SAFE, the key in LIVE and K2 released. **Firmware and the sequencer** add heartbeat, no-arc,
arc-lost, door, gas and relay-feedback supervision. The PAROL6 outputs are never used for the arc,
because `write_io` is not sequenced with motion. See [electrical/README.md](electrical/README.md) and
[firmware/weld_supervisor/PROTOCOL.md](firmware/weld_supervisor/PROTOCOL.md).

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"                     # numpy, scipy, mujoco, matplotlib, pyserial, schemdraw, pytest
pip install -e ".[cad]"                     # CadQuery, only to regenerate the CAD (large download)

pytest                                      # Python test suite
make -C firmware/weld_supervisor test       # firmware logic: 55 tests + fuzz (g++)

openweld plan     programs/butt_joint_100mm.yaml               # reach, loads, heat
openweld simulate programs/butt_joint_100mm.yaml --dz 0.8 --tilt 0.5            # dry run, fixture error
openweld simulate programs/butt_joint_100mm.yaml --mode SIM_ARC --fault arc_lost@30  # fault injection
openweld gcode    programs/butt_joint_100mm.yaml --out /tmp/job.g   # export for a gantry (dry run)

python electrical/make_schematics.py        # -> electrical/schematics/*.svg
python electrical/design_calcs.py           # every electrical number, recomputed
python cad/build_cad.py                     # -> cad/out/ (STEP, STL, DXF, SVG) and cad/params.json
python tools/layout_study.py                # where the fixture goes -> cad/cell_layout.json
python tools/run_simulated_validation.py    # -> docs/results/simulated_results.md + figures
```

Hardware (after building and commissioning per [docs/build](docs/build/00-overview.md)):

```bash
pip install git+https://github.com/PCrnjak/PAROL6-python-API      # GPL-3.0, separate install
openweld calibrate tcp     programs/butt_joint_100mm.yaml   # guided pivot calibration
openweld calibrate latency programs/butt_joint_100mm.yaml   # touch stop latency
openweld calibrate work    programs/butt_joint_100mm.yaml   # automatic 3-2-1 datum touches
openweld run programs/butt_joint_100mm.yaml --mode DRY_RUN  # key switch in DRY
# LIVE: qualified operator only, key LIVE, --mode LIVE --qualified-operator NAME (see docs/build/05)
```

## Repository map

| Path | Contents |
|---|---|
| `openweld/` | Python package. `spatial`, `robot_model` (generic URDF chain: FK, Jacobian, IK, statics), `trajectory`, `tool`, `sequencer`, `job`, `cli`; `models/parol6.py` (every PAROL6 number with its source); `process/` (WPS, seams, torch orientation, spin and layout planning); `calibration/` (pivot, 3-2-1, latency, procedures, error-budget Monte Carlo); `io/` (HAL, simulator, PAROL6 adapter, supervisor client, G-code exporter); `sim/` (scenario, MuJoCo loads, thermal models) |
| `firmware/weld_supervisor/` | RP2040 Weld I/O Supervisor: pure-C++ core, Arduino glue, host tests, protocol |
| `electrical/` | Supervisor and safety-chain design, calculations, schematics (SVG), pin-out, netlist, electrical BOM |
| `cad/` | Parametric CadQuery designs (torch holder, fixture, datum and pivot blocks, stick-out gauge, cable boom, base plate), cell layout, generated outputs |
| `programs/` | Job files. `butt_joint_100mm.yaml` is OW-JOB-001. |
| `calibration/` | Created by `openweld calibrate`; holds `cell_calibration.json`. Not versioned. |
| `third_party/parol6_description/` | Vendored PAROL6 URDF/MJCF (CC-BY-4.0) and the derived mesh-free dynamics model |
| `tools/` | Layout study, dynamics-model generator, simulated-validation report generator |
| `tests/` | pytest suites: kinematics vs MuJoCo, sequencer safety invariants and faults, calibration, adapter, G-code, CLI, supervisor client, CAD |
| `docs/research/` | [Foundation selection report](docs/research/foundation_selection.md) |
| `docs/build/` | [00-overview](docs/build/00-overview.md), [01-bom](docs/build/01-bom.md), [02-assembly](docs/build/02-assembly.md), [03-commissioning](docs/build/03-commissioning.md), [04-validation](docs/build/04-validation.md), [05-live-welding-handover](docs/build/05-live-welding-handover.md), [06-safety](docs/build/06-safety.md) |
| `docs/learn/` | Course: [00-roadmap](docs/learn/00-roadmap.md), [01-welding-process](docs/learn/01-welding-process.md), [02-mechanical-design](docs/learn/02-mechanical-design.md), [03-electronics](docs/learn/03-electronics.md), [04-kinematics](docs/learn/04-kinematics.md), [05-motion-control](docs/learn/05-motion-control.md), [06-calibration](docs/learn/06-calibration.md), [07-sensing](docs/learn/07-sensing.md), [08-software](docs/learn/08-software.md), [09-build-lab](docs/learn/09-build-lab.md), [10-troubleshooting](docs/learn/10-troubleshooting.md) |
| `docs/results/` | [Simulated results](docs/results/simulated_results.md) and [physical results](docs/results/physical_results.md), kept separate |
| `docs/transfer.md` | [What transfers to other robots](docs/transfer.md) |

## Key design decisions (and where they are justified)

- **PAROL6 as the current prototype.** Its official controller PCB design is missing from the
  upstream arm repository. For a build with editable mechanics, PCB and firmware sources, see
  [the Arc One assessment](docs/research/foundation_selection.md#product-hardware-follow-up).
- **Lift-arc autogenous TIG, not MIG.** Payload, no HF, and touch sensing comes free.
  → research report §4.3, [docs/learn/01-welding-process.md](docs/learn/01-welding-process.md)
- **Side-mounted torch.** It keeps the PETG wrist out of the arc plume.
  → `openweld/sim/thermal.py`, [docs/learn/02-mechanical-design.md](docs/learn/02-mechanical-design.md)
- **Fixture 320 mm in front of J1, plate 120 mm up, seam left-right.** Chosen by the layout study for
  joint margin, load and plume clearance. → `tools/layout_study.py`
- **Plan inside the intersection of the model, firmware/API and docs joint limits.**
  → `openweld/models/parol6.py`
- **Calibrate in the controller's frames and in the weld orientation, with a long datum baseline.**
  → [docs/learn/06-calibration.md](docs/learn/06-calibration.md), Monte Carlo in simulated results §6
- **The arc is owned by a separate supervisor with hardware interlocks.**
  → [electrical/README.md](electrical/README.md)

## Licences

| Part | Licence |
|---|---|
| Original software and firmware | Apache-2.0 |
| weldscan algorithms and Arc One reference configuration | MIT and CC0-1.0 respectively |
| Hardware designs (`cad/` designs, `electrical/`) | CERN-OHL-S-2.0 |
| Documentation (`docs/`) | CC-BY-SA-4.0 |
| `third_party/parol6_description/` | CC-BY-4.0, © Source Robotics (modified: meshes removed, tool hook added) |

Details: [LICENSES.md](LICENSES.md). The PAROL6 Python API (GPL-3.0) is not included; it is installed
separately.

## Acknowledgements and attribution

- Josh Kaura, [weldscan](https://github.com/joshkaura/Robotics-Research), MIT. The tracking package uses its laser profile analysis and synthetic generator.

- **Source Robotics / Petar Crnjak**: PAROL6 arm, firmware, Python API, documentation and the
  robot_descriptions models that OpenWeld's kinematics, dynamics and limits are built on.
  [PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm),
  [robot_descriptions](https://github.com/Source-Robotics/robot_descriptions),
  [PAROL6-python-API](https://github.com/PCrnjak/PAROL6-python-API),
  [PAROL-docs](https://github.com/Source-Robotics/PAROL-docs).
- **Vishnu Ramasamy, [arcResearch](https://github.com/vishnu-ramasamy/arcResearch)** (CC0): the Arc One
  WAAM gantry and its published weld logs, used as process and gantry reference.
- **RPI Robotics, [Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM)**:
  reference for multi-sensor WAAM architecture. Read only; it carries no licence, so no code was reused.
- **[hold_and_weld](https://github.com/silanus23/hold_and_weld)**,
  **[abb-welding-vision](https://github.com/ilaya2606/abb-welding-vision)**,
  **[SeamTracking](https://github.com/CSSunYifeng/SeamTracking)**: surveyed for seam extraction,
  vision and seam-tracking approaches.
- **[DIY-Welding-Positioner-ESP32-P4](https://github.com/catorendal-a11y/DIY-Welding-Positioner-ESP32-P4)**
  (MIT): the rotary-axis extension path.
- **[MuJoCo](https://github.com/google-deepmind/mujoco)**, **[CadQuery](https://github.com/CadQuery/cadquery)**,
  **[schemdraw](https://schemdraw.readthedocs.io)**.
