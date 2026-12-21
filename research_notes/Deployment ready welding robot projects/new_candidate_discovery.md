# New-candidate discovery: open-source robotic welding projects with offline planning and/or online (in-arc) correction, missed by the first survey

Scope: discover projects not covered in `research_notes/Welding robot tracking foundations/` (the RPI WAAM repos, abb-welding-vision, hold_and_weld, CSSunYifeng/SeamTracking, arcResearch, Jinhan05013, weldforge, PPM ROSWELD, le_classmate_ros, final_st, vomolexandr and thillRobot are re-audited by another researcher and are excluded here). Research date: 2026-12-21. "Stale" means no substantive commit since 2025-12-21.

Method and coverage (for the report writer):
- GitHub repository search, paced at about 2.5 s per query to stay under the 30/min limit, with no 403s this time. Batch 1 ran 66 queries (English, Chinese, German, Japanese, Korean terms plus `topic:` queries) and returned 680 unique repos. Batch 2 ran 84 queries (sensor, power-source and vendor terms, `--sort updated`/`--sort stars` variants, Spanish/French/Italian/Russian/Polish terms) and added 134 new relevant hits. GitHub code search (7 s pacing) looked for markers of real tracking integrations: `CorrWrite`, `CorrCon`, `COMARC` in `.JBI`, `path_offset_set`, `"seam tracking"` together with `EGM`/`servoj`/`speedl`/`RSI`, `arc_sensing`, `through_arc`, `touch_sensing`, `fronius`, `ArcLink`, `scancontrol`, `gocator`, `keyence`.
- GitLab public-project API search; web search; SciSpace paper search (2023–2026).
- Repository metadata, commits, releases and issues came from `gh api` and the GitLab v4 API. File contents were read through the APIs. Nothing was cloned, built or run.
- Coverage limits:
  - **Gitee could not be searched.** `so.gitee.com` returns a JavaScript-only shell, and the anonymous `gitee.com/api/v5/search/repositories` returned `[]` for every query, including "welding".
  - GitHub search on Chinese, German and Japanese terms matches only names and descriptions. It returned almost nothing relevant (for example zero results for 焊缝跟踪, Nahtverfolgung and Schweißroboter).
  - The `CorrWrite`/`CorrCon` code searches matched only editor syntax files.
  - The "Robotic Welding with AI in the Loop" paper (2026) had no located code.

---

## Q1. Which new candidates exist, and what do they actually implement (offline path generation, online correction, power source, safety, HMI, calibration)?

### Takeaway
No newly found open project implements **lateral seam tracking during a real arc** in its own code. The new finds fall into four groups:
- **(a) Licensed offline stacks that are more industrial than anything in the first survey:**
  - RosieOS by Advanced Metal Research: Apache-2.0, a whole welding cell with an EtherCAT real-time controller, CAD-to-weld OLP and a pendant.
  - ORNLSlicer: GPL-3.0, an Oak Ridge WAAM/DED slicer that writes weld schedules for industrial machine posts.
  - MQCIA/yaskawa-cadcam: MIT, CAD to DX200 INFORM with ARCON and weave.
  - Institut Maupertuis RAM: BSD, ROS 1 WAAM trajectory generator, still receiving commits.
- **(b) One more academic in-process WAAM loop, but mostly unpublished:** UFRJ iWAAM. Its published code is a GPL-3.0 LSTM-MPC that sets bead width through the Fronius wire-feed command.
- **(c) Vendor SDKs and protocols that expose industry-standard online tracking while the algorithm stays closed in the controller or appliance:** Aotai's smart-weld ROS 2 API, the Kassow "Nitro Welding" power-source protocol with TAST streaming, Doosan API-DRFL weld and arc-sensing calls, and Rainbow rbpodo `arc_sensing`.
- **(d) Many 2026 simulation-only or hackathon repos.**

### Cited Findings

