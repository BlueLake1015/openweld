# Choosing an open-source foundation for a welding robot

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

Research report, 2026-12-20. Every repository fact below comes from the GitHub REST API (`gh api`), a
shallow clone of the repository, or the project's own documentation, all read on 2026-12-20 unless
another date is given. Commit hashes are the heads that were inspected.

## Product hardware follow-up

2026-12-21 · **[Arc One](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne) is a hardware reference only.** Its public release lacks the required pre-weld seam measurement and live lateral correction. See the [combined tracking and hardware audit](tracking_audit/README.md) for the selection decision. The existing OpenWeld implementation still targets PAROL6.

The [October 2026 paper](https://doi.org/10.1016/j.mfglet.2026.07.020) identifies the Duet 3 6HC v1.02 and RepRapFirmware 3.5. That makes it possible to match the machine to its controller sources across repositories. The authors report a 14 lb 316LSi stainless steel deposition and 50 returns to a reference point per axis. The measured position ranges were 0.04 mm on X and Y and 0.03 mm on Z. Those measurements cover one reference point per axis. They do not measure lateral tracking error during welding.

| What to inspect | Source and verification |
|---|---|
| Editable mechanics | [SolidWorks files](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/fullAssemblyCAD) include 66 parts and 14 assemblies. The [full STEP archive](https://github.com/vishnu-ramasamy/arcResearch/blob/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/arcOneFullAssembly.STEP.zip) passed an archive integrity check and contains a 64,252,748-byte STEP AP203 assembly. [Arc One licence](https://github.com/vishnu-ramasamy/arcResearch/blob/6e87e99f68eec3e647680a003c3d60d1aa33c143/LICENSE) is CC0-1.0. |
| Motion controller | [Duet 3 6HC v1.02](https://github.com/Duet3D/Duet3-Mainboard-6HC/tree/e19bf75ebb6a777963d69182e72e1b582f9c334d/Duet3_Mainboard_6HC_v1.02) includes the KiCad project, eight schematic sheets, PCB layout, interactive BOM and STEP. Both main KiCad title blocks say 1.02. [Duet3D's licence](https://github.com/Duet3D/Duet3-Mainboard-6HC/blob/e19bf75ebb6a777963d69182e72e1b582f9c334d/LICENSE) specifies CERN-OHL-W v2 or later plus PCB and packaging attribution and logo restrictions for reproductions and modifications. |
| Firmware | [RepRapFirmware 3.5.4 source](https://github.com/Duet3D/RepRapFirmware/tree/3.5.4) includes the [6HC pin map](https://github.com/Duet3D/RepRapFirmware/blob/3.5.4/src/Config/Pins_Duet3_MB6HC.h). The machine's [configuration and homing files](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/repRapFiles) identify configuration tool 3.5.4. The exact flashed build was not established. Review the [GPLv3 and processor-specific dependency terms](https://github.com/Duet3D/RepRapFirmware#readme) before porting or distributing. |
| Physical process evidence | [Deposition program and data](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/initialPrint) and [rotary assembly, weld log and timelapse](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/rotaryAxis). The example G-code commands welder output. Treat it as a live machine program. |

**Product gaps.** The commercial welding power source, complete cell wiring, safety engineering and commissioning remain separate. The published machine performs wire arc deposition. Neither measured pre-scan and replay nor live seam correction was verified. The [zero-gap tracking assessment](seam_tracking_selection.md) applies to the sensing problem. A gantry also gives up the six-axis arm's tool orientation freedom. The machine repository last changed in October 2025, although [controller firmware 3.7.1](https://github.com/Duet3D/RepRapFirmware/releases/tag/3.7.1) shipped in December 2026. If active maintenance of the complete machine or six articulated axes is mandatory, this candidate falls short.

**Why the original PAROL6 choice changes.** The original study accepted wiring instructions and a purchased controller. The official arm repository lacks board design files. The separate [OpenParol PCB](https://github.com/OpenParol/OpenParol-Board/tree/6fa7ddd184d9b04925f9214b5a8cedff1abe336f) targets an STM32G474 while the stock firmware targets an STM32F446. Its README flags the current revision as untested. I would not assume firmware compatibility or industrial readiness.

---

## 1. Question and requirements

**Question:** Which open-source project, or which minimal set of compatible projects, is the best
foundation for a robot that welds real joints between metal parts? The robot must be assembled from
components, deployed in practice, and its technology reused in other robots.

| # | Requirement (from the brief) | How it was tested |
|---|---|---|
| R1 | Active maintenance: recent substantive commits, releases or maintainer responses | Commit history, releases and issue activity via `gh api`. Commits that only rename files or edit READMEs were not counted as substantive. |
| R2 | Prefer one all-in-one project: mechanical CAD, electrical design and working software | File-type inventory of the default-branch tree, plus reading the files |
| R3 | Inspect the actual files, licences and evidence of physical welding | Shallow clone, README and docs reading, licence files, weld logs and data |
| R4 | Reproducible, and teaches motion control, calibration and sensing | Read BOMs, build instructions, firmware and API |
| R5 | A repeatable welding task, buildable designs, BOM, code, instructions | Drives what OpenWeld must add on top of the foundation |
| R6 | Dry run first; live welding only by qualified operators | Drives the safety architecture |

## 2. Method

1. **Metadata.** For each candidate, `gh api repos/<owner>/<repo>` returned stars, push date, licence
   and archive state. `commits?per_page=…` returned the last commits with messages and
   `releases?per_page=…` the releases. For the PAROL6 ecosystem, `issues?state=all` gave maintainer
   activity.
2. **Inventory.** `git/trees/<branch>?recursive=1` gave a count of file types per repository, to see
   whether CAD (STEP, SLDPRT, STL), electrical files (schematics, PDFs) and software actually exist.
3. **Clone and read.** Every reference repository was shallow-cloned into an isolated directory and
   read, never executed. This covered READMEs, licences, firmware sources (`iodefs.h`, `constants.h`),
   machine configs (RepRapFirmware `config.g`), G-code, weld logs, URDF and MJCF models, and the PAROL
   documentation site sources.
4. **Evidence of physical welding.** I looked for logged arc data, process parameters wired to real
   outputs, photos or videos of deposits, and datasets measured on hardware.
5. **Wider search.** GitHub search (stars-sorted) and web search covered welding robots, gantries,
   positioners, WAAM, seam tracking and open-source arms. Candidates that looked viable were inspected
   with step 1.

## 3. Evidence

### 3.1 The seven reference repositories

| Repository (head inspected) | Last substantive commit / release | Licence | Mechanical CAD | Electrical | Software | Physical welding evidence | Verdict |
|---|---|---|---|---|---|---|---|
| [vishnu-ramasamy/arcResearch](https://github.com/vishnu-ramasamy/arcResearch) (`6e87e99`) | 68 commits, all from 2025-06 to 2025-10. The October 2025 burst of 54 commits is file renames. No releases. Last push 2025-10-30, re-checked 2026-12-20. | CC0-1.0 | **Yes**: 66 SolidWorks parts, 14 assemblies, full-assembly STEP (zipped). Cartesian gantry on aluminium extrusion, MGN linear rails, NEMA 23 steppers, T8 lead screws, build area 425 × 625 × 225 mm, separate cast-iron table. | Duet 3 6HC config (`config.g`, RRF config tool 3.5.4) with the welder relay on `io1.out` driven by `M42 P1`. 400 steps/mm. No schematic. | RepRapFirmware config, homing macros, G-code programs | **Yes**: weld logs. The rotary 316LSi sample has 4019 steady-state rows averaging 77.4 A, 15.8 V and 178 in/min wire feed. Deposition data (xlsx) and a timelapse video are included. | Best open evidence of real arc deposition. **Fails R1**: unmaintained for 14 months. Used as a process and gantry reference. |
| [rpiRobotics/Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM) | Last code 2024-11-25 ("add analyzation scripts"). The 2026-08-07 commit is a README update. | **None** (all rights reserved) | Only STL fixtures and robot meshes | Industrial: Motoman DX200 controller, Fronius TPS 500i via Robot Raconteur | 183 Python files: slicing, scanning, streaming | **Yes**: RPI WAAM testbed with IR timelapses and datasets | Real welding on a 6-figure industrial cell. No licence, so the code cannot be reused. |
| [Jinhan05013/Welding_motoman](https://github.com/Jinhan05013/Welding_motoman) | 2024-03-06 | **None** | STL | As above (RPI lab) | 331 Python files | **Yes**: 1053 CSV files, audio (wav) and video recordings from the RPI cell | Unmaintained, no licence |
| [silanus23/hold_and_weld](https://github.com/silanus23/hold_and_weld) (`d1a5a65`) | 2026-10-12. Releases v0.1.0 (2025-12-30), v0.2.0 (2026-05-09) and v0.3.0 (2026-10-06). | Apache-2.0 | Robot URDF/xacro and meshes, 2 STEP workpieces | None | ROS 2 Jazzy, MoveIt 2, Gazebo: dual-arm hold-and-weld, seam extraction, grasp sampling | **No**: self-described "Currently at PoC stage", simulation only | Active and well licensed, but simulation planning only; no hardware. Ideas for seam extraction. |
| [ilaya2606/abb-welding-vision](https://github.com/ilaya2606/abb-welding-vision) | 3 commits; last 2026-10-31. No releases. | MIT | ABB IRB 1600ID robot description | None of its own (industrial IRC5) | ROS 2: RealSense D455 perception, ICP registration, MoveIt validation, RAPID code generation, RWS upload | Not established. It targets an industrial ABB cell and ships a simulation suite. | Young single-author pipeline for an industrial robot |
| [CSSunYifeng/SeamTracking](https://github.com/CSSunYifeng/SeamTracking) | 2026-07-06 (refactor) | **None** | URDF/meshes for simulation | None | Deep-learning seam detector plus PyBullet seam-tracking simulation; supports a 2026 IEEE TII paper | No hardware files; laser-welding simulation | Research code without a licence |
| [Source-Robotics/PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm) (`bfa5555`) | Commits through 2026-12-01 (BOM updates). Releases **V1.1 (2026-11-04)** and V1 (2025-03-08). 3597★, 424 forks. | Hardware **CERN-OHL-S-2.0**, firmware **GPL-3.0** (whole repo GPL-3.0 until 2026-11-04) | 45 STL printed parts. **STEP only for the mounting plates.** Building-instructions PDF, print table, BOM with a reference image per part. | Control board (STM32F446, six TMC5160 drivers): 2 isolated inputs, 2 isolated outputs and an E-stop input in `iodefs.h`. **Board schematic not in the repo** (`constants.h` has an empty "For schematic please refer to:"). Wiring is in the building instructions. | PlatformIO firmware plus a large ecosystem (§3.2) | **None found.** Nothing about welding in `community_projects.md` or the README. | **Selected foundation** (§4) |

### 3.2 The PAROL6 ecosystem

| Repository (head) | Activity | Licence | What it provides |
|---|---|---|---|
| [PCrnjak/PAROL6-python-API](https://github.com/PCrnjak/PAROL6-python-API) (`6f17f41`) | v0.8.1 (2026-09-20); merges 2026-10-24; issues opened in November 2026 | GPL-3.0 | UDP/msgpack controller and client. `move_j`, `move_l`, `move_c`, `move_p` (constant tool speed), `write_io`, `io`, `set_tcp_transform`, `DryRunRobotClient`. Numerical IK via pinokin. |
| [Source-Robotics/PAROL-commander-software](https://github.com/Source-Robotics/PAROL-commander-software) | commits 2026-11-05 | GPL-3.0 | GUI |
| [Source-Robotics/PAROL6-ROS2-MOVEIT](https://github.com/Source-Robotics/PAROL6-ROS2-MOVEIT) (`e64e5a7`) | real-hardware `ros2_control` merged 2026-08-08; commits 2026-11-05 | MIT | ROS 2 + MoveIt |
| [Source-Robotics/robot_descriptions](https://github.com/Source-Robotics/robot_descriptions) (`6b1c1de`) | **v3.1.0 released 2026-12-19**; v3.0.0 2026-12-17 | CC-BY-4.0 (models), Apache-2.0 (tools) | URDF + MuJoCo with identified masses, inertias, armature, damping, friction and torque limits; named poses; pip package |
| [Source-Robotics/PAROL-docs](https://github.com/Source-Robotics/PAROL-docs) (`63481d3`) | commits 2026-12-01; issue closed 2026-12-20 | CC-BY-SA-4.0 | Manual: drives and ratios, temperatures, joint limits, I/O and E-stop, custom tools, reference frames |
| [Jepson2k/Waldo-Commander](https://github.com/Jepson2k/Waldo-Commander) | v2.0.0 (2026-04-09); issues November 2026 | Apache-2.0 | Community commander |

### 3.3 Alternatives evaluated beyond the references

| Candidate | Last activity / release | Licence | CAD / electrical / software | Physical welding | Verdict |
|---|---|---|---|---|---|
| Annin Robotics **AR4** | No official GitHub repository (`Chris-Annin/AR4` returns 404). The Chris-Annin repos were last pushed 2018–2019. Mark 5 is declared the final revision (Hackster). | Software licence not confirmed | CAD package reported as paid ($99, third-party review). Files are distributed from the vendor site. Payload: vendor 1.9 kg, RoboDK 1 kg. | Not found | Fails R1/R2 as an open, maintained all-in-one |
| [ycheng517/ar4_ros_driver](https://github.com/ycheng517/ar4_ros_driver) | 2026-04-04; release 3.0.0 (2024-12-03); 152★ | MIT | ROS 2 driver only | – | Software only |
| [GTEC-UDC/linuxcnc_gantry_robot](https://github.com/GTEC-UDC/linuxcnc_gantry_robot) | 2026-12-10; releases v2025-08-01 and v2026-12-10 | CC-BY-SA-4.0 | 5.3 × 5.2 × 1 m gantry: igus dryve D1 drives, Mesa 7I96S/7I77, LinuxCNC, OptiTrack calibration, wiring diagram | No: positioning research | Too large and expensive, not a welder. Its calibration approach is a useful reference. |
| [catorendal-a11y/DIY-Welding-Positioner-ESP32-P4](https://github.com/catorendal-a11y/DIY-Welding-Positioner-ESP32-P4) (`94e944d`) | **v2.4.1 (2026-11-15)**, "tested on the machine"; push 2026-12-01 | MIT | Single-axis rotator controller (ESP32-P4 touch board): wiring, builder guide, simulator, tests | **Yes**: owner reports v2.3.0–v2.4.1 working on the assembled machine, including TIG HF | Active and real, but one axis. Planned as the rotary-axis extension (see ../transfer.md). |
| CodeMakesItGo/Ardunio-Welding-Positioner | last commit 2021-06-01 | None | Arduino code | – | Unmaintained |
| V1 Engineering MPCNC_Primo / LowRider | MPCNC_Primo pushed 2022-02-21; no LowRider repo on GitHub | None on GitHub | Designs are on the vendor site | – | Not maintained on GitHub |
| [OpenBuilds/OpenBuilds-CONTROL](https://github.com/OpenBuilds/OpenBuilds-CONTROL) | v1.0.390 (2025-06-02) | GPL-3.0 | Sender software only | – | Software only, stale |
| [bdring/FluidNC](https://github.com/bdring/FluidNC) | commits 2026-12-19 | GitHub reports NOASSERTION | CNC firmware | – | Active controller, not a robot |
| [grblHAL/core](https://github.com/grblHAL/core) | commits 2026-12-15 | GitHub reports NOASSERTION | CNC firmware | – | Active controller, not a robot |
| [Duet3D/RepRapFirmware](https://github.com/Duet3D/RepRapFirmware) | commits 2026-12-16 | GPL-3.0 | Firmware (used by arcResearch) | via arcResearch | Active controller, not a robot |
| [LinuxCNC/linuxcnc](https://github.com/LinuxCNC/linuxcnc) | commits 2026-12-14 | GPL-2.0 | Machine controller | – | Active controller, not a robot |
| [BaratiLab/openwaam](https://github.com/BaratiLab/openwaam) | commits 2026-12-13 | MIT | Multi-scale WAAM *simulation* (melt pool CFD, thermal and distortion, PyBullet robot) | No: simulation | Useful for process modelling, not hardware |
| Open Source Ecology "Cartesian Welding Robot" wiki | Page edited 2024-08-21 | CC-BY-SA-4.0 (wiki) | Links one third-party video, no designs | – | No designs |

## 4. Selection: PAROL6, plus a welding package designed here

### 4.1 Why PAROL6

The original prototype selection accepted an off-the-shelf controller board under R2.

- **Actively maintained.** There is a hardware release from five weeks ago, a model release from
  yesterday, and Python API, ROS 2 and docs activity within the last two months. Maintainers answer
  issues.
- **Prototype components.** It ships printable mechanics, a BOM, build instructions, a control board with
  firmware, a Python API with Cartesian and process moves, ROS 2/MoveIt, identified dynamic models
  (MuJoCo/URDF) and an extensive technical manual.
- **Reproducible and reusable.** CERN-OHL-S-2.0 hardware and GPL-3.0 firmware are open. The models are
  CC-BY-4.0 and ROS 2 is MIT.
- **Good to learn on.** Open-loop steppers through known ratios, limit-switch homing, identified
  friction and torque limits, documented frames and DH tables. Each of these is a motion-control,
  calibration or sensing lesson.

No welding-specific repository qualifies. Those with real arcs are unmaintained (arcResearch), have no
licence (RPI), or need a $100k-class industrial cell. The maintained ones (hold_and_weld,
abb-welding-vision) are simulation or industrial-robot software. So the foundation is a maintained
open arm, and **the welding capability is what this repository adds and documents**.

### 4.2 Gaps found in the foundation (from its own files) and how OpenWeld closes them

| Gap (source) | Consequence | OpenWeld response |
|---|---|---|
| Payload 1 kg near the base, 0.5 kg at full reach (docs `specifications.md`) | A MIG torch with its stiff 3 m cable cannot be carried | Lift-arc **autogenous TIG** with a light machine torch, torch-plus-holder mass ≤ 0.40 kg, cable on a spring balancer. Joint loads checked with MuJoCo: J3 is the highest at 75 % of its speed-derated limit. |
| Mechanical files are STL meshes; STEP only for the mounting plates | No editable arm CAD | Our parts are parametric CadQuery with STEP export. Interfaces are taken from the official STLs (pneumatic gripper holder, wrist). |
| Control-board schematic not in the repo | The arm's electronics cannot be modified with confidence | The arc is owned by a **separate Weld I/O Supervisor** (RP2040) with its own published schematics, not by the PAROL6 outputs. |
| E-stop is software-mediated: "the PC software stops the robot when it sees the contact open" (docs `board/06-io-and-estop.md`) | Not a safety function | Hard-wired safety relay that removes the weld-trigger coil supply (24V_SAFE), plus key switch and force-guided interlock relays |
| No brakes: "the arm falls when the motors lose power" | Cutting motor power is itself a hazard | The E-stop cuts the arc in hardware and stops the arm through its controller with holding torque. Residual risk is documented. |
| J4/J5 motors reach 72–73 °C after 2 h of motion; PETG softens around 80 °C (docs `operating-temperatures.md`) | Arc heat at the wrist would deform the forearm | **Side-mount torch** keeps the wrist 100 mm sideways from the plume axis (plume adds about 0 K; a coaxial mount would add about 133 K), plus an aluminium heat shield |
| Open-loop steppers lose steps silently (docs `drives-and-ratios.md`) | Position errors go unnoticed | Torque utilisation is limited at planning time. Touch sensing re-verifies the work surface before every weld. |
| Two kinematic models: the API uses a5 = 176.35 mm, the v3 model 177 mm. The API's bare-flange point sits 37 mm from the wrist centre, the model's 50.5 mm. | Absolute poses differ by up to ~14 mm | **Calibrate in the controller's own frames.** Pivot TCP calibration and 3-2-1 work-frame calibration happen in the weld orientation. Simulated Monte Carlo p95 across-joint error: 0.15 mm. |
| Joint limits disagree: v3.1 model (e.g. J1 −163…164°), firmware/API (J1 ±123°), docs table (J1 ±97.4°) | Plans valid for one set are rejected by another | OpenWeld plans inside the **intersection**: J1 ±97.4°, J2 −46…57.3°, J3 −66…107.9°, J4 ±105.5°, J5 ±90°, J6 ±180° (model angles). Robot angle = model angle + [0, −90, 180, 0, 0, 180]°. |
| `write_io` is immediate, not queued with motion (API source) | The arc cannot be sequenced through PAROL6 outputs | The sequencer waits for motion completion and drives the supervisor over USB |

### 4.3 Why lift-arc autogenous TIG, not MIG, on this arm

- **Payload and cable.** A TIG machine torch head is about 200 g and has no wire-feed conduit. A MIG
  torch and cable exceed the arm's capacity.
- **No high-frequency start.** Lift-arc ignition avoids HF, which would disturb unshielded stepper
  electronics. The robot performs the lift: touch, trigger, lift 1.5 mm.
- **Touch sensing comes free.** The tungsten already touches the work to start the arc, so the same
  contact measures the surface height. Arc length is held to 0.13 mm p95 in simulation despite poor
  absolute accuracy.
- **Low spatter** near printed parts.
- **The trade-off.** TIG needs good fit-up (zero-gap butt joints) and slow travel (3 mm/s). That suits
  a desktop arm and a teaching cell. It is not a production MIG cell. For MIG, see §6.

## 5. Design versus buy

| Design (in this repository) | Where |
|---|---|
| Side-mount torch holder (reuses the official pneumatic-gripper holder for the J5 homing feature), G10 insulator, aluminium clamp bracket, heat shield | `cad/` |
| Weld fixture: grooved copper backing bar, close clamping, 3-2-1 coupon stops, **long-baseline datum** (reference faces at both seam ends, 187 mm side baseline), ground stud | `cad/` |
| TCP pivot block with conical dimple; tungsten stick-out gauge; cable boom on 30×30 profile; cell base plate carrying robot and fixture | `cad/` |
| Weld I/O Supervisor board: K1 trigger / K2 sense force-guided relays with hardware interlock, isolated touch-sense circuit, Hall current input, key switch, lamps | `electrical/`, `firmware/weld_supervisor/` |
| Safety chain: dual-channel E-stop, safety relay, 24V_SAFE, key switch DRY/LIVE | `electrical/` |
| Software: kinematics, planning, sequencer, calibration, simulation, PAROL6 adapter, G-code exporter | `openweld/` |

| Buy | Requirement |
|---|---|
| PAROL6 kit or parts per its BOM, printed parts in PETG/ASA | Release V1.1 |
| DC inverter TIG welder | **Lift-arc** start, **remote 2T trigger** (torch-switch dry contact), **internal gas valve**, stable at 20–60 A. Verify in the manual. **No HF-only machines.** |
| Straight air-cooled machine TIG torch (cylindrical barrel, default 5/8" / 15.9 mm, ≥ 125 A), #6 gas lens, EWLa-2 1.6 mm tungsten | – |
| Argon 99.996 % with a flowmeter regulator | – |
| Raspberry Pi Pico, force-guided relays, safety relay module, 2-NC E-stop, key switch, isolated DC/DC, opto, ±200 A open-loop Hall transducer, 24 V supplies | `electrical/README.md` §12 |
| Fume extraction, welding screens, PPE, fire extinguisher | `docs/build/06-safety.md` |

The full BOM with quantities is in ../build/01-bom.md. Prices there are estimates.

## 6. Upgrade path: MIG and gantries

The process layer (WPS, seams, touch-then-weld sequence, supervisor) does not depend on the arm.
`openweld/io/gcode.py` exports the same seam and WPS as RepRapFirmware G-code for an
arcResearch-style gantry. Touch sensing becomes `G38.2` probing, and the weld trigger is `M42 P1`,
wired through the same supervisor interlocks. A gantry carries a MIG torch and wire feeder easily, so
that is the recommended route for MIG. Details are in ../transfer.md.

## 7. Licence plan

| Part | Licence | Reason |
|---|---|---|
| OpenWeld software (`openweld/`, `tools/`, `tests/`, firmware) | Apache-2.0 | Permissive for reuse in other robots, and compatible with GPL-3.0 when combined with the PAROL6 API |
| OpenWeld hardware (`cad/` designs, `electrical/` drawings) | CERN-OHL-S-2.0 | Same reciprocity as the PAROL6 hardware it attaches to |
| Vendored PAROL6 models (`third_party/parol6_description/`) | CC-BY-4.0, Source Robotics | Attribution kept. Changes: meshes stripped, tool hook added. |
| PAROL6 Python API | GPL-3.0 | **Not vendored.** Installed separately and imported by `openweld/io/parol6_backend.py` |

See [../../LICENSES.md](../../LICENSES.md).

## 8. Risks

| Risk | Mitigation | Status |
|---|---|---|
| The robot stop is software-only (PAROL6 design) | Arc cut in hardware; guarding; operator outside the cell during automatic runs | Residual; documented |
| J3 load at 75 % of the derated limit during the weld | Cable force ≤ 3 N, verified with a spring scale; re-touch the datum periodically to detect lost steps | To be verified physically |
| Welder idle impedance too low for touch sensing (WIS needs ≥ 2 kΩ at commissioning) | Commissioning measurement; choose a compatible welder | Unknown until measured |
| The PAROL6 adapter has been tested only against a signature-faithful fake of the API | Commissioning step C4 (orientation check) and the dry-run sequence | Integration with the real API and hardware **not yet performed** |
| WPS (45 A, 3 mm/s, 1.5 mm arc) is a starting point; Rosenthal predicts wide beads without copper backing | Qualification trials by a qualified operator (docs/build/05) | Not yet performed |
| Kinematic and model numbers are a snapshot of fast-moving upstream repos | Versions pinned by commit hash | Monitor upstream |
