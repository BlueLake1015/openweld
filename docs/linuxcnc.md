# LinuxCNC on the gantry

LinuxCNC moves the gantry. The [welding program](how-a-job-runs.md) tells it where to go and sends seam corrections. **It has only run with simulated motors.** The real card settings have never been tried.

## Try it

```bash
tools/build_linuxcnc.sh    # once, a few minutes, stays inside build/linuxcnc
openweld simulate jobs/v_groove_100mm.yaml --mode SIM_ARC --controller linuxcnc
```

This runs the complete LinuxCNC 2.9.9 controller in real time, so a 100 mm job takes about three minutes. Without `--controller linuxcnc` you get the fast simulator, which takes a few seconds and gives nearly the same result.

The build script unpacks a few packages in the build folder and installs nothing. LinuxCNC then runs as an ordinary user, without network and without hardware access. Do not start it as root by hand: it would take real-time priority and open hardware ports.

Run it on a computer that is not busy. If the welding program gets no processor time for 0.1 s, LinuxCNC stops the motion and reports `SEAM_HOST`. That is the watchdog doing its job, and the reason why nothing else should run on the real control PC.

## How it fits together

| File | Role |
|---|---|
| [machine/arc_one.yaml](../machine/arc_one.yaml) | The only place for limits, speeds and scales |
| [linuxcnc_config.py](../openweld/io/linuxcnc_config.py) | Writes the INI file from it |
| [core.hal](../motion/hal/core.hal) | Shared by simulation and hardware |
| [sim.hal](../motion/hal/sim.hal) or [mesa.hal](../motion/hal/mesa.hal) | The only part that differs |
| [ow_seam.comp](../motion/components/ow_seam.comp) | Applies corrections every millisecond and stops the motion on a fault |
| [linuxcnc.py](../openweld/io/linuxcnc.py) | Driver used by the welding program |

## What was checked

On the real controller with simulated motors: homing with two Y motors, a two-pass weld, a weaving pass, a dry run, nine faults and the whole [acceptance test](acceptance.md). When the welding program freezes, LinuxCNC stops the motion after 0.1 s by itself and the supervisor cuts the arc after 0.3 s.

For the real card, only this was checked: every pin name exists in the 2.9.9 driver, the terminals match the [cabinet drawings](electrical.md), and the file loads against a stand-in with the same pins. LinuxCNC leaves E-stop only when the safe supply, the motor contactors, the torch coupling and the safety relay all agree. A stand-in cannot show wrong wiring, wrong signs or bad tuning.

## Before the real gantry

`openweld config --hardware --out DIR` writes the real configuration, but only after the axes, screws and stops are marked as measured in the machine file. Then, in this order:

1. Install LinuxCNC from its own installer image on the control PC. The simulation build is not for this.
2. Follow the [startup guide](startup.md). It covers wiring checks, directions, scales, homing, tuning and the brake.
3. Survey the home switches. Their 1 mm distance to the travel limits is an assumption.

**LinuxCNC is not a safety system.** The safety relay must remove drive power and hold the Z axis without it. See [safety](safety.md).
