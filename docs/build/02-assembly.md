# 02 — Assembly

From a box of parts to a mechanically and electrically complete cell, ready for
[03-commissioning.md](03-commissioning.md). Each stage ends with a **checkpoint**: a
measurement and the value to expect. Record it in
[../results/physical_results.md](../results/physical_results.md) where an ID is given, and
take the listed photos. Do not start the next stage until the checkpoint passes.

Part IDs (TH-, FX-, CL-) are from `cad/README.md` §3 and `cad/out/bom.csv`. Torques come
from `cad/README.md` §9. Electrical references (X1…X8, EL-C…) are in `electrical/README.md`
and `electrical/pinout.md`.

> **The welder stays unplugged from mains until stage 7**, and the key switch stays in **DRY**
> throughout this document. Nothing here strikes an arc.

## Stage 0 — Before you start

- Run `pytest` and `make -C firmware/weld_supervisor test` on your PC. Both must pass:
  Python 94 tests at the time of writing; firmware 55 tests, 4 070 378 checks, 0 failed.
- Run `.venv/bin/python cad/build_cad.py` and `pytest tests/test_cad.py`, which gives
  **17 passed**. If your torch is not a 15.9 mm barrel with a #6 cup, change
  `cad/params_input.json` first and rebuild (`cad/README.md` §11).
- Read [06-safety.md](06-safety.md).

## Stage 1 — PAROL6

1. Build the robot from the official building instructions (PAROL6 repo `Building
   instructions/`, release V1.1) and its BOM. OpenWeld changes nothing inside the arm.
2. **Print TH-01**, the official pneumatic gripper holder
   (`cad/out/stl/TH-01_official_holder_print.stl`, byte-identical to the PAROL6 file). Use
   **ASA** with 6 perimeters and 100 % infill, as `cad/README.md` §12 recommends, because it
   carries 382 g instead of 195 g. **Do not modify it**: the J5 homing surface and the J6
   homing pin hole are on this part.
3. Flash the control board firmware as published. `j5_homing_offset` in
   `PAROL6 control board main software/src/main.cpp` is **8900** steps (line 96, "for SSG48
   GRIPPER 8035"). The unmodified holder keeps that value; do not change it now.
4. Home the robot with the bare holder fitted (no torch yet), following the PAROL6 docs
   (*Mastering*).

**Checkpoint 1 (C1):** after homing, the J5 pin fits the witness marks. The robot reaches
standby, robot angles `[0, −105, 165, 0, −40, 180]` = model `[0, −15, −15, 0, −40, 0]`.
*Photos:* the robot at standby; the J5 witness marks.

## Stage 2 — Torch holder (on the bench, robot unpowered)

The stack, bottom to top along J6, is: TH-01 holder (with the coupler) → TH-02 adapter →
TH-03 G10 insulator → TH-04 bracket with clamp ring → torch. The shield TH-05 hangs on the
bracket.

1. Print TH-02 (`cad/out/stl/TH-02_corner_adapter.stl`) in ASA, top face down on the bed.
   Pass a Ø4.3 drill through the four Ø4.1 wall holes of TH-01.
2. Press the 4 M4 heat-set inserts (TH-F2) into TH-02's +X and −Y faces (230 °C for ASA),
   flush and square.
3. Fit the PAROL6 shaft coupler (TH-00) into TH-01's Ø32.2 recess, exactly as for the
   pneumatic gripper.
4. **Insulator, robot side.** The G10 plate TH-03 has two faces, marked HOLDER and BRACKET.
   Screw TH-02 to the **HOLDER face** with 4 × "A" screws M3×20 (TH-F3). They go *up* from
   TH-02's counterbores into blind M3 holes, 0.6 N·m. Their tips stop 2.8 mm below the G10's
   top face.
5. Slide TH-02 + TH-03 into TH-01's corner. The adapter touches both walls and the G10 rests
   on the wall tips. Fix with 4 × M4×10 (TH-F1) from outside the walls into the inserts,
   1.0 N·m.
6. Bolt the shield TH-05 (laser-cut and bent from `TH-05_shield_flat_pattern.dxf`) to the
   bracket's −X face with 2 × M3×6 (TH-F6), 0.8 N·m.
7. **Insulator, torch side.** Put the bracket TH-04 on the **BRACKET face** with 2 × "B"
   screws M4×12 + washers (TH-F4), going *down* through the slots into blind M4 holes.
   Bracket at the slot centre, 1.2 N·m.
   **Rule: no screw goes through the G10, and no metal path joins the A screws to the B
   screws.** No pencil marks on the G10 (graphite conducts).

**Checkpoint 2a (E1, part 1), insulation without the torch:** use a 500 V DC insulation
tester between the robot side (coupler or an M4 wall-screw head) and the bracket. Expect
> 100 MΩ (`cad/README.md` §9). The acceptance limit is **> 10 MΩ** (E1, electrical README
EL-C2). Investigate anything below 10 MΩ: soot, moisture, a screw too long.

8. Take the cup and gas lens off the torch (TH-06). Slide the barrel into the ring from the
   −X_F side until it **protrudes 29.0 mm beyond the ring's +X_F face**. That puts the
   barrel top at X_F = +40 and the tip at 128 mm from the J6 axis.
9. Refit the gas lens and the #6 cup. Fit a ground tungsten (30° included, small flat) and
   set the **4.0 mm stickout with TH-07**: the cup seats on the gauge's shoulder and the
   tungsten rests on its floor. Tighten the pinch screw TH-F5 to 2 N·m.

**Checkpoint 2b:**

| Check | Expected | Record |
|---|---|---|
| Insulation, coupler ↔ tungsten, 500 V | > 10 MΩ (expect > 100 MΩ) | E1 |
| Tool mass without cable (scale) | **382 ± 15 g** | notes |
| Barrel protrusion beyond the ring | 29.0 mm (calipers) | notes |
| Creepage by eye: no conductive bridge across the G10 edge | clean edge, ≥ 13 mm path by design | photo |
| Bracket stiffness (optional bench test): coupler on an 8 mm shaft in a vise, dial indicator at the tungsten, 300 g hung at the barrel top | < 0.05 mm and returns to zero (CAD: 0.0035 mm worst case) | notes |

*Photos:* the stack from both sides, the A and B screw positions, the stickout gauge in use.

## Stage 3 — Tool on the robot

1. Mount the holder on J6 like the pneumatic gripper. Use **blue threadlocker on the
   coupler's M4 set screws** (PAROL6 docs, *Couplers*). A slipping coupler is the first
   suspect when the TCP drifts. The holder fits only one way, with the torch along −X_F
   (pointing down at standby).
2. Hang the torch cable loosely for now. Stage 5 fits the balancer.
3. Home again at reduced speed. **Watch J5 homing:** it drives the forearm limit switch
   against TH-01's homing flat. Check that **no other part of the tool** (torch top, clamp
   ears, shield) reaches the forearm or the switch first (`cad/README.md` §12, open risk).
   Keep a hand on the E-stop.

