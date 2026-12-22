# OpenWeld v64 · Arc One engineering review

The [phase register](../results/review/phases.csv) covers batches 9–14 and links them to the [priority register](../results/priorities.csv) and [commissioning records](../../hardware/arc_one/pilot/validation.csv). Each entry describes the remaining work. All 17 commissioning records are unresolved. This package has **no fabrication, machine or welding approval**.

Start with the [mechanical sheets](../../cad/arc_one/service/service.pdf), [electrical drawings](../../hardware/arc_one/cell/CAB3/harness.pdf) and [annotated image results](../results/validation/external.json). The [v28 inspector](../results/moving/inspect.html) still shows the original simulation. The new **LinuxCNC bursts** mode runs in the desktop.

## Batch 9 · Mechanical

The new [STEP and DXF files](../../cad/arc_one/service/) are separate design studies in the E24 world coordinate system. The older combined E24 assembly has not been modified. Keep the two open and closed G14 files mutually exclusive. F10C replaces F10B in this study. C12 adds service envelopes to the X loop. Their supporting structure is unfinished.

1. Compare the donor [stock discrepancies](../../cad/arc_one/conversion/stock.csv) and datum definitions before dimensioning any mating part. Rail series, screw lead and several frame members remain ambiguous.
2. Inspect the two G12 leaves, G13 plates and eight G14 pivots at 0 and 75 degrees. The isolated leaf group also had no positive internal overlap at 15, 30, 45 or 60 degrees in the CAD check. The initial reversed rotation collided with the seats. Jamb connections, retention, latches, access around the middle rail, site sweep and protective performance remain open.
3. Review the [travel envelopes](../../cad/arc_one/service/travel.csv) of both carrier reservations, trays and four C13 end pads. The extrema follow from linear endpoint motion and half-speed bend translation in the restricted T30 box. No overlap candidates were found against the T30 travel bounds. No hose fill, link articulation, strain relief, mounting strength or service path from the cabinet has been verified.
4. Compare the 1 mm end allowance in F10C with the original zero nominal allowance. The relieved stop reuses the F12B pilot pattern. [Fit cases](../../cad/arc_one/service/fit.csv) use 100 ±0.2 mm length, a hypothetical constant coefficient of 17 µm/m/K and free expansion. At the long end and a 450 K increment only 0.03347 mm remains. The rigid lever assumes toe, bolt and heel locations 40, 56 and 65 mm. Applied forces are sensitivity inputs. Neither clamp slip nor constrained thermal stress is modeled.
5. The [beam analysis](../../tools/structure.py) uses 8 and 16 Euler–Bernoulli elements with consistent mass. A 120 × 60 mm idealized cantilever has assumed modulus 69 GPa and density 2700 kg/m³. Thickness varies from 6 to 10 mm and tip mass from 2 to 8 kg. The static check compares against the analytical point-load solution. [Results](../../cad/arc_one/service/beam.csv) exclude joints, holes, frame flexibility, distributed static weight and actual excitation. No allowable load has been established.
6. The [projection register](../../cad/arc_one/service/projection.csv) covers all 276 donor box candidates along the v28 raised path. Each pair has one relative translation axis. Projecting triangulated boundaries perpendicular to that axis removes translation from the comparison. 212 mesh pairs exceed a 0.02 mm screening gap. The other 60 rail/guide pairs touch in projection and four screw/nut pairs have positive projected area. Projection overlap alone does not demonstrate a collision. Mesh error, fitted interfaces, thread rotation, mechanical tolerances and detailed assembly review remain open.

## Batch 10 · Electrical

The editable [CAB3 KiCad project](../../hardware/arc_one/cell/OW-CAB3/) adds nine logical branch boundaries across three DC supplies to the earlier [signal reservations](../../hardware/arc_one/cell/OW-CAB2/). XP symbols deliberately have no internal bridge. The [36 conductor records](../../hardware/arc_one/cell/CAB3/branches.csv) describe each side separately. These are logical port numbers. Protection, mains, drive and process power, emergency functions, physical terminal selection and bonds remain unassigned.

