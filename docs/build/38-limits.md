# OpenWeld failure review

[Offline diagnostics](../results/twin/review.html) · [Test records](../results/reservations/) · [R150 CAD](../../cad/arc_one/r150/) · [Supplier register](../results/sourcing/requests.csv)

**Engineering hold.** These alternatives extend the Batch 35–38 simulations. They have no machine transport. The original cases and alarms remain available for comparison. No result authorizes fabrication, live motion or welding.

## Multipass clearance

The [earlier replay](37-twin.md) encountered material before a height alarm could stop the next leg. A shared bias concealed the contact altogether. The [new planner](../../tools/envelope_trial.py) reserves an absolute maximum height for each strip before accepting the job. It assumes 1.18 mm per layer plus one cumulative excursion allowance per column across all layers. For example, an allowance of 0.8 mm gives absolute limits of 1.98, 3.16 and 4.34 mm above the coupon. No survey can reduce this reserve.

The [sweep](../../tools/pass_clearance.py) treats the entire new strip as present throughout its forming move. Both adjacent endpoints must clear the swept boxes. The horizontal expansion is 0.30 mm. The simulated vertical allowance of 0.058295 mm rounds up to 0.06 mm. The required model gap remains 0.50 mm. The extra lift cannot exceed 2.50 mm. Inverting the constraints at maximum lift gives the following [limits](../results/reservations/clearance.csv).

| Mode | Limiting leg | Largest extra height | Peak lift at 0.8 mm | At 0.825 mm | At 0.9 mm |
|---|---:|---:|---:|---|---|
| Offline | 201 | 0.819438 mm | 2.480562 mm | Withheld | Withheld |
| Online | 244 | 0.843506 mm | 2.456494 mm | Fits | Withheld |

Of 20 cases, nine fit. Each completed 234 simulated strips with a separate parametric check of the upper envelope and a hidden rise beginning at strip index 181. The motion screen retained 276 donor box candidates per route and no new moving pairs. The [64 unresolved donor interfaces](29-clearance.md) remain. A missing bound or declared 0.90 mm excursion withholds the job before the first strip. **An understated bound can still allow contact.** The extra-height selector is an independent comparison. It cannot change a historical replay or establish a real process bound.

## Exposure scheduling and false features

The [planner](../../openweld/tracking/burst_plan.py) requires a controller forecast for a whole five-exposure burst, spanning 16 ms. It marks the phases from −43 to +43 sampler ticks that clear all four predicted encoder streams by 11 ticks, including the final gate closure. A backward pass removes phases with no feasible continuation. The forward pass then chooses the closest remaining phase to nominal, preferring earlier shots on ties. The transition limit of 40 ticks reserves three ticks for the previous clock error. A new measured clock discrepancy over three ticks stops the replay. The controller forecast and paired clock are assumptions.

Seed 261 previously chose a negative phase on its second shot, leaving no admissible third shot. The new planner selected the positive interval. In [384 simulations](../results/reservations/burst.csv), all 352 schedules without a clock jump completed and passed the compiled C recorder check. Each contained 475 shots. All 32 injected clock jumps stopped. Three unannounced speed changes still produced recorder ambiguity faults in the negative tests. The C check is a host replay. No device timing was measured.

The [section reviewer](../../tools/reservation_trial.py) delays admission until the last observation in each contiguous section. It needs three confirming observations followed by an uninterrupted track in one section. It rejects late receipts. Both sections were ready at least 6.441 s before the modeled first tip arrival. The calculation does not measure processing time. First observations, gaps and rejected sections never supply replacement points.

| Challenge across 16 seeds and two sections | Earlier errors | Retained points | Retained errors |
|---|---:|---:|---:|
| Clean | 0 | 1,184 | 0 |
| First six stations displaced | 96 | 0 | 0 |
| First twelve stations displaced | 288 | 0 | 0 |
| Whole section displaced | 1,184 | 1,184 | 1,184 |

The [8 µm scratch trials](../results/reservations/sections.csv) count lateral errors above 4 µm. Discarding an affected section costs all its usable points. A continuous false line still passes the continuity check. Independent feature identity and calibrated timing are outstanding. These are synthetic data and a delayed review algorithm.

## R150 rotary concept

The [generator](../../cad/arc_one/short_pivot.py) places a two-axis envelope 150 mm from the tip. It uses a new carrier, a central rib reaching down from the existing flange pattern, two nested moving rings and four pin envelopes. The [neutral](../../cad/arc_one/r150/neutral.step) and [limiting Y](../../cad/arc_one/r150/limiting.step) assemblies each reopen as 27 valid solids. The pilot-frame correction is independently reconstructed from the rotated nozzle end face.

All [80 sampled positions](../../cad/arc_one/r150/travel.csv) fit the restricted volume, compared with 17 at the 385 mm pivot. The smallest remaining X, Y and Z travel is 20.139, 1.412 and 1.032 mm respectively. There are 184 rigid pairs plus 167 relative pairs per pose. Some rigid faces touch. Minimum nominal separation between relatively moving parts is 0.15 mm at the pin envelopes.

