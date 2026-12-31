# Integrated Arc One layout

> Earlier studies for a TIG torch. The machine to build is in [`cad/gantry`](../gantry/), described in [the mechanical design](../../docs/build/03-mechanical.md).

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

Full STEP, zipped · [Additions only](cell/additions.step) · [Placement table](cell/placement.csv) · [Checks](cell/fit.json)



This study combines the original Arc One geometry with a 30 mm scanner lead, modified head plate, window carrier, keeper, sacrificial pane, provisional air-knife and service-loop volumes, OW-G01 coupon, support riser and a separate open-front cabinet. Source STEP X is travel, Y is vertical, Z is transverse. Units are mm. The imported machine is a single reference compound to avoid duplicate assembly-name conflicts. It retains all 1,257 solid instances. The 36 additions re-import with the base as 1,293 solids. Original equipment such as the Duet is still present in the reference geometry. The LinuxCNC layout reserves alternative equipment space. The old torch and replacement scanner envelope are references.

The cabinet is a 1,000 × 1,200 × 350 mm design envelope. Its backplate carries coloured planning volumes for the drives, protective logic, process PLC, computer, I/O, supplies, terminals and ducts. It is not a vendor enclosure, mounting drill plan or thermally validated panel. The green routes reserve space only. Flexible lengths, panel transitions, strain relief, shielding and penetrations remain open. The drawing omits outer screens for visibility.

The protected mount supersedes S01 in the model. The [S01B](cell/S01B-plate.step) adds two bores for the [frame](cell/S03-window-frame.step). [Pane](cell/S04-sacrificial-pane.step) and [keeper](cell/S05-keeper.step) are separately replaceable concepts. Check real edge distances and fasteners, approved pane material, reflected light, optical calibration, contamination and head temperature. The nominal 3 mm study gap from nozzle envelope to coupon top is a layout assumption. It is not a weld setting. The coupon sits on an [unqualified riser](cell/FX-riser.step). Clamping, the process torch, collision interface, actual lines and fasteners are incomplete.

The [generator](cell.py) checks solid intersections at the imported pose and computes conservative bounding boxes for each new head part over a straight positive X translation of 94 mm plus lead. It excludes the local torch and carriage group moving with the head from this box comparison. Both 30 and 60 mm studies returned no candidates against the remaining source geometry. Only the 30 mm layout is in the combined STEP. No complete axis sweep, reach proof, load test, optical ray trace, guard or replacement-torch validation was performed. Neither configuration is a fabrication release.

Regenerate from the project root using the CAD extra. Run `python tools/fetch_arc_one.py`, `python -m cad.arc_one.gauge`, `python -m cad.arc_one.cell`, then `xvfb-run -a python -m cad.arc_one.cell_view` for the optional rendering. The first command populates the ignored machine sources. The generator needs the pinned STEP export. Review [source attribution](../../LICENSES.md) and the [commissioning hold](../../hardware/arc_one/pilot/cabinet/README.md).

## T30 alternative

The [conversion guide](../../docs/build/15-head-conversion.md) covers the alternative [T30 head](conversion/T30-head.step), [drawing set](conversion/T30-review.pdf), [motion groups](conversion/source-solids.csv), [component counts](conversion/source-bom.csv) and [fixture replay](../../docs/results/travel/viewer.html). This study removes the original torch, changes the position of the Z column, and retains the F10 fixture. Use its own travel analysis. The old cabinet cable corridors and sensor plate do not transfer to this variant.
