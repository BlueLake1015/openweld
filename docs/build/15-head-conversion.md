# T30 head and gantry travel study

**Do not use the original simulated home or travel limits for the conversion.** The T30 design is a CAD and software study. The 60 mm scanner lead, 120 mm tool projection and 40 mm change to Z registration are design choices. No equipment was connected and no welding took place. All [17 commissioning checks](../../hardware/arc_one/pilot/validation.csv) remain unresolved.

## Review the design

Open the downloaded [3D viewer](../results/travel/viewer.html) in a browser with WebGL enabled. Drag to rotate, scrub the recording or switch between buffered and point-by-point motion. The meshes come from the modeled head and F10 fixture. The viewer omits the surrounding machine. Both recordings are simulations.

| Artifact | What it contains |
|---|---|
| [Mechanical drawings](../../cad/arc_one/conversion/T30-review.pdf) | Four sheets for the head, spine, bracket and scanner interface |
| [Head STEP](../../cad/arc_one/conversion/T30-head.step) and [individual parts](../../cad/arc_one/conversion/) | 21 head solids, T30 through T34 STEP models, four planar DXFs and a [bore schedule](../../cad/arc_one/conversion/bores.csv) |
| [Conversion parts](../../cad/arc_one/conversion/variant.csv) | Changes to the [equipment register](../../hardware/arc_one/cell/equipment.csv), including missing fasteners and OEM retention |
| [Source BOM](../../cad/arc_one/conversion/source-bom.csv) and [solid index](../../cad/arc_one/conversion/source-solids.csv) | Assembly occurrences, retained quantities, STEP paths, movement groups and bounding boxes |
| [Travel report](../results/travel/review.json) | Rail bounds, possible overlaps and playback diagnostics |

### Procurement discrepancies

The [pinned source](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne) describes MGN15 rails and T8×8 screws. Its CAD names four 700 mm and two 800 mm MGN12R rails, twelve MGN12H carriages, four T8×4 screws and four matching nut blocks. Each carriage contains ten solids. The [inventory reader](../../cad/arc_one/inventory.py) counts leaf occurrences, so it reports twelve carriages. Physical rail type and screw lead remain unknown. Preserve the [signed travel survey](13-drive-bench.md) and verify the actual bolt patterns.

Of [31 modeled extrusions](../../cad/arc_one/conversion/stock.csv), six enclosure members named 1,100 mm span 1,200 mm in STEP and four named 1,600 mm span 1,750 mm. Resolve those ten entries against drawings and the intended frame before cutting. An axis-aligned bounding span provides no machining allowance. The 1,046 source occurrences across 89 names include legacy electronics, internal parts and multi-body components. They do not form a purchase order. Avoid double-counting the original assembly, the existing equipment register and the T30 variant.

### Tool and scanner interfaces

