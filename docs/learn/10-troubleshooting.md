# 10 — Troubleshooting

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

One place to look things up by symptom, across the whole cell. Each entry gives
**symptom → likely causes → checks (with commands or measurements) → fixes → where it is
explained**. Start with the fault code if you have one (§1), then the area (§2–§6).

General method, in this order:

1. **Read the event log.** `openweld run … --log run.json` and `openweld simulate … --log`
   record every phase and the fault with its detail. The phase tells you *where*; the code
   tells you *what*.
2. **Reproduce it in the simulator** if you can: `openweld simulate … --fault KIND@T` with
   `estop`, `door`, `arc_lost`, `key_dry`, `key_live`, `no_arc`.
3. **Change one thing at a time**, and re-run the check that failed.
4. **Never bypass an interlock** to find a fault. Fix the cause. The key stays in DRY until
   the go/no-go (../build/04-validation.md).

## 1. Fault codes

### Sequencer (`openweld/sequencer.py`)

| Code | Means | Likely causes | Checks | Fix | See |
|---|---|---|---|---|---|
| `PREFLIGHT` | refused before anything moved | key LIVE for a dry run or DRY for a live run; no `operator_ack` for LIVE; a latched supervisor fault; a WPS ERROR | the `preflight` events in the log | turn the key; `RESET` the WIS; fix the WPS (`WeldProcedure.check()`) | [08-software.md](08-software.md) |
| `ARM_REFUSED` | the WIS would not arm | E-stop chain open, door open, latched fault | `STATUS` | reset the safety relay; `RESET` | [03-electronics.md](03-electronics.md) §2 |
| `SENSE_REFUSED` | K2 refused | trigger on or off for less than 50 ms; arc current ≥ 2 A; fault | `STATUS`, `DIAG` | wait for the break-before-make gap; check the Hall zero | 03 §4 |
| `SENSE_PLAUSIBILITY` | TOUCH still reported 0.5 s after the sense relay closed | open sense lead, dead DC/DC or blown PTC, reversed polarity, welder idle resistance too low, tungsten already touching (spatter, soot) | V(S+,S−) in air: ≈ 7.6 V without the welder, ≥ 5.9 V with it | reconnect S+ → WORK, S− → TORCH; replace the PTC or DC/DC; clean the cup and G10 | 03 §4, 07 |
| `NO_CONTACT` | search travelled its full distance without touching | calibration far off; wrong job or coupons missing; sense circuit dead in "no touch" | where did the search end? `openweld plan` with the current calibration | re-run `calibrate work`; load coupons; check the LED goes dark when you short the leads | [06-calibration.md](06-calibration.md) |
| `LIFT_CHECK` | still touching after the dry-run lift | tungsten stuck or bent; sense lead shorted to the work | look at the tungsten; V(S+,S−) | regrind or replace the tungsten; fix the insulation | 07 |
| `TRIGGER_REFUSED` | the WIS refused `TRIG 1` | key DRY (`KEY_DRY`), not armed, sense gap < 50 ms, gas or I_SENSOR, relay feedback | the reply reason (`ERR TRIG <why>`) | fix the cause named | 03 §2 |
| `NO_ARC` | no arc current within the start timeout | lift-arc not selected on the welder, gas off, contaminated tungsten, trigger wiring, Hall sensor not on the work lead | welder mode; `STATUS i=`; scope K1 | welder in lift-arc/2T; gas on; clean tungsten; Hall on the work lead | [01-welding-process.md](01-welding-process.md), 03 §5 |
| `ARC_LOST` | current below the threshold for more than `arc_lost_timeout_s` | arc too long (calibration or touch error), draughts, gas cover lost, work lead loose | arc length in the log; touch heights | re-touch; check `h_start`/`h_end`; shield from draughts; tighten the lead | 01, 06 |
| `DRAG` | the tungsten touched the work during dry-run travel | raised spot (distortion, tack), fixture tilt not captured by the end touches, arc length set too short | photograph the coupon; run the 0.5 mm clearance pass (D4) | flatten or clamp the coupons; touch more points; check the WPS arc length | ../build/04-validation.md §3 |
| `ESTOP` / `DOOR` | the safety chain opened | button pressed, door opened, broken wire in a channel | safety-relay LEDs | release, close, reset | 03 §2 |
| `KEY` | the key was turned during a run | — (by design, any key change disarms) | | restart the job | [../build/06-safety.md](../build/06-safety.md) |
| `INTERLOCK` | trigger and sense requested together, trigger seen in a dry run, or relay feedback ≠ command for ≥ 50 ms | host bug; K1/K2 41-42 feedback wiring; welded relay contact | `DIAG`; feedback inputs GP7/GP8 | fix the wiring; replace a welded relay (force-guided: its NC stays open) | 03 §2 |
| `MOTION_TIMEOUT` / `STOP_TIMEOUT` | a motion did not finish or stop in time | controller stalled, E-stop on the PAROL6 side, network | `parol6-server` log; robot status | restart the controller; check its E-stop input | [08-software.md](08-software.md) |
| `BACKEND` | an exception from a backend (robot or WIS) | unreachable target ("linear move not executable … IK failed / branch flip"), USB link lost, controller error | the exception text in the fault detail | re-plan (`openweld plan`); check USB and the WIS heartbeat (it opens K1 after 300 ms on its own); check the calibration | [04-kinematics.md](04-kinematics.md), 08 |

