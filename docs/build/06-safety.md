# Safety

> **Dry run first. Live welding only by a qualified operator, after an independent safety validation.**
>
> No safety performance level (ISO 13849-1) or SIL is claimed, and no conformity with any standard. This list is a starting point for a risk assessment by a competent person at the actual site. It has not been reviewed.

## Hazards of this machine

| Hazard | Main measures in the design | Still open |
|---|---|---|
| Arc radiation | Closed enclosure with filter window. In DRY and with the door open the welder has no mains | Light check on the real machine |
| Fume | Extraction with airflow switch, no arc without it. Door locked for 210 s after the last arc | Airflow is calculated, not measured |
| Fire and burns | Steel enclosure, splash plate | Site rules, fire watch |
| Electric shock | Lockable main switch, earthing, residual current device | First test by an electrician |
| Stray welding current | Insulated torch and fixture, own return cable | Insulation test |
| Crushing | Door lock and E-stops cut motor power on two contactors | Stopping distance |
| **Falling Z axis** | Brake that closes without power, switched on both wires, tested before each shift | It is a single brake |
| Unexpected start | Monitored reset, then switching on at the screen | Validation |
| Laser scanner | Closed cell | Laser class. The door does not switch the laser off |
| Gas | Pressure switch only | Ventilation, leak checks, chained cylinders |

The [draft risk assessment](28-risk-assessment.md) goes through all of them, with what to check on the real machine.

## What enforces what

Software and firmware can only remove permission for the arc. They can never create it.

| Layer | Enforces | Where |
|---|---|---|
| Hardware | E-stops and door remove motor power, brake release, trigger and welder mains. No arc with the key in DRY or with the touch circuit connected | [Cabinet](24-electrical.md) |
| Firmware | Heartbeat, no arc, arc lost, arc that does not stop, stuck wire, gas, fume, torch collision, door, key and relay faults, latched until reset | `firmware/weld_supervisor` |
| Motion controller | Stops when corrections stop, are wrong or arrive late | `motion/linuxcnc/ow_seam.h` |
| Program | Checks every 10 ms, arc off before motion stop, no welding without a clean dry run | `openweld/weld.py`, `openweld/runner.py` |
| People | Dry run first, key custody, qualified operator, fire watch | Procedures, to be written for the site |

**The software stops are ordinary software.** The stop that counts is the safety relay with its contactors. It is designed and studied for single faults, but not built and not validated.

## Standards to start from

ISO 12100 (risk assessment), ISO 13849-1 (safety controls), ISO 10218-2 (robot cells), IEC 60204-1 (machine electrics), IEC 60974-1, -9 and -10 (arc welding equipment), ISO 25980 (welding curtains), ISO 14732 (operators), ISO 15614-1 (procedure qualification), ISO 5817 (weld quality). Check current editions and local law.
