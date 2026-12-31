# OpenWeld

**An open MIG welding gantry with laser seam tracking.** One machine: the [Arc One](https://github.com/vishnu-ramasamy/arcResearch) 3-axis gantry, moved by LinuxCNC, with a separate supervisor board that controls the arc.

> [!WARNING]
> **Nothing here has been built or welded.** All results come from simulation or calculation. No safety performance level is claimed. Welding involves lethal voltages, UV radiation, fumes and fire. Live welding is only for a qualified operator, after an independent safety validation. Read [docs/build/06-safety.md](docs/build/06-safety.md).

First weld: a visible V-groove in about 6 mm mild steel, torch vertical.

## Where it stands

| Area | Exists today | Still missing |
|---|---|---|
| Mechanical | Complete design: MIG head with trip coupling, fixture, brake motor, enclosure. Drawings and parts lists | Measurements of the bought parts, cable routing, fume airflow |
| Electrical | Motor controller and encoder wiring map, supervisor circuit, input and test boards | One supervisor board ready to make, one cabinet drawing set, final safety circuit |
| Firmware | Weld supervisor with 55 host tests, encoder and exposure recorder | Review of the MIG start and stop timing, tests on a real board |
| Software | Complete two-pass job with live seam tracking, run on the real LinuxCNC controller with simulated motors | Real scanner driver, first run of the motor card settings |

## Build plan

Work without parts:

1. **Trim** the project to one machine. *Done.*
2. **Gantry welding.** Scan, touch check and two weld passes. PAROL6 is removed. *Done in simulation.*
3. **LinuxCNC.** The complete controller runs the job with simulated motors. The motor card configuration sits beside it and differs only in the driver file. *Done, card settings untested.*
4. **Live tracking.** Corrections during the first pass, arc off if tracking is lost, later passes reuse the corrected path. *Done in simulation.*
5. **Mechanical design.** One torch head, frame, Z brake, motor mounts, fixture and guarding, with drawings and a parts list. *Done on paper, nothing measured.*
6. **Electrical design.** One supervisor board, one cabinet, one wiring set and the safety circuit.
7. **Firmware.** MIG timing, one recorder, and every fault tested on the host.
8. **Virtual acceptance test.** The same scripts later run on the machine.
9. **Second tracking method.** Weave the torch and read the welding current, as a check that does not depend on the scanner.

When parts arrive: measure and enter machine settings, test the cabinet unloaded, run dry with a dummy torch, calibrate and track with no arc, validate safety independently, then weld test pieces.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,tracking,cad]"

pytest                                      # Python tests
make -C firmware/weld_supervisor test       # supervisor firmware on the host
make -C motion test                         # LinuxCNC offset planner

openweld plan     programs/v_groove_100mm.yaml
openweld simulate programs/v_groove_100mm.yaml                  # dry run
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --shift-y 0.6 --heat-y 0.4
```

[How a job runs, what stops it and its known limits](docs/build/01-gantry-welding.md) · [Running it on LinuxCNC](docs/build/02-linuxcnc.md) · [Mechanical design](docs/build/03-mechanical.md)

The simulation needs `cc` and `c++`. The older desktop app also needs `bash tools/build_station.sh`, which downloads and builds a PLC compiler.

## Where things are

| Path | Contents |
|---|---|
| `openweld/` | `weld.py` runs a job. `tracking/live.py` follows the seam. `sim/cell.py` is the simulated machine. |
| `machine/`, `programs/` | Machine settings and weld jobs |
| `motion/` | LinuxCNC components, simulation configuration and C tests |
| `firmware/` | `weld_supervisor/` controls the arc. `latch/` records encoders and exposures. The rest is test equipment. |
| `cad/gantry/` | Mechanical design, drawings and parts lists |
| `cad/arc_one/` | Earlier studies, replaced by `cad/gantry/` |
| `hardware/arc_one/` | Boards, wiring map and cabinet studies |
| `electrical/` | Supervisor circuit, calculations and netlist |
| `tools/` | Simulators, design checks and the desktop app |
| `docs/build/` | Guides. Start with 01, 02, 03 and 06. The others describe earlier Arc One studies. |
| `docs/learn/` | Course written for the earlier PAROL6 arm. The principles still apply. |

## Earlier work

The PAROL6 arm, zero-gap tracking, rotary heads, multipass studies, supplier forms and older dashboards were removed on 2026-12-30. Everything is in the Git tag `archive-2026-12-30`:

```bash
git show archive-2026-12-30:docs/build/39-evidence.md
git checkout archive-2026-12-30 -- docs/build/39-evidence.md   # bring a file back
```

## Licences

| Part | Licence |
|---|---|
| Original software and firmware | Apache-2.0 |
| weldscan algorithms and Arc One reference configuration | MIT and CC0-1.0 respectively |
| Hardware designs (`cad/` designs, `electrical/`) | CERN-OHL-S-2.0 |
| Documentation (`docs/`) | CC-BY-SA-4.0 |
| `motion/`, `third_party/linuxcnc/` | GPL-2.0-only |

Details: [LICENSES.md](LICENSES.md).

## Acknowledgements and attribution

- Josh Kaura, [weldscan](https://github.com/joshkaura/Robotics-Research), MIT. The tracking package uses its laser profile analysis and synthetic generator.

- **Source Robotics / Petar Crnjak**: PAROL6 arm, which earlier versions of OpenWeld were built on.
  [PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm),
  [robot_descriptions](https://github.com/Source-Robotics/robot_descriptions),
  [PAROL6-python-API](https://github.com/PCrnjak/PAROL6-python-API),
  [PAROL-docs](https://github.com/Source-Robotics/PAROL-docs).
- **Vishnu Ramasamy, [arcResearch](https://github.com/vishnu-ramasamy/arcResearch)** (CC0): the Arc One
  WAAM gantry and its published weld logs, used as process and gantry reference.
- **RPI Robotics, [Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM)**:
  reference for multi-sensor WAAM architecture. Read only; it carries no licence, so no code was reused.
- **[hold_and_weld](https://github.com/silanus23/hold_and_weld)**,
  **[abb-welding-vision](https://github.com/ilaya2606/abb-welding-vision)**,
  **[SeamTracking](https://github.com/CSSunYifeng/SeamTracking)**: surveyed for seam extraction,
  vision and seam-tracking approaches.
- **[DIY-Welding-Positioner-ESP32-P4](https://github.com/catorendal-a11y/DIY-Welding-Positioner-ESP32-P4)**
  (MIT): the rotary-axis extension path.
- **[LinuxCNC](https://github.com/LinuxCNC/linuxcnc)**: motion planner sources used in the simulation.
- **[CadQuery](https://github.com/CadQuery/cadquery)**,
  **[schemdraw](https://schemdraw.readthedocs.io)**.
