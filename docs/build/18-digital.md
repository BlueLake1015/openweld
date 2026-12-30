# OpenWeld v24 digital engineering review

**Later finding.** The [v28 material study](19-moving.md#batch-7--material-and-head-clearance) found interference with a 3 mm buildup using the original pass offsets on the moving profile example. The replay below omits this material.

Download the [gantry replay](../results/digital/twin.html) and open it locally in a WebGL browser. Select **Machine**, **Tool** or **Seam**, drag to rotate, and click the chart to move the replay. **Variable feed** shows sensor and controller simulation. **Offline plan** and **Updated plan** show geometric previews before and after the synthetic displacement. The viewer embeds its own data and has no machine connection.

**Engineering hold.** All [17 commissioning records](../../hardware/arc_one/pilot/validation.csv) remain unresolved. The [coverage table](../results/digital/coverage.csv) maps phases 13–24 to the [36 work packages](../results/priorities.csv), evidence, tests and remaining dependencies. This version extends the Arc One T30 study. The separate historical PAROL6 live commands are outside this workflow.

## Batch 1 · Design changes

Start with the [13-sheet review set](../../cad/arc_one/extension/E24.pdf), [editable models and flat DXFs](../../cad/arc_one/extension/), [terminal schematic](../../hardware/arc_one/cell/OW-CAB2/OW-CAB2.pdf) and [B22 breakout](../../hardware/arc_one/cell/OW-B22/OW-B22.pdf).

| Assembly | Supersedes or adds | Unresolved before fabrication |
|---|---|---|
| G10 | Right cover G11, two mirrored G12 front leaves, eight G13 backing plates. The donor already models rear and left screens | Confirm the ten disputed stock lengths, middle rail access, panel materials, hinges, handles and retention. No protective performance is established |
| F10B | Replaces F12 with a modified deck and adds two F17 stops opposite F14. F15 and F16 remain fasteners | Zero nominal end play. Check coupon loading, expansion, clamp load and pilot bore engagement |
| C10 | X service loop with 590 mm nominal centreline, 60 mm radius and two C11 end plates | Solid envelope only. Select the chain, support structure, hoses and strain relief. Y and Z service paths remain open |
| CAB2 | Replaces the lower drive reservation in CAB1 with 32 candidate signal positions on a rail | Check signal integrity, cable choice, protection, power, heat and site constraints. The schematic only covers command and A/B signals |
| OW-B22 | Separate passive inspection cards for the ends of a detached five-cable B22 loom | Check drill and connector fit. The five return nets stay separate for continuity review. No powered interface |

The [flat blank schedule](../../cad/arc_one/extension/blanks.csv) uses local lower-left X and Y in mm. [Screen results](../../cad/arc_one/extension/screen.csv) compare the panels, stops and three carrier positions against bounding boxes over the restricted T30 range. An earlier stop position overlapped the possible nozzle envelope. The revised stops occupy local Y intervals 19–34 and −34 to −19 mm. The screen reports no candidates after the change. The carrier is sampled at X 75, 190 and 250 only.

The [combined STEP report](../../cad/arc_one/extension/assembly.json) covers a single reference pose. The integrated version retains the 1,233 selected donor solids, adds the 21-part T30 head and uses F10B, G10, C10 and CAB2. The model includes provisional envelopes and disconnected support reservations. Source hardware inherited from the donor CAD does not select a controller or establish an electrical connection. [T31 still lacks the OEM retention geometry](15-head-conversion.md).

[OW-CAB2 and OW-B22 engineering notes](../../hardware/arc_one/cell/README.md) include source regeneration and check commands. Inspect the [signal schedule](../../hardware/arc_one/cell/CAB2/terminals.csv) and [bundle studies](../../hardware/arc_one/cell/CAB2/bundles.csv) with the earlier [eight interface sheets](../../hardware/arc_one/cell/interfaces.pdf). Nine KiCad schematics and seven PCB projects passed the configured checks locally. The KiCad CLI reported a missing API schema. Default exclusions and custom passive symbols limit the checks. The review Gerbers, plots and drill files have no manufacturing approval.

## Batch 2 · Two-section tracking

The [replay generator](../../tools/digital_trial.py) creates a first scan and a changed follow scan. Two shallow synthetic V grooves occupy X 147–185 and 193–233 mm with variable widths from 1.9 to 4.3 mm. The new variable-feed model assumes a fixed orientation and 60 mm lead. It uses pre-registered groups of five profiles. All five repeats share a pose. Real repeat timing, optical registration and sensor acquisition remain unverified.

- [Burst review](../../openweld/tracking/adaptive.py) fits each repeat with the existing geometric detector. At least three valid returns are required. Mixed flat and groove evidence, excessive spread, a raised tack hint, inconsistent endpoints or missing stations reject the pass. The score reflects agreement and coverage. It has no probabilistic interpretation.
- The follow filter adjusts gain with score and bounds corrections within each continuous section. A fresh section initializes from its first validated observation. At least three flat stations separate sections. A rejected pass is discarded and a fresh scan is required. There is no automatic resumption across a lost seam.
- [Trial results](../results/digital/path.json) contain the two sets of 39 and 41 targets, the complete observation history for the follow pass and nine fault diagnostics. Feed varied from 1.80146 to 4.69854 mm/s. Using callback position instead of the exposure station would shift X by up to 0.42449 mm in this example. Peak synthetic target discrepancies were 0.004334 mm Y and 0.001481 mm Z. These measure reconstruction of a generated scene.
- The offline planner builds three geometric layers with six transfers, approaches and retracts, then returns home. The 128 mm clearance height is a simulation choice. The complete piecewise-linear route goes through the T30 box and rail screen, including segment interiors. The updated route is 998.03289 mm. The screen retains 276 original box candidates and zero involving T30 additions. Separate tests inject forbidden tip boxes between waypoints. The screen uses the earlier T30 assembly plus the separate E24 study above. It cannot certify clearance through unmodeled services, deposited material or moving joints.

The new replay covers visible V grooves and synthetic clipping. The [recorded profile comparison](17-acceptance.md) remains the basis for the limits under reflection. No reliable detection of an unmarked, optically invisible zero-gap stainless seam has been demonstrated. No neural prediction fills a rejected observation.

## Batch 3 · Controller and desktop

The [native replay](../../firmware/process_sim/variable.c) integrates a 1 ms X feed and lagged, quantized Y1, Y2 and Z feedback. The compiled IEC block runs every 10 ms. Scheduled observations are supplied from the synthetic review, then admitted at their recorded availability times. X crossings must agree with the simulated capture ticks. Motion across the deliberate gap interpolates in virtual space with the active phase off. PLC timing uses the known feed schedule and a modeled handshake. The existing constant-speed LinuxCNC replay remains separate.

[Controller trials](../results/digital/controller.json) exercise both byte orders. A missing observation, simulated gas loss, link failure and Y disagreement each latch a fault. Each fault is challenged with another 100 start requests. The [50 ms trace](../results/digital/trace.csv) shows the first normal replay. The 128 meshes in the viewer represent selected STEP components, the modeled head and F10B. The scanner lines are symbolic. The viewer displays one saved example independent of the selected desktop job.

The accelerated run repeats one 95-station data set 2,000 times in one native process. The clock advances 94,692,000 virtual ms, about 26.3 hours. The fixture is re-indexed between passes and active IEC state starts fresh for each of the 4,000 sections. An independent idle IEC instance persists across 9,469,200 cycles and latches a final link failure. The 0.002254 mm peak following residual compares the modeled axes to their commanded trajectory during the active phase. This exercise cannot determine actual tracking accuracy, thermal endurance, controller scheduling or memory behavior of a continuously active plant.

### Local installation

The tested Linux environment uses Python 3.12 with venv and Tk, Git, Make, C/C++, Autoconf, Automake, Bison, Flex, Cairo and OpenGL runtime libraries. On Ubuntu 24.04 the system packages are `python3.12-venv python3-tk automake bison flex build-essential libcairo2 libgl1 libxrender1 libxext6`. See the [pinned Python packages](../../tools/review-py312.txt). Installation needs a package index or cache. MatIEC comes from the full archive or the [pinned compiler bootstrap](16-station.md). Run from the repository root in a fresh checkout.

```bash
bash tools/install_review.sh
source build/review-env/bin/activate
python -m tools.desk
```

Select **variable feed** in the designer role. In **Teach and calibration**, click the plan view, jog Z, record points or undo. Load the reference fiducials and select **Inspect residuals** to compare fit and independent checks. Save the draft, switch to a different reviewer, approve for simulation and use the operator role for the trial. Choose **normal** or one of four controller faults. The job number, seed and byte order affect this trial. Points and calibration remain annotations. The default database disappears on exit. Use the [persistent role setup](16-station.md) for a database on disk. Roles are cooperative local controls.

## Batch 4 · Materials, recovery and acceptance

[Equipment](../results/digital/equipment.csv) lists 86 items across four scopes. [Components](../results/digital/components.csv) contains 87 board groups including the two B22 cards. Keep assembled prices separate from underlying parts and do not populate DNP positions. The [catalog breakdown](../results/digital/cost.json) covers only eight lines. Missing prices, competing configurations and unselected services prevent a total. [Sourcing candidates](../results/digital/sourcing.csv) include links to individual Panasonic resistor listings and Samtec connector drawings. Review value, tolerance, dissipation, plating, footprint, drill fit and mating orientation before any substitution. No purchasing or fabrication was initiated.

### Assembly review sequence

1. Reconcile [source stock](../../cad/arc_one/conversion/stock.csv) and the rail and screw discrepancies. Freeze the frame and axis datums before deriving supports.
2. Review F10B and the removable stops with coupon tolerance, then T30, scanner protection, the insulated coupling and tool retention. Hold T31 until the actual OEM stack is available.
3. Recheck the carrier and services across travel. Review G10 access and guard interfaces with the site requirements. Recompute the collision screen after every change.
4. Reconcile CAB2 space and reference tags with FB4, separate drive and bench references, and the final design review. No production wiring is specified here.
5. Check every board variant, component population and harness identity before considering fabrication. Keep the unpowered B22 inspection fixtures separate from the powered instrument designs.
6. Close the design review with the [service](../results/station/service.csv) and [commissioning records](../results/station/evidence-template.csv). Hardware and process evidence must come from separate qualification.

### Reproduce the review

Use a copy of the equipment CSV for supplier, reference, unit net EUR and expiry entries. Use a new destination for each SQLite copy. The same operation restores a snapshot to a fresh filename and checks schema, database integrity, foreign keys, recipe digests and record counts. Inspect the restored desk history before adopting it. A snapshot provides no independent archival or access assurance.

```bash
python -m tools.material_review --input quotes-copy.csv --as-of 2026-12-22
python -m tools.desk_copy review.sqlite backup.sqlite
python -m tools.desk_copy backup.sqlite restored.sqlite
python -m tools.verify_station --full
```

The full check propagates its Python environment to shell subprocesses. For floating-point values in the curve data, fiducials, replay payload and variable path it permits an absolute difference up to 1e-12 across numerical libraries. It checks structure, integer and Boolean fields exactly. The older shadow replay accepts up to two units in the last place when comparing recomputed Y and Z to recorded coordinates. It uses the original recorded reference to calculate the replay offset. The full check rebuilds the native programs, compares generated software and material records, runs the legacy matrices and executes pytest. CAD, KiCad, browser and ARM checks are separate. The following optional commands regenerate the review in a working copy. Obtain the pinned source STEP via the engineering archive or `python tools/fetch_arc_one.py`. Use a new cache filename after a CAD change. The combined ZIP destination must be absent.

```bash
python -m cad.arc_one.extension
python -m cad.arc_one.extension_sheet
python -m cad.arc_one.extension --combined build/E24.step.zip
python -m tools.digital_trial --out build/digital
python -m tools.variable_trial --out build/digital
python -m cad.arc_one.twin --out build/digital --cache build/new-mesh.json
bash hardware/arc_one/cell/verify.sh
```
