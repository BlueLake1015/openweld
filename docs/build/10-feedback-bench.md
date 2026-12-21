# Arc One feedback and calibration bench

**No physical qualification or live release.** The controller simulation, instrument firmware and gauge model address different questions. None clears the [dual-Y homing hold](../../hardware/arc_one/pilot/cabinet/README.md), authorizes motion, or supplies a protective function. No sensors, drives, safety hardware or welding source were connected during this work.

[Controller and fault results](../results/feedback/axis-trials.json) · [Recorder firmware](../../firmware/recorder/) · [Calibration drawing](../../cad/arc_one/out/OW-G01.pdf) · [Coupon STEP](../../cad/arc_one/out/OW-G01.step)

## Reproduce the bench trials

From the repository root, with Python 3.11+, a C11 compiler and Make, choose new output directories.

```bash
pip install -e ".[tracking]"
make -C motion test
python -m tools.feedback_trial tracking_runs/two-way
python -m tools.bench_validation tracking_runs/bench
```

The first trial advances a [LinuxCNC planner simulation](../../motion/README.md) at a virtual 1 ms period. At each exposure, the synthetic scanner observes the groove from the current carriage position. The reconstruction receives a separately quantized position. The controller applies each new Y correction to the rest of the pass. Data flows both ways through pipes. There are no motor outputs. The second trial encodes simulated motion as quadrature, feeds the recorder's C logic, reads the saved capture and estimates sensor translation from a separate noisy synthetic calibration recording.

| Result | 30 mm lead | 60 mm lead |
|---|---:|---:|
| Synthetic seam RMS without correction | 0.4893 mm | 0.4893 mm |
| Synthetic seam RMS with correction | 0.0056 mm | 0.0060 mm |
| Profile age at 3 mm/s | 10 s | 20 s |
| X / Y jam detection in the chosen scenario | 2 / 38 ms | 2 / 38 ms |
| Reconstructed periodic Y readings | [3,134](../results/feedback/30/roundtrip.json) | [3,134](../results/feedback/60/roundtrip.json) |
| Encoder log and strobe audit | [95 strobes](../results/feedback/30/audit.json) | [95 strobes](../results/feedback/60/audit.json) |
| Example translation fit | [30.641 mm](../results/feedback/30/fit.json) | [60.641 mm](../results/feedback/60/fit.json) |

The two lead times use the same smooth, fixed V-groove. The Y response model has a 10 ms time constant, an encoder count represents 0.0025 mm and the point cloud delay is 40 ms. The host blocks while processing the images. These RMS values exclude thermal movement, actual arc reflections, structural flexibility and compute latency. The [earlier drift study](../results/pilot/results-30.json) explains how movement after an exposure can dominate the simulated error. The test piece differs from OW-JOB-001.

Each lead setting covers seven injected faults, including a simulated frozen Y axis, missing or repeated feedback, a stalled X axis, profile loss, a limit event and an external abort. The supervisor latches a diagnostic stop request and freezes the correction count. No braking or energy isolation is implemented. An early version detected the Y jam after 382 ms using only a 0.05 mm following threshold. Monitoring unchanged counts as well reduced detection to 38 ms in this test. Elapsed time since the last count can include normal travel before injection. These results cannot establish physical stop times or guard distances.

## Passive instrument

