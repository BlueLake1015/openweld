# Streaming seam tracking and coupon fixture

**Engineering review only. The commissioning hold remains in effect.** The Arc One XYZ development branch now receives ROS 2 profiles in a running process and computes a correction for each visible station. Only the simulator consumes those corrections. The physical scanner, machine, field wiring and welding process remain untested.

| Review item | Files |
|---|---|
| Streaming observations | [Subscriber](../../openweld/tracking/shadow.py) · [Paired trial](../../tools/ros_trial.py) · [Test results](../results/shadow/results.json) |
| Y/Z diagnostic model | [LinuxCNC component](../../motion/linuxcnc/ow_shadow.comp) · [Shared logic](../../motion/linuxcnc/ow_pair.h) · [C simulator](../../motion/sim/shadow.c) |
| Linear feedback and home contacts | [KiCad project](../../hardware/arc_one/cell/OW-FB4/) · [Schematic PDF](../../hardware/arc_one/cell/OW-FB4/OW-FB4.pdf) · [Pin list](../../hardware/arc_one/cell/OW-FB4/pins.csv) |
| Coupon fixture | [Drawings](../../cad/arc_one/station/station-review.pdf) · [STEP](../../cad/arc_one/station/OW-F10.step) · [Individual STEP and DXF files](../../cad/arc_one/station/) |
| Encoder bracket | [E10 study](../../cad/arc_one/station/OW-E10.step) · [Plate](../../cad/arc_one/station/E10.step) · [DXF](../../cad/arc_one/station/E10.dxf) |
| Procurement | [Equipment](../../hardware/arc_one/cell/equipment.csv) · [Blank dimensions](../../cad/arc_one/station/blanks.csv) · [Partial loads](../../hardware/arc_one/cell/power.csv) |

## Reproduce the test

From a repository checkout with Python tracking dependencies installed, run the following to replay the saved events. This requires a C11 compiler and Make. No ROS installation is needed for replay.

```bash
make -C motion test
python -m tools.shadow_motion docs/results/shadow/scan.json.gz < docs/results/shadow/follow.jsonl
python -m tools.shadow_motion docs/results/shadow/scan.json.gz --fault skew < docs/results/shadow/follow.jsonl
python -m pytest tests/test_shadow.py
```

For the two-way loopback, use an isolated ROS 2 environment where the same Python interpreter imports `rclpy`, `sensor_msgs`, `std_msgs` and OpenWeld. The recorded trial used Jazzy, Cyclone DDS, Python 3.12 and Ubuntu 24.04. The test publishes only synthetic data on local test topics and writes to a new directory. Allow about 65 seconds.

```bash
mkdir -p tracking_runs
python -m tools.ros_trial tracking_runs/ros-pair
```

1. The fixture process generates 95 synthetic transverse profiles with four flat stations at either end. Every third of a second it publishes a 2,048-point cloud and a separate exposure record.
2. A second process checks both messages, calibrates the cloud, crops the central 12 mm and validates the baseline. The next pass introduces a shift of +0.12 mm Y and +0.06 mm Z.
3. During the second pass the C process reports its virtual carriage position before each observation. The synthetic profile changes with that position. The subscriber streams an event to standard output immediately after each pair. The model accepts one Y/Z correction per station, applies it at the corresponding X and supplies the next simulated pose. The last correction holds through the exit margin.
4. The trial compares the streamed result against independent replay of the same events. Six additional replays inject frame loss, a vertical correction jump, an offset limit, Y skew, Z following error and stale encoder data. A fault latches both diagnostic outputs at the last accepted counts. It cannot stop a machine.

The [saved run](../results/shadow/results.json) matched 190 pairs and generated 87 targets. Peak differences between the estimated correction and the injected shift were about 0.024 mm Y and 0.012 mm Z. These include the initial filter transient. Timing includes local transport and processing from an invented exposure instant. The model advances a virtual 1 ms clock, assumes 10 ms first-order lag and rounds the carriage position to 0.001 mm. It applies only the correction relative to a flat nominal path. It omits full baseline traversal, independent dual-drive dynamics, host scheduling deadlines, sensor noise under arc light and thermal motion. Replaying a fault against the saved inputs does not reproduce physical stopping.

