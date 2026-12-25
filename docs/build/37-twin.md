# Batch 38 · Integrated virtual cell

[Open diagnostics](../results/twin/review.html) · [Case register](../results/twin/cases.csv) · [Time histories](../results/twin/trace.csv)

**Engineering hold.** The dashboard works offline from a local file and has no machine transport. It combines precomputed models into a one-way screening calculation. Its thresholds are simulation choices. Passing an experiment cannot clear a commissioning record.

## What to inspect

1. Choose online or offline and select **cooling loss**. Select **First alarm**. The assumed 50 °C study threshold is crossed at the 27-minute sample. The slider changes the displayed time. The multipass outcome always refers to the full scenario.
2. Select **unbounded rise**. The model checks the next increment before adding material and stops at 156 completed strips. Compare **unexpected rise**, which exceeds the declared bound before the post-deposition check can react.
3. Select **common bias**. Both the height prediction and the observation miss a 0.9 mm step. The simulated reviewer completes all 234 strips. The independent computation records negative clearance. This is a failed case.
4. Type a review note and acknowledge the finding. Notes are local to the tab and the selected mode and case. Export review saves a JSON file with all notes, the selected outcome and the simulation flag. Acknowledgment preserves the result. There is no operator identity, machine reset or durable alarm archive in this page.
5. Rotate the load-path diagram and compare wall thicknesses and braces. The independent frame controls change only that drawing and its numerical summary. The scenario register always uses its stated inputs.

## Model connections

The [generator](../../tools/twin_trial.py) reads the [tracking study](34-control.md), [structural results](35-mechanics.md) and [circuit and power alternatives](36-electronics.md). Each case has a one-hour simulated preconditioning run at constant load with 120 samples. The cabinet starts at 40 °C. The primary case assumes 50% additional demand, 60% available capacity, 3 W/K passive heat transfer and 8 W/K additional cooling. The rail margin shown is the smallest of the three. An input over budget or a temperature excursion latches the first alarm. The plotted temperatures continue as a counterfactual after a trip.

The reference beam model uses a 7.444 kg load and the selected frame stiffness. Static gravity deformation is assumed calibrated out. Acceleration displacement plus the peak radial tracking error from seed 41 is charged to each axis. Horizontal expansion is 0.30 mm. Lateral and vertical displacements above 0.20 mm, an X displacement above 0.30 mm, insufficient signal timing, or a rejected exposure schedule block the route study. The geometric comparison uses a fixed tool orientation and the online and offline routes from Batch 28. The models do not exchange live data or simulate a physical stop.

Before each strip, the last survey plus 0.025 mm uncertainty, the declared increment and the vertical displacement estimate must fit both the immediate endpoint and all later modeled sweeps. The measured result is checked after the simulated strip. The independent gap uses synthetic true heights and the same conservative displacement allowance. The ordinary bound of 1.18 mm per strip and the 2.10 mm challenge are illustrative. No material process has established these bounds.

| Both modes | Strips reached | Minimum checked gap |
|---|---:|---:|
| Nominal | 234 | 0.552298 mm |
| Declared excessive rise or missing survey | 156 | 0.569662 mm |
| Unexpected rise | 182 | −0.275549 mm |
| Shared bias | 234 | −0.347702 mm |

The other five cases per mode stop before the route. They cover power overload, loss of cooling, flexure, slow signals and clock error. The shared-bias and sudden-rise cases are retained as regression tests. Deployment would require an independently substantiated upper bound and sensing, release of the physical design and actual commissioning evidence.

## Offline installation and rollback

From a trusted checkout or extracted source archive, use the standard-library installer. It copies four self-contained dashboards, the case table and time history into a new version directory under the selected folder. It compares all files to the source before publishing the directory and checks an existing matching version instead of modifying it. Set VERSION to the directory name printed by the first command. To roll back, open a previously verified version. No services or device drivers are installed.

```bash
python -m tools.review_install --install build/review-pages
python -m tools.review_install --check "build/review-pages/$VERSION"
```

The desktop entry is **Diagnostics → Virtual cell**. The [desk installation and recovery instructions](31-production.md) apply to the simulation database separately. Use the following in the complete engineering environment to rebuild and test.

```bash
python -m tools.twin_trial --out build/twin
python -m pytest tests/test_integrated.py
python -m tools.verify_station --full
```

The full check also compares the new control, frame, electrical and integrated tables. The external image run, separate CAD generator, KiCad and ngspice require their respective inputs or tools. Their saved results have independent regression checks.

## Remaining physical scope

The [nine supplier and site areas](33-sourcing.md) are still on hold. Exact scanner and torch data, SDK and fieldbus integration, drive evidence, independent assessment, quotations and site details are outstanding. [Physical commissioning](25-rehearsal.md) and welding qualification remain unexecuted. No live run or fabrication is authorized by this package.
