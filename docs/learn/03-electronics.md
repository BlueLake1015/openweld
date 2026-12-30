# 03 — Electronics: drives, safety chain, and talking to a welder

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

1. Explain the PAROL6 control board's drive electronics and isolated I/O, and what their
   ratings allow you to connect.
2. Design a safety chain that makes the arc **physically impossible** in the wrong state.
   That means a dual-channel safety relay, force-guided relays and a hardware interlock you
   can draw as a truth table.
3. Size a MOSFET relay driver, its pull-down and its coil suppressor.
4. Design and check the touch-sense circuit: LED currents, the welder's idle resistance,
   polarity, fail-safe logic.
5. Scale a Hall current sensor onto a 12-bit ADC, and know why ratiometric measurement
   cancels supply errors.
6. Ground a welding cell so that welding current never flows where it should not, and know
   why HF arc starting is banned here.

Main files: `electrical/README.md` (all circuits and calculations),
`electrical/design_calcs.py` (every number, runnable), `electrical/pinout.md`,
`electrical/schematics/*.svg`, `firmware/weld_supervisor/` (the firmware that uses the
circuits).

Prerequisites: basic circuits (Ohm's law, diodes, transistors) and
[01 — Welding process](01-welding-process.md).

```mermaid
flowchart LR
    PSU["cell PSU 24 V 1.5 A<br/>PELV"] --> SR["safety relay<br/>2-channel E-stop + door"]
    SR -- "24V_SAFE (13-14)" --> KEY["key LIVE"] --> K2NC["K2 NC 31-32"] --> K1["K1 coil"] --> Q1["MOSFET Q1 ← GP10"]
    PSU --> K1NC["K1 NC 31-32"] --> K2["K2 coil"] --> Q2["MOSFET Q2 ← GP11"]
    SR -- "23-24" --> PE["PAROL6 E-STOP input<br/>(software stop)"]
    K1 -. "NO 13-14 + 23-24" .-> WT["welder remote trigger"]
    K2 -. "NO 13-14 + 23-24" .-> TS["touch sense S+ WORK / S− TORCH"]
```

---

## 1. The PAROL6 control board, from an integrator's point of view

The PAROL docs (`board/03-technical-data.md`) and the firmware sources give:

| Item | Value | What it means for you |
|---|---|---|
| MCU | STM32F446RE, 180 MHz | runs the step generation; the PC sends targets at 100 Hz over USB |
| Drivers | 6 × TMC5160 modules, SPI-configured, 10–35 V | rated 2.5 A per motor, 3.6 A short bursts only |
| Current sense resistor | `R_SENSE 0.075f` (`src/constants.h`) | with the TMCStepper library, `rms_current()` turns a mA value into driver registers |
| Motor current limits | J1–J6: 2000, 2000, 1900, 1700, 1700, 965 mA (`constants.h`) | the firmware runs at **85 %** of these (1700, 1700, 1615, 1445, 1445, 820 mA); holding current is a further 70 % (J1), 80 % (J2–J5), 88 % (J6) |
| Microstepping | 32, i.e. 6400 steps per motor turn | [05-motion-control.md](05-motion-control.md) |
| Supply | 18–24 V, 24 V 5 A recommended | keep it separate from the cell's 24 V (see §3) |
| Isolated inputs IN1, IN2 | optocouplers, 12–50 V, between HV_SEL and IN | the WIS drives them with PhotoMOS contacts (TOUCH, ARC_OK) |
| Isolated outputs OUT1, OUT2 | 0.5 A continuous, 1 A peak, 48 V max; flyback diode required | **not used for the arc**: `write_io` is immediate, not sequenced with motion |
| E-stop input | one NC input; the **PC software** stops the robot when it opens | not a safety-rated stop; the robot keeps holding torque (it has no brakes) |

Why does the current matter to a welding designer? Lower current means less torque and more
risk of lost steps ([02-mechanical-design.md](02-mechanical-design.md) §1). Higher current
means hotter motors inside a PETG forearm, which already reach 72–73 °C after 2 h. Do not
raise `MOTORx_MAX_CURRENT` to carry a heavier torch.

---

## 2. The safety chain

### Category-0 arc stop in hardware

The arc must stop even if every line of software is wrong. In this cell the **only** supply
of the K1 coil (the weld trigger relay) is **24V_SAFE**, the output 13-14 of a safety relay.
That supply then passes through the key switch's LIVE contact and K2's NC contact.

A safety relay (category examples: Pilz PNOZ s-series, Omron G9SE, Phoenix PSR) has:

- **Two channels.** The E-stop has two NC contacts in separate loops. One welded contact
  still leaves the other channel to stop, and the module sees the two disagree.
- **Cross-monitoring**, which detects a short between the channels.
- **Monitored manual reset.** Releasing the E-stop never restarts anything on its own.
- **Feedback (EDM).** The NC mirror contact of an external contactor (the optional welder
  mains contactor KM1) is in the reset loop, so a welded contactor blocks the reset.

What each output does (`electrical/README.md` §4):

| Safety-relay contact | Goes to | When the chain opens |
|---|---|---|
| 13-14 | 24V_SAFE → K1 coil chain | **the arc stops in hardware**; WIS latches ESTOP |
| 23-24 | in series with the PAROL6 E-STOP input | the PC software stops the motion; the motors keep holding torque, so the arm does not fall |
| 33-34 | KM1 welder mains contactor (option) | a second, diverse arc stop |

**Why not cut the robot's motor power?** PAROL6 has no brakes, so the arm would fall onto a
hand or the hot work. For this small arm a software stop with holding torque is the lesser
risk. It is an open risk, documented in [../build/06-safety.md](../build/06-safety.md). **No
safety performance level is claimed.**

**Worked example: E-stop to arc-off time.** Budget it stage by stage:

| Stage | Time |
|---|---|
| Safety relay output opens | ≤ 20–30 ms (module datasheet) |
| K1 releases after 24V_SAFE drops | 5–10 ms with a Zener suppressor, 15–30 ms with a plain diode |
| Welder output collapses | ≈ 0 ms if downslope = 0; otherwise the downslope time |
| **Total** | **≈ 25–60 ms**, so set the welder's downslope to 0 |

The acceptance test E4 requires the K1 contact to open within **≤ 50 ms** of pressing the
button (scope it).

### Force-guided relays and the K1/K2 interlock

An ordinary relay can weld a contact shut without anyone noticing. In a **force-guided**
relay (EN 61810-3 type A; class examples Finder 7S, Omron G7SA) all contacts sit on one rigid
carrier. If an NO contact welds, the NC contacts of that relay **cannot** close. An NC
contact therefore tells the truth about its NO contacts.

K1 (trigger) and K2 (sense) are 2 NO + 2 NC. Each relay's NC contact 31-32 sits in the
**other** relay's coil chain. K1's chain is
`24V_SAFE → F3 → key LIVE → K2 31-32 → K1 coil → Q1 → 0 V`:

| 24V_SAFE | Key | K2 | GP10 | K1 |
|---|---|---|---|---|
| 0 | – | – | – | **off** (E-stop/door) |
| 1 | DRY | – | – | **off** (dry run: arc impossible) |
| 1 | LIVE | on | – | **off** (sense interlock) |
| 1 | LIVE | off | 0 | off |
| 1 | LIVE | off | 1 | **ON** |

K2's chain is `+24V → F4 → K1 31-32 → K2 coil → Q2 → 0 V`. Even firmware that sets GP10 and
GP11 together cannot close both relays. The other NC contact (41-42) of each relay goes back
to the Pico (K1_FB, K2_FB). If the feedback disagrees with the command for ≥ 50 ms, the
firmware latches **INTERLOCK**. This is external-device monitoring in software.

### Driving a relay coil from a 3.3 V GPIO

From `electrical/design_calcs.py`:

| Step | Calculation | Result |
|---|---|---|
| Coil current | 0.7 W / 24 V | **30 mA** (use your datasheet) |
| MOSFET | logic-level, V_DS ≥ 60 V, R_DS(on) ≤ 0.2 Ω at V_GS = 2.5 V; loss I²R = 0.03² × 0.2 | **0.18 mW**, no heatsink |
| Gate pull-down | 100 kΩ: the relay stays OFF during reset, boot, a crash or an unplugged Pico; costs 3.3 V / 100 kΩ | **33 µA** |
| Suppressor, plain diode | drain clamped at 28.8 + 0.9 V | **29.7 V**; slow current decay, so a late release |
| Suppressor, diode + 18 V Zener | 28.8 + 18 + 0.9 V | **47.7 V** = 80 % of a 60 V MOSFET; **faster release, so a faster arc stop** |

Always design with 28.8 V (+20 %) for a "24 V" supply.

---

## 3. Power architecture

| Rail | Source | Feeds | Why |
|---|---|---|---|
| +24 V cell | separate DIN-rail PSU, 24 V ≥ 1.5 A, 0 V bonded to PE at one point (PELV) | safety relay, WIS, relays, stack light, field inputs, PAROL6 HV_SEL | stepper noise and faults in the robot's own 24 V 5 A supply cannot take out the safety chain |
| 24V_SAFE | safety relay 13-14 | only the K1 chain + its feedback input | no 24V_SAFE, no arc |
| +5 V | buck module | Hall sensor, Pico | the Hall measurement is ratiometric, so ripple cancels |
| +12 V ISO | 1 W isolated DC/DC (≥ 1.5 kV) | touch-sense circuit only | it floats with the welding circuit |

The power budget (`design_calcs.py`) is **8.1 W = 337 mA**, so a 1.5 A supply gives more than
4× headroom. Fuses are chosen for selectivity. Example: F3 (0.5 A) protects the K1 coil chain
and blows before F2 (1 A) on 24V_SAFE, so a short in the coil wiring does not upset the
safety-relay feedback.

---

## 4. The touch-sense circuit

### Principle: voltage collapse, read as "dark = touch"

An isolated 12 V source drives a small current through R1 (1 kΩ). The **LED of an
optocoupler sits across the tungsten-work gap**, through R2 (1.5 kΩ). When the tungsten
touches the work, it short-circuits the LED: the LED goes dark, and the Pico reads TOUCH.

Why parallel, not series? A broken wire, a dead DC/DC, an open K2 or a blown PTC also makes
the LED dark, so the circuit reads TOUCH and the robot stops. That is **fail-safe**. The
price is that TOUCH alone proves nothing, so the host checks for **"no touch" before every
search**. This is the plausibility check in `sequencer._touch_search` (SENSE_PLAUSIBILITY),
with up to 0.5 s allowed for K2 to settle.

### The numbers (`.venv/bin/python electrical/design_calcs.py`)

| Quantity | Value | How |
|---|---|---|
| LED current needed for "no touch" | 1.0 mA | collector 0.25 mA at CTR ≥ 25 % |
| LED current, not touching | **4.32 mA** nominal (3.77–5.00 worst case) | (12 − 1.15) / (1000 + 10 + 1500) |
| Margin | ≥ 3.77× | |
| V(S+,S−) open circuit | **7.63 V** | what your multimeter reads at commissioning |
| V(S+,S−) touching (1 Ω contact) | 0.13 V | below the LED threshold |
| Current through the tungsten | ≤ 13.5 mA | too small to mark the tungsten |
| Largest contact resistance still read as TOUCH | 43 Ω | |
| **Minimum welder idle resistance** | 321 Ω nominal, **409 Ω worst case** | commissioning requires ≥ 2 kΩ, i.e. ≥ 5.9 V across the leads (E2) |
| Settle time with 47 µF in the welder output | 20 ms | inside the firmware's 30 ms settle window |

### The welder is in the circuit, so polarity matters

The welder's output terminals stay connected to the torch and work while you sense. Inside,
its rectifier diodes point toward its + terminal. Connect **S+ to WORK** (welder +) and
**S− to TORCH** (welder −, DCEN), the same way round as the welder's own output. The
rectifier is then reverse-biased, and the welder looks like its idle resistance Rw (bleeders,
voltage-sense dividers). Reversed, the rectifier conducts at about 1 V, the LED never lights,
and the circuit reads **TOUCH forever**.

### Protection

K2 disconnects **both** sense leads while welding. A PTC (250 V rated) trips if something
drives real current through the leads. A bidirectional TVS (15 V stand-off, above the 13.5 V
maximum) clamps transients. The isolated DC/DC and the 5 kV optocoupler keep welding
potentials out of the Pico.

---

## 5. Arc current: a Hall sensor on a 12-bit ADC

An open-loop Hall transducer clamped around the **work lead** (±200 A, 5 V supply,
ratiometric, 10 mV/A, 2.5 V at 0 A) feeds a 10 k / 15 k divider (k = 0.6) into the RP2040's
ADC (3.3 V, 12 bit):

| Quantity | Value |
|---|---|
| Pin voltage with the sensor at its 5 V rail | 3.0 V (< 3.3 V, so the pin is protected) |
| ADC LSB at the sensor output | 1.343 mV, i.e. **0.134 A per LSB** |
| Zero-current code | 1861 |
| Arc-on threshold 10 A | 74.5 LSB above zero |
| RC filter | 6 kΩ Thevenin, corner 265 Hz; a 20 kHz inverter ripple is −37.5 dB |

**Ratiometric.** The sensor's zero (V_sup/2) and gain scale with its supply, so a 2 % supply
error would be a 5 A zero error. The WIS measures the sensor supply through an identical
divider and uses the ratio:

```
I = (2·code_out − code_sup) / (2·code_sup) · (5 V / S)        with 5 V / 10 mV/A = 500 A
```

The ADC reference, the divider ratio and the supply all cancel. Worked example
(`electrical/README.md` §7): at 120 A, code_out = 2755 and code_sup = 3723, which gives
I = 1787/7446 × 500 = **120.0 A**. If the supply sags to 4.75 V, both codes scale and the
answer is unchanged. Expect ±2–3 A overall: good enough for *arc present / arc lost*, not for
certifying a weld procedure.

The firmware decides ARC OK when the current is ≥ the threshold
(`CFG arc_on_da`, default 10.0 A). The sequencer pushes the job's thresholds at arm time:
arc_on, arc_start_ms, arc_lost_ms (`sequencer._configure_supervisor`). NO_ARC fires if the
arc is not established within `arc_start_ms` of the trigger; ARC_LOST fires if it stays below
the threshold for more than `arc_lost_ms` (200 ms by default).

---

## 6. Grounding, stray welding current and EMC

The welding current must follow exactly one loop:
**welder + → work lead → workpiece → arc → tungsten → torch lead → welder −**.

| Rule | Reason |
|---|---|
| The work lead goes to the fixture stud **FX-10 only**, never to the robot base or cell plate | if the torch insulation failed, 100+ A would otherwise look for a path through the robot's bearings, the PE conductors and the USB shield ("stray welding current", IEC 60974-9). It burns PE wires and destroys electronics |
| The torch is insulated from the robot: the G10 stack, > 10 MΩ at 500 V (E1) | [02-mechanical-design.md](02-mechanical-design.md) §4 |
| PE bonds the cell plate, robot base, WIS enclosure and welder chassis; the **welding circuit floats** | protection against mains faults without creating a parallel welding-current path |
| The cell 24 V is PELV: 0 V bonded to PE at **one** point | an earth fault blows a fuse instead of making a contact look closed |
| Torch and work leads run side by side; ≥ 20 cm from signal cables; Hall cable shielded, shield at the WIS end only; ferrite on USB | small loop area, little coupling |
| **No HF start: lift-arc only** | HF arc starting couples kilovolts at MHz into everything nearby. The touch circuit, the Pico and the PAROL6 board would be the victims, and the sense leads would be connected to the torch |

---

## Bench labs

Do these on the bench with the welder **unplugged from mains** (`electrical/README.md` §13
has the full list as EL-C tests).

1. **Relay interlock.** Power the WIS with the key in DRY. Command `TRIG 1`: you get
   `ERR TRIG KEY_DRY`. Turn to LIVE, `ARM`, `SENSE 1`, then `TRIG 1`: you get an INTERLOCK
   refusal. With a multimeter on K1 13-14 confirm it stays open throughout.
2. **Suppressor.** Scope the K1 MOSFET drain at turn-off with the plain diode, then with the
   diode + Zener. Expect about 29.7 V and 47.7 V peaks and a shorter release with the Zener.
3. **Touch sense in air.** K2 closed, torch in free air, welder disconnected: V(S+,S−) is
   about 7.6 V and the LED current about 4.3 mA. Short the leads: below 0.2 V, `EV TOUCH 1`.
4. **Ratiometric check.** Pass a known DC current (bench supply through a resistor, or
   N turns of wire × amps) through the Hall sensor. Vary its 5 V supply by ±5 % and
   confirm the reading does not move.

## Hands-on exercises

1. Recompute the not-touching LED current for Vs = 10.8 V, V_F = 1.3 V and a 20 Ω PTC. You
   should get 3.77 mA, the worst-case line of `design_calcs.py`.
2. A welder's idle resistance measures 800 Ω. Does detection still work? Compute V(S+,S−)
   and the LED current, and compare with the 409 Ω worst-case minimum and the 2 kΩ
   commissioning rule.
3. Why must the E-stop's two channels never share a conductor? Draw the fault it would hide.
4. Compute the ADC code at −50 A, and explain why the sensor must sit around the **work**
   lead, not the torch lead (hint: what else is in the torch cable?).
5. Draw the truth table for K2, the same way as for K1.

## Tests with expected results

| # | Command | Expected |
|---|---|---|
| T1 | `.venv/bin/python electrical/design_calcs.py` | `LED current, not touching (nominal) 4.323 mA`; `Minimum welder idle resistance Rw (worst case) 409.169 ohm`; `Current per LSB 0.134 A/LSB`; `Drain peak at turn-off, diode + 18 V Zener 47.700 V`; `TOTAL on the cell 24 V supply 8.092 W = 337 mA` |
| T2 | `make -C firmware/weld_supervisor test` | `55 tests, 4070378 checks, 0 failed checks, 0 failed tests` and `ino_smoke: 36 checks, 0 failed` |
| T3 | `.venv/bin/python electrical/make_schematics.py` | 8 SVGs written to `electrical/schematics/` |
| T4 | `.venv/bin/python -m pytest tests/test_supervisor_client.py` | `30 passed` (15 of them drive the real C++ core through `wis_host_sim`) |

The numbers above are calculations and host-run firmware tests. The physical values (E1–E10,
EL-C tests) are measured on the built board and recorded in
../results/physical_results.md.

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| `EV FAULT INTERLOCK` about 50 ms after boot | relays or feedback contacts not wired (normal on a bare Pico) | `DIAG`; K1_FB/K2_FB inputs | wire K1/K2 41-42 to X2.7/X2.8, or follow PROTOCOL.md's bench-test procedure |
| TOUCH reported all the time, even in air | sense polarity reversed (rectifier conducting); welder idle resistance < 409 Ω; open sense lead; dead DC/DC | V(S+,S−) in air (expect ≈ 7.6 V, ≥ 5.9 V with the welder) | S+ → WORK, S− → TORCH; check the PTC and the DC/DC; a welder with very low idle resistance needs a different sense scheme |
| TOUCH never reported | TVS or opto shorted, LED reversed, K2 not closing | short the leads by hand and watch `EV TOUCH` | replace the part; check the K2 coil chain (K1 must be released) |
| `TRIG 1` refused with the key in LIVE | not armed, door open, sense on less than 50 ms ago, latched fault, I_SENSOR | `STATUS`, `DIAG` | `RESET` after fixing the cause; `ARM` |
| K1 never closes although `trig=1` | 24V_SAFE absent (E-stop or reset), key contact, F3 blown, K2 NC open | measure along X3.1 → key → K2 31-32 → K1 A1 | reset the safety relay; replace the fuse; check the key wiring |
| Arc current reads ±5 A with no arc | sensor offset; supply-ratio divider mismatched | reading at boot (auto-zero only within ±10 A) | 0.1 % resistors in both dividers; re-seat the sensor |
| Random resets or USB drops during welding | earth loop, leads near the signal cables, HF start enabled | cable routing; welder start mode | route per §6; lift-arc only; ferrite on the USB cable |
| E-stop → arc-off slower than 50 ms | welder downslope > 0; plain diode suppressor | scope K1 and the Hall output | downslope 0; diode + Zener |

Next: [04 — Kinematics](04-kinematics.md).
