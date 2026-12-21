# 06 — Safety: hazard analysis and safety architecture

> **The rule of this project: dry run first; live welding only by qualified operators after safety
> validation** (04-validation.md §6 signed).
>
> This is a learning and research cell. **No safety Performance Level (ISO 13849-1) or SIL is claimed,
> and no conformity with any standard listed in §4 is claimed.** The standards are references for the
> builder's own risk assessment, which must be redone for every installation (site, people, welder,
> enclosure). The table below is a qualitative starting point, not a substitute.

## 1. Risk estimation used here

| Severity S | Meaning | | Probability P (before measures) | Meaning |
|---|---|---|---|---|
| 1 | minor, first aid | | L | unlikely in the life of the cell |
| 2 | injury needing medical treatment, reversible | | M | could happen during normal use or a foreseeable mistake |
| 3 | serious, possibly irreversible injury; serious fire | | H | will happen without measures |
| 4 | fatal or long-term illness (e.g. carcinogen exposure) | | | |

Measures are grouped as **D** design (inherent safety), **G** guarding / safety function, **P** procedure /
information, **PPE**. Residual risk is what remains *with all measures applied*.

## 2. Hazard analysis

| # | Hazard | Cause | Consequence | S | P | Measures | Residual |
|---|---|---|---|---|---|---|---|
| 1 | Arc UV/IR radiation | open TIG arc; reflections from bright stainless and the copper bar | photokeratitis ("arc eye"), skin burns, retinal injury to bystanders | 3 | H | **D** no arc possible in DRY (key contact in K1's coil chain). **G** welding screens/curtains around the cell (e.g. to ISO 25980). **P** key custody: only the qualified operator holds the key during LIVE; helmet down before typing the job name. **PPE** helmet with the shade recommended for GTAW at the set current, covered skin | Low with screens closed |
| 2 | Welding fumes and gases | stainless: hexavalent chromium Cr(VI), nickel, manganese; ozone from UV with air; NO₂ | Cr(VI) is a carcinogen; respiratory irritation, sensitisation | 4 | M | **D** autogenous TIG at 35–55 A (no filler, low fume compared with MIG); degreased coupons, no coated parts. **G** local exhaust ventilation at the arc, positioned so the gas shield is not disturbed. **P** short sessions; exposure monitoring for regular use (US reference: OSHA 29 CFR 1910.1026, Cr(VI) PEL 5 µg/m³ 8-h TWA). **PPE** respirator if extraction is insufficient | Medium: measure before regular use |
| 3 | Electric shock, welding circuit | welder open-circuit voltage (design assumption ≤ 100 V DC); wet gloves; damaged torch or leads | shock, fall, fatal in the worst case | 4 | L | **D** buy a welder built to IEC 60974-1; lift-arc DC (no HF); torch insulated from the robot (G10, ≥ 10 mm creepage). **P** dry gloves and clothing, inspect leads every session. **PPE** TIG gloves | Low |
| 4 | Electric shock, mains | welder supply, 24 V PSUs, optional welder contactor KM1 | fatal | 4 | L | **D** IP-rated enclosures, PE bonding of cell frame, robot base, WIS enclosure and welder chassis (electrical/README.md §9). **P** mains wiring and inspection by a qualified electrician (IEC 60204-1 practice) | Low |
| 5 | Stray welding current | work lead clamped to the robot or the cell plate; failed torch insulation | 100+ A through robot bearings, PE conductors, the USB shield: burnt PE wires, fire, destroyed electronics (IEC 60974-9) | 3 | M | **D** work lead only to the fixture ground stud; G10 insulator in the torch holder; welding circuit floats (not bonded to PE). **P** insulation test E1 (> 10 MΩ at 500 V) at commissioning and after any torch work; visual check of the insulator for spatter bridges each session | Low |
| 6 | Touch-sense circuit meets welding voltage | relay or firmware failure closes K2 during an arc | damage to the sense circuit; welding potential near the Pico | 2 | L | **D** force-guided K1/K2 with cross-interlocked NC contacts (hardware), K2 breaks both leads, isolated DC/DC ≥ 1.5 kV and 5 kV opto, TVS + PTC (electrical/README.md §6); firmware INTERLOCK latch and \|I\| < 2 A check before `SENSE 1` | Low |
| 7 | Fire | hot coupons and spatter; tungsten-grinding sparks; the robot itself is PETG, plus cables and paper nearby | cell fire | 3 | M | **D** TIG produces little spatter; side-mounted torch keeps the wrist out of the plume (simulated: +0.0 K at the wrist vs +133 K for a coaxial torch); aluminium heat shield. **P** no flammables in the cell, extinguisher (CO₂/powder) within reach, fire watch during and after hot work per site rules (OSHA 1910.252 uses 30 min after welding where a fire watch is required) | Low |
| 8 | Burns, hot parts | weld zone, coupons, cup and tungsten after the arc | contact burns | 2 | H | **D** robot holds still for the post-flow hold, then retracts. **P** handle coupons with tongs, wait before touching the torch. **PPE** gloves | Low |
| 9 | Argon asphyxiation | leak or open valve in a small or low room (argon is heavier than air) | unconsciousness, fatal | 4 | L | **G** room ventilation. **P** leak check every connection after changes, close the cylinder after the session | Low |
| 10 | Gas cylinder | cylinder falls, valve shears | impact injury, projectile | 3 | L | **G** cylinder chained upright or on a cylinder trolley. **P** cap on during transport | Low |
| 11 | Robot motion: impact, pinch | automatic motion while someone is within reach; sharp, hot tungsten at the tool tip | cuts, eye injury from the tungsten, pinch between torch and fixture | 2 | M | **D** small arm (5.5 kg), low speeds near the work (approach 10–40 mm/s, touch search 2 mm/s, travel 3 mm/s, joint moves at 30 % of the API limits), planned joint configurations. **G** screens double as a barrier; E-stop at the operator position. **P** nobody inside the reach envelope during automatic runs (tool reach up to ≈ 0.55 m from the J1 axis, cad/params.json); jog with safety glasses | Medium: the motion stop is software-only (#13) |
| 12 | Unexpected start | a second program sends commands to the PAROL6 controller; a forgotten script | unexpected motion | 2 | M | **D** the PAROL6 API controller has no authentication and accepts commands from any sender on its UDP port (its README) → run `parol6-server` on localhost / an isolated network only. **P** one controlling program at a time; key in DRY and removed when not welding | Low–Medium |
| 13 | Robot does not stop when the PC fails | PC crash, `kill`, USB loss: PAROL6 keeps executing its last command (its E-stop is read by the PC software) | the arm finishes its last move | 2 | M | **G** the WIS cuts the arc ≤ 300 ms after the heartbeat stops (firmware + hardware watchdog); E-stop still stops the arm while the PC software runs. **P** validation test F6; last moves are short and slow near the work; operator outside the envelope | **Medium — open risk** (no hardware motion stop) |
| 14 | Arm falls when motor power is lost | PAROL6 has no brakes; PSU off, mains failure | the torch drops onto the fixture, a hot part or a hand | 2 | L | **D** the E-stop deliberately does **not** cut motor power (stop in software, holding torque kept). **P** park the robot before switching off; keep hands out from under the arm | Low |
| 15 | HF arc start | someone enables HF on the welder | kV RF bursts: destroyed WIS/stepper drivers/PC USB, erratic behaviour | 3 | L | **D** lift-arc welder; design assumes HF off. **P** HF switched off and labelled; checked in the go/no-go list | Low |
| 16 | EMI from the welding circuit | large current loops near signal cables | false inputs, Pico resets | 2 | M | **D** inputs are fail-safe (a lost signal reads "unsafe"), latching faults, RP2040 hardware watchdog with outputs held off by gate pull-downs, ratiometric Hall input; **P** route weld leads together, ≥ 20 cm from signal cables, ferrite on USB (electrical/README.md §9) | Low |
| 17 | PETG wrist softening | arc radiation/plume heats the wrist; J4/J5 motors already 72–73 °C after 2 h (PAROL docs) | lost geometry, the torch drifts | 2 | M | **D** side-mount torch, heat shield; **P** 30-min thermal check C10 (motor cases ≤ 70 °C), datum re-touch C11/D6 | Low |
| 18 | Tungsten-grinding dust and noise | grinding electrodes | inhalation, hearing | 2 | M | **D** EWLa-2 (lanthanated), not thoriated (no radioactive dust). **G** dedicated grinder with dust extraction. **PPE** glasses, hearing protection | Low |
| 19 | Ergonomics | set-up at awkward heights, carrying cylinders and the base plate | strain | 1 | M | **P** bench height for the base plate, cylinder trolley, two-person lift for the plate | Low |

## 3. Safety architecture — what enforces what

The single most important rule of the design (electrical/README.md §2): **software and firmware can only
remove permission for the arc; they can never create a path the hardware forbids.**

| Layer | What it enforces | Implemented in |
|---|---|---|
| **Hardware** (cannot be overridden by code) | Arc impossible without 24V_SAFE: the safety-relay output is the only supply of K1's coil chain (E-stop and door → category-0 stop of the arc) | safety relay module, dual-channel E-stop, monitored manual reset |
| | Arc impossible with the key in DRY: key contact in K1's coil chain | key switch S1 |
| | Trigger and touch-sense never together: force-guided K1/K2 with each other's NC contact in the coil chain; K2 breaks both sense leads | K1, K2 (EN 61810-3 type A class) |
| | Double-break welder trigger (two NO contacts in series) | K1 13-14 + 23-24 |
| | Relays off when the Pico resets, hangs or is unplugged: gate pull-downs; RP2040 hardware watchdog (100 ms) | WIS board |
| **Firmware** (WIS, second layer) | Heartbeat watchdog (300 ms), NO_ARC (3.0 s), ARC_LOST (> 200 ms below 10 A), DOOR, KEY, GAS (optional), INTERLOCK incl. relay-feedback disagreement ≥ 50 ms; all latch until RESET; a final output gate re-states every K1 condition | `firmware/weld_supervisor/src/wis_core.cpp` (55 host tests, 10 000-sequence fuzz) |
| **Software** (PC, third layer) | Interlock check every 10 ms (E-stop, door, supervisor fault, key in LIVE runs, trigger-off in dry runs); drag detection in dry runs; touch-sense plausibility (no search without a proven circuit); preflight (dry run needs key DRY; live run needs key LIVE + operator acknowledgement + calibration); any backend exception → safe stop | `openweld/sequencer.py`, `openweld/cli.py` |
| | **Robot motion stop**: the PAROL6 E-stop input is read by the PAROL6 PC software, which stops the arm. **This is software-only.** A dead PC leaves the arm executing its last command | PAROL6 firmware/API (not changed by OpenWeld) |
| **Procedure** | Dry run first; validation sign-off (04-validation.md §6); key custody; qualified welding operator for LIVE; PPE; fire watch | 03/04/05 documents |

What is **not** protected by any layer: a tungsten dipped into the puddle (current keeps flowing; only the
operator or the optional arc-voltage channel would see it), the welder's own behaviour after the trigger
opens (downslope — set it to 0), and fumes/UV/fire outside the cell, which depend on the enclosure and
extraction you build.

Open risks carried forward (also in electrical/README.md §17): (1) software-only robot motion stop;
(2) the safety functions are not validated to any PL/SIL; (3) welder-specific values (trigger pin-out,
idle resistance, downslope) must be measured per welder; (4) Hall-sensor offset drift near the steppers.

## 4. Standards referenced (references, not compliance claims)

| Standard | Topic | Used for |
|---|---|---|
| ISO 10218-1:2025, ISO 10218-2:2025 | Robotics — safety requirements for industrial robots / robot applications and cells | structure of the cell safety concept; what an industrial cell would add (safety-rated stops, safeguarding) |
| ISO 12100 | Safety of machinery — risk assessment and risk reduction | method of §1–§2 |
| ISO 13849-1 | Safety-related parts of control systems | vocabulary (categories, dual channel, monitoring); **no PL claimed** |
| IEC 60204-1 | Electrical equipment of machines | wiring colours, PE bonding, control-circuit practice |
| IEC 60974-1 / -9 / -10 | Arc welding equipment: power sources / installation and use / EMC | welder selection, stray welding current, EMC |
| ISO 15614-1 | Welding procedure qualification (arc welding of steels, nickel alloys) | WPQR route for OW-WPS-001 (05-live-welding-handover.md) |
| ISO 14732 | Qualification of welding operators for mechanized and automatic welding | who may run LIVE |
| ISO 5817 | Quality levels for imperfections in fusion-welded joints | visual acceptance of coupons |
| EN 1011-1 | Recommendations for arc welding, general | heat-input formula and GTAW efficiency k = 0.6 (`openweld/process/wps.py`) |
| ANSI Z49.1 | Safety in welding, cutting and allied processes | fumes, radiation, fire prevention, PPE |
| OSHA 29 CFR 1910 Subpart Q (1910.251–255) | Welding, cutting and brazing (US) | fire watch, ventilation, PPE practice |

Check the current editions before relying on any clause.
