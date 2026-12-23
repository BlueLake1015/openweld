# Batch 24 · Commissioning rehearsal

**Physical commissioning has not started.** The [12-phase register](../results/commissioning/phases.csv) covers phases 151–162 and records the physical evidence still needed. The [34 factory and site records](../results/commissioning/blank/acceptance.csv) are blank. All nine [supplier and site dependencies](24-suppliers.md) remain on hold. The previous welding qualification entry V12 stays open for a separate phase. No circuit, machine, fieldbus or laser was connected. No part was fabricated, firmware flashed or weld performed.

Open [the dashboard](../results/commissioning/review.html) from a local file. It embeds only the simulation results. Use the Y/Z bias selector to compare the offline scan with the simulated online follower. Seed 41 drives the graph. The last table includes both seeds.

## What the simulations exposed

**A common reference error evades the tandem check.** The [bias study](../results/commissioning/bias.csv) offsets both Y encoder readings in the same physical direction, accounting for opposite count signs. It also tests Z and combined offsets. The bias affects both scan and follow acquisition. The comparison uses the unperturbed model geometry as its reference. Offline observations are the scan estimates. Online observations are interpolated positions of the simulated carriage at the 80 seam stations. Neither set is physical metrology.

| Seed 41 | Offline YZ RMS | Online YZ RMS | Virtual controller fault |
|---|---:|---:|---|
| Baseline | 0.001264 mm | 0.002413 mm | None |
| Y +0.100 mm | 0.100102 mm | 0.100009 mm | None |
| Y +0.150 mm and Z −0.100 mm | 0.180393 mm | 0.180172 mm | None |

The [24-pass drift study](../results/commissioning/repeated.csv) holds the offline scan fixed and adds 5 µm per pass to the two virtual Y channels. At 115 µm, the peak error against the synthetic Y reference reached 0.120356 mm. The largest internal following error on that pass was 0.004250 mm. All passes finished without a simulated fault. Each restarts the motion model and controller, changes seed and alternates word order. This isolates a repeatability failure mode. It cannot establish thermal stability, electromagnetic compatibility or duty cycle.

**Identity matters even when both switches change together.** The [switch study](../results/commissioning/switches.csv) enumerates 24 channel permutations and 16 inversion masks using the T30 simulated homing groups. Both the correct mapping and the swapped Y1/Y2 assignment fit the grouped observation. Only one assignment fits independent channel observations. This is a Boolean identity check. Switch polarity, physical squaring and stopping remain unverified. The [lead screen](../results/commissioning/leads.csv) tests all 16 combinations of synthetic 4 and 8 mm leads and rejects the eight unmatched tandem combinations.

**A single stop log can misstate elapsed time.** Dropping the first demand indication from the [synthetic example](../../hardware/arc_one/cell/example-stop.csv) moves the inferred onset one sample later. The same trace alone then reports 10 ms instead of 20 ms. An independently supplied event at 7.5 ms falls outside the altered bracket. The [witness comparison](../results/commissioning/stops.csv) detected all 12 injected changes. The test numbers are invented fixtures. They establish no machine limits.

## Hardware models and passive diagnostics

- The [clearance comparison](../results/commissioning/clearance.csv) uses the 250 Hz replay and the earlier three-pass T30 strip model. Two of eight scenarios show interference. With high buildup and 0.5 mm final rise, the nominal offline gap reaches −0.580562 mm and the updated gap reaches −0.556494 mm. Positive modeled gaps omit actual deformation, couplings, hoses and as-built errors. The model checks the M92 inventory count separately. It does not sweep every M92 solid.
- Seven board drill comparisons and the current KiCad review remain design checks. The [detached harness study](../results/commissioning/continuity.csv) recomputes connectivity for each single open, pairwise short and pairwise swap on 21 B22 conductors. The offline comparator found all 21 opens, 210 shorts and 210 swaps. It assumes complete connectivity observations. Contact resistance, intermittent and simultaneous defects remain unknown.
- The optional passive [ow_trace target](../../firmware/latch/CMakeLists.txt) records the last 32 consumed input changes and their raw ticks before completion or rejection. Its additional 260 bytes of static storage and per-event processing have not been qualified on a board. Two local builds produced identical binaries using Pico SDK 1.1.2 and Arm GNU 10.3.1. The original OWLAT3 and OWLAT3F builds matched their earlier digests.
- The [timing replay](../results/commissioning/timing.csv) checks the assembled PIO simulation against a separate arithmetic model of four staggered axes. Of 200 schedules, 96 completed and 104 hit the original ambiguity rejection. All 100 drifting schedules rejected. The analyzer identified X in 28 cases, Y1 in 24, Y2 in 28 and Z in 24. Twenty additional boundary tests place an edge from two ticks before to two ticks after each axis's strobe. The diagnostic history explains timing conflicts. It does not repair the capture, resolve electrical edge order or supply position data.

