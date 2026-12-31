# Motion

Everything that runs on LinuxCNC, and a small simulator of it. The guide is [LinuxCNC on the gantry](../docs/linuxcnc.md).

| Path | Contents |
|---|---|
| `hal/` | LinuxCNC wiring files: `core.hal` for both, `sim.hal` for simulated motors, `mesa.hal` for the real card |
| `components/` | `ow_seam` applies the seam corrections every millisecond and stops the motion on a fault. `ow_axis` is a simulated motor |
| `sim/` | Fast simulator of the gantry, used by `openweld simulate`, and the tests of `ow_seam` |

`make -C motion test` builds the simulator and runs the tests. It needs a C compiler, not LinuxCNC.

The simulator contains LinuxCNC's own [planner sources](../third_party/linuxcnc/), so everything in this folder is GPL-2.0-only. See [licence and attribution](../third_party/linuxcnc/COPYING.more).
