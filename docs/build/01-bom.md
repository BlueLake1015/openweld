# 01 — Bill of materials

Everything needed to build, commission and run the OpenWeld cell, grouped by subsystem.

> **Prices are ESTIMATES.** Ranges are in EUR (2026), for single quantities. They were *not*
> checked against shops and vary a lot by country and supplier. A blank price means "not
> estimated". Part names are **generic specifications**. Where a name is given, it is an
> example of a *class* of part to help you search. It is not a verified part number. Check
> every datasheet against the spec column.

The sources for each section:

| Section | Source in this repo |
|---|---|
| A robot | the official PAROL6 BOM (`Source-Robotics/PAROL6-Desktop-robot-arm` @ `bfa5555`, `BOM/README.md`) |
| C cell mechanics | `cad/out/bom.csv` and `cad/README.md` §3, §8 |
| D electrical | `electrical/README.md` §12 |
| B, E, F, G | the process (`openweld/process/wps.py`), safety ([06-safety.md](06-safety.md)) and commissioning ([03-commissioning.md](03-commissioning.md)) requirements |

## What is designed here vs bought

| Designed in this repository (make it) | Bought (specify it) |
|---|---|
| Torch holder: TH-02 adapter, TH-03 insulator, TH-04 bracket, TH-05 shield, TH-07 stickout gauge | PAROL6 kit or parts (its STL parts are printed, TH-01 included) |
| Fixture FX-01…FX-08 (base, legs, copper bar, supports, clamp bars, datum frame, pivot pin, centring blade) | DC TIG inverter, machine torch, gas, tungsten, consumables |
| Cell plate CL-01, boom foot CL-04 | aluminium profiles, balancer, fasteners, dowels |
| Weld I/O Supervisor board (built from generic components) and its firmware | safety relay, E-stop, key switch, force-guided relays, Hall sensor, PSU |
| All software: `openweld`, calibration, sequencer, simulator | PAROL6 Python API (installed from its repo, GPL-3.0) |

## A — Robot: PAROL6

Build it from the official BOM and building instructions, or buy a kit or a built robot from
Source Robotics. OpenWeld changes nothing on the robot: the torch holder replaces the
gripper.

| Group (official BOM section) | Content | Qty | Est. € |
|---|---|---|---|
| Printed parts | `STL/` folder, settings in `Print table/` | 1 set | |
| Screws and nuts | 15 lines (M2–M5, DIN 912 and others) | 1 set | |
| Gearboxes | NEMA 17 planetary EG series: 20:1 ×2 (J2, J3), 10:1 ×1 (J6) | 3 | |
| Motors | NEMA 17: 16 N·cm (42×42×20) ×1, 45 N·cm (42×42×40) ×3, 65 N·cm (42×42×60) ×2 | 6 | |
| Belts, pulleys | HTD3 6 mm belts (4 lines), pulleys (2 lines) | 1 set | |
| Shaft couplers | 8 mm bore, M4 set screws (one of them carries the tool: TH-00) | per BOM | |
| Bearings | 5 lines (including AXK3552) | 1 set | |
| Electronics | PAROL6 control board (STM32F446 + 6 × TMC5160), 24 V 5 A PSU, limit switches ×3, inductive sensors ×3, E-stop (NC), fan, connectors, USB cable, ST-Link adapter | 1 set | |
| **Not needed for OpenWeld** | the pneumatic gripper (MHZ2-16D), 5/2 valve, pneumatic tubes and fittings, the vacuum gripper | — | — |
| **Kit or built robot** | source-robotics.com | 1 | not estimated here; check the shop |

**Print TH-01** (the official pneumatic gripper holder, unmodified) in **ASA** rather than
PETG. It carries 382 g instead of the 195 g gripper and sits closer to heat
(`cad/README.md` §12).

## B — Welding equipment

