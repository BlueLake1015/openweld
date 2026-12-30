# Safety

> **Dry run first. Live welding only by a qualified operator, after an independent safety validation.**
>
> No safety performance level (ISO 13849-1) or SIL is claimed, and no conformity with any standard. This list is a starting point for a risk assessment by a competent person at the actual site. It has not been reviewed.

## Hazards of this machine

| Hazard | Why | Planned measures | Still open |
|---|---|---|---|
| Arc radiation | MIG arc is brighter than TIG at these currents | Full enclosure or welding screens, no arc with the key in DRY | Enclosure design |
| Fume | MAG on steel produces far more fume than TIG | Extraction at the arc, interlocked with welding | Extraction and airflow |
| Fire and burns | Spatter, hot plate, wire cut-offs | Nothing flammable in the cell, fire watch, extinguisher | Site rules |
| Electric shock | Mains supply, welding circuit | Certified welder, bonding, cabinet by a qualified electrician | Cabinet design and test |
| Stray welding current | Current returning through rails, bearings or encoders | Work lead directly on the fixture, insulated torch mount | Torch mount design and insulation test |
| Crushing and impact | Gantry motion, dual Y drive | Fixed guards, interlocked access, safe stop | Safe stop circuit and stopping distance |
| **Falling Z axis** | The head is heavy and a screw can run back without power | Brake or counterbalance that holds without power | Not designed yet |
| Unexpected start | Restart after a fault or power loss | Manual reset, no automatic restart | Validation |
| Laser scanner | Reflections from bright metal | Scanner class and guarding per manufacturer, shutter with access | Product not chosen |
| Gas | Argon and CO2 displace air, cylinders can fall | Ventilation, leak checks, chained cylinders | Site rules |
| Hot wire at the torch | Wire is live and sharp when the arc is on or feeding | Trigger only through the supervisor, guards closed | Validation |

## What enforces what

Software and firmware can only remove permission for the arc. They can never create it.

| Layer | Enforces | Where |
|---|---|---|
| Hardware | No arc without the safety relay, with the key in DRY, or with the touch circuit connected | [Supervisor circuit](../../electrical/README.md) |
| Firmware | Heartbeat, no arc, arc lost, door, key and relay faults, latched until reset | `firmware/weld_supervisor` |
| Motion controller | Stops when corrections stop, are wrong or arrive late | `motion/linuxcnc/ow_seam.h` |
| Program | Checks every 10 ms, arc off before motion stop, dry-run contact check | `openweld/weld.py` |
| People | Dry run first, key custody, qualified operator, fire watch | Procedures, to be written for the site |

**The motion stop in this repository is ordinary software.** A real cell also needs a safety-rated stop that removes drive power and holds Z, designed and validated by a qualified person.

## Standards to start from

ISO 12100 (risk assessment), ISO 13849-1 (safety controls), ISO 10218-2 (robot cells), IEC 60204-1 (machine electrics), IEC 60974-1, -9 and -10 (arc welding equipment), ISO 25980 (welding curtains), ISO 14732 (operators), ISO 15614-1 (procedure qualification), ISO 5817 (weld quality). Check current editions and local law.
