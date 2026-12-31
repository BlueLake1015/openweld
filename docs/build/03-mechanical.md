# Mechanical design

The original [Arc One](https://github.com/vishnu-ramasamy/arcResearch) gantry, plus 27 new part designs: a MIG torch head, a weld fixture, drive parts and a closed enclosure. **Nothing has been made or measured.** Read [what to confirm](#confirm-before-ordering) before you order anything.

| Machine without enclosure | Torch head over the fixture |
|---|---|
| ![Gantry with torch head, fixture and motors](gantry/machine.png) | ![Torch, scanner and fixture](gantry/weld.png) |

## Files

| File | Use |
|---|---|
| [drawings.pdf](../../cad/gantry/out/drawings.pdf) | One A3 sheet per part, with every hole |
| [out/](../../cad/gantry/out/) | STEP file per part, DXF for flat parts |
| [parts.csv](../../cad/gantry/out/parts.csv) | Parts to make |
| [bought.csv](../../cad/gantry/bought.csv) | Parts to buy, with the reason for each |
| [original.csv](../../cad/gantry/out/original.csv) | Arc One parts, with true lengths. Some names in the original model are wrong: the "1600" uprights are 1750 mm |

## The design

**Torch head (H01–H11).** Holds a straight machine torch with a 37 mm tube. The laser scanner looks 60 mm ahead, behind a replaceable glass pane with an air curtain.

**Trip coupling (H02, H03).** The torch hangs on three balls that rest on six steel pins, pulled together by three springs. In a crash the torch tilts away instead of bending. The pins are wired in series, so the circuit opens when any ball lifts. The scanner stays on the fixed side. Both halves are glass-epoxy, so they also insulate the torch.

**Fixture (F01–F06).** Clamps two 6 mm plates, 120 mm long, over a copper backing bar. It is insulated from the table, so the weld current can only return through its own cable.

**Drives (D01–D04).** Motors with encoders. The Z motor has a brake that closes when power is lost. Steel collars on all four screws stop the travel 5 mm outside the software limits.

**Enclosure (G01–G06).** Steel panels on the original frame, a door with a filter window and a locking switch, an air inlet with a light trap, and a 150 mm fume connection in the roof.

## Travel

| Axis | Range | What limits it |
|---|---|---|
| X | 10 to 410 mm | Head against the side rails |
| Y | 0 to 525 mm | Rear cable bracket against the back plate |
| Z | 85 to 235 mm | Head against the Z limit switch |

These are in the [machine file](../../machine/arc_one.yaml). The head clears the fixture clamps with the wire at Z 126 or higher. The weld program lifts to Z 127 between moves. When you move by hand, keep to that yourself.

X homes at its low end, Y and Z at their high end. D03 and D04 move the X and Y trip points inside the new travel. Slide the Z flag bracket 110 mm down the column.

## Calculated, not measured

| | Result |
|---|---|
| Moving mass | Z 9.8 kg, X 11.6 kg, Y 16.7 kg |
| Motor torque | At least 3 times what is needed |
| Z brake | Holds 22 times the load. Without it, the head sinks if the screw lead is 8 mm |
| Force at the wire tip that trips the coupling | 33 N along X, 37 to 59 N along Y, 167 N straight down |
| Stiffness at the wire tip | 0.05 mm per N sideways, 0.01 mm per N along the weld |
| First vibration | 10 to 16 Hz |
| Change in sag along a 100 mm weld | 0.02 mm |

The frame is soft sideways: a cable that drags with 10 N moves the torch 0.5 mm. That is why the torch cable hangs on its own bracket (H11) and the feeder sits on the roof. The frame model ignores bolted joints and rail play, which make it softer, and the back plate, which makes it stiffer. All numbers are in [loads.json](../../cad/gantry/out/loads.json).

## Confirm before ordering

1. **Torch.** Measure the tube diameter and the length from tube to wire tip. The outline above the tube is a guess.
2. **Brake motor.** Its length (122 mm here) is a guess, and the maker's drawing could not be opened. Check length, shaft and brake torque.
3. **Screws.** The Arc One text says 8 mm lead, its model says 4. Both work here, but the machine file needs the real one.
4. **Rails.** The text says MGN15, the model uses MGN12. This design follows the model.
5. **Limit switches.** Their exact trip points and bracket slots are not known.
6. **Table.** Check slot spacing (101.6 mm here) and slot width.

## Not solved yet

- **Cables and hoses** are not modelled, except the two cable chains.
- **Fume extraction** has a connection but no calculated airflow.
- **Light and impact safety** of the enclosure needs an independent check. The window is not for looking straight at the arc.
- **Coupling** accuracy and trip force need a test on the bench.
- **Bent parts** have no flat pattern. The workshop unfolds them from the STEP file.

## Change something

```bash
python tools/fetch_arc_one.py                    # once: the original model
python -m cad.gantry check                       # overlaps, travel, cable chains
python -m cad.gantry files                       # STEP, DXF, drawings, parts lists
python -m cad.gantry loads                       # calculations
python -m cad.gantry assembly                    # whole machine as STEP, in build/cad
xvfb-run -a python -m cad.gantry view            # pictures on this page
```

The check moves the head through its whole travel plus 5 mm at each end and asks for 3 mm of free space.