| # | Item | Requirement (spec) | Qty | Est. € |
|---|---|---|---|---|
| B1 | **DC TIG inverter** | DC output (DCEN), **lift-arc start (HF must be OFF or absent: HF is prohibited in this cell)**, **remote trigger input that accepts a dry contact** (torch-switch / foot-pedal socket; 2T mode), **internal gas solenoid** switched by the trigger, stable arc at **20–60 A** (the WPS uses 45 A), adjustable **post-flow ≥ 6 s**, downslope settable to 0, idle output resistance across the sense leads **≥ 2 kΩ** when ON with the trigger open (commissioning test E2; minimum 409 Ω worst case per `electrical/design_calcs.py`). 230 V single-phase class. Read the remote-socket pin-out in its manual before buying. | 1 | 300–900 |
| B2 | **Machine TIG torch** | straight, air-cooled, **125–150 A**, cylindrical **5/8" (15.9 mm) barrel** (the TH-04 clamp bore is Ø16.0 for this; another diameter means a CAD rebuild, `cad/README.md` §11), flexible cable 4 m class, connector matching B1 | 1 | 80–250 |
| B3 | Gas-lens kit | #6 (9.5 mm ID, ~19 mm OD) alumina cup + gas-lens collet body for 1.6 mm tungsten | 2 | 20–50 |
| B4 | Tungsten electrodes | **EWLa-2 (2 % lanthanated), Ø1.6 mm** (OW-WPS-001); grind 30° included, small flat | 10 | 20–40 |
| B5 | Tungsten grinder | dedicated diamond-wheel grinder or a dedicated bench wheel (never shared with steel work) | 1 | 40–300 |
| B6 | Shielding gas | **argon 99.996 % (ISO 14175 I1)**, cylinder (rental or purchase, local supplier) | 1 | 100–300 |
| B7 | Regulator + flowmeter | 0–15 l/min flowmeter (the WPS uses 8 l/min), hose to B1 | 1 | 40–120 |
| B8 | Work lead + clamp/lug | per B1 rating (25–35 mm² for 160–200 A); M8 lug for FX-10 | 1 | 20–60 |
| B9 | Spring balancer | 0.5–1.5 kg range, for the torch cable on CL-06 | 1 | 20–60 |
| | **Subtotal B** | | | **≈ 640–2 080** |

## C — Cell mechanics (from `cad/out/bom.csv`)

Material and process exactly as in the CAD. "Make" parts have STEP files in `cad/out/step/`
and DXFs for flat parts in `cad/out/dxf/`. Prices for machined parts depend heavily on
whether you machine them yourself or use a job shop.

### C1 — Torch holder (frame F, on the robot)

| ID | Part | Material | Process | Qty | Est. € |
|---|---|---|---|---|---|
| TH-00 | Shaft coupler (from the PAROL6 BOM, already on the robot) | steel | — | (1) | — |
| TH-01 | Pneumatic gripper holder, official PAROL6, unmodified (`cad/out/stl/TH-01_official_holder_print.stl`) | **ASA** (or PETG) | printed | 1 | 1–3 |
| TH-02 | Corner adapter (`cad/out/stl/TH-02_corner_adapter.stl`) | ASA | printed, 6 perimeters, 50 % gyroid | 1 | 1–3 |
| TH-03 | Insulator plate 58 × 53 × 6 mm (`TH-03_insulator.dxf`) | G10/FR4 | CNC/waterjet, blind drill + tap from opposite faces | 1 | 10–40 |
| TH-04 | Torch bracket with split clamp ring, bore Ø16.0 +0.03/0 | 6061-T6 | machined | 1 | 30–120 |
| TH-05 | Heat/UV shield 1.0 mm (`TH-05_shield_flat_pattern.dxf`) | Al 1050-H14 | laser-cut, one bend | 1 | 5–25 |
| TH-07 | Tungsten stickout gauge, 4.0 mm (`cad/out/stl/TH-07_tungsten_stickout_gauge.stl`) | 6061 or printed | machined or printed | 1 | 1–40 |
| TH-F1 | M4×10 DIN 912 (holder walls → adapter inserts) | steel 8.8 | bought | 4 | |
| TH-F2 | M4 heat-set inserts, OD 5.6 × 8.1 | brass | bought | 4 | |
| TH-F3 | "A" screws M3×20 DIN 912 (adapter → G10, from below) | steel 8.8 | bought | 4 | |
| TH-F4 | "B" screws M4×12 DIN 912 + DIN 125 washers (bracket → G10, from above) | steel 8.8 | bought | 2 | |
| TH-F5 | Pinch screw M4×12 DIN 912 | steel 8.8 | bought | 1 | |
| TH-F6 | Shield screws M3×6 DIN 912 | steel | bought | 2 | |
| | Screws C1 together | | | | 5–15 |

