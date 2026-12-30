# 07 — Sensing: touch, arc current, drag and seam sensors

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- explain how the touch-sense circuit detects contact, and why it is wired
  so that a broken wire reads "TOUCH";
- calculate the touch-sense currents, thresholds and the welder
  compatibility limit from `electrical/design_calcs.py`;
- scale a Hall-effect arc-current transducer into ADC codes, and explain the
  ratiometric correction;
- describe how each sensor appears in the sequencer's decisions
  (`openweld/sequencer.py`);
- use the dry-run drag check and know its limits;
- design a laser-line seam sensor on paper (triangulation) and say what it
  would add.

The electrical details (schematics, part choices, wiring) are in
`electrical/README.md` §6–7 and module 03. This module is about **what the
signals mean** and **how the software uses them**.

---

## 1. The sensing map of the cell

```
 sensor                         measures                    used by (sequencer / supervisor)
 ─────────────────────────────  ──────────────────────────  ─────────────────────────────────────
 touch sense (12 V, opto)       tungsten ↔ work contact      touch searches, lift check, drag check
 Hall transducer on work lead   arc current (±200 A)         ARC_WAIT, arc_ok, NO_ARC, ARC_LOST
 isolated voltage transducer    arc voltage (optional)       logging, arc-length trend
 safety relay → 24V_SAFE        E-stop chain / door          ESTOP / DOOR faults (hardware + fw)
 key switch (2 contacts)        DRY / LIVE                   K1 coil chain (hw), KEY fault (fw)
 K1/K2 force-guided aux         relay really released?       INTERLOCK (relay feedback)
 PAROL6 is_estop_pressed()      robot E-stop input           sequencer _check()
 robot joint counts             position (open loop!)        everything; verified by touches
```

The arm has **no position sensors** besides its homing switches (module 05).
Touch sensing is the cell's only direct measurement of where the work really
is. That is why it runs at both ends of every seam.

## 2. Touch sensing: the "voltage collapse" circuit

**Principle** (`electrical/README.md` §6). An isolated 12 V supply puts a
small voltage across the gap between tungsten and work through relay K2. An
optocoupler LED sits **across** the gap. Not touching, the voltage is there
and the LED is lit. On contact, the gap shorts the LED and it goes dark.

```
  +12 V iso ──R1 1k──┬──K2──► S+ ── WORK (welder +)          LED lit   = NOT touching
                     │                                       LED dark  = TOUCH
                   R2 1k5                                         or open wire / dead DC-DC /
                     │                                               open K2 / blown PTC
                  ▼ LED (opto) ──► Pico GP9 (TOUCH_N)
                     │
  0 V iso ───────────┴──K2──► S− ── TORCH (welder −)
```

**Why "lit = not touching".** Every failure (broken wire, dead supply, open
relay, tripped PTC) also turns the LED dark and reads TOUCH. A failure makes
the robot *stop*. It can never make the robot drive the tungsten into the
work. The price: TOUCH alone proves nothing. So the host must first see
**"no touch"** (LED lit, circuit proven) before every search. That is the
**plausibility check**.

**Polarity.** S+ goes to the work, which is the welder's + terminal in DCEN.
Connected the other way, the welder's output rectifier conducts and the
circuit reads TOUCH forever.

**Worked numbers** (`.venv/bin/python electrical/design_calcs.py`):

| Quantity | Value | Meaning |
|---|---|---|
| LED current needed for "no touch" | 1.0 mA | from the opto's CTR and the 10 k pull-up |
| LED current, not touching (nominal / worst low) | 4.32 / 3.77 mA | 3.77× margin |
| Voltage across the sense leads, open (nominal) | 7.63 V | what a DMM reads at commissioning |
| Voltage when touching (1 Ω contact) | 0.131 V | far below the LED threshold, so I_LED ≈ 0 |
| Touch current through the tungsten (worst) | 13.5 mA | does not mark the tungsten or the work |
| Largest contact resistance still read as TOUCH | 43.0 Ω | oxide or scale on the plate can matter |
| Minimum welder idle resistance Rw (worst case) | 409 Ω | below it, the welder itself "touches" |
| Commissioning acceptance | Rw ≥ 2 kΩ, i.e. ≥ 5.86 V across the open leads | 3.14 mA LED current at the limit |
| Settling with a 47 µF welder output capacitor | 20.2 ms | inside the firmware's 30 ms settle window |

**How the firmware reports it** (`firmware/weld_supervisor/PROTOCOL.md` §7).
`STATUS touch=0` appears **only** while K2 is closed, has settled for 30 ms,
and the LED is lit. Sense off, still settling, an open wire, or real contact
all read `touch=1`.

