# Recorded joint review and surface tracking

[Results dashboard](../results/evidence/review.html) · [Photo scores](../results/evidence/junction.csv) · [Texture results](../results/evidence/texture.csv) · [Clearance trials](../results/evidence/bounds.csv)

**Observation only.** These tools have no motion or welding connection. The image detector reports pixels, the zero-gap observer expects registered metric bursts, and the clearance checker uses the two existing fixed-head routes. These are separate reviews. No automatic conversion between the three is available.

## Try a local review

Use the [engineering environment](18-digital.md) from the source checkout. For the image review alone, install the package with its tracking dependencies using `python -m pip install '.[tracking]'`. The demo generator and clearance checker also require the repository's `tools` and saved results. Use an unused example directory and new report names.

```bash
python -m tools.evidence_demo --out build/examples --optical
openweld track mark-joints --input build/examples/scan.npy --out build/examples/review.html
```

Open the HTML file locally, mark the center between the two inner stripe ends or withhold the image, then export the marks. Save the download as `build/examples/marks.json`. The reviewer embeds every reference frame as a PNG. Keep pages with private images local. The exported JSON includes the stack dimensions, indices, pixel hashes and points. It does not record reviewer identity.

```bash
openweld track junction --input build/examples/scan.npy --follow build/examples/follow.npy --marks build/examples/marks.json --out build/examples/joints.json
```

The reference and optional follow inputs are nonempty uint8 monochrome NPY stacks of shape N × height × width. Both dimensions must be at least 128. Matching frame indices must already represent the same station. The tool checks shapes and binds marks by index and SHA-256 of raw greyscale bytes. It cannot verify physical correspondence, optical scale, timestamps or the reviewer's choice. Use a representative subset for the HTML review because the page embeds all images in memory.

The [detector](../../openweld/tracking/junction.py) measures a vertical band in each column, fits two robust line models and looks for a dark interruption, step or bend. It can withhold an ambiguous or unsupported point. A pair needs the same feature class, at most 25 px translation, slope change at most 0.04 per arm and a maximum 5 px arm mismatch after translation. The study thresholds are illustrative.

The report separates `candidate_delta_px` from `reviewed_delta_px`. A reviewed value also needs a reference mark within 10 px of the estimated center. A missing mark, disagreement or unavailable pair leaves this field null. Marks cannot create a detection. An unreviewed scan can be inspected with only `--input` and `--out`. Positions use zero-based column and row from the upper left.

## Photograph benchmark