### Weld I/O Supervisor (`firmware/weld_supervisor`, `EV FAULT <code>`)

| Code | Means | Check |
|---|---|---|
| `ESTOP` | 24V_SAFE lost while armed, sensing or welding | the safety relay; F2/F3 |
| `HB_TIMEOUT` | no command for > 300 ms while active | the PC program hung or the USB was unplugged; the sequencer polls every 10 ms |
| `NO_ARC` / `ARC_LOST` | as above, judged by the firmware's own timers | `CFG arc_on_da`, `arc_start_ms`, `arc_lost_ms` (pushed by the sequencer at arm time) |
| `DOOR` / `GAS` / `KEY` | door opened, gas pressure lost (if `gas_required`), key turned with the trigger on | the X2 inputs |
| `INTERLOCK` | see above; also expected about 50 ms after boot on a bare Pico without relays | PROTOCOL.md bench mode |
| `ERR CFG BUSY` | `CFG` sent while armed | the sequencer disarms before configuring; send `DISARM` first |

## 2. Mechanics

| Symptom | Likely causes | Checks | Fixes | See |
|---|---|---|---|---|
| TCP drifts over hours; re-touches disagree | coupler set screws slipping on the 8 mm J6 shaft; printed holder creeping when warm; lost steps | datum re-touch (C11): > 0.10 mm change; paint mark across coupler and shaft | blue threadlocker; ASA holder at 100 % infill; re-torque after 10 h; re-home and recalibrate | [02-mechanical-design.md](02-mechanical-design.md) |
| J5 homing stops in the wrong place or hits the tool | another tool part reaches the switch first; holder modified | watch a slow homing; witness marks (C1) | use the unmodified TH-01; master J5 and record the new offset (default 8900) | ../build/02-assembly.md stage 3 |
| Lost steps (poses wrong after a run) | joint overloaded: heavier torch, stiff cable, collision, current reduced | `openweld plan` utilisation; cable force (C7 ≤ 3 N); motor temperature | lighter cable loop and balancer; lower speeds; never raise motor current to compensate | [05-motion-control.md](05-motion-control.md) |
| Wrist housing or J4/J5 motors hot | long duty cycle; torch spun so the wrist is over the plume; shield bent | case temperature after 30 min (C10 ≤ 70 °C); planner spin | rest periods; use the planned spin; re-bend TH-05 | 02 §3 |
| Coupon edges wavy, joint opens during the weld | clamps too far from the joint, too loose; bar not crowned | free strip width; screw torque 2–3 N·m | clamp 7–8 mm from the joint; re-crown the bars | 02 §5 |
| Datum pads disagree | not ground in one setup; burr; frame strained on its dowels | dial indicator ≤ 0.02 mm | regrind; deburr; check the dowel fits | 02 §6 |
| Cup hits the clamp bar or a datum pad | wrong stickout, different cup, torch not set to 29.0 mm protrusion | TH-07 gauge; calipers | reset the stickout and protrusion; rebuild the CAD for another cup | `cad/README.md` §5.6, §11 |