**How the sequencer uses it** (`_touch_search` in `sequencer.py`):

```
set_sense(True)
wait up to 0.5 s for touch == False     ← plausibility; else SENSE_PLAUSIBILITY fault
start a guarded move along the electrode at search_speed (2 mm/s), up to 10 mm
every 10 ms: if touch → robot.stop()    ← overshoot = v × latency (module 05 §4)
no touch within 10 mm → NO_CONTACT fault
h = (contact − nominal) · normal        ← surface offset, used to correct the weld line
```

**Simulated result** (`openweld simulate programs/butt_joint_100mm.yaml`,
DRY_RUN, no fixture error): `h_start_mm=-0.054`, `h_end_mm=-0.05`. The 0.05 mm
is pure overshoot, because the true offset is zero. With an injected error
(dz = 0.8 mm, tilt 0.5°) the dry run measures `h_start_mm=1.167` and
`h_end_mm=0.344`, against true values of +1.210 and +0.390 mm. Over 10
randomised cycles the error is a constant −0.048 mm with σ = 0.007 mm
(`docs/results/simulated_results.md` §3). It is systematic, so it can be
calibrated out (module 06 §4).

## 3. Arc current: the Hall transducer

The welding current (10–200 A) must never flow through the electronics. A
split-core **open-loop Hall transducer** clamps around the work lead and
outputs a voltage proportional to the current: 2.5 V at 0 A and 10 mV/A at a
5 V supply (`electrical/README.md` §7).

**Scaling to the RP2040 ADC** (3.3 V, 12 bit; its pins are not 5 V tolerant):

```
divider k = 15k / (10k + 15k) = 0.6          (a 5 V rail fault reads 3.0 V: pin safe)
1 LSB at the pin     = 3.3 / 4095        = 0.806 mV
1 LSB at the sensor  = 0.806 / 0.6       = 1.343 mV
current per LSB      = 1.343 / 10 mV/A   = 0.134 A/LSB
zero current: code 1861;  +200 A: 3350;  −200 A: 372
arc-on threshold 10 A = 74 LSB above zero
RC filter: R_th = 6 kΩ, C = 100 nF → 265 Hz;  20 kHz inverter ripple −37.5 dB
```

**The ratiometric trick.** The sensor's zero (V_sup/2) and its gain both
scale with its supply. A 2 % supply error alone would shift the zero by 5 A.
So the firmware also measures the supply through an identical divider and
uses the ratio:

```
I = (2 · code_out − code_sup) / (2 · code_sup) × 500 A
120 A: code_out 2755, code_sup 3723  →  (5510 − 3723)/7446 × 500 = 120.0 A
supply sags 5 %: codes 2617 / 3537   →  119.9 A   (the error cancels)
```

`firmware/weld_supervisor/src/wis_analog.h` does this in integer arithmetic
and checks plausibility (supply 4.0–5.37 V, output not near a rail). An
implausible sensor refuses `SENSE`/`TRIG` with `I_SENSOR`.

**How the current is used.**

| Where | Rule | Default |
|---|---|---|
| firmware `NO_ARC` | trigger on, but the arc (≥ `arc_on_da`) not seen within `arc_start_ms` | 10.0 A, 3000 ms (2999 ms OK, 3000 ms fault) |
| firmware `ARC_LOST` | arc established, then below the threshold for more than `arc_lost_ms` | 200 ms (201 ms fault) |
| firmware `SENSE 1` refusal | \|I\| ≥ 2.0 A: the output may be live | — |
| sequencer `ARC_WAIT` | waits for `arc_ok` after the lift, at most `arc_start_timeout_s` | 3.0 s |
| sequencer `_check()` | while `_arc_expected`, `arc_ok` false → `ARC_LOST`, immediately at the 10 ms poll | — |

The host reacts faster than the firmware (the next 10 ms poll versus 200 ms).
The firmware is the backstop when the host is slow or dead. In the fault
matrix of the simulated results, an injected arc loss cut the trigger 12 ms
later.

## 4. Arc voltage (optional)

An **isolated** voltage transducer (0–100 V → 0–5 V) across torch and work
feeds a third ADC channel at **0.027 V/LSB**. Kelvin-connect it (separate
thin wires at the torch and at the work clamp) so cable drop is not measured.

