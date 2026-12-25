# Batch 35 · Tracking and clearance

[Integrated review](../results/twin/review.html) · [Control results](../results/control/) · [Earlier stress tests](32-adaptive.md)

**Offline simulation only.** Online refers to the virtual follower. These algorithms neither send machine commands nor validate actual timing, positioning, safety, sensing or weld quality.

## Multipass measurements

The [strip monitor](../../openweld/tracking/guarded.py) checks one measurement after each of 234 simulated tracking moves. The new first-layer estimate is 1.10 mm, the middle of the assumed approximate range. Later layers use the preceding survey as in Batch 31. The planner uses no simulated true heights. For each deposited strip the [clearance calculation](../../tools/control_trial.py) finds the lowest underside of any later overlapping head sweep over its XY footprint. It applies the 0.25 mm horizontal expansion and reserves the 0.50 mm study gap. The measured height plus a 0.025 mm uncertainty must fit that budget. A height change from the plan above 0.20 mm, missing receipt, wrong order or age above 40 ms closes the simulated review. These thresholds describe the test fixture only.

The [independent replay](../results/control/clearance.csv) checks the prefix actually reached, including the stationary tip at the last deposited strip. It checks the full path separately with the true synthetic material. Both acquisition modes gave the same minima in these cases.

| Case | Outcome | Reached minimum, mm | Whole path without veto, mm |
|---|---|---:|---:|
| Growing crown | All 234 confirmed | 0.629585 | 0.629585 |
| Smooth unforeseen 0.85 mm rise | Withheld next leg after leg 182 | 0.538638 | −0.198207 |
| Sudden 0.90 mm step | Contact before the veto at leg 196 | −0.202768 | −0.251387 |
| Missing, late or reordered receipt | Withheld after 180 confirmed strips | 0.629585 | 0.629585 |
| Height evidence sharing the forecast error | All 234 confirmed despite contact | −0.198207 | −0.198207 |

A measurement arriving after deposition cannot exclude contact during that deposition. [Batch 38](37-twin.md) separately checks declared rise bounds before accepting each strip. Unknown bounds, actual process excursions and common measurement bias remain release blockers. Neither study models weld formation or braking distance.

## Deformation model selection

The [comparison](../results/control/motion.csv) repeats the compiled LinuxCNC and virtual process replay at four seeds, three motion histories, 80 seam stations and 475 follow receipts per run. Each scan and follow log is compared with the stricter compiled C recorder. The selector checks the earlier accelerated forecast first. For each axis it intersects the pre-pass velocity interval (±0.000201 mm/s) with the intervals implied by the independent whole-second displacement readings through capture (±0.000401 mm). Where intersection exists, it uses the nearest consistent constant velocity. Otherwise it uses the curvature estimate. No new sample is requested after a failed fit.

| Seed 41 · radial RMS, mm | Linear | Accelerated model | Automatic |
|---|---:|---:|---:|
| Constant drift | 0.002362 | 0.003618 | 0.002351 |
| Accelerating drift | 0.036247 | 0.008615 | 0.009842 |

The selector preserves steady performance in this model. It takes several measurements to recognize curvature, so it trails the accelerated model when the drift actually accelerates. The tests assume independent micron-scale references and a known feed schedule. No physical thermal process or reference stability was measured.

## Timing under changing speed

The earlier scheduler had only past measurements. This [alternative](../results/control/timing.csv) assumes that a controller publishes **noise-free planned encoder edges**, including upcoming speed changes, at the decision time 2,000 sampler ticks before nominal capture. It uses no realized jitter or subsequent measurements to choose the phase. The reserved local window brackets all candidate shifts and the closing edge. The 11-tick predicted gap assumes one tick of encoder uncertainty and up to three ticks of ordinary clock error beyond the seven-tick recorder guard. The independent clock veto still applies.

Across the same 384 cases, the existing controls retained 310 logs. The announced-plan experiment completed 351. It recovered the 40 close-edge cases and two ambiguities, while seed 261 had no slot. All 32 injected clock jumps stopped. Each completed schedule was checked by the compiled watch decoder with signed counts, tags, timing, gate closure and CRC. The host simulator uses ideal DMA service. Three deliberately unannounced changes still caused ambiguity rejection. There is no evidence that the planned edges, update latency or tracking fidelity are available on an installed controller.

## Wrong optical feature

In the [onset tests](../results/control/optical.csv) an 8 µm scratch was present before the tracking window established continuity. The earlier reviewer returned 144 wrong positions over 16 passes. Three simulated independent lateral readings within ±1.5 µm of the true line were used solely as a veto. They rejected all 144 scratch locations and kept all 144 clean locations. The gate requires every reading within 4 µm of the candidate. A matching bias in all three readings allowed all 144 false positions through. The independent feature identity measurement is hypothetical. The veto does not provide missing points, alter the existing tracker state or restart a latched controller.

## Additional image validation

The [external benchmark](../results/control/images.csv) uses the [SeamTracking corpus by Zhaoqi Chu et al.](https://huggingface.co/datasets/xmuczq/SeamTracking/tree/4fe19470f5a4548e9c85bf3b461d90bacd0aae9b/exp_ori/train) under CC BY 4.0. Select unique stems in lexical order at indices 8, 18, 28 and so on. Of 156 pairs, 154 remained after greyscale duplicate checks against both earlier experiments and this set. This is a new subset of the same training corpus. Adjacent exposures can be correlated. Only scores, hashes and filenames are distributed.

| Condition | Earlier ridge within five pixels | Continuity method within five pixels | Continuity error above 20 pixels |
|---|---:|---:|---:|
| Original | 23,345 | 23,443 | 1,669 |
| Vertical shift | 22,999 | 23,094 | 2,046 |
| Shift, synthetic bloom and occlusion | 21,936 | 22,039 | 2,456 |

Each row covers 30,636 labeled columns. Missing columns count against the within-five metric. Large-error counts refer to returned points. The small gain does not establish accuracy in millimetres. Run with independently obtained images and labels in a single directory.

```bash
python -m tools.control_trial --out build/control
python -m tools.image_transfer /path/to/selected-pairs --out build/control
```
