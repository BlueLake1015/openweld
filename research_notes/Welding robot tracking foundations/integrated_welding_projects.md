# Integrated open-source robotic welding projects: can any one of them be a base for offline programming plus online tracking?

Scope: whole cells or end-to-end stacks that combine planning, sensing, robot execution and control of the welding power source. Standalone OLP planners, standalone seam-tracking modules and robot drivers belong to other researchers. They appear here only where they are part of an integrated stack.
Research date: 2026-12-21. Repository facts come from `gh api` (metadata, commits, branches, issues, trees, file contents), checked against upstream on 2026-12-21. File reads used read-only clones under /tmp/owrefs, whose heads match the current upstream heads listed below. No code was built or run.

Heads inspected (full SHA):
- rpiRobotics/Convergent_Manufacturing_WAAM `16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a`
- iamnotedible/Welding_Motoman (the original RPI repository, formerly hehonglu123/Welding_Motoman) `01ff482eead6d616c02396b2c9ed9e5cfc058deb`
- Jinhan05013/Welding_motoman `a3a8a531042f1863922c1891c3aafd4e53aeaac7`
- silanus23/hold_and_weld `d1a5a6525712c8fbe118bb527ceb7f743fcc6a30`
- ilaya2606/abb-welding-vision `bfd9037b1d24b8cedc2a3fccc764e3e87708f13b`
- CSSunYifeng/SeamTracking `e25ac33e5ea82a4c996cdce575da79a02b462c06`
- vishnu-ramasamy/arcResearch `6e87e99f68eec3e647680a003c3d60d1aa33c143`
- AntonioMoccia/weldforge `701b596b327c939757be4b0543d3d69dba81fa72`
- PPM-Robotics-AS/rosweld_tools `7c39e1e5a6e98fc6c8dfcae6abf033f5d961b16c`
- PPM-Robotics-AS/rosweld_drivers `aaab5026be950f6dada30fdaccb9ad7f0a841038`
- rpiRobotics/scan_toolbox `27021c5145c06eaf3776faa389cc3fc8ecd96745`
- jmarcotte227/waam_sensor_testbed `572a0b2750a26161a70e9c60f5b11a6cd7c6f1fd`
- robotraconteur-contrib/fronius_robotraconteur_driver `46d01aa4706097af2b50d8aefb5596e206f75a7b`

---

## Q1. Capabilities of each project: (a) offline or CAD/scan-to-path programming, (b) online correction during welding, (c) welding power source integration, (d) hardware designs, (e) calibration

### Takeaway
Only the RPI WAAM stack (Convergent_Manufacturing_WAAM, Welding_Motoman and its Robot Raconteur drivers) closes a loop between a sensor, the robot and a real power source while the arc is burning. It uses a laser profile scanner on a second robot. The loop controls **deposit height in WAAM by changing travel speed**, not lateral seam position in a joint. Every other integrated project is offline only: CAD- or scan-to-path, then execution. The most complete offline programmer (WeldForge: RAPID, KRL, FANUC TP and URScript output plus Fronius and Lincoln setpoints) is proprietary. None of the projects implements through-arc tracking.

### Cited Findings

**Capability matrix (summary; details below)**

| Project | (a) Offline / CAD- or scan-to-path | (b) Online correction during the arc | (c) Power source integration | (d) Hardware designs | (e) Calibration |
|---|---|---|---|---|---|
| RPI WAAM (Convergent_Manufacturing_WAAM + Welding_Motoman + RR drivers) | Yes: CAD slicing (NX and an automated `numpy-stl` slicer), redundancy resolution for a 6-axis arm plus a 2-axis positioner | **Yes, for height**: "continuous scan-n-print" streams joints at 125 Hz while an MTI laser scanner on a second robot feeds travel-speed control. Lateral seam tracking: no. | Yes: Fronius TPS 500i over Modbus TCP (start, stop, job number) | Robot URDFs, configs and STL fixtures only. Industrial cell. | Yes: kinematic and tool calibration files, mocap marker configs, IR camera calibration scripts |
| silanus23/hold_and_weld | Yes: weld seam extraction from CAD/mesh, MoveIt 2 dual-arm planning | No (simulation only) | No ("welder" means the welding robot arm) | URDF/meshes, 2 STEP workpieces | Planned ("Calibration helper tools" in roadmap) |
| ilaya2606/abb-welding-vision | Yes: RealSense D455 scan → segmentation → CAD-to-scan ICP → MoveIt → RAPID code generation → RWS upload | No: seam detection runs on a service trigger before welding | No: generated RAPID says "no weld I/O is implemented" | ABB IRB1600ID description only | Work object module ("physical calibrated table work object") |
| CSSunYifeng/SeamTracking | No OLP | Online seam tracking **algorithm** (laser welding), demonstrated in PyBullet simulation | No | Simulation URDFs (KUKA KR5) | Camera homography files only |
| vishnu-ramasamy/arcResearch | G-code (RepRapFirmware) | No sensing | Relay trigger only (`M42 P1` on `io1.out`) | **Yes**: full SolidWorks and STEP gantry | Homing macros only |
| AntonioMoccia/weldforge | **Yes, the most industrial**: CAD seam detection, WPS generation, placement, positioner indexing, posts for RAPID, KRL, URScript, FANUC TP and ROS 2 | No | Setpoints for Fronius, Lincoln and analog sources (YAML); ROS 2 welder I/O node, arc interlock off by default | No | Self-declared nominal only ("blocking") |
| PPM-Robotics-AS ROSWELD (2019) | Multi-pass planning, CAM import | Not established (scanner drivers exist) | OTC WPS driver | No | `calibration.py` module present |
| cmu-mfi/le_classmate_ros | DXF to path on a FANUC with a Lincoln Electric "Classmate Laser" | No: "position-triggered" I/O at preset waypoints | Weld and laser start/stop via ROS services | No | Not established |

