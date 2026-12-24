# Batch 29 · Paired optical tracking in motion

**Software simulation only.** Open the [interactive results](../results/paired/review.html) locally to compare clock offsets, drift, curved seam sections, faults and optical disturbances. The simulated follower uses the compiled LinuxCNC offset planners and virtual IEC process controller. The passive recorder is checked after capture. No device, welding process or physical safety function is operated.

## Matching an exposure to motion

The new `openweld.moving.250hz.paired.v1` schema extends the [witnessed fixture](26-datum.md) with an explicit joint type and five timing records per burst. The [receiver](../../openweld/tracking/moving.py) keeps exact spacing for the previous 250 Hz and 500 Hz schemas. It rejects mixed reference types, joint changes and misplaced bursts.

- The simulator divides travel into linear 1 ms segments between rounded encoder positions. It assumes the two planned endpoint counts of the current segment are known before choosing the exposure. Every half-count crossing becomes a quadrature transition, including reverse travel. A stationary axis has no transition. This model omits within-segment reversals, actual trajectory prediction error and asynchronous electrical behavior.
- For each requested exposure the simulator reads both clock counters 2,000 sampler ticks before the segment midpoint. The [planner](../../openweld/tracking/paired.py) uses the [Batch 26 phase search](27-synchronization.md), retaining the 11-tick predicted separation and seven-tick residual allowance. The clock rates differ by ±100 parts per million in the main trials. Simulated source jitter spans ±2 ticks. Each tick is 200 ns.
- The model creates the optical profile at the adjusted exposure time. The receiver checks the full ID starting at 100, the five-bit tag, run, joint, timestamp, source counter, request time, signed latch counts and a digest over the profile and its identity. The digest checks accidental substitutions. It cannot authenticate the source. Missing height returns still require timing and metrology evidence. One invalid receipt closes the stream before the burst supplies a target.
- The separate measurement still checks the encoder brackets and Y/Z fit. The paired fixture also compares both held-out absolute readings with fixed model coordinates within 0.002 mm. This caught a 0.100 mm displacement shared by the simulated Y encoders and witness in both directions. A physical implementation needs independently surveyed points and uncertainties. A displaced fixture model can still conceal a shared error.
- The [C host simulator](../../firmware/latch/edge_trial.c) takes signed endpoint counts for every millisecond and strobe times. It constructs all input changes and executes the assembled PIO program and existing recorder decoder. The [post-pass comparison](../../tools/paired_trial.py) verifies the CRC, gate close time and all 475 rows for each pass, including the four counts relative to the gate. The host supplies ideal FIFO service. The embedded firmware is unchanged.

Both [scan](../results/paired/scan.owlat3f) and [follow](../results/paired/follow.owlat3f) logs matched the associated optical receipts. Of the 475 requests per pass, 232 and 222 respectively shifted phase from the midpoint. Both logs had a minimum nine-tick edge gap and a maximum 15-tick repeat error, within the existing ±50 ticks. Forcing midpoint strobes on either trajectory caused an ambiguity rejection at sampler tick 42,520. These synthetic profiles contain 601 registered heights over 12 mm. No vendor bytes were converted.

## Free-running transitions and faults

In the separate [variable-speed replay](../results/paired/timing.csv), the earlier history estimator rejected three schedules when velocity changed inside its observation window. For an unstable period estimate the new experiment obtains one fresh history 600 ticks before the same reference, before any request is issued. It keeps the original minimum lead and timing guards. All 96 jitter and mixed-speed cases completed, up from 93. All eight negative controls remained rejected, including three motion changes after the decision. There is no fallback after a rejected exposure.

The [18 integrated fault replays](../results/paired/faults.csv) alter station 74 in both word orders. They cover a substituted height, missing receipt, wrong encoder count, wrapped identity, timestamp, clock pair, run, request and saturated heights with matching receipts. The process simulator latched fault 3 in each trial and kept ready and start low through 100 further attempts.

## Deformation between sensing and arrival

