# 01 — The welding process: GTAW (TIG) for robot builders

> **About this course.** It was written for the earlier PAROL6 arm with TIG welding, which was removed on 2026-12-30. The principles still apply, but commands and file names no longer match. The gantry is described in [01-gantry-welding.md](../build/01-gantry-welding.md). Old files are in the Git tag `archive-2026-12-30`.

## Goals

After this module you can:

- explain what happens in a DC TIG arc, and why OpenWeld uses **lift-arc**
  ignition and bans **HF** ignition;
- read and change every field of the OpenWeld weld procedure
  (`openweld/process/wps.py`, `WeldProcedure`);
- compute heat input and arc power, by hand and with the code;
- extract process numbers from a real weld log (the arcResearch WAAM log);
- use and criticise the Rosenthal thin-plate model in `openweld/sim/thermal.py`;
- plan the qualification trials that a qualified welding operator will run;
- name the fume hazards of welding stainless steel.

No arc is struck in this module.

---

## 1. Principles: the DC TIG arc

GTAW (gas tungsten arc welding, ISO 4063 process 141, "TIG") burns an electric
arc between a **non-consumable tungsten electrode** and the workpiece, inside a
shield of inert gas (argon).

```
           torch (−)                    DCEN = "direct current, electrode negative"
             │
         ┌───┴───┐  gas cup (#6 gas lens)
         │ ░░░░░ │  argon flows down, around the electrode
         └──┬─┬──┘
            │█│   tungsten (EWLa-2, 1.6 mm), stick-out 4 mm
            ╲█╱   ground tip (30° included, small flat)
          ── ▼ ──  arc, ~1.5 mm long  (electrons leave the tungsten)
   ═════════════════  workpiece (+)  ← electrons arrive: most heat goes here
   ▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓  copper backing bar (heat sink, grooved under the joint)
```

- **Polarity.** In DCEN the tungsten emits electrons and the work receives
  them. The work gets most of the arc heat (commonly quoted as about
  two-thirds) and the tungsten stays cool enough to keep its point. Steel and
  stainless steel are welded DCEN. AC is for aluminium, which OpenWeld does
  not cover.
- **Arc length vs voltage.** A longer arc has a higher voltage, spreads its
  heat over a wider area and penetrates less. For thin sheet the arc is kept
  short (about 1–2 mm) and must be held **constant**. That is why the robot
  touch-senses the plate before it welds (modules 06 and 07).
- **Constant-current power source.** A TIG welder regulates the *current* you
  set on its panel. The voltage follows from the arc length. The robot sets
  arc length by geometry; the welder sets current.
- **Autogenous welding** means no filler wire. The two sheet edges melt
  together. This needs very good fit-up: zero gap, flush surfaces. It is the
  simplest process to automate because there is no wire feeder.

## 2. The welder the cell needs

