# Arc One pilot engineering package

**Engineering review only. No live motion or welding release.** This package covers the ten priorities for the Cartesian machine. The existing PAROL6 controller and its welding sequencer remain separate. The imported TIG power-stage designs with unresolved electrical errors are excluded from the proposed actuation path.

[Parts and open decisions](../../hardware/arc_one/pilot/bom.csv) · [Cabinet interfaces](../../hardware/arc_one/pilot/cabinet.svg) · [Physical validation register](../../hardware/arc_one/pilot/validation.csv) · [Replay viewer](../results/pilot/viewer.html)

## 1. Welding source and interface

The reference selection is the **Fronius iWave 300i DC automated package** with **RI FB PRO/i and RI MOD/i CC ProfiNet**. This assumes industrial TIG on stainless. The [automated iWave description](https://www.fronius.com/en/welding/products/robotic-welding/iwave-automated) and [robotics manual](https://manuals.fronius.com/html/4204260434/en-US.html) establish the platform. Confirm the regional variant, actual robot bundle, process licences, torch, cooling, start method and suitability for the original autogenous joint with Fronius before ordering. No assumption of compatibility with the earlier lift-arc trigger is made.

The selected interface needs a PROFINET IO controller. Duet and the USB Pico do not fill that role here. The implemented interface is a **read-only recording decoder**. It accepts a 40-byte Standard output image from the power source in documented byte order, after the PLC has removed transport headers. Confirm the layout and the 16-bit word order with a known capture. Advanced and Economy mappings are out of scope. See the [RI FB PRO/i manual, English pp. 60–82](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf#page=77) and [signal definitions](https://manuals.fronius.com/html/4204260227/en-US.html).

| Offsets, zero based | Interpretation in the review |
|---|---|
| Byte 0 bits 0 to 7 | Heartbeat, ready, warning, active process, current flow, arc or touch, main current, touch |
| Byte 1 bits 0, 1, 3 | Collision circuit OK, motion release, TIG electrode overload indication |
| Byte 2 bits 0 and 1 | Command or correction outside range |
| Bytes 8–9 and 10–11 | Unsigned voltage in hundredths of volts and current in tenths of amperes |
| Bytes 16–17 and 18–19 | Error and warning identifiers |

The audit accepts **only a steady main-current interval** in which the monitored signals are configured and expected. It flags even warnings and rejects gaps over 100 ms, lack of a heartbeat transition for over 750 ms, non-monotonic timestamps, missing expected flags or less than one second of data. These are review assumptions. A combined arc/touch bit can mean contact, and motion release can persist through post-flow. No single bit proves a weld. No safety output, start, reset, controller connection or command image exists in this adapter.

## 2. Sensor, software and calibration

**Micro-Epsilon LLT3000-25/BL** is the measurement candidate. The [30xx manual, pp. 22–24, 36 and 43](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf#page=22) lists 2,048 samples, a nominal 25 mm transverse field at 85 mm distance, and a 77.5–92.5 mm working range. The 405 nm version is a commercial module. This choice retains the [open camera and laser electronics](../../hardware/arc_one/electrical/README.md) as a separate development route. Published ambient light limits do not establish arc immunity. Confirm configuration, laser inhibition options, thermal limits and protection window with the manufacturer.

The [vendored SAM XL ROS 2 source](../../third_party/scancontrol/README.md) includes the driver, messages and description packages at [bd3d6a4](https://github.com/sam-xl/scancontrol/tree/bd3d6a4157977b28b0a7050e1004553c412e7c76), under Apache 2.0. ROS, Aravis and the manufacturer's Linux SDK are external dependencies. I inspected the source and tested the OpenWeld binary layout adapter with synthetic messages. The ROS driver was not built or connected. The vendor SDK, sensor and welder remain external components.

The [driver](../../third_party/scancontrol/micro_epsilon_scancontrol_driver/src/driver.cpp#L430) publishes metres and stamps the callback. Its final samples can be invalid. A failed transfer must be distinguished from an old buffer. The callback and conversion paths need independent checks on data validity, full-width acquisition and lost exposures before relying on physical data. Never substitute callback time for an exposure timestamp.

- Use the existing [groove setup](07-arc-one-tracking.md). In the pilot the grid covers 20.47 mm at 0.01 mm per sample. Interpolation does not improve optical resolution. The sensor frame, sign, reference distance and offset require physical calibration.
- The [adapter](../../openweld/tracking/pilot.py) accepts one unorganized 2048 × 1 PointCloud2 line per station. The x and z fields are FLOAT32 in metres. The code checks stride, endianness, field separation, working range, at least 1,946 usable returns, monotonic x, no gap above 0.05 mm and full coverage. Those gates are proposed for this trial. It converts distance to weldscan height units with the calibrated scale. Test independently for each surface and joint.
- The file begins with one JSON object containing `format` equal to `ow.scancontrol.1` and `calibration` with `serial`, `frame_id`, `height_units_per_mm` and `reference_z_mm`. Subsequent JSON lines contain the base64 point cloud, exposure ID, pose at exposure and time available. The [trial generator](../../tools/pilot_trial.py) is an executable example. The scanner identity and calibration are carried in the saved plan and compared on replay.
- For an existing ROS message use `registered_record(msg, serial=..., exposure_id=..., pose=..., received_s=...)` from the pilot module. The pose dictionary needs `exposure_id`, `capture_s`, `x_mm` and `y_mm`. A separate synchronized acquisition log must provide this association. IDs must be consecutive and clocks must match the tracking guide. Declared metadata cannot prove actual timing.

## 3. Adjustable sensor mount

![Mounting study](../../cad/arc_one/out/comparison.png)

[30 mm assembly](../../cad/arc_one/out/sensor-fit-30.step) · [60 mm assembly](../../cad/arc_one/out/sensor-fit-60.step) · [Plate DXF](../../cad/arc_one/out/OW-S01.dxf) · [Generator](../../cad/arc_one/mount.py)

The bracket uses a 6 mm plate with two sets of three scanner clearance holes and two 32.7 mm spacers. The mounting pattern follows the [instrument drawing](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf#page=43). The mounting face uses a flat interface. The coordinate origin is the centre of the bottom of the original nozzle envelope. Positive source STEP X is travel, Y is up, and Z is transverse. The nominal 85 mm optical distance assumes the nozzle datum coincides with the work plane. The actual work plane, TCP and replacement torch must be measured.

The generator checked two 6.5 mm carriage bores in the original STEP solid 1240 and screened each configuration against 1,257 bodies, followed by solid intersections for nearby candidates. Both static poses had zero positive-volume overlaps above 0.0001 mm³. The exported 21-solid STEP subsets include only the local torch and mount context. The orange block represents a conservative sensor body envelope. Fastener backing space, bosses, structural stiffness, positioning repeatability, the optical cone, cable bend radii, cooling, window and all swept movement remain unverified. No fabrication tolerances or loading approval are implied.

## 4. Motion correction and timing

An additional [LinuxCNC motion simulation](../../motion/README.md) now exercises the offset planner with both lead times. The independent [OW-ISO output PCB](../../hardware/arc_one/pilot/outputs/README.md) is bench-only. The [cabinet review](../../hardware/arc_one/pilot/cabinet/README.md) identifies a duplicate Y endstop configuration that blocks physical homing. The Duet and LinuxCNC paths are alternatives.

In [RepRapFirmware 3.5.4](https://github.com/Duet3D/RepRapFirmware/blob/0690b443365cab95abfb03db182718df672b3c5c/src/Movement/DDA.cpp#L1091), the routine that advances corrections into queued moves explicitly returns zero for axes other than Z. The proposed lateral strategy computes the next Y target before committing its segment. It does not rely on re-writing queued Y moves. [LinuxCNC external offsets](https://www.linuxcnc.org/docs/stable/html/motion/external-offsets.html) are a possible alternative if the controller architecture changes. No LinuxCNC hardware or HAL component is installed.

The simulated deadline is target arrival minus one station period minus a provisional 0.5 s queue horizon. Processing uses declared recording times. The horizon has not been measured on the Duet. The no-output simulator checks position, velocity, acceleration, lateness and correction size. Actual trajectory execution needs measured machine feedback, a bounded scheduler, queue observation and an independently validated response to stale data. The recorded replay uses the original carriage poses. It cannot verify that a motor followed the corrected target.

| Nominal lead at 3 mm/s | Age at torch arrival | Minimum modeled queue margin | Additional shift at an assumed 0.01 mm/s |
|---|---:|---:|---:|
| [30 mm](../results/pilot/results-30.json) | 10 s | 9.127 s | 0.10 mm |
| [60 mm](../results/pilot/results.json) | 20 s | 19.127 s | 0.20 mm |

Try 30 mm first in an unpowered fit study. The shorter delay helps only if heat, clearance and optical visibility permit it. The original 4 mm simulated lead does not represent this assembly. The last part of the seam can deform after measurement. Validate this against independent metrology.

## 5. Feedback PCB and firmware

[OW-MON A schematic](../../hardware/arc_one/pilot/monitor/OW-MON.pdf) · [Copper layers](../../hardware/arc_one/pilot/monitor/layout.pdf) · [Project](../../hardware/arc_one/pilot/monitor/) · [Firmware](../../firmware/monitor/)

OW-MON is a two-layer 56 × 61 mm USB Pico carrier for seven active-low status signals. It routes only J8 logic-side signals from two TaktFlow boards. J1 and J2 use separate [harnesses](../../hardware/arc_one/pilot/monitor/harness.csv). J3.1 corresponds to Pico physical pin 1 and J4.1 to pin 40. The two ground returns join via the Pico. The 3V3 output is shared. Confirm the current budget, socket and harness orientation against the [Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf) and actual components. No field voltage, actuator or weld circuitry belongs on this carrier. Use a disconnected low-voltage test fixture for evaluation.

The [DRC](../../hardware/arc_one/pilot/monitor/drc.rpt) and [ERC](../../hardware/arc_one/pilot/monitor/erc.rpt) reports from KiCad CLI 10.0.9 show zero violations, zero unrouted connections and zero schematic parity findings under the recorded checks. A relocatable KiCad installation logged a missing system API schema at startup. The CLI completed both reports. Default exclusions and unverified mechanical fits still apply. The monitor schematic, PCB and local libraries can be regenerated with `generate.py`. Back up manual changes before regenerating.

The monitor firmware publishes USB lines `OWMON1,sequence,uptime_us,active_mask`. Bits 0–6 correspond to SAFE_FB, KEY_LIVE, DOOR, GAS, FUME, K1_FB and K2_FB. It has no command parser. Its nominal sleep is 20 ms. USB traffic can delay delivery. The build linked with GNU Arm 10.3.1, [Pico SDK 1.1.2](https://github.com/raspberrypi/pico-sdk/tree/afc10f3599c27147a6f34781b7102d86f58aa5f6) and its pinned TinyUSB dependency. Set PICO_SDK_PATH to a local SDK with TinyUSB and use `cmake -S firmware/monitor -B build/monitor` then `cmake --build build/monitor`. No board was flashed. The WIS actuator controller is still a separate design.

## 6–7. Safeguards and cabinet

The [editable cabinet diagram](../../hardware/arc_one/pilot/cabinet.dot) describes intended interfaces. It has no energization instructions. The [validation register](../../hardware/arc_one/pilot/validation.csv) identifies missing evidence for each physical gate. Determine protective functions independently of the USB monitor, host software and ordinary fieldbus. Address emergency and guard stops, Z-axis load retention, isolation of arc and laser energy, restart prevention, extraction, shielding, bonding, EMC and protective devices. Select final devices after the site hazard analysis and stop-time measurements. Cabinet terminals, power sizing, distribution, safety logic and commissioning remain open.

Review [ISO 13849-1](https://www.iso.org/standard/73481.html), [IEC 60204-1](https://webstore.iec.ch/en/publication/26036), [OSHA welding hazards](https://www.osha.gov/welding-cutting-brazing/hazards-solutions/) and [laser hazards](https://www.osha.gov/laser-hazards/hazards) with the responsible integrator for the applicable jurisdiction. No performance level or certification is claimed.

## 8–10. Image quality, review and prototype tests

Open [viewer.html](../results/pilot/viewer.html) in a browser. The embedded example uses 60 mm lead. It compares plan, measurement and simulated target and lets you vary post-exposure drift. It also opens a corrected OpenWeld replay JSON locally. The two-position trials use a synthetic V, 8.5 mm wide and 1.5 mm deep on an idealized sample. This is a different geometry from the 1 mm sheet zero-gap reference joint. The clean simulation's roughly 0.005 mm RMS is an algorithm result. It is not a scanner or machine accuracy claim. The independent [previous glare trials](../results/tracking_trials.json) and [profile checks](../results/tracking_profiles.json) still apply. Arc-glare robustness, actual welding and zero-gap tracking remain unproven.

From the project root, after installing the tracking extra, use new destinations for each run.

```bash
pip install -e ".[tracking]"
python tools/pilot_trial.py tracking_runs/check-30 --lead 30
python tools/pilot_trial.py tracking_runs/check-60 --lead 60
d=tracking_runs/check-30
openweld track scan --setup "$d/setup.json" --scancontrol --input "$d/scan.jsonl.gz" --out "$d/new-plan.json"
openweld track replay --plan "$d/new-plan.json" --scancontrol --input "$d/follow.jsonl.gz" --out "$d/new-review.json"
openweld track audit-ri --word-order big --input "$d/ri.jsonl" --out "$d/new-ri.json"
```

The sample RI file is a separate synthetic 1.5 s decoder test with time_s and hex per line. Its big-endian word choice is a test vector. It is not correlated with the seam recording. No physical tests in the register have been signed off.
