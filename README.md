# OpenWeld

**An open MIG welding gantry with laser seam tracking.** One machine: the [Arc One](https://github.com/vishnu-ramasamy/arcResearch) 3-axis gantry, moved by LinuxCNC, with a separate supervisor board that controls the arc.

> [!WARNING]
> **Nothing here has been built or welded.** All results come from simulation or calculation. No safety performance level is claimed. Welding involves lethal voltages, UV radiation, fumes and fire. Live welding is only for a qualified operator, after an independent safety validation. Read [docs/build/06-safety.md](docs/build/06-safety.md).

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

1. Read the "confirm before ordering" lists in the [mechanical](docs/build/03-mechanical.md#confirm-before-ordering) and [electrical](docs/build/24-electrical.md#confirm-before-ordering) guides, and ask the suppliers.
2. Order and [assemble](docs/build/04-assembly.md).
3. [Start up and calibrate](docs/build/26-startup.md), step by step, without an arc.
4. Pass the [acceptance test](docs/build/27-acceptance.md), dry.
5. Have the [safety](docs/build/28-risk-assessment.md) validated independently.
6. Weld test pieces with a qualified welder.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,tracking,cad]"

pytest                                      # Python tests
make -C firmware/weld_supervisor test       # supervisor firmware on the host
make -C motion test                         # LinuxCNC offset planner

openweld screen --simulate                                      # operator screen, then open http://127.0.0.1:8080
openweld simulate programs/v_groove_100mm.yaml                  # dry run in the terminal
openweld simulate programs/v_groove_100mm.yaml --mode SIM_ARC --shift-y 0.6 --heat-y 0.4
openweld accept   programs/v_groove_100mm.yaml --simulate --speed 0
```

The simulation needs `cc` and `c++`.

| Guide | |
|---|---|
| [How a job runs](docs/build/01-gantry-welding.md) | What stops it, how accurate it is, known limits |
| [LinuxCNC](docs/build/02-linuxcnc.md) · [Scanner](docs/build/05-scanner.md) | Motion control and laser scanner |
| [Mechanics](docs/build/03-mechanical.md) · [Assembly](docs/build/04-assembly.md) · [Electrics](docs/build/24-electrical.md) | Building it |
| [Startup](docs/build/26-startup.md) · [Acceptance](docs/build/27-acceptance.md) · [Operating](docs/build/25-operator.md) | Using it |
| [Safety](docs/build/06-safety.md) · [Draft risk assessment](docs/build/28-risk-assessment.md) | Read before anything else |

## Where things are

| Path | Contents |
|---|---|
| `openweld/` | `weld.py` runs a job. `tracking/live.py` follows the seam. `station.py` reaches the real or simulated machine. `screen.py`, `calibrate.py` and `accept.py` are the tools around it. |
| `machine/`, `programs/` | Machine settings and weld jobs |
| `motion/` | LinuxCNC components, simulation configuration and C tests |
| `firmware/` | `weld_supervisor/` controls the arc. The rest is test equipment that the machine does not need. |
| `cad/gantry/` | Mechanical design, drawings and parts lists |
| `cad/arc_one/` | Earlier studies, replaced by `cad/gantry/` |
| `hardware/gantry/` | Supervisor board and cabinet, with drawings and lists |
| `hardware/arc_one/` | Earlier board and cabinet studies |
| `electrical/` | Course on the earlier TIG supervisor circuit |
| `tools/` | Earlier simulators and the desktop app with its simulated PLC (needs `tools/build_station.sh`) |
| `docs/build/` | The guides listed above. The other numbers describe earlier Arc One studies. |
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
| Hardware designs (`cad/` designs, `hardware/gantry/`, `electrical/`) | CERN-OHL-S-2.0 |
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
