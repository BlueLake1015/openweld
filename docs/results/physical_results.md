# Physical results

> **STATUS: NOT YET PERFORMED.** No OpenWeld cell has been built yet; this repository was developed
> without access to hardware. Every number in this repository that is not on this page comes from
> simulation or calculation (see [simulated_results.md](simulated_results.md)).
>
> This page is the record sheet. Fill it in as you build, keep the raw logs (`run_*.json`, the
> calibration file, photos) next to it, and never copy a simulated number into it.

Test IDs refer to [docs/build/04-validation.md](../build/04-validation.md), which gives the procedure
and the acceptance limit for each.

## Build record

| Item | Value |
|---|---|
| Cell ID / builder | |
| PAROL6 release / control board version / firmware version | |
| Python API version (commit) | |
| Weld I/O Supervisor board revision / firmware version (`HELLO`) | |
| Welder make / model / serial; lift-arc confirmed? remote trigger pin-out | |
| Torch make / model, barrel diameter, cable length | |
| Tungsten, stickout gauge setting | |
| Date of commissioning | |

## E: electrical and safety (dry, welder unplugged unless stated)

| ID | Test | Expected (from design) | Measured | Pass? | Date / initials |
|---|---|---|---|---|---|
| E1 | Insulation tungsten ↔ robot flange, 500 V DC (electrical/README.md EL-C2) | > 10 MΩ (expect > 100 MΩ) | | | |
| E2 | Welder idle resistance across sense leads, trigger open, welder ON | ≥ 2 kΩ (≥ 5.9 V across sense leads) — electrical/README.md §6 | | | |
| E3 | Touch-sense LED current, torch in air | 3.77–5.00 mA (design 4.32 mA) | | | |
| E4 | E-stop → K1 contact open (scope / timer, EL-C17) | ≤ 50 ms | | | |
| E5 | E-stop → PAROL6 stops (software stop) | arm stops, holds position (no fall) | | | |
| E6 | Key DRY: `TRIG 1` refused | `ERR TRIG KEY_DRY`, K1 open | | | |
| E7 | Heartbeat stopped (unplug USB) while ARMED | `HB_TIMEOUT`, K1/K2 open ≤ 300 ms | | | |
| E8 | K1 and K2 never closed together (forced command sequence) | INTERLOCK latched | | | |
| E9 | Door open while ARMED | `DOOR` fault | | | |
| E10 | Hall sensor zero / 10 A test loop reading | 0 ± 3 A / 10 ± 3 A (design accuracy ±2–3 A) | | | |

## C: commissioning and calibration

| ID | Test | Expected | Measured | Pass? |
|---|---|---|---|---|
| C1 | Homing, J5 witness marks | marks align | | |
| C2 | API orientation check after homing (`pose()`) | angles ≈ 90, 0, 90 with tool NONE (PAROL docs) | | |
| C3 | TRF +Z jog of 5 mm moves the torch toward the plate (openweld tool frame) | toward the plate | | |
| C4 | Pivot calibration (`openweld calibrate tcp`), RMS / max / condition / quality | RMS ≤ 0.75 mm, max ≤ 1.5 mm, cond < 50 (GOOD ≤ 0.3 mm) | | |
| C5 | Touch latency (`openweld calibrate latency`) | 10–60 ms (simulated controller: 28.7 ms) | | |
| C6 | 3-2-1 work frame (`openweld calibrate work`), residual RMS with a 4th check point | ≤ 0.10 mm | | |
| C7 | Cable force at the torch with balancer (spring scale) | ≤ 3 N | | |
| C8 | Adapter against the real PAROL6 Python API (03-commissioning.md) | call sequence and poses as in the fake-client test | | |
| C9 | Planned vs reported pose at the first approach | ≤ 1 mm, same arm configuration | | |
| C10 | J4/J5 motor case temperature after 30 min dry cycling | ≤ 70 °C (PETG softens ~80 °C) | | |
| C11 | Datum re-touch after commissioning moves (lost-step check) | ≤ 0.10 mm change | | |

## D: dry run of OW-JOB-001 (key DRY, 10 consecutive cycles, same coupons)

Simulated reference for each column: [simulated_results.md §3](simulated_results.md).

| Cycle | Success | Cycle time (s) | h_start (mm) | h_end (mm) | Drag faults | Notes |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |
| 6 | | | | | | |
| 7 | | | | | | |
| 8 | | | | | | |
| 9 | | | | | | |
| 10 | | | | | | |

D1 = all 10 cycles succeed, D2/D3 = h_start/h_end spreads, D7 = cycle time (IDs used in 04-validation.md).

| Statistic | Acceptance (04-validation.md) | Result |
|---|---|---|
| Spread (max − min) of h_start over 10 cycles | ≤ 0.10 mm | |
| Spread of h_end | ≤ 0.10 mm | |
| Clearance pass at 0.5 mm arc length (D4): no contact along the seam | no DRAG | |
| Joint-line offset seen by camera / feeler at 5 points (D5) | ≤ 0.3 mm | |
| Datum re-touch after 10 cycles (lost-step check, D6) | ≤ 0.10 mm change | |
| Cycle time | 60 ± 5 s | |

## F: fault injection on hardware (key DRY unless stated; 04-validation.md)

| ID | Fault injected | Expected | Result | Pass? |
|---|---|---|---|---|
| F1 | E-stop pressed mid-travel | ESTOP, arm stops and holds, K1/K2 open | | |
| F2 | Door opened mid-travel | DOOR fault | | |
| F3 | USB to WIS unplugged mid-travel | HB_TIMEOUT ≤ 300 ms; sequencer BACKEND fault, arm stopped | | |
| F4 | Key turned during a run | KEY fault, disarmed | | |
| F5 | Sense lead disconnected before a search | SENSE_PLAUSIBILITY, no search | | |
| F6 | Datum/plate removed (no contact) | NO_CONTACT after the search distance | | |
| F7 | Raised spot on the seam (2 mm shim) | DRAG in the dry run | | |

## W: live welding (qualified welding operator only, after E, C and D pass)

| Coupon | WPS (A, mm/s, arc mm) | Operator | Arc start OK | Bead width (mm) | Full penetration | Visual (ISO 5817 level) | Bend / macro | Notes |
|---|---|---|---|---|---|---|---|---|
| | | | | | | | | |

Sign-off: E ☐ C ☐ D ☐ — safety validation complete, cell released for live welding by:
name ______________________ qualification ______________________ date __________