A 60 mm scanner lead leaves time for the workpiece to move. The [forecast](../../openweld/tracking/preview.py) estimates Y/Z rates from synthetic pre-pass displacements at −6 and −2 seconds. It checks the intervening reading and a held-out reading at time zero. The simulation assumes up to 0.4 µm noise per reading. Rates within 0.2 µm/s are set to zero. A displacement mismatch over 0.002 mm, rate above 0.006 mm/s or individual forecast correction over 0.15 mm rejects the estimate. Arrival time uses the known feed schedule. The forecast affects the simulated motion target only. The original observation stays available for inspection.

The following [radial YZ RMS errors](../results/paired/motion.csv) use the simulated carriage when it reaches each of 80 seam stations. Values are in millimetres. Each comparison uses the same noise seed and geometry.

| Workpiece change | Seed 41 before | Seed 41 forecast | Seed 888 before | Seed 888 forecast |
|---|---:|---:|---:|---:|
| Stationary | 0.002389 | 0.002389 | 0.002566 | 0.002566 |
| Constant rate | 0.066551 | 0.002362 | 0.066498 | 0.002964 |
| Increasing rate | 0.097620 | 0.036247 | 0.097548 | 0.034678 |

Constant drift is 0.002 mm/s in Y and 0.003 mm/s in Z. The accelerating model adds 0.00008 mm/s² in Z from time zero. This represents a possible displacement pattern during heating. The model contains no heat source, material or cooling physics. The linear estimate undercorrects acceleration and does not establish physical tracking accuracy.

## Joint and orientation review

[Groove, lap, fillet and corner runs](../results/paired/joints.csv) each completed 80 stations with both recorder passes checked. The largest axis error was 0.0132 mm in Y on the lap fixture. The three-dimensional groove example varies both Y and Z with X and adds transverse shoulder tilt.

The [orientation preview](../results/paired/orientation.csv) forms a right-handed local frame from the path tangent and measured transverse surface slope. A new section starts after each gap. Neighbouring observations have to be available before simulated arrival. For the saved follow case the local normal tilts 0.623° to 2.201°. Applying the full frame rotation to the nominal 60 mm lead vector moves its endpoint by as much as 2.937 mm. **The gantry has no rotary axes.** This is an orientation study only. The earlier fixed-orientation [M92 clearance review](29-clearance.md) does not cover a rotated head.

## Optical ambiguity

The [optional tighter zero-gap review](../../openweld/tracking/zero_gap.py) fits a parabola to three matched-filter samples around the intensity peak. An abrupt change over 5 µm from an established track forecast marks the new line as suspect. Another observation of the same displaced line cannot by itself confirm a section. A further change or loss of the line allows the existing four-observation consistency checks to be applied again. The earlier mode remains the default. This is a separate contrast study with no motion commands.

The [comparison](../results/paired/contrast.csv) keeps the original 24 positions, 24 development cases and a final 24 held-out passes per event. The final set uses new seeds, new positions and both displacement directions. Each event lasts six stations. Later tracking means a reported position before the end of the same planned section.

| Held-out event | Earlier positions during event | Tighter positions during event | Later tracking with tighter check |
|---|---:|---:|---:|
| Clean | 144 / 144 | 144 / 144 | 24 / 24 |
| Scratch 8 µm away | 140 / 144 | 0 / 144 | 23 / 24 |
| Scratch 20 µm away | 0 / 144 | 0 / 144 | 24 / 24 |
| Saturating glare | 19 / 144 | 19 / 144 | 24 / 24 |
| Reduced contrast | 144 / 144 | 144 / 144 | 24 / 24 |
| Competing reflection | 0 / 144 | 0 / 144 | 24 / 24 |
| Invisible line | 0 / 144 | 0 / 144 | 24 / 24 |

**Six 8 µm scratch observations still passed in the development set.** A genuine small step can also trigger rejection. The synthetic glare and haze operators alter intensity only. They do not establish arc-on performance. Optical recovery never resets an existing controller fault.

## Reproduce

From the repository root, verify the saved paired logs without a controller build. The check also reconstructs the forecast and orientation table from the saved evidence.

```bash
python -m tools.paired_trial --check docs/results/paired
python -m pytest tests/test_paired.py
```

With the [compiled simulation peers](18-digital.md), regenerate all 13 files in a fresh directory or run the full review.

```bash
python -m tools.paired_trial --out build/paired
python -m tools.verify_station --full
```