The optional `make -C motion hal-check` builds both HAL wrappers without installing them. The connected trial runs the shared C logic and LinuxCNC axis planners with memory-backed pins. It does not load a HAL session. Sequence zero initializes the pass, followed by one-based sequences 1 to 95. Both corrections share a sequence and acknowledgement. The simulated heartbeat runs independently. The 0.0025 mm offset count scale is separate from the proposed encoder resolution. The Z limit is ±0.75 mm with a 0.15 mm step bound. The Y limits are ±1.25 mm and 0.25 mm per station. These values and the 0.05 mm discrepancy thresholds are test assumptions.

## Observation interface

`openweld track shadow` accepts a JSON setup, run ID and output path. Supply a completed scan with `--baseline` for the follow pass. The [example setup](../results/shadow/config.json) is synthetic. Use a unique run ID per pass. The command subscribes to two reliable topics with depth two. It never requests a sensor setting, actuates a laser, or sends a controller or welder command.

```bash
openweld track shadow --help
# For an existing isolated publisher supplying both topics and its corresponding config
openweld track shadow --config config.json --run-id scan --out scan.json > scan.jsonl
openweld track shadow --config config.json --run-id follow --baseline scan.json --out follow.json > follow.jsonl
```

The subscriber expects one pair in flight. Either half can arrive first. Both share the exact ROS callback timestamp in nanoseconds. The [SAM XL driver](../../third_party/scancontrol/micro_epsilon_scancontrol_driver/src/driver.cpp) timestamps its callback and does not provide an exposure identity in the cloud. It can reuse a previous buffer after a size mismatch and does not check the conversion status in the published path. That driver alone cannot supply this contract. The SDK and sensor were unavailable. Before real acquisition, reject invalid buffers at source, obtain a validated profile counter and exposure time, and associate them with independent encoder latches on a common timebase. Matching by arrival order would hide dropped frames.

| Input | Required content |
|---|---|
| `--cloud` defaults to `/openweld/cloud` | ROS `sensor_msgs/msg/PointCloud2`, calibrated frame, full-width FLOAT32 x and z in metres. Only transverse height modes are supported. |
| `--witness` defaults to `/openweld/witness` | ROS `std_msgs/msg/String` containing one JSON object. See [pair generator](../../tools/ros_trial.py) for the complete example. |
| Identity | `schema` = `openweld.witness.v1`, `run_id`, `serial`, `id` 0 through 94, consecutive unsigned `exposure_id`, boolean `valid` true. |
| Time and data | `capture_ns` at exposure and `stamp_ns` at callback, both Unix epoch nanoseconds. `payload_sha256` is the lowercase digest of the exact raw cloud data bytes. It checks association only. The source must establish the genuine exposure and device identity. |
| Pose | `x_mm`, `y1_mm`, `y2_mm` and `z_mm` are already registered at exposure. Both Y scales must share a common origin and sign. Z denotes the height origin for the calibrated measurement. |

The pilot expects X = 143 + station − lead in millimetres, a 30 or 60 mm lead, and 3 mm/s. The first pair has a ten-second startup timeout. Subsequent pairs must arrive within 0.5 s of prior processing. The receiver rejects late or reversed timestamps, duplicate inputs, mismatched identities, skew and invalid geometry. Processing must finish within 100 ms of the reported exposure. The final JSON appears only after a complete pass. Discard streamed events on any nonzero exit. The saved files retain the cropped heights and witnesses. Original cloud bytes are not retained, so preserve raw messages separately for metrology. The [follow review](../results/shadow/follow.json.gz) can be decompressed and imported into the [offline console](../results/metric/console.html).

## Feedback wiring study

