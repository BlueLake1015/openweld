# Mechanical design

The original [Arc One](https://github.com/vishnu-ramasamy/arcResearch) gantry, plus 35 new part designs: a MIG torch head, a weld fixture, drive parts, cable chains and a closed enclosure. **Nothing has been made or measured.** Read [what to confirm](#confirm-before-ordering) before you order anything. When the parts are there, follow the [assembly guide](assembly.md).

| Machine without enclosure | Torch head over the fixture |
|---|---|
| ![Gantry with torch head, fixture and motors](images/machine.png) | ![Torch, scanner and fixture](images/weld.png) |

## Files

| File | Use |
|---|---|
| [drawings.pdf](../hardware/mechanical/out/drawings.pdf) | One A3 sheet per part, with every hole |
| [out/](../hardware/mechanical/out/) | STEP file per part, DXF for flat parts, `_flat.dxf` with bend lines for bent parts |
| [parts.csv](../hardware/mechanical/out/parts.csv) | Parts to make |
| [bought.csv](../hardware/mechanical/bought.csv) | Parts to buy, with the reason for each |
| [cables.csv](../hardware/mechanical/out/cables.csv) | Every cable and hose with its length. [routes.csv](../hardware/mechanical/out/routes.csv) has the way they take, [chains.csv](../hardware/mechanical/out/chains.csv) their order in the chains |
| [original.csv](../hardware/mechanical/out/original.csv) | Arc One parts, with true lengths. Some names in the original model are wrong: the "1600" uprights are 1750 mm |

## The design

**Torch head (H01–H11).** Holds a straight machine torch with a 37 mm tube. The laser scanner looks 60 mm ahead, behind a replaceable glass pane with an air curtain.

**Trip coupling (H02, H03).** The torch hangs on three balls that rest on six steel pins, pulled together by three springs. In a crash the torch tilts away instead of bending. The pins are wired in series, so the circuit opens when any ball lifts. The scanner stays on the fixed side. Both halves are glass-epoxy, so they also insulate the torch.

**Fixture (F01–F06).** Clamps two 6 mm plates, 120 mm long, over a copper backing bar. It is insulated from the table, so the weld current can only return through its own cable.

**Drives (D01–D04).** Motors with encoders. The Z motor has a brake that closes when power is lost. Steel collars on all four screws stop the travel 5 mm outside the software limits.

**Enclosure (G01–G10).** Steel panels on the original frame, a door with a filter window and a locking switch, an air inlet with a light trap, and a 150 mm fume connection in the roof. The cabinet hangs outside on the right wall, with its controls about 1.5 m above the floor. A second emergency stop sits beside the door.

**Cable chains (D01, D05–D08).** Signals run on the left side of the machine and motor power on the right. Both meet behind the bridge and continue to the carriage and the Z column. No cable is bent tighter than ten times its diameter while it moves.

![Cable chains and cable bundles, seen from behind](images/wiring.png)

## Fume extraction

| | Value |
|---|---|
| Airflow | 650 m³/h, about 4 air changes per minute |
| Extractor | At least 400 Pa outside the unit, filter class W3 (ISO 21904) |
| Airflow switch | Trips at 70 Pa suction in the roof collar, about 70 % of the airflow |
| Wait before opening the door | 210 s after the arc goes out |

The numbers rest on an estimated fume rate of 6 mg/s and on simple formulas for the air. **Measure the airflow and the air speed at the torch before the first weld.** A draught over 0.5 m/s there blows the shielding gas away. The deflector G10 turns the incoming air along the wall to prevent that, but its effect is not calculated. All assumptions are in [fume.json](../hardware/mechanical/out/fume.json).

## Travel

| Axis | Range | What limits it |
|---|---|---|
| X | 10 to 410 mm | Head against the side rails |
| Y | 0 to 525 mm | Rear cable bracket against the back plate |
| Z | 85 to 235 mm | Head against the Z limit switch |

These are in the [machine file](../machine/arc_one.yaml). The head clears the fixture clamps with the wire at Z 126 or higher. The weld program lifts to Z 127 between moves. When you move by hand, keep to that yourself.

X homes at its low end, Y and Z at their high end. D03 and D04 move the X and Y trip points inside the new travel. Slide the Z flag bracket 110 mm down the column.

## Calculated, not measured

| | Result |
|---|---|
| Moving mass with chains and cables | Z 10.2 kg, X 12.8 kg, Y 19.5 kg |
| Motor torque | At least 3 times what is needed |
| Z brake | Holds 22 times the load. Without it, the head sinks if the screw lead is 8 mm |
| Force at the wire tip that trips the coupling | 33 N along X, 37 to 59 N along Y, 167 N straight down |
| Stiffness at the wire tip | 0.05 mm per N sideways, 0.01 mm per N along the weld |
| First vibration | 10 to 16 Hz |
| Change in sag along a 100 mm weld | 0.02 mm |
| Cabinet screws | Hold 2.7 times the load, with 60 kg in the cabinet and half as much on top |

The frame is soft sideways: a cable that drags with 10 N moves the torch 0.5 mm. That is why the torch cable hangs on its own bracket (H11) and the feeder sits on the roof. The frame model ignores bolted joints and rail play, which make it softer, and the back plate, which makes it stiffer. All numbers are in [loads.json](../hardware/mechanical/out/loads.json).

## Confirm before ordering

1. **Torch.** Measure the tube diameter and the length from tube to wire tip. The outline above the tube is a guess.
2. **Brake motor.** Its length (122 mm here) is a guess, and the maker's drawing could not be opened. Check length, shaft and brake torque.
3. **Screws.** The Arc One text says 8 mm lead, its model says 4. Both work here, but the machine file needs the real one.
4. **Rails.** The text says MGN15, the model uses MGN12. This design follows the model.
5. **Limit switches.** Their exact trip points and bracket slots are not known.
6. **Table.** Check slot spacing (101.6 mm here) and slot width.
7. **Chains.** The end brackets were not available as drawings. Drill their holes to suit.
8. **Scanner cables.** Their diameters and bend radius are assumed (7 and 6.7 mm, ten times the diameter). Ask the maker for versions made for cable chains.
9. **Wire feeder.** The roof has room for one of about 600 x 250 x 400 mm. Leave 1.05 m of torch cable free between the roof and the saddle H11.
10. **Bent parts.** The flat patterns use a neutral line of 0.325 times the thickness (DIN 6935). Give the workshop the STEP file too: it may use its own value.

## Not solved yet

- **Power and signal cables** run closer than the recommended 100 mm in some places: about 50 mm with an aluminium rail between them along the right wall, and about 10 mm inside the X and Z chains. Both kinds are screened. Whether that is enough shows only on the machine.
- **The torch cable** hangs freely between roof and saddle. Its loop is not modelled.
- **Air movement** inside the enclosure is not simulated.
- **Light and impact safety** of the enclosure needs an independent check. The window is not for looking straight at the arc.
- **Coupling** accuracy and trip force need a test on the bench.

## Change something

```bash
python tools/fetch_arc_one.py                     # once: the original model
python -m hardware.mechanical check               # overlaps, travel, chains, cables, flat patterns
python -m hardware.mechanical files               # STEP, DXF, drawings, parts and cable lists
python -m hardware.mechanical loads               # strength, drives and fume extraction
python -m hardware.mechanical assembly            # whole machine as STEP, in build/cad
xvfb-run -a python -m hardware.mechanical view    # pictures on this page
```

The check moves the head through its whole travel plus 5 mm at each end and asks for 3 mm of free space. It takes about a minute.
