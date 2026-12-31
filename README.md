# OpenWeld

**An open MIG welding gantry with laser seam tracking.** One machine: the [Arc One](https://github.com/vishnu-ramasamy/arcResearch) 3-axis gantry, moved by LinuxCNC, with a separate supervisor board that controls the arc.

> [!WARNING]
> **Nothing here has been built or welded.** All results come from simulation or calculation. No safety performance level is claimed. Welding involves lethal voltages, UV radiation, fumes and fire. Live welding is only for a qualified operator, after an independent safety validation. Read [docs/safety.md](docs/safety.md).

First weld: a visible V-groove in about 6 mm mild steel, torch vertical.

## Where it stands

The work that needs no parts is done, except one comparison of the scanner driver with the maker's own library. **What exists is a design that works in simulation, not a machine.**

| Area | Exists | Only real parts can settle |
|---|---|---|
| Mechanical | Torch head with trip coupling, fixture, enclosure, cable routes, fume airflow. Drawings, parts lists, assembly guide | Real sizes of bought parts, stiffness, fit |
| Electrical | Supervisor board with production files, complete cabinet circuit, study of 145 single faults | First power-up, interference from the arc |
| Firmware | Weld supervisor for MIG with 65 host tests, compiles for the real Pico | Behaviour on a real board |
| Software | Two-pass job with live tracking on LinuxCNC, scanner driver, operator screen, calibration, acceptance test | Tuning, real scanner data in arc light |
| Safety | Two-channel stop circuit, draft risk assessment | Independent validation |
| Welding | Starting values only | Weld quality, procedure qualification |

## From here to a weld

1. Read the "confirm before ordering" lists in the [mechanical](docs/mechanical.md#confirm-before-ordering) and [electrical](docs/electrical.md#confirm-before-ordering) guides, and ask the suppliers.
2. Order and [assemble](docs/assembly.md).
3. [Start up and calibrate](docs/startup.md), step by step, without an arc.
4. Pass the [acceptance test](docs/acceptance.md), dry.
5. Have the [safety](docs/risk-assessment.md) validated independently.
6. Weld test pieces with a qualified welder.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,cad]"

pytest                                      # Python tests
make -C firmware/weld_supervisor test       # supervisor firmware on the host
make -C motion test                         # seam corrections on LinuxCNC's planner

openweld screen --simulate                    # operator screen, then open http://127.0.0.1:8080
openweld simulate jobs/v_groove_100mm.yaml    # dry run in the terminal
openweld simulate jobs/v_groove_100mm.yaml --mode SIM_ARC --shift-y 0.6 --heat-y 0.4
openweld accept   jobs/v_groove_100mm.yaml --simulate --speed 0
```

The simulation needs `cc` and `c++`.

All guides are listed in [docs](docs/README.md). Read [Safety](docs/safety.md) before anything else.

## Where things are

| Path | Contents |
|---|---|
| `openweld/` | The program. `weld.py` runs a job, `station.py` reaches the real or simulated machine, `screen.py`, `calibrate.py` and `accept.py` are the tools around it |
| `openweld/tracking/` | Finds the groove and follows the seam |
| `openweld/io/`, `openweld/sim/` | Drivers for the real devices, and their simulated versions |
| `machine/`, `jobs/` | Machine settings and weld jobs. These are the files you edit |
| `motion/` | What runs on LinuxCNC, and a small simulator of it |
| `firmware/weld_supervisor/` | Program of the supervisor board, which controls the arc |
| `hardware/mechanical/` | Mechanical design. Drawings, STEP and DXF files and lists are in `out/` |
| `hardware/board/` | Supervisor board. KiCad project and production files are in `OW-WS1/` |
| `hardware/cabinet/` | Cabinet circuit and fault study. Drawings and lists are in `out/` |
| `docs/` | Guides, pictures and earlier background studies |
| `tests/`, `tools/` | Python tests, LinuxCNC build, download of the original Arc One model |
| `third_party/` | LinuxCNC's planner sources, and the downloaded Arc One model |

Temporary files go to `build/` and weld records to `records/`. Neither is in Git.

## Earlier work

The PAROL6 arm and its robot course, the TIG supervisor circuit and its course, the first tracking experiments, rotary heads, the desktop app with its simulated PLC, the passive recorders and the first Arc One design studies are gone from the current version. They are in the Git history:

```bash
git show 175a90e:docs/learn/00-roadmap.md
git checkout 175a90e -- docs/learn   # bring files back
```

## Licences

| Part | Licence |
|---|---|
| Original software and firmware | Apache-2.0 |
| Hardware designs (`hardware/`) | CERN-OHL-S-2.0 |
| Documentation (`docs/`) | CC-BY-SA-4.0 |
| `motion/`, `third_party/linuxcnc/` | GPL-2.0-only |

Details: [LICENSES.md](LICENSES.md).

## Acknowledgements and attribution

- Josh Kaura, [weldscan](https://github.com/joshkaura/Robotics-Research), MIT. Earlier versions used its laser profile analysis.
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
- **[CadQuery](https://github.com/CadQuery/cadquery)**: the mechanical design is written with it.