The [external test](../../tools/junction_trial.py) reads the [SeamTracking corpus by Zhaoqi Chu et al.](https://huggingface.co/datasets/xmuczq/SeamTracking/tree/4fe19470f5a4548e9c85bf3b461d90bacd0aae9b/exp_ori/test) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It keeps only hashes, filenames and scores. The detector was developed using 156 training images at lexical indices 0, 10, 20 and so on. This evaluation reuses the earlier stripe benchmark's test images for a new endpoint metric. One repeated greyscale image was removed. Images from the same scene may remain correlated.

The target is the midpoint between the two annotated inner endpoints. The software does not read the annotation coordinates until after both estimates are computed. A second view is synthesized by translating the same photograph by up to 12 pixels on each axis and filling the exposed edges with zeros. These are unmarked candidates. The experiment does not measure operator accuracy or actual workpiece movement.

| Comparison | Returned out of 440 | Within 2 px | Within 10 px | Above 20 px |
|---|---:|---:|---:|---:|
| Reference location | 409 | 98 | 283 | 79 |
| Follow location of accepted pairs | 399 | 96 | 277 | 77 |
| Estimated displacement | 399 | 390 | 398 | 0 |

**75 pairs recovered the displacement within 2 px while missing the follow center by more than 20 px.** The largest reference errors occur on competing returns. Dataset labels 0 and 4 account for 55 of the 79 errors above 20 px. An image-space midpoint is a proxy for this benchmark. It is not a calibrated welding target.

## Streaming zero-gap comparison

```bash
openweld track texture --input build/examples/scan.jsonl --survey build/examples/survey.json --follow - --out build/examples/observations.json < build/examples/clean.jsonl
openweld track texture --input build/examples/scan.jsonl --survey build/examples/survey.json --follow build/examples/scratch.jsonl --out build/examples/scratch.json
```

The [observer](../../openweld/tracking/texture.py) first validates the complete scan. It consumes follow records sequentially from a file or stdin. Each stdout line is provisional. The output JSON is created only after both passes finish with all 95 stations. Truncated, duplicate or reordered bursts reject the recording. Earlier stdout lines may already have been emitted. The command has no retry, safety reset, wall-clock deadline or live drive interface.

Each JSONL object contains `run` (one distinct identifier per pass), `role` (`scan` or `follow`), zero-based `index`, `capture_s`, `ready_s`, `x_mm`, `y_mm`, `z_mm`, `profiles` and `intensities`. Use the [fixed-view fixture](../../openweld/tracking/zero_gap.py) with five co-registered 601-point height returns over 12 mm and five normalized 2,048-sample intensity rows per station. The survey is an array of 95 independent lateral reference entries, each null for a planned gap or an array of one or five readings. The demo generator shows the exact layout. These inputs are already registered and are distinct from raw scanner data.

Two 480-sample bands outside the central line search are matched between passes. The check removes a linear brightness trend, searches ±12 samples, rejects weak or competing correlations and estimates the displacement around the peak. The two sides must agree within 0.003 mm. The line's apparent local shift must match each side within 0.004 mm. This veto never creates missing points or changes the original tracker's history. It measures relative agreement with the reference, so a wrong reference can remain wrong.

Across 16 simulated passes per condition the observer retained all 1,184 clean tracked points and withheld all 1,184 points displaced by a persistent 8 µm scratch when the surrounding material remained recognizable. It withheld all points with missing or unrelated texture and with a 12 µm slip on one side. **It retained all 1,184 wrong points in each of two failures** when the texture shared the false shift or when both passes tracked the same scratch. The simulation assumes a persistent synthetic material pattern. In-process texture stability and physical resolution have not been established.

## Per-strip clearance

```bash
python -m tools.material_bounds --template build/levels.csv
python -m tools.material_bounds --input build/levels.csv
```

Fill a private copy with prior measurements and separately established upper bounds. The blank form is rejected. Keep the 234 rows in layer, section and strip order. All indices start at one. The two sections contain 38 and 40 strips per layer. For each column `max_extra_mm` is the maximum cumulative height above the modeled baseline of 1.18, 2.36 or 3.54 mm. Enter the absolute buildup above the coupon in `measured_top_mm` and its positive uncertainty in `uncertainty_mm`. The measurement plus uncertainty must fit the declared limit. Both measured and declared heights must increase layer by layer. A low observation cannot shrink the proposed limit.

The [checker](../../tools/material_bounds.py) screens both fixed-head paths with the [existing sweep and lift constraints](38-limits.md). An isolated 0.9 mm excursion on the first strip of layer three fit both modeled routes. Moving it to strip 31 of that section exceeded the offline lift allowance. Extending it everywhere blocked both jobs. When the declared bound and the observation both missed a rise, the hidden-height audit found **0.30 mm interference** on both routes. A result of “fits model” cannot qualify a process bound. The donor interfaces, site evidence, as-built geometry, commissioning and welding remain unresolved.

## Reproduce the results

```bash
python -m tools.evidence_trial --out build/evidence
python -m tools.junction_trial /path/to/exp_ori/test --out build/evidence
python -m tools.evidence_page --out build/evidence
python -m pytest tests/test_evidence.py
```

The page reads the saved public score tables in the checkout. The desktop entry is **Diagnostics → Joint evidence**. The [installer](37-twin.md) includes the page as `evidence.html`. The external image run requires a local copy of the dataset. The full station verification reproduces the three synthetic tables and checks the public photo inventory and scores separately.
