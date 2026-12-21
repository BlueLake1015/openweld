# 09 — Build lab: from an empty bench to the live-weld gate

This module is the hands-on spine of the course. It turns modules 01–08 into twelve labs,
**A to L**. Each lab has a goal, the parts it needs, steps, the expected results (simulated
and physical, kept apart) and a sign-off. The labs follow the build order of
[../build/00-overview.md](../build/00-overview.md), and the detailed procedures live in the
build documents:

| Labs | Build document |
|---|---|
| A–C | (software and firmware only) |
| D–E | `electrical/README.md` §13, [../build/03-commissioning.md](../build/03-commissioning.md) steps 5–6 |
| F–H | [../build/02-assembly.md](../build/02-assembly.md), commissioning steps 1–4 and 7–8 |
| I | commissioning steps 9–12 |
| J–K | [../build/04-validation.md](../build/04-validation.md) |
| L | [../build/05-live-welding-handover.md](../build/05-live-welding-handover.md) |

> **The rule of this module:** no arc before **Lab L**, and Lab L is run by a **qualified
> welding operator**, after the go/no-go sign-off. Until then the key switch stays in **DRY**,
> where the arc is impossible in hardware.

Record every physical result in [../results/physical_results.md](../results/physical_results.md)
under the given ID. Never copy a simulated value into that file.

```mermaid
flowchart LR
    A[A Simulation] --> B[B Design files] --> C[C Firmware on PC]
    C --> D[D WIS bench] --> E[E Safety chain]
    B --> F[F PAROL6] --> G[G Holder + fixture] --> H[H Cell integration]
    E --> H --> I[I Calibration] --> J[J Dry runs] --> K[K Fault drills + sign-off]
    K --> L{{L Live gate<br/>qualified operator}}
```

---

## Lab A — The whole cell in simulation

**Goal:** see every phase of the weld cycle and every fault before touching hardware.
**Needs:** a PC with the repository; `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`.

Steps and expected results (all simulated):

| Step | Command | Expected |
|---|---|---|
| A1 | `.venv/bin/python -m pytest` | 94 passed (count at the time of writing) |
| A2 | `.venv/bin/openweld plan programs/butt_joint_100mm.yaml` | spin 90°, worst margin 45.9°, J3 74.8 %, `PLAN OK` |
| A3 | `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml` | `success=True`, cycle ≈ 62 s, `h_start_mm=-0.054` (the stop overshoot), travel 93.99 mm at 2.998 mm/s |
| A4 | `… simulate … --dz 0.8 --tilt 0.5` | `h_start_mm=1.167`, `h_end_mm=0.344`: the touches find the fixture error |
| A5 | `… simulate … --mode SIM_ARC` | `success=True`, `mean_current_a=45.0`, arc time 32.75 s |
| A6 | `… simulate … --mode SIM_ARC --fault arc_lost@30` | `fault=ARC_LOST`, exit code 2 |
| A7 | `… simulate … --fault estop@12` | `fault=ESTOP`, exit code 2 |

Explain A3's −0.054 mm using [05-motion-control.md](05-motion-control.md): search speed
2 mm/s × (20 ms stop latency + up to 10 ms poll).

**Sign-off A:** you can name every phase in the event log (`--log run.json`) and say which
interlock caught A6 and A7.

## Lab B — The design files

**Goal:** regenerate and question the design.
**Needs:** `.venv/bin/pip install -e ".[cad]"` (CadQuery, a large download).

1. `.venv/bin/python tools/layout_study.py` takes about 45 s on 16 cores and rewrites
   `cad/cell_layout.json`. Expect the best cell at seam centre (0.32, 0, 0.12) m, spin 90°.
2. `.venv/bin/python cad/build_cad.py`, then `.venv/bin/python -m pytest tests/test_cad.py`.
   Expect `17 passed`, a tool mass of 0.3821 kg, creepage 13.0 mm.
3. Open `cad/out/step/ASSY_cell_B.step` in any STEP viewer and find the datum pads, the
   pivot pin and the ground stud.
4. Do exercises 1–3 of [02-mechanical-design.md](02-mechanical-design.md).

**Sign-off B:** you can explain the 120 mm coupon height, the 187 mm datum baseline and the
side-mounted torch, each with its number.

## Lab C — Firmware on the PC

**Goal:** trust the supervisor's logic before soldering anything.

1. `make -C firmware/weld_supervisor test` gives `55 tests, 4070378 checks, 0 failed`.
2. `.venv/bin/python -m pytest tests/test_supervisor_client.py` gives `30 passed`.
3. Read `firmware/weld_supervisor/PROTOCOL.md`. Then break one rule in
   `src/wis_core.cpp` deliberately: for example, change the heartbeat check or the
   `sense_gap_ms` comparison. Run `make test` and find which test catches it. The supervisor's
   author reports that six such deliberate mutations were all caught; if yours is not, you
   have found a missing test. **Revert the change.**