The cell does not depend on a brand. It needs these features (check them in
the welder's manual):

| Feature | Why |
|---|---|
| DC TIG with **lift-arc** start | Ignition by touch-and-lift, no high-frequency spark (§3). |
| **Remote trigger** (torch-switch socket), 2T mode | The Weld I/O Supervisor closes relay K1 across these pins, exactly like pressing the torch button. |
| Internal gas valve, adjustable pre-/post-flow | The welder switches the gas with the trigger. OpenWeld only *waits* for pre-flow and *holds still* for post-flow. |
| Stable arc at 30–60 A | Thin sheet needs low currents. |
| Output idle resistance ≥ 2 kΩ (measured) | Required by the touch-sense circuit (module 07, `electrical/README.md` §6). |

## 3. Lift-arc versus HF ignition, and why HF is banned here

**HF start** superimposes a high-frequency, high-voltage spark (kilovolts)
that jumps the gap and ionises it. It radiates strong electromagnetic
interference. Nearby electronics fail at random or are destroyed. In OpenWeld
that means the PAROL6 control board (STM32 and six stepper drivers) less than
half a metre from the torch, the RP2040 supervisor, and USB cables. The
DIY-Welding-Positioner project documents the same problem in its README
(*"HF-start TIG: put the controller, driver and motor PSU in the same grounded
metal enclosure"*).

**Lift-arc** needs no spark:

```
 time ─────────────────────────────────────────────────────────────►
 tungsten   touching work  │ touching │ lifting 1.5 mm │ holding arc length
 trigger    open           │ closed   │ closed         │ closed
 welder     off            │ ~low current through the short (a few A, below arc-on)
                           │          │ arc ignites ──► ramps to set current (45 A)
 gas        off            │ pre-flow │ flowing        │ flowing
```

A robot is *better* at lift-arc than a human: it touches with a controlled
force, lifts at a controlled speed (`lift_speed_mm_s = 3.0`) and stops at
exactly the arc length. The touch that starts the arc is also the touch that
measured the plate height. Read the sequence in `openweld/sequencer.py`,
`_weld_seam()`, phases `TOUCH_START → TRIGGER → PREFLOW → LIFT → ARC_WAIT`.

## 4. Gas, tungsten and the joint

From `WeldProcedure` defaults (`openweld/process/wps.py`):

| Field | Default | Meaning |
|---|---|---|
| `shielding_gas` | argon 99.996 % (ISO 14175 I1) | inert, gives a stable arc |
| `gas_flow_l_min` | 8.0 | for a #6 gas-lens cup; `check()` warns outside 5–15 |
| `preflow_s` | 0.5 | gas before the arc: purges air from the hose and cup |
| `postflow_s` / `postflow_hold_s` | 6.0 / 3.0 | gas after the arc protects the hot tungsten and the weld end; the robot **holds still** for 3 s of it |
| `tungsten` | EWLa-2, 1.6 mm, 30° grind, 0.2 mm flat | lanthanated: good starts at low current; the flat stops the tip from eroding |
| `tungsten_stickout_mm` | 4.0 | set with the stick-out gauge (`cad/`) so the TCP stays repeatable after regrinding |
| `cup` | #6 (9.5 mm) gas lens | the gas lens gives a laminar column; the cup radius (9.5 mm) also limits how close the torch may go to the datum steps |

**The joint** (`material`, `thickness_mm`, `joint`): two 100 × 50 × 1.0 mm
AISI 304 coupons, square butt, **zero gap**, clamped 6–8 mm from the joint
line onto a grooved copper backing bar. The groove keeps the root from fusing
to the copper. The copper pulls heat away and controls burn-through. The arc
starts and stops **3 mm inside the coupon ends** (`openweld/sim/scenario.py`,
`EDGE_INSET`), because edges melt back and touch sensing at an edge is
unreliable. The seam is therefore 94 mm long.

## 5. The WPS in code

`WeldProcedure` holds every variable that changes the weld. The fields fall
into groups:

```
electrical : current_a, arc_length_mm
motion     : travel_speed_mm_s, push_angle_deg, work_angle_deg,
             start_dwell_s, crater_dwell_s, run_on_mm
gas        : shielding_gas, gas_flow_l_min, preflow_s, postflow_s, postflow_hold_s
electrode  : tungsten, tungsten_stickout_mm, cup
touch/lift : search_clearance_mm, search_distance_mm, search_speed_mm_s, lift_speed_mm_s
supervision: arc_on_threshold_a, arc_start_timeout_s, arc_lost_timeout_s
```

`check()` returns `ERROR:`/`WARN:` strings. Some rules, and why they exist:

| Rule in `check()` | Reason |
|---|---|
| arc length 0.5–3.0 mm | outside it lift-arc on thin sheet is unreliable |
| search speed ≤ 5 mm/s | touch overshoot = speed × stop latency (module 05 §4) |
| arc-on threshold < 0.5 × current | otherwise a weak but healthy arc reads as "arc lost" |
| `postflow_hold_s ≤ postflow_s` | the robot cannot hold for gas the welder does not deliver |
| heat input 30–200 J/mm per mm of thickness | a coarse band for thin sheet; outside it, burn-through or lack of fusion is likely |

The job file `programs/butt_joint_100mm.yaml` overrides fields under `wps:`;
`WeldProcedure.from_dict()` ignores unknown keys.

## 6. Worked example 1: heat input of OW-WPS-001

Heat input per EN 1011-1 (also ISO/TR 17671-1):

```
Q = k · U · I / v          k = thermal efficiency, 0.6 for GTAW (process 141)
```

`wps.py` estimates the arc voltage with a simple model,
`arc_voltage_estimate(I, L) = 8.0 + 1.6·L + 0.01·I` (V, with L in mm):

```
U = 8.0 + 1.6 × 1.5 + 0.01 × 45     = 10.85 V
P = U · I = 10.85 × 45              = 488.25 W   (arc power)
Q = 0.6 × 10.85 × 45 / 3.0          = 97.65 J/mm
weld time = 94 / 3.0 + 0.8 + 0.6    = 32.73 s    (travel + start dwell + crater dwell)
```

Check it:

```bash
.venv/bin/python -c "from openweld.process.wps import WeldProcedure as W; w=W(); print(w.arc_voltage_v, w.arc_power_w, w.heat_input_j_per_mm, w.weld_time_s(94))"
# 10.85 488.25 97.64999999999999 32.733333333333334
```

**Limits of the voltage model.** It is a straight-line fit to typical argon
TIG values: about 10–12 V for 1–2 mm arcs. It does not know about tungsten tip
angle, contamination, gas mix or cable drop. It predicts
U(45 A, 1.0 mm) = 10.05 V, U(45 A, 2.0 mm) = 11.65 V and
U(45 A, 3.0 mm) = 13.25 V. The *slope* of 1.6 V/mm is the useful part: an arc
that is 0.5 mm too long changes the voltage by only about 0.8 V. That is why
OpenWeld controls arc length by **geometry and touch sensing**, not by
measuring voltage. Real voltage can be logged with the optional isolated
voltage channel (module 07 §4).

## 7. Worked example 2: a real weld log from arcResearch

The arcResearch repository (WAAM gantry "Arc One", Duet 3 + MIG,
`rotaryAxis/rotary316LSi_sampleWeldLog.txt`) contains a real log of 316LSi
deposition. Columns: arc time, amperage, voltage, wire-feed speed (in/min),
cumulative "True Energy" (J). Summary of the log (the script is in Exercise 3):

| Quantity | Value |
|---|---|
| arc segments in the log | 66 (10.2–22.4 s each, 962 s total) |
| steady-state rows (I > 40 A) | 4019 |
| mean current / voltage | 77.4 A / 15.8 V (σ 2.81 A / 1.15 V) |
| mean wire feed | 178 in/min = 178 × 25.4 / 60 = **75.4 mm/s** |
| arc power I·U | 77.4 × 15.8 = **1223 W** |
| slope of the logged energy, longest segment (22.2 s) | 1234 W vs mean I·U 1220 W, so the logger integrates I·U |

**Deposition rate** needs the wire diameter, which the repository does not
state. It is a parameter: at 75.35 mm/s, a 0.9 mm wire gives
π/4 × 0.9² × 75.35 = 47.9 mm³/s ≈ 23.0 g/min of 316L (density 8.0 g/cm³).
A 1.0 mm wire gives 59.2 mm³/s ≈ 28.4 g/min.

What this teaches: MIG/WAAM runs at roughly **2.5× the power** of our TIG
weld (1.22 kW vs 0.49 kW) *and* needs a wire feeder and a heavy torch with its
cable. That is why OpenWeld's 0.5–1 kg-payload arm does autogenous TIG, while
arcResearch puts MIG on a rigid gantry. The `openweld gcode` exporter
(`openweld/io/gcode.py`) shows how the same seam program would drive such a
gantry.

## 8. Worked example 3: the Rosenthal thin-plate model

For a full-penetration weld in a sheet of thickness d, a line heat source q
moving at speed v gives (Rosenthal, 2-D):

```
T − T0 = q / (2π k d) · exp(−v ξ / 2a) · K0(v r / 2a),    a = k / (ρ c)
```

ξ is the position along the travel direction relative to the arc, r is the
distance from the arc, and K0 is the modified Bessel function. The fusion
width is the widest extent of the melt isotherm
(`fusion_width_thin_plate()` in `openweld/sim/thermal.py`).

With q = 0.6 × P (net power), d = 1 mm, v = 3 mm/s (material data in
`thermal.py`: AISI 304 k = 16.2 W/m K, a = 4.10 × 10⁻⁶ m²/s; S235 k = 45,
a = 1.19 × 10⁻⁵ m²/s):

| Material | 35 A | 45 A | 55 A | 45 A @ 2.5 mm/s | 45 A @ 4 mm/s |
|---|---|---|---|---|---|
| AISI 304 | 5.83 mm | 7.93 mm | 9.60 mm | 9.40 mm | 5.97 mm |
| S235 / DC01 | 3.16 mm | 5.20 mm | 7.35 mm | 6.23 mm | 3.90 mm |

**Why it over-predicts.** An autogenous bead on 1 mm stainless at about 45 A
is typically only a few millimetres wide. The model ignores the **copper
backing bar** and clamps, which conduct a large share of the heat away. It
also ignores **latent heat** of melting and heat loss from the surfaces, and
it assumes the full net power enters a plate of infinite extent. Treat it as
an *upper estimate* and as a tool for **trends**: more current means a wider
bead, more speed a narrower one, and stainless (low conductivity) runs wider
than mild steel at the same settings.

**Back-fitting the model.** Calibrate the model against measured beads. If
qualification trials measure, say, a 3.5 mm bead on 304 at 45 A and 3 mm/s,
solve for the *effective* efficiency η that makes the model agree. With the
code that gives η = 0.314; for 4.0 mm, η = 0.345 (see Exercise 4). That fitted
η then predicts the other settings far better than 0.6 does. This is ordinary
model identification, the same idea as kinematic calibration in module 06.

## 9. Qualification trials (for the qualified operator)

The default WPS is a **starting point**, not a qualified procedure. Before
production, a qualified welding operator runs a parameter matrix on coupons
(the standards are ISO 15614-1 for procedure qualification and ISO 14732 for
operators of mechanised welding). OpenWeld computes the matrix for you:

| Heat input (J/mm) | 2.5 mm/s | 3.0 mm/s | 4.0 mm/s |
|---|---|---|---|
| 35 A (U ≈ 10.75 V) | 90.3 | 75.2 | 56.4 |
| 45 A (U ≈ 10.85 V) | 117.2 | **97.6** | 73.2 |
| 55 A (U ≈ 10.95 V) | 144.5 | 120.5 | 90.3 |

For each coupon, record: bead width (face and root), full penetration (yes/no),
undercut, burn-through, back-side oxidation, distortion, and a bend test or
macro-section as the standard requires. Record the results in
`docs/results/physical_results.md`, never in the simulated results.

## 10. Fume and radiation hazards

- **Hexavalent chromium (Cr VI).** Welding stainless steel releases fume that
  contains Cr(VI) compounds, which are carcinogenic. IARC classifies welding
  fume as carcinogenic to humans (Group 1). Use local fume extraction at the
  arc, and respiratory protection as the risk assessment requires. Fume is
  produced even by a small 45 A TIG arc.
- **Ozone** forms from the UV of argon arcs.
- **UV and blue light**: welding curtains around the cell, an auto-darkening
  helmet for anyone watching, no reflective surfaces pointing out of the cell.
- **Heat and fire**: the coupons and the copper bar get hot. Keep a fire
  extinguisher at the cell and remove combustibles.

---

## Hands-on exercises

1. **Paper: heat input.** Compute U, P and Q for 50 A, 1.2 mm arc, 3.5 mm/s.
   Then check with `WeldProcedure(current_a=50, arc_length_mm=1.2, travel_speed_mm_s=3.5)`.
   (Expected: U = 10.42 V, P = 521 W, Q = 0.6 × 10.42 × 50 / 3.5 = 89.3 J/mm.)
2. **Code: break the WPS.** Create
   `WeldProcedure(arc_length_mm=4.0, search_speed_mm_s=8.0, arc_on_threshold_a=30.0)`
   and print `check()`. Explain each of the three `ERROR`s in your own words.
3. **Code: read a real log.** Save this as `scripts/read_log.py` (outside any
   downloaded folder) and run it on the arcResearch log:

   ```python
   import sys, numpy as np
   segs, seg = [], []
   for line in open(sys.argv[1]):
       p = line.split("\t")
       try:
           t, I, U, w, _, _, E = map(float, p[:7])
       except ValueError:
           continue
       if seg and t < seg[-1][0]:
           segs.append(seg); seg = []
       seg.append((t, I, U, w, E))
   segs.append(seg)
   A = np.array([r for s in segs for r in s if r[1] > 40])
   print(len(segs), len(A), A[:, 1].mean(), A[:, 2].mean(), A[:, 3].mean())
   ```

   Run it as `.venv/bin/python -I scripts/read_log.py <path>/rotary316LSi_sampleWeldLog.txt`.
4. **Code: back-fit efficiency.**

   ```python
   from scipy.optimize import brentq
   from openweld.sim import thermal as TH
   from openweld.process.wps import WeldProcedure
   P = WeldProcedure().arc_power_w
   f = lambda eta: TH.fusion_width_thin_plate(eta * P, 0.003, 0.001, TH.AISI304) * 1000 - 3.5
   print(brentq(f, 0.05, 0.6))
   ```

   Then predict the width at 55 A with the fitted η and compare with the 0.6
   prediction.
5. **Bench (no arc): the welder.** With the welder unplugged, find the remote
   trigger socket pin-out in its manual and write it into the wiring table of
   `electrical/README.md` §11 for your build. Find the lift-arc and 2T
   settings on the panel.
6. **Discussion.** Why does OpenWeld hold arc length by touch sensing instead
   of with an arc-voltage control loop (AVC)? Name one advantage of AVC that
   OpenWeld gives up. (Hint: AVC follows the plate *during* the weld; the
   two-end touch assumes a straight line between the touched points. See the
   drag test in module 07.)

## Tests with expected results

**Simulated / computed** (run from the repository root):

| Command | Expected output |
|---|---|
| `.venv/bin/python -c "from openweld.process.wps import WeldProcedure as W; w=W(); print(w.arc_voltage_v, w.arc_power_w, round(w.heat_input_j_per_mm,2))"` | `10.85 488.25 97.65` |
| `.venv/bin/python -c "from openweld.process.wps import WeldProcedure as W; print(W().check())"` | `[]` |
| `.venv/bin/python -c "from openweld.process.wps import WeldProcedure as W; print(len([p for p in W(arc_length_mm=4.0, search_speed_mm_s=8.0, arc_on_threshold_a=30.0).check() if p.startswith('ERROR')]))"` | `3` |
| `.venv/bin/python -c "from openweld.sim import thermal as TH; print(round(TH.fusion_width_thin_plate(0.6*488.25, 0.003, 0.001, TH.AISI304)*1000, 2))"` | `7.93` |
| `.venv/bin/python -m pytest tests/test_process_sequencer.py -k "heat_input or wps_check"` | `2 passed, 17 deselected` |
| `.venv/bin/python -m pytest tests/test_calibration_misc.py -k thermal` | `1 passed` |

**Physical** (the qualified operator, during qualification; recorded in
`docs/results/physical_results.md`):

| Measurement | Expectation |
|---|---|
| Bead width face, 45 A / 3 mm/s on 304 | **less** than the Rosenthal 7.9 mm; use it to back-fit η |
| Full penetration | visible root along the whole 94 mm, no burn-through |
| Arc start | ignites on lift every time; no tungsten stuck to the plate |
| Measured arc voltage (if fitted) | about 10–12 V at 1.5 mm |

## Troubleshooting

| Symptom | Likely cause | Check | Fix |
|---|---|---|---|
| No arc after lift (`NO_ARC`) | welder not in lift-arc / 2T, trigger pins wrong, gas valve off | welder panel; continuity of K1 contacts to the trigger socket with the welder unplugged | set lift-arc + 2T; fix the trigger wiring |
| Tungsten sticks to the plate | too much touch current or too long a dwell in contact; lift too slow | `lift_speed_mm_s`, `preflow_s` | keep the defaults; regrind the tungsten |
| Arc wanders, black tungsten | air in the shield: pre-flow too short, draft, leaky hose | gas flow meter, listen for leaks | increase `preflow_s`; shield the cell from drafts |
| Grey/black "sugared" root on stainless | no back-side shielding | the copper bar groove; consider back purge | add back purge or a tighter groove |
| Burn-through | heat input too high for the copper bar contact | coupon clamping; Q in the trial matrix | reduce current or raise speed |
| Lack of fusion on one edge | torch off the joint line (lateral error) | module 06 calibration residuals | recalibrate; module 06 §6 |
| Bead much narrower than Rosenthal predicts | that is expected | — | back-fit η (§8) |
| PC or PAROL6 resets during arc start | HF start enabled, or poor grounding | welder setting; module 03 grounding | lift-arc only; fix the grounding |
