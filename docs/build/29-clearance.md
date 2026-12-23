# Batch 28 · M92 multipass clearance

**Engineering simulation only.** Open the [interactive review](../results/clearance/review.html) locally to compare acquisition modes, inspect individual legs and vary the assumed geometry. The [path records](../results/clearance/paths.csv) are diagnostic coordinates. No controller code, physical process settings or firmware changed.

## What moved

The [planner](../../tools/pass_clearance.py) uses the [250 Hz scan and follow fixtures](../results/intake/) and the original three-layer paths. Each path has 253 legs, including 234 tracking moves across two sections per layer. Online means a replay of the saved follow observations. The planner uses an assumed buildup profile supplied in advance. It has no live height sensor.

| Mode and buildup | Prior minimum | Revised minimum | With assumed offsets | Largest additional lift |
|---|---:|---:|---:|---:|
| Offline, low | 0.919438 | 0.919438 | 0.719438 | 0 |
| Online, low | 0.943506 | 0.943506 | 0.743506 | 0 |
| Offline, high | −0.580562 | 0.700000 | 0.500000 | 1.280562 |
| Online, high | −0.556494 | 0.700000 | 0.500000 | 1.256494 |
| Offline, variable crown | −1.261213 | 0.700000 | 0.500000 | 1.961213 |
| Online, variable crown | −1.100122 | 0.700000 | 0.500000 | 1.800122 |

All dimensions are millimetres. A negative value represents vertical interference in the envelope model. The [14 cases](../results/clearance/cases.csv) also report the minimum vertical gap for the nine scanner body solids alone. The smallest scanner result across the proposals was 71.719438 mm with assumed offsets. Optical visibility, actual torch standoff, arc behavior and alignment of the light path with the seam require separate validation.

1. The modeled coupon top is Z 97. Each completed tracking move contributes a rectangular strip with 1.5 mm half-width. The strip becomes an obstacle on the next move. Low absolute layer heights are 0.5, 1 and 1.5 mm. High heights are 1, 2 and 3 mm. The variable case adds a squared sine profile up to 0.75 mm, evaluated at the two ends of each strip and taking the higher value. The calculation does not simulate formation of the current strip.
2. Expand obstacle footprints by 0.25 mm in each horizontal direction and tops by 0.20 mm. Sweep all 29 head boxes over the XY rectangle of each move, including approaches and retracts. Require 0.50 mm of modeled vertical separation. Propagate the greater adjacent height requirement to both endpoints. Spread added lift in both directions within each trace, limiting change in added lift to 0.05 mm per horizontal millimetre. XY coordinates remain unchanged.
3. Reject an added tracking lift over 2.5 mm or transfer plane above Z 130. A synthetic post at Z 127.9 raises the transfer plane from 128 to 128.6 and adds a vertical move at each end to preserve home. The 129.8 mm post, 24 mm clamp stroke and excess crown cases produced no proposal in either mode.
4. Recheck the proposed legs using the [parametric overlap calculation](../../tools/buildup.py). This finds the interval of XY overlap and evaluates vertical separation at its lowest end. Then check the moving assembly. All limits and margins in this experiment are assumptions. Process approval would need actual layer geometry, motion dynamics and welding criteria.

## Independent geometry checks

At the original worst online leg 244, the [STEP comparison](../../cad/arc_one/m92/witness.csv) uses the same XY and deposition history for both poses. The model contains only the material deposited before that leg. The original nozzle envelope at Z 99.443506 overlapped the material by 18.362378 mm³. At Z 100.700000, the intersection volume was zero and the nearest distance was 0.700000 mm. The two comparison files each reopened with 61 solids. This checks one position and the assumed nozzle shape.

The [M92 inventory](../../cad/arc_one/m92/solids.csv) contains all 1,444 solids from the previous full STEP. The generator compares each donor bound and the combined bounds of each added reference to the existing ledgers. The [motion screen](../../tools/m92_motion.py) converts CAD X, up and negative Y to the pilot frame at XYZ 190, 290, 100. It applies the assigned axis translations and half-speed motion at the three carrier bends. It cancels common rigid translation and clips each piecewise-linear move against the resulting intervals. Doors remain closed. Internal pairs that move as a single rigid body are outside this relative-motion test.

