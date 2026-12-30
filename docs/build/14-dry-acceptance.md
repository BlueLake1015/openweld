# Arc One integrated dry replay

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

**Lifecycle update.** The AE host below is a historical reference. See the [IPC1 ordering review](23-product.md#22--purchasing-and-acceptance) before using any host or adapter assumptions.

**Engineering review only.** No physical welding, powered machine tests, fieldbus writes or controller installation took place. All [17 commissioning checks](../../hardware/arc_one/pilot/validation.csv) remain unresolved. The [priority ledger](../results/priorities.csv) separates simulated results from missing evidence. The [earlier drive bench](13-drive-bench.md) still describes the underlying acquisition and machine assumptions.

## Open the results

Download [replay.html](../results/integration/replay.html) and open it locally. Select one of 11 synthetic recordings and a test case. Play or scrub the path to compare its displacement with the transverse profile at each station. **Left** and **right** show hypothetical geometry. Only the root was replayed in the motion planner. The recording selector shows the identified joint. The contrast example contains a visible mark. It provides no evidence for an invisible zero-gap seam.

The [matrix](../results/integration/matrix.csv) covers five synthetic joint models at 30 and 60 mm scanner lead and one saved synthetic ROS 2 recording at 30 mm. For each recording, the test runs both word orders and ten scenarios. The viewer shows the little-endian records. The matrix includes both orders.

| Test | Result |
|---|---|
| 22 nominal runs | Each completed six virtual PLC phases with 87 root targets |
| 198 injected failures | All reached latched phase 90 with both requests false and zero accepted targets |
| 7 digital bus failures | Host latch rejected illegal quadrature, validity loss, changing tag, missing strobe, narrow pulse, early window closure and extra early strobe |
| 9 synthetic timing cases | All decoded 95 exposures. Eight failed the fixed-period time comparison. All nine passed with separate ideal reference edges |
| 32 alarm circuit cases | All passed the simplified low and open input screen |
| Two PCB studies | KiCad reported zero ERC, DRC, unrouted and schematic parity findings in each |
| Integrated S07 model | 1,301 solids after STEP export and re-import |

The 220 cases reuse synthetic data. They are regression tests and provide no estimate of production reliability, safety performance or physical accuracy.

## Reproduce the acceptance run

From the repository root, use a Python environment with the project and development dependencies, a C compiler and a built [MatIEC checkout at dd35fae](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b). The motion target uses the pinned LinuxCNC sources in a separate process with in-memory pins. The PLC target has no hardware bindings.

```bash
make -C motion test
make -C firmware/process_sim replay MATIEC=/path/to/built/matiec
python -m tools.dry_acceptance --db build/replay.sqlite --out build/review
cmp build/review/matrix.csv docs/results/integration/matrix.csv
python -m pytest
```

[Single-run CLI](../../tools/integration.py) accepts a local metric job in JSON or gzip form. The controller and PLC executables above must be present. The command returns 0 for a completed simulation and 1 for a latched or rejected run. The matrix runner checks expected failures automatically. The CLI writes to a local SQLite database. Running it again appends a trial.

```bash
python -m tools.integration docs/results/metric/groove.json.gz \
  --part DEMO-001 --job 42 --db build/replay.sqlite
```

Use a new database for each controlled test campaign. The `trials` table contains a UTC creation time, workpiece label, SHA-256 of the supplied file bytes, simulated job number, scenario, result and JSON details. The `transitions` table contains 10 ms ticks, phases, fault and internal requests. Retain the original recordings separately. A database fingerprint associates a result with input bytes. It provides no operator authentication or immutable audit trail. The job number is a simulation input with no production recipe. A failed trial must be reviewed and restarted as a separate instance.

### Tracking, geometry and process behavior

1. [Model selection](../../openweld/tracking/passes.py) attempts the entire first pass against groove, fillet, corner, lap and visible contrast models. Exactly one model must fit. A contradictory label, split seam, missing margins or unsupported shape rejects the job. The second pass is excluded from selection.
2. The existing [metric follower](../../openweld/tracking/metric.py) checks pose, sequence, timing, boundaries and displacement for each observation. The ROS example also checks saved witness identities and runs the separate latch audit. The stand-alone synthetic jobs assume equal Y positions. A skew test adds 0.12 mm to one side. A rejection terminates tracking. The raised obstruction and clipping descriptions are diagnostic hints in the injection tests. They never fill missing points or initiate recovery.
3. [PLC replay](../../firmware/process_sim/replay.c) uses the planned first and last due times. The request starts 26 simulated ticks before the first target. The virtual peer generates selected 40-byte feedback fields from the previous request, with a delayed response and decay. The tracking fault flag changes 110 ms after the nominal station time in the model. The six normal phases are idle, prepare, request, track, finish and complete. Diagnostic codes 1, 2 and 3 cover communication, simulated gas or coolant proof, and tracking. This is a staged replay. The motion planner runs separately on accepted paths. There is no live PLC, PROFINET configuration, actuator interlock or measured stop latency.
4. The preview places side paths ±0.6 mm along the transverse XY normal and 0.5 mm higher. These are arbitrary display offsets. It checks monotonic X and pilot travel bands. No return moves, bead growth, orientation change, thermal distortion or process recipe are defined.
5. The [CAD generator](../../cad/arc_one/bench.py) computes 260 head-to-fixture exclusion boxes for each lead. XYZ in millimetres maps the pilot centre (190, 290, 100) to the F10 centre with a nominal 3 mm nozzle gap. Each segment uses its endpoint bounding box, including intermediate translations. The screen rejects overlap or separation of 0.25 mm or less along all three axes. Displayed separation is a conservative axis-aligned box metric. It is not measured clearance. The scan, follow and three geometric paths are screened separately. Travel between passes, cables, fasteners, drive errors, orientation, actual TIG equipment, the rest of the machine and other fixtures remain outside the check.

## Electrical and mechanical package

[Interface sheets LC-01 through LC-08](../../hardware/arc_one/cell/interfaces.pdf) and [89 signal references](../../hardware/arc_one/cell/interfaces.csv) cover the updated power allocation and both independent bench experiments. There is no installation wiring release.

**Reject the shared PC and control supply assumption.** The [Advantech UNO-2484G data sheet](https://advdownload.advantech.com/productfile/PIS/UNO-2484G/Product%20-%20Datasheet/UNO-2484G_DS%2804.15.19%2920190416110613.pdf) lists 95.2 W maximum and a 150 W adapter option. The [Siemens 1214C data sheet](https://cdn-reichelt.de/documents/datenblatt/C300/6ES72141AG400XB0.pdf) lists 1.5 A with expansions. Adding 36 W for PLC1, 12 W nominal scanner demand and 0.48 W typical contacts to the PC gives 143.68 W against a 120 W AUX1 allocation. The [revised schedule](../../hardware/arc_one/cell/power.csv) assigns 48.48 W of identified control loads to AUX1 and assigns IPC1 to a separate 96PSA-A150W24T2 candidate. Field loads, protective devices, cabinet temperature, derating, inrush, supply compatibility and service remain unresolved. The PC adapter has no cabinet placement yet.

[Equipment](../../hardware/arc_one/cell/equipment.csv) lists 66 lines and the [board BOM](../../hardware/arc_one/cell/board-bom.csv) has 85 grouped lines. The partial subtotal of €2,208.92 excluding VAT covers eight equipment lines, including a [PLC](https://www.elektromax24.de/siemens-zentralbaugruppe-6es7214-1ag40-0xb0), [control supply](https://www.ibv-becker.de/mean-well-ndr-120-24-netzteil-24-v/dc-5-a-120-w) and [third Pico H](https://www.welectron.com/Raspberry-Pi-Pico-H). These are reference listings, with no freight, availability or price guarantee. The [58-line RFQ template](../../hardware/arc_one/cell/rfq.csv) includes custom parts. Copy it before entering supplier data. Regeneration overwrites it. No RFQs were sent or components ordered.

The [16 drive scenarios](../../hardware/arc_one/cell/torque.csv) use deliberately hypothetical masses, drag, rotating inertia and efficiency. At screw radius equivalent to lead divided by 2π, the model sums load force times radius divided by efficiency and rotating inertia times angular acceleration. Y shares force equally across two screws. Gravity acts on Z. High-case Z demand changes from 0.452 N·m at 250 rpm to 0.861 N·m at 125 rpm for 4 and 8 mm leads respectively. Shaft watts cannot size a drive supply. Use the [travel survey](13-drive-bench.md) and measured loads before selecting a drive. Motion scale, available running torque, braking, screw support and vertical retention remain on hold.

### OW-EA4 alarm test board

[Schematic](../../hardware/arc_one/cell/OW-EA4/OW-EA4.pdf) · [Layout and KiCad sources](../../hardware/arc_one/cell/OW-EA4/) · [Sweep results](../../hardware/arc_one/cell/OW-EA4/corners.csv)

The [Renishaw QUANTiC guide](https://www.renishaw.com/media/pdf/en/a9a92d2f1ad04fd9b7ce46e874868806.pdf) on pages 35–36 shows the single-ended E− termination and alarm options. Each [TLV1701](https://www.ti.com/lit/ds/symlink/tlv1701.pdf) channel compares a filtered test input with a 4.7 kΩ / 1.8 kΩ reference divider at nominal 5 V. J1 through J4 represent simulated X, Y1, Y2 and Z. J5 through J8 are pulled-up **5 V scope points**. Low input indicates alarm high at the corresponding scope point. J9 is a separate bench supply. This board shares a common return and has no field isolation. Leave the actual FB4 E− conductors parked. Keep EA4 separate from Pico pins.

The ideal switch [ngspice model](../../hardware/arc_one/cell/OW-EA4/alarm.cir) varies rail voltage, initial source level, capacitor, resistor corners and a simulated low or open input. The largest modeled trip delay was 704 µs. This omits real comparator behavior, wiring transients, hysteresis, output faults, supply loss and electromagnetic interference. A stuck high input or a missing output supply can hide an alarm. No safety function is credited.

### OW-SIM, B20 and S07

[Synthetic source schematic](../../hardware/arc_one/cell/OW-SIM/OW-SIM.pdf) · [Board and plots](../../hardware/arc_one/cell/OW-SIM/) · [B22 harness](../../hardware/arc_one/cell/OW-SIM/harness.csv) · [Drawings](../../cad/arc_one/bench/review.pdf) · [STEP and DXF](../../cad/arc_one/bench/)

OW-SIM and OW-LAT have matching connectors and different firmware. The [pattern source](../../firmware/pattern/pattern.c) uses the [Pico SDK PIO interface](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html) to generate a single synthetic stream on GP2–GP17 after a local USB test request. No hardware was flashed. The fixed waveform represents the saved 95-exposure example and an initial full ID of 100. It cannot synchronize a real camera. B20 locates the two board envelopes and eight spacers. Confirm connector orientation, common references, 3.3 V levels, startup states, conflict-free signal direction, cable loading, USB supply isolation and the recorder input firmware before considering a bench test. No other sources may drive the same lines. The two new board projects include review plots, pin tables, drills and parts lists. KiCad 10.0.9 reported a missing API schema at startup. Default exclusions and passive symbol pins limit its checks. No fabrication approval follows from those reports.

The [timing experiment](../results/integration/report.json) applies −100 to +100 ppm of relative clock error. A 25 ppm mismatch exceeds the existing 100 µs threshold by exposure index 13. The optional `clock` field in the latch survey specifies schema `openweld.clock.v1`, matching `run_id` and `serial`, a nonempty `instrument` name, a `closing` pair of tick and absolute nanoseconds, and two `checks` pairs. Gate time and closing edge set the period. Two other reference edges at 20–40% and 60–80% of the interval must agree within 20 µs. Extrapolation beyond the closing tick is rejected. The clock fit uses no profile timestamps. The example generator invents ideal reference edges for the timing experiment. The maximum absolute discrepancy after this synthetic fit was 8.332 µs. Actual independent clock measurement is missing. Do not infer the reference from the observations under test. Without the field, the original 10 µs tick assumption applies.

S07 is an open-ended scanner cover study with three mounting bosses aligned to the nominal sensor bores. No static positive-volume collision was found against the imported Arc One source at either lead. The 30 mm combined variant retains the original reference torch. The actual torch, collision device, optical cone, mounting face, heat removal, tolerances, material and cable clearance require further work. B20 and the prior drivetrain studies remain separate.

### Rebuild optional engineering files

Use the [pinned sources](../../hardware/arc_one/README.md), CadQuery, Matplotlib, CairoSVG, pdfunite, KiCad CLI and ngspice. These commands overwrite generated design files. The combined ZIP destination must be new.

```bash
python -m hardware.arc_one.cell.alarm
python -c 'from hardware.arc_one.cell.latch_board import build; build(True)'
python -c 'from hardware.arc_one.cell.review import review; review("OW-EA4"); review("OW-SIM")'
python -m tools.cell_package
python -m tools.fixture_study
python -m cad.arc_one.bench --combined OpenWeld-S07-cell.step.zip
python -m cad.arc_one.bench_sheet
# With PICO_SDK_PATH set and ARM compiler on PATH
cmake -S firmware/pattern -B build/pattern
cmake --build build/pattern
```

The next physical evidence needed outside welding is signed screw travel, payload and running torque, independent exposure timing and real encoder waveforms. The next design decisions depend on the exact scanner and torch options, protective architecture, site supply and cabinet constraints. The virtual PLC, visualizer and diagnostics have no authority over equipment.
