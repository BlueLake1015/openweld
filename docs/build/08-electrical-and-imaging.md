# Recorded laser images for Arc One

[Electrical design review](../../hardware/arc_one/electrical/README.md) · [Tracking guide](07-arc-one-tracking.md)

This dry run takes a stack of saved monochrome images in the format expected from one OV9281 view. It runs the existing V-groove detector and produces a JSON plan or simulated feedback targets. It has no connection to camera hardware, the ZUM controls, the motion board or a welder.

## Example

The full project download contains a synthetic three-station example in `tracking_runs/stripe-demo/`. From the extracted project root, choose new output filenames for each run.

```bash
pip install -e ".[tracking]"
d=tracking_runs/stripe-demo
openweld track scan --setup "$d/setup.json" --input "$d/meta.json" \
    --stripe-stack "$d/scan.npy" --out "$d/plan.json"
openweld track replay --plan "$d/plan.json" --input "$d/meta.json" \
    --stripe-stack "$d/shifted.npy" --out "$d/feedback.json"
```

The example keeps the virtual camera at Y = 200 mm during both recordings. The second image stack moves the synthetic V by 16 profile indices, or 0.4 mm at the chosen scale. The first target change is limited to 0.25 mm. This exercises the estimator on recorded poses. It provides no evidence of real camera accuracy or real-time performance. [The test](../../tests/test_stripes.py) constructs equivalent images and checks the results.

## Input contract

- Use the existing [setup schema](07-arc-one-tracking.md) with `sensor` equal to `groove`. Use a numeric NumPy `.npy` array of shape (stations, 800, 1280) with dtype uint8. One already undistorted, monochrome, background-suppressed image per station. The stripe runs across the image. No packed RAW10, colour, bursts, object arrays or compressed NPZ.
- With `--stripe-stack`, the `--input` argument is a JSON file with exactly two fields. `poses` contains one object per image in acquisition order with `capture_s`, `received_s`, `x_mm` and `y_mm` as in the profile format. Use carriage pose at exposure. The images must be registered to the same clock, standoff and laser plane used during calibration.
- `homography` is a 3 × 3 matrix for the calibrated laser plane. For column u and stripe centroid v, let (a, b, w) = H × (u, v, 1). The transverse profile index is a/w and the height in weldscan sensor units is b/w, with the groove root lower than its shoulders. A laser plane transverse to travel at fixed lead is assumed. The lateral coordinate in mm follows the setup's signed scale and center. Derive H from measured correspondences and validate on independent gauges. The example uses an invented matrix. The adapter does not estimate calibration, verify a camera identity or establish the vertical scale. The existing detector's height and slope thresholds depend on that scale.
- The [adapter](../../openweld/tracking/stripes.py) expects a single continuous return of 2–12 pixels at intensity ≥100 in each column. It rejects saturation at 255, edge clipping, missing or double returns, singular transforms, changes in projection sign, non-increasing transverse index, sample gaps over four indices and incomplete coverage. It interpolates onto the existing 2,048-point grid. Interpolation adds no optical resolution. These conservative thresholds were selected for a synthetic bench experiment. They require independent evaluation on the actual material under arc light.
- Keep the calibration and corresponding setup together. A wrong but numerically plausible matrix may still pass. The original sensor timing and travel checks still apply. The mode cannot establish a zero-gap seam from an invisible joint.
