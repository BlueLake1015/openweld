# Arc One · Independent position checks for seam tracking

**Simulation only.** The [commissioning rehearsal](25-rehearsal.md) found that both Y encoders could agree while the path missed the seam. This experiment adds a separate synthetic measurement of carriage position to the 250 Hz scan and follower. All physical commissioning, supplier and welding records remain open.

## What changed

The [moving receiver](../../openweld/tracking/moving.py) accepts a separate `openweld.moving.250hz.witnessed.v1` log. It requires the new evidence for both passes. Older 250 Hz and 500 Hz recordings retain their existing behavior.

1. Before each pass, the [datum fit](../../openweld/tracking/datum.py) converts three sets of raw Y1, Y2 and Z counts with the existing signed gauges. At each site it subtracts separate absolute readings in the fixture frame. It takes the median of the three paired Y averages and the median of the three Z differences. An estimate within 0.002 mm plus half an encoder count leaves that axis unchanged. Both Y channels receive the same correction, preserving skew.
2. Two more sites inside the fit span test the fixed offsets. Each axis needs at least 2 mm of fit travel and at least 0.1 mm between sites. The simulation rejects a fit exceeding 0.200 mm including the 0.002 mm witness allowance. A scale error or a disagreement at any site can invalidate the fit. There is no scale adjustment.
3. Each of the 475 exposures per pass needs an absolute position observation, even if its laser profile is missing. Raw encoder brackets, skew and travel checks run first. The receiver subtracts the fixed offsets before resolving the five profiles. If any channel differs from the witness by more than 0.010 mm including the 0.002 mm allowance, the receiver rejects the burst before adding a target and closes the pass. Exposure measurements never retune the offsets.
4. The simulated controller handles the rejection as an acquisition fault. The replay checks that simulated ready and start stay low during 100 further attempts. There is no field connection.

These values are experimental inputs. No physical instrument, synchronization method or acceptance threshold has been selected. The synthetic witness observes the simulated carriage pose with separate random noise up to 0.0015 mm per channel and a modeled 1 ms delay. It never uses the seam shape. Model truth is used separately for scoring.

## Results

Download the [interactive comparison](../results/datum/review.html) and open it locally to explore offsets, repeated passes and faults.

[Fixed offsets and controls](../results/datum/correction.csv) include two original seeds, two new offset pairs and a deliberately biased instrument. The numbers below are radial YZ RMS over 80 stations in the two sections of seed 41. The offline result scores recovered seam positions. The online result scores the simulated carriage when it reaches each station.

| Offset | Previous offline (mm) | With check (mm) | Previous online (mm) | With check (mm) |
|---|---:|---:|---:|---:|
| None | 0.001264 | 0.001264 | 0.002413 | 0.002413 |
| Y +0.100 mm | 0.100102 | 0.001336 | 0.100009 | 0.002411 |
| Y +0.150 mm and Z −0.100 mm | 0.180393 | 0.001344 | 0.180172 | 0.002495 |
| Y +0.100 mm on both systems | 0.100102 | 0.100102 | 0.100009 | 0.100009 |

**A shared error still escapes.** When both the synthetic instrument and the encoders use the same displaced frame, the comparison sees agreement. Different identifiers alone cannot prove independence. A real evaluation would need separate metrology, a surveyed work frame and evidence of measurement uncertainty and timing. This model also leaves tool geometry, optical bias and X registration outside the correction.

- In [24 restarted passes](../results/datum/repeated.csv), the Y offset increased by 0.005 mm between runs. With a fresh fit each time, the worst peak Y error across all runs was 0.005822 mm. At the final 0.115 mm offset, peak Y error fell from 0.120356 to 0.005445 mm.
- All [20 fault replays](../results/datum/faults.csv) latched virtual fault 3 in the two word orders. A sudden offset after the fit rejected the first burst. A slow ramp rejected burst 21, using zero-based indices. The other 16 cases rejected burst 74 during the first active section, including a missing witness on the fifth frame. Small changes can remain inside the comparison band.
- These tests use model timestamps. The [passive encoder timing conflicts](../results/commissioning/timing.csv) remain unresolved. No recorder guard, motion program, PLC logic or firmware was changed.

## Reproduce

From the repository root, replay the [scan](../results/datum/scan.jsonl.gz) and [follow](../results/datum/follow.jsonl.gz) examples with the Python environment. Use a fresh output filename. The resulting JSON includes applied offsets and residuals under `datum`.

```bash
python -m tools.moving_scan --scan docs/results/datum/scan.jsonl.gz \
  --follow docs/results/datum/follow.jsonl.gz --out datum-review.json
python -m pytest tests/test_datum.py
```

With the [compiled simulation peers](18-digital.md), regenerate all six artifacts or run the full review.

```bash
python -m tools.datum_trial --out build/datum
python -m tools.verify_station --full
```

The header adds `datum` with run, role, clock, scanner serial, fixture and instrument identities. Its `fit` and `check` arrays contain validity, signed counts and separate `position_mm` values keyed by Y1, Y2 and Z. Each frame carries a `witness` with the same identities, exposure ID, capture and ready times in ns, validity and absolute coordinates. The witness must be available between capture and burst delivery. Every example and result in this study is synthetic.