### C2 — Fixture (frame W)

| ID | Part | Material | Process | Qty | Est. € |
|---|---|---|---|---|---|
| FX-01 | Fixture base plate 290 × 155 × 12 mm (`FX-01_fixture_base.dxf`) | 6061-T6 | machined | 1 | 40–150 |
| FX-02 | Riser legs 25 × 155 × 94 mm (put the coupon top at z_B = 120) | 6061-T6 | machined | 2 | 40–150 |
| FX-03 | Copper backing bar 112 × 30 × 13 mm, groove 3 × 1 mm | Cu-ETP (C110) | machined | 1 | 30–100 |
| FX-04 | Side supports | 6061-T6 | machined | 2 | 30–100 |
| FX-05 | Clamp bars (crowned 0.1 mm, low lip) | steel C45/S355 | machined | 2 | 40–150 |
| FX-06 | **Datum frame**, both reference pads in one piece; tops and side faces ground in **one setup**, common-zone flatness 0.02 mm | C45 steel | machined + ground | 1 | 150–500 |
| FX-07 | TCP pivot pin Ø6 with 90° cone, hardened 58–62 HRC | 1.2210 silver steel | turned, hardened, ground | 1 | 20–80 |
| FX-08 | Centring blade 1.5 mm (setup only) | 1.2842 gauge plate | laser-cut + ground | 1 | 10–40 |
| FX-09 | End-stop pins 6×12 ISO 8734 | hardened steel | bought | 2 | |
| FX-10 | Ground stud M8 + 2 nuts (**the work lead connects here**) | brass | bought | 1 | |
| FX-11 | Coupons 100 × 50 × 1.0 mm (see F) | AISI 304 | bought, sheared, deburred | 2 per weld | see F |
| FX-F1 | Clamp screws M6×20 DIN 912 | steel | bought | 4 | |
| FX-F2 | Datum frame screws M6×16 DIN 912 | steel | bought | 4 | |
| FX-F3 | Datum dowels Ø6×12, 1 round + 1 diamond (holes H7, pins m6) | steel | bought | 2 | |
| FX-F4 | Fixture locating pins Ø8, 1 round + 1 diamond | steel | bought | 2 | |
| FX-F5 | Leg bolts M8×100 DIN 912 | steel | bought | 4 | |
| | Fasteners and pins C2 together | | | | 15–40 |

### C3 — Cell (frame B)

| ID | Part | Material | Process | Qty | Est. € |
|---|---|---|---|---|---|
| CL-01 | Cell base plate 860 × 400 × 15 mm (`CL-01_cell_base_plate.dxf`): robot holes 6 × M5 (official `small_base.STEP` pattern), fixture pins Ø8 H7, PE stud | 6061-T6 **cast tooling plate** | machined | 1 | 150–450 |
| CL-02 | Boom post, 30×30 slot-8 profile, 830 mm | aluminium | bought, cut | 1 | 15–35 |
| CL-03 | Boom arm, 30×30 slot-8 profile, 315 mm | aluminium | bought, cut | 1 | 8–20 |
| CL-04 | Boom post foot 90 × 90 × 10 mm | 6061-T6 | machined | 1 | 15–50 |
| CL-05 | 30-series corner bracket | aluminium | bought | 1–2 | 3–10 |
| CL-06 | Eye bolt M8 DIN 580 (balancer hook at B (0.320, 0, 0.811) m) | steel | bought | 1 | 3–8 |
| CL-07 | PE bonding stud M8 | brass | bought | 1 | 2–5 |
| — | Robot screws 6 × M5×16 DIN 912; plate hold-down 4 × M8 | steel | bought | | 3–8 |
| | **Subtotal C (C1 + C2 + C3)** | | | | **≈ 630–2 150** |