[OW-FB4](../../hardware/arc_one/cell/OW-FB4/OW-FB4.kicad_sch) details the earlier LC-02 assignments for CNC1. The study uses four Renishaw QUANTiC digital optical readheads, **resolution code X**, **connector code D**. Confirm the full order code, clocked output, reference mark, alarm options, mating connector orientation, cable length and environment before selection. The vendor gives IP40 for this family. A protective arrangement and contamination test are still needed. The [Renishaw installation guide](https://www.renishaw.com/media/pdf/en/a9a92d2f1ad04fd9b7ce46e874868806.pdf) covers geometry on pages 11–12, digital connector options on page 30 and termination, resolution and electrical ratings on pages 34–38.

| Axis | D15 pins 14/6, 13/5, 12/4 carry A±, B±, index± | Reference input |
|---|---|---|
| X | CNC1 TB1 pins 1/2, 4/5, 7/8 | TB6.1 |
| Y1 | CNC1 TB1 pins 9/10, 12/13, 15/16 | TB6.2 |
| Y2 | CNC1 TB1 pins 17/18, 20/21, 23/24 | TB6.4 |
| Z | CNC1 TB2 pins 1/2, 4/5, 7/8 | TB6.5 |

The [Mesa 7I95T manual](https://forum.linuxcnc.org/media/kunena/attachments/38637/7i95tman.pdf) identifies the encoder and isolated input banks on pages 8, 9 and 13. Verify differential mode, loading, termination, count rate, direction, index and dual-Y switch pairing. The proposed field branches supply the readheads separately, and the Mesa encoder power pins remain unconnected. The 5 V schedule combines a controller budget with four typical digital loads. The 1.3 A subtotal cannot establish supply sizing. The alarm lines end at parked terminals. No alarm receiver is implemented. Home contacts are proposed as normally closed. A broken wire can resemble a switch opening. These inputs provide no independent protection.

The schematic uses passive port symbols and logical distribution boundaries. ERC and 128 pin comparisons check connectivity, with independent tests for the D15 mapping and the 16 earlier LC-02 signal rows. Terminal hardware, branch protection, shield installation, cable schedule, alarm interface, home switches and power distribution remain open. No drive, mains or safety circuit is released. Regenerate with KiCad CLI using `python -m hardware.arc_one.cell.measurement`. The [equipment list](../../hardware/arc_one/cell/equipment.csv) now includes the scale, bracket, harness boundaries and fixture. The [drive and recorder update](13-drive-bench.md) revises the quantities and prices.

## Fixture and encoder geometry

![Coupon fixture drawing](../../cad/arc_one/station/fixture.png)

F10 replaces the raised substrate at zero-based source solid 1071. It also replaces the calibration gauge and riser from the earlier cell layout. Do not stack them. The 94 mm pass is centred between two 100 × 50 × 1 mm coupons. The reference assembly remains in its source pose. The translated study aligns only the torch and head envelopes with the fixture. The CAD and tracking frames still need a measured transform. **The streaming experiment uses a visible V-groove. The square-butt fixture does not establish detection of an unmarked zero-gap seam.**

The [fit report](../../cad/arc_one/station/fit.json) checks static intersections of the new fixture against the other 1,256 source solids. Conservative moving boxes cover the original torch group and added head at both leads across the pass plus lead distance, with ±5 mm transverse and ±2 mm vertical allowances. The nominal nozzle gap is 3 mm in this study. No box candidates were found. Fasteners, cable motion, the final TIG torch, machine-wide articulation, stop travel and material distortion are outside the calculation. The DXFs are top-face projections. They omit hidden features and depths. Use the paired drawings and STEP geometry for review.

E10 is a separate adjustable interface concept. Its 180 mm scale example is for the bench only. The four installed lengths in the equipment list are estimates based on reference travel plus 40 mm. Axis-specific adapter geometry, full travel, stiffness and cable protection remain open.

With the pinned [Arc One files](../../hardware/arc_one/README.md), CadQuery, CairoSVG and matplotlib available, regenerate the studies from the repository root. The optional combined export requires a new destination. Its STEP round trip contains 1,300 solids.

```bash
python -m cad.arc_one.station --combined OpenWeld-F10-cell.step.zip
python -m cad.arc_one.station_sheet
```

The [commissioning register](../../hardware/arc_one/pilot/validation.csv) remains open. Next evidence includes a synchronized arc-off exposure trace, independent fixture metrology, a qualified electrical and safeguarding review, measured following and stopping behavior and held-out arc-on joint data. No machine was operated.
