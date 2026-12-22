# Software acceptance and remaining evidence

**Status — engineering simulation only.** No machine was purchased, wired, flashed, moved or used for welding. The results below describe software tests. All [17 commissioning entries](../../hardware/arc_one/pilot/validation.csv) retain their previous state, including the legacy Duet homing hold. The original process qualification remains outside the present scope.

## What was exercised

| Phase | Deliverable | Reproduced evidence |
|---|---|---|
| 9 · Motion and acquisition | [Bracket registration](../../openweld/tracking/registration.py) and [streaming motion](../../motion/sim/station.c) | Two synthetic input files with 95 pairs each. Bracketed positions, independent Y dynamics, full curved baseline and delayed corrections |
| 10 · Process and desk | [Virtual power-source peer](../../firmware/process_sim/peer.c), [desktop](../../tools/desk.py) and [local workflow](../../tools/workflow.py) | [46 coupled cases](../results/station/stream.json), two normal runs and 44 fault latches. Both requests false in the final PLC state. Separate review and execution, service note and history export |
| 11 · Advanced geometry | [Curve and calibration result](../results/station/curve-review.json) and [learning comparison](../results/station/learning.json) | 95 reconstructed roots, 24 stations with one simulated clipped profile, three geometric previews, 360 synthetic grooves, 300 negatives and 60 recorded profiles |
| 12 · Release review | [Endurance record](../results/station/endurance.json), [connectivity review](../../hardware/arc_one/cell/inspection/) and [restart study](../results/station/commission.json) | 128 repeated passes, 24,320 synthetic observation pairs, 11,136 targets, 16,129 terminal comparisons and 20,480 abstract state transitions |

The [station guide](16-station.md) describes the build, replay and file formats. The [older 220-case matrix](../results/integration/matrix.csv) is a separate staged simulation. It does not represent an additional field trial. The [firmware build table](../results/station/builds.csv) lists four ARM cross-builds and three userspace HAL module builds. They were never flashed or installed.

### Automated verification

Run the following from the project root in the development environment. The verification script builds locally, verifies the donor electronics archive, runs C and PLC tests and compares regenerated records with the checked-in evidence. The full option additionally rebuilds the 220-case matrix, repeats the endurance run and invokes the full Python suite. A first run can take several minutes. Its temporary files are removed on exit. The MatIEC source or built compiler is required as described in the station guide.

```bash
python -m tools.verify_station --full
```

The [endurance test](../../tools/endurance.py) creates new motion and PLC instances for every pass. Seeds 1200–1327 alternate word order. The worst interpolated discrepancies were 0.006171 mm Y and 0.003162 mm Z. Maximum simulated skew was 0.001 mm. These estimates come from the same synthetic scene assumed by the simulation. The 6,570,880 virtual ticks are not elapsed production runtime. The test does not characterize resource leaks in a continuously operating controller, physical wear, heat, noise, EMC, high-frequency arc interference or frozen hardware.

After any target, software, fixture or configuration change, preserve the original input and evidence, regenerate outputs into a separate directory and investigate any changed diagnostic or accepted path. Restore a known review database and compare its job and event counts. Never edit the expected values just to remove a failure.

### Detector decision

The [pinned weldscan network](../../openweld/tracking/_weldscan/model.py) was trained on CPU for 1,600 steps of 16 new synthetic examples per step, seed 71. [Weights](../results/station/keypoints.npz) are numerical arrays. The [review script](../../tools/learning_review.py) loads them without pickle. The following comparison uses fresh synthetic profiles with known roots. Mean absolute errors are in profile indices. The geometric errors cover accepted cases only. The network predicts on every input, including flat controls, so direct error comparisons involve different coverage.

| Reflection setting | Geometric coverage | Geometric MAE | Neural MAE over all 120 | Geometric and neural roots within 15 indices |
|---|---:|---:|---:|---:|
| None | 117 / 120 | 0.451 | 5.023 | 113 |
| Moderate | 117 / 120 | 1.186 | 13.977 | 85 |
| Heavy | 55 / 120 | 1.227 | 30.692 | 28 |

