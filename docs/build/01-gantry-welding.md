# Gantry welding with live seam tracking

This is the main guide for the machine: a 3-axis gantry that scans a V-groove, then welds it while following the seam. **It runs in simulation only.** Nothing has been built or welded. The motion can run on the [full LinuxCNC controller](02-linuxcnc.md) or on a faster simulator. To work with it like an operator, use the [screen](25-operator.md).

## Try it

```bash
openweld plan     programs/v_groove_100mm.yaml
openweld simulate programs/v_groove_100mm.yaml                       # dry run, no arc
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --shift-y 0.6 --heat-y 0.4
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --shift-y 0.6 --no-live      # compare
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --fault seam_hidden@10
```

The simulation needs a source checkout with `cc` and `c++`. It builds what it needs on first use.

## What happens in a job

Before anything moves, the program asks the operator about clamps, wire length, gas and people in the cell.

1. **Scan.** The gantry moves along the joint with the arc off and stores the groove position every millimetre. Gaps up to 10 mm, such as tack welds, are bridged. A longer gap stops the job.
2. **Touch check.** The wire touches the plate beside the seam. If the scanner and the touch disagree by more than 0.8 mm in height, the job stops.
3. **First pass, tracked.** The scanner looks 60 mm ahead of the torch. Each millimetre gets a sideways and height correction before the torch arrives.
4. **Later passes.** They repeat the corrected path of the first pass, raised by the offset in the job. They are not tracked, because a partly filled groove looks different. If the welder has no remote settings, the program waits until the operator has set the new values.
5. **Wire check.** After every pass the touch circuit tells whether the wire is frozen into the weld. If it is, the torch does not move.

**Weave and arc check.** A pass can swing sideways (`weave_mm`, `weave_length_mm`). The program then compares the current on the left and right. If the weld runs to one side, the current becomes uneven, and with `arc_check_a` set the weld stops. This needs no scanner, so it also watches passes that cannot be tracked. In the simulation, a cap pass 1.2 mm off gives 4 to 5 A of difference and a centred one less than 2 A. **The limit for a real arc is unknown.** Weld test pieces and look at the recorded values first.

A dry run does the same with the torch 3 mm above the plate and the touch circuit on, so any contact stops it.

## What stops the weld

Every fault turns the arc off first and then stops the motion. After a process or tracking fault the torch also lifts 25 mm. A wire that is stuck in the plate must be cut by hand first.

| Problem | Reaction |
|---|---|
| Groove not visible for more than 10 mm | Tracking lost |
| Groove clearly visible, but over 0.8 mm away from the trend | Tracking lost, no 10 mm grace |
| No usable scanner frame for 0.5 s | Tracking lost |
| Correction over 3 mm sideways or 2 mm in height | Tracking lost |
| Motor does not follow, or an axis reaches its limit | Motion stops, no lift |
| Arc lost, E-stop, door, key, gas, fume extraction, torch collision, motion controller off | Supervisor firmware cuts the arc itself |
| Wire stuck in the plate while welding (current without voltage) | Supervisor cuts the arc |
| Arc does not stop with the trigger, or a relay does not follow | Supervisor also cuts the welder's mains |
| Weave runs uneven, if a limit is set | Program stops |
| This program freezes | Motion stops after 0.1 s. The supervisor cuts the arc after 0.3 s. |

Two parts do not depend on the main program: [ow_seam.h](../../motion/linuxcnc/ow_seam.h) runs in the motion controller every millisecond, and the [supervisor firmware](../../firmware/weld_supervisor/PROTOCOL.md) controls the arc. Neither is a certified safety function. See [safety](06-safety.md).

## How good is it in simulation

Twenty random plates with position errors, waviness, tilt, movement after the scan and drift while welding:

- The first pass stayed within 0.40 mm sideways and 0.35 mm in height at its worst point.
- In a direct comparison with a 0.7 mm shift, following the scan alone left more than 0.6 mm average error. Live tracking left less than 0.15 mm.

What is real here: LinuxCNC's offset planner, the correction code and the supervisor firmware. What is a simple model: the plate, the scanner image, the arc and the motor response. The numbers say nothing about real arc glare, spatter, heat distortion or weld quality.

## Known limits

- **Sideways scanner calibration is critical.** If the scanner is mounted 0.7 mm off to the side, every weld is 0.7 mm off. The touch check covers height only. The [calibration](26-startup.md#4-scanner) finds it, so do it after every change to the head.
- **Heat movement behind the scanner is missed.** The plate can still move during the 12 s between the scanner and the torch. A shorter distance between them would help.
- **The cap pass drifts more** than the root, because it is not tracked. The arc check can stop a bad one, but it does not steer.
- **Straight seams along X only**, with up to about 6° of sideways slope.
- **Only V-grooves** with both plate surfaces visible, up to about 16 mm wide and 6 mm deep.

## Settings

| File | Contents |
|---|---|
| [machine/arc_one.yaml](../../machine/arc_one.yaml) | Travel, speeds, scanner position, tracking limits and welder. Lists what has been measured on the real machine, which is nothing yet. |
| [programs/v_groove_100mm.yaml](../../programs/v_groove_100mm.yaml) | Joint, passes and seam position |

The welding values are starting points for a qualified welder. They are not a qualified procedure.
