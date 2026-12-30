# OpenWeld

**An open MIG welding gantry with laser seam tracking.** One machine: the [Arc One](https://github.com/vishnu-ramasamy/arcResearch) 3-axis gantry, moved by LinuxCNC, with a separate supervisor board that controls the arc.

> [!WARNING]
> **Nothing here has been built or welded.** All results come from simulation or calculation. No safety performance level is claimed. Welding involves lethal voltages, UV radiation, fumes and fire. Live welding is only for a qualified operator, after an independent safety validation. Read [docs/build/06-safety.md](docs/build/06-safety.md).

First weld: a visible V-groove in about 6 mm mild steel, torch vertical.

## Where it stands

| Area | Exists today | Still missing |
|---|---|---|
| Mechanical | Torch head study (T30), scanner mount, fixture, frame stiffness model | MIG torch clamp, brake for the vertical axis, confirmed screws and frame lengths, released drawings |
| Electrical | Motor controller and encoder wiring map, supervisor circuit, input and test boards | One supervisor board ready to make, one cabinet drawing set, final safety circuit |
| Firmware | Weld supervisor with 55 host tests, encoder and exposure recorder | MIG start and stop sequence, tests on a real board |
| Software | Seam tracking, simulated closed loop, welding sequence (PAROL6 only) | Welding sequence on the gantry, LinuxCNC hardware configuration, tracking during the weld |

## Build plan

Work without parts, in this order:

1. **Trim** the project to one machine. *Done on this branch.*
2. **Gantry welding.** Move the welding sequence from PAROL6 to the gantry, then remove PAROL6.
3. **LinuxCNC.** Run the real controller in simulation, with the hardware configuration beside it. Only the driver file should differ. The simulated Siemens PLC goes once this replaces it.
4. **Tracking during the weld.** One tracking method, limited corrections, arc off if tracking is lost.
5. **Mechanical design.** One torch head, frame, vertical-axis brake, motor mounts, fixture and guarding, with drawings and a parts list.
6. **Electrical design.** One supervisor board, one cabinet, one wiring set and the safety circuit.
7. **Firmware.** MIG sequence, one recorder, and every fault tested on the host.
8. **Virtual acceptance test.** The same scripts later run on the machine.

When parts arrive: measure and enter machine settings, test the cabinet unloaded, run dry with a dummy torch, calibrate and track with no arc, validate safety independently, then weld test pieces.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,tracking,cad]"

pytest                                      # Python tests
make -C firmware/weld_supervisor test       # supervisor firmware on the host
make -C motion test                         # LinuxCNC offset planner

openweld track demo --out tracking_runs/example
```

The closed-loop simulation and desktop app also need `bash tools/build_station.sh`, which downloads and builds a PLC compiler.

## Where things are

| Path | Contents |
|---|---|
| `openweld/` | Python package: welding sequence, weld procedure, calibration, `tracking/` for the seam tracker |
| `motion/` | LinuxCNC components, simulation configuration and C tests |
| `firmware/` | `weld_supervisor/` controls the arc. `latch/` records encoders and exposures. The rest is test equipment. |
| `cad/arc_one/` | Gantry head, fixture and frame. The other files in `cad/` are for PAROL6. |
| `hardware/arc_one/` | Boards, wiring map and cabinet studies |
| `electrical/` | Supervisor circuit, calculations and netlist |
| `tools/` | Simulators, design checks and the desktop app |
| `docs/build/` | Guides. 07 to 35 cover Arc One, 00 to 05 still describe the PAROL6 cell. |
| `docs/learn/` | Course on welding, mechanics, electronics and control |

PAROL6 code, CAD and guides stay until step 2 replaces them.

## Earlier work

Zero-gap tracking, rotary heads, multipass studies, supplier forms and older dashboards were removed on 2026-12-30. Everything is in the Git tag `archive-2026-12-30`:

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
| `third_party/parol6_description/` | CC-BY-4.0, © Source Robotics (modified: meshes removed, tool hook added) |

Details: [LICENSES.md](LICENSES.md). The PAROL6 Python API (GPL-3.0) is not included; it is installed
separately.

## Acknowledgements and attribution

- Josh Kaura, [weldscan](https://github.com/joshkaura/Robotics-Research), MIT. The tracking package uses its laser profile analysis and synthetic generator.

- **Source Robotics / Petar Crnjak**: PAROL6 arm, firmware, Python API, documentation and the
  robot_descriptions models that OpenWeld's kinematics, dynamics and limits are built on.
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
- **[MuJoCo](https://github.com/google-deepmind/mujoco)**, **[CadQuery](https://github.com/CadQuery/cadquery)**,
  **[schemdraw](https://schemdraw.readthedocs.io)**.
