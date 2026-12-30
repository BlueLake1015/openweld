# Arc One and weldscan integration

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

**Dry-run only.** `openweld track` calculates lateral targets for a Cartesian gantry. It can build a path from registered profiles, replay that path, and update it one observation at a time during a simulated pass. It has no motor, firmware or welder output. The original PAROL6 sequencer and G-code exporter remain independent. Do not send these JSON results to machinery.

## Run the two passes

From the repository root in an activated Python 3.11+ environment, use fresh output names on each run.

```bash
pip install -e ".[tracking]"
openweld track demo --out tracking_runs/example
openweld track demo --sensor contrast --out tracking_runs/line
openweld track demo --reflections 1 --burst 5 --out tracking_runs/reflected
```

The demo produces the setup, two compressed profile streams, the saved path, replay targets with and without correction, and error metrics. It compares all 95 stations against the simulated seam after a displacement of up to 0.8 mm. The measurement loop has no access to the true position. Each feedback run also reprocesses its recording and checks exact agreement. The CLI refuses existing output paths and returns status 2 when it rejects input.

These commands rebuild the example from recordings. JSON setup files are also valid YAML. Use `--input -` to consume a newline-delimited stream on stdin. The CLI waits for end of input to confirm the station count before writing a report.

```bash
cd tracking_runs/example
openweld track scan --setup setup.json --input scan.jsonl.gz --out checked-plan.json
openweld track replay --plan checked-plan.json --out baseline.json
openweld track replay --plan checked-plan.json --input online.jsonl.gz --out feedback.json
cmp offline.json baseline.json
cmp corrected.json feedback.json
```

## Input contract

Use the generated `setup.json` as a template. The gantry moves along positive X, with lateral Y and fixed Z, over a nominal horizontal plane. Calibration values in the demo are synthetic. Replace them only with independently measured registration values for an actual recording. A bare profile CSV without synchronized pose and units cannot establish a machine path.

| Setup fields | Meaning |
|---|---|
| `sensor` | `groove` uses weldscan on laser height profiles. `contrast` uses an experimental transverse intensity line. |
| `x_start_mm`, `y_nominal_mm`, `z_mm` | First target X, nominal centre Y and constant model height. All are machine coordinates in mm. |
| `stations`, `spacing_mm`, `speed_mm_s` | Uniform spatial samples and constant X speed. This version excludes acceleration and deceleration regions along X. |
| `lead_mm` | Sensor distance ahead of the torch along X. The first exposure is taken this far before the start. |
| `center_index`, `mm_per_index`, `sensor_y_mm` | Zero-based sample origin, signed transverse scale, lateral sensor offset. |

Supply one UTF-8 JSON object per station in a plain or gzip-compressed JSONL file. Each object has these five fields.

| Field | Meaning |
|---|---|
| `capture_s` | Exposure time since first exposure, in seconds. Use a common monotonic clock per pass. |
| `received_s` | Time the reading is ready, on the same clock. |
| `x_mm`, `y_mm` | Carriage position at exposure. The associated target is at `x_mm + lead_mm`. |
| `profile` | Array of 2,048 samples, or three or five registered arrays of that size. All exposures in a burst must represent the same pose and station. |

For a groove, use heights in the weldscan convention with the groove pointing down. Represent missing returns by JSON null. The sample CSV loader also flips signs and maps zero returns to missing values. For contrast, use a normalized 0–1 trace with a single dark stripe on a brighter field. No automatic camera calibration, perspective correction or laser triangulation is assumed. The lateral coordinate is `y_mm + sensor_y_mm + (root_index - center_index) × mm_per_index`.

A Python caller can iterate [replay](../../openweld/tracking/gantry.py) with an iterator of Frame objects. The iterator emits one future target per observed station, tagged with its due time. It raises on invalid data. Discard an incomplete trial. A blocked input iterator can block indefinitely. The timestamp checks only inspect supplied times and cannot substitute for a hardware watchdog or verify real-time performance.

## Correction and rejection criteria

- The [Arc One machine definition](../../hardware/arc_one/README.md) supplies position limits and nominal step scale. The simulation quantizes Y to 400 steps/mm, checks the X grid and bounds the average lateral speed and finite-difference acceleration. It assumes ideal positioning. It does not simulate backlash, motor dynamics, controller buffering, lead-in motion, torch orientation or arc physics.
- The demo uses a 94 mm path with 1 mm spacing, 3 mm/s X speed, 4 mm sensor lead and 40 ms simulated delivery delay. A measurement is compared with the offline Y at the same **future** X. The correction moves 80% toward that residual, limited to 0.25 mm change per station. The simulation rejects a residual over 1.25 mm, a target jump over 0.5 mm or an observation outside a ±5 mm band.
- Missing, extra, reordered, late or spatially mismatched observations invalidate the run. The delay must be at most 100 ms and strictly less than the time available before the target. Exposure time tolerance is the smaller of 10 ms and one quarter of a sample period. Registration tolerance in X is half a configured step.
- The [detector](../../openweld/tracking/detectors.py) checks valid returns, opposite wall slopes, depth, width and wall-fit support before accepting the weldscan intersection. A burst needs a majority of all exposures within three samples of the median valid estimate. The demo synthesizes independent exposures at an identical pose. Real camera timing, correlated glare and motion during a burst require separate testing.
- All thresholds are experimental. A scratch can mimic a dark line. A flush joint without optical contrast is unobservable by the contrast detector. This experiment does not validate the OW-JOB-001 zero-gap stainless joint.

## Results and limitations

Run these commands from the project root to repeat the checks. The demo and test suite work from the packaged algorithm files. Only the recorded CSV check needs the separately fetched sample data.

```bash
python tools/fetch_arc_one.py
python tools/check_tracking.py
python tools/run_tracking_validation.py
python -m pytest tests/test_tracking.py
```

[All 15 simulations](../results/tracking_trials.json) use seeds 0, 1 and 2. Numbers below are the range of per-run RMS lateral error among completed runs. All rejected trials remain in the JSON file. The replay-only RMS for the clean groove trials was 0.486–0.487 mm.

| Synthetic input during correction | Completed | Corrected RMS (mm) |
|---|---:|---:|
| V-groove, no reflections | 3/3 | 0.012–0.014 |
| V-groove, moderate reflections, one exposure | 1/3 | 0.033 |
| V-groove, moderate reflections, five exposures | 2/3 | 0.016–0.019 |
| V-groove, heavy reflections, five exposures | 0/3 | No complete run |
| Simulated dark stripe | 3/3 | 0.005–0.0053 |

The [recorded-profile screen](../results/tracking_profiles.json) accepted 187/200 profiles in the first weldscan file and 0/100 in the second. Neither recording has verified metric ground truth or synchronized gantry poses. Neither supports a complete measured replay as supplied. All 300 simulated depth-zero controls were rejected, including reflection-corrupted cases. These are detection checks, not physical accuracy figures.

**Deployment remains blocked.** First demonstrate a usable optical signal on independently measured zero-gap coupons, shifted joints and blank sheets with the intended surface finish. Then validate timing, spatial calibration and continuous replay on a guarded, de-energized setup. A machine interface with independent fault handling, engineering review of cell safety and qualified weld validation are still required. No live tracking capability is claimed.

See also [the recorded-image workflow](08-electrical-and-imaging.md) for a calibrated monochrome image stack and the [electrical review](../../hardware/arc_one/electrical/README.md).