- The [PCB audit](../../hardware/arc_one/cell/CAB3/pads.csv) matches all 165 component placements on seven custom boards to their local parts lists. It reports pad sizes and header pitch. The example ring budget subtracts 0.08 mm registration drift and assumes a hole 0.05 mm oversized. The separate fit calculation assumes 0.05 mm undersize and a 0.66 mm square post. These assumptions leave only 0.0166 mm diametral fit margin at a nominal 1 mm hole. Independent footprint drawings, actual plating and fabrication tolerances are required.
- The [thermal sweep](../../hardware/arc_one/cell/CAB3/thermal.csv) uses the known allocations of 48.48, 6.50 and 95.20 W. Loss equals known load times (1 / assumed efficiency − 1 + assumed internal fraction). The calculation omits unpriced or unknown electrical loads and cannot size cooling. Cable segregation, return paths, shielding, enclosure temperature and EMC require actual installation data.
- The [fault matrix](../../hardware/arc_one/cell/CAB3/faults.csv) tests Boolean combinations of source, branch and monitor state. 11 of 72 cases hide a lost supply or branch because a modeled monitor is stuck high. These cases are intentionally retained. The [swap register](../../hardware/arc_one/cell/CAB3/swaps.csv) lists 48 pairwise permutations in the eight CAB2 bundles. Neither test represents measured diagnostic coverage.
- KiCad 10.0.9 checked 10 schematics and seven boards including zone refill and parity. Configured checks passed. The CLI emitted a missing API schema warning. Custom passive symbols and default exclusions limit these checks.