What can it tell you? The `wps.py` voltage model has a slope of 1.6 V per mm
of arc length (module 01 §6). In that model one LSB corresponds to
0.027/1.6 ≈ 0.017 mm of arc length. In practice noise, tungsten condition and
the model error limit you to *trends*: a slowly rising voltage over a seam
means the arc is lengthening (plate falling away, tungsten burning back).
OpenWeld logs it; it does not control on it.

## 5. Drag detection in the dry run

In DRY_RUN the sense circuit stays **on** during the weld travel, with the
tungsten 1.5 mm above the plate (`_contact_forbidden` in `sequencer.py`). Any
contact means the arc-length path is wrong. The sequencer stops and raises
**DRAG**.

The test `test_dry_run_detects_drag` places a 2 mm high spot (distortion, or a
tack weld) in the middle of the seam. The end touches cannot see it, because
they only measure the ends. The dry run stops with `fault == "DRAG"`.

Limits of the drag check:

- it only detects *contact*: anything that reduces the gap but stays above
  0 mm goes unnoticed. For a stricter check, run a dry pass with a smaller
  `arc_length_mm` (say 0.5 mm) as a flatness test;
- it cannot run during a live weld (sense and trigger are mutually exclusive
  by hardware interlock);
- it says nothing about the lateral (across-joint) position.

## 6. What a laser-line seam sensor would add

Touch sensing cannot find the **joint line** of a zero-gap butt joint: there
is nothing to touch. OpenWeld relies on the fixture (the centring blade) plus
3-2-1 calibration for that (module 06). A laser-line sensor (a line laser plus
a camera at an angle) measures the joint's cross-section directly.

**Triangulation.** The laser plane is vertical. The camera looks at the line
at an angle θ to that plane. A height change Δz shifts the imaged line
sideways by Δz · sin θ (object-plane units, small-angle approximation):

```
          camera
            ╲  θ
             ╲
   laser ─────┼──────  plane
              │╲
              │ ╲  line image shifts by Δz·sinθ
   surface ───┴──── Δz
```

**Worked example** (assumed sensor: 1280 px across a 40 mm field of view,
θ = 30°):

```
lateral resolution = 40 mm / 1280 px          = 31.25 µm/px
height per pixel    = 31.25 / sin 30°          = 62.5 µm
with 0.1 px sub-pixel line fitting             ≈ 6.3 µm
```

That resolves a 1 mm sheet edge and a joint gap easily. What it would add:
the lateral joint position at every point of the seam, the gap and mismatch
(fit-up quality before the arc), and seam tracking on curved or distorted
parts. What it would cost: a **hand-eye calibration** (camera to flange), a
heat- and spatter-proof housing, arc-light filtering, and a new sensor
interface next to `WeldIO`. Treat it as a project after the basic cell works.

## 7. Fusion ideas (for later)

- **Plate height.** Combine the two touch heights with the arc-voltage trend
  in a simple Kalman filter: the touches give absolute heights at the ends,
  the voltage a relative trend in between.
- **Process monitoring.** Measured U·I and the actual speed give the *real*
  heat input per seam, Q = 0.6 · Ū · Ī / v. Compare it with the WPS and flag
  outliers.
- **Health.** Touch heights over many cycles show tungsten wear (stick-out
  shrinking) and lost steps (sudden jumps).

## 8. Where each sensor appears in the code

| Status field (`WeldIOStatus`) | Read in | Decision |
|---|---|---|
| `estop_ok`, `door_closed`, `fault` | `WeldSequencer._check()` every 10 ms | ESTOP / DOOR / supervisor fault → safe stop |
| `key_live` | `preflight()`, `_check()` | refuse LIVE in DRY; KEY fault if it changes |
| `trigger_on` | `_check()` in DRY_RUN | INTERLOCK if the trigger is ever on in a dry run |
| `touch` | `_touch_search`, LIFT check, drag check | contact, plausibility, `LIFT_CHECK`, DRAG |
| `arc_ok`, `current_a` | `ARC_WAIT`, `_check()` | NO_ARC, ARC_LOST; logged mean current |
| `sense_on` | drag check | only while sense is on |

---

## Hands-on exercises

1. **Paper: LED current.** With Vs = 12 V, R1 = 1 kΩ, R2 = 1.5 kΩ, a PTC of
   10 Ω and V_F = 1.15 V, compute the LED current when not touching. Check
   against `design_calcs.py` (4.323 mA).
2. **Paper: welder compatibility.** A welder has 1.2 kΩ idle resistance. Is
   it compatible with the 2 kΩ commissioning rule? Compute the LED current
   anyway. What would you do?
3. **Paper: ADC codes.** What ADC code does 45 A give (nominal supply)?
   (Expected: V = 2.95 V → pin 1.77 V → code ≈ 2196.)