## 3. Electronics

| Symptom | Likely causes | Checks | Fixes | See |
|---|---|---|---|---|
| TOUCH all the time | reversed sense polarity (welder rectifier conducts); welder idle resistance < 409 Ω; open lead | V(S+,S−) in air, with the welder ON and the trigger open: ≥ 5.9 V | S+ → WORK, S− → TORCH; another welder or sensing scheme if Rw is too low | 03 §4 |
| TOUCH never | opto or TVS failed; K2 not closing (K1 not released) | short the leads by hand: `EV TOUCH 1`? K2 coil chain | replace the part; check K1 31-32 in K2's chain | 03 §2, §4 |
| Arc current reads a few amps with no arc | Hall offset; mismatched dividers | boot auto-zero (only within ±10 A); 0.1 % resistors | re-seat the sensor; replace the dividers | 03 §5 |
| E-stop → arc-off > 50 ms (E4) | welder downslope > 0; diode-only suppressor; slow safety relay | scope K1 and the Hall output | downslope 0; diode + 18 V Zener | 03 §2 |
| USB drops or resets while welding | earth loop; leads near the signal cables; HF start on | routing; welder start mode | lift-arc only; leads together, ≥ 20 cm from signals; ferrite on USB; shield at one end | 03 §6 |
| Insulation < 10 MΩ (E1) | graphite or soot on the G10, wrong screw length, through-hole | measure each screw set; inspect | clean with IPA; correct screws; no pencil marks | 02 §4 |
| PAROL6 inputs IN1/IN2 never change | HV_SEL/GND_SEL not fed; PhotoMOS not driven | 24 V across HV_SEL–GND_SEL; GP16/GP17 | feed the I/O rails from the cell 24 V | `electrical/pinout.md` X5 |

## 4. Software and kinematics

| Symptom | Likely causes | Checks | Fixes | See |
|---|---|---|---|---|
| `openweld plan`: seam NOT executable | fixture moved outside the reachable region; new torch geometry; calibration file wrong | `cad/cell_layout.json`; `tools/layout_study.py` | move the fixture to the layout study's choice; rebuild the CAD and re-run the study | [04-kinematics.md](04-kinematics.md), 05 |
| "branch flip" or IK failure on a straight move | the controller's warm-started IK jumped to another wrist configuration near a limit | the planner's `q_first`; joint margins | approach via planned joints (`move_joints`); choose another spin | 04 |
| Robot moves the "wrong way" on a TRF jog | the API flange frame has Y/Z flipped (KI-11); tool frame not set | C2/C3 orientation checks | `set_tool` through the adapter; `tcp_frame: api` after a pivot calibration | ../build/03-commissioning.md step 4 |
| Taught poses off by ~13.5 mm along J6 | mixing the API flange (37 mm from the wrist centre) with the model flange (50.5 mm) | which frame the TCP was entered in | always use the pivot-calibrated TCP (`tcp_frame: api`) | 04, 06 |
| Tests fail after editing code | changed a convention or a default | `.venv/bin/python -m pytest -x` | read the failing test's docstring: each states what it proves | 08 |
| `pip install -e .[dev]` then the thermal tests fail | old checkout without scipy in the extras | `python -c "import scipy"` | reinstall the extras | README |

## 5. Calibration

