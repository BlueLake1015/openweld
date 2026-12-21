# Real-time path-correction interfaces, their open drivers, and arm hardware for an online seam-tracking weld cell

Scope: the robot side of online seam tracking, meaning the interface that takes sensor corrections while a weld is running, the open-source drivers for it, and the arms that can carry a TIG torch. Research date: 2026-12-21. GitHub maintenance data comes from the GitHub GraphQL/REST API on that date. "Substantive" commits leave out CI, dependabot, README and licence housekeeping. Primary sources were read directly where possible. Where a fact comes only from a search-engine summary or a third-party blog, it is labelled "(search summary)" or "(third-party)".

Terminology used below:
- **Superimposed / true path correction**: the robot controller runs its own programmed path, and the external system sends only small offsets that the controller adds to it.
- **Replacing / streaming**: the external PC streams the entire motion as joint or pose setpoints, with corrections already folded in. The PC then owns path interpolation, timing and smoothness.

---

## Q1. Achievable correction rate and latency per interface; joint vs Cartesian; superimposed vs replacing

### Takeaway
Only four interfaces found offer true superimposed correction of a controller-executed path:
- ABB EGM Path Correction: path-frame offsets on `EGMMoveL`/`EGMMoveC`, but slow, about 48 ms per update.
- KUKA RSI: 4 ms or 12 ms cycle, corrects the running KRL motion.
- Universal Robots Online Path Offset: `path_offset_set` applied every 2 ms (500 Hz), PolyScope 5.6.0 or later.
- Fairino `ServoCart`: incremental mode in the base or tool frame. This is incremental streaming rather than a documented offset on a running program.

All other fast interfaces replace the path: ABB EGM position guidance (4 ms), UR `servoj` (500 Hz), FANUC Stream Motion (8 ms, 1 ms with an option), Doosan RT (up to 1 kHz), xArm servo mode (up to 250 Hz), JAKA/Dobot servo, MotoROS2 point queue (4 ms increments behind a buffer of up to 0.8 s), and PAROL6 `servo_l`/`servo_j` (100 Hz). With these, the host must stream the whole weld path.

### Cited findings

