# Batch 31 · Tracking under changing conditions

[Dashboard](../results/production/review.html) · [Paired reference](30-paired.md) · [Simulation records](../results/adaptive/)

All experiments are offline. The online follower runs in simulation. The new studies do not modify machine commands or establish physical accuracy.

## Motion and deformation

The [new estimator](../../openweld/tracking/forecast.py) combines the pre-pass velocity estimate with an independent, simulated displacement survey every second. It fits displacement from the time-zero datum as velocity times time plus half acceleration times time squared. Regularization favours the pre-pass velocity and zero acceleration at startup. The latest whole-second sample is reserved for checking the fit. Missing timestamps, disagreement over 0.002 mm, excessive acceleration or projected speed, or an invalid target reject the forecast. Only readings available at optical capture enter the estimate. Arrival uses the assumed feed schedule.

The [six follow runs](../results/adaptive/motion.csv) each used the compiled virtual motion and process peers, 80 stations and 475 paired receipts checked against the C recorder simulation. The survey noise is bounded at 0.0004 mm per axis. The imposed Z acceleration is ±0.00008 mm/s². Heating, material and cooling physics remain unmodeled.

| Radial RMS in mm | Earlier linear estimate | New estimate |
|---|---|---|
| Increasing drift, seeds 41 and 888 | 0.036247 and 0.034678 | 0.008615 and 0.008857 |
| Constant drift, same seeds | 0.002362 and 0.002964 | 0.003618 and 0.005299 |
| Decreasing drift | No prior comparison | 0.006930 and 0.008621 |

The extra curvature term amplifies noise on steady jobs. The earlier estimator remains available. An installed system would need an independent displacement reference, uncertainty budget and validation of when to switch models.

## Multipass geometry and orientation

The [three-layer comparison](../results/adaptive/layers.csv) starts with a 1 mm increment. For each later layer it uses only the completed surveys for its height forecast. A three-point filter stays within each section. The estimate adds 75% of the smoothed previous increment and 25% of the nominal increment to the last observed surface. The survey error is uniform within ±0.025 mm. The route study evaluates the sequence retrospectively, using the [existing clearance planner](29-clearance.md). A separate check substitutes simulated true buildup after planning. No live height observations are available.

- Growing crown reduced the fixed forecast's gap to 0.1602 mm. Updating it raised the checked gap to 0.6296 mm in both modes. A flat layer slightly favoured the fixed assumption.
- An isolated 0.4 mm peak blocked the updated proposal. An unannounced 0.85 mm final-layer change still caused 0.1982 mm of modeled interference. A prior layer cannot bound an unforeseen rise. Retain the hold pending independent in-process height and clearance evidence.
- The [rotary preview](../results/adaptive/rotary.csv) solves X roll after Y pitch to align a hypothetical tool axis with each measured normal. A pivot 300 mm above the tip requires up to 11.523 mm of translation relative to the upright pose. Peak sampled single-axis rotation rate was 0.890°/s, excluding section changes. The model omits rotary hardware, acceleration, cable twist, scanner sight lines and swept clearance. The gantry has no rotary axes.

## Zero gap and glare

The [two-gain experiment](../results/adaptive/gain.csv) supplies the strict reviewer with a second synchronized intensity range at half gain. Both channels share the simulated scene and its noise. The low-gain channel has additional uniform error within ±0.002. At least 40% of the main samples must be away from clipping. Scaled channel disagreement above 0.04 in this region rejects the stream. If needed, the complete low-gain burst is used for contrast, avoiding seams between gain ranges. The earlier height and continuity tests remain mandatory. Real simultaneous dual gain is an unconfirmed hardware assumption.

In each case there were 24 passes and six affected stations. The clean case reported 141 of 144 positions in each mode. During simulated glare this fell to 13 with a single gain and reached 141 with two. Neither mode reported a point during an 8 µm scratch, scratch in glare, competing reflection, blank or both-channel clipping in this sample. Both recovered later in all 24 passes per event. These are counts of outputs, not accuracy or reliability guarantees. A trial with a tighter 4 µm discontinuity check accepted three scratch positions and lost clean coverage during development. The comparison retains the existing 5 µm check. The earlier [false scratch examples](30-paired.md) and shared-bias failures remain relevant.

## Image benchmark

The [image comparison](../results/adaptive/external.csv) uses the [SeamTracking dataset by Zhaoqi Chu et al.](https://huggingface.co/datasets/xmuczq/SeamTracking/tree/4fe19470f5a4548e9c85bf3b461d90bacd0aae9b/exp_ori/train) under CC BY 4.0. Select unique stems in lexical order at indices 0, 10, 20… and 5, 15, 25… respectively. Each subset supplied 156 pairs. Removing greyscale duplicates against the earlier benchmark and within this experiment left 155 development images and 153 new images. These samples come from the public training split. Correlated images can remain.

The detector accumulates support in both horizontal directions with a two-row step and a penalty to restart on a distant band. It uses the original column metric, including missed points in the denominator. The first unweighted continuity experiment regressed on development images. The final version retains the local ridge scores. The new subset was evaluated after choosing the method.

| New images, 30,505 evaluated columns per condition | Previous ridge within 5 px | With continuity within 5 px |
|---|---:|---:|
| Original | 23,391 | 23,466 |
| Synthetic bloom | 22,207 | 22,285 |
| Synthetic reflection | 23,340 | 23,419 |

The gains are small. The images assess stripe location in pixels. They supply no measured tool position or arc-on qualification. Only counts, filenames and hashes are distributed.

## Recorder endurance

The [384 independent sessions](../results/adaptive/exposures.csv) represent 2.405 hours of aggregate sampler time to the last attempted exposure, with a reset between sessions. Each changes one axis period shortly before a chosen exposure. The scheduler uses prior edges and a clock pair. A hidden ±100 ppm range and ordinary ±2 tick jitter are simulated. Every twelfth case injects a nine-tick delay.

- 32 clock faults and two additional recorder ambiguities withheld the run.
- Of 350 remaining logs, 40 had an actual edge within two to six ticks of a strobe. The optional [watch build](31-production.md) enforces at least seven ticks on both sides. The host trial exercises the stricter decoder on all 40 marginal schedules and 41 control schedules.
- 310 passes remained for review. The extra veto uses a modeled margin. The replay has ideal FIFO service and cannot determine the physical failure rate, actual DMA latency or the presence of undetected sub-sample edges.

## Reproduction

Run from the review environment with the virtual peers built. The image benchmark is optional and requires the externally obtained images and labels in two separate directories.

```bash
python -m tools.adaptive_trial --out build/adaptive
python -m tools.robust_trial --out build/adaptive
python -m tools.stripe_stress /data/development /data/new --out build/adaptive/external.csv
python -m pytest tests/test_adaptive.py
```