| Symptom | Likely causes | Checks | Fixes | See |
|---|---|---|---|---|
| Pivot calibration REJECT (RMS > 0.75 mm) | tip not seated in the dimple; orientations too similar (condition ≥ 50); coupler slipping | `min_tilt_deg`, residual per pose | reseat at low speed; use ±20° tilts in 4 directions plus a spin; fix the coupler | 06 §3 |
| Pivot RMS 0.3–0.75 mm ("ACCEPTABLE") | the arm's kinematic errors differ between orientations; this is normal for a printed arm | — | accept; the work frame is touched in the weld orientation, which cancels most of it | 06 §6 |
| Work frame shifted 0.4–0.7 mm sideways | electrode-flank offset not subtracted, or a different grind angle | log line `3-2-1 fit … flank_offsets_mm` (≈ 0.41 side, 0.70 end) | keep `flank_correction=True`; regrind to 30° or pass the angle | 06, 02 §6 |
| Work frame yaw wrong | side touches on one pad only; step touched at different depths | touch points used; top-plane fit | use both pads (187 mm baseline); keep the local-top depth rule | 06 §7 |
| Touch latency varies between runs | poll phase (10 ms window); too few repeats | repeat `calibrate latency` | default 8 repeats with randomised start; average several runs | 06 §4 |
| h_start/h_end spread > 0.10 mm over 10 dry cycles | backlash or coupler slip; dirty coupon surface; touch speed too high | repeat at 1 mm/s; clean | clean the coupons; keep the search speed ≤ 2 mm/s; check the coupler | ../build/04-validation.md §2 |

## 6. Process (live welding: qualified operator)

These apply only after the go/no-go and only with a qualified welding operator
(../build/05-live-welding-handover.md). The checks
below are the operator's judgement, guided by the logs.

| Symptom | Likely causes | Checks | Fixes | See |
|---|---|---|---|---|
| **Arc does not start** (`NO_ARC`) | welder not in lift-arc / 2T; gas off; trigger wiring; tungsten contaminated or not touching at the trigger | welder panel; `TRIG` reply; K1 contact; preflow phase in the log | correct the mode; open the gas; regrind the tungsten | 01 §2 |
| **Porosity** | gas flow too low or too high (turbulence), draughts, leak, wet or dirty coupons, post-flow too short | flowmeter 8 l/min; leak test; acetone wipe | 7–9 l/min with a gas lens; screens against draughts; clean coupons; post-flow ≥ 6 s | 01 |
| **Oxidation / heavy discolouration** of the bead or root | insufficient post-flow; travel too slow (heat input too high); no back purge | `postflow_hold_s`; heat input from `openweld plan` (≈ 98 J/mm) | longer post-flow hold; faster travel; consider a back-purge channel in the copper groove | 01 |
| **Lack of fusion / incomplete penetration** | current too low or travel too fast; arc off the joint line; arc too long | bead width vs the joint; D5 joint-line check; h_start/h_end | step through the qualification matrix (35/45/55 A × 2.5/3/4 mm/s); recalibrate | 01, 06 |
| **Burn-through** | heat input too high; gap in the joint; poor copper contact | feeler gauge (0.05 mm must not enter); clamp torque | faster travel or lower current; re-fit the coupons; clean the bar | 01, 02 §5 |
| **Arc wander** | magnetic arc blow (work lead position), contaminated or blunt tungsten, draughts | where the work lead connects; tungsten tip | work lead on FX-10 close to the joint; regrind; shield | 01, 03 §6 |
| **Tungsten contamination** (balled, dirty tip) | dipping into the pool (arc length too short or `DRAG` missed), filler none but spatter from contamination | tip under a loupe; arc length in the log | regrind; check the 1.5 mm arc length; re-run the D4 clearance pass | 01, 07 |
| **Crater cracks** at the end | arc stopped abruptly with no crater fill | `crater_dwell_s`; welder downslope | lengthen the crater dwell (the robot holds still) rather than adding downslope, which delays the safety stop | 01 |

If the fix is not in this table, record the symptom, the log and photos, and add a row. That
is how this table grew.
