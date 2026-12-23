# Batch 26 · Encoder and scanner synchronization

**Software experiment only.** The [timing dashboard](../results/synchronization/review.html) compares simulated trigger sources against the existing passive 250 Hz recorder. The scheduler has no hardware output. The physical scanner, clock relationship, trigger electronics and encoder timing remain unverified. Keep V05 and V16 open.

## What changed

The [earlier replay](25-rehearsal.md) rejected 104 of 200 passes because a sampled encoder transition touched the exposure or landed one tick away. The [scheduler](../../openweld/tracking/synchronization.py) moves the simulated request using only information available before the shot. Each of the 200 revised schedules completed in the [host firmware simulator](../../firmware/latch/edge_trial.c). The decoder, PIO instructions, gate checks and ±1 tick guard are unchanged.

| Input | Free running | Scheduled |
|---|---:|---:|
| Fixed phase | 96 / 100 | 100 / 100 |
| Two ticks of drift per exposure | 0 / 100 | 100 / 100 |
| Staggered axes with timing jitter | 0 / 16 | 16 / 16 |
| Mixed speeds with timing jitter | 0 / 48 | 46 / 48 |
| Additional mixed speeds held out from tuning | 0 / 32 | 31 / 32 |

The [original grid comparison](../results/synchronization/comparison.csv) uses the recorded [Batch 24 results](../results/commissioning/timing.csv) as its baseline. The new schedules produced 95,000 exposures. The smallest measured gap was nine ticks. Peak absolute timing error was 15 ticks (3 µs) and peak intra-burst spacing error was 22 ticks (4.4 µs). These are simulation outcomes for this grid.

The [stress trials](../results/synchronization/stress.csv) replay both sources through the compiled model. The jitter cases include one tick of encoder jitter, two ticks of exposure jitter and signed drift of one or three ticks per exposure. Each mixed-speed axis changes between two independently drawn periods between 180 and 420 ticks. Three cases stopped because the transition history no longer fit one period. The smallest gap in the 93 completed stress passes was two ticks, just outside the rejection band. Peak spacing error reached 41 ticks (8.2 µs). These finite trials provide no field reliability estimate.

## How the timing decision works

- One tick equals 200 ns. The reference starts at tick 10,000 and repeats a burst every 1,250,000 ticks. Its five exposures are 20,000 ticks apart. Each decision uses an independent reference time, so corrections do not shift later reference times.
- At 2,000 ticks before the reference, the model supplies the six most recent transitions of each axis. The scheduler estimates the integer period from five intervals. It rejects missing, stale, future or irregular samples. A stationary or slow axis without sufficient recent history blocks this experiment.
- The scheduler searches outward from the reference, preferring the earlier time on a tie. A candidate needs 11 ticks of predicted clearance from every axis. This reserves two ticks of separation, seven for residual exposure error and two for encoder phase uncertainty. The final candidate also checks the gate closure 257 ticks later. A sudden speed change after the decision can break the forecast.
- The planned offset and its change from the previous observed offset within a burst are each limited to 43 ticks. The seven-tick residual allowance keeps the applied spacing within the recorder's ±50 ticks. The modeled request needs at least 250 ticks of lead. No fallback is issued on a failed check.
- With per-exposure drift, the correction subtracts the last observed difference between actual and requested time. With paired clocks, the scheduler uses the simultaneous counter difference at decision time instead. The mode cannot change during a pass. An unexpected exposure index or excessive residual closes the scheduler.
- The simulator generates quadrature events independently from the supplied axis parameters. The Python [trial](../../tools/sync_trial.py) verifies the recorder checksum, gate-relative times, wrapped tags and all four signed counts using a separate arithmetic model. A pass requires both the scheduler and the recorder to complete. The passive recorder cannot provide live feedback to the source.

The [example schedule](../results/synchronization/example.csv) shows absolute sampler ticks. Its [OWLAT3F record](../results/synchronization/example.owlat3f) subtracts the opening gate at tick 10. The exposure ID starts at zero and wraps modulo 32. The source may keep requesting shots after an independent recorder fault. Request counts and timing extrema in the stress table cover the simulated source schedule, including requests that the recorder never accepted.

## Two different kinds of drift

Adding two ticks per exposure produces 948 ticks (189.6 µs) of accumulated offset at the last request. A physical frequency difference can accumulate during the long gaps between bursts too. The [clock comparison](../results/synchronization/clock.csv) models a separate source counter running at 0, ±2, ±10, ±50 and ±100 parts per million relative to the sampler. It rounds the counters to integer ticks and applies the same jitter sequence to each trial.

The last-exposure correction completed three of nine cases. At the six larger offsets it exceeded the residual limit on the first exposure of the second burst. A fresh simulated pair of counter readings before every request completed all nine cases. The scheduler sees the readings only. It receives no frequency parameter. The paired study assumes simultaneous, available measurements and a source that accepts individually timed requests. Those capabilities have yet to be demonstrated.

## Rejection and throughput

Eight deliberate stress cases remained rejected. Three changed speed after the decision, placing an encoder transition at −1, 0 or +1 ticks from the first shot. The unchanged recorder rejected all three. Dense edges and insufficient history withheld the first request. Two clock jumps and one exhausted lead budget halted scheduling. The last-shot clock jump produced a structurally valid capture but failed the scheduler check.

The [service study](../results/synchronization/service.csv) uses four staggered 25 kHz axes and the complete 475-shot schedule. It models a serial consumer and an ideal FIFO. At 1,250 simulated cycles per event the peak backlog reached 2,852 words. At 1,275 cycles the ring overran. With a 625-cycle cost, a 40 ms initial pause reached 8,026 words and a 42 ms pause overran the 8,192-word ring. A fault row gives the last consumed sample tick, which can precede the overrun. Scheduling and recorder service are modeled independently. No execution time was measured on a board.

The [moving receiver](../../openweld/tracking/moving.py) still requires exact 4 ms spacing for its 250 Hz profile fixtures. This trial produces recorder evidence only. It does not pair raw optical profiles with the adjusted exposure times or exercise the live follower. That work needs exposure identity, clock correlation and a separately validated timing contract. Actual sensor latency, trigger response, clock uncertainty, input skew and sustained throughput remain open.

## Reproduce

Run from the repository root in the [review environment](18-digital.md). Open the generated review.html locally. The first command rebuilds the previous baseline independently.

```bash
python -m tools.trace_trial --out build/original-timing
python -m tools.sync_trial --out build/synchronization
python -m tools.edge_trial --full-field --log build/synchronization/example.owlat3f
python -m pytest tests/test_synchronization.py
python -m tools.verify_station --full
```
