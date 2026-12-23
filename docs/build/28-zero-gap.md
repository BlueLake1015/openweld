# Batch 27 · Zero-gap optical review and reacquisition

**Simulation only.** Open the [interactive review](../results/zero_gap/review.html) locally to compare survey methods, step through a loss and inspect the virtual controller response. All optical arrays and survey readings in this study are synthetic. There is no scanner connection, motion output or physical restart procedure.

## Which lines passed

The [paired comparison](../results/zero_gap/comparison.csv) reuses the [original intensity profiles and survey draws](../../tools/residual_trial.py) for all 21 cases. Each row below aggregates three noise levels with 80 bursts each. The same 80 positions and noise draws are reused at different scales. These counts describe the fixtures and do not estimate field probabilities.

| Input | Earlier check | New optics alone | One survey reading | Five readings |
|---|---:|---:|---:|---:|
| Strong seam | 240 | 240 | 222 | 240 |
| Faint seam | 174 | 239 | 221 | 239 |
| Scratch 90 µm away | 237 | 240 | 12 | 0 |
| Scratch 600 µm away | 0 | 240 | 0 | 0 |
| Two lines, brief flash or blank, each | 0 | 0 | 0 | 0 |

The [optical detector](../../openweld/tracking/zero_gap.py) correlates five co-registered intensity profiles against a narrow dark line with a 15 µm Gaussian width parameter. The symmetric, zero-mean filter cancels a linear brightness trend. The detector checks peak strength against noise, agreement in at least four frames, competing peaks and local shape before returning a subpixel location. A line-shaped scratch produces the same signal. A truly invisible flat joint provides no location.

The reduction in scratch errors comes from comparing against a separate survey. The earlier acceptance band was 150 µm. A 45 µm band with the original single reading rejected 18 genuine strong lines. The five-reading column adds four independent simulated readings to the original, each with a 25 µm standard deviation. The check drops the two extremes, averages the middle three and rejects spreads over 150 µm. The five survey readings are separate from the five optical repeats. There is no evidence that a physical survey can provide this accuracy or independence.

The [separate stress study](../results/zero_gap/stress.csv) varies line width, background and offset direction. Under five-reading review, 238 of 240 scratches at 20 µm passed, as did 13 of 240 at 60 µm. All 240 scratches at 90 µm passed when the survey shared the same bias. A wide line was rejected in all 240 cases. Blended lines 30 µm apart passed 77 times. Feature identity remains unresolved near the survey or with correlated errors.

## Offline scan and online review

The new `ZeroGapReview` uses the existing [Burst](../../openweld/tracking/adaptive.py) data type. Each station requires five 601-point height profiles and five 2,048-point normalized intensity profiles, already registered to the same pose. The 12 mm crop, 60 mm lead, one-millimetre station spacing and 95-station fixture are fixed. Height checks reject a raised obstruction or excessive tilt and return Z from the fitted surface. The simulation assumes a visible line on that surface.

1. Construct an offline review with a 95-row survey. Supply one or five absolute Y readings in millimetres at each expected seam station. Use `None` only for planned gaps. Call `push` in station order. A completed scan can contain rejected observations.
2. Construct a second review from the completed scan. Each new burst is compared only with its matching accepted scan point and preceding evidence. A missing offline reference withholds the follow point. The simulation changes follow Y by up to 15 µm and Z by up to 35 µm. The absolute limits are 45 µm and 100 µm. Genuine larger movements can be rejected as false features.
3. An explicit `interrupt(index, stamp)` records one known missing acquisition. An invisible or rejected line also ends a section. A skipped or repeated index, malformed burst, invalid position or stale timestamp closes the stream. Resubmission cannot reopen it.
4. To check for lateral changes, the reviewer estimates the median pairwise slope of up to seven previous confirmed residuals. The slope is limited to ±3 µm per station and the forecast to ten stations. The lateral comparison starts at 12 µm and widens by 1 µm per missed station up to 20 µm. The previous section can veto a candidate during reacquisition. It never supplies a replacement point. A confirmed planned gap clears that history.
5. The [four-station consistency check](../../openweld/tracking/residual.py) receives only candidates that passed the preceding tests. Its quality input is binary. The first three observations remain unreported. The fourth can start a new section. A second loss restarts confirmation. The reviewer never fills missing stations or draws a continuous path across the break.

[Station records](../results/zero_gap/tracking.csv) cover 12 scenarios and three seeds. Clean scans located 80 of 80 planned seam stations. Follow review reported 74, withholding the first three in each section. In the three-station interruption example, stations 20–22 are missing, 23–25 are under review and 26 starts a new section. With a second loss at 24, confirmation starts over and 28 begins the next section. A loss at 87 leaves only three observations before the end, so no new section begins.

## Checks at new locations

The [held-out runs](../results/zero_gap/held_out.csv) use 24 fresh seeds, a randomly placed six-station event in either seam section and the same underlying noise for the five comparisons at each location. Every run was tracking immediately before the event. The final column counts runs with any subsequent tracked point before the planned section ends.

| Event | Positions reported during event | Runs with subsequent tracking |
|---|---:|---:|
| Clean control | 144 / 144 | 24 / 24 |
| Interrupted input | 0 / 144 | 23 / 24 |
| Scratch 90 µm away | 0 / 144 | 23 / 24 |
| Scratch 20 µm away | 1 / 144 | 22 / 24 |
| Scratch 8 µm away | 144 / 144 | 24 / 24 |

**The reviewer can still follow a scratch.** At seed 2718 it accepted the last 20 µm scratch sample at station 70 and rejected the returning seam. At seed 2713 it failed to reacquire the genuine seam after the interruption. The 8 µm replacements passed throughout. A later tracked point cannot by itself prove a correct recovery.

## Virtual process fault

The [controller study](../results/zero_gap/controller.csv) feeds the review's tracking status into the [compiled IEC process simulator](../../firmware/process_sim/process.st) during the first virtual process section. Each run uses a new instance and tests one event at station 74. The two clean runs completed. Six events in both word orders latched fault 3 at loss. The 8 µm scratch passed at 74 and triggered a fault only on return to the seam at 75, in both word orders. In all 14 fault runs the simulated ready and start outputs stayed low through 100 further request cycles after optical reacquisition.

The process test exercises the tracking input only. It does not drive the carriage from the optical estimates. The existing moving receiver and its terminal fault behavior are unchanged. [Batch 26 timing](27-synchronization.md), raw profile pairing, physical feature identity, metrology and actual controller response all remain unverified.

## Reproduce

Use the [local review environment](18-digital.md) with the compiled process peer. Open the regenerated review.html locally. The dashboard shows seed 41 for the station selector and all held-out runs in the summary.

```bash
bash tools/build_station.sh
python -m tools.zero_gap_trial --out build/zero-gap
python -m pytest tests/test_zero_gap.py
python -m tools.verify_station --full
```