**Checkpoint 3 (C1 repeated):** homing completes, the J5 pin fits the witness marks, and the
offset is unchanged at 8900. If it is off, master J5 (PAROL6 docs) and record the new value.
Then jog J5 and J6 slowly through their ranges and confirm there is no contact between the
tool and the forearm. *Photo:* the J5 homing contact with the torch fitted.

## Stage 4 — Fixture

1. Screw the copper bar FX-03 (3 × M5) and the side supports FX-04 (2 × M5 each) to the
   fixture base FX-01 from below. Press in the two end-stop pins FX-09.
2. Fit the datum frame FX-06 on its dowels (FX-F3: **round** at x_W = −125, **diamond** at
   +107), then 4 × M6×16 (FX-F2) at 8 N·m. Press the pivot pin FX-07 in (Ø6 m6 into H7, or
   with retaining compound). Its cone apex must sit at the pad-top height, 0.00 ± 0.05 mm.
3. Fix the riser legs FX-02 to the base (3 × M6 countersunk each) and fit the brass ground
   stud FX-10.

**Checkpoint 4:**

| Check | How | Expected |
|---|---|---|
| Datum side faces coplanar | dial indicator on a height gauge, run along a precision straight edge parallel to X_W at z_W = −1.5 across both pads | change ≤ **0.02 mm** |
| Datum top faces coplanar with each other | dial indicator across both pad tops | ≤ 0.02 mm |
| Pivot apex height vs pad tops | dial indicator | 0.00 ± 0.05 mm |
| Datum and pivot surfaces | bare metal, lightly oiled, no paint | clean |

*Photos:* the datum frame with the dial indicator; the copper bar groove.

## Stage 5 — Cell plate, robot, fixture, boom

1. Level the cell plate CL-01 on a rigid bench and bolt it down (4 × M8, counterbored).
   Connect the PE stud CL-07 to protective earth with green-yellow ≥ 6 mm².
2. Robot: 6 × M5×16 DIN 912 into the official `small_base` pattern (x ∈ {−40, 0, 40},
   y = ±52.5 mm about J1). The Ø10 reference hole marks the J1 axis.
3. Fixture: set it on the plate's Ø8 pins (FX-F4: **round** at B (340, −142.5), **diamond**
   at B (340, 122.5), lands facing ±X_B). Bolt it with 4 × M8×100 (FX-F5) through the
   access holes, 20 N·m.
4. Boom: foot CL-04 (4 × M6 + 1 × M8 into the profile core), post CL-02 (830 mm), arm CL-03
   (315 mm), corner bracket CL-05, eye bolt CL-06 at B (0.320, 0, …). Hang a **0.5–1.5 kg
   spring balancer** from the eye bolt (hook point B (0.320, 0.000, 0.811) m). Hang the torch
   cable from it with a loop.

