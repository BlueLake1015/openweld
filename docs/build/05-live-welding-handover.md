# 05 — Live-welding handover (for the qualified welding operator)

> **Who this is for.** A welding operator qualified for mechanized/automatic GTAW (for example to
> ISO 14732), working under the site's hot-work rules. Builders and learners who are not qualified welding
> operators stop at 04-validation.md.
>
> **Status.** No live weld has been made with an OpenWeld cell yet. The weld procedure below (OW-WPS-001) is
> a **starting point** derived from published guidance and simple models; it is **not a qualified
> procedure**. Qualifying it is your job, with the trial plan in §5.

## 1. What the cell is — and is not

| The cell is | The cell is not |
|---|---|
| A PAROL6 desktop arm (3D-printed PETG, 0.5–1 kg payload, 0.1 mm repeatability, open-loop steppers, **no brakes**) carrying a straight machine TIG torch, side-mounted | An industrial welding robot. No safety-rated motion stop, no collision detection, no seam tracking during the weld |
| A lift-arc DC TIG process: the robot touches the tungsten on the work, the welder trigger closes, the robot lifts to 1.5 mm and travels | HF start (prohibited: it destroys the cell's electronics), MIG, pulsed or filler-wire welding |
| A Weld I/O Supervisor (WIS) that owns the trigger, cuts it on E-stop/door/key/heartbeat loss in hardware or firmware, and faults on no-arc (3.0 s) and arc-lost (> 200 ms below 10 A) | A welder controller: **current, pre-flow, post-flow and downslope are set on the welder panel**, not by the software |
| One validated task: OW-JOB-001, a 94 mm autogenous square-butt weld on 2 × 1.0 mm AISI 304 coupons in the OpenWeld fixture | A general-purpose cell. Other parts need their own job file, calibration and dry-run validation |
| Monitored by arc current (Hall transducer); arc voltage is an optional channel | Protected against a stuck or dipped tungsten: current keeps flowing through a short, so the WIS cannot see it — **you** watch for it |

## 2. Prerequisites — do not start without all of them

| # | Prerequisite | Where to check |
|---|---|---|
| 1 | Go/no-go table of 04-validation.md §6 fully ticked and **signed** (E, C, D, F groups) | physical_results.md sign-off line |
| 2 | Calibration file dated after the last mechanical change; C6 4th point ≤ 0.10 mm | `calibration/cell_calibration.json` (`date`, `residuals`) |
| 3 | Risk assessment (06-safety.md) reviewed for this installation | signed copy |
| 4 | You have the key of the DRY/LIVE switch; nobody else does during your session | — |
| 5 | Hot-work permit (if your site requires one), fire watch arranged | site rules |

## 3. Cell, PPE and gas checks — before every session

| ✓ | Check |
|---|---|
| ☐ | Welding screens/curtains closed around the cell; nobody can look into the arc unprotected |
| ☐ | Fume extraction running, capture hood near the arc but **not** disturbing the gas shield (stainless: Cr(VI), Ni, Mn; TIG also produces ozone). Check the shield with a short test bead if you moved the hood |
| ☐ | Fire extinguisher (CO₂ or powder) within reach; no flammables in the cell (the robot itself is PETG plastic: keep paper, rags and spray cans away) |
| ☐ | PPE: auto-darkening helmet with the shade the filter standard recommends for GTAW at the set current, flame-resistant clothing, TIG gloves, safety glasses under the helmet |
| ☐ | Argon cylinder chained upright, regulator/flowmeter at **8 l/min**, leak check with leak-detection fluid on every joint after any change |
| ☐ | Work lead clamped to the fixture ground stud — **never** to the robot or the cell base plate (stray welding current); torch insulation E1 not degraded (visual: clean G10 insulator, no spatter bridge) |
| ☐ | E-stop tested at the start of the session (press → WIS `estop=0`, red lamp; release + RESET) |
| ☐ | Tungsten: EWLa-2 1.6 mm, 30° included grind, 0.2 mm flat, **4.0 mm stickout set with the gauge**, #6 gas-lens cup clean |
| ☐ | Coupons degreased (acetone), clamped with the centring blade, zero gap, blade removed |

## 4. Welder settings

| Setting | Value | Why |
|---|---|---|
| Process | TIG **lift-arc**, DC, **DCEN** (electrode negative) | lift-arc is the only start method this cell is designed for |
| HF | **OFF** (and labelled) | HF bursts destroy the WIS, the stepper drivers and the PC USB |
| Trigger mode | **2T** (closed = weld, open = stop), remote trigger socket wired to K1 | 4T (press-release-press) does not match the WIS logic |
| Current | set on the panel to the WPS `current_a` (start: **45 A**) | the software does not set the current; it records the job's value and checks the measured current |
| Upslope | 0 (or the minimum) | the robot waits `start_dwell_s` = 0.8 s after arc-OK before travelling |
| Downslope | **0** | the trigger is only a request: with downslope > 0 the arc continues after an E-stop for the downslope time (electrical/README.md §4). Crater fill is done by the robot (`crater_dwell_s` = 0.6 s) |
| Pre-flow | ≤ 0.5 s (welder) | the sequencer waits `preflow_s` = 0.5 s with the tungsten on the work after closing the trigger, then lifts |
| Post-flow | **≥ 6 s** (WPS `postflow_s`) | the robot holds still for `postflow_hold_s` = 3 s, then retracts while gas still flows |

Supervision thresholds live in the **WIS firmware**, not in the job file: arc present ≥ 10.0 A
(`CFG arc_on_da 100`), no-arc timeout 3000 ms, arc-lost after > 200 ms below threshold (PROTOCOL.md §9;
settings revert to these defaults at power-up). The job's `arc_on_threshold_a`, `arc_start_timeout_s` and
`arc_lost_timeout_s` fields are **not** sent to the WIS; keep them equal to the firmware defaults. The WPS
check (`openweld plan`) refuses a threshold ≥ half the weld current, so currents below 20 A need the
firmware threshold changed first.

## 5. Procedure-qualification trials

Start at OW-WPS-001 (45 A, 3 mm/s, 1.5 mm arc, 10° push, argon 8 l/min) and bracket it on **scrap
coupons** of the production material and thickness. The table gives the heat input from the WPS model
(`openweld/process/wps.py`: Q = 0.6 · U · I / v, U ≈ 8.0 + 1.6 L + 0.01 I) and the Rosenthal thin-plate
fusion width for AISI 304 (`openweld/sim/thermal.py`). The Rosenthal width ignores the copper backing bar
and latent heat, so it is an **upper estimate** — use it only to rank the trials, never to predict the bead.

| Trial | Current (A) | Travel (mm/s) | Arc voltage est. (V) | Heat input est. (J/mm) | Rosenthal width, upper est. (mm) |
|---|---|---|---|---|---|
| T35-2.5 | 35 | 2.5 | 10.75 | 90.3 | 7.0 |
| T35-3 | 35 | 3.0 | 10.75 | 75.2 | 5.8 |
| T35-4 | 35 | 4.0 | 10.75 | 56.4 | 4.4 |
| T45-2.5 | 45 | 2.5 | 10.85 | 117.2 | 9.4 |
| **T45-3 (OW-WPS-001)** | **45** | **3.0** | **10.85** | **97.6** | **7.9** |
| T45-4 | 45 | 4.0 | 10.85 | 73.2 | 6.0 |
| T55-2.5 | 55 | 2.5 | 10.95 | 144.5 | 11.2 |
| T55-3 | 55 | 3.0 | 10.95 | 120.5 | 9.6 |
| T55-4 | 55 | 4.0 | 10.95 | 90.3 | 7.5 |

All nine pass `WeldProcedure.check()` (heat-input band for 1 mm: 30–200 J/mm).

**Order.** T45-3 first. If it burns through, go to lower heat input (T45-4, T35-3); if the root is not
fully fused, go up (T45-2.5, T55-3). Weld at least two coupon pairs at the setting you intend to qualify.

**How to change the WPS.** Do not edit the validated job in place. Make one job file per trial **in the
`programs/` folder** (so `calibration_file: ../calibration/cell_calibration.json` still resolves), change
only `current_a` and `travel_speed_mm_s` (and set the same current on the welder panel), then plan it:

```bash
sed -e 's/  current_a: 45.0/  current_a: 55.0/' \
    -e 's/  travel_speed_mm_s: 3.0/  travel_speed_mm_s: 4.0/' \
    -e 's/^job: OW-JOB-001/job: OW-JOB-001-T55-4/' \
    programs/butt_joint_100mm.yaml > programs/trial_T55-4.yaml
openweld plan programs/trial_T55-4.yaml          # must print PLAN OK; read the WPS warnings
```

Any change other than current and travel speed (arc length, push angle, stickout, cup, gas, material,
thickness, joint) is a new procedure: dry-run it first (04-validation.md D1 at least once, D4 if the arc
length changes).

**What to record per coupon** (W table of physical_results.md, plus a folder per coupon with photos):

| Field | How |
|---|---|
| Coupon ID, material heat/lot, thickness | marking + certificate |
| WPS (A, mm/s, arc mm), job file name | job file |
| Run log | `--log runs/W/<coupon>.json`: `success`, `fault`, `arc_time_s`, `mean_current_a` (WIS-measured, ±2–3 A accuracy), events |
| Arc start OK | arc-OK within the 3 s window on the first attempt, no stubbing |
| Bead width, face and root | calliper at 3 positions |
| Full penetration | root side fused along the whole length (start and stop 3 mm inside the coupon ends) |
| Visual level | imperfections assessed against ISO 5817 (target level agreed beforehand, e.g. C) |
| Heat tint, face and root | photo; note that without back purging the root will oxidise — decide if back purge is needed for the application |
| Distortion | straightedge + feeler after unclamping |
| Tungsten condition after the weld | contamination → regrind, re-gauge, and re-check the TCP (C4/C6 if the stickout changed) |

## 6. Coupon evaluation

* **Visual** to ISO 5817 quality levels (B/C/D): undercut, burn-through, lack of fusion at the root, crater
  cracks, porosity, misalignment of the bead with the joint (an offset bead on a butt joint fuses one edge
  only — compare with D5).
* **Root penetration:** full along the welded length for a full-penetration square butt.
* **Destructive tests** on the coupons you intend to qualify: transverse bend tests (face and root;
  ISO 5173) and a macro section etched across the weld (ISO 17639), checking fusion through the full
  thickness and the fusion-zone shape.
* **Procedure qualification:** the WPQR route is ISO 15614-1 (arc welding of steels and nickel alloys);
  the operator qualification is ISO 14732. Check that the editions and the thickness ranges you use cover
  1.0 mm sheet, and follow your quality system for which tests are mandatory.

## 7. Running a live weld

```bash
openweld plan programs/trial_T45-3.yaml
# turn the key to LIVE (the WIS disarms on any key change; the program arms it again)
openweld run programs/trial_T45-3.yaml --mode LIVE --qualified-operator "A. Operator" --log runs/W/C001.json
```

`openweld run --mode LIVE` refuses to start without a calibration file, without
`--qualified-operator`, or if the key is in DRY; it then asks you to confirm PPE, screens, extraction and
fire watch and to **type the job name** (e.g. `OW-JOB-001-T45-3`). Afterwards turn the key back to DRY and
remove it.

### First-arc checklist (the very first live run of this cell)

| ✓ | Step |
|---|---|
| ☐ | Scrap coupons, not production material |
| ☐ | A second person present, outside the cell, with the E-stop within reach |
| ☐ | Last DRY_RUN of the same job file passed today (fresh h_start/h_end, no DRAG) |
| ☐ | Welder: lift-arc, 2T, DCEN, HF off, downslope 0, post-flow ≥ 6 s, current set |
| ☐ | Gas open, 8 l/min. Purge the torch line with the welder's gas-test/purge function if it has one (the trigger cannot be closed by hand: the key and the WIS own it); otherwise the first arc gets only the welder's pre-flow, which is acceptable on scrap |
| ☐ | Helmet down before you type the job name |
| ☐ | Watch the touch at the seam end, the touch at the start, the lift and the first 10 mm of travel |

### Stop criteria — press the E-stop (or let the WIS fault) when

| Observation | Action |
|---|---|
| The arc does not start | the WIS faults `NO_ARC` after 3.0 s by itself; check gas, lift-arc mode, tungsten |
| The tungsten touches the puddle, sticks or the arc turns into a short (no arc light, current still flowing) | **E-stop at once.** Current-based supervision cannot see a short. Regrind the tungsten, re-gauge, check C6 and D4 |
| Arc wanders, blows or the bead leaves the joint | E-stop; check D5 alignment, magnetic arc blow (work-lead position), gas shield |
| Burn-through | E-stop; lower heat input (§5) |
| Smoke, flame, smell of hot plastic | E-stop; fire procedure; check the heat shield and wrist (C10) |
| Any unexpected robot motion, noise, step loss or a collision | E-stop; re-home; D6 datum re-touch before welding again |
| Any fault code you do not understand | stop; read the run log `events` and electrical/README.md §14 before RESET |

After an E-stop during an arc: the safety relay has opened K1 in hardware (design budget ≤ 50 ms with
downslope 0); the robot holds position with the tungsten 1.5 mm above the hot puddle. Let the post-flow run,
then move the robot away by jogging.

## 8. After the session

1. Key to DRY and remove it; close the gas cylinder; let coupons cool (handle with tongs; 304 holds heat).
2. Fill in the W table of physical_results.md for every coupon, including failures.
3. Inspect the tungsten, cup, G10 insulator (spatter bridges defeat the touch-sense and the torch
   insulation — repeat E1 if in doubt) and the wrist plastic.
4. When a setting is qualified, put its values into `programs/butt_joint_100mm.yaml` (and the WPS
   `name`/`notes`), keep the WPQR reference with the record, and re-run one DRY cycle to confirm the job
   still plans and runs.