## D — Electrical: Weld I/O Supervisor and safety chain

Copied from `electrical/README.md` §12, which gives every specification, the calculations
behind them and the wiring. Grouped here.

| Group | Items (§12 line numbers) | Est. € |
|---|---|---|
| Controller and power | Raspberry Pi Pico RP2040 (1); cell 24 V PSU ≥ 1.5 A DIN, PELV (2); 24→5 V buck (3) | 33 |
| Safety | safety relay module, dual channel, monitored reset, ≥ 3 NO + 1 NC (4); E-stop 2 NC positive opening (5); reset button (6); key switch DRY/LIVE, key removable in DRY (7); door switch, option (8) | 150–250 |
| Relays and drivers | 2 force-guided relays K1/K2, 24 V, 2 NO + 2 NC, EN 61810-3 type A (9) + sockets (10); 8 logic-level N-MOSFETs (11); 9 optocouplers PC817 class (12); 2 PhotoMOS relays (13) | 85–120 |
| Touch sense | isolated DC/DC 24→12 V ≥ 1.5 kV (14); PTC 250 V (15); TVS SMBJ15CA class (16) | 8 |
| Sensing | Hall transducer ±200 A ratiometric (17); voltage transducer 0–100 V, option (18) | 25–140 |
| Indication and options | stack light G/A/B/R (19); gas pressure switch, option (20); fume-extractor run contact, option (21); welder mains contactor KM1, option (22) | 30–100 |
| Passives, board, enclosure | resistors, diodes, capacitors, fuses (23–26); perfboard or PCB (27); terminals, DIN rail, IP54 enclosure (28); wire (29) | 115–140 |
| | **Subtotal D** (sum of the lines incl. options; the electrical README gives ≈ 500–650 typical without options) | **≈ 450–800** |

Firmware: `firmware/weld_supervisor/` (Arduino-pico core). Before you build anything,
`make -C firmware/weld_supervisor test` must pass on your PC (55 tests, 4 070 378 checks).

## E — Safety and environment

Requirements come from [06-safety.md](06-safety.md). Stainless steel fumes contain
hexavalent chromium (Cr(VI)), so **fume extraction is not optional**.

| # | Item | Requirement | Qty | Est. € |
|---|---|---|---|---|
| E1 | Fume extractor | local exhaust at the arc (nozzle/hood near the fixture), filter class for welding fume (H13 HEPA class or better for stainless/Cr(VI)), or ducted to outside; run contact wired to the WIS FUME input | 1 | 300–1 500 |
| E2 | Welding screens / curtains | flame-retardant, UV-filtering welding curtains around the cell (EN ISO 25980 class) | 2–3 panels | 100–300 |
| E3 | Fire extinguisher | CO₂ or powder, near the cell; non-flammable floor/bench surface | 1 | 30–80 |
| E4 | Welding helmet | auto-darkening, shade adjustable (TIG at 45 A ≈ shade 9–10) | 1 per person | 60–250 |
| E5 | Gloves, sleeves, jacket | TIG gloves; flame-retardant clothing covering the skin (UV) | 1 set | 40–150 |
| E6 | Safety glasses with side shields | for grinding and observers outside the screens | 2+ | 10–30 |
| E7 | Cylinder restraint | chain or strap; cylinder upright, away from the arc | 1 | 10–40 |
| E8 | Door interlock (option) | see D line 8 | | |
| | **Subtotal E** | | | **≈ 550–2 350** |