The geometric screen rejected all 300 synthetic flat controls. On rows 140–199 of the [upstream scan](https://github.com/joshkaura/Robotics-Research/tree/d7f525d8baf1b440f93126b8ea34fb955e338529/Sample_Data), geometry accepted 57 of 60 profiles. The two methods met the diagnostic agreement criterion on 13 of 60. The recording lacks independent truth and a validated metric scale. [Per-profile results](../results/station/comparison.csv) preserve empty reference values. No neural prediction is used for control or to bridge a rejected observation. Heavy glare remains a substantial failure mode. An unmarked, invisible zero-gap joint has no demonstrated detection method here.

To re-evaluate the saved weights, install the optional learning dependencies and obtain the pinned sample data if absent. Training writes new weights and results, so use a separate directory. Recorded metrics used the available PyTorch CPU build. Numerical results can vary across dependencies and processor architectures.

```bash
python -m pip install -e '.[learning]'
python tools/fetch_arc_one.py
python -m tools.learning_review
python -m tools.learning_review --train --out build/learning-experiment
```

## Electrical, procurement and service records

The [connectivity reference](../../hardware/arc_one/cell/inspection/reference.csv) represents electrical equivalence between endpoints, independent of physical routing. It includes 128 FB4 terminal positions, 42 B22 cable ends and 120 PD2 references. Each harness family is considered separately. Every PD2 row is restricted to dummy-load review. Simulated alarms and exposure sources remain separate. The schedule does not grant permission to connect a drive, controller or safety device.

Copy [observations.csv](../../hardware/arc_one/cell/inspection/observations.csv) to a working file. For each endpoint, enter the cluster ID reported by an independent connectivity test and its record reference. All electrically joined terminals within a group share one cluster ID. Each unconnected terminal needs its own unique cluster ID. The [checker](../../tools/harness_review.py) flags omissions, unexpected joins and opens, including swapped conductors. It does not measure insulation, resistance, voltage, creepage, shielding, load capacity or signal quality.

The [73-line quote template](../results/station/quotes-template.csv) drops S01B and S02 and adds T30–T38. It keeps alternative drive, bench and production scopes separate. Enter supplier, quote reference, unit price in net EUR and ISO expiry date in a copy. The [quote checker](../../tools/release_review.py) rejects duplicate IDs and changes to baseline quantities. It excludes expired and missing offers. Catalog examples do not count as supplier offers. Mechanical overlaps, controller options, labor, freight and site work prevent a reliable finished-product cost.

The [service register](../results/station/service.csv) maps changes to affected records and potential spares. Verify the as-built revision and vendor service intervals before authorizing a replacement. For each commissioning record in a copy of the [evidence template](../results/station/evidence-template.csv), provide the equipment revision, method, record location, reviewer, UTC date and either `observed` or `deviation`. Leave a wholly missing record blank. The checker only validates completeness and flags records for independent review. It cannot grant acceptance.

```bash
python -m tools.harness_review --input observations-copy.csv
python -m tools.release_review --input quotes-copy.csv --as-of 2026-12-22
python -m tools.commission_review --input evidence-copy.csv
```

The [abstract restart test](../../tools/commission_review.py) represents each of the [ten functions](../../hardware/arc_one/cell/functions.csv) by one ideal clear bit. It checks every combination of bits, five states and two Boolean controls. A held request after interruption cannot restart the simulation. Reset must be released before a new start. The model omits actual circuits, contact diagnostics, force, stop times and failure probabilities. It has no authority over plant equipment.

## Dependencies outside the software trial

| Missing input | Work it prevents |
|---|---|
| Sensor SDK and confirmed exposure mode | Build against the vendor library, map real timestamp and counter fields, verify common clock and latency. The [download page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/) requires vendor interaction. No request was submitted. |
| OEM tool, coupling, insulated flange, collision device and hoses | Finish the T31 retention geometry and service paths, inspect cable bends and complete the physical envelope and load study |
| Exact device descriptions, controller project and installed options | Configure real PROFINET mappings, confirm job semantics and commission the selected PLC and power source |
| Site power, installation constraints and independent safeguards | Finalize cabinet protection, conductor and terminal sizing, protective architecture, vertical retention, guarding and extraction. No production wiring or safety program is released. |
| As-built machine and instrumentation | Reconcile the [mechanical discrepancies](15-head-conversion.md), measure loads and screw leads, validate feedback and motion limits, timing, stopping, optical calibration, EMC and endurance |
| Labeled industrial profiles and independent measurements | Determine false-root and dropout performance, visible zero-gap performance and actual accuracy. Physical welding and process qualification remain excluded. |

See the [36 work packages](../results/priorities.csv) for the corresponding engineering artifacts and outstanding evidence.
