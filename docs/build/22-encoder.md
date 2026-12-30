# OWLAT3 · Passive encoder acquisition review

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

Download the [timing viewer](../results/encoder/inspect.html) and open it locally. Try four transitions with a 2,100 ns offset. The 100 kHz model reads zero. The 5 MHz model counts all four. Change the CPU service budget to 1,500 cycles to see an overrun.

**Engineering hold.** The new RP2040 firmware is a separate, uncommissioned recorder for offline review. It has no motor, process or safety outputs. Keep [V05 and V16](../../hardware/arc_one/pilot/validation.csv) open pending independent measurements. This work does not start physical commissioning. The v70 and v71 labels refer to software revisions.

## What changed

OWLAT2 processed every sample at 100 kHz. The new [PIO program](../../firmware/latch/changes.pio) samples the same [16 OW-LAT inputs](../../hardware/arc_one/cell/OW-LAT/pins.csv) together every 25 system clocks. The [firmware](../../firmware/latch/edge.c) requires the reported system clock to be 125 MHz. Each interval is nominally 200 ns. Both program branches occupy the same number of cycles unless the receive FIFO stalls.

The first sample and each changed sample generate two 32-bit words. One stores the 16 inputs, the other the sample number from the PIO counter. A DMA channel transfers these pairs from the joined RX FIFO to a 32 KiB aligned circular buffer. See the [RP2040 data sheet](https://pip-assets.raspberrypi.com/categories/814-rp2040/documents/RP-008371-DS-1-rp2040-datasheet.pdf?disposition=inline&template=academic) chapters 2.5 and 3. The consumer checks the completed transfer count both before and after the pair copy. A half-written pair waits. A backlog reaching 8,192 words invalidates the run. The buffer can carry at most 4,095 complete unread pairs before that threshold.

The [decoder](../../firmware/latch/edge.h) counts four signed quadrature channels from gate opening. The window must start low. The first shot supplies the initial five-bit Gray tag. Later tags increment modulo 32. The 475 exposures form 95 bursts of five. The following are simulation assumptions.

- Successive shots within a burst must be 1.99–2.01 ms apart. First shots of adjacent bursts must be 199–601 ms apart.
- A high pulse must last 20 µs to 10 ms. The tag must be stable for two samples before a shot and through the falling edge.
- Two-bit jumps, detected same-axis transitions less than five ticks apart and a count transition within one tick of an exposure are rejection conditions. This guard can discard an entire pass. It does not resolve analog edge order.
- The capture window must close before 40 s. Software watchdogs also bound the initial wait and a silent open gate. A DMA error or FIFO stall invalidates even a just-closed capture.

The firmware exports only after acquisition stops. A valid log has a fixed header, 475 indexed rows and an END record. Row fields are index, tick relative to gate, tag, X, Y1, Y2 and Z. The trailer carries row count, closing tick, change count, peak observed pending words and CRC-32. The checksum covers all row fields followed by the four numeric trailer fields in little-endian 32-bit words. A failure returns a fault record without data rows. The [reader](../../openweld/tracking/edge.py) checks structure and checksum. The five-bit tag alone cannot establish absolute exposure identity. The recorder has no live path to the tracking controller.

## Evidence and limits

| Experiment | Recorded result |
|---|---|
| [Original 80 cases](../results/encoder/comparison.csv) | OWLAT2 had 22 correct, 24 phase faults and 34 wrong. OWLAT3 matched 80 of 80 at 1,038 ns between transitions |
| [Timing sweep](../results/encoder/summary.json) | 200 offsets in 1 ns steps × four initial phases × two directions × one to four transitions. All 6,400 cases matched on four simultaneous channels |
| [Sustained input](../results/encoder/sustained.csv) | 100,000 transitions per axis at 1,038 ns spacing with ideal immediate drain. The deliberate 30 ns counterexample still lost four steps |
| [Scan](../results/encoder/scan.owlat3) and [follow](../results/encoder/follow.owlat3) | All 950 times, tags and four-axis counts matched the synthesized targets. The 0.0005 mm maximum coordinate residual is integer rounding in the same fixture |
| [Fault trials](../results/encoder/faults.csv) | 20 rejection tests, including malformed pulses, exposure ambiguity, channel loss, invalid order, simulated stall and overwrite |
| [Buffer pressure](../results/encoder/backlog.csv) | At one simultaneous event every six sample intervals, a consumer serving one every eight intervals overran |
| [Independent axis schedules](../results/encoder/staggered.csv) | Staggered 25,000 / 25,000 / 25,000 / 16,667 transitions in one virtual second. A 1,250-cycle service budget kept up. The 1,500- and 2,000-cycle budgets overran |

The 1,038 ns input is the earlier one-metre encoder option study. It is not a measured minimum at the pins. The [host model](../../firmware/latch/edge_trial.c) interprets the assembled PIO instructions used in the firmware, including the wrap and delay fields. Constant samples between scheduled moves are fast-forwarded in the long fixture runs. The short sweeps explicitly execute both branches. The host supplies ideal FIFO transfers and synthetic CPU servicing. It does not simulate physical input synchronization, metastability, DMA contention, actual CPU execution time, cable effects or electrical noise. Event counters and buffer budgets are separate from physical throughput.

The complete replays synthesize integer steps between saved moving observations and deliberately leave a quiet interval around the exposure. They test data handling, not the probability of a real collision between edges and strobes. The 30 ns negative control demonstrates the continuing sampling limit. Verify all four channels, transient spacing, sampling jitter, timestamp alignment, capture losses and sustained service under load against an independent instrument before considering position evidence. The 1 kΩ input resistors do not establish receiver compatibility. No connection to machine wiring or direct encoder tap is authorized.

## Reproduce

From the repository root in the [review environment](18-digital.md#local-installation), use the following offline commands.

```bash
python -m tools.edge_trial --out build/edge-review
python -m tools.edge_trial --log build/edge-review/follow.owlat3
python -m pytest tests/test_edge.py
python -m tools.verify_station --full
```

The embedded target uses Pico SDK 1.1.2 and Arm GNU 10.3.1 in the local build. The checked-in [instruction image](../../firmware/latch/changes_program.h) is shared by the host and embedded builds. CMake and the Python trial check its source digest. The following optional build also regenerates the image with the SDK's host assembler for comparison. The forced standard header accommodates the older assembler on the tested host. Use an existing SDK checkout with its USB dependency and a cross compiler on PATH.

```bash
cmake -S "$PICO_SDK_PATH/tools/pioasm" -B build/edge-asm -DCMAKE_CXX_FLAGS="-include cstdint"
cmake --build build/edge-asm
python firmware/latch/program.py build/edge-asm/pioasm --check
cmake -S firmware/latch -B build/edge-pico
cmake --build build/edge-pico --target ow_edge_capture
```

The original OWLAT1 and OWLAT2 targets and formats are retained. The firmware was cross-built only. No board was flashed. The existing OW-SIM source generates a different schedule and cannot establish the new recorder's behavior on hardware.