Consult the [IEC machine electrical equipment scope](https://webstore.iec.ch/en/publication/26037) and [OSHA industrial robot guidance](https://www.osha.gov/otm/section-4-safety-hazards/chapter-4) as starting references for the independent review. The installation jurisdiction and applicable requirements are unresolved.

## Batch 11 · External evidence and joint models

[Image evaluation code](../../tools/image_validation.py) is diagnostic only. Images, labels and learned weights from this experiment are excluded from the package. The [input hashes](../results/validation/inputs.csv) identify 1,282 files. Obtain the two pinned datasets separately for reproduction.

| Experiment | Observation | Boundary |
|---|---|---|
| [Stainless TIG masks](https://github.com/ruleilong/tig-welding-dataset/tree/bed7fed3eea64c15aa5a181bf365f1d32c9fb918) | Train on frames 1001–1100, evaluate 2901–3000. Mean seam IoU was 0.3802 for the position prior and 0.5193 for the image classifier | Different frame ranges do not guarantee separate workpieces. The classifier includes pixel position |
| Glare and bright flecks | Added stress reduced mean IoU to 0.00047. Training with synthetic perturbations raised stressed IoU to 0.05185 and reduced clean IoU to 0.44339 | Exploratory tuning after seeing the first result. Severe failure persists. No prediction is used for control |
| [SeamTracking test split](https://huggingface.co/datasets/xmuczq/SeamTracking/tree/4fe19470f5a4548e9c85bf3b461d90bacd0aae9b/exp_ori/test) | 441 images. A filtered stripe centroid was within five vertical pixels at 66,123 of 87,618 samples. Brightest-pixel comparison reached 45,165. The filter abstained at 8,456 samples | Interior 60% of each labeled line interpreted from two endpoint pairs. This measures stripe agreement, not weld-root accuracy or a calibrated distance |

Credit Zhaoqi Chu, Xiangrong Liu, Xuhui Que, Bo Yu, Yawei Hu and Juan Liu, [A Robotic Laser Welding Seam Tracking Method for Complex 3-D Weld Trajectories Based on Geometric Structure Analysis](https://doi.org/10.1109/TII.2026.3661009). See the [dataset card](https://huggingface.co/datasets/xmuczq/SeamTracking) for source attribution and CC BY 4.0 terms. The separate TIG repository did not supply a license file at the tested revision.

The [joint suite](../results/validation/joint.csv) runs five known fixed-view models on curved synthetic paths. Within each burst it uses repeated perturbations of the same profile at a shared pose. The 475-exposure moving scanner experiment remains a V-groove example. Endpoint changes and raised tack hints reject each pass. The [visibility sweep](../results/validation/visibility.csv) found no localizations in 180 zero-contrast cases. There is no demonstrated solution for an invisible stainless seam.

**The raised path remains on hold.** In the [bow and crown sweep](../results/validation/distortion.csv), 1 mm of imposed relative bow with 0.3 or 0.5 mm extra buildup produced interference. These are imposed displacements applied to the tracking and approach waypoints. No thermal deposition physics or physical standoff validation is implied.

## Batch 12 · Controller and recorder

The [offset process](../../motion/sim/stream.c) runs the vendored LinuxCNC axis and trajectory code with memory-backed pins. The [simulation](../../tools/coupled.py) supplies baseline and delayed follow coordinates over pipes every virtual millisecond. Planned Y and Z feed the lagged axes, which affect the next five-exposure observation. X uses a predetermined synthetic schedule. The [18 scenarios](../results/validation/coupled.json) include both byte orders, 0–4 ms added delivery jitter, 132 ms latency injection, missing records, gap link loss and other faults. All four normal and jitter runs completed. Fourteen injected failures latched. This is separate from the POSIX LinuxCNC UI and field hardware.

A separate accelerated replay keeps one compiled active PLC block throughout 2,000 re-indexed passes, 4,000 sections and 9,470,000 controller scans. It uses v24 precomputed targets and resets the mechanical model each pass. The PLC clock advances in 10 ms scans, including the final partial motion interval rounded to a scan. The final stale link latched and 100 renewed starts were rejected. This does not establish physical endurance.

The [OWLAT2 target](../../firmware/latch/) uses a separate compile definition for 475 passive records. Only the host harness synthesizes encoder edges. The [capture comparison](../results/validation/capture.csv) checks both saved passes and injects bad tags, cadence and station gaps. The original 95-row OWLAT1 format is preserved. The current pattern generator does not generate OWLAT2 hardware bursts. The five Pico builds and three HAL modules were compiled locally. No controller was installed or flashed.

## Batch 13 · Local desktop

Use [Linux installation instructions](18-digital.md#local-installation) with Python 3.12. Start the demo with `python -m tools.desk`. Select **LinuxCNC bursts**. Under **Teach and calibration**, load the reference example and try sensor coordinates `0 0 0` from the virtual home pose. **Record projected annotation** uses the rigid sensor-to-tool transform and fixed tool orientation. The point is screened and stored as an annotation. It never commands motion.

Save a revision, switch to a different reviewer and use a third operator identity for execution. The simulation runs synchronously. Inspect saved moving samples and revision digests under **Run review**. Select a run to withdraw its job approval as the original reviewer. The next execution requires a fresh review. For a persistent desk, see the [role example](16-station.md). The desktop rechecks the supplied policy against the logged-in Unix account before writes. The demo roles, user-supplied policy and local SQLite file are cooperative controls. They cannot enforce a site identity or independent audit boundary.

The operator can save an integrity-checked backup to a fresh filename. Restore with `python -m tools.desk_copy backup.sqlite restored.sqlite`. Compare revision and trial records before using the restored file. Retain the original database separately. Site maintenance intervals and archival controls require an owner.

## Batch 14 · Review package and reproduction

[Materials](../results/review/materials.csv) separates 89 equipment lines, 89 donor product names and 87 component groups. Use [quotes](../results/review/quotes.csv) for pricing. Donor references and board detail must not be added again to assembly prices. [Catalog subtotals](../results/review/estimate.json) cover only eight lines. There are no supplier quotations. The [sourcing candidates](../results/digital/sourcing.csv) remain unapproved.

[Failure modes](../results/review/fmea.csv) are a preliminary qualitative analysis with discipline assignments. Occurrence, severity and detectability require a multidisciplinary assessment. The [factory and site acceptance forms](../results/review/acceptance.csv) reserve criteria, evidence and witness fields. All 34 records are unexecuted. Completing forms does not change the commissioning register.

Run from the root of a clean checkout after the review environment is installed. The full verification rebuilds software evidence and checks the committed release records. External images, CAD, KiCad, Pico builds and UI checks are separate.

```bash
python -m tools.verify_station --full
python -m tools.release64 --input docs/results/review/quotes.csv --as-of 2026-12-22
python -m tools.review_bundle /tmp/OpenWeld-source.zip
```

Optional studies use the following commands. Projection needs the pinned donor STEP from the full archive or `python tools/fetch_arc_one.py`, plus Shapely 2.1.2. Use a disposable working copy for file generators. The external evaluation expects the TIG repository root and the SeamTracking `exp_ori/test` directory as local arguments. Compare hashes before interpreting results.

```bash
python -m cad.arc_one.service
python -m cad.arc_one.projection
python -m tools.structure
python -m hardware.arc_one.cell.allocation
bash hardware/arc_one/cell/verify.sh
python -m tools.wiring_book
python -m tools.image_validation /path/to/tig-welding-dataset /path/to/exp_ori/test --out build/image-review
```
