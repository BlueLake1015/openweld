# Draft risk assessment

> **A starting point, not a finished document.** It was written from drawings and simulations, by the same people and tools that designed the machine. Nobody independent has reviewed it, and nothing was measured. A competent person has to go through it at the real machine, change it, and sign it before anyone works with it. It follows the steps of ISO 12100 and claims no conformity.

## Limits of the machine

| | |
|---|---|
| Use | MAG welding of small mild steel plates, straight V-grooves, clamped by hand |
| Not for | Other materials without a new look at fume, coated or oily parts, closed vessels, unattended running, use by untrained people |
| People | One qualified operator. Maintenance by trained staff. Nobody else inside the marked area |
| Space | Closed enclosure of about 0.9 × 1.3 m, door at the front, cabinet on the right wall |
| Motion | 25 mm/s at most sideways, 15 mm/s vertical. A motor can press with roughly 700 to 1300 N, depending on the screw lead |
| Supply | 230 V for the machine, a separate supply for the welder, argon mixture from a cylinder |

## Hazards and measures

How bad: 1 minor, 2 serious or permanent. "Left" is the risk that stays with the measures in place, as we see it.

| No. | Hazard | When | How bad | Measures in the design | Left | To check on the real machine |
|---|---|---|---|---|---|---|
| 1 | Hand crushed between head and fixture or frame | Setting up, reaching in | 2 | Closed enclosure. The door lock cuts motor power on two contactors. Slow motion | Low | Acceptance A2, A4. No gap to reach through |
| 2 | Head sinks | Power off, brake worn, work on the Z drive | 2 | Brake closes without power and is switched on both wires. Brake test. Block under the head in the guide | Medium: one single brake | Brake test before each shift. Hold time over one hour |
| 3 | Machine starts by itself | After an E-stop, power cut or closed door | 2 | Monitored reset button, then a second action on the screen | Low | A2. Mains off and on again |
| 4 | Somebody restarts while a colleague reaches in | Two people | 2 | Reset outside with a view of the cell. Main switch lockable. Key can be taken out in DRY | Medium | House rule: one person, one key. View from the reset button |
| 5 | Arc burns eyes or skin | Welding | 2 | Closed panels, light traps, filter window. Door open: no trigger and no welder mains. Key in DRY: welder has no mains | Low | Light check in the dark room. Filter grade for 200 A |
| 6 | Fume | Welding, opening the door too early | 2 | Extraction with airflow switch, no arc without it. Door locked for 210 s | Medium: calculated only | Measure airflow. Workplace measurement by a specialist |
| 7 | Gas displaces air | Leak, cylinder in a small room | 2 | Pressure switch only tells that gas is there | **Open** | Room size and ventilation, cylinder outside or chained, leak test |
| 8 | Fire | Spatter, hot plate, cable insulation | 2 | Steel enclosure, splash plate, nothing flammable inside | Medium | Extinguisher, one hour of fire watch, dust and filter maintenance |
| 9 | Burns from the hot plate | Taking the part out | 1 | Door locked for 210 s | Medium: steel is still hot after that | Gloves, tongs, warning sign |
| 10 | Electric shock, mains | Cabinet work, damaged cable | 2 | Lockable main switch, earth to every metal part, residual current device | Low after tests | First test by an electrician: earth, insulation, tripping |
| 11 | Electric shock, welding circuit | Touching wire or torch | 2 | Welder has no mains when the door is open. Touch circuit limited to 12 V and 14 mA | Low | Measure open-circuit voltage. Rated equipment only |
| 12 | Welding current through rails or earth | Return cable loose or missing | 1 to 2 | Fixture and torch insulated, separate return cable, program asks | Medium | Insulation test over 1 megaohm. Look at the lug daily |
| 13 | Laser of the scanner | Looking into the beam, reflections | 1 to 2 | Low power class from the maker, window in the closed cell | **Open** | Class on the label. The laser is not switched off by the door |
| 14 | Wire feeds out | Trigger relay sticks, wire end sharp | 1 | Two contacts in series, supervisor takes the mains away | Low | A10, A11 |
| 15 | Collision, torch breaks | Wrong job, clamps in the way | 1 | Trip coupling, dry run with touch circuit, dry run required | Low | A8, trip force on the bench |
| 16 | Cabinet falls or edges cut | Mounting, 60 kg | 2 | Two people, template for the holes | Low | Assembly guide |
| 17 | Noise | Welding, extractor | 1 | Closed enclosure | Low | Measure at the operator's place |
| 18 | Interference from the arc | Welding | 2 if a stop failed | Stop functions are relays, not software. Screened cables, separate ground for the welding circuit | Medium | Weld for an hour and watch for false signals. EMC measurement |
| 19 | Someone changes the software | Any time | 2 if it mattered for a stop | No stop function depends on software. Records keep the versions | Low | Acceptance test after every change |

## Stop functions

| Function | Built with | Weak spot |
|---|---|---|
| E-stop and door cut motor power | Two switch channels, safety relay with short-circuit detection, two contactors with monitored contacts | Door switch and its key are one part |
| E-stop and door stop the arc | Trigger relay and welder contactor, on separate relay contacts | The welder itself is not under our control after the trigger opens |
| E-stop and door set the Z brake | Both wires switched | One brake. Nothing measures whether it slips, except the daily test |
| Key in DRY prevents the arc | Two separate contacts | One key switch |

A first guess for the required performance level under ISO 13849-1 is **c** for motion and arc: serious injury possible, rare exposure, slow motion that one can avoid. The assessor has to decide this. The achieved level has **not** been calculated. That needs the makers' reliability data and the real switching rates.

The [fault study](24-electrical.md#what-the-fault-study-found) shows that no single wiring or contact fault defeats a stop. Known gaps in it: the door lock as one mechanical part, the brake as one mechanical part, and one unnoticed short in the brake's return wire.

## Before the first arc

- [ ] This assessment reviewed and signed by an independent competent person
- [ ] Electrical first test passed and recorded
- [ ] Stop functions validated with real faults: one contactor blocked, one channel open, one wire bridged
- [ ] Stopping time and sinking of the head measured
- [ ] Light, fume and noise measured
- [ ] Laser class checked against the scanner's label
- [ ] Room, gas and fire rules of the site agreed
- [ ] Operator qualified for this process and instructed on this machine
- [ ] Instructions and warning signs in the operator's language
- [ ] Acceptance test A1 to A12 passed