### OWTRACE1 format

The additional target uses the fixed 4 ms cadence. Only after capture stops, the diagnostic request D returns the trace and the existing request R returns the ordinary result or fault. There is no live output path to the controller.

The first line contains OWTRACE1 followed by sample rate, repeat ticks, state number, captured frames, consumed event count and retained count. Oldest-first rows contain absolute sample tick and 16-bit snapshot. The final END line contains a decimal CRC-32 over all numeric header and event fields encoded as unsigned little-endian 32-bit words. The reader reports adjacent edges only when the strobe and step are both visible and touch the terminal ambiguous event. A truncated history may have no identifiable edge. Ticks represent samples at 200 ns spacing. Do not equate trace timestamps with gate-relative OWLAT3F row timestamps.

## Review a private evidence package

Use a fresh private directory outside the repository. The command creates four templates. Alternatively extract the blank package into a private directory. Keep completed evidence and output files outside distributed archives.

```bash
python -m tools.commission_pack --init "$HOME/openweld-commissioning"
python -m tools.commission_pack --folder "$HOME/openweld-commissioning"
```

1. **Station surveys.** Use separate reference and observed CSVs for each run. Give both the same nonempty run identifier. Preserve station 0 through 94 and nominal X 143 through 237 mm. For present stations supply the state `present` and Y/Z coordinates in a common work frame. Use `absent` for no seam and leave coordinates empty. The observed survey may mark invalid data as `lost`. Loss at a reference seam also counts as a miss. RMS, 95th percentile and peak are radial errors on matched stations only. The optional `--limit-mm` argument reports individual exceedances of a supplied comparison value. No limit is assumed. The checker cannot establish that the reference was measured independently.
2. **Detached continuity.** The template has 290 terminals across the three existing study groups. The [connectivity reader](../../tools/harness_review.py) compares equivalent groups and reports opens or unexpected joins. It reads a completed survey file and has no field connection.
3. **Demand timing.** The [stop reviewer](../../tools/stop_review.py) accepts an optional `--witness-ms` value on the same recorded clock. It must fall after the preceding sample and at or before the first asserted sample. The conservative preceding-sample interval is retained. Physical evidence needs independent criteria and timing provenance.
4. **Acceptance.** Keep the first five columns and all FAT/SAT and V01–V17 keys intact. Leave unexecuted rows blank apart from their original fields and status. For observed records use `OBSERVED` or `DEVIATION`, a criteria description, relative evidence paths, witness, ISO date, configuration, machine serial and instrument ID. Enter the lowercase SHA-256 digests of the criteria and result files in their respective columns. Use one register per machine configuration. The report flags missing factory evidence, reused attachments across stages, inconsistent chronology and deviations. It checks file identity only. Witness identity, calibration, evidence authenticity and independent judgments require human review. No status releases machinery.

```bash
python -m tools.station_errors reference.csv observed.csv
python -m tools.harness_review --input continuity.csv
python -m tools.stop_review trace.csv criteria.json
```

## Reproduce the software rehearsal

Use the [local review environment](18-digital.md) and its compiled software peers. The commands below use the included synthetic examples. The dashboard generator reads the versioned public results. Supply a new directory for the blank package generator.

```bash
python -m tools.verify_station --full
python -m tools.trace_trial --out build/trace
python -m openweld.tracking.trace build/trace/ambiguous.owtrace
python -m tools.bias_trial --out build/bias
python -m tools.station_errors build/bias/online-reference.csv build/bias/online-observed.csv
python -m tools.rehearse --out build/rehearsal
python -m tools.commission_pack --out build/records
python -m tools.commission_page --out build/review
```

With the [Pico SDK and Arm environment](22-encoder.md), the optional cross-build is separate from the software tests.

```bash
cmake -S firmware/latch -B build/trace-pico -DCMAKE_BUILD_TYPE=Release
cmake --build build/trace-pico --target ow_trace
```