The [Fronius iWave Robotics instructions](https://manuals.fronius.com/html/4204260434/en-US.html) list a straight TTB 450i W R at 300 mm length and a 115 mm diameter, 90 mm long, 1 kg CrashBox/i TIG/PAP family. This study uses those dimensions. The PAP unit is intended for a specific robot arm. Suitability for a Cartesian mount, version, retention pattern, insulated interface and load response are unconfirmed. **T31 is an unfinished blank** with a provisional service hole. The collision device cannot be secured as drawn.

The 24 mm nozzle diameter, 44 mm body diameter and 64 × 40 mm cylindrical coupling space are assumed. The nominal nozzle gap at the pilot centre is 3 mm and serves only to place the CAD. Confirm the full OEM stack, electrode datum and scanner optical path. The earlier S01B and S02 parts are omitted. T32 and four T33 posts support the scanner envelope with the existing S03 through S07 studies. T34 seats project from the Z extrusion face. Confirm actual slot centres, fastener engagement and bracket clearances. Tool, cable, air and coolant paths are incomplete.

The [head load table](../../cad/arc_one/conversion/head-loads.csv) assumes 2,700 kg/m³ for modeled metal parts, 2,500 kg/m³ for the pane, the published CrashBox family mass and 415 g for the scanner without its cable per the [scanCONTROL manual](https://www.micro-epsilon.com/fileadmin/download/manuals/man--scanCONTROL-30xx--en.pdf). The partial result is **4.444 kg**. The [load study](../../cad/arc_one/conversion/load-study.json) uses geometric centroids and gravity. It adds hypothetical loads of 1.5 or 3 kg at the tool axis to show sensitivity. The static moment is about the support line on the extrusion face. No compliance, dynamic, brake, trigger or strength rating follows from it. Weigh the moving stack, include the column, drive and services, then revisit the [torque study](../../hardware/arc_one/cell/torque.csv).

## Travel and interference findings

The [combined study](../../cad/arc_one/conversion/assembly.json) removes the donor build platform, two hose clamps and the original torch assembly. It retains 1,233 source solids and adds 21 head, ten fixture and 22 cabinet solids. The exported STEP re-imported with 1,286 solids. The cabinet remains a space study. The old cable corridors are omitted. At the reference pose, checks found no positive-volume intersections involving added parts above 0.0001 mm³.

Pilot X, Y, Z correspond to STEP X, negative Z and Y. At pilot (190, 290, 100), the nominal tip is above the F10 centre. [Pose data](../../cad/arc_one/conversion/pose.json) records the source offsets. Movement groups are engineering assignments from the STEP assemblies. The bridge translates in Y, the carriage in X and Y, and the Z extrusion and head in all three. No skew, rotation, screw rotation, switch deflection or structural deformation is modeled.

- **First registration** placed the upper Z bound for full carriage coverage at 228.9674 mm. The prior 243 mm virtual home exceeded it by 14.0326 mm. The [rigid-body sample](../../cad/arc_one/conversion/flag.csv) also found an overlap between the moving bracket and switch geometry at pilot Z = 100. Switch interaction can be intentional. The rigid model cannot predict switching or allowable overtravel.
- **Revised registration** lowers the Z column by 40 mm at the same tip position. The upper Z coverage bound becomes 268.9674 mm. At Z = 140 the modeled bracket again overlaps switch geometry. The original home also produces potential overlaps of T34 seats with the limit and drag-chain brackets. Rail coverage alone is insufficient.
- **Y coverage** ends at 511.6283 mm against the prior 580 mm simulated maximum, a 68.3717 mm deficit. The [rail table](../results/travel/rail-span.csv) uses the total extent of the carriage solids and the matching rail ends. These geometric bounds are not machine limits.

The [translation analysis](../../tools/travel_review.py) subtracts shared motion and computes box overlap intervals for every pair of different movement groups. It retains [1,816 candidate pairs](../results/travel/candidates.csv) over the original simulation range. Each path segment is checked against those intervals, including between its endpoints. Box faces are rounded to five decimals in mm. The broad screening step ignores penetration below 0.0001 mm at range boundaries. It does not impose a real clearance allowance.

A separate [T30 simulation configuration](../../motion/bench/t30.ini) uses X 75–250, Y 285–295 and Z 98–130 mm. Its fictional home is (77, 290, 290, 128) for X, Y1, Y2 and Z. It shares the existing simulated switches and feedback loopback. The region contains the study paths. It has no established relationship to physical limit switches. **Do not install these settings on machinery.**

Within that smaller region there were no candidate pairs involving the new parts. The 298 remaining reference pairs include guides, rails, screws, nut blocks and mounts. The [solid check](../../cad/arc_one/contacts.py) evaluates each at 10%, 50% and 90% of its clipped overlap interval. All [894 sampled intersections](../results/travel/sampled-contacts.csv) had no positive volume above 0.0001 mm³. These samples cannot exclude contact between samples, errors in movement assignments or clashes with unmodeled devices. The path checks include scan, follow and three previews for each of five synthetic joint types.

## LinuxCNC replay

An isolated LinuxCNC userspace session with private IPC, no field driver, no network and an unprivileged user ran the T30 configuration. A temporary headless display replaced Axis. Both runs homed the four simulated joints. A seed-zero synthetic groove with 60 mm lead produced 87 corrected root positions at X 147–233 mm. The first run sent one point at a time and waited for each arrival. The second buffered the same points with 0.005 mm blending tolerance. Both requested 3 mm/s along the path after approach. The exported samples are the virtual joints' actual-position fields with command loopback, not encoder measurements. The repository provides the configuration, saved traces and offline audit. It does not ship a machine command sender.

| Measurement | Point by point | Buffered |
|---|---:|---:|
| Samples retained | [1,586 including approach and arrivals](../results/travel/positions.csv) | [1,897 across the root pass](../results/travel/buffered.csv) |
| Elapsed time between first and last target | 32.174 s | 28.707 s |
| Longest reported task cycle | [168.327 ms](../results/travel/simulation.log) | [111.741 ms](../results/travel/buffered.log) |

The X-only reference for 86 mm at 3 mm/s is 28.667 s. The peak sampled differences from linear interpolation at the recorded X were 0.0049224 mm in Y and 0.0049533 mm in Z for the buffered pass. These quantify a single simulator run, including blending. They do not measure sensor or machine accuracy. Both POSIX sessions reported two excursions over ten times the requested 10 ms task period. These results cannot qualify a real-time host.

## Reproduction

The saved-data audit needs NumPy and the project environment. It regenerates the report from the saved virtual positions, geometry tables and synthetic profiles. The optional JSON input is an array of 2–2,000 pilot XYZ triplets. It reports possible overlaps without issuing motion commands.

```bash
python -m tools.travel_review
python -m pytest tests/test_travel.py
python -m tools.travel_review --path path.json
```

With the [pinned sources](../../hardware/arc_one/README.md), CadQuery, Matplotlib and CairoSVG, the following commands regenerate engineering outputs. Use a new destination ZIP. The generators overwrite local study files.

```bash
python -m cad.arc_one.inventory
python -m cad.arc_one.conversion --combined OpenWeld-T30-cell.step.zip
python -m cad.arc_one.conversion_sheet
python -m tools.travel_review
python -m cad.arc_one.contacts
python -m cad.arc_one.travel_view
```

Before advancing the design, obtain the OEM flange and tool geometry, resolve the rail and extrusion discrepancies, measure the assembled datums and complete the service routes and independent safeguards. The [priority register](../results/priorities.csv) tracks the remaining work.