## F — Consumables and test coupons

| # | Item | Spec | Qty | Est. € |
|---|---|---|---|---|
| F1 | Coupons FX-11 | AISI 304 (1.4301), 1.0 mm, 100 × 50 mm, sheared square, deburred; one edge straight for the butt | 40+ (20 welds) | 30–80 |
| F2 | Dry-run "coupons" | the same, or 1 mm mild steel; the dry run never melts them | 2 | in F1 |
| F3 | Cleaning | stainless wire brush (stainless only), acetone or IPA, lint-free cloths | 1 set | 10–20 |
| F4 | Threadlocker | medium strength ("blue"), for the coupler set screws | 1 | 5–10 |
| F5 | Spare cups, collets | #6 cups, 1.6 mm collets | 2 each | 10–25 |
| F6 | Macro-etch / bend-test supplies (operator's choice) | for coupon evaluation, [05-live-welding-handover.md](05-live-welding-handover.md) §6 | — | |
| | **Subtotal F** | | | **≈ 55–135** |

## G — Tools and measuring equipment

The commissioning and validation tests need these ([03-commissioning.md](03-commissioning.md),
[04-validation.md](04-validation.md)). Borrowing is fine.

| # | Item | Used for | Est. € |
|---|---|---|---|
| G1 | Insulation tester, 500 V DC | E1: tungsten ↔ flange > 10 MΩ (expect > 100 MΩ) | 80–400 |
| G2 | Multimeter | E2/E3 sense-lead voltage (≈ 7.6 V open, ≥ 5.9 V acceptance), continuity, PE | 40–150 |
| G3 | Oscilloscope (2 ch.) or logic analyser | E4: E-stop → K1 open ≤ 50 ms; relay timing | 300–600 (or a 20–60 € logic analyser for timing only) |
| G4 | Dial indicator + magnetic base/height gauge + precision straight edge | FX-06 coplanarity ≤ 0.02 mm; bracket stiffness bench test | 60–250 |
| G5 | Calipers 150 mm (0.01 mm) | parts, stickout, coupon height (120.0 ± 0.2 mm with a height gauge) | 20–100 |
| G6 | Feeler gauges 0.05–1 mm | zero-gap check (0.05 mm must not enter), joint-line check D5 | 10–20 |
| G7 | Spring scale 0–10 N | C7: cable force at the torch ≤ 3 N | 10–20 |
| G8 | Kitchen/postal scale 0.1 g | tool mass 382 ± 15 g | 10–30 |
| G9 | Torque screwdrivers (0.5–5 N·m) | holder screws 0.6–2 N·m, clamp screws 2–3 N·m | 30–100 |
| G10 | Contact thermometer or IR thermometer | C10: J4/J5 motor case after 30 min (≤ 70 °C) | 15–60 |
| G11 | 3-D printer (ASA capable) | TH-01, TH-02 and the PAROL6 parts | own / 300+ |
| G12 | Soldering station, crimp tools for ferrules | WIS build | 50–150 |
| | **Subtotal G** (without printer and scope) | | **≈ 325–1 280** |

## Rough total

| Section | Est. € |
|---|---|
| A PAROL6 | not estimated (kit or DIY; see source-robotics.com) |
| B Welding equipment | 640–2 080 |
| C Cell mechanics | 630–2 150 |
| D Electrical / WIS / safety chain | 450–800 |
| E Safety and environment | 550–2 350 |
| F Consumables | 55–135 |
| G Tools (without printer/scope) | 325–1 280 |
| **Total without the robot** | **≈ 2 650–8 800** |

The spread is wide on purpose. The largest swings are job-shop machining (FX-06 grinding, the
CL-01 plate), the welder, and the fume extractor. Do not economise on the fume extractor or on
the safety relay and force-guided relays: they are what makes the cell safe.
