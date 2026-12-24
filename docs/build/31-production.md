# Batch 30 · Engineering and service review

[Offline dashboard](../results/production/review.html) · [Inspection drawings](../results/production/inspection.pdf) · [Materials](../results/production/materials.csv) · [Tracking studies](32-adaptive.md) · [Supplier checks](33-sourcing.md)

**Engineering hold.** The drawings are inspection studies. The custom electronics and recorder belong to detached instrument experiments. No motion, fabrication, purchasing or commissioning is approved. Use the [commissioning register](25-rehearsal.md) for the outstanding physical work.

## Head assembly review

Use the [local STEP files](../../cad/arc_one/conversion/) with the [28 bore records](../results/production/bores.csv). The sheet generator reopens each STEP and compares cylinder axis, centre, diameter and depth with the coordinate ledger. The two axes in the shelf table distinguish the large Y opening from the four Z holes. All coordinates refer to the minimum planes of the individual part. The head assembly uses a different origin.

| Review sequence | Interface | Quantity and assumed grip | Decision still required |
|---|---|---|---|
| 1 | T34 seats between extrusion and T30 spine | Four T35 sets, M5, 30 ±0.20 mm | Slot positions, backing, engagement and retention |
| 2 | T31 shelf blank against T30 | Four T36 sets, M6, 22 ±0.20 mm | Insulation stack, shelf relief and tooling access |
| 3 | T32 plate across four T33 posts to T30 | Four T37 sets, M6, 126 ±0.30 mm | Post matching, clamp force, bending and access |
| 4 | Scanner and hood | Three Ø5.5 bores and two Ø3.4 bores on T32 | Exact sensor datums, service clearance and independent calibration |
| 5 | T38 torch and collision unit | Unresolved | Obtain the mounting kit and resolve the [30 mm difference](24-suppliers.md) before defining retention |

The [stack study](../results/production/fasteners.csv) assumes ±0.10 mm thickness per member, ±0.05 mm bore diameter and a fixed nominal shaft axis. A 0.15 mm radial positioning error leaves 0.075 mm for T35 and 0.125 mm for T36 and T37. At 0.25 mm, T35 can bind. Grip excludes nuts, washers, insulation, seating and thread allowances. These figures cannot determine bolt length, grade, preload or torque. Stock, profile tolerances, material, flatness and surface treatment need engineering disposition. Ten stock descriptions still disagree with their modeled lengths.

**Compliance matters.** The [T33 calculation](../results/production/post.csv) uses four parallel hollow cantilevers, 20 mm outside diameter, 6.6 mm bore and 110 mm free length. It assumes 69 GPa, equal load sharing, 1–4 kg at the free ends, gravity plus 0 or 5 m/s² transverse acceleration, 5–100% effective stiffness and 3% damping. The range is 0.0020–0.2454 mm static displacement, 0.35–2.10 MPa nominal bending stress and 39–350 Hz first mode. A 10 µm harmonic base input at four frequencies produced up to 0.0430 mm relative motion. Joint compliance changes effective stiffness only. Bolt preload, eccentricity, plate flexibility, material limits, fatigue, weld heating and crash loads are absent. This cannot establish head strength or accuracy.

**Continuous translation screen.** The [64 envelope checks](../results/production/prisms.csv) extend the planar end profiles of six rails and four nominal cylindrical screws by 1,000 mm at each end. Before extension, a Boolean cut verifies that the profile extrusion contains the source solid to numerical precision. This fills the counterbores. The extended body encloses the restricted translations from [Batch 28](29-clearance.md). Each slider had zero common solid volume and zero gap at recorded precision. These are modeled contacts. In 196 of 256 transverse shifts by ±0.020 mm the envelopes overlapped. Each pair was sensitive to at least one shift. The two transverse axes follow STEP X, Y, Z order after removing the motion axis. CAD Y corresponds to pilot Z, CAD Z to negative pilot Y. A positive envelope intersection is a candidate for review. Actual thread geometry, preload, guide fit, rotation and misalignment remain unknown.

## Electronics and cabinet

The [KiCad review script](../../hardware/arc_one/cell/verify.sh) checked ten schematics and seven boards. A relocated KiCad 10.0.9 installation initially reported a missing API schema. A second run with its matching data directory available at the expected location completed with zero configured violations, zero unrouted items and zero schematic parity findings. The checks do not cover manufacturing tolerances or functional qualification.

