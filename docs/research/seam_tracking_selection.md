# Seam tracking for OpenWeld's zero-gap TIG joint

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

Reviewed 2026-12-21 · [Reference job](../../programs/butt_joint_100mm.yaml) · Earlier 14-project comparison

**Product selection update.** The [combined tracking and hardware audit](tracking_audit/README.md) found no qualifying product base. The options below are individual components and commercial benchmarks.

**Keep OpenWeld in dry-run development.** I found no maintained, openly licensed project that demonstrates both pre-weld seam measurement and live lateral correction during a physical arc weld, with evidence of a safe response to tracking loss. No candidate justified replacing the current arm or buying a sensor on the strength of its repository.

- **For open-source development**, use [weldscan](https://github.com/joshkaura/Robotics-Research/tree/d7f525d8baf1b440f93126b8ea34fb955e338529) as a reproducible baseline for laser profiles, calibration and simulated feedback. Its detector assumes two groove walls. It needs a different sensing method for the current joint.
- **For an industrial trial with an open Python client**, evaluate [FAIRINO](https://github.com/FAIR-INNOVATION/fairino-python-sdk/tree/ac543e974e9a622ee22f3b1a86242ba09d64c7cc) with a compatible zero-gap sensor. Both workflows are documented. The controller performs the correction outside the open SDK. This would require another robot and controller.
- **For a commercial comparison on the exact joint type**, [Yaskawa MOTOSense 3.0](https://www.yaskawa.co.uk/robotics/hardware-accessories/productdetail/product/motosense-3.0_12034) explicitly lists zero-gap butt sensing, stainless steel, TIG, scanning and real-time following. These are vendor claims. Use the same coupon test for either supplier.

## What counts as a match

Offline seam tracking here means measuring the actual joint before ignition, transforming it into a robot path and replaying that path. CAD offline programming generates a nominal path and is useful separately. Online tracking means new sensor observations change the torch's lateral position as the arc travels. Height control alone, logging under an arc and following prerecorded waypoints each leave that requirement open.

[OW-JOB-001](../../programs/butt_joint_100mm.yaml) specifies two 1 mm AISI 304 sheets with a flush, zero-gap square butt seam and 94 mm of travel. The [sequencer](../../openweld/sequencer.py#L341-L402) probes height at the ends, computes a corrected line and submits one linear travel move. A line laser measuring height alone may see a flat surface all the way across this joint. A camera that also measures surface contrast is worth testing before any motion integration. Physical results are [still pending](../results/physical_results.md).

## Evidence behind the shortlist

| Project | Evidence for the two modes | Deployment decision |
|---|---|---|
| [weldscan](https://github.com/joshkaura/Robotics-Research/blob/d7f525d8baf1b440f93126b8ea34fb955e338529/LICENSE) · MIT | Processes real profiles offline. The [feedback loop](https://github.com/joshkaura/Robotics-Research/blob/d7f525d8baf1b440f93126b8ea34fb955e338529/src/weldscan/tracking.py#L29-L49) moves a simulated torch with a synthetic sensor directly over it. | Best reusable experiment for both stages. [Tracking code added November 27, 2026](https://github.com/joshkaura/Robotics-Research/commit/ec55a5c032b4781d9e0eb32647d5ebb17d620319). Short maintenance history. No live sensor, look-ahead compensation, robot driver or welder interface in that loop. |
| [qtwelding](https://github.com/qubo188612/qtwelding/tree/22f6c34eeacfb18e23e3d57354e1243f211d8013) + [mysunny](https://github.com/qubo188612/mysunny/tree/d02215e9d1760151bbd6ea5f567508e88adf085c) | Closest public implementation. [Converts saved scans to weld points](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L3079-L3121) and has a separate [live loop](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7634-L7733) that requests arc start, filters buffered points, commands motion and ingests new measurements. | Reference only. No open licence found for the host, no verified tracked weld, last host commit January 2024 and sensor commit November 2023. See fault finding below. |
| [FAIRINO Python SDK](https://github.com/FAIR-INNOVATION/fairino-python-sdk/blob/ac543e974e9a622ee22f3b1a86242ba09d64c7cc/LICENSE) · Apache-2.0 client | Separate [pre-scan and replay](https://fairino-doc-en.readthedocs.io/4.0.2/CobotsManual/robot_peripherals.html#laser-trajectory-recording-trajectory-replay) and [tracking after arc start](https://fairino-doc-en.readthedocs.io/4.0.2/CobotsManual/robot_peripherals.html#laser-seam-finding-tracking) programs in the controller manual. | Best hybrid trial candidate. No independent tracking-error data verified for this joint. The manual describes separate modes. Require a demonstration if both must run on the same pass. |
| [RPI Convergent Manufacturing WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md#L84-L95) | Demonstrated metal deposition. Feedback uses scanned height and a deposition model to flatten layers. | Strong physical process reference. Its high score in the earlier report does not establish lateral joint following. No core licence found. |
| [hold_and_weld](https://github.com/silanus23/hold_and_weld/tree/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30) · Apache-2.0 | Extracts seams from CAD or meshes and plans motions. [Hardware validation remains future work](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/ROADMAP.md#L25-L30). | Best fit here if offline means CAD programming. No live measured correction demonstrated. |
| [thillRobot](https://github.com/thillRobot/laser-tracking-weld-seams/blob/4e7f57668d154d819d98df2e74ca7102f582ad27/src/laser_tracking.cpp#L327-L371) · GPL-3.0 | Processes saved GMAW stripe images, including arc frames. [Input is image files](https://github.com/thillRobot/laser-tracking-weld-seams/blob/4e7f57668d154d819d98df2e74ca7102f582ad27/src/laser_tracking.cpp#L477-L484). | Useful arc-noise data. No live motion loop in this program. |

I also checked the earlier search's Gitee gap using Chinese terms including 焊缝跟踪, 焊缝追踪, 焊接机器人 and 电弧跟踪. [EZAxis6](https://gitee.com/openez/ezaxis6) calls its 3D demo offline and its connection to the motion backend online. Its TRACK example lists taught motion and I/O. [qixuanRobot](https://gitee.com/liuyelei/qixuan-robot) describes point-cloud scanning and robot script generation. Neither description established in-arc sensor correction. [RosieOS's public executor](https://github.com/advanced-metal-research/RosieOS-public/blob/edd2a5a1d3374ff51ccd559316e98199f9c72cb9/motion-server/joint-trajectory/v1/src/rt_control_executor.hpp#L150-L157) still rejects torch-on samples.

### Correction to the earlier qtwelding assessment

The previous report credited the excessive-distance check with turning the arc off. In the inspected version the [error returns immediately](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7684-L7693), bypassing the [normal arc-off command](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7761-L7766). The [caller](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/process1_scanbeforetrace.cpp#L151-L171) invokes a [robot stop command](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7832-L7844). This path does not establish what happens to welder output on hardware. Treat arc shutdown on that fault as unverified.

## Reproduced weldscan results

Linux, Python 3.15.3, upstream frozen dependencies, commit `d7f525d8`. All 21 upstream tests passed. I ran only offline software and simulations. No robot, welder or live sensor was connected.

| Input | Observed result | Interpretation |
|---|---|---|
| Recorded `lds_scan1.csv` | 200/200 finite roots, 10.5% missing samples | No ground truth or physical scale. This measures output coverage. |
| Recorded `lds_scan2.csv` | 0/100 finite roots, 52.0% missing samples | Complete loss of detection on a second recording. The missing-sample rate alone does not establish the cause. |
| Simulated wandering V-groove, three seeds | Mean RMS lateral error 3.334 mm without feedback, 0.144 mm with RANSAC and no reflections, 0.207 mm with moderate reflections | Synthetic scale of 0.025 mm per index. The mean of the three per-run peak errors with moderate reflections was 1.204 mm. These figures cannot qualify a physical weld. |

I then set the [upstream synthetic generator](https://github.com/joshkaura/Robotics-Research/blob/d7f525d8baf1b440f93126b8ea34fb955e338529/src/weldscan/synthetic.py#L6-L31) to zero groove depth as a negative control. Tilt, noise and dropouts remain. This is a test of the detector when height carries no groove information, not a physical sensor model for stainless steel.

| Finite root estimates per 100 synthetic profiles | No reflections | Moderate | Heavy |
|---|---:|---:|---:|
| V-groove, depth 150 in generator units | 100 | 100 | 100 |
| No groove, depth 0 | 0 | 26 | 70 |

A finite output by itself is insufficient to authorize motion. The detector can report a plausible seam where reflections supply the only apparent edges.

<details>
<summary>Reproduce the checks in a separate directory with Git and uv</summary>

```bash
git clone https://github.com/joshkaura/Robotics-Research.git weldscan
cd weldscan
git checkout --detach d7f525d8baf1b440f93126b8ea34fb955e338529
uv sync --frozen --extra learn --python 3.15.3
.venv/bin/pytest -q
.venv/bin/weldscan track --out runs
.venv/bin/python - <<'PY'
import numpy as np
from weldscan.profiles import analyse_profile, analyse_scans, load_profiles
from weldscan.synthetic import make_profile

for name in ("lds_scan1.csv", "lds_scan2.csv"):
    scans = load_profiles("Sample_Data/" + name)
    features = analyse_scans(scans, seed=0)
    print(name, len(scans), np.isnan(scans).mean(), np.isfinite(features.root).sum())

for depth in (150, 0):
    geometry = dict(left=600, width=850, root=1025, depth=depth)
    for severity in range(3):
        detections = 0
        for seed in range(100):
            profile, _ = make_profile(np.random.default_rng(seed), severity, geometry=geometry)
            result = analyse_profile(profile, seed=0)
            if result["ok"] and np.isfinite(result["root"]):
                detections += 1
        print(depth, severity, detections)
PY
```

</details>

## What would justify a pilot

1. **Verify the hardware pairing before purchase.** FAIRINO's [November 24 SDK update](https://github.com/FAIR-INNOVATION/fairino-python-sdk/commit/ac543e974e9a622ee22f3b1a86242ba09d64c7cc) added Cartesian offset and welder functions. Its [record and replay](https://github.com/FAIR-INNOVATION/fairino-python-sdk/blob/ac543e974e9a622ee22f3b1a86242ba09d64c7cc/linux/fairino/Robot.py#L16441-L16485) and [tracking](https://github.com/FAIR-INNOVATION/fairino-python-sdk/blob/ac543e974e9a622ee22f3b1a86242ba09d64c7cc/linux/fairino/Robot.py#L14701-L14715) methods forward requests to the controller. The [supported protocols](https://fairino-doc-en.readthedocs.io/4.0.2/CobotsManual/robot_peripherals.html#line-laser-sensor) do not guarantee model compatibility. [Full-V FV-210-ZO-TD](https://www.fullv-sensor.com/laser-weld-tracking-sensor/thin-butt-series-laser-weld-tracking-sensor/butt-series-laser-weld-tracking-sensor-fv-210.html) is a candidate for a sample trial because its manufacturer specifies combined vision and laser sensing for zero-gap TIG. Confirm the exact controller, firmware, sensor, welding source and any paid options in writing.
2. **Prove detection and replay independently.** Have the supplier scan actual zero-gap coupons, a shifted joint and an unjointed sheet with the same finish. Compare the saved path against independent measurements. Verify the replay with the arc disabled. Use OpenWeld's [five-point 0.3 mm dry-run target](../build/04-validation.md#4-joint-line-check-at-5-points-d5) as a screening criterion only.
3. **Prove live correction separately.** Require synchronized sensor, robot pose, applied offset and arc-state logs on a known deviation. Compare replay alone with tracking enabled. Report peak and percentile lateral error, dropouts, latency and weld inspection results. Require evidence of safe response to stale data, sensor loss and excessive offsets. Physical trials remain subject to the [cell validation](../build/04-validation.md) and [qualified handover](../build/05-live-welding-handover.md) or the supplier's equivalent for its own cell.
