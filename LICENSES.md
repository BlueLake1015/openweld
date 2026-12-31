# Licences

The following third-party exceptions take precedence over the licence of a parent directory.

| Path | Licence | Notes |
|---|---|---|
| `openweld/tracking/_weldscan/{profiles,synthetic}.py` | MIT | Unmodified from [Josh Kaura, weldscan](https://github.com/joshkaura/Robotics-Research/tree/d7f525d8baf1b440f93126b8ea34fb955e338529/src/weldscan). [Copyright and licence](openweld/tracking/_weldscan/LICENSE). |
| `openweld/tracking/arc_one_config.g.txt` | CC0-1.0 | Unmodified [Arc One configuration](https://github.com/vishnu-ramasamy/arcResearch/blob/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/repRapFiles/config.g) from Vishnu Ramasamy. [Terms](openweld/tracking/ARCONELICENSE). |
| `motion/`, `third_party/linuxcnc/` | GPL-2.0-only | Standalone simulator and component. [LinuxCNC v2.9.4](https://github.com/LinuxCNC/linuxcnc/tree/b8ccac8f835c0610233fdf799255c63f2b9738ac/src/emc/motion) axis and simple_tp sources are unmodified. [Terms](third_party/linuxcnc/COPYING.more). The Python reporting tool runs a separate process. |
| `third_party/scancontrol/` | Apache-2.0 | Unmodified packages, README and [licence](third_party/scancontrol/LICENSE) from [SAM XL](https://github.com/sam-xl/scancontrol/tree/bd3d6a4157977b28b0a7050e1004553c412e7c76). Vendor SDK excluded. |
| `hardware/gantry/` | CERN-OHL-S-2.0 | Supervisor board and cabinet, original work. Generators are Apache-2.0. Symbols and footprints come from the KiCad library (CC-BY-SA 4.0 with its design exception). |
| `cad/gantry/` | CERN-OHL-S-2.0 for the designs, Apache-2.0 for the Python files | `arc_one_solids.csv` and `out/original.csv` list parts of the CC0 [Arc One](https://github.com/vishnu-ramasamy/arcResearch) model. Dimensions of bought parts come from their makers' data sheets. |
| `integrations/scancontrol/` | Apache-2.0 | OpenWeld change to the pinned SAM XL callback plus a test fixture. Upstream conditions in [LICENSE](third_party/scancontrol/LICENSE). |
| `hardware/arc_one/sources/` (downloaded, not in Git) | Separate upstream licences | The original Arc One model (CC0) and weldscan sample data (MIT), fetched by `tools/fetch_arc_one.py`. |
| `openweld/`, `tools/`, `tests/`, `programs/`, `pyproject.toml` | Apache-2.0 | Original software. Permissive so it can be reused in other robots. |
| `firmware/weld_supervisor/` (own sources) | Apache-2.0 | SPDX headers in each file |
| `electrical/` (drawings, documentation, `design_calcs.py`, `make_schematics.py`) | CERN-OHL-S-2.0 | Per the SPDX headers. The PC client `openweld/io/supervisor.py` is Apache-2.0. |
| `docs/` | CC-BY-SA-4.0 | Quotes facts and figures from the PAROL docs (CC-BY-SA-4.0), with attribution |

## Not included (install separately)

| Component | Licence | How OpenWeld uses it |
|---|---|---|
| [LinuxCNC 2.9.9](https://github.com/LinuxCNC/linuxcnc) | GPL-2.0, parts LGPL | Downloaded and built locally by `tools/build_linuxcnc.sh`. `openweld/io/linuxcnc.py` imports its Python modules at run time. Apache-2.0 and GPL-2.0-only are generally considered incompatible, so get advice before distributing the two together. |
| NumPy, SciPy, pandas, scikit-learn, Matplotlib, CadQuery, schemdraw, PyYAML, pyserial | Their own (Apache-2.0, BSD, LGPL/Apache, MIT …) | Python dependencies |
