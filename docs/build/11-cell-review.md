# OpenWeld cell engineering review

See the [streaming and fixture update](12-streaming-station.md) for the later ROS 2 trial, encoder candidate, fixture and power schedule changes.

**No machine release.** LinuxCNC with a Mesa 7I95T is the selected development architecture. It can reserve Y and Z planner capacity for external corrections. The existing Duet setup is retained for comparison. No dual-controller arrangement is proposed. The [legacy homing hold](../../hardware/arc_one/pilot/cabinet/README.md) remains in force. Software, board design and an equipment choice do not establish physical weld quality.

[Combined STEP and rendering](../../cad/arc_one/README.md) · [Receiver and supervisor boards](../../hardware/arc_one/cell/README.md) · [Interface drawings](../../hardware/arc_one/cell/interfaces.pdf) · [Review console](../results/metric/console.html) · [36-priority ledger](../results/priorities.csv)

## Motion and process control

The [Mesa 7I95T manual, v1.1](https://forum.linuxcnc.org/media/kunena/attachments/38637/7i95tman.pdf) describes six differential encoder interfaces and six step/direction channels. LinuxCNC [v2.9.4 source](https://github.com/LinuxCNC/linuxcnc/blob/b8ccac8f835c0610233fdf799255c63f2b9738ac/src/hal/drivers/mesa-hostmot2/hm2_eth.c#L1288) identifies the 7I95T. A dedicated host NIC is reserved for motion. Keep profile acquisition and PLC traffic separate from that path. The [LinuxCNC offset mechanism](https://www.linuxcnc.org/docs/stable/html/motion/external-offsets.html) is why this design differs from the original Duet proposal. The existing HAL Y component is still for simulation only.

[LC-01 through LC-06](../../hardware/arc_one/cell/interfaces.csv) allocate X, Y1, Y2 and Z to four distinct channels and show the separate recorder fixture, process data and protection functions. These sheets supersede the Duet maps for the proposed revision only. Physical encoder references, scaling, dual-Y squaring, motion feedback timing and safe stopping are open.

**Drive matching is on hold.** The Mesa manual specifies a 4 V minimum high and a 1 V maximum low at the stated 10 mA conditions. The [Leadshine EM542S manual, section 3.1](https://www.leadshine.com/upfiles/downloads/38ca2ca53b17e368fe8406e9d8b1b426_1650880166787.pdf#page=5) gives 4.5–5 V or 24 V high and 0–0.5 V low. Those specifications alone do not guarantee direct operation at the installed load. Confirm differential input current, voltage, direction timing, isolation, signal conditioning and actual motor ratings. Do not treat ordinary enable signals as safety-rated torque removal.

The process candidate is a [Siemens CPU 1214C](https://sieportal.siemens.com/en-se/products-services/detail/6ES72141AG400XB0) with an approved [Fronius RI FB PRO/i PROFINET configuration](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf). It needs a compatible device description, process image, licences and OEM commissioning. The [iWave Robotics manual](https://manuals.fronius.com/html/4204260434/en-US.html) describes TTBi torch and CrashBox options. These remain candidates pending actual mounting geometry, coolant, load, crash and timing evidence. The CAD still contains the original Arc One torch. The software decodes saved feedback. It does not run a PLC or issue weld commands.

## Power and safeguarding

[Power schedule](../../hardware/arc_one/cell/power.csv) · [Functional requirements and owners](../../hardware/arc_one/cell/functions.csv) · [Outstanding physical evidence](../../hardware/arc_one/pilot/validation.csv)

The [NDR-120-24](https://www.meanwell.com/Upload/PDF/NDR-120/NDR-120-SPEC.PDF) is a 24 V, 5 A auxiliary candidate. The [LLT3000](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf#page=24) nominal 24 V allocation is 0.5 A. The 7I95T board without external load is budgeted separately at 5 V and 0.5 A. Four ISO1430 receivers use the [TI test conditions in sections 6.11 and 6.12](https://www.ti.com/lit/ds/symlink/iso1430.pdf) for a provisional 14.8 mA logic and 18 mA field allocation. These are partial figures. Interconnects, external loads, sensor inrush, conversion losses and derating remain open. No supply margin or site capacity can be inferred from a missing load.

The [Pilz PNOZ m B0](https://www.pilz.com/en-US/eshop/product/772100) is a safety controller candidate only. The base unit alone does not address all functions. Establish risk reduction requirements for each hazard, the required safe states, control categories, detection and stopping times, guard locking, brake performance under loss of energy, final device feedback, ventilation run-on and restart prevention. The protective path must be independent of ordinary software. Verify energy isolation and maintenance procedures with the responsible site engineer.

Review the scope of [ISO 13849-1](https://www.iso.org/standard/73481.html), [IEC 60204-1](https://webstore.iec.ch/en/publication/26037), [IEC 60974-1](https://webstore.iec.ch/en/publication/64782), [IEC 60974-10](https://webstore.iec.ch/en/publication/62275), [robot integration guidance](https://www.osha.gov/otm/section-4-safety-hazards/chapter-4) and [welding hazards](https://www.osha.gov/welding-cutting-brazing/hazards-solutions/) for the actual installation. Confirm local requirements. No performance level, conformity, cabinet wire sizing or final circuits have been established. Country, service, earthing system, fault current, loads, protective devices, heat rise and exact hardware remain unknown.

### Offline stop evidence review

```bash
python -m tools.stop_review hardware/arc_one/cell/example-stop.csv hardware/arc_one/cell/example-synthetic-only.json
```

The example is invented to exercise the parser. Never reuse its numerical thresholds as site criteria. This tool examines one stop demand in the middle of an active recording. It checks ordered samples, an asserted demand, de-energized indications, Z restraint, observed displacement and a separate reset after release. It also checks a post-reset interval with no start request. It reports a sampled time interval from the preceding sample and the largest sampled Euclidean displacement. The inputs must come from independently validated instrumentation. There is no evidence about movement between samples, instrument latency, failure of the instrumentation itself, total path length or independent circuit integrity. A clean record never authorizes release.

## Joint and height experiments

Open [console.html](../results/metric/console.html) locally. The console contains five example jobs. Select a job, move the station slider, play a pass, inspect Y and Z, export CSV or import a metric review. Fault trials and the commissioning register use saved data. Playback is for inspection and is not synchronized to the native servo cycle.

```bash
pip install -e ".[tracking]"
openweld track metric --input docs/results/metric/fillet.json.gz --out fillet-review.json
make -C motion test
python -m tools.metric_motion fillet-review.json
```

For two registered fixed-height [scanCONTROL recordings](09-arc-one-pilot.md) use the following form. Both recordings must contain the same 95 stations, with flat material at both ends.

```bash
openweld track metric --setup setup.json --joint groove --input before.jsonl.gz --follow second.jsonl.gz --out review.json
```

The [metric format](../../openweld/tracking/metric.py) accepts gzip or plain JSON. The root has schema `openweld.metric.v1`, joint, lead_mm, scan and follow. Each pass has 95 sequential records. The record includes zero-based id, capture_s, ready_s, x_mm at exposure, transverse origin y_mm, height origin z_mm and 601 height_mm readings at Y offsets from −6 to +6 mm inclusive in 0.02 mm intervals. Intensity mode also expects 2,048 normalized intensities across the same span. A positive height is above the calibrated reference. The track is single-valued along increasing X, starting at nominal X = 143 mm with 1 mm spacing at 3 mm/s. Measured origins and registered scanner poses must be supplied externally.

| Joint mode | Estimated feature | Important limitation |
|---|---|---|
| groove | Intersection of two walls below approximately planar shoulders | Requires both shoulders inside the crop |
| fillet | Concave intersection of two inclined faces | Requires a bisector view and slopes near ±1 |
| corner | Convex intersection of two inclined faces | Same orientation limitation |
| lap | Dominant step and lower-side height | Designed for an abrupt, resolved step |
| contrast | Visible dark stripe on a flat bright surface | Requires separate registered intensity. No detection of an invisible zero-gap joint |

The algorithm requires two or more flat stations before and after the seam, one contiguous feature and repeatable boundaries. It rejects missing or late data, inconsistent walls, large jumps and out-of-model returns. A median filter suppresses isolated outliers. It cannot reliably identify glare, weld pools or tacks by cause. It rejects the tested obstruction without bridging the gap.

The second pass computes bounded Y and Z offsets, including a simulated arrival deadline. The [standalone C model](../../motion/sim/metric.c) interpolates these with cubic smooth steps and advances the same LinuxCNC per-axis planners on a 1 ms virtual clock. It assumes a 1 mm approach. The planner-only check excludes physical axis lag, synchronization error and vertical collision hazards. The Y-only HAL component is unchanged. No live Z correction exists. A geometric feature position is not a torch TCP or arc-length setpoint.

[Three-seed synthetic results](../results/metric/results.json) cover 261 stations per mode. [Planner reproduction](../results/metric/planner.json) compares the computed target with the simulated axis planner. Neither report establishes physical tolerance. The additional algorithms have not been qualified on real arc-on data. Use new target directories for independent fixtures. The commands below reproduce the committed examples and overwrite their generated files.

```bash
python -m tools.metric_trials docs/results/metric
python -m tools.metric_motion docs/results/metric/*-review.json > docs/results/metric/planner.json
python -m tools.build_console
```

## Equipment and pricing

[Equipment register](../../hardware/arc_one/cell/equipment.csv) · [Board component roll-up](../../hardware/arc_one/cell/board-bom.csv) · [Partial totals](../../hardware/arc_one/cell/summary.json)

The 58 equipment lines separate the cell, custom mechanical parts and bench fixtures. The 63 board lines include reference designators, quantities and unpopulated parts. The equipment register treats the original gantry as one assembly. Reconcile its purchased parts, fasteners, cabling, local fabrication, terminal sets, wiring labour and enclosure hardware before ordering. The mechanics are not a complete vendor BOM.

Indicative prices excluding VAT on the review date are €318.49 for a [Mesa 7I95T](https://www.welectron.com/Mesa-Electronics-7i95T-6-Axis-STEP-DIR-Encoder-Ethernet-Controller_1), €1,260.50 for a [Pilz base](https://www.demir-int.com/en/manufacturer/pilz/plc-processors/496465/pilz-pnoz-m-b0-ident.no.-772100) and €4.03 each for two [Pico H boards](https://www.welectron.com/Raspberry-Pi-Pico-H). The [later drive study](13-drive-bench.md) adds two priced lines. The partial sum cannot estimate machine cost. Availability, authorization, delivery and configuration remain unverified. Enter actual net quotations and load data in equipment.csv and power.csv, then run `python -m tools.cell_package` with CairoSVG and pdfunite to regenerate the summaries and interface drawings. No purchase was made.
