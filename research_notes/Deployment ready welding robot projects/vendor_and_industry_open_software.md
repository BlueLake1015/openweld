# Vendor- and industry-published open software for welding robots (offline programming + online seam tracking)

Scope: open-source or source-available software published by robot makers, welding-equipment makers, cobot and welding-cell vendors, seam-sensor makers, industrial research organisations and robot-software platforms. Checked on 2026-12-21. GitHub metadata comes from `gh api` on that date. Where a repository was cloned, it was cloned read-only under `/tmp/owresearch2/`, and nothing was built or run. "Search summary" means the claim came from a search-engine summary and the page was not read in full.

Bottom line for the report writer: **no vendor or industry organisation publishes open welding code that combines offline programming and online seam tracking.** Where vendors offer welding and tracking, the open part is a thin client SDK (Apache-2.0, BSD-3 or MIT). It sends commands to tracking, weaving and arc-control algorithms that run inside a closed controller. Vendor offline programming tools are closed and licensed (Fairino's needs a dongle). The vendor closest to "deployment-ready with both features exposed through an open API" is **Fairino**. The only vendor that published its whole robot-controller application is **Tormach**, but that code contains no welding, its core packages carry no licence, and the ZA6 robot was discontinued on 2026-10-02.

---

## Q1. Tormach ZA6 / PathPilot Robot: is the source published, does it include welding, seam finding or tracking, or offline programming, and is there deployment evidence?

### Takeaway
Tormach published the complete ZA6 "PathPilot Robot" application stack (ROS 1 Noetic, Machinekit HAL, EtherCAT, MoveIt, TRPL interpreter, GUI) in June 2025. It is still being committed to as of December 2026. However, it contains **no welding, seam-finding, tracking or offline-programming code**, its core packages declare `<license>TODO</license>` with no top-level LICENSE, and **the ZA6 was discontinued: the end-of-life notice and last sale date are both 2026-10-02.** Welding use was user-built: the arc was triggered by a digital output driving a relay, and the documented production job was tack welding.

### Cited Findings
- `tormach/tormach_za_ros1` describes itself as "the Tormach ZA robot application software stack". It contains a "Low-level EtherCAT driver and sim driver configuration", "`ros_control` configuration", "MoveIt configuration", "The Tormach TRPL robot program interpreter", "The Tormach PathPilot Robot Edition graphical user interface", "The Tormach robot launcher system" and "Docker image build and run configuration". — [tormach_za_ros1 README](https://github.com/tormach/tormach_za_ros1)
- The repository was created 2025-06-16. The default branch is `noetic` (latest commit "Release v3.2.6", 2025-06-23). The `develop` branch has "Release v3.2.10-pre4" by Daniel Rogge, dated 2026-12-18. An open PR, "Build the robot image from public sources", was opened 2026-12-20. It has 0 stars and 1 fork. — [tormach_za_ros1 commits](https://github.com/tormach/tormach_za_ros1/commits/develop); [PRs](https://github.com/tormach/tormach_za_ros1/pulls)
- The source packages are cartesian_state, hal_402_device_mgr, lidar_pointcloud_processor, lidar_simulator, movej_ik_server, pathpilot_lib, pp_ros_launch, robot_command, robot_ui, robot_scene, robot_jog, robot_frame, workpiece_visualizer, ros_machinetalk and the `tormach` support packages. A search of all 1,951 file paths found no welding, seam, torch, arc or tracking files. The only process-sensing feature is probing (`robot_command/execution_commands/probe_cycle.py`, `example_probe_rectangular_pocket.py`). — [tormach_za_ros1 tree](https://github.com/tormach/tormach_za_ros1/tree/noetic/src)
- Licence: the repository has no top-level LICENSE. `robot_command`, `robot_ui` and `pathpilot_lib` declare `<license>TODO</license>` in package.xml, while `cartesian_state` declares BSD 3-Clause and `robot_scene` declares BSD. — [robot_command/package.xml](https://github.com/tormach/tormach_za_ros1/blob/noetic/src/robot_command/package.xml); [cartesian_state/package.xml](https://github.com/tormach/tormach_za_ros1/blob/noetic/src/cartesian_state/package.xml)
- The README limits hardware support. A real robot needs an RT_PREEMPT kernel and the IgH EtherCAT master, which "all come pre-installed on a Tormach robot controller, the only controller hardware supported by Tormach". Running on a PC "may be possible, but unsupported". — [tormach_za_ros1 README](https://github.com/tormach/tormach_za_ros1)
- Related repositories:
  - `hal_ros_control`, "A real-time ros_control implementation with Machinekit HAL". GitHub reports NOASSERTION, and the LICENSE header reads "Copyright (c) 2018, John Morris / All rights reserved". 57 stars; last commit 2023-08-08. — [hal_ros_control](https://github.com/tormach/hal_ros_control)
  - `tormach_za_ros2_drivers`, BSD-3-Clause, pushed 2025-09-10. — [tormach_za_ros2_drivers](https://github.com/tormach/tormach_za_ros2_drivers)
  - `example_robot_programs`, BSD-3-Clause, last push 2024-09. It contains photobooth, collision models, lidar probing and an IMTS 2024 demo, with no welding examples. — [example_robot_programs](https://github.com/tormach/example_robot_programs)
- Discontinuation: "Product Update: The ZA6 Robot is Sold Out and No Longer Available For Sale… Tormach has made the decision to discontinue the manufacture and sale of the ZA6 Robot." The EOL notification date and last sale date are both "October 2, 2026". Tormach "will maintain spares and Technical Support capability 5 years from the Last Sale Date". — [Tormach Robots page](https://tormach.com/machines/robots.html)
- Tormach's right-to-repair repository says it is "a long term source of information on all products we sell, even after they are no longer being manufactured new" and is maintained "on a best-effort basis". — [tormach/Repair-Information](https://github.com/tormach/Repair-Information)
- Welding on the ZA6 was a user experiment (Aug–Dec 2021). The robot's digital output #1 energised a 24 V relay that closed a Miller wire welder's trigger. Touch sensing was "not implemented": a probing-style move triggered by, for example, a J5 torque threshold was described as a near-term task. Weaving was not built in, and the developer said a weave option might be added "if welding use grows". — [Tormach forum: Welding experiments with the ZA6](https://forums.tormach.com/t/welding-experiments-with-the-za6/28)
- In a 2021–22 forum thread on touch probing for weld seams, SprutCAM's ZA6 support was described as still in progress (search summary). — [Tormach forum: Probing for Welding](https://forums.tormach.com/t/probing-for-welding/810)
- Deployment: Advance Concrete Form (Madison, WI) uses a ZA6 to place "two precisely placed small tack welds" (about 5 mm) on mild-steel parts. It produces about 150 pieces per hour on a larger jig, programmed in PathPilot Python by the plant manager. No seam finding, tracking or offline programming is mentioned (article dated 2023-04-20). — [Robotics & Automation News](https://roboticsandautomationnews.com/?p=67450)
- Tormach marketed PathPilot Robot as built on open-source ROS, and said customers may modify source in a sandbox, but outside free technical support (search summary). — [MMS Online](https://mmsonline.com/products/tormach-introduces-new-robot-powered-by-open-source-software); [Automation World](https://www.automationworld.com/products/product/33003541/tormach-tormach-python-programmable-industrial-robot)

### Inferences
- Tormach published the full controller application around the time it was winding the product down: source in June 2025, EOL notice in October 2026. This resembles its right-to-repair publishing more than an active open-source welding platform. (Inference from the dates.)
- The "Rogge" in the 2021 welding forum thread is probably the Daniel Rogge who commits to `tormach_za_ros1`, which would make the welding experiments developer-led but unofficial. (Inference from the matching name only.)
- As a welding base, PathPilot Robot offers a real-time ROS 1 + HAL + EtherCAT pattern for a 6-axis arm. It offers nothing for welding, tracking or offline programming, and it depends on discontinued hardware and an EOL ROS 1 distribution. It is not deployment-ready for welding with tracking.

### Gaps
- The licence status of the `TODO`-licensed packages could not be resolved, and no Tormach statement on redistribution terms was found.
- No evidence of a Tormach-official welding package or welding bundle was found. Tormach's robots page mentions none.

---

## Q2. PPM Robotics (ROSWELD): is there a newer or maintained successor?

### Takeaway
No. Two repositories were created after the 2019 ROSWELD release. `rosweld_planner` ("Demo MPW Planner for ROSWELD", 2021-04-20) is an **empty Git repository**. `flexgui_ros` was last pushed in 2021. There is no activity since. No successor product or repository was found.

### Cited Findings
- PPM-Robotics-AS repositories and last pushes:
  - flexgui_ros (2021-09-12)
  - rosweld_planner (2021-04-20; the GitHub API returns "Git Repository is empty")
  - blackbox_* (2020-01-31)
  - rosweld_tools, rosweld_robot, rosweld_drivers, rosweld_documentation, rosweld_tools_examples, ppm_lab, ppm_lab_control (all 2019-10-01)

  — [PPM-Robotics-AS on GitHub](https://github.com/PPM-Robotics-AS); [rosweld_planner](https://github.com/PPM-Robotics-AS/rosweld_planner)
- A GitHub repository search for "rosweld" returns only the PPM repositories. — [GitHub search](https://github.com/search?q=rosweld&type=repositories)
- A web search for PPM Robotics welding software in 2025 returned nothing about the company (search summary).

### Inferences
- ROSWELD has been dead since 2019/2021. Another researcher is re-auditing ROSWELD itself.

### Gaps
- PPM's current corporate status (renamed, acquired or closed) was not established.

---

## Q3. Cobot and welding-cell vendors: which publish source for welding or seam-tracking functions, and which keep them as closed controller features?

### Takeaway
Every cobot vendor checked keeps welding, weaving and tracking **inside the closed controller**. **Fairino** exposes the most, through Apache-2.0 SDKs: arc start/stop, weaving, through-arc tracking, laser seam tracking with sensor look-ahead, laser seam search, wire-touch search, real-time Cartesian offset, and drivers for five laser-sensor protocols. It also ships a closed, dongle-licensed offline and 3D-vision programming tool (AIRLab). **Doosan** (BSD-3 headers, binary library) and **Dobot** (MIT text-protocol client) expose weld conditions, weaving, motion offset and through-arc tracking. Elite and UR-ecosystem open code is UI demo only. JAKA, Aubo, Techman and Kassow publish no welding code. UR+ seam-tracking products are proprietary.

### Cited Findings

**Fairino (FAIR-INNOVATION)**

`fairino-python-sdk` (Apache-2.0):
- Latest commit `ac543e9` on 2026-11-24; 42 stars.
- The library ships as a compiled `Robot.cpython-310-x86_64-linux-gnu.so` plus a Cython-generated `Robot.c` (20 MB, "Generated by Cython 3.0.11"). No hand-written Python source for the client is published.
- Exposed function names include `ARCStart`, `ARCEnd`, `WeaveStart`, `WeaveSetPara`, `WeaveOnlineSetPara` and `CustomWeaveSetPara`.
- For tracking and search: `ArcWeldTraceControl`, `ArcWeldTraceReplayStart`, `LaserTrackingTrackOn`, `LaserTrackingTrackOff`, `LaserTrackingSearchStart`, `LaserSensorRecord`, `LaserSensorReplay`, `GetLaserSeamPos`, `MoveToLaserSeamPos`, `WireSearchStart` and `GetWireSearchOffset`.
- For offsets and multi-pass: `SetCartOffsetRT`, `SetWeaveOffsetRT`, `MultilayerOffsetTrsfToBase` and `SegmentWeldStart`.
- For arc and process control: `WeldingSetCurrent`, `WeldingSetVoltage`, `SetWeldArcLen` and `WeldingStartReWeldAfterBreakOff`.

— [fairino-python-sdk](https://github.com/FAIR-INNOVATION/fairino-python-sdk)

`fairino-cpp-sdk` (Apache-2.0, commit `24cb86b`, 2026-11-23), documented in `robot.h`:
- `LaserTrackingTrackOnOff(int OnOff, int coordId)` is the "Laser tracking start/stop function", where coordId is the "Tool coordinate system number of the laser device".
- `LaserSensorRecord(...)` includes `delayDis`, "Distance required for the laser sensor starting point to move to the robot welding torch (mm/°)", and `sensitivePara`, the "Compensation sensitivity coefficient (0~1)".
- `ArcWeldTraceControl(...)` takes left/right and up/down compensation gains (`klr`, `kud`), per-step and total maximum compensation in mm, and a reference current.
- `WireSearchStart(refPos, searchVel, searchDis, …)` is "Wire search begins".
- `SetCartOffsetRT(int mode, DescPose offset)` is "Set real-time motion offset", in the workpiece, base, tool or swing frame.
- `LoadPosSensorDriver(int type)` takes the "Protocol type of the laser device driver: 101-Ruineng 102-Chuangxiang 103-Quanshi 104-Tongzhou 105-Aotai".

— [fairino-cpp-sdk robot.h](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/blob/main/linux/libfairino/include/robot.h)

- The C++ implementation shows these are remote calls to the controller. For example, `FRRobot::LaserTrackingTrackOn` builds `XmlRpcClient c(serverUrl, 20003)` and calls `c.execute("LaserTrackingTrackOn", param, result)`. The tracking algorithms are not in the SDK. — [fairino-cpp-sdk robot.cpp](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/blob/main/libfairino/src/src/Robot/robot.cpp)

AIRLab offline programming (formerly OLSPS):
- The docs repository describes "OLSPS (Off-Line Simulation & Programming Software) for welding and more" and is pushed to 2026-12-11. There is no licence and it holds documentation only. The binary "FAIRINO-AIRLabSoftware-V3.0.0-20261130" is distributed through a file-share link.
- Welding is a plugin that needs authorisation: "To authorize a plugin, please contact the after-sales service to obtain the authorization file (in .bin format)… Reinsert the encryption dongle".
- The quick start reconstructs a workpiece point cloud with a 3D camera, then runs "Weld Editing, Workpiece Positioning, and Fine Positioning Recognition", generates a Lua program and offers "One-Click Run".
- The 3D camera is listed with "Point cloud frame rate < 3 Hz", for "complex weld seam feature extraction, trajectory guidance".
- Supported robots are FR3/5/10/16/20 on controller software v3.8.2.11–v4.0.2.

— [FAIRINO-OLSPS-doc-en](https://github.com/FAIR-INNOVATION/FAIRINO-OLSPS-doc-en); [plug.rst](https://github.com/FAIR-INNOVATION/FAIRINO-OLSPS-doc-en/blob/main/source/manual/plug.rst); [foreword.rst](https://github.com/FAIR-INNOVATION/FAIRINO-OLSPS-doc-en/blob/main/source/manual/foreword.rst)

Welding brochure (PDF last modified 2026-03-30):
- It lists weaving patterns, "ARC TRACKING", and a "SEAM TRACKING" section. That section actually describes wire-touch sensing: "detecting changes in the welding wire's electrical signal upon contact with the… boundary".
- It also lists "3D Vision Programming-Free Welding", "point cloud algorithms to achieve automatic seam recognition", mobile and shipbuilding or steel-structure "welding application cases", and links to case videos. No named customers are given.

— [FAIRINO Welding Brochure](https://fairino-doc-pl.readthedocs.io/latest/_downloads/31ce0702d9221f204095ae5887861f33/FAIRINO%20Welding%20Brochure.pdf)

- Fairino's ROS 2 driver `frcobot_ros2` (82 stars, pushed 2026-12-15) has **no licence**. — [frcobot_ros2](https://github.com/FAIR-INNOVATION/frcobot_ros2)

**Doosan Robotics**

`API-DRFL` (BSD-3-Clause, commit `f547f6b`, 2026-12-04, 29 stars):
- `include/DRFLEx.h` exposes `app_weld_enable_digital`, `app_weld_set_weld_cond_digital`, `app_weld_adj_welding_cond_digital`, `app_weld_weave_cond_trapezoidal`, `app_weld_weave_cond_zigzag`, `app_weld_weave_cond_circular`, `app_weld_weave_cond_sinusoidal`, `app_weld_adj_motion_offset(float fOffsetY, float fOffsetZ)`, `measure_welding_tcp`, and welding-monitoring callbacks.
- The implementation ships as prebuilt binaries under `library/Linux/64bits` and `library/Windows`.
- `example/Linux_64/4_minimal_welding_sample.cpp` sends a DRL script to the controller. The script maps a welder over EtherNet/IP (`app_weld_set_interface_eip_r2m_*`), sets job number and synergic ID, applies trapezoidal weaving, and runs `amovel(..., app_type=DR_MV_APP_WELD)` in dry-run mode.
- The script defines an `arc_sensing_test` flag but contains no arc-sensing code.

— [API-DRFL](https://github.com/DoosanRobotics/API-DRFL); [welding sample](https://github.com/DoosanRobotics/API-DRFL/blob/main/example/Linux_64/4_minimal_welding_sample.cpp)

**Dobot**

- `TCP-IP-Python-V4/dobot_api.py` formats text commands to the controller: `ArcTrackParams(sampleTime, coordinateType, upDownCompensationMin/Max/Offset, leftRightCompensationMin/Max/Offset)`, `ArcTrackEnd`, `SetArcTrackOffset`, `WeaveParams`, `WeldArcSpeed`, `WeldWeaveStart`, `RelPointWeldLine(…, WorkAngle, TravelAngle, …)` and `SetResumeOffset`. The last is "only used for welding processes". — [dobot_api.py](https://github.com/Dobot-Arm/TCP-IP-Python-V4/blob/main/dobot_api.py)

**Elite Robots**

- `Elite-Robots/arc-base` (2023-07-07, no licence, single push) is a plugin sample "which shows how to control welding machine by standard io", with a configuration node and a task node. — [arc-base](https://github.com/Elite-Robots/arc-base)

**Universal Robots ecosystem**

- No welding or seam code was found in the `UniversalRobots` organisation (GitHub code search for "weld": 0 hits). — [UniversalRobots on GitHub](https://github.com/UniversalRobots)
- `BomMadsen/URCap-WhipWelding` (Apache-2.0, last push 2020-10-13) is a "Small URCap demonstrating usage of Features and script generation, exemplified in a welding use-case". Its Java package is `com.ur.urcap.whip`. — [URCap-WhipWelding](https://github.com/BomMadsen/URCap-WhipWelding)
- `Javi3erMIR/WelderURCap` (no licence, 2022) is a "Custom API for Fronius control with UR". Its "Tracking Weld Mode" node's `generateScript` only calls `writer.writeChildren()`, so it contains no tracking logic. — [WelderURCap TrackingContribution.java](https://github.com/Javi3erMIR/WelderURCap/blob/master/src/main/java/TrackingNodes/TrackingContribution.java)
- The UR+ welding seam-tracking products found are proprietary:
  - Garmo GarLine laser sensors, "officially certified by Universal Robots", with a URCap and pre-weld seam search (search summary). — [Schweissen & Schneiden exhibitor page](https://www.schweissen-schneiden.com/joining-cutting-surfacing/exhibitor-list/detail/garmo-instruments-sl-d00a5); [Metrology News](https://metrology.news/ur-certified-optical-laser-seam-tracking-welding-sensors)
  - Speedbot's workstation with "laser vision weld seam tracking" (search summary). — [UR marketplace listing](https://www.universal-robots.com/marketplace/products/01tP4000007OoWBIA0)
  - SmoothTool, which describes vision-guided seam detection as a future capability (search summary). — [UR marketplace](https://www.universal-robots.com/marketplace/products/01tTt00000FjuVFIAZ)

**JAKA, Aubo, Techman, Kassow, Hans**

- GitHub code search for "weld" found 0 hits in the `JAKARobotics`, `AuboRobot` and `TechmanRobotInc` organisations. `kassowrobots` has a single 2019 repository. No GitHub organisation for Han's Robot was found under the names tried (HansRobot, HansRoboticsCo). — [JAKARobotics](https://github.com/JAKARobotics); [AuboRobot](https://github.com/AuboRobot); [TechmanRobotInc](https://github.com/TechmanRobotInc); [kassowrobots](https://github.com/kassowrobots)

### Inferences
- Fairino, Doosan and Dobot follow one pattern: **the API is open and the welding intelligence is closed.** A program written against Fairino's Apache-2.0 SDK could run an offline-generated path with controller-native laser seam tracking. The tracking itself would be a black box with no source, and the controller firmware is not open.
- Fairino's `LaserSensorRecord` `delayDis` parameter (sensor-to-torch distance) implies a controller-side look-ahead buffer, matching the industrial architecture in the earlier survey. Whether `SetCartOffsetRT` can be called while a weld program runs, and at what rate, is not documented in the header. (Inference.)
- Fairino has the cheapest arm with the most complete feature set (arc tracking, laser tracking, touch search, weaving, multi-pass, 3D-vision offline tool). Its gaps are a closed controller, a dongle-licensed offline tool, an unlicensed ROS 2 driver and no named reference customers.

### Gaps
- Fairino arc-tracking and laser-tracking accuracy, cycle rates and real-weld validation are not published in the sources read. The brochure's case videos were not watched.
- Doosan's arc-sensing and seam-tracking options in DART or the welding cockpit were not documented in the open code. Whether `app_weld_adj_motion_offset` is a real-time tracking channel or a static offset is not stated in the header.
- The Dobot CRA welding kit, JAKA, Hans, Elite and Techman welding packages were not examined beyond their GitHub presence. Their marketing pages were not read.
- It was not verified whether the URCap-WhipWelding author is a UR employee, although the `com.ur.urcap` package name suggests it.

---

## Q4. Welding-equipment makers (Fronius, Lincoln, Miller/ITW, ESAB, Kemppi, OTC Daihen, Panasonic, Lorch): any open drivers or robot-interface libraries?

### Takeaway
None of these makers publishes open robot-interface code. Fronius has two GitHub organisations with **zero public repositories**. Its programmable interfaces are documented but proprietary: fieldbus robot-interface modules, an OPC UA server on TPS/i built on open62541, and the WeldCube REST/OPC-UA/MQTT API. New 2026 vendor platforms are closed: Fronius Polaris, Lincoln XpertLINC and Miller Copilot Builder with Blue IQ. No official GitHub presence was found for Lincoln, Miller, ESAB, Kemppi, OTC, Panasonic or Lorch. The only open Fronius drivers are third-party, such as the RPI Robot Raconteur driver covered in the earlier survey.

### Cited Findings
- The GitHub organisations "Fronius" ("Fronius International GmbH") and "Fronius-International" both exist, with 0 public repositories. — [github.com/Fronius](https://github.com/Fronius); [github.com/Fronius-International](https://github.com/Fronius-International)
- Fronius documents an OPC UA server on TPS/i firmware, "based on the open-source project open62541", on TCP port 4840, for TPS/i and iWave ≥ 4.4.2 (search summary). — [Fronius manual](https://manuals.fronius.com/HTML/4204260556/en-US.html)
- Fronius WeldCube API offers REST, OPC-UA and MQTT for TPS/i and iWave data integration (search summary). — [Fronius WeldCube API](https://www.fronius.com/en/welding/products/digital-solutions/api)
- Fronius Polaris (2026-10-05) is a control system for automated welding. It "integrates software, system controls, and welding technology into a common architecture", uses drag-and-drop "ready-made modules", and follows IEC 62443. It mentions no open interfaces, SDK, seam tracking or offline programming. — [Fronius Polaris press release](https://www.fronius.com/en/about-us/updates/news-and-press/fronius-polaris-05102026)
- Fronius sells TouchSense (pre-weld seam finding with the wire or nozzle) and SeamTracking (in-weld correction) as closed assistance systems (search summary). — [Fronius robot assistance systems](https://www.fronius.com/en/welding/products/robotic-welding/assistance-systems-robot-welding)
- Lincoln Electric XpertLINC (2026-11-11) is a "proprietary physical AI-enabled technology platform". It "dynamically adjusts a robot's path and welding parameters to adapt on the fly", launches first on Cooper cobots, and names no API, SDK or open source. — [Robotics & Automation News](https://roboticsandautomationnews.com/2026/11/11/lincoln-electric-introduces-xpertlinc-a-physical-ai-technology-platform-that-redefines-the-future-of-robotic-automation/107017/)
- No Lincoln product or API named "Cerebrum" was found (search summary). The GitHub user "lincolnelectric" is an individual ("M.D. Guo"), not the company. — [github.com/lincolnelectric](https://github.com/lincolnelectric)
- Miller's Copilot Builder with Blue IQ (August 2026) is powered by Novarc's NovAI and is proprietary (search summary). — [MillerWelds news release](https://www.millerwelds.com/fr-CA/about/news-releases/the-new-miller-copilot-builder-with-blue-iq-brings-adaptive-automation-to-real-world-fabrication)
- No public WeldCloud API documentation was found for ESAB (search summary). ESAB's InduSuite sells closed OCTOPUZ offline-programming products. — [ESAB OCTOPUZ Steps news](https://esab.com/us/nam_en/about/news-folder/octopuz-steps-software-helps-eliminate-missed-welds/)
- The GitHub user "kemppi" has 2 unrelated repositories from 2012–2013 (Scala and Python templates). No GitHub accounts were found for OTC Daihen, Panasonic welding, Miller or ITW under the names tried. "lorch" is an unrelated individual. — [github.com/kemppi](https://github.com/kemppi)
- Third-party NuGet packages for older Fronius sources exist, for example `ModelingEvolution.WeldingMachine.Fronius` (search summary). — [NuGet](https://www.nuget.org/packages/ModelingEvolution.WeldingMachine.Fronius/1.8.0)

### Inferences
- For an open project, the realistic open path to a Fronius TPS/i is an OPC UA client (for example open62541 or python-opcua) against the documented node set, or a fieldbus robot-interface module. Both are proprietary interface specifications, but neither needs closed code on the host. (Inference.)

### Gaps
- The Fronius OPC UA node set and its licence or usage terms were not read. Whether OPC UA is fast enough for in-weld control (as opposed to monitoring) is unknown.
- Kemppi WeldEye, Lorch, OTC and Panasonic developer APIs were not searched individually.

---

## Q5. Seam-tracking sensor vendors (Meta Vision, Servo-Robot, Riftek, Scansonic, Keyence, LMI Gocator, Micro-Epsilon, wenglor, SmartRay): any SDKs on GitHub with seam-tracking reference code?

### Takeaway
None publishes seam-tracking reference code. Riftek publishes a profile-acquisition SDK without a licence file. wenglor publishes MIT robot-vision integration programs for KUKA, ABB, FANUC, UR and Kassow that cover pose detection, not seam tracking. LMI and Keyence have GitHub organisations with no public repositories. No official GitHub presence was found for Meta Vision, Servo-Robot, Scansonic, Micro-Epsilon or SmartRay. In every case the seam-tracking logic is in sensor firmware or closed controller packages.

### Cited Findings
- `RIFTEK-LLC/RF62X-SDK` (pushed 2026-11-27, no licence file, 4 stars) is "a Software Development Kit for work with laser scanners series RF62X (RF627…, RF629…)". It has C core, C, C++, C#, Python and LabVIEW wrappers, and examples. No weld or seam files are in its 474-file tree. — [RF62X-SDK](https://github.com/RIFTEK-LLC/RF62X-SDK)
- Riftek also publishes RF627-Protocol, RF62X-Core and RF60XSDK, all with no licence detected. — [RIFTEK-LLC on GitHub](https://github.com/RIFTEK-LLC)
- wenglor's robot-vision repositories (all MIT, pushed 2026-10) contain controller-side programs for a "generic vision interface": `robot-vision-kuka` (KRL), `-abb` (RAPID), `-fanuc` (KAREL/TP), `-ur-polyscope5` (URCap), `-ur-polyscopex` and `-kassow-robots`. The generic-string docs cover calibration, detection and target-pose jobs in uniVision. Seam tracking is not mentioned. — [wenglor on GitHub](https://github.com/wenglor); [robot-vision-generic-string](https://github.com/wenglor/robot-vision-generic-string)
- The `lmi3d` (LMI Technologies) and `keyence` GitHub organisations exist with 0 public repositories. — [github.com/lmi3d](https://github.com/lmi3d); [github.com/keyence](https://github.com/keyence)
- Meta Vision: the literature found (2001–2014) describes serial, analogue/digital and Ethernet interfaces to ABB, Cloos, Comau, Fanuc, Kuka, Motoman and Neos, configured with Windows tools. No published SDK or open protocol was found (search summary). — [Emerald, Industrial Robot 2002](https://www.emeraldinsight.com/insight/content/doi/10.1108/ir.2002.04929daf.004/full/html); [The Fabricator](https://www.thefabricator.com/product/automationrobotics/laser-sensor-designed-for-robotic-arc-welding)
- Fairino's controller supports five laser-seam-sensor protocols (Ruineng, Chuangxiang, Quanshi, Tongzhou, Aotai) through `LoadPosSensorDriver`. Their protocols are not published by Fairino. — [fairino-cpp-sdk robot.h](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/blob/main/linux/libfairino/include/robot.h)

### Inferences
- An open project can buy a Riftek, LMI or Micro-Epsilon profile sensor and use its SDK to acquire profiles. It must then write its own seam extraction and tracking, which no sensor vendor provides openly.

### Gaps
- The LMI GoSDK, Micro-Epsilon scanCONTROL SDK and Keyence LJ-X SDK licences (distributed off GitHub) were not read.
- Servo-Robot, Scansonic and SmartRay downloads were not checked.

---

## Q6. Industrial research organisations and robot makers' official GitHub organisations: any open welding stacks with seam tracking?

### Takeaway
None was found. SwRI demonstrated vision seam tracking on a mobile manipulator (±1 mm) in internal R&D but did not mention releasing software. ROS-Industrial, SwRI, Tesseract and Fraunhofer IPA's GitHub organisations contain **no repository with weld or seam in its name or description**. Official robot-maker organisations (Yaskawa-Global, KUKA/kroshu, FANUC-CORPORATION, Doosan) publish drivers, not welding stacks. The only exception is Doosan's welding API sample, covered in Q3.

### Cited Findings
- SwRI IR&D 10-R6300, "Automated Offset Compensation for Adaptive Weld Seam Tracking" (2022-10-24 to 2023-02-24): vision offset fed a velocity PID on an arm mounted on an omnidirectional base. It held "approximately ±1 mm" of the seam centreline, with a 7 mm maximum, on a simulated steel-plate seam. No ROS or open-source release is mentioned. — [SwRI 10-R6300](https://www.swri.org/what-we-do/internal-research-development/2023/manufacturing-construction/automated-offset-compensation-adaptive-weld-seam-tracking-10-r6300)
- A related SwRI project (10-R6298) implemented coupled base–arm kinematics "to integrate with SwRI's Tesseract framework" (search summary). — [SwRI 10-R6298](https://www.swri.org/what-we-do/internal-research-development/2024/manufacturing-construction/mobile-manipulator-coordinated-motion-continuous-processing-10-r6298)
- A 2020 ROS-Industrial post describes SwRI's "hybrid perception" pipeline, which detects weld seams in 2D and projects them onto 3D (yak_ros TSDF, point_cloud_segmentation) (search summary). — [ROS-Industrial blog 2020-06-11](https://rosindustrial.org/news/2020/6/11/hybrid-perception-systems-for-process-feature-detection)
- Repository scans by name and description for weld, seam, torch, fronius or weave found 0 matches:
  - ipa320 (Fraunhofer IPA): 206 repositories
  - ros-industrial: 71
  - ros-industrial-consortium: 11
  - swri-robotics: 62
  - ros-industrial-attic: 53
  - tesseract-robotics: 28

  A code search for "weld" in ros-industrial-consortium returned only roadmapping documents and `descartes_tutorials/src/tutorial1.cpp`. — [ipa320](https://github.com/ipa320); [ros-industrial](https://github.com/ros-industrial); [ros-industrial-consortium](https://github.com/ros-industrial-consortium); [swri-robotics](https://github.com/swri-robotics)
- The ARM Institute's closest open-software project found is "Path Planning for Precision Brazing" (UC Berkeley, FANUC, Siemens, Schlumberger), which anticipates ROS libraries for brazing (search summary). — [ARM Institute project page](https://arminstitute.org/projects/path-planning-for-precision-brazing/)
- Yaskawa-Global `YMConnect` (Apache-2.0, last commit 2025-04-30) is a "Communication library for controlling Motoman robot from a custom PC application". Its headers contain no arc or weld API. — [YMConnect](https://github.com/Yaskawa-Global/YMConnect)
- KUKA's `kroshu/examples` contains `kuka_multi_robot_examples` and `moveit_example`, with no welding. — [kroshu/examples](https://github.com/kroshu/examples)
- `FANUC-CORPORATION` has fanuc_driver, fanuc_description and fanuc_driver_doc (no licence detected). A code search for "weld" found 0 hits. — [FANUC-CORPORATION on GitHub](https://github.com/FANUC-CORPORATION)

### Inferences
- The research organisations' welding work is either internal (SwRI IR&D) or funded projects whose code is not public. ROS-Industrial's open contribution to welding remains the generic planning stack (Tesseract, Descartes, Noether), already assessed in the earlier report.

### Gaps
- No open welding code was found for NIST, DFKI, AMRC, TWI, Fraunhofer IPK or Fraunhofer ILT. Their project pages were not individually searched, so this is "not found", not "confirmed absent".
- The University of Tartu "SurfMotion" thesis (open ROS package for pipe cutting and welding, 2025) surfaced in search but is academic and outside this slice. — [UT DSpace](https://dspace.ut.ee/bitstreams/bf042b4f-d464-4e35-ba7e-48ef2ba9f8c1/download)

---

## Q7. Open robot-software platforms marketed for industrial use (Intrinsic, Viam, AICA, ArtiMinds, Ready Robotics): open or closed, and do they include welding?

### Takeaway
**Intrinsic Core** (Apache-2.0, open-sourced September 2026) is the most significant new open industrial runtime. It has a real-time control framework (ICON) with hardware modules for UR, FANUC CRX, ABB, KUKA RSI and Franka, Cartesian admittance and impedance, and streaming-joint actions. Its only open reference application is machine tending, and it has **no welding code**. Viam's core is AGPL-3.0 and its modules are Apache-2.0, also with no welding module. AICA opens its SDK layers (GPL-3.0 or AGPL-3.0) with no welding code. No ArtiMinds GitHub account was found.

### Cited Findings
- `intrinsic-ai/intrinsic-core`: created 2026-09-08, pushed 2026-12-21, Apache-2.0, 858 stars, 112 forks. It describes itself as "an open, local runtime, SDK, and hardware agnostic, real-time control framework for industrial robotics". ICON is described as "deterministic control loop capable of switching controllers within a single cycle based on live sensor feedback". ROS 2 compatible, on Ubuntu 24.04 or 26.04. — [intrinsic-core README](https://github.com/intrinsic-ai/intrinsic-core)
- ICON hardware modules in the tree: `abb` (IRB 1300 configuration), `fanuc` (CRX-10iA, 10iA/L, 20iA/L, 30iA), `franka`, `kuka_rsi`, `universal_robots`, `fake` and `loopback`. ICON actions include `cartesian_admittance_action`, `cartesian_impedance`, `trajectory_tracking_action`, `streaming_joint_position`, `force_primitive`, `point_to_point_move` and `adio`. Setup guides exist for KUKA RSI and Universal Robots. — [intrinsic-core hardware_modules](https://github.com/intrinsic-ai/intrinsic-core/tree/main/intrinsic_control/intrinsic/icon/hardware_modules)
- A GitHub code search for "weld" or "seam" in intrinsic-ai returns only mesh-processing utilities (`weld_vertices.h`, `uv_seams.h`). The open reference solution is `intrinsic-omts`, "The Open Machine Tending Solution" (created 2026-07-17, Apache-2.0, 98 stars). — [intrinsic-omts](https://github.com/intrinsic-ai/intrinsic-omts)
- Earlier Flowstate guides covered ABB RWS/EGM and FANUC Stream Motion setup (8 ms cycle), per the earlier survey's notes (search summary). — [Intrinsic ABB RWS/EGM setup](https://flowstate.intrinsic.ai/docs/guides/commission_solution/set_up_robot/abb_rws_egm_setup/)
- Viam: `viamrobotics/rdk` (Viam Server) is AGPL-3.0, and `viam-modules/*` are Apache-2.0. `viam-modules/viam-fairino` (created 2026-07-30, no licence detected) wraps a Fairino arm, and its `constants.go` includes Fairino welding error strings such as "weld seam location failed". No welding module was found. — [viamrobotics/rdk](https://github.com/viamrobotics/rdk); [viam-fairino](https://github.com/viam-modules/viam-fairino)
- AICA: open repositories include `modulo` (GPL-3.0), `package-template` (AGPL-3.0, "A software development kit for creating custom extensions"), `docker-images` (MIT) and several drivers. A code search for "weld" in aica-technology returned 0 hits. — [aica-technology on GitHub](https://github.com/aica-technology)
- No GitHub organisation or user was found for ArtiMinds. — (GitHub API returned 404 for "artiminds")

### Inferences
- Intrinsic Core is a plausible future open host for a seam-tracking controller. It has sensor-driven controller switching, real-time UR, FANUC, ABB and KUKA links, and an Apache-2.0 licence. Today it provides none of the welding process layer, offline weld programming or tracking. It is three months old, so its maturity and community uptake are unproven. (Inference.)

### Gaps
- Ready Robotics' status and licence were not checked in this pass. The AICA Core runtime licence (as opposed to its SDK) was not confirmed from an official page. Whether Intrinsic Core's ICON is usable with a real robot without Intrinsic commercial services was not tested.

---

## Q8. Overall: which vendor- or industry-published open software is closest to a deployment-ready welding robot with offline programming and online tracking?

### Takeaway
None qualifies as open-source end to end. Ranked by closeness to "deployable, with both features usable through open interfaces":
1. **Fairino**: open Apache-2.0 SDKs drive closed but shipping controller features (laser seam tracking with sensor look-ahead, through-arc tracking, touch search, weaving, multi-pass, real-time offset), plus a closed, dongle-licensed 3D-vision offline tool.
2. **Doosan** and **Dobot**: open client headers or protocols for weld conditions, weaving, offset and arc tracking (Dobot), with closed implementation and no vendor offline welding tool in the open material.
3. **Tormach PathPilot Robot**: the only fully published controller application, but no welding, `TODO` licence on core packages, and discontinued hardware.
4. **Intrinsic Core**: the best open real-time platform, with no welding.

Welding-equipment and sensor makers publish no open tracking code.

### Cited Findings
- Fairino exposes laser tracking, arc tracking, wire search and real-time offset through XML-RPC to the controller, under Apache-2.0. — [fairino-cpp-sdk](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk)
- Fairino's offline tool needs a dongle and an authorisation file for the welding plugin. — [AIRLab plug.rst](https://github.com/FAIR-INNOVATION/FAIRINO-OLSPS-doc-en/blob/main/source/manual/plug.rst)
- Doosan's welding API is BSD-3 headers over a binary library. — [API-DRFL](https://github.com/DoosanRobotics/API-DRFL)
- Tormach's ZA6 EOL is dated 2026-10-02. — [Tormach Robots page](https://tormach.com/machines/robots.html)
- Tormach's core packages are licensed `TODO`. — [robot_command/package.xml](https://github.com/tormach/tormach_za_ros1/blob/noetic/src/robot_command/package.xml)
- Intrinsic Core is Apache-2.0 with no welding code. — [intrinsic-core](https://github.com/intrinsic-ai/intrinsic-core)

### Inferences
- This slice confirms and extends the earlier survey's conclusion. Vendors do not open-source the welding and tracking layer. They open the client API to closed controller features. An open-source OpenWeld must therefore still own its tracking layer, or accept a closed vendor controller (Fairino, Doosan, Dobot, or UR with Online Path Offset) as a black-box tracking executor.
- If the user's goal is "closest to deployable with both features today" and they accept closed controller internals, a **Fairino FR-series with a supported laser seam sensor** is the cheapest vendor stack found with laser tracking, arc tracking, touch sensing and 3D-vision offline programming, all scriptable from an Apache-2.0 SDK. Independent verification of tracking accuracy under a real arc was not found. (Inference.)
- For a fully open base, nothing from vendors changes the earlier recommendation of Tesseract plus an OpenWeld-owned tracking layer.

### Gaps
- No independent, quantified evaluation was found of Fairino, Doosan or Dobot controller-native seam tracking under a real arc.
- No vendor-published deployment case with named customers was found for cobot laser seam tracking. Fairino's brochure references case videos but names no customers.