**Sign-off C:** you can state the five conditions for `TRIG 1` and the eight fault codes.

## Lab D — Weld I/O Supervisor on the bench

**Goal:** a working WIS, tested without a welder.
**Needs:** WIS parts ([../build/01-bom.md](../build/01-bom.md) §D), bench supply, multimeter,
scope.

1. Build it per `electrical/README.md` and `electrical/pinout.md`; flash it.
2. Run the EL-C bench tests (§13 A–B): `HELLO`; the relay interlock (bench lab 1 of
   [03-electronics.md](03-electronics.md)); the suppressor peaks (≈ 29.7 V diode,
   ≈ 47.7 V diode + Zener).
3. Touch sense with no welder: open leads about 7.6 V, LED about 4.3 mA, shorted gives
   `EV TOUCH 1`.
4. Hall sensor: zero reads 0 ± 3 A; a known 10 A loop reads 10 ± 3 A (**E10**).

Expected physical values are the design values above. **Sign-off D:** EL-C bench tests and
E10 recorded.

## Lab E — Safety chain

**Goal:** prove the hardware arc stop and the software robot stop.

1. Wire the E-stop (two channels), reset button, key switch and optional door to the safety
   relay. Wire 24V_SAFE to the K1 chain, and KS 23-24 to the PAROL6 E-STOP input.
2. **E6:** key in DRY → `TRIG 1` returns `ERR TRIG KEY_DRY` and K1 stays open.
3. **E4:** with the key in LIVE and the WIS armed and triggered (welder **disconnected**),
   press the E-stop and scope K1. It must open in **≤ 50 ms**.
4. **E7:** unplug the WIS USB while it is armed. Expect `HB_TIMEOUT` and K1/K2 open within
   300 ms. **E8:** force a K1+K2 request and expect INTERLOCK. **E9:** door open while armed
   gives DOOR.

Simulated reference: in [../results/simulated_results.md](../results/simulated_results.md)
§5, every injected fault ends with trigger and sense off. **Sign-off E:** E4, E6–E9 recorded.

## Lab F — PAROL6 robot

**Goal:** a homed robot that the OpenWeld adapter can drive.

1. Build or unpack the PAROL6 (official instructions). Print TH-01 in ASA
   ([../build/02-assembly.md](../build/02-assembly.md) stage 1).
2. Home it. **C1:** the J5 witness marks align; `j5_homing_offset` is 8900.
3. Install the PAROL6 Python API at the pinned commit and start `parol6-server`
   ([../build/03-commissioning.md](../build/03-commissioning.md) step 2).
4. **C8:** run the adapter's call sequence against the real API (commissioning step 3). The
   adapter was only tested against a fake client, so this is where its assumptions meet
   reality.
5. **C2/C3:** orientation checks. The API pose after homing, with tool NONE, is about
   (…, 90, 0, 90). A TRF +Z jog of 5 mm moves the torch toward the plate once the tool is
   set.

**Sign-off F:** C1, C2, C3, C8 recorded.

## Lab G — Torch holder and fixture

**Goal:** the mechanical parts assembled and measured.

1. Torch holder: [02-assembly.md](../build/02-assembly.md) stage 2. Expect **E1** > 10 MΩ
   (likely > 100 MΩ) and a tool mass of 382 ± 15 g.
2. Mount it (stage 3): blue threadlocker; J5 homing with the torch fitted does not touch
   anything else.
3. Fixture (stage 4): datum coplanarity ≤ 0.02 mm; pivot apex 0.00 ± 0.05 mm.

**Sign-off G:** E1, mass, coplanarity and the J5 homing check recorded, with photos.

## Lab H — Cell integration

**Goal:** everything on one plate, wired, grounded, welder connected but **off**.

1. Stage 5 of the assembly guide: coupon top at **120.0 ± 0.2 mm**; **C7** cable force
   ≤ 3 N with the balancer.
2. Stage 7: the work lead to FX-10 only; sense polarity S+ → WORK, S− → TORCH; PE
   continuity.
3. **E2/E3:** welder ON, trigger open. Across the sense leads you need ≥ 5.9 V (idle
   resistance ≥ 2 kΩ), and an LED current in 3.77–5.00 mA.

**Sign-off H:** E2, E3, C7 recorded.

## Lab I — Calibration

**Goal:** the cell knows where its tool and its fixture are.
**Theory:** [06-calibration.md](06-calibration.md).

