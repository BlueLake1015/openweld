# Arc One reference hardware and sources

See [the pilot package](../../docs/build/09-arc-one-pilot.md) for the sensor mount, feedback monitor, recorded interfaces and remaining engineering work.

The [electrical package](electrical/README.md) contains editable boards for I/O, TIG control, camera and laser switching, plus wiring references and the results of design checks. These files are included directly in the project. The fetch script below covers the original gantry, motion controller and tracking sources.

The [tracking simulator](../../docs/build/07-arc-one-tracking.md) targets the Cartesian layout in Arc One. Run `python tools/fetch_arc_one.py` from the repository root with Git installed to populate `hardware/arc_one/sources/` (about 191 MiB). These separate upstream exports are ignored by Git. Each has a SOURCE_REVISION file. The script verifies the STEP archive integrity and checks the packaged configuration and two Python modules against the exports. Existing directories are reused. It never flashes or operates a controller.

| Local path under sources/ | What is included | Upstream revision and terms |
|---|---|---|
| `arcResearch/arcOne/` | SolidWorks parts and assemblies, zipped STEP, upstream configuration and homing files | [Arc One 6e87e99](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne) · CC0-1.0 |
| `Duet3-Mainboard-6HC/Duet3_Mainboard_6HC_v1.02/` | KiCad project in CAD/, schematic, PCB, interactive BOM, STEP | [Duet3D e19bf75](https://github.com/Duet3D/Duet3-Mainboard-6HC/tree/e19bf75ebb6a777963d69182e72e1b582f9c334d/Duet3_Mainboard_6HC_v1.02) · [CERN-OHL-W v2 or later plus Duet3D attribution and logo terms](https://github.com/Duet3D/Duet3-Mainboard-6HC/blob/e19bf75ebb6a777963d69182e72e1b582f9c334d/LICENSE) |
| `RepRapFirmware/` | Controller source tree, including src/Config/Pins_Duet3_MB6HC.h | [3.5.4, 0690b44](https://github.com/Duet3D/RepRapFirmware/tree/0690b443365cab95abfb03db182718df672b3c5c) · GPLv3, see upstream README for processor restrictions on supporting components |
| `Robotics-Research/` | weldscan source and sample profiles | [d7f525d](https://github.com/joshkaura/Robotics-Research/tree/d7f525d8baf1b440f93126b8ea34fb955e338529) · MIT |

The simulator reads the pinned configuration as text. It uses M208 travel limits, M92 step scales, M203 speed limits and the M201 Y acceleration limit. The controller source is an upstream reference. Version 3.5.4 matches the configuration tool version. The precise build flashed in the [Arc One experiment](https://doi.org/10.1016/j.mfglet.2026.07.020) is unknown. A local CAD import found 1,257 solid instances. No fit, electrical or fabrication validation was performed.

**Do not install these reference files as a commissioned cell configuration.** They include machine-specific pin assignments, homing instructions and welder control. There is no integrated scanner, tested firmware adapter, gantry-specific safety circuit or verified power-source interface here. The supervisor design for PAROL6 has not been validated on this equipment. The upstream controller is separate from the Python simulator and has not been compiled or flashed as part of this integration.
