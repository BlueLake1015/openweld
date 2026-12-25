# Batch 36 · Frame, assembly tolerances and rotary feasibility

[Interactive frame](../results/twin/review.html) · [72 calculations](../results/mechanics/modes.csv) · [Element records](../results/mechanics/members.csv) · [Rotary CAD](../../cad/arc_one/gimbal/)

**Hold for mechanical review.** The baseline stays fixed in orientation. This study adds a finite element model of the main structural load path and a separate rotary concept. Neither is a fabrication release.

## Frame calculation

The [frame solver](../../tools/frame_trial.py) reads the [1,444-solid inventory](../../cad/arc_one/m92/solids.csv). It places nodes at the four uprights, two rail supports, gantry, slide, Z extrusion and tip. The head is represented by one equivalent beam and lumped load. The lower and upper cross members tie the uprights. Four optional diagonal members represent a bracing study without any mounting or interference assumptions of their own. CAD Y points up. Negative CAD Z points along pilot Y.

Each straight member uses 12 local degrees of freedom for axial, torsional and two bending responses. The solver transforms member stiffness into world coordinates, assembles lumped masses and section inertias, fixes all four feet, checks static equilibrium and solves the first three generalized eigenvalues. Tests compare all three element orientations with the analytical cantilever solution. The experiment spans the low, reference and high pilot poses, two wall thicknesses, both bracing options, 4.444 and 7.444 kg at the tool and one, two or four elements per span.

The section approximations are closed square tubes of 30, 35 or 40 mm outside dimension with assumed 69 GPa elastic modulus, Poisson ratio 0.33 and density 2,700 kg/m³. Loads include gravity on the equivalent members, a 2 kg slide allowance and a separate static equivalent of tool acceleration [3, −2, 2] m/s². The peak reported stress is the maximum absolute axial stress plus both absolute bending contributions at an element end. It excludes shear, local holes, joint slip and stress concentrations.

| Reference pose, 7.444 kg, four elements per span | First mode, Hz | Gravity displacement in CAD Y, mm | Acceleration displacement in CAD Z, mm | Peak normal stress, MPa |
|---|---:|---:|---:|---:|
| 1.5 mm wall | 9.923 | −0.706 | 0.226 | 8.347 |
| 1.5 mm and braces | 10.121 | −0.700 | 0.201 | 8.306 |
| 3 mm wall | 13.102 | −0.417 | 0.127 | 4.883 |
| 3 mm and braces | 13.360 | −0.414 | 0.113 | 4.860 |

The 3 mm braced first mode changed from 13.345 to 13.360 Hz when doubling the final mesh. The largest change in this table comes from the assumed section stiffness. The load model omits the actual slotted cross sections, bearing stiffness, screw rotation, drive inertia, fixture compliance, moving hoses, enclosure, weld heating, collision and fatigue loads. A complete as-built assembly analysis needs the missing section and joint information. The load cases provide no allowable stress rating. The [dashboard](../results/twin/review.html) shows line elements with magnified nodal displacements. The view excludes intermediate beam curvature.

## Tolerance stack

The [24 stack cases](../results/mechanics/tolerances.csv) add radial registration and tilt at the [T35–37 grip lengths](31-production.md). Each case subtracts the assumed radial positioning error, registration error and grip times tangent of tilt from the available radial clearance at minimum bore. Two T35 cases and three T37 cases have negative margin. T36 retains as little as 0.002 mm. With 0.05 mm radial error, 0.03 mm registration and 0.01° tilt the margins are 0.140, 0.191 and 0.173 mm respectively. This is a candidate allocation for review. Actual bore tolerances, material, thread engagement, retention and loaded fit remain open. No change has been made to nominal sliding contacts or the ten unresolved stock conflicts.

## Rotary concept

The [parametric gimbal](../../cad/arc_one/gimbal.py) uses the existing 385 mm collision-unit centre as a hypothetical pivot. It adds nested rings with four pin envelopes and a neutral and tilted comparison. The tilted case uses the largest sampled orientation shift. The axes correspond to pitch about negative CAD Z followed by roll about CAD X. The original flange blank overlaps the outer ring by 3,045 mm³ and the tilted collision-unit envelope by another 4,157 mm³. The R31 alternative removes the shelf and joins the ring to a relieved plate with two webs. It preserves the four plate holes. Compare [original tilted](../../cad/arc_one/gimbal/tilted.step) and [revised tilted](../../cad/arc_one/gimbal/revised-tilted.step).

The [pair checks](../../cad/arc_one/gimbal/rotary_pairs.csv) cover 13 original and 12 revised solids at each pose. The revised envelope shows zero positive volume at these two poses. Some parts have zero separation. The model omits retention, actuation, bearings, insulation, all surrounding assemblies and intermediate swept positions. In particular there is no validated connection from the inner ring to the provisional collision unit. The original 30 mm interface discrepancy is unresolved.

**The 385 mm pivot is incompatible with the restricted travel.** Only 17 of 80 [sampled carriage demands](../../cad/arc_one/gimbal/travel.csv) fit. The [pivot comparison](../results/mechanics/pivot.csv) adds each correction to the actual sampled tip position before testing all three limits. A 200 mm virtual pivot fits all stations with just 0.112 mm remaining in Y. At 150 mm that remainder is 1.412 mm. Neither shorter pivot has an established mechanism. Angular differences stay inside each section and omit transfer. Maximum sampled rates are 0.388°/s roll and 0.890°/s pitch. No rotary commands are generated.

```bash
python -m tools.frame_trial --out build/mechanics
python -m tools.rotary_limits --out build/mechanics
python -m cad.arc_one.gimbal --out build/gimbal
```
