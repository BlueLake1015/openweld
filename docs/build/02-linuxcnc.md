# LinuxCNC on the gantry

LinuxCNC moves the gantry. The [welding program](01-gantry-welding.md) tells it where to go and sends seam corrections. **It has only run with simulated motors.** The real card settings have never been tried.

## Try it

```bash
tools/build_linuxcnc.sh        # once, a few minutes, stays inside build/linuxcnc
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --controller linuxcnc
```

This runs the complete LinuxCNC 2.9.9 controller in real time, so a 100 mm job takes about three minutes. Without `--controller linuxcnc` you get the fast simulator, which takes a few seconds and gives nearly the same result.

The build script unpacks a few packages in the build folder and installs nothing. LinuxCNC then runs as an ordinary user, without network and without hardware access. Do not start it as root by hand: it would take real-time priority and open hardware ports.

## How it fits together

| File | Role |
|---|---|
| [machine/arc_one.yaml](../../machine/arc_one.yaml) | The only place for limits, speeds and scales |
| [linuxcnc_config.py](../../openweld/io/linuxcnc_config.py) | Writes the INI file from it |
| [core.hal](../../motion/gantry/core.hal) | Shared by simulation and hardware |
| [sim.hal](../../motion/gantry/sim.hal) or [mesa.hal](../../motion/gantry/mesa.hal) | The only part that differs |
| [ow_seam.comp](../../motion/linuxcnc/ow_seam.comp) | Applies corrections every millisecond and stops the motion on a fault |
| [linuxcnc.py](../../openweld/io/linuxcnc.py) | Driver used by the welding program |

## What was checked

On the real controller with simulated motors: homing with two Y motors, a two-pass weld, a dry run, and nine faults. When the welding program freezes, LinuxCNC stops the motion after 0.1 s by itself and the supervisor cuts the arc after 0.3 s.

For the real card, only this was checked: every pin name exists in the 2.9.9 driver, and the file loads against a stand-in with the same pins. A stand-in cannot show wrong wiring, wrong signs or bad tuning.

## Before the real gantry

`openweld config --hardware --out DIR` writes the real configuration, but only after the axes, screws and stops are marked as measured in the machine file. Then, in this order:

1. Install LinuxCNC from its own installer image on the control PC. The simulation build is not for this.
2. Confirm every input and output number in `mesa.hal` against the cabinet drawings.
3. With motors disconnected: check that switches, E-stop status and the card's watchdog behave.
4. With motors connected and no torch: check directions and scales one axis at a time, then home, then tune.
5. Survey the home switches. Their 1 mm distance to the travel limits is an assumption.
6. Measure the delay between a scanner exposure and the matching position. Simulated exposures use the same clock as the motion, so this is not tested at all.

**LinuxCNC is not a safety system.** The safety relay must remove drive power and hold the Z axis without it. See [safety](06-safety.md).