4. **Code: plausibility.** In a copy of the simulator, make `SimWeldIO` always
   report `touch=True` while sense is on (an open wire). Run a dry run and
   confirm the fault is `SENSE_PLAUSIBILITY`.
5. **Code: drag.** Change the bump height in `test_dry_run_detects_drag` from
   2.0 mm to 1.4 mm and predict the result before running it. (Arc length is
   1.5 mm.)
6. **Code: arc loss timing.** Run
   `openweld simulate programs/butt_joint_100mm.yaml --mode SIM_ARC --fault arc_lost@30`
   and find, in the event log (`--log`), when the fault fired and in which
   phase.
7. **Bench: the sense circuit (welder OFF, unplugged).** With K2 closed by
   `SENSE 1` and the torch in air, measure the voltage across the sense leads
   (expected near 7.6 V without a welder). Touch the tungsten to the work:
   `STATUS` should go from `touch=0` to `touch=1`.
8. **Bench: welder idle resistance (welder ON, trigger open, lift mode).**
   Measure the open-lead voltage with the welder connected. It must be
   ≥ 5.9 V (that is, Rw ≥ 2 kΩ). Record it in the physical results.
9. **Bench: Hall zero.** With no current, read `STATUS i=`. It should be
   close to 0 after the boot-time zero offset (`electrical/README.md` §7;
   the overall accuracy is ±2–3 A). Record the value.

## Tests with expected results

**Simulated / host:**

| Command | Expected |
|---|---|
| `.venv/bin/python electrical/design_calcs.py` | includes `Current per LSB 0.134 A/LSB`, `Zero-current ADC code 1861.364`, `Minimum welder idle resistance Rw (worst case) 409.169 ohm` |
| `.venv/bin/python -m pytest tests/test_supervisor_client.py` | `30 passed` (15 against the real C++ core via `wis_host_sim`) |
| `make -C firmware/weld_supervisor test` | `55 tests, 4070378 checks, 0 failed checks, 0 failed tests` |
| `.venv/bin/python -m pytest tests/test_process_sequencer.py -k "drag or fault_injection"` | `8 passed, 13 deselected` (at the time of writing) |
| `.venv/bin/openweld simulate programs/butt_joint_100mm.yaml --dz 0.8 --tilt 0.5` | `success=True`, `h_start_mm=1.167, h_end_mm=0.344` |

**Physical** (commissioning; `electrical/README.md` §13 has the full
procedure):

| Check | Expectation |
|---|---|
| Open sense leads, no welder | ≈ 7.6 V; `touch=0` after 30 ms |
| Open sense leads, welder ON (trigger open) | ≥ 5.9 V, else the welder is incompatible |
| Tungsten touches the work | `touch=1` within a few ms; `EV TOUCH 1` |
| Unplug one sense lead | `touch=1` at once (fail-safe), and a search refuses with `SENSE_PLAUSIBILITY` |
| Hall, no current | `i=` near 0 after the boot-time zeroing (overall accuracy ±2–3 A); record it |
| Hall, known current (clamp meter, by the qualified operator during live trials) | matches within the sensor's ±2–3 A accuracy |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| `SENSE_PLAUSIBILITY` before every search | open sense lead, dead DC/DC, wrong polarity, welder Rw too low | voltage across the open leads | fix the wiring; S+ to WORK; check the welder (≥ 2 kΩ) |
| Touch reported early (above the plate) | spatter or dirt bridging, moisture, the cup touching first | look at the tungsten and cup; repeat the touch | clean; check stick-out; check the cup clearance |
| Touch reported late / `NO_CONTACT` | oxide or scale on the plate (contact > 43 Ω), wrong program height | resistance tungsten-to-plate on contact | clean the contact spot; check the job and calibration |
| `I_SENSOR` refusals | Hall transducer unpowered or disconnected | `DIAG iok=`; supply ≈ 5 V | fix the 5 V supply or the cable |
| Current reads 2–5 A with no arc | Hall offset drift | `STATUS i=` at idle | re-zero at boot (reboot the WIS with the relays off) |
| Current negative | clamp on backwards | sign of `i=` | turn the clamp, or accept (the sign is ignored for thresholds) |
| `ARC_LOST` mid-seam in a live weld | arc too long (plate falling away), gas problem, tungsten contamination | touch heights; voltage trend; tungsten | recalibrate; fix the gas; regrind |
| `DRAG` in the dry run | bump, distortion or a tack in the path | look at the seam; height at the fault position | fix the part or fixture; reduce clamp distortion |