For the [78 within-section segments](../../cad/arc_one/r150/segments.csv), both angles interpolate linearly. At either end, a bounding-box gap above 0.5 mm supplies a conservative distance. Closer pairs use CAD distances. An exhaustive comparison without the box shortcut returned the same closest pair and distance at all 80 poses. For any intermediate position, the nearer endpoint in time is at most half an angular increment away. In the first member’s frame, the bound subtracts the other member’s maximum pivot radius times half the sum of relative angle changes in radians from the smaller endpoint gap. Common translation and roll cancel where applicable. The smallest modeled lower bound is 0.07243 mm between stations 82 and 83. This covers local assembly separation only. It excludes transfers, axis dynamics, external collisions and tolerance effects.

The [bore comparison](../results/reservations/fit.csv) uses 5.8, 6.8 and 7.0 mm through diameters at the seat, flange and post patterns, retaining the earlier tolerance assumptions. The STEP tests count all 28 changed cylindrical faces. The smallest calculated residual is 0.09305 mm. Five negative cases in the earlier 24-case stack become positive. This change can increase play. Registration, seating area, fatigue, actual material, loaded retention and fastener selection still require design review.

**This assembly does not support a real torch.** The inner ring has clearance around the placeholder body. The interface, drive, bearings, insulation, fastener retention and hoses are absent. The local scanner uses an envelope. The conventional coupling discrepancy of 30 mm remains open. The fixed-head paths, existing frame calculation and purchasing baseline do not include R150.

## Input timing and heat

The [two-capacitor comparison](../results/reservations/delay.csv) places an assumed 20–500 pF on the cable side of the existing OW-LAT330 resistor and another 10, 20 or 50 pF at the receiver. This is a different circuit assumption from the [single load](36-electronics.md). A closed-form two-pole step response and bisection estimate the 70% crossing. The [ngspice results](../results/reservations/split.csv) agree within 0.01 ns on both edges for 45 combinations. Four of 135 cases exceed the 200 ns interval with skew. For 33 Ω upstream and 20 pF local, the smallest modeled margin is 21.5309 ns. The initial ideal source current charging the upstream capacitor is 100 mA. Real current limiting, cable propagation, ringing and the actual source and receiver characteristics are unknown. No driver or resistor is selected.

The [cooling comparison](../results/reservations/cooling.csv) uses two hypothetical independent 8 W/K paths. Each draws 8 W even if cooling is lost. At constant load across 72 conditions, the peak steady temperature is 45.27 °C with both paths and 49.11 °C with one. With both unavailable, 27 cases cross the illustrative 50 °C threshold within an hour. Minimum remaining rail power is 1.28 W. Independence, airflow, temperature ratings, protection and capacity require physical evidence.

## Supplier and site evidence

The [rail template](../results/sourcing/rails.csv) cross-checks the original and M92 solid extents. Both inventories belong to the same design. Six enclosure members named 1,100 mm span 1,200 mm along CAD Z. Four named 1,600 mm span 1,750 mm along CAD Y. These ten conflicts need actual measurement. The [current motor drawing](https://files.omc-stepperonline.com/23HS22-2804S_Full_Datasheet.pdf) revises the 23HS22-2804S holding figure from 1.20 to 1.24 Nm. It supplies no matching EM542S torque curve at the four [required speeds](../results/sourcing/drives.csv). The [fieldbus product listing](https://www.profibus.de/produkte/produktkatalog/rl-fb-proi-profinet-irt-i-rl-fb-proi-profinet-irt-fo) does not identify an installed module, firmware or process image.

Create a new private folder outside the checkout. The command includes both the curve and rail templates alongside the earlier request forms.

```bash
python -m tools.sourcing --init "$HOME/openweld-private"
python -m tools.sourcing --folder "$HOME/openweld-private"
```

For rail review, keep the first four CSV columns and row order. Enter each observed length, positive uncertainty in mm and a relative path to a separate supporting record inside the folder. Set `150_procurement.stock_reconciliation_file` to `rails.csv` in the private request. The checker reports which of the two nominal values lie inside each interval. Both and neither are possible. Other document names receive the original attachment check. No automatic check resolves a conflict, verifies a signature or releases a purchase.

The [56 input fields](33-sourcing.md), 89 quotation lines, [physical commissioning](25-rehearsal.md), independent reviews, welding qualification and final acceptance remain outstanding.

## Reproduce

Use the [engineering environment](18-digital.md). Regenerate CAD and ngspice separately when their dependencies are available. The digital check uses the saved STEP and circuit evidence for regression tests.

```bash
python -m cad.arc_one.short_pivot --out build/r150
python -m tools.reservation_trial --out build/limits
python -m tools.envelope_trial --out build/limits
python -m tools.edge_spice --split --out build/limits
python -m tools.twin_trial --out build/twin
python -m tools.verify_station --full
```

The dashboard reads checked-in result tables. Open the saved file locally in a browser. The [offline installer](37-twin.md) also includes the revised page.