Use a **separate RP2040 Pico** for this design. Pin numbers overlap with OW-MON and WIS. The recorder samples eight conditioned test signals on one PIO instruction. GPIO is limited to the Pico logic domain. Do not connect field voltages, unknown differential outputs, welder circuits or load terminals to the Pico. A separately reviewed input conditioning and isolation fixture is needed for actual plant signals. See the [Pico datasheet](https://datasheets.raspberrypi.com/pico/pico-datasheet.pdf#page=19) and [PIO API](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html).

| Inputs | Logical interpretation |
|---|---|
| GP2–3 | X quadrature pair, GP2 is the low bit |
| GP4–5 | Y quadrature pair, GP4 is the low bit |
| GP6 | Rising exposure witness, independent of USB arrival time |
| GP7 | Active-high recording window |
| GP8–9 | Optional active-high observations of isolated dummy loads A and B |

The firmware waits for a low window and strobe, then captures one high window starting with zero relative counts. Each count is a valid Gray-code transition. The nominal sample rate is 100 kHz. A row is retained every 1,000 ticks (10 ms), on a strobe, on a change of observed loads and when the window ends. The limits are 7,600 rows and a window shorter than 60 seconds. A two-bit transition, FIFO stall, incomplete strobe at a boundary, full buffer, simultaneous high loads or timeout invalidates the run. The state machine cannot detect all undersampled transitions, a missed short pulse or a disconnected low input. Unused load inputs imply no evidence about actual load state.

USB logging starts after capture. ASCII R requests the saved record again. The header is `OWCAP1,100000,row_count`, each row gives `sequence,tick,x_count,y_count,rising,load_bits`, and the trailer is `END,row_count`. A failed run emits a fault record instead. No streaming feedback goes to the controller. The offline recorder cannot be substituted for the controller's synchronous feedback interface.

Build only with the SDK toolchain. The tested build used GNU Arm 10.3.1 and [Pico SDK 1.1.2 with TinyUSB](https://github.com/raspberrypi/pico-sdk/tree/afc10f3599c27147a6f34781b7102d86f58aa5f6). Set PICO_SDK_PATH to that SDK, then run `cmake -S firmware/recorder -B build/recorder` and `cmake --build build/recorder`. The build linked successfully. The host C tests exercise decoder logic. The PIO peripheral, oscillator, USB throughput and electronics remain untested.

### Review a saved recording

```bash
d=docs/results/feedback/30
openweld track audit-capture --input "$d/encoder.csv" --setup "$d/setup.json" \
    --gauge "$d/gauge.json" --out capture-review.json
```

Each gauge axis supplies its measured machine coordinate at the recording window origin, a set of signed [count, displacement in mm] pairs for fitting and independent pairs for checking. The example is synthetic. The fit is through zero displacement. A span of at least 1 mm, distinct counts, no extrapolation and a maximum 0.025 mm residual are proposed screening conditions. Use traceable measurements across the full travel of interest. The pilot requires 95 events, 1 mm spacing, 3 mm/s and a 30 or 60 mm lead. It checks the trigger positions against the setup's station grid. An optional `--plan` compares measured Y with the linear interpolation of a matching offline plan. That comparison includes any applied correction.

Strobe ordinals are local to the capture. They do not prove camera frame identity. Verify the trigger source, its relationship to the actual exposure, synchronization and independent profile IDs. No conversion to a machine run or automatic association by time of receipt is provided.

## OW-G01 scanner translation coupon

The [design](../../cad/arc_one/gauge.py) is a 120 × 48 × 12 mm coupon with two straight V-groove arms of opposite slope. The drawing shows the idealized sharp root and twelve measurement positions. The regenerated STEP passed a volume check and distance checks at 48 points. To regenerate with the CAD and plotting extras installed, run `python -m cad.arc_one.gauge` and `python -m cad.arc_one.gauge_sheet`.

The coupon center at the top face defines O. Assume measured alignment to machine X and Y, an independently established tool datum, a fixed optical orientation and a verified signed transverse scale. On each arm, the nominal groove Y minus the carriage Y and sensor-relative reading equals the lateral offset less the arm slope times the lead error. Opposite slopes allow the two translations to be estimated separately. Eight profiles fit the parameters. Four at local X = ±16 and ±40 mm are withheld for checking. The review rejects a translation outside the ±2 mm adjustment assumption or lateral fit or holdout errors above 0.05 mm.

```bash
d=docs/results/feedback/30
openweld track calibrate-head --setup "$d/setup.json" --input "$d/coupon.jsonl.gz" \
    --datum-x-mm 180 --datum-y-mm 290 --out coupon-review.json
```

The input is a [registered scanCONTROL recording](09-arc-one-pilot.md) at local X positions −48, −40, −32, −24, −16, −8, 8, 16, 24, 32, 40 and 48 mm in that order. Each nominal X is carriage X plus the selected nominal lead minus the measured datum X. The example injects a +0.65 mm lead error, −0.35 mm lateral offset and 0.006 mm standard deviation synthetic noise. The fitted lead error was +0.641 mm and the lateral estimate was −0.349 mm. Peak held-out residual was 0.0085 mm.

A biased coupon datum can look exactly like a mounting error. The method cannot resolve rotation, working distance, time skew or optical distortion. A physically measured coupon, uncertainty assessment, mounting repeatability study and separate height calibration are outstanding. The command records a review result. It never writes controller settings or silently changes the fixed pilot geometry.
