# Arc One drive, exposure and operator bench

**Lifecycle update.** The AE host below is a historical reference. See the [IPC1 ordering review](23-product.md#22--purchasing-and-acceptance) before using any host or adapter assumptions.

**Commissioning remains on hold.** All runs used local simulation, generated electrical signals or recorded data. The boards have no fabrication approval. No machine, PLC, scanner, motor or welding power source was connected. The [17 commissioning checks](../../hardware/arc_one/pilot/validation.csv) remain unresolved. The legacy Duet homing issue is separate from the new LinuxCNC simulation.

| Phase | Deliverable | Outstanding decision |
|---|---|---|
| 1. Components | [Equipment](../../hardware/arc_one/cell/equipment.csv), [scaling cases](../../hardware/arc_one/cell/OW-PD2/scaling.csv), [power schedule](../../hardware/arc_one/cell/power.csv) | Screw leads, loaded torque, device options, regional service and sourcing |
| 2. Electrical | [PD2 schematic](../../hardware/arc_one/cell/OW-PD2/OW-PD2.pdf), [LAT schematic](../../hardware/arc_one/cell/OW-LAT/OW-LAT.pdf), [board BOM](../../hardware/arc_one/cell/board-bom.csv) | Bench measurements, final cabinet, independent safeguards and site review |
| 3. Mechanical | [Four motor and coupling assemblies](../../cad/arc_one/drivetrain/), [fit record](../../cad/arc_one/drivetrain/fit.json) | Shaft datum, fasteners, engagement, support stiffness and production torch |
| 4. Control | [LinuxCNC files](../../motion/bench/), [Pico firmware](../../firmware/latch/) | Real feedback, machine timing, host qualification and physical stop validation |
| 5. Tracking | [Callback patch](../../integrations/scancontrol/registered.patch), [capture comparison](../results/bench/latch.json) | Sensor SDK, synchronized tag source, common clock, actual arc-on and zero-gap trials |
| 6. Welding | [Structured Text](../../firmware/process_sim/process.st), [phase records](../results/bench/process.csv) | Commissioned OEM mapping, process qualification and approved PLC application |
| 7. HMI | [Open station observer](../results/bench/station.html) | Production authorization, external audit trail and physical controls |

## 1. Resolve the motion scale first

The [upstream description](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne) describes an 8 mm lead. The pinned STEP product names and nut models say T8x4. The [Duet configuration](../../openweld/tracking/arc_one_config.g.txt) uses 400 pulses/mm at 16 microsteps. With a 1.8° motor and a direct coupling, 3,200 pulses per turn imply 400 pulses/mm at 8 mm and 800 at 4 mm. The mechanical choice can change commanded travel by a factor of two. A STEP filename cannot settle it.

Record independent signed travel readings from a disconnected screw metrology fixture in a copy of the [survey CSV](../../hardware/arc_one/cell/OW-PD2/travel-template.csv). Each signed displacement is measured from the same datum over ten turns in the indicated direction. The final column is the displacement after returning to datum. The following checker writes no motion configuration.

```bash
python -m tools.drive_study --survey measurements.csv
```

It expects all four axes exactly once, equal nominal leads on both Y screws, ±0.1 mm travel and closure bands, and ≤0.05 mm return error. These are screening assumptions. A result cannot establish actual gear ratio, motor direction, step loss, travel limits, compliance or accuracy. The higher candidate pulse rate at 25 mm/s is 20 kHz and the motor speed would be 375 rpm. Verify the motor torque curve under acceleration, screw critical speed, axis loads, vertical retention and deceleration energy before selecting supplies or drive currents.

### Procurement choices

- The [23HS22-2804S drawing](https://www.omc-stepperonline.com/download/23HS22-2804S.pdf) gives a 6.35 mm shaft and 2.8 A phase rating. Confirm the exact revision and peak versus RMS convention with the supplier. The [EM542S manual](https://www.leadshine.com/upfiles/downloads/38ca2ca53b17e368fe8406e9d8b1b426_1650880166787.pdf) distinguishes those current ratings. The legacy Duet current value cannot be transferred directly.
- The [Advantech UNO-2484G-7531AE](https://advdownload.advantech.com/productfile/PIS/UNO-2484G/Product%20-%20Datasheet/UNO-2484G_DS%2804.15.19%2920190416110613.pdf) is a four-port single-stack host candidate. Its 200 × 140 × 40 mm envelope fits the existing 220 × 160 × 190 mm space reservation by dimensions alone. Check mounting, connectors, cable bends, cooling, lifecycle and PREEMPT_RT latency under concurrent acquisition load.
- The [Omron D2VW-01L2-2M-AQ](https://components.omron.com/sites/default/files/datasheet_pdf/B140-E1.pdf) is a normally closed low-current reference switch candidate. Verify supplier availability, mechanical trip and release, contact range and failure response. A broken wire and an open contact remain indistinguishable on this input.
- The [price register](../../hardware/arc_one/cell/summary.json) adds four [EM542S drives at €46 each](https://www.damencnc.com/en/advanced-digital-stepper-drive-em542s-50v-4-2a-2phase/a3685) and one [HDR-30-5 at €13.40](https://www.fortec-power.de/Mean-Well-HDR-30-5-Step-Shape-Hutschienennetzteil-DIN-Rail-85-264VAC-5V-3A). Five of 58 equipment lines total €1,784.45 excluding VAT. Fifty-three lines lack quotations. The 63 grouped component lines include board multipliers. Review all footprints and procurement choices. The gantry row and motor candidates may overlap in a supplier quote.

## 2. Pulse interface and bench wiring

The [Mesa manual](https://forum.linuxcnc.org/media/kunena/attachments/38637/7i95tman.pdf) specifies 4 V minimum high and 1 V maximum low at the specified 10 mA conditions. The EM542S P1 table gives 4.5–5 V and 0–0.5 V for its low-voltage mode. Direct compatibility remains unresolved. [OW-PD2](../../hardware/arc_one/cell/OW-PD2/) separates differential reception from the dummy load. Each candidate axis has one board for STEP and DIR. The [60-row schedule](../../hardware/arc_one/cell/OW-PD2/harness.csv) cross-references the original LC-01 signals, load endpoints, reference, supply and motor phases. It deliberately omits an enable chain, motor power and protective circuits. Do not connect this prototype to a drive.

The [THVD1450](https://www.ti.com/lit/ds/symlink/thvd1450.pdf) is held in receive mode. A reads the negative leg and B the positive leg. A low receiver output pulls the [AO3401A](https://www.aosmd.com/sites/default/files/res/data_sheets/AO3401A.pdf) gate down through 680 Ω. A 47 kΩ resistor returns the gate toward its source, and 1 kΩ discharges the output. The signal supply study uses a separate 4.85 V rail with a shared common. This board offers no galvanic isolation. Do not tie the rail to Mesa power. The unloaded receiver path omits a parallel terminator. Cable reflections and loading need measurement. An open pair, one missing leg, a shorted FET or supply sequencing can produce misleading or unwanted states.

The [ngspice circuit](../../hardware/arc_one/cell/OW-PD2/pulse.cir) approximates only the receiver output and switch stage. [32 cases](../../hardware/arc_one/cell/OW-PD2/transient.csv) vary the supply, gate capacitance, ideal switch threshold, resistive load and cable capacitance. The pulse is 20 µs high at 20 kHz. All cases passed the simplified screen. Maximum modeled edge delay was about 9 µs. A 20 µs direction lead in the model leaves roughly 11 µs before any unmodeled receiver, cable or controller effects. Gear integration and tighter tolerances removed spurious overshoot observed with coarse trapezoidal integration. No manufacturer transistor model, actual optocoupler, differential line or EMC test is represented. Verify source and sink currents, startup, pulse widths, direction timing, offsets, power sequencing and cable faults on an inert fixture. A layout check cannot validate those quantities.

The two new four-layer boards have KiCad 10.0.9 ERC, DRC and exported connectivity records. The CLI reported zero violations, unrouted pads or schematic parity issues. The relocatable CLI also printed a missing API schema warning. Default exclusions include missing courtyards. Connector-heavy symbols use passive pins. The Gerber and drill archives are for review. Regeneration overwrites design files and reports.

```bash
python -m hardware.arc_one.cell.pulse
python -m hardware.arc_one.cell.latch_board
python -c 'from hardware.arc_one.cell.review import review; review("OW-PD2"); review("OW-LAT")'
python -m tools.drive_study --spice
python -m tools.cell_package
```

## 3. Motor fit

The [generator](../../cad/arc_one/drivetrain.py) identifies the four original motor faces using fixed source indices and face checks, then places a conservative full-width envelope and cylindrical shaft. The source screw end is 20.6 mm from the mounting face. Assuming the candidate shaft extends 20–22 mm from that same datum gives up to 1.4 mm interference. Three [M01 spacer concepts](../../cad/arc_one/drivetrain/M01.step) per motor shift the mounting face back 2.5 mm. The calculated minimum axial gap becomes 1.1 mm, with about 9.4–11.4 mm of coupling insertion. The four assembled studies use 21 mm shafts. The intersection check uses 22 mm.

No positive-volume intersections were detected against the remaining static source geometry with the replacement fasteners excluded. Verify shaft datum, actual coupling clamp locations and engagement, pilot fit, shaft flat, cable exit, bearing load and screw support. The motor holes are clearance envelopes through a simplified solid. The model omits screw-head seats and cable geometry. These separate STEP studies do not modify the F10 cell assembly. Rebuild with the [pinned sources](../../hardware/arc_one/README.md) and `python -m cad.arc_one.drivetrain`.

## 4. Motion and four-axis sampling

[gantry.ini](../../motion/bench/gantry.ini) uses X, Y1, Y2 and Z joints, four simulated contacts and command loopback. Z homes first, then X, then both Y joints with a [synchronized final move](https://linuxcnc.org/docs/stable/html/config/ini-homing.html). Simulated Y contacts differ by 0.15 mm. This configuration has simulated emergency and tool handshakes and no field driver. Never apply it to a machine. In a disposable LinuxCNC userspace environment with private IPC, no field hardware and no network, a headless client replaced the display. [All four virtual joints homed](../results/bench/gantry.log) to 2, 2, 2 and 243 mm. The 10 ms task loop reported a 105.9 ms excursion. This POSIX run cannot demonstrate real-time performance or physical squaring.

A separate [HAL fixture](../../motion/bench/fixture.hal) uses 95 saved ROS observations. It synthesizes the servo clock, heartbeat and ideal feedback. [Normal replay](../results/bench/normal.log) completed at 48 Y and 24 Z counts. [Injected Y skew](../results/bench/skew.log) latched code 30. The wrapper was loaded and executed by LinuxCNC. It does not drive the virtual gantry or a real motor. Keep these experiments separate. With a compatible userspace LinuxCNC development installation, `make -C motion bench-check` builds the modules. In an isolated test environment containing those modules, `python motion/bench/run_fixture.py` prints the timed input for a fresh `halcmd -f` interpreter. Add `--skew` to repeat the second case. Do not use any existing controller session.

[OW-LAT](../../hardware/arc_one/cell/OW-LAT/) is an alternative USB-powered recorder carrier with 16 series resistors and logic-level inputs. See the [pin schedule](../../hardware/arc_one/cell/OW-LAT/harness.csv) and [Pico pinout](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf). Two independent RX4 fixtures supply the four A/B pairs. No parallel tap on installed encoder ports is approved. A separate conditioned source must provide the rising exposure edge, recording window, validity and five Gray-code bits of the exposure counter. These are proposed fixture signals. A stock scanner cannot be assumed to provide them. The 1 kΩ resistors provide no voltage translation or field protection.

The [Pico application](../../firmware/latch/latch.c) samples GP2–GP17 at a nominal 100 kHz using [PIO](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html). A single sample captures all inputs. It records counts relative to the gate and requires 95 strobes before publishing a completed log over USB on request. The tag must be stable from at least one sample before each rising edge through the high interval. A 2–1,000 sample high interval is a fixture assumption. Illegal quadrature transitions, FIFO stalls, lost validity and wrong tag progression invalidate the pass. Sub-sample transitions and whole missed quadrature cycles can evade detection. The application cannot supply a live exposure clock. USB operates after the pass.

## 5. Acquisition checks

The [SAM XL callback patch](../../integrations/scancontrol/registered.patch) is separate from the pinned source. It restricts profile geometry to the pilot, refuses wrong-size or null buffers, clears reused measurements and suppresses incomplete or failed conversions. Its [C++ test](../../integrations/scancontrol/fixture.cpp) compiles the modified methods using simulated SDK and ROS types. The [vendor download page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/) distributes the SDK via email. No request was submitted. Confirm SDK flags, device configuration, callback concurrency, full counter, timing and conversion semantics in a real build. The callback stamp remains distinct from exposure time. The [scanner manual](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf) lists multiple synchronization modes. Confirm the actual mode and latency independently.

The latch comparison requires a separately established first full exposure ID, gate epoch and signed calibration for each scale. Low five bits repeat every 32 IDs. The 100 µs time discrepancy and 0.025 mm position discrepancy thresholds are experimental. The host trial derives **both** simulated inputs from the same saved follow pass. Its 3.333 µs peak timestamp difference reflects rounding to sample ticks. It proves serialization and matching only. The physical clock, tags and optical accuracy remain unknown.

```bash
# With PICO_SDK_PATH set and an ARM toolchain on PATH
cmake -S firmware/latch -B build/latch
cmake --build build/latch
# Host trial and saved-data comparison
python -m tools.latch_trial
openweld track audit-latch --input docs/results/bench/latch.csv \
  --survey docs/results/bench/survey.json --follow docs/results/shadow/follow.json.gz \
  --out latch-review.json
git apply --check integrations/scancontrol/registered.patch
```

## 6. Process simulation

The [IEC 61131-3 block](../../firmware/process_sim/process.st) reads an unbound 40-byte array modeled on the [RI FB PRO/i Standard feedback tables](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf) on English pages 77–82. It checks a TIG process code, heartbeat changes, current, voltage, selected error and status bits, job consistency and simulated external gas, coolant and tracking signals. A low observation after heartbeat acquisition and a separate rising request are required. The model uses a 10 ms test clock. Its outputs are internal test values. It has no located variables, fieldbus writes or authority over protective functions.

The [virtual peer](../../firmware/process_sim/trial.c) exercises normal progression and 15 injected failures for each word order, plus a held-request test in each order. Phase 90 holds a diagnostic until a fresh instance. The internal request is withdrawn on a fault. A new job requires a new instance. Timing choices and synthetic current and voltage values are arbitrary test inputs. Neither signal mapping nor job-mode behavior is qualified for a particular power source. Siemens import, network configuration, device descriptions, monitored process hardware and actual safety functions remain open.

```bash
make -C firmware/process_sim test MATIEC=/path/to/built/matiec
cmp build/process/trials.csv docs/results/bench/process.csv
```

The test used [MatIEC revision dd35fae](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b). Compilation and runtime headers are external. No generated PLC executable is shipped.

## 7. Station observer

Open [station.html](../results/bench/station.html) for the self-contained synthetic recording. The following example reads saved events using the same loopback-only server as the streaming view. Open the printed local address. Stop it with Ctrl+C.

```bash
python -m tools.bench_console --baseline docs/results/shadow/scan.json.gz \
  < docs/results/shadow/follow.jsonl
```

For incoming data, pipe the output of the [shadow follow command](12-streaming-station.md) to the same observer using its matching baseline. It exposes only a local page and a read-only event snapshot. A stream lacking new rows for over 0.5 seconds displays as stale while receiving. Truncated and mismatched input displays as rejected. Complete means 95 validated event rows and end of stream. It cannot certify the originating process exited successfully. The operator must retain the original review and producer exit status.

Review settings flag correction magnitude only. They are browser-local job revisions, with no machine parameters, authentication or approval status. Exported JSON preserves workpiece text, job revision and nanosecond timestamps as strings. The PLC tab always replays the separate synthetic phase records. Run `python -m tools.bench_console --build` after regenerating the saved trials.