- Across the restricted travel range, 298 donor pairs had box overlap at a 0.0001 mm penetration threshold. The [mesh comparison](../../cad/arc_one/m92/donor.csv) projects tessellated solids onto the plane perpendicular to each pair's single relative axis. Translation on that axis cannot change the projection. A projected gap of at least 0.05 mm separated 234 pairs in this mesh study.
- **64 pairs remain unresolved.** They include 60 rail and guide pairs and four screw and nut pairs. CAD intersections at the start, middle and end of their overlapping travel intervals returned zero positive volume in all 192 samples. Mesh approximation and discrete checks cannot exclude contact between samples, screw rotation, mounting error, deflection or built-in model simplifications.
- The [variable-crown sweep](../results/clearance/sweep.csv) records the first and last intersecting legs, the entry and exit fractions on those legs and total intersecting legs for each candidate. There were 276 donor candidates per mode and no added geometry candidates at the original threshold. A separate 0.25 mm expansion also retained six carrier interface pairs per mode. The reported first and last legs can span separate encounters.

## Moving clamps and incorrect forecasts

The [clamp study](../results/clearance/clamps.csv) translates the F13 bar inward and back over a single leg, evaluating both half-legs in the moving bar frame. A 25 mm inward stroke produced four intermediate interferences across the two modes on tracking legs 33 and 76. Testing only the two endpoints found none. The same stroke during transfer leg 42 left 21 mm of modeled gap. The assumed bar motion tests detection and does not specify a real clamp mechanism.

The [48 sensitivity cases](../results/clearance/tolerance.csv) hold the revised variable-crown paths fixed and vary XY allowance, top height and clamp intrusion. Thirteen met the study target, 14 had positive gaps below target and 21 showed interference. The cases are deliberate challenges with no probability weighting. The revised coordinates depend on the input assumptions and must be reassessed when geometry changes.

## Cable and hose studies

The [routing generator](../../cad/arc_one/routing.py) places a 7 mm cable and a 10 mm hose along each nominal U-loop. The X and Y paths measure 590 and 420 mm. The Z reservations use 370 mm loops with separate rounded extensions toward the scanner and torch. The resulting Z paths measure 1,051.455 and 772.870 mm. The smallest modeled centreline bend radii are 28 mm for that cable and 36 mm for that hose. No supplier has approved these assumptions.

The [service measurements](../../cad/arc_one/m92/services.csv) compare the low, reference, high, home and revised witness positions. Each pair kept 3.5 mm of modeled separation at those poses. The rigid Z extensions are also checked against relative travel bounds. Circular corners use 16 chord intervals expanded for the arc deviation. The three opaque loop reservations are replaced with six run solids in the comparison STEP files. With six additional buildup solids the full revised assembly reopened with 1,453 solids.

These are six separate routing studies. Connections between carriers, actual port locations, couplings, fill, retention, supports, slack, moving bend limits and complete hosepack behavior are unresolved. The scanner is a family CAD reference and the torch is an envelope. The master STEP and derivatives containing supplier geometry stay outside the source export.

## Reproduce

From the [review environment](18-digital.md), regenerate the seven software artifacts and run the suite using the checked-in CAD measurements.

```bash
python -m tools.clearance_trial --out build/clearance
python -m pytest tests/test_clearance.py
python -m tools.verify_station --full
```

For the optional geometry stage use the [M92 generator and vendor inputs](23-product.md) or an existing M92 reference archive. Use the CAD extra including Shapely. The study used CadQuery 2.8.0 and Shapely 2.1.2. Run the following in a fresh output directory. Compare the new solids and donor CSVs with the [saved CAD measurements](../../cad/arc_one/m92/) before using the motion results. The routing command validates bounds against the saved inventory.

```bash
python -m cad.arc_one.sweep build/M92-cell.step.zip --out build/m92-geometry
python -m cad.arc_one.routing build/M92-cell.step.zip --out build/m92-scenes --full
```