- The [component table](../results/production/components.csv) links 165 design positions to the seven KiCad projects. It checks all 58 header patterns for pin count and pitch and records the 1 mm drill. All 63 previously unidentified fitted positions have candidates. Six design positions are intentionally unpopulated. The 246 fitted instances group into 21 identifiers. The [lifecycle review](../results/sourcing/lifecycle.csv) links to manufacturer records. The long socket tails need clearance review. Mating gender, final plated bore tolerance, ratings and substitutions remain unapproved.
- The [signal sweep](../results/production/signal.csv) uses the RX4 33 Ω resistance, a LAT series resistor and a lumped 20–500 pF load. The 70% rise and 30% fall thresholds are hypotheses. With 1 kΩ and 100 pF the modeled step delay is 124.37 ns. At 200 pF it is 248.74 ns. With 0–150 ns additional skew, 23 of 45 cases exceed one 200 ns sample. A fixed delay and interchannel skew affect registration differently. The [ngspice circuit](../../hardware/arc_one/cell/OW-LAT/edge-study.cir) reproduced the rising calculation within 0.01 ns in [15 cases](../results/production/spice.csv). The finite high interval changes discharge at the largest load. Actual receiver output impedance, line termination, input thresholds, EMI and cable loading remain unmeasured.
- The [cabinet model](../results/production/thermal.csv) tests three rails at assumed capacities of 120, 15 and 150 W. In 32 of 72 combinations at least one derated margin is negative. The enclosure model assumes 90% conversion, all IPC power and half the other loads inside, four additional 8 W losses, 12 kJ/K and 3 or 8 W/K. It starts at ambient, then repeats 20 minutes at full loss and 10 at 40% eight times. The worst modeled cycle peak is 104.7 °C. These stress cases include infeasible demands. The G2 case uses the prior CPU and accessory allowance. It excludes extra analog modules. Actual ventilation and thermal data are needed before selecting the cabinet.

## Firmware and diagnostics

The optional passive target `ow_watch` adds a seven-tick exclusion distance on each side of the strobe and a CPU-time veto for stalled acquisition. A high strobe times out at 12 ms, low within a burst at 6 ms and low before the first shot, between bursts or before gate closure at 650 ms. These are fixture policies. Unrelated encoder traffic cannot extend the deadline. The original sample-count checks remain active. A CPU backlog may cause a conservative rejection. OWLAT3F and OWTRACE1 have unchanged formats, so retain the build identifier separately. The [host test](../../firmware/latch/watch_trial.c) exercises 951 timeout states, 15 edge offsets and a 475-shot pass. The [table](../results/production/watch.csv) shows boundary examples.

The [recorder study](32-adaptive.md) compares the stricter decoder with the original on speed changes. Two clean local Release builds with Pico SDK 1.1.2 and Arm GNU 10.3.1 produced identical 37,880-byte ow_watch.bin images with SHA-256 `a2da7befdb74107b9580a4d422d332f0b8ea6c974ee9c0e4d66aa7dbde5737bd`. The binaries are excluded from distribution. No firmware was flashed.

Open **Diagnostics → Inspect recorder trace** in the [simulation desk](../../tools/desk.py). Compare [ambiguous](../results/commissioning/ambiguous.owtrace) and [completed](../results/commissioning/done.owtrace) examples. The chart plots the retained digital changes in sampler time. The red line marks the strobe associated with an ambiguous terminal edge. Retain the full recorder log and optical receipts for any investigation. Viewing diagnostics cannot reset a fault.

## Installation, maintenance and recovery

1. From a new checkout use `bash tools/install_review.sh`, activate `build/review-env/bin/activate`, then run `python -m tools.desk_check`. The startup test hashes local files and checks a normal simulation and a late burst. Use `python -m tools.desk` for the temporary demo. See [job management](23-product.md) for persistent access policies.
2. Before software or calibration changes, record the source revision, database, firmware identifiers, calibration and related equipment revision. Use the commands below for a private copy. Keep the roles file and external evidence separately. The archive contains job and operator data in plain form. Its checksum detects changes and does not authenticate the creator. Use trusted local files only.
3. Restore to a new name. The tool repeats SQLite integrity, recipe and run provenance checks and compares a stored report. It refuses to overwrite an existing destination or restore beside stale SQLite journal files. Confirm the restored history, alarms and workpieces before switching files. Retain the previous version for rollback.
4. After changes to the head, cables, datum or fixture, reopen the relevant clearance and calibration reviews. Log unresolved wear, damaged optics, changed backlash, loss of reference or intermittent input in **History and service**. A service note does not close a physical requirement. Inspection intervals, physical maintenance procedures and replacement limits remain with the selected equipment and site reviewers.

```bash
python -m tools.desk_recovery backup jobs.sqlite private-backup.zip
python -m tools.desk_recovery verify private-backup.zip
python -m tools.desk_recovery restore private-backup.zip restored.sqlite
python -m tools.desk_report restored.sqlite
```

## Reproduction

The full review runs the host firmware tests and compares generated tables. External image scores, manufacturer geometry, ngspice and the Arm cross-build require separate inputs. Build the translation envelopes from the original 1,444-solid M92 archive. The updated routed assembly is a different inventory.

```bash
python -m tools.production --out build/production
python -m cad.arc_one.inspection --out build/production
python -m cad.arc_one.prism /path/to/OpenWeld-M92-cell.step.zip --out build/production/prisms.csv
python -m tools.edge_spice --out build/production
cmake -S firmware/latch -B build/watch -DCMAKE_BUILD_TYPE=Release
cmake --build build/watch --target ow_watch
python -m tools.verify_station --full
python -m tools.review_bundle /tmp/OpenWeld-source.zip
```

The source export requires a clean checkout and a new filename. The tool reopens the ZIP and compares its inventory, revision, hashes and bytes to the checkout. CI runs this check after regression and installation tests. It does not publish an artifact.
