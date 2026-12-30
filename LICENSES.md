# Licences

The following third-party exceptions take precedence over the licence of a parent directory.

| Path | Licence | Notes |
|---|---|---|
| `openweld/tracking/_weldscan/{profiles,synthetic}.py` | MIT | Unmodified from [Josh Kaura, weldscan](https://github.com/joshkaura/Robotics-Research/tree/d7f525d8baf1b440f93126b8ea34fb955e338529/src/weldscan). [Copyright and licence](openweld/tracking/_weldscan/LICENSE). |
| `openweld/tracking/arc_one_config.g.txt` | CC0-1.0 | Unmodified [Arc One configuration](https://github.com/vishnu-ramasamy/arcResearch/blob/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/repRapFiles/config.g) from Vishnu Ramasamy. [Terms](openweld/tracking/ARCONELICENSE). |
| `motion/`, `third_party/linuxcnc/` | GPL-2.0-only | Standalone simulator and component. [LinuxCNC v2.9.4](https://github.com/LinuxCNC/linuxcnc/tree/b8ccac8f835c0610233fdf799255c63f2b9738ac/src/emc/motion) axis and simple_tp sources are unmodified. [Terms](third_party/linuxcnc/COPYING.more). The Python reporting tool runs a separate process. |
| `third_party/scancontrol/` | Apache-2.0 | Unmodified packages, README and [licence](third_party/scancontrol/LICENSE) from [SAM XL](https://github.com/sam-xl/scancontrol/tree/bd3d6a4157977b28b0a7050e1004553c412e7c76). Vendor SDK excluded. |
| `hardware/arc_one/pilot/` | CERN-OHL-S-2.0 | OpenWeld electronics and interface study. Generator and checker code is Apache-2.0. [Duet connector references](hardware/arc_one/pilot/cabinet/README.md) retain their upstream terms. |
| `hardware/arc_one/cell/`, `hardware/arc_one/variants/OW-LAT330/` | CERN-OHL-S-2.0 | Original board designs and plots. Python generators and tests are Apache-2.0. |
| `cad/arc_one/cell/`, `cad/arc_one/station/`, `cad/arc_one/drivetrain/`, `cad/arc_one/bench/`, `cad/arc_one/conversion/` | CERN-OHL-S-2.0 for OpenWeld parts | Original Arc One geometry remains CC0 from [Vishnu Ramasamy](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne). |
| `integrations/scancontrol/` | Apache-2.0 | OpenWeld change to the pinned SAM XL callback plus a test fixture. Upstream conditions in [LICENSE](third_party/scancontrol/LICENSE). |
| `firmware/process_sim/`, `firmware/pattern/`, `firmware/latch/` | Apache-2.0 | Original source. MatIEC, its generated code, and Pico SDK are external. |
| `external/matiec/` in optional distribution archives | Upstream licences | Unmodified [MatIEC dd35fae](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b) compiler source with COPYING and per-file notices. Built locally and kept separate from the Python desk and motion simulator. |
| `firmware/supervisor_bench/` | Apache-2.0 | SDK and TinyUSB dependencies are external. |
| `firmware/monitor/`, `firmware/recorder/` | Apache-2.0 | Original USB monitor and passive recorder sources. Pico SDK and TinyUSB dependencies are external. |
| `cad/arc_one/out/sensor-fit-*.step` | CERN-OHL-S-2.0 for OpenWeld parts | Reference carriage parts from [Arc One](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne) remain CC0. |
| `hardware/arc_one/electrical/` | Separate upstream licences | TaktFlow input board, plus [notes and terms for eight projects](hardware/arc_one/electrical/README.md) that are linked but no longer included · [File manifest](hardware/arc_one/electrical/sources.json). CAD exports follow their project licences. OpenWeld review and feedback mapping are CC BY-SA 4.0. |
| `hardware/arc_one/sources/` | Separate upstream licences | Optional local source exports. [Versions and terms](hardware/arc_one/README.md). |
| `openweld/`, `tools/`, `tests/`, `programs/`, `pyproject.toml` | Apache-2.0 | Original software. Permissive so it can be reused in other robots; GPL-3.0-compatible when combined with the PAROL6 Python API. |
| `firmware/weld_supervisor/` (own sources) | Apache-2.0 | SPDX headers in each file |
| `cad/` designs and generated outputs (`cad/out/`, `cad/params*.json`) | CERN-OHL-S-2.0 | Hardware that mates with PAROL6 (itself CERN-OHL-S-2.0). The generator scripts are Apache-2.0 (see their headers). |
| `electrical/` (drawings, documentation, `design_calcs.py`, `make_schematics.py`) | CERN-OHL-S-2.0 | Per the SPDX headers. The PC client `openweld/io/supervisor.py` is Apache-2.0. |
| `cad/vendor/parol6/` | CERN-OHL-S-2.0, © Source Robotics | Unmodified PAROL6 part files from [PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm) (`bfa5555`), used as mating references and for the reused pneumatic-gripper holder |
| `docs/` | CC-BY-SA-4.0 | Quotes facts and figures from the PAROL docs (CC-BY-SA-4.0), with attribution |
| `third_party/parol6_description/` | CC-BY-4.0, © Source Robotics | From [robot_descriptions](https://github.com/Source-Robotics/robot_descriptions) v3.1.0 (`6b1c1de`). **Changes:** `parol6_dynamics.xml` is derived by `tools/make_dynamics_model.py` (mesh assets and mesh geoms removed, a `tool_mount` body added). The URDF and MJCF are unmodified copies. Licence text: `LICENSE-CC-BY-4.0`. |

## Not included (install separately)

| Component | Licence | How OpenWeld uses it |
|---|---|---|
| [PAROL6-python-API](https://github.com/PCrnjak/PAROL6-python-API) | GPL-3.0 | Imported at run time by `openweld/io/parol6_backend.py` (`pip install git+https://github.com/PCrnjak/PAROL6-python-API`). If you distribute OpenWeld *together with* it, GPL-3.0 governs the combined work. |
| PAROL6 hardware and firmware ([PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm)) | CERN-OHL-S-2.0 (hardware), GPL-3.0 (firmware) | Built and flashed per its own instructions; the official pneumatic-gripper holder STL is printed unmodified for the torch holder |
| MuJoCo, NumPy, SciPy, pandas, scikit-learn, Matplotlib, CadQuery, schemdraw, PyYAML, pyserial | Their own (Apache-2.0, BSD, LGPL/Apache, MIT …) | Python dependencies |

## Attribution text for the vendored models

> PAROL6 robot model by Source Robotics, https://github.com/Source-Robotics/robot_descriptions,
> licensed under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/.
> Changes: meshes removed and a tool-mount body added (third_party/parol6_description/parol6_dynamics.xml).