**Checkpoint 5:**

| Check | How | Expected | Record |
|---|---|---|---|
| Coupon top height | height gauge from the cell plate on a test coupon | **120.0 ± 0.2 mm** | notes |
| Cable force at the torch | spring scale at the barrel top, cable hanging from the balancer | **≤ 3 N** (the design value used in `openweld plan`) | C7 |
| Boom clear of the robot | jog the arm to its reach limit toward the post | post at 0.60 m, tool reach ≤ 0.545 m: no contact | notes |
| Nothing can move between robot and fixture | push on the fixture and the robot base | no movement | notes |

*Photos:* the whole cell from the front and the side, matching `cad/out/svg/cell_front.svg`
and `cell_side.svg`.

## Stage 6 — Weld I/O Supervisor and safety chain (bench)

Build the WIS from `electrical/README.md` (circuits §4–§8, BOM §12) and the connector tables
in `electrical/pinout.md`. The schematics are in `electrical/schematics/`.

1. Build and flash: `make -C firmware/weld_supervisor test` must pass first. Then flash the
   `.ino` with the Arduino-pico core.
2. Mount everything on DIN rail in the IP54 enclosure: cell PSU 24 V ≥ 1.5 A (PELV, 0 V
   bonded to PE at the PSU only), safety relay, K1 and K2 force-guided relays on sockets with
   the 1N4007 + 18 V Zener suppressor across A1–A2, fuses F1–F7, the WIS board.
3. Keep the isolated touch-sense zone (X6, the DC/DC, the optocoupler) **≥ 6 mm** from
   everything else. X6 must be a terminal rated ≥ 300 V.
4. Run the bench tests in `electrical/README.md` §13 A–B. These are the **EL-C** tests: the
   electrical README's own C1–C33, renamed EL-C1… in the build docs.

**Checkpoint 6:** EL-C bench tests pass. `HELLO` answers
`OK HELLO openweld-wis … proto=1`. With the key in DRY, `TRIG 1` gives `ERR TRIG KEY_DRY`
(E6). *Photos:* the open enclosure with labelled wires; the isolated zone.

## Stage 7 — Wiring the cell and grounding

Wire exactly as `electrical/pinout.md` → *External wiring*. The points that matter most:

| Connection | Rule |
|---|---|
| **Work lead** (welder +) | to the **fixture ground stud FX-10 only**. Never to the robot base, the cell plate or the bench: if the torch insulation failed, welding current would return through the robot bearings, PE wires and USB shield (`electrical/README.md` §9) |
| Torch lead (welder −) | to the torch; DCEN |
| Touch sense X6 | **S+ → WORK lead lug**, **S− → TORCH lead lug**, 1.0 mm² H07V-K, labelled. The polarity matters: reversed, the welder's output rectifier conducts and the circuit reads TOUCH for ever (`electrical/README.md` §6) |
| Weld trigger | K1 13-14 + 23-24 in series → welder remote socket torch-switch pins (check its manual), 2 × 0.5 mm² shielded, ≥ 300 V |
| Hall sensor | clamped around the **work lead**; X7 shielded cable, shield at the WIS end only |
| E-stop | two separate channels to the safety relay; KS 23-24 in series with the PAROL6 E-STOP NC input |
| PAROL6 I/O | X5 PhotoMOS: TOUCH → IN1, ARC_OK → IN2; PAROL6 HV_SEL/GND_SEL fed from the cell 24 V |
| PE | cell plate, robot base, WIS enclosure, welder chassis (through its cord) to the PE bar; the welding circuit itself stays floating |

Then plug the welder into mains with its switch OFF, gas closed, key in DRY.

**Checkpoint 7:**

| Check | Expected | Record |
|---|---|---|
| Work clamp ↔ robot base, welder off | open circuit (> 1 MΩ) | EL-C3 |
| Tungsten ↔ robot flange, 500 V | > 10 MΩ | E1 |
| PE continuity: plate, robot base, enclosure | < 0.1 Ω to the PE bar | notes |
| E-stop pressed → `STATUS` shows `estop=0`, PAROL6 reports E-stop | both | E5 (full test in commissioning) |

*Photos:* the work lead on FX-10; the Hall sensor on the work lead; the X6 lugs.

## What's next

The cell is assembled. Continue with [03-commissioning.md](03-commissioning.md): software,
adapter checks, E-stop timing, welder idle impedance, pivot TCP, touch latency and the 3-2-1
work frame.

### Photo checklist (keep with the build record)

1. Robot at standby, J5 witness marks.
2. Torch holder stack, both sides; A/B screw positions; stickout gauge in use.
3. J5 homing with the torch fitted.
4. Datum frame coplanarity measurement; copper bar groove.
5. Whole cell: front, side, top.
6. WIS enclosure open; isolated zone.
7. Work lead on FX-10; Hall sensor; X6 lugs; E-stop and key switch.
