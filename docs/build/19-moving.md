# OpenWeld v28 moving profile review

Download the [standalone inspector](../results/moving/inspect.html) and open it in a browser. Click the plot to select a station. Compare **Scan** and **Follow** on **Y** or **Z**. At the initial station, choose repeats 1, 2 and 3 to see a missing return, clipping and a usable profile. Change the material study and the controller fault independently below the plots.

**Engineering hold.** The original three-pass path intersects the tall simulated buildup. Its raised alternative is a geometry experiment. All [17 commissioning records](../../hardware/arc_one/pilot/validation.csv) remain unresolved. These tools only read local data or run isolated simulations. No hardware was connected.

## Batch 5 · Moving exposure registration

The [reader](../../openweld/tracking/moving.py) and [fixture generator](../../tools/moving_scan.py) replace the shared pose assumption in the [v24 burst study](18-digital.md) for this new trial. Both [scan](../results/moving/scan.jsonl.gz) and [follow](../results/moving/follow.jsonl.gz) contain 95 stations, with five separate exposures per station. The 1 mm station grid spans X 143–237 mm. The assumed fixed scanner lead is 60 mm. The two visible V sections span X 147–185 and 193–233 mm.

Each gzip JSONL file starts with an `openweld.moving.v1` header and a synthetic survey. A station row has a zero-based station number, availability in nanoseconds and five frames spaced 2 ms apart. A frame includes identity, capture time, two independent time samples of X, Y1, Y2 and Z, and 601 integer heights in micrometres across a 12 mm crop. A missing optical return has a null height array. A missing frame invalidates the burst. The two Y scales have opposite count signs. A single timebase, known exposure timing and fixed extrinsics are assumed.

The receiver checks identity, order, alarm status, the encoder bracket, motion and latency. It interpolates the pose at each capture, fits each usable V separately and translates its Y and Z to the first exposure frame before comparing the roots. The original agreement and endpoint gates still apply. The model groups the small X displacement over the burst into one station. It does not undo variation in groove shape within that interval. Peak X span was 0.0375 mm. The survey, quantization and noise are synthetic. Vendor acquisition, independent labels, arc light and an unmarked zero-gap seam remain open.

## Batch 6 · Feedback and controller state

[Moving trial](../../tools/moving_trial.py) generates follow profiles from the simulated head pose reached at each exposure. A result becomes available only at the burst's modeled arrival time. Lagged Y1, Y2 and Z follow the accepted targets on a 1 ms clock. Feed and PLC timing use the known synthetic X schedule. The simulation includes one interpolated gap crossing with a modeled lift and no active tracking phase. The trajectory through that gap requires both ends. Rejected observations cannot create a new gap or supply a replacement target.

One [compiled IEC instance](../../firmware/process_sim/process.st) spans the two sections. Its 10 ms peer preserves job selection, heartbeat history and any fault. The model accepts a section change only after completion in phase 50 with idle feedback. Phase 55 waits for a new low and rising start edge. A premature or repeated section request faults. No change of section clears phase 90. The modeled request and feedback include lead and tail times around phase 30. This is a handshake model without field bindings.

[34 controller trials](../results/moving/runs.json) cover both byte orders. Two completed and 32 latched. The latter include frame loss, late delivery, invalid counters, skew, tack hints, blindness, unexpected flats, controller faults and out-of-order transitions. Each fault was challenged for 100 more scans with start and section requests asserted. The [trace](../results/moving/motion.csv) records the first normal run every 50 ms plus transitions and the final sample. Inspector arrival times interpolate between those records.

| Seed 41 · 47.345 s virtual run | Y | Z |
|---|---:|---:|
| Peak target difference from generated roots, mm | 0.003626 | 0.001937 |
| Peak virtual axis difference at 80 root stations, mm | 0.004386 | 0.002688 |

The second row interpolates unquantized simulated mean Y and Z at each station X. During phase 30 the maximum individual rounded axis discrepancy from its own command was 0.002885 mm. None of these measures physical tracking accuracy, real-time scheduling or weld quality. The older endurance run still resets the active block between sections.

## Batch 7 · Material and head clearance

The [route study](../results/moving/clearance.json) compares three paths of 253 legs. Each has 234 track legs across three passes. The [material model](../../tools/buildup.py) adds a rectangular strip after each completed track leg, spanning the endpoints in X and their Y range plus 1.5 mm on each side. Each strip extends from the flat coupon top at Z 97 mm to an assumed absolute height. Mid-leg formation of the current strip, pooling, distortion and changes to the deposited shape are omitted. The synthetic groove and the nozzle path do not define a physical coupon preparation or standoff.

The screen intersects the XY intervals of all 21 translating head boxes with earlier material and evaluates the lowest vertical gap on each overlap interval. Approach, transfer, track, retract and final return are included. The [strip schedule](../results/moving/strips.csv) records the updated low study. The high study uses the same footprints. A separate conservative box contains the X carrier through its restricted stroke because the bend moves at half the carriage displacement and the moving foot translates one-to-one. No carrier candidates were found against the T30 travel bounds and added panels and stops. That test assumes fixed transverse carrier placement. The original 276 donor box candidates, service supports and moving Y/Z routing remain unresolved.

| Follow path | Cumulative buildup above plate, mm | Path rises, mm | Minimum gap, mm | STEP at leg 244 |
|---|---|---|---:|---|
| Original, low | 0.5 / 1 / 1.5 | 0 / 0.5 / 0.5 | 0.943512 | [Low](../../cad/arc_one/buildup/B28-low.step.zip) |
| Original, high | 1 / 2 / 3 | 0 / 0.5 / 0.5 | **−0.556488** | [Interference](../../cad/arc_one/buildup/B28-high.step.zip) |
| Raised, high | 1 / 2 / 3 | 0 / 1 / 2 | 0.943512 | [Raised](../../cad/arc_one/buildup/B28-raised.step.zip) |

The [CAD generator](../../cad/arc_one/buildup.py) builds horizontal slices of the union of earlier strips. At the same XY on pass 3, section 2, the provisional cylindrical nozzle and the tall original study intersect by **18.361938 mm³**. Both comparison poses have zero modeled overlap. The raised study first reaches its minimum on pass 1 and ties it at the comparison pose. [Solid checks](../../cad/arc_one/buildup/solids.json) measure the modeled nozzle before export. Each STEP was re-imported and checked for validity and 39 solids. The full swept check uses boxes. No continuous solid clearance or process qualification is implied.

## Batch 8 · Local inspection and verification

Follow the [v24 Linux setup](18-digital.md#local-installation) to install the pinned Python dependencies and compile the peer. In `python -m tools.desk` select **moving bursts**, save a draft as designer, review it as a different user, then simulate as operator. The desktop uses its saved seed, job and byte order. The standalone inspector always displays the included seed 41 evidence.

For a fresh local replay, use an unused output path for the first command. The reader also supports a single scan without the follow file.

```bash
python -m tools.moving_scan --scan docs/results/moving/scan.jsonl.gz --follow docs/results/moving/follow.jsonl.gz --out build/recovered.json
python -m tools.moving_trial --out build/moving
python -m tools.buildup --source build/moving --out build/moving
python -m tools.moving_page --source build/moving --out build/moving
python -m tools.verify_station --full
```

The full check rebuilds the peer, compares both decompressed acquisitions, controller records, material report, strip schedule and HTML with the repository evidence and runs the older suites. Separately, `python -m cad.arc_one.buildup --out build/solids` uses the recorded plans and local CAD code to regenerate all three STEP archives. Browser interaction and CAD regeneration are separate from the full check. See the [priority register](../results/priorities.csv) for unresolved dependencies.