**(a1) advanced-metal-research/RosieOS-public**: Apache-2.0, first public release 2026-11-20, 2691 files.
- Scope: "Software for one Rosie welding cell: the native realtime controller, the motion servers, the weld planner, offline programming (OLP), the Steam Deck teach pendant, the bus, the robot descriptions and the deployment tooling." It runs on an "operator PC, the Jetson, the RevPi and the Steam Deck." — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
- Real-time controller: `rt-core` is "Native controller: `rosie-rt-core` (EtherCAT) and `rosie-rt-core-sim`". The cell's `rt-control` "admits one controller at a time under a lease and fence"; remote consumers use mutual TLS. — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
- Offline planning:
  - OLP is a Go server plus Vite UI doing "CAD-to-weld authoring (rails by default), taught MoveJ/MoveL/MoveC waypoints, TCP motion profiles, and direct machine control of a selected cell: Home, Arm, jog, Load, Play". — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
  - `weld_planner/v1` turns "CAD assemblies into robot motion for arc welding". The pipeline is STEP → topology → joint detection → weld-program contract → positioner/redundancy/collision/sequencing → trajectory. — [GOAL.md](https://github.com/advanced-metal-research/RosieOS-public/blob/main/weld_planner/v1/docs/GOAL.md)
  - Collision checking uses Tesseract/TrajOpt: "Missing it, classic planning is refused rather than run without collision checks". — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
  - The weave design is documented in `weld_planner/v1/docs/motion/WEAVE-AND-VERIFICATION.md`. — [tree](https://github.com/advanced-metal-research/RosieOS-public/tree/main/weld_planner/v1/docs/motion)
- "Tracking" in this repo means certified trajectory following, not seam sensing. `verify.certify_tracking` "proves the electrode stays within `tolerance.position_mm` of the seam at every instant"; curved seams were initially "REFUSED". — [issue 0008](https://github.com/advanced-metal-research/RosieOS-public/blob/main/weld_planner/v1/docs/issues/0008-a-curved-weld-line-cannot-be-tracking-certified.md)
- No seam-tracking sensor module was found. The only camera component is `cell-camera/v1` (RealSense capture and video). — [tree](https://github.com/advanced-metal-research/RosieOS-public/tree/main/cell-camera/v1)
- Power source: weld I/O is generic. OLP I/O rows are "Planned against the connected cell's outputs … the planner gives the row a 0.05 s dwell with the output switched on its first sample". — [offline-programming README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/offline-programming/v1/README.md)
- HMI: a Steam Deck Qt pendant, plus an MCP server and CLI for agents with "gated robot actions (Stop always; Arm/Load/Play/Run program … only when …)". — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
- Safety and qualification:
  - A qualification pipeline exists, but "servo HIL, robot, and welding stages remain separate".
  - The v5 pendant is "not yet qualified on physical input or real motion".
  - Source: [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)
- Target robots: the company's own Rosie 1400 v3, 1420 v1 and 1430 v1 arms (A6-series EtherCAT drives); `linear-rail-1axis.json` is the template for a new cell. — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md); [cell-io/simulation.json](https://github.com/advanced-metal-research/RosieOS-public/blob/main/rt-core/config/cell-io/simulation.json)

**(a2) ORNLSlicer/ORNLSlicer** (formerly ORNL Slicer 2): GPL-3.0.
- "open-source slicing and toolpath planning framework … Multi-process toolpath generation for FDM, DED, and research workflows". — [README](https://github.com/ORNLSlicer/ORNLSlicer)
- Industrial post-processors include `aml3d_writer`, `arc_specialties_writer`, `gudel_writer`, `meld_writer`, `meltio_writer`, `romi_fanuc_writer`, `siemens_writer`, `sandia_writer` and others. — [include/gcode/writers](https://github.com/ORNLSlicer/ORNLSlicer/tree/develop/include/gcode/writers)
- Weld-process content in the Arc Specialties post:
  - "weld-schedule speed selection";
  - "Generated ARC weld schedules";
  - "Startup/Main Weld/Crater Fill wire-feed values use in/min".
  - AML3D export "creates one deposit CSV per layer".
  - Source: [machine-syntaxes.md](https://github.com/ORNLSlicer/ORNLSlicer/blob/develop/openwiki/integrations/machine-syntaxes.md)
- In-process measurement is offline-scheduled only. The laser scanner profile "will generate G/M codes for laser scanner path between layers", with scanner offsets, width and step settings. No code feeds scans back into the toolpath during deposition. — [035_profile_laser_scanner.yaml](https://github.com/ORNLSlicer/ORNLSlicer/blob/develop/resources/settings/035_profile_laser_scanner.yaml)

**(a3) MQCIA/yaskawa-cadcam**: MIT, "prototype".
- Next.js plus FastAPI. The pipeline runs CAD mesh → concave ~90° edge seam detection → path planning → `roboticstoolbox` Levenberg–Marquardt IK → a DX200 INFORM III `.JBI` with `MOVJ`/`MOVL`, `ARCON`/`ARCOF`.
- The configured cell is a "Yaskawa MA2010 … on DX200" with RECT-X base, TURN positioner and "MOTOWELD-E Series 350A".
- Source: [README](https://github.com/MQCIA/yaskawa-cadcam/blob/main/README.md)
- The post emits `MACRO1 MJ#(0) ARGF…`, `ARCON` and `WVON WEV#(21)` (production weave file). "RCONF, MACRO numbers and weave files (WEV#) are cell-specific." No `COMARC` (Yaskawa through-arc tracking) or search instructions were found in the post. — [dx200_postprocessor.py](https://github.com/MQCIA/yaskawa-cadcam/blob/main/backend/app/dx200_postprocessor.py)
- The repo ships a real controller dump (`tests/fixtures/robot-cell/*.JBI`, `ARCSRT.CND`, `WEAV.CND`…). Its most recent commit is titled "M3: Motoweld ARGF / WEAV# / TouchSense MOVS from cell dump" (2026-11-04). — [commits](https://github.com/MQCIA/yaskawa-cadcam/commits/main)
- Its own warning: "The kinematic parameters shipped here are generic PLACEHOLDERS … Treat all generated code as a draft for expert review, never as ready-to-run." — [README](https://github.com/MQCIA/yaskawa-cadcam/blob/main/README.md)

**(a4) Institut Maupertuis ROS Additive Manufacturing (RAM)**: the GitLab home of the repo the first survey could not find (`ros-industrial-consortium/ros_additive_manufacturing` returned 404).
- "RAM provides a set of tools (mostly algorithms and GUIs) to help end users create complex trajectories for additive manufacturing … focused on printing metallic parts with industrial robots". It "aims at generating a robot program specific to the robot brand you use … It's not designed to directly control your robot". — [GitLab README](https://gitlab.com/InstitutMaupertuis/ros_additive_manufacturing)
- Packages: `ram_path_planning`, `ram_modify_trajectory`, `ram_post_processor`, `ram_qt_guis` and others. Recent commits include "add CSV post_processor with all pose informations" (2025-04-25) and "add x and y rotation" (2026-04-15). — [GitLab API tree and commits](https://gitlab.com/InstitutMaupertuis/ros_additive_manufacturing/-/commits/melodic)
- The ROS wiki lists it as experimental, not recommended for production, and released only in EOL distros. — [ROS wiki mirror](https://whiteoak.umd.edu/roswiki/ros_additive_manufacturing.html)

**(a5) Smaller offline-only finds (none with an online loop)**
- **JosephTLockwood/Soo**: "offline NX G-code to KUKA KRL converter and robot check for the LSSU ARC3D" WAAM cell ("KUKA KR 6 R1840-2 arc HW on a KR C5, Fronius TPS 400i"). Its `cell.template.toml` is described as "(real cell, all unknown)". — [README](https://github.com/JosephTLockwood/Soo)
- **fernandodeupna/WAAM-FreeCAD** (Universidad Pública de Navarra, GPL-3.0-or-later, Zenodo v1.0.4): FreeCAD slicing and "conversational toolpath adaptation". Its validation NC files are "explicitly marked `DO_NOT_MACHINE`". — [README](https://github.com/fernandodeupna/WAAM-FreeCAD)
- **lalywr2000/Multi-Robot_WAAM** (MIT): "Centralized bead-level scheduling system". Its future work includes "Offline to Online Planning … to ensure smooth deployment on physical systems". — [README](https://github.com/lalywr2000/Multi-Robot_WAAM)
- **ikh-innovation RoboWeldAR** (Apache-2.0, EU DIH² ROSE-AP): "Given a set of photographs of a metallic object destined for welding, this module produces 3D-reconstructed model of that object, along with proposed welding paths." — [roboweldar-rose-ap README](https://github.com/ikh-innovation/roboweldar-rose-ap)
- **samuel-etver/laser-welding-path-edit-with-filter** (CC0, a pipe plant):
  - "Editor of the Y,Z-coordinates of the path for the laser welding machine for large diameter pipes."
  - The path is "read from the Simatic S-300 controller or Modbus-TCP … The corrected path … is written back to the controller."
  - The author also publishes a "Pipe Welding Server" that logs each weld cycle.
  - Sources: [README](https://github.com/samuel-etver/laser-welding-path-edit-with-filter); [jwna](https://github.com/samuel-etver/jwna)

**(b) UFRJ iWAAM (Rio de Janeiro, GSCAR/COPPE) and lucascbarbosa/lstm-control-waam (GPL-3.0)**
- Paper claim: "iWAAM is an automated system for monitoring and control of WAAM depositions. The communication framework is based on ROS … and kuka_experimental package which allow the execution of predefined trajectories (ros_control) or online trajectory correction during the deposition. The power source control and configuration, and the deposition sequence are also embedded." — [Coutinho, Lizarralde, Mendes et al., SciSpace record](https://scispace.com/papers/iwaam-an-automated-system-for-monitoring-and-control-of-wire-54za92w5w4?utm_source=claude&utm_medium=tool)
- Published code (`mpc_node_lstm.py`):
  - subscribes to `kr90/arc_state` and `xiris/bead/filtered` (bead width from a Xiris weld camera);
  - publishes `fronius_remote_command`;
  - implements an LSTM model-predictive controller.
  - Source: [mpc_node_lstm.py](https://github.com/lucascbarbosa/lstm-control-waam/blob/main/cmt_ros/src/cmt_ros_pkg/scripts/mpc_node_lstm.py)
- The repo's `cell_node.py` *predicts* the width and publishes it on `xiris/bead/filtered`. In other words, it is a simulated cell. — [cell_node.py](https://github.com/lucascbarbosa/lstm-control-waam/blob/main/cmt_ros/src/cmt_ros_pkg/scripts/cell_node.py)
- The main iWAAM stack is not public. Only `rodrigobostrom/iwaam_web` (a one-commit roslibjs web UI, 2022) and `rodrigobostrom/waam-project` (scan PCDs of real rings, notebooks; "We have an interface called iWAAM where we control the robot, plan trajectories") were found. — [iwaam_web](https://github.com/rodrigobostrom/iwaam_web); [waam-project](https://github.com/rodrigobostrom/waam-project)

**(c) Vendor SDKs, APIs and protocols: open client, closed tracking core**
- **Aotai intelligent welding system API** (repo `ychwang/atvisiontech`; GitHub reports Apache-2.0; created 2026-10-19):
  - Contents: "AT Vision SDK v4.3.1 … Windows x64 和 Linux x64 发布包 … 智能焊接系统 API 开发包"; `lasertracksystem/` holds binary zips; "AT Vision SDK 发布包不包含其构建源码" (no build sources). — [README](https://github.com/ychwang/atvisiontech)
  - The API is ROS 2/rosbridge with 193 interfaces. Process records carry `arcTrackingPara`, `camera_tracking_params`, `laser_tracking_params.weld_type`, multipass (`multi_pass_params`) and `touch_sensing_config`. — [process-workflow.md](https://github.com/ychwang/atvisiontech/blob/main/atsmartweldapi/docs/process-workflow.md); [limitations.md](https://github.com/ychwang/atvisiontech/blob/main/atsmartweldapi/docs/limitations.md)
  - Robot, welder (`/at/welder/welding`, `/at/welder/welder_realtime_data`), 3D camera and point-cloud endpoints are documented. Aubo and xCore robots are mentioned. — [protocol.md](https://github.com/ychwang/atvisiontech/blob/main/atsmartweldapi/docs/protocol.md)
  - Safety notes include:
    - "接口返回成功不替代物理设备状态确认" (a successful response does not confirm device state);
    - the samples are "不是具有硬件互锁和完整异常停机保证的生产控制器" (not a production controller with interlocks);
    - "已验证部署曾在运动故障、随后下电时返回 SUCCEEDED + 101006" (a deployed system returned SUCCEEDED after a motion fault).
    - Source: [limitations.md](https://github.com/ychwang/atvisiontech/blob/main/atsmartweldapi/docs/limitations.md)
- **Kassow Robots "Nitro Welding Interface"** (GitLab; BSD licence text in the headers; created 2025-12-01): "a small C++ library that standardizes how an external welding power source connects to the Kassow Robots welding CBun". Capabilities are `ARC_CONTROL` ("start/stop welding, heartbeats, state machine") and `SEAM_TRACKING` ("TAST data streaming and configuration", `TAST_START`/`TAST_STOP`/`TAST_EVENT`). — [introduction.rst](https://gitlab.com/kassowrobots/nitro-welding-pwrs-interface/-/blob/master/docs/introduction/introduction.rst); [seam_tracking.rst](https://gitlab.com/kassowrobots/nitro-welding-pwrs-interface/-/blob/master/docs/capabilities/seam_tracking.rst); [seam_tracking_1_0.h](https://gitlab.com/kassowrobots/nitro-welding-pwrs-interface/-/blob/master/powersource_interface/public_include/utils/welding_interface/capabilities/seam_tracking/seam_tracking_1_0.h)
- **DoosanRobotics/API-DRFL** (BSD-3-Clause, release v1.33.6 on 2026-12-04). The `4_minimal_welding_sample.cpp` example covers:
  - the EtherNet/IP digital welding interface (`app_weld_set_interface_eip_r2m_process` …);
  - `app_weld_set_weld_cond_digital` with `job_num` and `synergic_id`;
  - trapezoidal weaving (`app_weld_weave_cond_trapezoidal`);
  - an `arc_sensing_test` flag ("Arc Sensing 시험을 위한 설정").
  - Source: [sample](https://github.com/DoosanRobotics/API-DRFL/blob/main/example/Linux_64/4_minimal_welding_sample.cpp)
- **RainbowRobotics/rbpodo** (Apache-2.0): its client exposes functions documented as "This function starts arc_sensing". — [cobot.hpp](https://github.com/RainbowRobotics/rbpodo/blob/main/include/rbpodo/cobot.hpp)
- **Hyundai Robotics**: public Hi6 arc-welding manuals include an "arc_sensing" chapter (documentation only, no licence). — [doc-arc-weld](https://github.com/hyundai-robotics/doc-arc-weld)

**(d) New 2025–2026 repos excluded as simulation-only, hackathon or monitoring (brief)**
- **wusimo/weldloop**: "Power-source-in-the-loop adaptive robotic welding: kHz arc V/I as the primary process sensor, physics-prior EKF … Hardware-free end-to-end simulation." — [repo](https://github.com/wusimo/weldloop)
- **jr-hartono/ctrl_weld**:
  - A rebar-cage welding hackathon entry (CTRL e.V. Construction Robotics Hackathon, 27–29 Nov 2026).
  - Depth-camera scan to CAD fit gives weld poses, executed on an ABB GoFa over EGM: "It runs in a MuJoCo simulation and on the real robot."
  - No arc or power-source integration was found.
  - Sources: [README](https://github.com/jr-hartono/ctrl_weld); [docs/real_robot.md](https://github.com/jr-hartono/ctrl_weld/blob/main/docs/real_robot.md)
- **JoshEmbedded/welding_robot** (THWS thesis): a UR5e plus a SICK TiM561 2D LiDAR (not a weld laser profiler). "Simple implementation of weld seam tracking"; seam follow moves "the robot in Gazebo to the detected marker". — [README](https://github.com/JoshEmbedded/welding_robot)
- **PabloEusse/welding_robot**: the same UR10 ArUco/colour weld-line follower (`tum_ics_*` packages) as the already-covered TobiasToews/Welding_Robot, so not new. — [README](https://github.com/PabloEusse/welding_robot)
- **scrien0/seam-tracking-teaching-demo**: an ABB1410 teaching demo under the PolyForm Noncommercial licence. — [README](https://github.com/scrien0/seam-tracking-teaching-demo)
- **3D-Components/open-robin** (AGPL-3.0): process-monitoring and recommendation modules over FIWARE. The welding demo "runs on synthetic data with no physical hardware". A "physical ROBIN demonstrator profile" with UR10e and Fronius is referenced. — [README](https://github.com/3D-Components/open-robin)
- **IFRA-Cranfield/WAAM-ViD** (no licence): "real-time dimensional analysis of the melt pool". Monitoring only; video and dataset; paper DOI 10.3389/fmtec.2025.1676365. — [README](https://github.com/IFRA-Cranfield/WAAM-ViD)
- **BaratiLab/openwaam** (MIT): a multi-scale simulation that links melt pool, thermal history and robot motion. — [README](https://github.com/BaratiLab/openwaam)
- **janosmarcell/welding-digital-twin** (MIT): a quality-monitoring digital twin claiming "TRL 5 teljesült a folyamatadat-rétegre" (TRL 5 achieved for the process-data layer). — [README](https://github.com/janosmarcell/welding-digital-twin)
- Further simulation or prototype-only repos with no physical evidence:
  - eshan-savla/jigless-planner (PDDL/BT, no licence);
  - chad416/thick-plate-weld-cell ("in simulation");
  - Foqir/weld-cell-sim;
  - lian6605/weld_seam_tracking (MuJoCo);
  - YassinOs-dot/DRL_Welding;
  - Mr0wang10/OCC-welding-robot-system (OCCT/MFC OLP, no licence);
  - liullinil/estun-weld-studio ("not ESTUN controller-ready NC code").
  - Sources: repos as named via `gh api`, e.g. [estun-weld-studio](https://github.com/liullinil/estun-weld-studio)

### Inferences
- RosieOS is architecturally the most "deployment-shaped" open welding stack found in either survey. It has a real-time EtherCAT controller with leases and fences, release and rollback tooling, a qualification pipeline, a pendant, and CAD-to-weld planning with collision certification. It is still an offline/teach-and-play system, though: no seam-sensor or arc-sensing loop was found, and arc-on is a generic digital output.
- The industry-standard *online* features (through-arc tracking, laser tracking, touch sensing) appear in open repos only as **interfaces** to closed implementations: Aotai, Kassow, Doosan, Rainbow and Hyundai. For OpenWeld, the Kassow `SEAM_TRACKING`/TAST message design and the Aotai process-record fields (`arcTrackingPara`, `laser_tracking_params`, `touch_sensing_config`, multipass) are useful **schema references** for "what an industrial tracker exposes". The tracking algorithms themselves are not available.
- UFRJ iWAAM is a second academic example, after RPI, of an in-process WAAM loop (bead width → wire feed via Fronius, KUKA via RSI/kuka_experimental). Only the controller nodes are published, and the repo's cell node is a simulator.

### Gaps
- Gitee and other Chinese hosting could not be searched (JavaScript-only search page; anonymous API returned empty), so Chinese open projects remain under-sampled.
- Whether RosieOS contains any welding power-source driver beyond generic outputs was checked only by file-name and README search, not by reading all 2691 files.
- The Aotai API's licence status is ambiguous: GitHub reports Apache-2.0, but the SDK is binary-only. The repo owner's affiliation with Aotai was not verified.
- Whether yaskawa-cadcam's "TouchSense MOVS" commit actually emits touch-sense search instructions was not verified; grep of the postprocessor found no `SRCH`.

---

## Q2. Evidence of real-world use (physical welds, pilots, customers, papers)

### Takeaway
None of the new candidates shows published physical welds made **with online seam correction** by its open code. The strongest real-world signals among the new finds are:
- ORNLSlicer: a national lab reports more than 50 industrial and academic users.
- RosieOS: a YC-backed company building welding cells; its repo references "installed cells", but no weld results are published.
- yaskawa-cadcam: built against a real production DX200 cell dump, but only offline output exists.
- UFRJ iWAAM: a peer-reviewed system with online correction, whose code is mostly unpublished.
- The samuel-etver pipe-plant tools: real plant data files, offline path editing only.

### Cited Findings
- ORNLSlicer: ORNL says ORNL Slicer 2 is "an open-source computer program available on GitHub" and "used by more than 50 equipment manufacturers, industrial end users and universities", and lists "laser wire welding, MIG welding and blown-powder directed-energy deposition" systems (article dated Jun 28, 2024). — [ORNL news](https://www.ornl.gov/news/updated-software-improves-slicing-large-format-3d-printing)
- ORNL published a WAAM slicing paper noting that generic slicers lack arc-welding settings, so ORNL incorporates "end-user feedback to implement relevant tuning parameters into the WAAM slicing process" (from search summary). — [ORNL impact record](https://impact.ornl.gov/en/publications/slicing-solutions-for-wire-arc-additive-manufacturing/)
- Advanced Metal Research (RosieOS):
  - YC Spring 2026, Los Angeles. Tagline: "Machine intelligence for American Welding"; "We are building American-made robotic welding cells". — [YC company page](https://www.ycombinator.com/companies/advanced-metal-research)
  - The repo refers to "installed cells" (rollback tarballs).
  - Weld-planner issue 0008 says the corpus was "replaced by three real placed projects" (52 seams), with a test named `test_the_curved_seam_is_decided_on_the_real_cell_too`.
  - Sources: [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md); [issue 0008](https://github.com/advanced-metal-research/RosieOS-public/blob/main/weld_planner/v1/docs/issues/0008-a-curved-weld-line-cannot-be-tracking-certified.md)
  - No customer names or weld results were found (the YC page gives none).
- yaskawa-cadcam ships a full controller backup from a production cell. It includes customer-style job names such as `-DEFRO-70-PRZYLACZE-70-NOWE.JBI` and condition files (`ARCSRT.CND`, `WEAV.CND`). The README nevertheless warns that output must be dry-run in MotoSim and signed off by an integrator. — [tests/fixtures/robot-cell](https://github.com/MQCIA/yaskawa-cadcam/tree/main/backend/tests/fixtures/robot-cell); [README](https://github.com/MQCIA/yaskawa-cadcam/blob/main/README.md)
- Institut Maupertuis RAM links a demo video and ROS-Industrial coverage (2017). — [GitLab README](https://gitlab.com/InstitutMaupertuis/ros_additive_manufacturing); [ROS-I news](https://rosindustrial.org/news/2017/9/12/ros-additive-manufacturing)
- UFRJ iWAAM: the paper claims "online trajectory correction during the deposition" and power source control. — [SciSpace record](https://scispace.com/papers/iwaam-an-automated-system-for-monitoring-and-control-of-wire-54za92w5w4?utm_source=claude&utm_medium=tool)
  - The repo contains commit messages "added rosbag data" and "commit pre new experiment" (2024). — [commits](https://github.com/lucascbarbosa/lstm-control-waam/commits/main)
  - Real ring scans exist (`ring_layer01_bead01.pcd` …). — [waam-project tree](https://github.com/rodrigobostrom/waam-project)
- samuel-etver pipe tools ship `DataSamples/2020-02-21.xml` … `2024-05-28-0002.xml` and "y-scan (2022-11-15).csv" from a laser pipe-welding machine. A sibling repo is described as "Pipe Coating HMI. Used on Pipe Plant". — [repo tree](https://github.com/samuel-etver/laser-welding-path-edit-with-filter/tree/v2.0); [author repos](https://github.com/samuel-etver?tab=repositories)
- Aotai API docs record a field incident in a verified deployment: SUCCEEDED + 101006 was returned after a motion fault, and "焊缝测试因奇异点暂停" (the weld-seam test paused at a singularity). This implies physical testing of the closed system, not of open code. — [limitations.md](https://github.com/ychwang/atvisiontech/blob/main/atsmartweldapi/docs/limitations.md)
- PHOENIX (iVPPA/PHOENIX, MIT): code for "A Physics-Informed and Data-Driven Framework for Robotic Welding in Manufacturing" (Nature Communications 2025). It does real-time instability prediction (monitoring/forecasting), not path tracking. — [repo](https://github.com/iVPPA/PHOENIX); [paper index](https://www.nature.com/nature-index/article/10.1038/s41467-025-60164-y)
- Related academic systems with physical online tracking but **no located code**:
  - Galeazzi & Gonçalves e Silva (2024): a 7-axis robot with laser tracking for pipe root passes.
  - Wang et al. (2026): AKF online tracking on a UR5.
  - Saadati et al. (2026): "Robotic Welding with AI in the Loop".
  - Sources: [Galeazzi 2024](https://scispace.com/papers/development-of-a-laser-tracking-system-based-ai-for-4sa6q9n0zwlj?utm_source=claude&utm_medium=tool); [Wang 2026](https://scispace.com/papers/adaptive-kalman-filter-based-trajectory-prediction-guided-eqvjxrnisfwm?utm_source=claude&utm_medium=tool); [Saadati 2026](https://scispace.com/papers/robotic-welding-with-ai-in-the-loop-ovu1t0smt79q?utm_source=claude&utm_medium=tool)

### Inferences
- "Deployment-ready" signals for the new open candidates are **organisational**: a national lab with users, a funded startup with installed cells, a production-cell dump. They are not documented weld trials with tracking. By the first survey's evidence bar (quantified physical welds with the loop enabled), only RPI remains.

### Gaps
- No public weld photos, coupons or customer case studies were found for RosieOS.
- The iWAAM paper's quantitative online-correction results were not read (abstract only), and the paper's year and venue details were not confirmed beyond the SciSpace record.

---

## Q3. Maintenance, licence, target robot and portability

### Takeaway
The licensed and actively maintained new candidates are ORNLSlicer (very active, monthly releases), RosieOS (new public release, Nov 2026), yaskawa-cadcam (active, Sep–Nov 2026) and the vendor SDKs (Doosan, Rainbow, Aotai). Maupertuis RAM is licensed but ROS 1 and only lightly maintained. lstm-control-waam (iWAAM) is licensed but stale. Several interesting repos (Soo, WAAM-ViD, ctrl_weld, iWAAM core) have no licence, or no public code at all.

### Cited Findings

| Repository | Licence | Created | Last substantive commit | Commits since 2025-12-21 | Releases | Issues/PRs | Target robot / controller |
|---|---|---|---|---|---|---|---|
| [advanced-metal-research/RosieOS-public](https://github.com/advanced-metal-research/RosieOS-public) | Apache-2.0 | 2026-11-02 | 2026-11-22 "add the Rosie 1430 model" | 2 (public mirror) | none | 2 PRs (one merged 2026-12-14, one open 2026-12-16) | Own Rosie arms, EtherCAT A6 drives; Jetson/RevPi |
| [ORNLSlicer/ORNLSlicer](https://github.com/ORNLSlicer/ORNLSlicer) | GPL-3.0 | 2023-04-10 | 2026-12-16 | ≥100 | v2.3.0 2026-11-20, v2.2.0 2026-10-20, v2.1.0 2026-08-20 | active PRs (#414–#418, 2026-12-14 to 12-18) | Machine posts: Arc Specialties, AML3D, Gudel, MELD, Meltio, Romi-Fanuc, Siemens… |
| [MQCIA/yaskawa-cadcam](https://github.com/MQCIA/yaskawa-cadcam) | MIT (LICENSE file; GitHub shows NOASSERTION) | 2026-09-10 | 2026-11-04 | 27 | none | — | Yaskawa MA2010/AR2010, DX200, D500/H1000D positioners |
| [InstitutMaupertuis/ros_additive_manufacturing](https://gitlab.com/InstitutMaupertuis/ros_additive_manufacturing) (GitLab) | BSD-3-Clause-Attribution | 2017-01-31 | 2026-04-15 | 4 | — | — | Brand-specific program generation; ROS 1 Melodic |
| [lucascbarbosa/lstm-control-waam](https://github.com/lucascbarbosa/lstm-control-waam) | GPL-3.0 | — | 2024-06-19 | 0 (**stale**) | none | — | KUKA KR90 + Fronius CMT + Xiris (ROS 1) |
| [ychwang/atvisiontech](https://github.com/ychwang/atvisiontech) (Aotai API) | Apache-2.0 (repo); SDK binary-only | 2026-10-19 | 2026-11-07 push | n/a | none | — | Aubo, xCore (Rokae) per docs |
| [kassowrobots/nitro-welding-pwrs-interface](https://gitlab.com/kassowrobots/nitro-welding-pwrs-interface) (GitLab) | BSD in file headers; no LICENSE file in tree | 2025-12-01 | 2025-12-02 (activity 2026-12-16) | ~0 | — | — | Kassow KR cobots (CBun plugin) |
| [DoosanRobotics/API-DRFL](https://github.com/DoosanRobotics/API-DRFL) | BSD-3-Clause | 2022-05-10 | 2026-12-04 (v1.33.6) | 26 | yes | — | Doosan cobots |
| [RainbowRobotics/rbpodo](https://github.com/RainbowRobotics/rbpodo) | Apache-2.0 | 2024-03-21 | 2026-07-23 (0.16.14) | 11 | yes | — | Rainbow RB cobots |
| [JosephTLockwood/Soo](https://github.com/JosephTLockwood/Soo) | **none** | — | 2026-12-02 | active | — | — | KUKA KR C5 + Fronius TPS 400i |
| [fernandodeupna/WAAM-FreeCAD](https://github.com/fernandodeupna/WAAM-FreeCAD) | GPL-3.0-or-later (README) | 2026-09-28 | 2026-11-19 v1.0.4 | 3 | Zenodo | — | NC output (generic) |
| [ikh-innovation/roboweldar-rose-ap](https://github.com/ikh-innovation/roboweldar-rose-ap) | Apache-2.0 | 2021 | 2021-05-31 (**stale**) | 0 | — | — | Robot-agnostic (photogrammetry) |
| [samuel-etver/laser-welding-path-edit-with-filter](https://github.com/samuel-etver/laser-welding-path-edit-with-filter) | CC0-1.0 | — | 2024-06-11 (**stale**) | 0 | — | — | Siemens S7-300 / Modbus-TCP pipe laser welder |
| [IFRA-Cranfield/WAAM-ViD](https://github.com/IFRA-Cranfield/WAAM-ViD) | **none** | 2025-04-10 | 2025-10-29 (README) | 0 | — | — | Sensor-side |
| [jr-hartono/ctrl_weld](https://github.com/jr-hartono/ctrl_weld) | **none** | 2026-11-27 | 2026-12-05 | 100 | — | — | ABB GoFa CRB 15000 via EGM |

Sources: `gh api repos/<repo>`, `/commits?since=2025-12-21T00:00:00Z`, `/releases`, `/issues?state=all`, and the GitLab v4 project/commits endpoints, all run on 2026-12-21. Links are in the first column.

- Maupertuis RAM: "first tested on ROS Kinetic … documentation for Melodic", experimental, released only in EOL distros. — [ROS wiki mirror](https://whiteoak.umd.edu/roswiki/ros_additive_manufacturing.html)
- RosieOS toolchain: Go 1.26, Node 22, pixi; `weld_planner/v1` needs CUDA ≥ 12 (or aarch64 Thor) for the motion planner. — [README](https://github.com/advanced-metal-research/RosieOS-public/blob/main/README.md)

### Inferences
- **Portability to PAROL6 (OpenWeld).**
  - RosieOS's `rt-core` assumes CiA-402 EtherCAT servo drives with encoders, while PAROL6 uses open-loop steppers. Its planner needs a CUDA GPU. What transfers is the architecture: lease/fence control admission, the weld-program contract, the certification-before-execution idea and the IO-schedule pattern. The binaries do not transfer.
  - ORNLSlicer and RAM are layer/AM-oriented. They help only if OpenWeld does TIG-wire WAAM. They do not help joint welding.
  - yaskawa-cadcam's seam detection and IK code are MIT and robot-generic in Python. Its post is DX200-only.
- The vendor-SDK route (Doosan, Rainbow, Kassow, Aotai) gives "industry-standard online tracking" only if OpenWeld buys that vendor's cobot or system. It does not apply to PAROL6.

### Gaps
- Issue and PR responsiveness could only be measured for ORNLSlicer (active PR flow) and RosieOS (2 PRs). The others have no issue traffic.
- The Kassow repo has no top-level LICENSE file, so its reuse terms rest on per-file BSD headers. Legal certainty for the whole repo was not established.

---

## Q4. Ranking of new candidates by "closeness to deployment-ready with both offline and online tracking"; does anything beat the earlier shortlist?

### Takeaway
**Nothing new beats the earlier shortlist on the combined criterion.** No newly discovered open project has both offline planning and online in-arc correction in licensed code with physical weld evidence. The RPI WAAM stack (unlicensed) is still the only open stack with a published closed loop under a real arc.

The new finds do upgrade the **offline** side:
- RosieOS (Apache-2.0, a full cell stack from a funded welding-cell startup) is the most deployment-shaped licensed welding software found in either survey.
- ORNLSlicer (GPL-3.0, national-lab maintained) is the most mature licensed WAAM slicer with industrial weld-schedule posts.

The **online** side remains available only as closed vendor features behind open SDKs or protocols (Aotai, Kassow TAST, Doosan and Rainbow arc sensing), or as a partly published academic loop (UFRJ iWAAM).

### Cited Findings
- Ranking basis: capabilities, evidence and maintenance as documented in Q1–Q3 (sources there).

| Rank | New candidate | Offline | Online (during arc) | Physical evidence | Licence / maintenance | Verdict |
|---|---|---|---|---|---|---|
| 1 | advanced-metal-research/RosieOS-public | **Yes**: STEP → joint detection → certified weld trajectories, weave, OLP UI, pendant, EtherCAT RT controller | No seam/arc sensing found; generic output IO | Company builds cells; "installed cells" referenced; no published welds | Apache-2.0; public since 2026-11-20 | Best new *offline + controller* reference; no online tracking; own hardware |
| 2 | UFRJ iWAAM (lucascbarbosa/lstm-control-waam) | Predefined trajectories (paper) | **Yes, process loop** (paper: "online trajectory correction"; code: bead width → Fronius command MPC) | Paper plus rosbags; repo cell node is simulated | GPL-3.0 for the MPC part; **stale** (2024-06); core iWAAM not public | Only new "both" claim, but mostly unpublished; WAAM, not seam tracking |
| 3 | ORNLSlicer/ORNLSlicer | **Yes**: WAAM/DED slicing; Arc Specialties weld schedules, AML3D, MELD… posts; scheduled laser-scan passes | No (scan passes are offline-planned) | >50 users (ORNL) | GPL-3.0; very active, monthly releases | Best licensed offline WAAM slicer; no tracking |
| 4 | MQCIA/yaskawa-cadcam | Yes: CAD seam → IK → DX200 JBI with ARCON, WVON weave, ARGF | No | Real cell dump only; no welds | MIT; active Sep–Nov 2026 | Useful industrial-post reference (INFORM welding); prototype |
| 5 | Vendor SDK/protocols: Aotai atsmartweldapi; Kassow Nitro Welding (TAST); Doosan API-DRFL; Rainbow rbpodo | Partly (Aotai multipass/process DB) | **Yes, but inside closed controllers** (arc tracking, laser tracking, touch sensing, TAST) | Vendor deployments (Aotai doc incident) | Apache/BSD clients; closed cores | Industry-standard online tracking reachable from open code only on that vendor's hardware |
| 6 | Institut Maupertuis RAM | Yes: WAAM trajectories, brand posts | No | Demo video (2017) | BSD-3-Attribution; ROS 1; light 2026 commits | Historic reference; offline only |
| 7 | JosephTLockwood/Soo, WAAM-FreeCAD, Multi-Robot_WAAM, RoboWeldAR, samuel-etver pipe tools | Offline only | No | Soo: real cell config unknown; samuel-etver: plant data; others none | Mixed (none / GPL / MIT / Apache / CC0) | Narrow reference pieces |

### Inferences
- For the user's question ("closest to real-world deployment-ready welding robot with online and offline tracking"):
  - The answer from the new discovery is that **no open project qualifies**. The first survey's conclusion stands.
  - The practical "closest" combinations are:
    - **(A)** RosieOS-style offline/controller architecture plus a self-built sensor loop, following RPI's architecture;
    - **(B)** an open offline planner driving a **vendor cobot whose controller already provides arc sensing or laser tracking** (Doosan, Rainbow, Kassow plus a TAST-capable power source, or an Aotai system). That gives industry-standard online tracking at the cost of vendor lock-in and not using PAROL6.
- The Kassow TAST capability message set and the Aotai process-record fields are concrete, open (BSD/Apache-labelled) examples of how industry splits tracking between power source, sensor and robot. OpenWeld could mirror these schemas in its own interfaces without copying any algorithm.

### Gaps
- Gitee could not be searched, so Chinese open stacks remain an unverified blind spot.
- Code for the 2024–2026 academic papers with physical online tracking (laser vision on UR5, pipe-root laser tracking, P-GMAW vision–arc fusion, GTAW reversed-electrode-image tracking) was not located.
- No open implementation of through-arc tracking was found in this discovery pass either. The open material is limited to interfaces (Kassow TAST data streaming) and vendor API calls (Doosan, Rainbow `arc_sensing`).