| Step | Command | Expected (physical acceptance) | Simulated reference |
|---|---|---|---|
| I1 **C4** pivot TCP | `openweld calibrate tcp programs/butt_joint_100mm.yaml -n 6` | RMS ≤ 0.75 mm (GOOD ≤ 0.3 mm), max ≤ 1.5 mm, cond < 50; TCP near (−128, 0, 47) mm in the model frame | Monte Carlo pivot RMS p95 ≈ 0.6 mm (§6 of the simulated results) |
| I2 **C5** touch latency | `openweld calibrate latency …` | 10–60 ms | simulator 28.7 ms |
| I3 **C6** 3-2-1 work frame | `openweld calibrate work …` | residual ≤ 0.10 mm with a 4th check point; the log line `3-2-1 fit … flank_offsets_mm` shows ≈ 0.41 (side) and 0.70 (end) | cone-contact simulation recovers an injected 0.6/0.8/0.7 mm, 0.2°/0.3° fixture error to ≤ 0.03 mm across the joint |
| I4 **C9** planned vs reported pose | commissioning step 10 | ≤ 1 mm, same arm configuration | — |

**Sign-off I:** `calibration/cell_calibration.json` saved; C4, C5, C6, C9 recorded.

## Lab J — Dry runs: the repeatable task

**Goal:** OW-JOB-001 runs ten times without an arc, and repeats.

1. `openweld run programs/butt_joint_100mm.yaml --mode DRY_RUN`, ten consecutive cycles on
   the same coupons (**D1–D3, D7**). Acceptance: all succeed; spreads of h_start and h_end
   ≤ 0.10 mm; cycle 60 ± 5 s. The sense circuit stays on during travel, so any contact
   raises **DRAG**.
2. **D4** clearance pass at 0.5 mm arc length: no DRAG
   ([../build/04-validation.md](../build/04-validation.md) §3).
3. **D5** joint-line check at 5 points: ≤ 0.3 mm.
4. **C10** wrist temperature after 30 min of cycling: ≤ 70 °C. **C11/D6** datum re-touch:
   ≤ 0.10 mm change (lost-step check).

Simulated reference: 10 cycles with random fixture errors all succeed; touch error
≈ −0.05 mm ± 0.01 mm (§3 of the simulated results). The simulator is deterministic, so the
physical spread is the real information.

**Sign-off J:** the D table of `physical_results.md` filled.

## Lab K — Fault drills and the go/no-go

**Goal:** prove on the real cell that every fault ends in a safe state, then sign off.

1. **F1–F7** ([04-validation.md](../build/04-validation.md) §5): E-stop mid-travel, door,
   USB unplug, key turned, sense lead disconnected, no contact, a 2 mm shim on the seam
   (DRAG).
2. Review groups E, C, D and F against their limits. Sign the go/no-go
   ([04-validation.md](../build/04-validation.md) §6 and the bottom of
   `physical_results.md`).

**Sign-off K:** the go/no-go is signed by the responsible person. **No-go means: back to
Lab I or the failing group.**

## Lab L — Live-weld gate (qualified welding operator only)

**Goal:** the first arc, under control.
**Who:** a **qualified welding operator** (ISO 14732 for mechanized welding, or your local
equivalent). The learner watches from outside the screens.

1. The operator reads [../build/05-live-welding-handover.md](../build/05-live-welding-handover.md)
   and checks the prerequisites: E, C, D, F passed and signed.
2. Cell checks: PPE, screens, **fume extraction on (stainless gives Cr(VI) fumes)**, fire
   extinguisher, gas leak check, welder in lift-arc / 2T / DCEN / downslope 0 /
   post-flow ≥ 6 s.
3. Turn the key to LIVE and run
   `openweld run programs/butt_joint_100mm.yaml --mode LIVE --qualified-operator NAME`. Type
   the job name at the prompt.
4. Procedure qualification on scrap coupons, starting at OW-WPS-001 (45 A, 3 mm/s), then the
   matrix of the handover document. Evaluate the coupons: visual (ISO 5817), root, bend or
   macro.
5. Record everything in the **W** table of `physical_results.md`.

There is no simulated equivalent of Lab L's result. The SIM_ARC run of Lab A only exercises
the code path.

---

## Checklist for the whole module

| Lab | Physical IDs | Done |
|---|---|---|
| A | — (simulation) | ☐ |
| B | — (design) | ☐ |
| C | — (host tests) | ☐ |
| D | E10, EL-C | ☐ |
| E | E4, E6, E7, E8, E9 | ☐ |
| F | C1, C2, C3, C8 | ☐ |
| G | E1, mass, coplanarity | ☐ |
| H | E2, E3, C7 | ☐ |
| I | C4, C5, C6, C9 | ☐ |
| J | D1–D7, C10, C11 | ☐ |
| K | F1–F7, go/no-go | ☐ |
| L | W (operator) | ☐ |

When something fails, use [10-troubleshooting.md](10-troubleshooting.md).
