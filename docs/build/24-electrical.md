# Electrical design

One supervisor board and one cabinet for the gantry. **Nothing has been built or powered.** Mains wiring and the safety circuit need a qualified electrician and an independent check before anyone switches them on.

| Supervisor board OW-WS1 | |
|---|---|
| [schematic.pdf](../../hardware/gantry/board/OW-WS1/schematic.pdf) | Circuit on one page |
| [gerbers.zip](../../hardware/gantry/board/OW-WS1/gerbers.zip) | For the board maker: 165 × 118 mm, 4 layers |
| [parts.csv](../../hardware/gantry/board/OW-WS1/parts.csv), [positions.csv](../../hardware/gantry/board/OW-WS1/positions.csv) | Parts and where they go |

| Cabinet | |
|---|---|
| [circuit.pdf](../../hardware/gantry/cabinet/out/circuit.pdf) | 13 circuit sheets, cable list, plate and door layout |
| [wires.csv](../../hardware/gantry/cabinet/out/wires.csv), [terminals.csv](../../hardware/gantry/cabinet/out/terminals.csv), [cables.csv](../../hardware/gantry/cabinet/out/cables.csv) | Every wire, terminal and cable core |
| [devices.csv](../../hardware/gantry/cabinet/out/devices.csv) | Parts to buy |
| [faults.csv](../../hardware/gantry/cabinet/out/faults.csv) | What happens with each single fault |

## How the machine stops

The two E-stops and the door lock open both channels of a safety relay (K0). No software is involved. The relay then removes four things at once:

| What | How | Second way |
|---|---|---|
| Motor power | Contactor KM1 | Contactor KM2 in series |
| Z brake release | Plus wire, through contacts of KM1 and KM2 | Minus wire, through KM2 |
| Welding trigger | Supply of relay K1 | |
| Welder mains | Contactor KM3 | |

So the arc also has two ways to stop: the trigger and the welder's mains. The machine never restarts by itself. Someone has to press reset, and the relay refuses if KM1, KM2 or KM3 did not drop out.

**The key does more than before.** In DRY, the welder has no mains at all. A dry run cannot make an arc, even with a welded relay.

**The door** unlocks only while the button is held, the machine is idle and the supervisor agrees: arc off for 210 seconds, until the fume is gone. Unlocking alone already stops the machine.

## What the fault study found

A program plays the circuit with one fault at a time: welded contacts, broken wires, blown fuses, stuck outputs and wires touching 24 V or 0 V. In all 145 cases the E-stops and the door still stopped the motion, set the brake and stopped the arc.

The first version failed this test. A brake wire touching 24 V would have kept the brake open, and the head could have sunk. Now both brake wires are switched.

One weakness stays unnoticed: if the brake's minus wire touches 0 V, only the plus wire still sets the brake. Look for it at the yearly inspection.

This is a check of the wiring logic. It says nothing about failure rates, two faults at once, or a brake that slips. It is not a safety validation.

## Decisions

- **Touch circuit polarity.** In MIG the torch is plus, the opposite of TIG. S+ goes to the torch. The wrong way round the circuit always reports a touch.
- **Welder settings.** The root and cap passes need different wire feed and voltage. The board has two isolated 0 to 10 V outputs for a welder with remote settings. Without one, the program stops between passes and asks the operator.
- **36 V for the motors**, not 48, because the drives allow 50 V at most.
- **Encoders stay powered** after an E-stop, so the machine keeps its position and does not need to home again.
- **Exposure recorder dropped.** The earlier encoder and exposure recorders are not needed. At 5 to 10 mm/s, a 10 ms timing error moves a reading 0.1 mm along the seam, which hardly matters on a straight joint.

## What to buy as a welder

A MIG/MAG power source with separate wire feeder, at least 250 A at 60 %, a torch socket that fits the ABICOR BINZEL AUT 36 KD, a trigger input for a plain contact (2-step mode), adjustable burn-back and gas times, and if possible 0 to 10 V inputs for wire feed and voltage. Check that its manual allows switching the mains off while it runs, because KM3 does that in an emergency.

## Confirm before ordering

1. **Mains voltage and rules** where the machine will stand. This design assumes 230 V, one phase.
2. **Z brake**: voltage, current (10 W assumed) and closing time.
3. **Home switches** of the original Arc One: they must have a normally closed contact.
4. **Current sensor**: 5 V supply, about 3.75 mV per ampere. Its data sheet could not be opened. Enter the real value in the machine file.
5. **Welder contactor KM3**: size it from the welder's rating plate.
6. **Cabinet**: the plate layout is for a 600 × 800 × 250 mm box.

## Change something

```bash
python -m hardware.gantry.cabinet check    # circuit, plate layout, fuses, fault study
python -m hardware.gantry.cabinet files    # drawings and lists
python -m hardware.gantry.board make       # schematic, layout and routing, about 90 seconds
python -m hardware.gantry.board files      # checks, then production files
```

The circuit lives in [circuit.py](../../hardware/gantry/cabinet/circuit.py) and [schematic.py](../../hardware/gantry/board/schematic.py). Drawings, wire lists, firmware pins and the motion card file are compared with them by tests. The board tools need KiCad, a newer `kicad-cli` for the checks, and Freerouting. Their paths are set as described in [`__main__.py`](../../hardware/gantry/board/__main__.py).

## What was checked

| Check | Result |
|---|---|
| Board schematic and layout, KiCad 9 rules | No errors, no open connections, layout equals schematic |
| Isolation gap around the touch and welder circuits | 2.95 mm or more on all layers |
| Cabinet | 164 nets, no loose ends, no pin used twice, fuses fit the wires |
| Load | 24 V: 2.1 of 5 A. 36 V: about 3.5 of 9.7 A. Heat: about 11 °C above the room. All estimates |
| Motion card file | Loads in LinuxCNC with a stand-in card. Each missing input keeps the machine in E-stop |

Not checked: electromagnetic interference from the arc, real contact and brake times, and every number marked as a guess above.