**RPI WAAM stack: what the files show**
- The README calls it "multi-sensor multi-robot automated Wire Arc Additive Manufacturing", sponsored by the ARM Institute (ARM-TEC-22-01-C-07). It lists a DX200 driver (INFORM job generation and upload), a FLIR A320 driver, a Fronius TPS driver, an MTI 2D laser scanner driver, an Artec Spider 3D scanner, PhaseSpace and OptiTrack mocap drivers, microphone and spectrometer drivers. Robot Raconteur is the middleware. — [Convergent_Manufacturing_WAAM readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md); identical text in [Welding_Motoman README](https://github.com/iamnotedible/Welding_Motoman)
- Offline part: "Non-planar slicing from CAD with uniform deposition rate." The baseline uses Siemens NX curve offsets; an "Automated Slicer" uses `numpy-stl`. Motion planning is "Joint space redundancy resolution with gravity constraints". Part placement uses PCA, and the positioner's 2 DoF come from IK on the curve normal. — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md)
- Two execution paths: (1) INFORM (.JBI) generated, uploaded to the DX200 and run; (2) "MotoPlus Streaming with RobotRaconteur … allowing lower level access to the controller such as joint streaming commands". — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md)
- **Online loop, in code.** `scan_n_print/streaming_scan_control.py` sets `streaming_rate=125.` (line 118) and `weld_feedback_gain_K=1` (line 144). It connects to the Fronius service `rr+tcp://192.168.55.21:60823?service=welder` (line 101), sets the job number from the feed rate with `fronius_client.async_set_job_number(...)` (line 230) and calls `fronius_client.start_weld()` (line 286). For each path segment it recomputes travel speed with `vd_relative = weld_controller_lambda(np.mean(x_state_dh[0]), weld_feedback_gain_K, nominal_feedrate)`, clamped to 5–13 (lines 297–300). For each streamed joint point (`SS.position_cmd(...)`, 8 ms busy-wait) it reads the MTI line profile and converts it to a height error (`scan_process.scan2dh`, lines 318–336). — [streaming_scan_control.py](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/scan_n_print/streaming_scan_control.py)
- Between-layer strategies (`strategy_2`, `strategy_3`, `strategy_4`) are in `weldCorrectionStrategy.py`. The scan_n_print README lists `weld_wall_scan.py`, `weld_geometry_scan.py` and the "continuous scan-n-print" `streaming_scan_control.py`, and its hardware requirements are "Motoman robots, Fronius welder, MTI Scanner, Flir thermal camera, Microphone". — [scan_n_print/README.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/scan_n_print/README.md)
- Paper description: in step-wise mode "each layer is scanned immediately after printing". In continuous mode the scanner runs ahead of the torch, about half the perimeter on the cylinder, giving look-ahead feedback during welding. "The scans are collected at a frame rate of about 100 Hz." Hardware: Motoman MA2010 welding robot, D500B positioner, MA1440 inspection robot, DX200 controller, a Fronius 500i "for the cold metal transfer process", MTI Pro-Track G Series scanner. Calibration: the point-cloud transform "requires robot kinematic calibration". — [Lu et al., Multi-Robot Scan-n-Print for WAAM, arXiv 2411.15915v2 (ASME Letters in Translational Robotics)](https://arxiv.org/html/2411.15915v2)
- The arXiv abstract describes the main method as between-layer: "the robot path speed for the next layer is adjusted based on the deviation from the desired profile". — [arXiv 2411.15915](https://arxiv.org/abs/2411.15915)
- The architecture paper claims a "general open-source software architecture for WAAM" with "acquisition of in-process sensor data for motion adjustment". "The current implementation is based on Motoman robots and Fronius weld controller." — [He et al., arXiv 2408.04677](https://arxiv.org/abs/2408.04677)
- IR sensing: `FLIR/tracking/` holds `flame_tracking_yolo.py` and `height_tracking.py`, and `FLIR/calibration/` holds `IR_calibration_exe.py`. Releases `flir_waam` (2024-07-10) and `flir_waam_tracking` (2024-07-24) are in rpiRobotics/flir_waam (BSD-3-Clause), described as "IR WAAM monitoring toolbox … yolo-v8 trained weights for torch/wire detection". — [Convergent_Manufacturing_WAAM/FLIR](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/tree/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/FLIR); [rpiRobotics/flir_waam](https://github.com/rpiRobotics/flir_waam)
- The related IR-based height control is also between layers: "a closed-loop approach to correcting for variations in the height of the deposited material between layers", using an IR camera on a separate robot that tracks the flame. No code link. — [Marcotte, Mishra, Wen, arXiv 2412.04536](https://arxiv.org/abs/2412.04536)
- Power source driver: Robot Raconteur driver for the "Fronius TPS 500i PULSE" through the "RI FB/i Yaskawa WeldCom 2.0" module, "communicates directly with the welder using ModBus TCP/IP". It can monitor only or take command, in which case "any configured communication from the robot controller should be disabled". Apache-2.0, last commit 2023-06-14. — [fronius_robotraconteur_driver README](https://github.com/robotraconteur-contrib/fronius_robotraconteur_driver)
- Calibration assets: `config/` holds `MA2010_A0_pulse2deg_real.csv`, `torch_15_fujimount_calib.csv`, mocap marker configs for each robot, the torch and the positioner TCP, plus `mocap/PH_interp.py`. The streaming script loads base and tool marker configs dated '0926', but the calibrated-kinematics lines are commented out ("TODO: Better place for load calib"). — [config/](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/tree/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/config); [streaming_scan_control.py](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/scan_n_print/streaming_scan_control.py)
- Known problems the authors record include "Robot Streaming(Motoplus) Non-smooth Motion (Unsolved)", "Linear continuous joint position command triggers 5° pulse difference check, likely due to loss of data" (unsolved), "MTI Disconnection (Temporary Solution)" and "M1k Current Empty Reading". — [problem_track.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/problem_track.md)
- A smaller RPI testbed, jmarcotte227/waam_sensor_testbed (Apache-2.0), drives a Stepcraft CNC gantry through the UCCNC/UC100 API. The weld is triggered from an Arduino digital pin (`WeldTrigger.weld_on()` → `d:8:o`), and the repo holds Xiris camera and spectrometer utilities. No closed loop was found in `weld_motion.py`. — [waam_sensor_testbed](https://github.com/jmarcotte227/waam_sensor_testbed/tree/572a0b2750a26161a70e9c60f5b11a6cd7c6f1fd)

**silanus23/hold_and_weld**
- "A ROS 2 framework for automated dual-arm robotic welding systems that perform holding and welding simultaneously with integrated grasp sampler and weld finder. Currently at PoC stage. Targets ROS 2 Jazzy." It has packages for seam extraction (`hold_and_weld_planning`) and grasp sampling. — [README](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/README.md)
- Roadmap: "Real hardware validation — current validation is limited to simulation, on the GP25 pair and the HC10DT + GP8L cell." "Calibration helper tools … Needed for the move from simulation to real hardware." "Mesh geometry support — enabling sensor-driven workflows where CAD is unavailable." — [ROADMAP.md](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/ROADMAP.md)
- `TriggerWelder.action` is "Simple trigger to execute weld job defined in JSON". Its feedback is points executed and percentage, with no arc or power-source fields. — [TriggerWelder.action](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/hold_and_weld_application/action/TriggerWelder.action)

**ilaya2606/abb-welding-vision**
- "An autonomous, vision-guided robotic welding and offline programming (OLP) system developed for an ABB IRB 1600ID industrial manipulator with an IRC5 controller and an eye-in-hand Intel RealSense D455". The pipeline runs perception → segmentation → CAD-to-scan registration → MoveIt 2 → "production-grade ABB RAPID program synthesis" → RWS upload. — [README](https://github.com/ilaya2606/abb-welding-vision/blob/bfd9037b1d24b8cedc2a3fccc764e3e87708f13b/README.md)
- `d455_seam_tracker.py` is a "Stage 2: D455 Weld Seam Detection Node" running YOLOv5 or a Canny fallback, triggered by `/weld_seam/trigger`. On failure it "re-triggers a re-scan request". This is pre-weld detection, not tracking during the arc. — [d455_seam_tracker.py](https://github.com/ilaya2606/abb-welding-vision/blob/bfd9037b1d24b8cedc2a3fccc764e3e87708f13b/src/abb_scanning/abb_scanning/d455_seam_tracker.py)
- The generated RAPID contains "! Weld I/O gated - disabled until manual approval", `TPWrite "WELD_ENABLE is TRUE but no weld I/O is implemented"; Stop;`, with `SetDO do_arc_start` commented out. — [moveit_rws_bridge.py lines ~535–545](https://github.com/ilaya2606/abb-welding-vision/blob/bfd9037b1d24b8cedc2a3fccc764e3e87708f13b/src/abb_scanning/abb_scanning/moveit_rws_bridge.py)

**CSSunYifeng/SeamTracking**
- "Code for robotic laser welding seam tracking on complex 3-D weld trajectories". `Detector/` holds deep-learning seam detection; `Motion/` holds "PyBullet-based motion simulation examples for seam tracking, including server/client control flows and bundled ONNX detector models". It supports Chu et al., "A Robotic Laser Welding Seam Tracking Method for Complex 3-D Weld Trajectories Based on Geometric Structure Analysis", IEEE TII 2026, DOI 10.1109/TII.2026.3661009. — [README](https://github.com/CSSunYifeng/SeamTracking/blob/e25ac33e5ea82a4c996cdce575da79a02b462c06/README.md)
- `Motion/server/` contains `seamtrackingSimulator.py`, `udpController.py`, `camera.py`, homography files and `models/kuka_kr5_support`. — [Motion/server](https://github.com/CSSunYifeng/SeamTracking/tree/e25ac33e5ea82a4c996cdce575da79a02b462c06/Motion/server)

**vishnu-ramasamy/arcResearch**
- "The open-source Arc One WAAM platform is built on a modular aluminum T-slot extrusions … MGN15 linear rails … NEMA 23" with SolidWorks assemblies, a full-assembly STEP and RepRapFirmware `config.g`. No sensing or tracking files were found by keyword search. — [arcOne/README.md](https://github.com/vishnu-ramasamy/arcResearch/blob/6e87e99f68eec3e647680a003c3d60d1aa33c143/arcOne/README.md)
- The earlier OpenWeld foundation study recorded a Duet 3 6HC config with the welder relay on `io1.out` driven by `M42 P1`, plus a sample weld log and a timelapse for the rotary axis. — [docs/research/foundation_selection.md §3.1](../../docs/research/foundation_selection.md); [rotaryAxis/](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/rotaryAxis)

**AntonioMoccia/weldforge (found by search; not in the user's list)**
- "From a 3D model to a robotic weld." Pipeline: "CAD file ─▶ seams ─▶ procedures ─▶ placement ─▶ torch paths ─▶ report ─▶ robot program". It ships a desktop app, CLI, REST API with FreeCAD and SOLIDWORKS plugins, and a ROS 2 Jazzy workspace. — [README](https://github.com/AntonioMoccia/weldforge)
- Output targets: `rapid` (`ArcLStart`/`ArcL`/`ArcLEnd` with `welddata`), `krl` ("digital outputs + arc-on feedback"), `urscript`, `fanuc` TP (`Arc Start`/`Arc End` schedules) and `ros2` (`JointTrajectory` + per-point `arc_on`). Also "machine setpoints for the power source itself — synergic job numbers and scaled fieldbus words for Fronius, Lincoln or a generic analog source". "The arc interlock ships off." — [README](https://github.com/AntonioMoccia/weldforge)
- Source modules include `post/{rapid,krl,fanuc,urscript,ros2}.py` and `data/machines/{fronius_tps,lincoln_powerwave,generic_analog}.yaml`. No tracking, touch or laser module appears in the tree. — [tree at 701b596](https://github.com/AntonioMoccia/weldforge/tree/701b596b327c939757be4b0543d3d69dba81fa72)
- The author's own assessment: "Robot calibration is nominal (blocking) … per-axis sign and zero offset are not verified against any real controller". Welding parameters are "a sound starting point for a WPS, not a qualified procedure". — [docs/commercial.md](https://github.com/AntonioMoccia/weldforge/blob/701b596b327c939757be4b0543d3d69dba81fa72/docs/commercial.md); [README](https://github.com/AntonioMoccia/weldforge)

**PPM-Robotics-AS ROSWELD (EU ROSIN focused technical project, 2019)**
- "ROSWELD is a planning, monitoring and control software suite on an industrial quality level, for heavy industrial robot applications". It provides "interfaces to robots and standard CAM systems". `rosweld_drivers` has "NACHI, OTC and Hyundai robot drivers, uEpsilon and iLAN MEL scanner drivers, IP Camera driver with authentication, OTC WPS driver". — [rosweld_documentation README](https://github.com/PPM-Robotics-AS/rosweld_documentation)
- Source files: `src/drivers/{nachi_robot,hyundai_robot,otc_wps,uepsilon_scanner,mel_scanner,move_it_robot}.py` (ROS 1, `rospy`) and `rosweld_tools/src/rosweld/{autoplanner,bead,calibration,crosssection,modification,path}.py`. The project is "ROS based framework for planning, monitoring and control of multi-pass robot welding". — [rosweld_drivers tree](https://github.com/PPM-Robotics-AS/rosweld_drivers/tree/aaab5026be950f6dada30fdaccb9ad7f0a841038/src/drivers); [rosweld_tools LICENSE.md](https://github.com/PPM-Robotics-AS/rosweld_tools/blob/7c39e1e5a6e98fc6c8dfcae6abf033f5d961b16c/LICENSE.md)

**Other integrated or near-integrated projects found (brief)**
- cmu-mfi/le_classmate_ros (BSD-3-Clause, last commit 2025-10-09) is a "ROS interface application for Lincoln Electric Classmate Laser system". Its tutorial runs DXF→trajectory, and the script "triggers welding and laser IO actions when the robot's pose reaches specified targets within tolerance". This is pre-planned, with no seam tracking. — [repo](https://github.com/cmu-mfi/le_classmate_ros); [CMU MFI tutorial](https://cmu-mfi.github.io/testbed/tutorials/le_classmate/tutorials.html)
- pengrui-rio/welding-robot (129★, no licence, last push 2023-12-28) is a "3D vision-based automatic welding robotic system" with UR5 and RealSense: model reconstruction, trajectory planning, URx execution, and a video at vimeo.com/371773986. The paper is Peng et al., "Path Planning with Automatic Seam Extraction over Point Cloud Models for Robotic Arc Welding", IEEE RA-L. It is scan-then-weld, not online tracking. — [repo](https://github.com/pengrui-rio/welding-robot)
- romi-lab/robotic-welding-demo (60★, no licence, last push 2024-11-15) does point-cloud groove detection ("The seam can be detected on a real-time basis") and multilayer planning on ROS Kinetic. — [repo](https://github.com/romi-lab/robotic-welding-demo)
- TobiasToews/Welding_Robot (no licence, 2026-02-20, copied from GitLab) is a "weld-line tracking system for a UR10": a camera detects the seam "via ArUco markers and colour-based vision", and an operational-space PD and admittance controller follows it. No power-source integration was found. — [repo](https://github.com/TobiasToews/Welding_Robot)
- joshkaura/Robotics-Research (MIT, active to 2026-11-29) is "Python tools for a laser line sensor on a welding robot": sensor-to-tool calibration, groove and root detection on real scans, and seam tracking **in simulation**. — [repo](https://github.com/joshkaura/Robotics-Research)
- mohamedhashim2003/WAAM-Control-Suite ("ArcDynamics", NOASSERTION licence, last push 2026-06-27) covers STL import, toolpaths, "G-code streaming, and real-time machine control" for a custom gantry with a Holzmann MSA 250 welder. It is "highly tailored … NOT a plug-and-play solution". — [repo](https://github.com/mohamedhashim2003/WAAM-Control-Suite)
- Wire-Arc-Additive-Manufacturing-WAAM/Transpiler (MIT, last push 2026-07-02) transpiles G-code to KUKA KRL (SRC/DAT). Arc gating uses a Raspberry Pi GPIO, with a WebSocket for "Real-time temperature and torch state". — [repo](https://github.com/Wire-Arc-Additive-Manufacturing-WAAM/Transpiler)
- ros-industrial-consortium/scan_n_plan_workshop (Apache-2.0, 102★, release 8.0.0 2026-03-27, commit 2026-11-18) is "a ROS2-based software framework for performing perception-based surface processing applications". The 2023 demo uses a Motoman HC10 + RealSense "for polishing", not welding. — [scan_n_plan_workshop](https://github.com/ros-industrial-consortium/scan_n_plan_workshop); [snp_automate_2023](https://github.com/ros-industrial-consortium/snp_automate_2023)

### Inferences
- The RPI online loop is an in-process **process-variable** loop (bead height → travel speed). A look-ahead or behind laser profile feeds segment-wise speed updates. Structurally it is the closest open analogue to what an industrial adaptive-fill or arc-length loop does. It is **not** lateral seam tracking, so it does not by itself correct torch position across a joint.
- No integrated open project was found that does industrial-style **lateral** seam tracking with a real arc: laser look-ahead correcting the TCP, or through-arc weave sensing. SeamTracking has the algorithm but only in simulation. joshkaura has it only in simulation. TobiasToews follows a colour/ArUco line without an arc.
- On the offline side, the only project emitting several vendor-native welding programs (RAPID ArcL, KRL, FANUC TP) is WeldForge, and it is proprietary. abb-welding-vision emits RAPID but with arc I/O stubbed out.

### Gaps
- Whether the TII 2026 SeamTracking paper includes physical laser-welding experiments was not verified; the repo contains only simulation.
- ROSWELD's documentation PDFs were not opened, so whether the uEpsilon/MEL scanners were used for online correction (vs. pre-scan) is unverified.
- The exact `weld_controller_lambda` law in the RPI code was not located (its import comes from `streaming_control`); the gain and clamps were read from the caller.

---

## Q2. Evidence of physical welding (with tracking enabled where claimed)

### Takeaway
Only the RPI WAAM stack has published, quantified physical results with its online or closed-loop height control enabled. arcResearch has real arcs but no sensing. hold_and_weld, abb-welding-vision and SeamTracking show no physical welds in their repos. WeldForge has no physical validation and its author calls calibration nominal.

### Cited Findings
- RPI scan-n-print, physical parts, closed loop vs open loop. Aluminium wall (ER4043): layer-height std 1.38 → 0.47 mm (66 %); with edges excluded, 0.33 → 0.13 mm; max CAD error 5.38 → 1.52 mm. Aluminium blade: height std 0.85 → 0.24 mm, tracking RMSE 0.90 → 0.49 mm. Steel wall (ER70S-6): std 0.74 → 0.55 mm. The text cites a 1.47 mm baseline, which conflicts with the table's 0.74 mm. The continuous cylinder (online look-ahead mode) is reported only qualitatively ("significant reduction in standard deviation"). "The source code, datasets and video related to this study are publicly available" (rpiRobotics/Convergent_Manufacturing_WAAM/scan_n_print). — [arXiv 2411.15915v2](https://arxiv.org/html/2411.15915v2)
- The scan_n_print README nonetheless says "Datasets are available upon request." — [scan_n_print/README.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/scan_n_print/README.md) (contradicts the paper's "publicly available")
- The RPI README shows IR timelapse GIFs of real ER4043 deposits (`ER4043_blade_ir_lapse.gif`, `ER4043_bell_ir_lapse.gif`) and photos `ss_welding.jpg` and `ss_blade.jpg`. — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md); [Welding_Motoman README](https://github.com/iamnotedible/Welding_Motoman)
- Welding_Motoman recent branch activity is about thesis data ("add thesis data", 2026-02-24, branch `devel-eric`; "organize the waam data file nicely", 2025-10-12), i.e., recorded physical experiment data. — [devel-eric commits](https://github.com/iamnotedible/Welding_Motoman/commits/devel-eric)
- The earlier OpenWeld study found Jinhan05013/Welding_motoman holds 1053 CSV files plus audio and video recordings from the RPI cell. — [foundation_selection.md §3.1](../../docs/research/foundation_selection.md)
- hold_and_weld: "Currently at PoC stage"; "current validation is limited to simulation". — [README](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/README.md); [ROADMAP.md](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/ROADMAP.md)
- abb-welding-vision: the generated program states "no weld I/O is implemented". — [moveit_rws_bridge.py](https://github.com/ilaya2606/abb-welding-vision/blob/bfd9037b1d24b8cedc2a3fccc764e3e87708f13b/src/abb_scanning/abb_scanning/moveit_rws_bridge.py)
- arcResearch: a sample weld log and timelapse for 316LSi on the rotary axis are in `rotaryAxis/`, and `arcOne/initialPrint/depositionOne_dataLog.xlsx` exists. The arcs are real, without tracking. — [rotaryAxis/](https://github.com/vishnu-ramasamy/arcResearch/tree/6e87e99f68eec3e647680a003c3d60d1aa33c143/rotaryAxis)
- pengrui-rio/welding-robot links an experimental video (vimeo.com/371773986) and GIF demos (tube, cube, Y-shape, box). Whether an arc was struck in those demos was not verified. — [README](https://github.com/pengrui-rio/welding-robot)
- WeldForge: "Real output on a 58-body structural node" refers to planning output. Calibration is "not verified against any real controller". — [README](https://github.com/AntonioMoccia/weldforge); [docs/commercial.md](https://github.com/AntonioMoccia/weldforge/blob/701b596b327c939757be4b0543d3d69dba81fa72/docs/commercial.md)

### Inferences
- The RPI result is solid evidence that an open software stack can close a sensor loop with a real arc on an industrial cell. The most quantified results are for the **between-layer** mode, though. The in-pass continuous mode has only qualitative published evidence.

### Gaps
- No video or dataset link for the continuous (online) scan-n-print run was found in the repo itself. The paper says a video exists, but no URL was confirmed.
- I found no photos or data of real welds from hold_and_weld, abb-welding-vision or SeamTracking.

---

## Q3. Maintenance, licence, target robot and portability

### Takeaway
The only stack with real online control (RPI) is **legally not reusable** in its core repos (no licence). Its main code is **stale**: the last substantive code commit in Convergent_Manufacturing_WAAM was 2024-11-25, and Welding_Motoman `main` was last touched 2024-10-07. Its permissively licensed pieces (Fronius driver Apache-2.0, DX200 driver Apache-2.0, flir_waam BSD-3, scan_toolbox Apache-2.0) are reusable, and scan_toolbox is still active. The well-licensed, maintained projects (hold_and_weld Apache-2.0; abb-welding-vision MIT) have no online tracking and no physical validation. No candidate has any issue or PR traffic, so maintainer responsiveness cannot be shown for any of them.

### Cited Findings

| Repository | Licence (GitHub API / file) | Last push | Last substantive commit | Commits in last 12 months (since 2025-12-21) | Releases | Issues + PRs (all time) | Target robot |
|---|---|---|---|---|---|---|---|
| [rpiRobotics/Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM) | **none** | 2026-08-07 (README only, by controlguy168) | 2024-11-25 "add analyzation scripts" (Chen-Lung Eric Lu) | 1 (README) | none | 0 | Motoman MA2010 + MA1440 + D500B, DX200 |
| [iamnotedible/Welding_Motoman](https://github.com/iamnotedible/Welding_Motoman) (original RPI repo, created 2022-11-08, 7★) | **none** (licence endpoint 404) | 2026-02-24 | `main`: 2024-10-07 "calibrated tool file"; `devel-eric`: 2026-02-24 "add thesis data" (data) | data/cleanup commits on `devel-eric` only | none | 0 | same |
| [Jinhan05013/Welding_motoman](https://github.com/Jinhan05013/Welding_motoman) | **none** | 2024-03-06 | 2024-03-06 | 0 | none | 0 | same (data analysis) |
| [rpiRobotics/scan_toolbox](https://github.com/rpiRobotics/scan_toolbox) | Apache-2.0 | 2026-04-29 | 2026-04-29 "scan online debug"; 2026-02-05 "in weld dh dw" | 14 | none | 0 | robot-agnostic (FK + line scans) |
| [rpiRobotics/flir_waam](https://github.com/rpiRobotics/flir_waam) | BSD-3-Clause | 2024-09-06 | 2024-09-06 | 0 | flir_waam_tracking (2024-07-24) | — | sensor-side |
| [rpiRobotics/dx200_motion_progam_exec](https://github.com/rpiRobotics/dx200_motion_progam_exec) | Apache-2.0 | 2024-09-05 | 2024-09-05 | 0 | none | — | Motoman DX200 |
| [robotraconteur-contrib/fronius_robotraconteur_driver](https://github.com/robotraconteur-contrib/fronius_robotraconteur_driver) | Apache-2.0 | 2023-06-14 | 2023-03-27 | 0 | none | — | Fronius TPS/i + WeldCom 2.0 |
| [robotraconteur-contrib/MTI_RR_Interface](https://github.com/robotraconteur-contrib/MTI_RR_Interface) | **none** | 2023-05-18 | 2023-05-18 | 0 | v0.1.0 (2023-05-18) | — | MTI scanner |
| [jmarcotte227/waam_sensor_testbed](https://github.com/jmarcotte227/waam_sensor_testbed) | Apache-2.0 | 2026-08-11 | 2025-10-15 "pausing between layers" | 3 | none | — | Stepcraft CNC gantry |
| [silanus23/hold_and_weld](https://github.com/silanus23/hold_and_weld) (30★) | Apache-2.0 | 2026-10-12 | 2026-10-06 (licence, test, docker fixes; v0.3.0) | active | v0.1.0 2025-12-30, v0.2.0 2026-05-09, v0.3.0 2026-10-06 | 0 | Motoman GP25 pair, HC10DT + GP8L (sim) |
| [ilaya2606/abb-welding-vision](https://github.com/ilaya2606/abb-welding-vision) (0★) | MIT | 2026-10-31 | 2026-10-31 "Complete ABB IRB1600ID vision-guided welding pipeline and simulation suite" | 3 (whole history) | none | 0 | ABB IRB1600ID / IRC5 |
| [CSSunYifeng/SeamTracking](https://github.com/CSSunYifeng/SeamTracking) | **none at root**; `Detector/LICENSE` is MIT (© 2026 Zhaoqi Chu) | 2026-07-06 | 2026-07-06 "Refactoring" | 5 (whole history, 2026-06-17 to 2026-07-06) | none | 0 | KUKA KR5 (sim) |
| [vishnu-ramasamy/arcResearch](https://github.com/vishnu-ramasamy/arcResearch) | CC0-1.0 | 2025-10-30 | 2025-10 (renames/uploads) | 0 | none | 0 | own Cartesian gantry |
| [AntonioMoccia/weldforge](https://github.com/AntonioMoccia/weldforge) | GitHub: none; README: **"Proprietary. © Antonio Moccia."** | 2026-11-24 | 2026-11-23 | 3 (created 2026-11-23) | none | — | ABB IRB1520ID, FANUC ArcMate 100iD, KUKA KR16-2, generic 6-axis |
| [PPM-Robotics-AS/rosweld_tools](https://github.com/PPM-Robotics-AS/rosweld_tools) (+ drivers, robot, docs) | NOASSERTION on GitHub; file headers are Apache-2.0 | 2019-10-01 | 2019-10-01 "releasing ROSWELD #1" | 0 | none | — | NACHI, OTC, Hyundai (ROS 1) |
| [cmu-mfi/le_classmate_ros](https://github.com/cmu-mfi/le_classmate_ros) | BSD-3-Clause | 2025-10-09 | 2025-09-28 | 0 | none | — | FANUC (inferred) + Lincoln Classmate Laser |

Sources for the table: `gh api repos/<repo>`, `/commits`, `/commits?since=2025-12-21`, `/releases`, `/issues?state=all`, `/branches`, run 2026-12-21; links in the first column.

- RPI portability claim: "The current implementation is based on Motoman robots and Fronius weld controller" (the abstract also says the approach could extend to other robots and controllers). — [arXiv 2408.04677](https://arxiv.org/abs/2408.04677)
- RPI streaming depends on a MotoPlus `.out` loaded into the DX200 plus a separate Ubuntu driver PC. The Fronius driver runs "on a raspberry pi … with wired E-stop". — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/16bc1a44ba86cdfc8674dd1f4ee3137e93333b7a/readme.md)
- hold_and_weld ships `ADDING_A_ROBOT.md` (robot-agnostic intent). Its roadmap states "robot1's linear rail is the only extra axis". — [repo tree](https://github.com/silanus23/hold_and_weld/tree/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30); [ROADMAP.md](https://github.com/silanus23/hold_and_weld/blob/d1a5a6525712c8fbe118bb527ceb7f743fcc6a30/ROADMAP.md)
- hold_and_weld v0.3.0 was announced on ROS Discourse. — [Discourse thread](https://discourse.openrobotics.org/t/hold-and-weld-v0-3-0-configurable-dual-arm-welding-grasping-framework/58628)

### Inferences
- **Stale (>12 months without substantive code):** Convergent_Manufacturing_WAAM (code 2024-11), Welding_Motoman main (2024-10), Jinhan05013 (2024-03), flir_waam, dx200 driver, Fronius driver, MTI interface, ROSWELD (2019), arcResearch (2025-10; only renames since 2025-06). **Active in last 12 months:** scan_toolbox, hold_and_weld, abb-welding-vision (3 commits total), SeamTracking (one burst June–July 2026), weldforge (one burst November 2026, proprietary).
- **No licence means not legally reusable:** Convergent_Manufacturing_WAAM, Welding_Motoman (both copies), MTI_RR_Interface, SeamTracking root and `Motion/` (only `Detector/` is MIT), weldforge (explicitly proprietary), pengrui-rio, romi-lab, TobiasToews. OpenWeld could take ideas from them (algorithms described in papers) but not copy code.
- **Porting the RPI loop to PAROL6** would mean replacing `StreamingSend`/MotoPlus with PAROL6's own streaming. The OpenWeld foundation study lists UDP/msgpack `move_j`/`move_l`/`move_c`/`move_p` commands in the PAROL6 Python API; whether it supports high-rate joint streaming comparable to 125 Hz was not checked here. It would also mean replacing the dual-robot scanner arrangement with a wrist-mounted or fixed sensor, and re-identifying the height-vs-speed model for TIG. That is a re-implementation, not a port. The architecture (sensor service → segment-wise speed/offset update → streamed motion) is what transfers.
- abb-welding-vision's RAPID path is IRC5-specific. Its perception front end (D455 → segmentation → ICP → seam points) is robot-agnostic ROS 2 Python and MIT, so it is the most portable "scan-to-path" piece among the integrated projects.

### Gaps
- None of the repositories has any issues or PRs, so maintainer responsiveness could not be measured. This is an absence of signal, not evidence of non-response.
- Upstream heads of `devel-jinhan-main` in Welding_Motoman were not compared in detail. The last commit there was 2024-05-16 ("waam programs update").

---

## Q4. Ranking as a base for "industry-standard offline programming + online tracking", and does any single open project qualify?

### Takeaway
**No single open project qualifies.** The only one with real online closed-loop correction (RPI WAAM) has no licence, targets a Motoman/Fronius industrial cell, controls WAAM bead height rather than tracking seams, and its main code is stale. The projects that are licensed and maintained are offline or simulation-only. The industry-standard OLP output found (WeldForge) is proprietary. Getting "offline + online tracking" means combining pieces: OpenWeld's own planner and posts, licensed RPI building blocks, and a separately sourced seam-tracking module.

### Cited Findings
- Ranking basis: the capabilities, licences and evidence documented in Q1–Q3 (sources above).
- Industrial seam tracking is commercially available from robot vendors, for example Yaskawa MotoEye LT / LT HD laser seam tracking software. That is the "industry standard" these open projects would be measured against. — [Automate.org news: MotoEye LT and MotoEye LT HD laser seam tracking software](https://www.automate.org/robotics/news/motoeye-lt-and-motoeye-lt-hd-laser-seam-tracking-software-enhance-welding-precision)
- A web search for an open ROS 2 stack doing real-time laser seam tracking with closed-loop torch correction found none. The closest open pieces were hold_and_weld (planning, sim) and a Tartu thesis (SurfMotion) on path-following accuracy, not sensor correction. — [hold_and_weld Discourse](https://discourse.openrobotics.org/t/hold-and-weld-v0-3-0-configurable-dual-arm-welding-grasping-framework/58628); [Tartu thesis (SurfMotion)](https://dspace.ut.ee/bitstreams/bf042b4f-d464-4e35-ba7e-48ef2ba9f8c1/download)

**Ranking (best base first, for offline + online tracking)**

| Rank | Project | Offline | Online (during arc) | Power source | Physical evidence | Licence / maintenance | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | RPI WAAM stack (Convergent_Manufacturing_WAAM + Welding_Motoman + RR drivers + scan_toolbox) | CAD slicing, redundancy resolution, INFORM | **Yes**: laser scan → travel speed at 125 Hz streaming (height) | Fronius TPS 500i Modbus | **Yes**, quantified (ASME LTR) | Core: **no licence**, stale since 2024-11. Drivers Apache/BSD; scan_toolbox active | Best reference architecture; not a legally reusable base. Reuse only the licensed drivers and toolbox. |
| 2 | ilaya2606/abb-welding-vision | Scan → ICP → MoveIt → RAPID → RWS | No (pre-weld detection only) | Stubbed out | No | MIT; 3 commits, single author | Best licensed scan-to-industrial-program pipeline, without arc or tracking |
| 3 | silanus23/hold_and_weld | CAD/mesh seam extraction, dual-arm MoveIt 2 | No | No | No (sim) | Apache-2.0; active, 3 releases | Good ROS 2 planning reference; no sensing or arc |
| 4 | CSSunYifeng/SeamTracking | — | Algorithm only (sim, laser welding) | No | No (repo) | Detector MIT, rest unlicensed; stale-ish (Jul 2026 burst) | Tracking ideas plus an MIT detector; not a cell |
| 5 | PPM ROSWELD | Multi-pass planning, CAM | Not established | OTC WPS driver | Not established | Apache-2.0 headers; ROS 1, dead since 2019 | Historic industrial-scope reference only |
| 6 | vishnu-ramasamy/arcResearch | G-code | No | Relay | Yes (no tracking) | CC0; stale | Hardware reference only |
| 7 | AntonioMoccia/weldforge | **Industry-style posts (RAPID/KRL/TP/URScript), WPS, positioner** | No | Fronius/Lincoln setpoints | No | **Proprietary** | Cannot be used; useful as a feature checklist |
| 8 | Jinhan05013/Welding_motoman | — | — | — | Data only | No licence; stale | Not a base |

### Inferences
- For OpenWeld (PAROL6, lift-arc TIG, open-loop steppers), the practical combination is:
  1. Keep OpenWeld's own offline planner and sequencer as the "offline" half. No licensed open integrated project offers better industry-standard OLP. Add post-processor targets only if a second, industrial robot is in scope; WeldForge's feature list shows what "industry standard" means (welddata/ArcL, job numbers), but its code is off-limits.
  2. For the "online" half, follow the RPI architecture: a sensor service, segment-wise correction and streamed motion. Implement it fresh on the PAROL6 streaming path. Candidate reusable code is limited to Apache/BSD/MIT pieces: rpiRobotics/scan_toolbox (line-scan → point cloud via FK), the fronius_robotraconteur_driver pattern (only if a Fronius TPS/i is ever used), flir_waam (BSD-3, IR torch/flame detection), and the MIT `Detector/` of SeamTracking for learned seam detection.
  3. Lateral seam tracking during the arc (laser look-ahead or through-arc) has **no integrated open implementation with physical validation**. It must come from the standalone seam-tracking research covered by other researchers, or be built.
- Payload limits matter: the RPI loop puts the laser scanner on a **second robot**. On a 0.5–1 kg desktop arm already carrying a TIG torch, a wrist-mounted laser profile scanner may not fit the payload budget. A fixed or gantry-mounted sensor, or arc-voltage-based sensing (TIG arc length), may be the only feasible online channel. This is an inference; sensor masses were not checked here.

### Gaps
- GitHub search was rate-limited (HTTP 403 "API rate limit exceeded", shared with parallel researchers), and several queries returned zero results ("seam tracking robot", "robotic welding ros", "welding ur5", "arc sensing weld", "fronius ros", "waam ros"). Integrated projects with low discoverability may have been missed, particularly those hosted on GitLab or in papers without GitHub topics.
- No open integrated project with **through-arc** seam tracking was found in this scope.
- The repository `ros-industrial-consortium/ros_additive_manufacturing`, mentioned in a ROS-based WAAM paper snippet, returned 404 under that name; its current location and status were not established.
