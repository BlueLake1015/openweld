# Licences

The following third-party exceptions take precedence over the licence of a parent directory.

| Path | Licence | Notes |
|---|---|---|
| `motion/`, `third_party/linuxcnc/` | GPL-2.0-only | Standalone simulator and component. [LinuxCNC v2.9.4](https://github.com/LinuxCNC/linuxcnc/tree/b8ccac8f835c0610233fdf799255c63f2b9738ac/src/emc/motion) axis and simple_tp sources are unmodified. [Terms](third_party/linuxcnc/COPYING.more). The Python simulation runs it as a separate process. |
| `hardware/gantry/` | CERN-OHL-S-2.0 | Supervisor board and cabinet, original work. Generators are Apache-2.0. Symbols and footprints come from the KiCad library (CC-BY-SA 4.0 with its design exception). |
| `cad/gantry/` | CERN-OHL-S-2.0 for the designs, Apache-2.0 for the Python files | `arc_one_solids.csv` and `out/original.csv` list parts of the CC0 [Arc One](https://github.com/vishnu-ramasamy/arcResearch) model. Dimensions of bought parts come from their makers' data sheets. |
| `integrations/scancontrol/` | Apache-2.0 | Original stand-in for the scanner maker's library, written from its documentation. |
| `hardware/arc_one/sources/` (downloaded, not in Git) | CC0-1.0 | The original Arc One model, fetched by `tools/fetch_arc_one.py`. |
| `openweld/`, `tools/`, `tests/`, `programs/`, `pyproject.toml` | Apache-2.0 | Original software. Permissive so it can be reused in other robots. |
| `firmware/weld_supervisor/` (own sources) | Apache-2.0 | SPDX headers in each file |
| `docs/` | CC-BY-SA-4.0 | Quotes facts and figures from the PAROL docs (CC-BY-SA-4.0), with attribution |

## Not included (install separately)

| Component | Licence | How OpenWeld uses it |
|---|---|---|
| [LinuxCNC 2.9.9](https://github.com/LinuxCNC/linuxcnc) | GPL-2.0, parts LGPL | Downloaded and built locally by `tools/build_linuxcnc.sh`. `openweld/io/linuxcnc.py` imports its Python modules at run time. Apache-2.0 and GPL-2.0-only are generally considered incompatible, so get advice before distributing the two together. |
| NumPy, SciPy, Matplotlib, CadQuery, Shapely, PyYAML, pyserial | Their own (Apache-2.0, BSD, LGPL/Apache, MIT …) | Python dependencies |