**ABB (IRC5 / OmniCore), Externally Guided Motion (EGM)**
- EGM has three modes: joint target, pose target (in a given tool and work-object frame), and path correction. Joint and pose targets are streamed "every 4 ms" (250 Hz). "EGM correction operates a relatively slow update period of 48 ms." — [abb_motion_program_exec EGM docs](https://abb-motion-program-exec.readthedocs.io/en/latest/egm.html)
- Path correction is superimposed. `EGMMoveL`/`EGMMoveC` "provide similar behavior to the normal MoveL and MoveC commands, but add the offset provided by EGM". The offset is in millimetres in "path coordinates", which follow the direction of travel. — [abb_motion_program_exec EGM docs](https://abb-motion-program-exec.readthedocs.io/en/latest/egm.html)
- A University of Stavanger master's thesis reportedly gives 24 ms as the fastest EGM Path Correction sampling period (search summary; the page did not resolve for direct reading). — [UiS Brage record](https://uis.brage.unit.no/uis-xmlui/handle/11250/3089211)
- The ABB application manual is "Externally Guided Motion RW6", 3HAC073319-001. The search summary reports a latest revision L dated 2026-03-03, with sections on EGM Path Correction and the `EGMActMove`, `EGMMoveL` and `EGMMoveC` instructions. The PDF returned HTTP 403 to direct fetch, so the manual's own cycle-time figures could not be verified. — [ABB library 3HAC073319-001](https://library.abb.com/d/3HAC073319-001)
- The licensed option is "Externally Guided Motion (689-1)" for RobotWare 6, and abb_libegm needs RobotWare 6.07.01 or later. — [abb_libegm README](https://github.com/ros-industrial/abb_libegm)
- An Intrinsic Flowstate guide reports testing on OmniCore with RobotWare 7.18 and EGM option 3124-1 (search summary). — [Intrinsic ABB RWS/EGM setup](https://flowstate.intrinsic.ai/docs/guides/commission_solution/set_up_robot/abb_rws_egm_setup/)
- abb_libegm "supports the following EGM modes: Joint Mode, Pose Mode" over the UDP variant of EGM. Path correction is **not** listed. — [abb_libegm README](https://github.com/ros-industrial/abb_libegm)
- abb_motion_program_exec (Python, IRC5) supports "EGM … for joint target, pose target, and path correction modes". — [abb_motion_program_exec README](https://github.com/rpiRobotics/abb_motion_program_exec)

**KUKA (KR C4 / KR C5 / iiQKA.OS2), RobotSensorInterface (RSI) and FRI**
- The official KUKA ROS 2 driver documents the RSI cycle as "either 1 (4 ms) or 2 (12 ms), depending on the controller setup". The iiQKA.OS2 mxAutomation RSI setup accepts only 4 ms. — [kuka-ros/kuka_drivers doc/1_RSI.md](https://github.com/kuka-ros/kuka_drivers/blob/HEAD/kuka_drivers/doc/1_RSI.md)
- The ROS driver's RSI context is `rsi_joint_pos.rsix`, and its ros2_control interfaces command joint positions, with optional velocities and torques. The ROS path is therefore joint-space streaming that replaces the path. — [kuka-ros/kuka_drivers doc/1_RSI.md](https://github.com/kuka-ros/kuka_drivers/blob/HEAD/kuka_drivers/doc/1_RSI.md)
- KUKA's product page describes RSI as "real-time processing within 4 ms" (search summary). — [KUKA.RobotSensorInterface](https://www.kuka.com/en-de/products/robot-systems/software/hub-technologies/kuka_robotsensorinterface)
- A PeerJ CS paper reports 12 ms in RSI version 2 and 4 ms in version 3, with the 12 ms mode kept (search summary). — [PeerJ CS 304](https://peerj.com/articles/cs-304)
- A KUKA RSI 2.3 document (2009) describes RSI as "influence on the robot motion or path planning by means of the data exchange via Ethernet" (search summary). — [Scribd RSI doc](https://www.scribd.com/doc/260300204/Kuka-Robot-Interface)
- RSI Cartesian (`POSCORR`) and axis (`AXISCORR`) corrections superimposed on running KRL motion are described only by third-party troubleshooting blogs. These are weak sources, and they also disagree on cycle times (2 ms vs 12 ms). — [industrialmonitordirect POSCORR/AXISCORR](https://industrialmonitordirect.com/blogs/knowledgebase/kuka-rsi-poscorr-axiscorr-motion-execution-order-fix)
- KUKA's own arc seam-tracking product, KUKA.SeamTech Tracking, "makes use of a powerful real-time protocol" over Ethernet. The protocol is not named. — [KUKA.SeamTech](https://www.kuka.com/en-de/products/robot-systems/software/application-software/kuka_seamtech)
- kroshu/kuka_drivers also provides the "EKI + RSI, iiQKA EAC, and Sunrise FRI drivers", with FRI for the LBR iiwa. — [kroshu/kuka_drivers README](https://github.com/kroshu/kuka_drivers)

**Universal Robots (e-Series, PolyScope 5 / PolyScope X)**
- **Online Path Offset** is true superimposed correction. `path_offset_enable()` followed by `path_offset_set(offset, frame)` applies a 6-DoF offset "each control cycle". The e-Series runs at 500 Hz, so the offset updates every 2 ms. Frame 2 is TCP and frame 3 is the motion frame. `path_offset_set_alpha_filter()` smooths the offset. The feature was released in PolyScope 5.6.0, is aimed mainly at weaving for welding and dispensing, and the article says the robot "can in principle be fully controlled by feeding the controller offsets from an external source". — [UR article: overlaying custom motion](https://universal-robots.com/articles/ur-articles/modify-robot-trajectory-by-overlaying-custom-motion)
- The SW10.12 (PolyScope X) script manual warns against using path offset together with Conveyor Tracking and/or Force (search summary). — [UR SW10.12 path_offset_enable](https://www.universal-robots.com/manuals/EN/HTML/SW10_12/Content/prod-scriptmanual/all_scripts/path_offset_enable().htm)
- The path_offset functions are documented in both the SW5 and PolyScope X script manuals. — [UR path_offset_set (SW5.19)](https://www.universal-robots.com/manuals/EN/HTML/SW5_19/Content/prod-scriptmanual/G5/path_offset_set(offset,type).htm)
- In the UR ROS 2 driver, `forward_position_controller` "interfaces the URScript function servoj(...)", and `twist_controller` maps to `speedl(...)`. The driver also has `passthrough_trajectory_controller`, which forwards whole trajectories for execution on the robot, plus a scaled JTC and `motion_primitive_forward_controller` (moveL/moveC primitives). — [UR ROS 2 driver: position_velocity_control.rst](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver/blob/main/ur_robot_driver/doc/usage/position_velocity_control.rst)
- The driver's `features.rst` table still lists "Cartesian twist-based control: no", which contradicts the controllers doc. It is likely stale. — [features.rst](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver/blob/main/ur_robot_driver/doc/features.rst)
- GitHub code search returned 0 hits for `path_offset` in both Universal_Robots_Client_Library and Universal_Robots_ROS2_Driver (checked 2026-12-21). Online Path Offset therefore has to be driven from a custom URScript, for example one fed by RTDE registers. That last part is an inference.

**FANUC (R-30iB Plus / R-50iA), official ROS 2 driver over Stream Motion (J519)**
- Requires J519 Stream Motion and R912 Remote Motion, or S636 External Control Package. It does not need J568/J570. Minimum controller software: R-30iB Plus V9.40P/81, Mini Plus V9.40P/77, R-50iA V10.10P/26. — [fanuc_driver_doc system_requirements.md](https://github.com/FANUC-CORPORATION/fanuc_driver_doc/blob/HEAD/docs/environment/system_requirements.md)
- With an R-50iA controller and option S647 "STMO/HSPD COMM ADD-ON", the motion control rate "can be increased up to 1kHz". Some options and models are incompatible with S647. — [fanuc_driver_doc how_to_configure_1khz_mode.md](https://github.com/FANUC-CORPORATION/fanuc_driver_doc/blob/HEAD/docs/fanuc_driver/how_to_configure_1khz_mode.md)
- The default J519 rate is 125 Hz (8 ms), with "joint and Cartesian position control over a UDP connection". — [ROS Answers](https://answers.ros.org/answers/371116/revisions); 8 ms cycle also in [Intrinsic FANUC Stream Motion setup](https://flowstate.intrinsic.ai/docs/guides/commission_solution/set_up_robot/fanuc_stream_motion_setup/) (both search summaries)
- Driver features: scaled JTC; "automatic smoothing if command exceeds acceleration and jerk limits"; forward position controller (driver v2.0.0+, controller V9.40P/84+); GPIO at motion rate; an RMI controller (driver v2.3.0+) that sends TP instructions and is not real-time; extended-axis support in v2.5.0. — [fanuc_driver_overview.md](https://github.com/FANUC-CORPORATION/fanuc_driver_doc/blob/HEAD/docs/fanuc_driver/fanuc_driver_overview.md)
- FANUC describes Stream Motion as letting external devices "send real-time trajectory data directly to the robot controller for execution". This is replacing-type, not an offset. — [FANUC America Stream Motion](https://www.fanucamerica.com/products/software/stream-motion) (search summary)

**Yaskawa Motoman, MotoROS2 (DX200 / YRC1000 / YRC1000micro)**
- MotoROS2 has two motion paths. One is `FollowJointTrajectory` (issue #85 covers its "200 pt maximum trajectory length limit"). The other is the point-streaming `queue_traj_point` service (MotoROS2 0.0.15 and later, after `start_point_queue_mode`), which returns `BUSY` while the previous point is still being processed. — [MotoROS2 ros_api.md](https://github.com/Yaskawa-Global/motoros2/blob/main/doc/ros_api.md); [README](https://github.com/Yaskawa-Global/motoros2)
- A Yaskawa maintainer explains that each queued point is "broken up into small 4 ms increments (same mechanism as FJT)". The increment buffer holds 200 increments, which "gives you 0.8 seconds of queued increments". A user reported it "happily streams 10 points/sec indefinitely" on an HC10DTP + YRC1000micro. — [MotoROS2 issue #508](https://github.com/Yaskawa-Global/motoros2/issues/508)
- MotoROS2 0.2.1 is **not** compatible with "Simple Connect", which Yaskawa America installs "primarily … on robots that were purchased with an arc-welding configuration". It must be removed to run MotoROS2. MotoROS2 also "currently does not support Cartesian motion". — [MotoROS2 README](https://github.com/Yaskawa-Global/motoros2)

**Doosan, Real-time External Control (DRFL)**
- A UDP channel at up to 1 kHz offers `servoj_rt`, `servol_rt`, `speedj_rt`, `speedl_rt` and `torque_rt`. The external PC needs a real-time OS; the example streams `servoj_rt` at 1 kHz from a SCHED_FIFO thread (search summary). — [Doosan API manual: Realtime External Control](https://doosanrobotics.github.io/doosan-robotics-api-manual/GL013302/introduction/realtime/index.html)
- Caveat: the API 1.31 page calls the current `servoj_rt` "premature" and recommends fTargetTime of 20 ms or more, or `speedj_rt` at 1 ms (search summary). — [Doosan API 1.31 servoj_rt](https://manual.doosanrobotics.com/en/api/1.31/publish/cdrflex-servoj_rt)

**UFACTORY xArm (xArm 5/6/7, 850, Lite 6)**
- `set_servo_cartesian` / `set_servo_angle_j` need Mode 1. Recommended send rates differ by document: 30–250 Hz ([UFACTORY help](https://help.ufactory.cc/en/articles/3973629-guide-to-use-the-interface-set_servo_cartesian-and-set_servo_anagle_j)), 50–200 Hz with motion "may not be continuous under 50Hz" ([UFACTORY servo-mode guide](https://docs.supportarticle.ufactory.cc/support_articles/developer/ufactory-servo-mode-guide.html)), and 20–100 Hz with steps under 10 mm ([xarm_ros examples](https://docs.ufactory.cc/xarm_ros/examples)). The controller's maximum receive rate is 250 Hz, and the command "has no buffer, only execute the latest received target point" ([xArm manual p.184](https://www.manualslib.com/manual/3211390/Ufactory-Xarm.html?page=184)). (All search summaries.)

**Fairino (FR3/5/10/16/20/30)**
- `ServoJ(...)` and `ServoCart(mode, desc_pose, …, cmdT, filterT, gain)` exist. `ServoCart` modes: 0 = absolute (base frame), 1 = incremental (base frame), 2 = incremental (tool frame). `cmdT` is the command period, recommended 0.001–0.016 s. `filterT` and `gain` are "temporarily not open". `ServoMoveStart`/`ServoMoveEnd` bracket the stream over XML-RPC or UDP port 20007. The ServoJ example loop uses an 8 ms period. — [Fairino C++ SDK manual 3.9.7, Robot movement](https://fairino-doc-it.readthedocs.io/3.9.7/_sources/SDKManual/CPPRobotMovement.rst.txt)
- Fairino's FRLua manual has Arc Tracking and Laser Tracking sections, and the welding brochure describes wire-touch seam detection and point-cloud seam recognition (search summary; content not read). — [FRLua manual](https://fairino-doc-de.readthedocs.io/latest/_downloads/42de695c8c372a764d5fb05343e043bf/FRLua%20programming%20script%20user%20manual.pdf); [FAIRINO Welding Brochure](https://fairino-doc-pl.readthedocs.io/latest/_downloads/31ce0702d9221f204095ae5887861f33/FAIRINO%20Welding%20Brochure.pdf)

**JAKA, Dobot, Elite, Kassow, Franka**
- JAKA: `servo_move_enable` and `servo_p` (Cartesian servo). "In servo motion mode, the robot controller does not perform motion planning." The guide covers controller versions 1.7.0.38–1.7.2. No cycle time found. — [JAKA SDK-FT guide](https://www.jaka.com/docs/downloads/SDK/SDK-FT.pdf) (search summary)
- Dobot (V4): real-time feedback on port 30004 "every 8ms". The V4.6.6 guide (2026-05-27) "corrected the execution time range for ServoP and ServoJ", but the range itself was not visible (search summary). — [Dobot TCP/IP guide V4.6.6](https://a.storyblok.com/f/298593/x/ce7fbaa06a/dobot-tcp_ip-remote-control-interface-guide-v4-6-6_20260527_en.pdf)
- Elite CS: the ROS 2 driver needs an "External Control" task node running on the robot, which is UR-like. The C++ SDK needs controller software 2.15.0 or later. No servo rate found. — [ROS index elite_robots_driver](https://index.ros.org/p/elite_robots_driver/)
- Kassow: the KORD API runs over UDP, and a community ros2_control plugin streams `directJControl` commands. It is described as a starting point "to be modified and tested by experienced user". No official rate found. — [Bosch Rexroth community: MoveIt2 on ctrlX for Kassow](https://community.boschrexroth.com/ctrlx-automation-how-tos-qmglrz33/post/moveit2-ros2-snap-on-ctrlx-core-for-kassow-robots-joystick-control-84wWJDbrmjYnLEo)
- Franka: libfranka offers "Real-time communication" and recommends a PREEMPT_RT kernel and 1000BASE-T Ethernet. — [libfranka README](https://github.com/frankarobotics/libfranka)

**PAROL6** (details in Q5): servo streaming at a 100 Hz control loop, with absolute joint or pose targets only. — [PAROL6-python-API config.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/config.py)

### Inferences
- For "industry-standard" online seam tracking, the architecture that matches how commercial seam trackers work is a controller-executed weld program plus superimposed sensor offsets. Three interfaces fit: UR Online Path Offset at 2 ms, KUKA RSI at 4/12 ms (if `POSCORR`-style correction is confirmed in the official RSI manual), and ABB EGM Path Correction at roughly 24–48 ms. The program then stays portable to offline programming (OLP) tools such as RoboDK or the vendor's simulator.
- At 48 ms, ABB EGM path correction is usable for TIG seam tracking. TIG travel is typically slow, about 1–5 mm/s, which is an assumption not checked here; that is only 0.05–0.25 mm of travel per update. The rate is too slow for high-frequency weaving.
- Replacing-type interfaces (EGM pose 4 ms, UR servoj, FANUC J519, Doosan RT, xArm Mode 1, PAROL6 `servo_l`) can do seam tracking too. In that case OpenWeld itself becomes the path interpolator: it streams the offline-planned path and adds offsets on the host. The program is then no longer a vendor-native weld program, and a stream dropout stops or brakes the robot. This is the architecture OpenWeld would need on PAROL6 anyway.
- MotoROS2 is a poor fit for low-latency correction. Corrections pass through up to 0.8 s of queued 4 ms increments, motion is joint-space only, and it is incompatible with Simple Connect, which ships on Yaskawa America arc-welding robots.

### Gaps
- ABB's official EGM manual figures (minimum path-correction period, end-to-end latency) could not be read because the PDF returned 403. The 48 ms figure is from abb_motion_program_exec docs and the 24 ms figure is from a search summary of a thesis.
- No official KUKA RSI manual was read. Superimposed `POSCORR` behaviour and the RSI licence name for KSS 8.x/9.x rest on third-party sources.
- Official FANUC J519 default period (8 ms vs 4 ms) and its Cartesian-mode details were not read in a FANUC manual.
- JAKA, Elite, Dobot and Kassow servo periods and latency were not found. Franka's FCI rate was not verified in this pass.
- Measured end-to-end latency (sensor to motion) for any interface was not found in a primary source.

---

## Q2. Middleware: ros2_control, MoveIt Servo, Tesseract online planning, MoveIt Hybrid Planning

### Takeaway
ROS 2 offers no vendor-neutral "external guided motion / path-offset" abstraction. The common denominators are:
- ros2_control `forward_command_controller` (raw joint streaming, used by UR and FANUC);
- MoveIt Servo (twist, joint-jog and pose-tracking inputs, 100 Hz default);
- MoveIt Hybrid Planning (global plan plus a reactive local planner; used in a UR10e laser-scanner welding demo);
- Tesseract's online-planning example.

Each of these replaces the path. None feeds a vendor's native superimposed-offset channel.

### Cited findings
- FANUC ships a `fanuc_forward_command` package that uses `forward_command_controller` from ros2_controllers "to forward command signals directly to robot joints". — [fanuc_driver fanuc_forward_command README](https://github.com/FANUC-CORPORATION/fanuc_driver/blob/HEAD/fanuc_forward_command/README.md)
- UR `forward_position_controller` is a `ForwardCommandController` with `interface_name: position`, mapped to `servoj`, and is "useful for servoing applications (such as moveit_servo)". — [UR driver docs](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver/blob/main/ur_robot_driver/doc/usage/position_velocity_control.rst)
- MoveIt Servo parameters: `publish_period` default 0.01 s (100 Hz). Inputs are twist commands (`~/delta_twist_cmds`), joint jog, and pose commands (`~/pose_target_cmds`). Scale limits apply to "Cartesian and pose tracking commands". Collision checking slows the robot near obstacles. — [moveit_servo servo_parameters.yaml](https://github.com/moveit/moveit2/blob/main/moveit_ros/moveit_servo/config/servo_parameters.yaml)
- The AR4 ROS driver ships a MoveIt Servo config with `publish_period: 0.04` (25 Hz) that outputs `JointTrajectory` to the JTC. — [ar4_ros_driver moveit_servo.yaml](https://github.com/Annin-Robotics/ar4_ros_driver/blob/main/annin_ar4_moveit_config/config/moveit_servo.yaml)
- Tesseract includes an `online_planning_example` (C++ in tesseract_planning/examples, plus a ROS 2 launch in tesseract_ros2). — [tesseract_planning tree](https://github.com/tesseract-robotics/tesseract_planning); [tesseract_ros2](https://github.com/tesseract-robotics/tesseract_ros2)
- "A UR10e welding application demo using online motion planning based on MoveIt's Hybrid Planning pipeline" includes a `servo_keyboard_input` node. Last push 2026-04-01; no licence detected by GitHub. — [gautz/UR10e_welding_demo](https://github.com/gautz/UR10e_welding_demo)
- PickNik's Hybrid Planning document describes this as a UR10e demo with a wrist-mounted laser scanner tracing the seam (search summary). — [PickNik Hybrid planning PDF](https://picknik.ai/docs/Hybrid_planning.pdf)
- SurfMotion (University of Tartu, 2025) is a ROS 2/MoveIt pipeline for pipe cutting and welding. It integrates MoveIt Servo and reports sub-millimetre path-tracking accuracy (search summary). — [SurfMotion thesis](https://dspace.ut.ee/bitstreams/bf042b4f-d464-4e35-ba7e-48ef2ba9f8c1/download)

### Inferences
- A practical portable design is a small OpenWeld-owned "correction layer". It takes the offline weld path plus streaming seam offsets in path coordinates and emits either:
  (a) vendor-native offsets (UR `path_offset_set`, EGM path correction, RSI), or
  (b) corrected poses for MoveIt Servo pose tracking, a forward position controller, or PAROL6 `servo_l`.
- MoveIt Servo pose tracking at 100 Hz roughly matches the PAROL6 100 Hz control loop. It is not an industrial-grade, deterministic real-time path because it runs in ROS userspace.

### Gaps
- No published latency benchmark of MoveIt Servo, or of a forward position controller on real industrial hardware, was found in this pass.
- No ROS 2 package was found that exposes UR Online Path Offset or ABB EGM path correction as a ros2_control interface.

---

## Q3. Maintenance status and licences of the open drivers (as of 2026-12-21)

### Takeaway
Actively maintained, permissively licensed ROS 2 drivers:
- Universal Robots (very active);
- KUKA (now an official kuka-ros org plus kroshu);
- FANUC (official driver, v2.5.0 on 2026-11-30, launched 2025);
- Doosan, Franka, xArm, Fairino, ros2_control, MoveIt 2 and Tesseract.

Stale:
- ABB's open stack: abb_libegm, abb_librws and abb_robot_driver have had no substantive commits since 2023. abb_ros2's last functional fix was 2025-07, and it describes only the IRB1200-5/0.9.
- kuka_experimental (superseded), abb_motion_program_exec, Thor, Moveo and Arctos.

MotoROS2 is maintained, but its last release was 2025-06. JAKA, Fairino ROS 2, Elite ROS 2 and mycobot_ros2 carry no licence file that GitHub detects.

### Cited findings (GitHub API, 2026-12-21)
| Repo | Last push | Last substantive commit / release | Licence | Open issues | Status |
|---|---|---|---|---|---|
| [ros-industrial/abb_libegm](https://github.com/ros-industrial/abb_libegm) | 2024-01-04 | 2023-02-22 (maintainer update); no releases | BSD-3-Clause | 19 | **Stale** |
| [ros-industrial/abb_librws](https://github.com/ros-industrial/abb_librws) | 2024-08-19 | 2023-02-22 | BSD-3-Clause | 22 | **Stale** |
| [ros-industrial/abb_robot_driver](https://github.com/ros-industrial/abb_robot_driver) (ROS 1) | 2025-05-27 | 2023-02 (2025-05 README only) | BSD-3-Clause | 15 | **Stale** |
| [PickNikRobotics/abb_ros2](https://github.com/PickNikRobotics/abb_ros2) | 2026-09-08 | 2025-07-14 "Fix robot connection check"; 2026-09 licence/NOTICE only | Apache-2.0 | 15 | **Near-stale**. README: "IRB1200-5-0.9 is the only robot that has robot description and config files"; uses abb_libegm, so joint/pose EGM only |
| [rpiRobotics/abb_motion_program_exec](https://github.com/rpiRobotics/abb_motion_program_exec) | 2024-11-01 | 2024-11-01 | Apache-2.0 | — | **Stale**; IRC5; supports EGM path correction |
| [kuka-ros/kuka_drivers](https://github.com/kuka-ros/kuka_drivers) (official KUKA) | 2026-12-18 | active | Apache-2.0 | — | Active; RSI-only and mxAutomation+RSI |
| [kroshu/kuka_drivers](https://github.com/kroshu/kuka_drivers) | 2026-12-11 | 2026-12-10; releases 2.0.0 (2026-08-07), 1.1.0 (2026-07-29) | Apache-2.0 | 13 | Active; EKI+RSI, iiQKA EAC, Sunrise FRI |
| [ros-industrial/kuka_experimental](https://github.com/ros-industrial/kuka_experimental) (ROS 1, kuka_rsi_hw_interface) | 2025-05-28 | 2025-05 CI only | Apache-2.0 | 19 | **Stale / superseded** |
| [Yaskawa-Global/motoros2](https://github.com/Yaskawa-Global/motoros2) | 2026-12-02 | release 0.2.1 2025-06-30; 2026 commits mostly CI/config | Apache-2.0 (README badge; LICENSES dir; distributed as a binary `.out` loaded on the controller) | 66 | Maintained; maintainer replied within a day on #508 (2026-09) |
| [FANUC-CORPORATION/fanuc_driver](https://github.com/FANUC-CORPORATION/fanuc_driver) (official) | 2026-11-30 | v2.5.0 and v1.7.0 released 2026-11-30 | LICENSES dir: Apache-2.0, BSD-2/3, MIT (SPDX headers Apache-2.0; not detected by GitHub) | 46 | Active |
| [UofI-CDACS/fanuc_ros2_drivers](https://github.com/UofI-CDACS/fanuc_ros2_drivers) | 2025-12-09 | 2025-12-09 | none detected | 1 | Low activity |
| [gavanderhoorn/fanuc_driver_exp](https://github.com/gavanderhoorn/fanuc_driver_exp) | 2022-04-05 | 2021 | Apache-2.0 | 6 | **Stale** |
| [UniversalRobots/Universal_Robots_ROS2_Driver](https://github.com/UniversalRobots/Universal_Robots_ROS2_Driver) | 2026-12-18 | 6.3.1 (2026-11-20) | BSD-3-Clause | 32 | Very active |
| [UniversalRobots/Universal_Robots_Client_Library](https://github.com/UniversalRobots/Universal_Robots_Client_Library) | 2026-12-18 | 2.19.1 (2026-12-18) | Apache-2.0 | 10 | Very active |
| [UniversalRobots/RTDE_Python_Client_Library](https://github.com/UniversalRobots/RTDE_Python_Client_Library) | 2026-10-02 | v2.7.12 (2025-06-30) | BSD-3-Clause | 3 | Maintained |
| [DoosanRobotics/doosan-robot2](https://github.com/DoosanRobotics/doosan-robot2) | 2026-12-04 | "release 20261204" | Apache-2.0 | 8 | Active |
| [frankarobotics/libfranka](https://github.com/frankarobotics/libfranka) / [franka_ros2](https://github.com/frankarobotics/franka_ros2) | 2026-09 / 2026-12-09 | 0.21.3 (2026-07-30) / v3.6.2 (2026-12-09) | Apache-2.0 | 4 / 4 | Active |
| [xArm-Developer/xarm_ros2](https://github.com/xArm-Developer/xarm_ros2) | 2026-12-04 | 2026-12-01 URDF fix; C++ SDK v1.18.2 | BSD-3-Clause | 80 | Active (high open-issue count) |
| [xArm-Developer/xArm-Python-SDK](https://github.com/xArm-Developer/xArm-Python-SDK) | 2026-12-16 | 2026-12-16 | BSD-3-Clause | 55 | Active |
| [FAIR-INNOVATION/frcobot_ros2](https://github.com/FAIR-INNOVATION/frcobot_ros2) | 2026-12-15 | release V3.0.0.1_RobotV4.0.2 (2026-12-15) | **no licence file** | 27 | Active, but no licence |
| [FAIR-INNOVATION/fairino-python-sdk](https://github.com/FAIR-INNOVATION/fairino-python-sdk) | 2026-11-24 | v2.3.2 (2026-11-24) | Apache-2.0 | 20 | Active |
| [JAKARobotics/jaka_ros2](https://github.com/JAKARobotics/jaka_ros2) | 2026-12-09 | 2026-12-09 | **no licence file** | 2 | Active, but no licence |
| [Dobot-Arm/DOBOT_6Axis_ROS2_V4](https://github.com/Dobot-Arm/DOBOT_6Axis_ROS2_V4) / [TCP-IP-Python-V4](https://github.com/Dobot-Arm/TCP-IP-Python-V4) | 2026-11 | 2026-11-06 "Fixed some bugs" | MIT | 16 / 6 | Active |
| [Elite-Robots/Elite_Robots_CS_ROS2_Driver](https://github.com/Elite-Robots/Elite_Robots_CS_ROS2_Driver) / [Elite_Robots_CS_SDK](https://github.com/Elite-Robots/Elite_Robots_CS_SDK) | 2026-08-31 / 2026-09-18 | 2026-07-23 / 1.4.7 (2026-07-17) | **none** / MIT | 2 / 0 | Active, small community (5 and 9 stars) |
| [ros-controls/ros2_control](https://github.com/ros-controls/ros2_control), [ros2_controllers](https://github.com/ros-controls/ros2_controllers) | 2026-12-19 / 2026-12-20 | active (ros2_controllers 6.11.1) | Apache-2.0 | 88 / 101 | Very active |
| [moveit/moveit2](https://github.com/moveit/moveit2) | 2026-12-18 | active | BSD-3-Clause | 339 | Very active |
| [tesseract-robotics/tesseract](https://github.com/tesseract-robotics/tesseract), [tesseract_planning](https://github.com/tesseract-robotics/tesseract_planning) | 2026-12-17 / 2026-12-21 | 0.35.0 (2026-05-28) | per-file Apache-2.0 / BSD-2 / BSD-3 | 32 / 29 | Very active |
| [PCrnjak/PAROL6-python-API](https://github.com/PCrnjak/PAROL6-python-API) | 2026-11-11 | v0.8.1 (2026-09-20); HEAD 6f17f41 (2026-10-24) | GPL-3.0 | 0 | Active (single maintainer) |
| [Source-Robotics/PAROL6-Desktop-robot-arm](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm) | 2026-12-01 | V1.1 (2026-11-04) | CERN-OHL-S-2.0 | 0 | Active (BOM/docs) |
| [Annin-Robotics/ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver) (official fork of [ycheng517/ar4_ros_driver](https://github.com/ycheng517/ar4_ros_driver)) | 2026-06-09 / 2026-04-04 | 2026-06 / 3.0.0 (2024-12-03) | MIT | 1 / 8 | Maintained, low velocity |
| [AngelLM/Thor](https://github.com/AngelLM/Thor) | 2025-05-09 | v2.1.1 (2021) | CC-BY-SA-4.0 | 4 | **Stale** |
| [BCN3D/BCN3D-Moveo](https://github.com/BCN3D/BCN3D-Moveo) | 2022-03-01 | 2016-10-03 | MIT | 42 | **Abandoned** |
| [Arctos-Robotics/arctosgui](https://github.com/Arctos-Robotics/arctosgui) / [cr0Kz/ros2_arctos](https://github.com/cr0Kz/ros2_arctos) | 2025-03-01 / 2025-10-03 | 2025-03 / 2024-12 | none / Apache-2.0 | 0 / 6 | **Stale** |
| [TheRobotStudio/SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100) / [huggingface/lerobot](https://github.com/huggingface/lerobot) | 2026-11-20 / 2026-12-20 | v0.7.1 (2026-12-10) for lerobot | Apache-2.0 | 69 / 313 | Very active (machine-learning focus) |
| [elephantrobotics/pymycobot](https://github.com/elephantrobotics/pymycobot) / [mycobot_ros2](https://github.com/elephantrobotics/mycobot_ros2) | 2026-12-14 / 2026-12-16 | v4.0.8 (2026-12-03) | MIT / none detected | 2 / 2 | Active |

### Inferences
- An ABB-based platform would mean adopting abb_libegm/abb_ros2 code that is effectively unmaintained, and adding EGM path-correction support yourself. abb_libegm lacks it, and the Python abb_motion_program_exec has it but is stale and IRC5-only.
- FANUC's official driver is the newest well-resourced industrial option, but it is replacing-type streaming (J519), not offset-type.
- Repos with no licence file (frcobot_ros2, jaka_ros2, Elite ROS 2 driver, mycobot_ros2) are "all rights reserved" by default, which matters for an open-source base project. This is a general copyright default, not legal advice.

### Gaps
- Issue-responsiveness was sampled only for MotoROS2 (#508). Median response times for the other repos were not computed.
- Whether abb_ros2 works with OmniCore / RobotWare 7 EGM was not confirmed.

---

## Q4. Evidence that these interfaces have been used for seam tracking or welding

### Takeaway
Primary evidence found:
- ABB EGM closed-loop laser seam tracking (Lund, friction stir welding on an IRB 7600, within 0.5 mm);
- UR's own Online Path Offset documentation framed around weaving for welding;
- KUKA's commercial SeamTech over a real-time Ethernet protocol;
- a ROS 2 / MoveIt laser-scanner welding demo on a UR10e (Hybrid Planning);
- a ROS 2 + Yaskawa HC10 + LMI Gocator welding paper (2026);
- vendor-integrated seam tracking on Fairino.

No paper was found that pairs RSI, RTDE `servoj` or xArm servo mode specifically with laser seam tracking.

### Cited findings
- Karlsson, Bagge Carlson, De Backer, Holmstrand, Robertsson and Johansson, "Robotic Seam Tracking for Friction Stir Welding under Large Contact Forces", 7th Swedish Production Symposium, 2016. Setup: ABB IRB 7600 on IRC5 with an external Meta Systems laser seam tracker. "Externally Guided Motion (EGM) interface was used" over Ethernet/UDP. A PI controller computed a "position reference change Δx_t to send to EGM", in a cascade with EGM as the inner loop. The seam was kept "within the required accuracy of 0.5 mm"; sensor accuracy was ±0.1 mm. — [Lund University post-print PDF](https://lup.lub.lu.se/search/files/55581640/karlsson2016roboticseam.pdf)
- UR markets Online Path Offset mainly for weaving in welding and dispensing. — [UR article](https://universal-robots.com/articles/ur-articles/modify-robot-trajectory-by-overlaying-custom-motion)
- A third-party laser seam tracker (GarLine C) is sold as plug-and-play for UR (marketing, search summary). — [Schweissen & Schneiden exhibitor page](https://www.schweissen-schneiden.com/joining-cutting-surfacing/exhibitor-list/detail/garmo-instruments-sl-d00a5)
- KUKA.SeamTech Tracking tracks seams during welding with triangulation sensors over a real-time Ethernet protocol. — [KUKA.SeamTech](https://www.kuka.com/en-de/products/robot-systems/software/application-software/kuka_seamtech)
- arXiv 2607.06150 uses ROS 2 with an "HC10 industrial robotic manipulator equipped with an LMI Gocator 2618A laser profile scanner", planned with MoveIt, acquiring 2D profiles while the arm executed the trajectory (search summary; open-source status not verified). — [arXiv 2607.06150](https://arxiv.org/pdf/2607.06150)
- The UR10e Hybrid Planning welding demo (Fraunhofer IPA / PickNik) has public source. — [gautz/UR10e_welding_demo](https://github.com/gautz/UR10e_welding_demo); [PickNik Hybrid planning](https://picknik.ai/docs/Hybrid_planning.pdf)
- Foundational 6D laser seam-tracking work: Fridenfalk & Bolmsjö, Industrial Robot, 2003, DOI 10.1108/01439910310492202. — [Emerald](https://www.emerald.com/insight/content/doi/10.1108/01439910310492202/full/html)
- Fairino welding: the FRLua manual has "Arc Tracking" and "Laser Tracking" sections, and the brochure describes seam detection through the welding wire's electrical signal plus point-cloud seam recognition (search summary). — [FAIRINO Welding Brochure](https://fairino-doc-pl.readthedocs.io/latest/_downloads/31ce0702d9221f204095ae5887861f33/FAIRINO%20Welding%20Brochure.pdf)
- A Yaskawa YRC1000 laser-sensor tracking paper exists, addressing the difference between taught and actual weld lines (search summary). — [Zenodo record 6982599](https://zenodo.org/records/6982599/files/02%2020429.pdf)

### Inferences
- The best-documented open pairing of sensor and interface for seam tracking is ABB EGM. UR Online Path Offset is the best-documented vendor-native superimposed channel aimed at welding.
- For TIG with a laser profiler, the Karlsson cascade structure (sensor, then PI on lateral and vertical error, then offset to the robot's inner loop) transfers directly to UR path offset or to a host-streamed PAROL6 path.

### Gaps
- No peer-reviewed paper was found that uses KUKA RSI, UR RTDE `servoj`, xArm, Doosan RT or FANUC J519 for laser seam tracking. Such work probably exists in IEEE/Elsevier databases not searched here.
- No PAROL6 or AR4 welding or seam-tracking demonstration was found.

---

## Q5. Cost class and the cheapest credible industrial-grade path

### Takeaway
Rough cost classes:

| Class | Example | Price evidence |
|---|---|---|
| Hobby | PAROL6, AR4 | AR4 about $1.9k in parts |
| Low-cost cobot | Fairino FR5 | about €6.5k–$7k |
| Low-cost cobot | xArm 6 | about $8.4k–$10k |
| Used industrial + options | ABB IRB 1200 + EGM | one used listing at $17.5k, plus an unpriced EGM option |
| New mainstream cobot | UR5e | $30k–48k; Online Path Offset is standard URScript |
| Turnkey cobot welding cell | — | $40k–75k+ |

The cheapest credible path with an industry-standard superimposed-correction channel is a used UR e-Series (Online Path Offset, no extra option) or a used ABB IRB 120/1200 on IRC5 with the EGM option. The cheapest path that streams at all is Fairino or xArm, where the SDK servo mode replaces the path.

### Cited findings
- PAROL6 hardware specs: 6 stepper axes, 408 mm reach, 0.5–1 kg payload, 0.1 mm repeatability, 5.5 kg. — [PAROL6 README](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm). The kit price was not found in search results.
- AR4 MK5: combo kit from $1,189 plus a $699 StepperOnline electrical package, about $1,888 subtotal, checked 2026-08-18 (search summary). — [Hackster AR4 review](https://www.hackster.io/news/is-the-annin-ar4-the-workhorse-robot-arm-for-you-6a26487fb517)
- Fairino FR5: 5 kg payload, ±0.02 mm repeatability ([top3dshop](https://top3dshop.com/product/fairino-fr5-robotic-arm)). Reseller listings were about $6,999 (US) and from €6,499 (EU); an Indian listing for an FR5 welding bundle with a 350 A machine was ₹11,00,000 (search summary of listings incl. [welectron](https://www.welectron.com/Fairino-FR5-Robot-Arm) and [americansatellite](https://www.americansatellite.us/Fairino-FR5-Cobot.htm); the exact figure-to-URL mapping was not verified).
- xArm 6: 5 kg, ±0.1 mm, 700 mm. Prices about $8,399 (UFACTORY site) to $10,071 (RobotShop, tariffs included); €11,259 (Elektor) (search summary). — [RobotShop](https://www.robotshop.com/products/xarm-6-dof-robotic-arm); [UFACTORY](https://ufactory.cc/?p=2034); [Elektor](https://www.elektor.com/products/ufactory-xarm-6)
- Used ABB IRB 1200 (2017) with IRC5 Compact: eBay asking price $17,500 OBO. Most dealer listings are "call for price". — [eBay listing](https://www.ebay.com/itm/116289284612); [Surplus Record IRB 120 listings](https://surplusrecord.com/listing/abb-irb-120-articulated-robot-3-kg-payload-580-mm-reach-irc5-controller-2017-1073421/)
- The EGM option price is not published. ABB does not publish add-on pricing. Option codes: 689-1 (RW6), 3124-1 (RW7, per Intrinsic). — [abb_libegm README](https://github.com/ros-industrial/abb_libegm); [Intrinsic guide](https://flowstate.intrinsic.ai/docs/guides/commission_solution/set_up_robot/abb_rws_egm_setup/)
- UR5e: estimates of $35k–48k ([grabarobot 2026 guide](https://grabarobot.com/blog/universal-robots-price-guide-2026/)) and $30k–45k ([Standard Bots](https://standardbots.com/articles/universal-robot-price)). A UR10e welding cell is $40k–75k (unverified aggregator: [originalpricing](https://originalpricing.com/robotic-welding-machine-price/)).
- FANUC needs J519 + R912 (or S636), plus S647 for 1 kHz on R-50iA. These are paid options; no prices were found. — [fanuc_driver_doc](https://github.com/FANUC-CORPORATION/fanuc_driver_doc/blob/HEAD/docs/environment/system_requirements.md)
- KUKA needs the RSI option (and mxAutomation or EKI for the respective drivers); no price was found. — [kuka-ros/kuka_drivers 1_RSI.md](https://github.com/kuka-ros/kuka_drivers/blob/HEAD/kuka_drivers/doc/1_RSI.md)

### Inferences
- **Cheapest credible "industry-standard" path: a used UR3e/UR5e.** Online Path Offset is plain URScript (PolyScope 5.6.0 or later) with no paid option. The ROS 2 driver is the best maintained of all reviewed, and UR is a common target for OLP tools such as RoboDK. The trade-off is that a UR has no ROS-exposed path-offset channel, so a small URScript plus RTDE bridge must be written.
- **Used ABB IRB 120/1200 + IRC5 + EGM** gives true path correction and strong OLP through RobotStudio. However, the EGM licence cost is unknown, path correction runs at about 48 ms, and the open drivers are stale.
- **Fairino FR5 or xArm 6** are the cheapest real servo-motor arms with encoders, brakes and streaming. Fairino `ServoCart` incremental mode in the tool frame is close to an offset channel, but its ROS 2 driver has no licence. xArm has a clean BSD SDK but only absolute-target servo mode at up to 250 Hz.
- For a 0.5–1 kg TIG torch with a cable pack, all the industrial and cobot options above (3–5 kg payload) have comfortable margin. PAROL6 does not.

### Gaps
- No verified prices for the EGM, RSI, J519/S636 or S647 options, or for a used UR e-Series.
- No verified PAROL6 kit price.
- The Lincoln Electric ST-series tactile seam tracker appeared at about $32k (search summary). It was not tied to a specific URL with confidence, so it is excluded from the findings.

---

## Q6. PAROL6: can its firmware/API do streaming correction at a useful rate, and what are the open-loop limits?

### Takeaway
Yes, within limits. PAROL6-python-API at commit 6f17f41 (2026-10-24) has streaming `servo_j`, `servo_l` and `jog_l`/`jog_j`. These run through Ruckig-based streaming executors on a 100 Hz controller loop, which sends position targets to the STM32 firmware over 3 Mbaud serial every 10 ms.

Three limits matter:
- Targets are absolute. There is no superimposed offset on a queued `move_l`/`move_p`, so OpenWeld must stream the whole weld path and add corrections on the host.
- A 0.25 s silence brakes the stream.
- Joint "position" feedback is the firmware's step counter (`AccelStepper::currentPosition()`), not an encoder. Missed steps under torch-cable load or a collision are invisible, so the tracking loop is closed only through the seam sensor.

### Cited findings (all from source read on 2026-12-21)
- `CONTROL_RATE_HZ` defaults to 100 (env `PAROL6_CONTROL_RATE_HZ`), and `STATUS_RATE_HZ` defaults to 50. Status must divide the control rate evenly. `SERIAL_BAUD = 3_000_000`. — [parol6/config.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/config.py)
- `servo_j(angles | pose=…, speed, accel)` is a "Streaming joint position target. Fire-and-forget. The stream stops about 0.25 s after the last target arrives: the arm brakes to rest and holds there." `servo_l(pose, speed, accel)` is a "Streaming linear Cartesian position target", with pose [x, y, z, rx, ry, rz] in mm and degrees. — [parol6/client/async_client.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/client/async_client.py)
- Servo commands are "streaming position targets (not queued)". ServoL uses a `CartesianStreamingExecutor` with IK every tick. Each tick runs a collision lookahead that brakes the stream short of a contact. `SERVO_GRACE_S = 0.25`. — [parol6/commands/servo_commands.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/commands/servo_commands.py)
- Architecture: a "Main Control Loop (100 Hz)". Streaming commands (JogJ, ServoJ, etc.) bypass the planner subprocess and execute directly in the main loop through a fast path. `do_setup()` for streamable commands runs at about 50 Hz. Planned moves (MoveJ/L/C/S/P) go through TOPP-RA in a separate process. `set_execution_speed(scale)` gives a 10–100% override on queued trajectories, and "Jog and streamed servo commands retain their own timing". — [PAROL6-python-API README](https://github.com/PCrnjak/PAROL6-python-API/blob/main/README.md)
- The UDP intake reads at most `MAX_POLL_COUNT = 25` messages per tick. Backlog from a client streaming faster than the tick is treated as stale. — [parol6/config.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/config.py)
- How the firmware tracks a position: it computes `speed_set = (commanded_position - position) / 0.01` and runs `runSpeed()`, i.e. a 10 ms horizon. It reports `Joint[i].position = stepper[i].currentPosition()`, the AccelStepper step counter. Drivers are TMC5160 over SPI, with STEP/DIR pulses generated by AccelStepper. The source has no encoder read and no StallGuard use (grep for encoder/stall: none). — [PAROL6 control board main software src/main.cpp](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm/tree/main/PAROL6%20control%20board%20main%20software/src)
- Conflict: a comment in the API's mock serial transport says the firmware "reads encoders on its own fixed-rate timer". That does not match the published firmware source, where position comes from step counts. — [mock_serial_transport.py](https://github.com/PCrnjak/PAROL6-python-API/blob/main/parol6/server/transports/mock_serial_transport.py); [main.cpp](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm/tree/main/PAROL6%20control%20board%20main%20software/src)
- Rated payload is 0.5–1 kg and repeatability 0.1 mm. — [PAROL6 README](https://github.com/Source-Robotics/PAROL6-Desktop-robot-arm)

### Inferences
- **Useful rate**: a 100 Hz setpoint rate (10 ms) is in the same class as FANUC J519's default 8 ms, and faster than ABB EGM path correction (48 ms). For TIG at a few mm/s, sensor-limited correction at 20–50 Hz is enough in principle. Latency estimate: one UDP hop, 1–2 control ticks (10–20 ms), Ruckig smoothing, then the firmware's 10 ms speed horizon, plus mechanical lag. Total is probably 30–60 ms from command to motion. This is an estimate, not measured.
- **Recommended pattern for OpenWeld**: run the weld as a host-side `servo_l` stream at 50–100 Hz. The offline-planned seam path is time-parameterised on the host, and each tick adds the latest seam-tracker offset in path coordinates. The current single `move_l`/`move_p` cannot be corrected mid-move. Because of the 0.25 s grace brake, a stalled host makes the arm stop on the seam with the arc still on, so the Weld I/O Supervisor must tie arc-off to stream health.
- **Open-loop stepper limits for online tracking**:
  1. No position feedback. A lost step from torch-cable drag, a collision or a resonance becomes a permanent pose error that the robot cannot detect. The seam sensor sees it only if the sensor is rigidly fixed relative to the torch.
  2. Torque falls with speed and stalls are silent, so aggressive correction accelerations risk lost steps. Keep correction bandwidth low and accelerations conservative.
  3. No brakes are mentioned in the specs; this was not checked. On power loss or driver disable the arm may sag with the torch near the work.
  4. 3D-printed links and a 0.5–1 kg payload mean that a TIG torch plus cable pack will consume most of the payload, and cable forces will deflect the arm.
  5. The 0.1 mm repeatability is a vendor figure under nominal conditions. Absolute accuracy under load is likely much worse, so sensor-based correction helps most with seam-position error and least with the arm's own deflection.
- Possible mitigations, all inferences: add joint encoders (AS5600/AS5048-class) and close the loop in firmware; or enable the TMC5160's StallGuard or encoder input (the TMC5160 supports an incremental encoder interface; not verified here) to at least detect step loss.

### Gaps
- No measured PAROL6 end-to-end latency, maximum stable `servo_l` rate on real hardware, or path-following error under torch load.
- Whether the shipping PAROL6 firmware differs from the GitHub `main` firmware (the encoder comment conflict) is unresolved.
- Whether PAROL6 has motor brakes was not checked.

---

## Q7. Open-source / low-cost arms: suitability for holding a welding torch with streaming correction

### Takeaway
Of the open arms, only the **AR4 (MK4/MK5)** has per-joint encoders read by its ROS 2 firmware, with a maintained MIT ros2_control driver. Its rated payload is about 1.9 kg (RoboDK lists 1.0 kg) and its repeatability 0.2 mm, but reviewers report significant backlash. Its JTC runs at only 60 Hz and its Servo config at 25 Hz.

PAROL6 has the best streaming API, but it is open-loop and limited to 0.5–1 kg.

Not suitable for welding: Thor (750 g, stale), Moveo (abandoned since 2016), Arctos (payload claims conflict; open-loop base kit; stale software), and SO-100/SO-101 (hobby serial-bus servos rated in kg·cm, built for machine-learning teleoperation). myCobot was not verified.

### Cited findings
- **AR4**: supports MK1–MK5; ROS 2 Jazzy, with a Humble branch. Firmware for Teensy 4.1 and Arduino Nano. `controllers.yaml` sets `update_rate: 60 # Hz` with a JTC. The MoveIt Servo config has `publish_period: 0.04`. — [Annin-Robotics/ar4_ros_driver](https://github.com/Annin-Robotics/ar4_ros_driver)
- AR4 firmware declares `Encoder encPos[6]` and uses `readMotorSteps()` (`encPos[i].read() / ENC_MULT`) to report joint positions and compute velocity. — [AR4_teensy.ino](https://github.com/Annin-Robotics/ar4_ros_driver/blob/main/annin_ar4_firmware/AR4_teensy/AR4_teensy.ino)
- AR4 payload 1.9 kg and repeatability 0.2 mm (manufacturer specs), per [Hackster review](https://www.hackster.io/news/is-the-annin-ar4-the-workhorse-robot-arm-for-you-6a26487fb517) and [OSE wiki](https://wiki.opensourceecology.org/wiki/AR4_Robot_Arm). RoboDK lists 1.0 kg ([RoboDK AR4](https://robodk.com/robot/Annin-Robotics/AR4)). The MK3 review found "significant backlash" and "disappointing accuracy and repeatability", and said that in MK3 "closed-loop feedback isn't implemented in the firmware". MK5 uses motors with integrated encoders and is described as the final revision. — [Hackster MK5 article](https://www.hackster.io/news/chris-annin-calls-the-open-source-ar4-robot-arm-done-with-the-new-final-mark-5-revision-62b51e0ae555) (search summaries)
- **Thor**: "capacity to lift up to 750g", "750g max (including end effector weight)", stepper motors. — [AngelLM/Thor README](https://github.com/AngelLM/Thor)
- **Arctos**: "payload of 500 grams", about $400 in parts ([Arduino blog](https://blog.arduino.cc/?p=34636)). This conflicts with "nearly 18lbs payload" ([Hackster](https://www.hackster.io/news/arctos-robotics-aims-to-design-a-3d-printable-robot-arm-as-easy-as-building-lego-03559e924d70)) and with current kit listings of 2 kg and 600 mm, including an "Open-Loop Hardware Kit" ([RobotShop](https://www.robotshop.com/products/arctos-robotics-arctos-6-axis-diy-robotic-arm-hardware-v2-open-loop-kit-complete-non-printed-components-arduino-ros-ai-robotics-projects)) (search summaries).
- **SO-ARM100/101**: Feetech STS3215 servos, 16.5 kg·cm stall at 6 V (7.4 V version) or 30 kg·cm (12 V version), about $13.89 each. — [SO-ARM100 README](https://github.com/TheRobotStudio/SO-ARM100)
- **BCN3D Moveo**: last commit 2016-10-03, 42 open issues. — [BCN3D-Moveo](https://github.com/BCN3D/BCN3D-Moveo)

### Inferences
- For a TIG torch (about 0.3–0.6 kg plus cable drag, an assumption), only AR4 and PAROL6 are plausible among the open arms, and both are marginal on stiffness.
- AR4's encoders are an advantage for detecting step loss. Its 60 Hz JTC and documented backlash make it no better than PAROL6 for fine seam tracking unless the firmware and driver are reworked, for example with a forward position controller at a higher rate.
- Hobby-servo arms (SO-100, myCobot 280-class) lack the torque, stiffness and thermal margin for a torch near an arc. They are excluded for welding.
- Electrical safety, an inference: HF-start TIG is known to upset hobby electronics, and both PAROL6 and AR4 are unshielded hobby electronics. Lift-arc (which OpenWeld uses) avoids HF. This was not researched in this pass.

### Gaps
- myCobot (280 / Pro 630) payload and streaming specs, and Moveo payload, were not retrieved.
- Thor's ROS 2 driver status was not checked.
- No measured stiffness or deflection data under a torch load was found for any open arm.
