# Chinese-ecosystem open-source welding robot projects with offline programming and online seam tracking (as of 2026-12-21)

Scope: projects from the Chinese ecosystem (Gitee, AtomGit/GitCode, GitHub repositories with Chinese code or READMEs, CSDN/Zhihu articles that link code, Chinese vendor SDKs) that combine offline path programming with **online** correction (激光视觉焊缝跟踪 laser-vision seam tracking, 电弧跟踪 through-arc tracking, 实时纠偏 real-time correction). They are scored with the rubric in `deployment_readiness_audit.md` (0–2 on each of 11 criteria, /22; subset {real welds, offline, online, power source, safety}, /10). Benchmarks: RPI WAAM stack 11/22 and 7/10; Curious-Dolphin/final_st 5/22 and 5/10.

Method. Repositories were read through `gh api` and shallow clones in `/tmp/owresearch3/<repo>/src`, read-only. Nothing was built, installed or executed. Clone heads: qubo188612/qtwelding `22f6c34eeacfb18e23e3d57354e1243f211d8013` (2024-01-25); qubo188612/mysunny `d02215e9d1760151bbd6ea5f567508e88adf085c` (2023-11-02); qubo188612/qtmysunny `8203796cd3cc2a487befad23008a1dfd94a3ac9b` (2023-10-26); StoicLee/codeit `1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d` (2026-06-08, sparse checkout); lazyshawn/NeoRobotController `23ea0396d71ca06e31751d1f4e614227780817ff` (2026-08-02); Gitee clones of huyunsong/Qt_OpenCV_Weld_Tracking `ca6329a3…`, ye-bingbo/laser-vision-sensor `f7e0acd0…` and xuzilong123/LineStructLightReconstruction `163e6759…`. No personal information was sent in any request.

## Q1. Can the Chinese ecosystem now be searched, and through which channels?

### Takeaway
Gitee still cannot be *searched* from this host: every search route is blocked or JavaScript-only. Individual Gitee repositories *can* be cloned anonymously over HTTPS, though, so any Gitee URL found elsewhere can be read. The productive new channel was **GitHub code search on Chinese terms**, which matches file contents and comments, unlike the name/description repository search used earlier. That search surfaced every substantive find below. AtomGit (GitCode) has an anonymous search API, but it returned almost nothing, and its git endpoints refused clones.

### Cited Findings
- **Gitee open API, anonymous.** `GET https://gitee.com/api/v5/search/repositories?q=<term>&per_page=20` returned HTTP 200 with body `[]` for 焊缝跟踪, 焊接机器人, welding, weld and "seam tracking". With `access_token=` left empty, it returned 401 `{"message":"401 Unauthorized: Access token does not exist"}`. So the endpoint expects a token, and anonymous calls get an empty list. — direct `curl` calls on 2026-12-21
- **Gitee repo metadata API.** `GET https://gitee.com/api/v5/repos/{owner}/{repo}` (tried on mindspore/mindspore and openharmony/docs) returned an HTML **403** page from this host. — direct `curl`
- **Gitee web search.** `gitee.com/search?q=…` and `search.gitee.com/?…` both redirect to `so.gitee.com`, which serves an 849-byte JavaScript shell with no results. `gitee.com/explore/robot`, `/explore/industrial-control` and `/explore/all?…` returned **405**, and `gitee.com/topics/焊接` and `/topics/welding` returned **404**. — direct `curl`
- **Gitee git access works.** `git ls-remote https://gitee.com/kczy/OpenRobotics.git` succeeded, and three Gitee repositories found through web search were shallow-cloned without credentials (see Q2). — direct `git` calls
- **AtomGit/GitCode.** The anonymous endpoint is `GET https://api.atomgit.com/api/v5/search?type=repo&q=…`, and the documentation says it "allows anonymous access". — [AtomGit search API doc](https://atomgit-api-doc.atomgit.com/4.search/461.search_by_type.html)
  - 12 queries (焊缝跟踪, 焊缝, 焊接机器人, 激光焊缝, 电弧跟踪, 焊缝识别, seam tracking, welding robot, weld seam, 焊接 离线编程, 焊枪, 寻位) returned 0–2 hits each. The only relevant names were `happy_wmm/Welding-robot-simulation` and `m0_71774550/1` (titled "电弧跟踪"). — direct API calls
  - `git clone` from both `atomgit.com` and `gitcode.com` returned **HTTP 418**. The repo API returned 401 and then 429 ("Limited account: p_repoRobot"). The contents of those two repositories could not be read. — direct calls
- **GitHub code search (content).** About 35 Chinese queries were run with `gh search code`, paced 7–9 s apart: 焊缝跟踪, 焊缝识别, 激光焊缝, 电弧跟踪, 焊接机器人, 起弧, 焊缝纠偏, 焊缝提取, 焊缝偏差, 焊接偏差, 电弧传感, vendor names (创想智控, 中科慧灵, 熠焜, 明图, 睿牛) and "Zhushi Tech", among others. They found the repositories in Q2: qtwelding (via 起弧), StoicLee/codeit (via 激光焊缝 and 创想智控), lazyshawn/NeoRobotController (via 起弧), jx-ing/weldone (via 电弧跟踪) and Mamamya/LaserSeamTrackingSystem (via 激光焊缝 and 焊接偏差). Multi-word Chinese phrases such as "线激光 焊缝" and "焊缝 寻位" returned nothing, and two queries hit the secondary rate limit. — `gh search code`, 2026-12-21
- **Web search.** About 14 queries were run (site:gitee.com 焊缝跟踪; gitee 焊缝跟踪 源码 线结构光; gitee 焊接机器人 离线编程; 激光视觉焊缝跟踪 开源 源码; 电弧跟踪 开源; 焊接机器人 ROS2 开源; English queries naming HIT, SJTU and SCUT; Zhihu/Bilibili phrasings). The only Gitee repositories they surfaced were [huyunsong/Qt_OpenCV_Weld_Tracking](https://gitee.com/huyunsong/Qt_OpenCV_Weld_Tracking), [ye-bingbo/laser-vision-sensor](https://gitee.com/ye-bingbo/laser-vision-sensor), [xuzilong123/LineStructLightReconstruction](https://gitee.com/xuzilong123/LineStructLightReconstruction) and [baruch/robot-simulation-software](https://gitee.com/baruch/robot-simulation-software). The rest were papers, patents and CSDN articles.
- The CSDN article on "基于激光视觉的焊缝特征提取算法研究" calls the project open source but links only to the generic `https://gitcode.com/` homepage, gives no licence, and does not describe a robot interface. — [CSDN/damodev article](https://damodev.csdn.net/6a43318c10ee7a33f2844812.html)

### Inferences
- The Gitee blind spot is narrower than before but still real. Gitee-only projects that are not linked from indexed pages remain invisible. The Gitee repositories that did surface were all mirrors of, or twins to, GitHub repositories (verified: the huyunsong clone's head commit is authored by "SilentUniverse"). This suggests, without proving, that serious Chinese welding code is no more open on Gitee than on GitHub.
- GitHub content search in Chinese is the channel the earlier survey missed. Its earlier note of "zero results for 焊缝跟踪" applied to repository name/description search only.

### Gaps
- A Gitee personal access token would unlock `/api/v5/search/repositories` and the repo API. None was used, because the assignment forbids sending personal data, and no token was available.
- The two AtomGit hits (`m0_71774550/1`, `happy_wmm/Welding-robot-simulation`) could not be read because of the 418 and 401 responses.
- CSDN "源码讲解" (source-walkthrough) items for ABB plus Halcon seam tracking appear to be paid downloads; the page fetched returned 404. Their openness could not be checked.

## Q2. Which Chinese-ecosystem projects contain real offline and/or online tracking code, and what exactly do they implement?

### Takeaway
Three Chinese codebases implement **online, in-arc correction** in their own source code, which is more than any vendor SDK exposes:
- **qubo188612/qtwelding** with its sensor stack **mysunny/sunny** ("Zhushi Tech"): a laser line-seam sensor running on a Raspberry Pi plus a Qt welding host app. It does real-time look-ahead laser tracking while the arc is on, and has robot back-ends for six brands.
- **StoicLee/codeit**: through-arc TAST tracking (I_left − I_right PID) fused into a real-time weave planner. It has an Aotai power-source driver with arc-established feedback and a Chuangxiang (创想) laser-sensor Modbus driver.
- **lazyshawn/NeoRobotController**: a through-arc tracking library plus a multi-robot welding controller interface for ZMotion controllers and ABB RWS.

All three are **unlicensed** (sunny's files carry Apache-2.0 headers but the repository has no LICENSE). None publishes evidence of physical welds made with its tracking. qtwelding is stale (2024-01), and codeit is a single 2026-06 code drop that depends on a closed controller library. The remaining Chinese repositories are sensor-only algorithms, simulations or offline planners.

### Cited Findings

**A. qubo188612/qtwelding + qubo188612/mysunny (fork lineage of zhuoqiw/sunny), the most complete "product-shaped" laser-tracking stack found**
- **Repository health.**
  - qtwelding: 239 commits, 2022-10-13 to 2024-01-25. No licence, releases, CI or issues, and no README. — [repo](https://github.com/qubo188612/qtwelding); `gh api`
  - mysunny: 330 commits, 2022-08-08 to 2023-11-02, one GitHub Actions workflow. — [repo](https://github.com/qubo188612/mysunny)
  - qtmysunny (sensor GUI): 147 commits, last 2023-10-26. — [repo](https://github.com/qubo188612/qtmysunny)
  - Upstream zhuoqiw/sunny: 351 commits, 2021-10-24 to 2022-06-22, no licence. — [repo](https://github.com/zhuoqiw/sunny)
  - The owner also publishes installer repositories (`qtweldinginstall`, `qtmysunnyinstall`, `leaser_measurementinstall`). — [qubo188612 repos](https://github.com/qubo188612?tab=repositories)
- **Sensor side (sunny/mysunny).** The README says it targets a "Raspberry Pi 4 Model B", with Ubuntu 20.04 and Docker images (`zhuoqiw/sunny-tis:deploy`). — [sunny README](https://github.com/zhuoqiw/sunny)
  - The ROS 2 packages are `camera_tis`, `camera_mvs`, `laser_line_center`, `laser_line_filter`, `line_center_reconstruction`, `seam_tracking`, `modbus` and `gpio_raspberry`. — [mysunny src/](https://github.com/qubo188612/mysunny/tree/d02215e9d1760151bbd6ea5f567508e88adf085c/src/src)
  - The `seam_tracking` node subscribes to `/seam_tracking_node/pnts` (PointCloud2) and publishes `/seam_tracking_node/seam`. It is "a plugin based system [that] supports self written python code to extract seam". — [seam_tracking/README.md](https://github.com/qubo188612/mysunny/blob/d02215e9d1760151bbd6ea5f567508e88adf085c/src/src/seam_tracking/README.md)
  - The plugin loads user code with `exec(s, self._scope)`. — [codes.py](https://github.com/qubo188612/mysunny/blob/d02215e9d1760151bbd6ea5f567508e88adf085c/src/src/seam_tracking/seam_tracking/codes.py)
- **Licence status of the sensor code.** Source files carry "Copyright 2019 Zhushi Tech, Inc." with the Apache-2.0 header (30 C++ files and 19 Python files counted). All 17 `package.xml` files say `<license>TODO: License declaration</license>`, and neither repository has a LICENSE file. — [codes.py header](https://github.com/qubo188612/mysunny/blob/d02215e9d1760151bbd6ea5f567508e88adf085c/src/src/seam_tracking/seam_tracking/codes.py); grep of the clone
- **Sensor output protocol.** The host reads sensor results over Modbus TCP port 1502 (`PORT_ALS_RESULT`). The register map includes:
  - search state, `Y/Z_POINT1`, seam width and height;
  - timestamps to the millisecond, result fps and camera fps;
  - "P变量实时检测结果" X/Y/Z in µm and RX/RY/RZ in 0.0001°, plus external axes 1–3, tool number and frame number.
  — [global.h L573–L603](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/global.h#L573-L603)
- **Robot back-ends.** `ROBOT_MODEL_EMERGEN` (智昌), `DOBOT` (越彊), `UR` (优傲), `KUKA`, `KAWASAKI` and `YASKAWA`. Ports are 29999/30003/30004 for Dobot, 30001/30003 for UR, 54610/54611 for KUKA, 23 for Kawasaki and 30006–30008 for Emergen. The only welder model is `WELD_MODEL_ROBOT_LINK` ("机器人直连", welder wired through the robot), and the only PLC model is Modbus TCP. — [robotdata.h](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/robotdata.h)
  - Robot-side programs ship with the app: KUKA EKI-style XML plus `src/dat` files (`SunnyRobotKUKA_welder.xml`), and Lua scripts for "GENE". — [Robotcontrol/](https://github.com/qubo188612/qtwelding/tree/22f6c34eeacfb18e23e3d57354e1243f211d8013/Robotcontrol)
- **Program model (offline/teach side).** A command language (`my_cmd.cpp`, 7008 lines) provides:
  - `cmd_scan`, `cmd_search`/`cmd_searchend` (laser 寻位, seam finding);
  - `cmd_creat`, `cmd_trace` (build a weld path from scans with a craft file), `cmd_traceadd`, `cmd_wave` (weaving);
  - `cmd_filter`, `cmd_coord` (work-frame change), `cmd_savepcd`;
  - `cmd_tracerealtime(pos, movemodel, speed, downspeed, mode, tcp, time, samplespeed, errdis, craftfilepath, eled, elev, elem, weld, change)`.
  — [my_cmd.cpp](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/my_cmd.cpp)
  - Five weave shapes are defined (single, triangle, L, sine, ellipse), along with eye-in-hand and eye-to-hand calibration modes. — [global.h L838–L860](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/global.h#L838-L860)
- **Online tracking loop** (`tosendbuffer.cpp`, the `CMD_TRACEREALTIME` branch). — [tosendbuffer.cpp L7040–L7700](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7040-L7700)
  1. While approaching, each sensor result (`sop_cam[0].ros_line`, stamped with the robot pose when `OPEN_TIMESTAMP==1`) is converted by `Scantrace_to_Weldtrace` into a seam point and pushed into `PosBuffer`. This is the look-ahead buffer.
  2. The arc starts with `cmd_elec(eled,elev,elem,FIRE)` (L7637).
  3. In a loop, `Mytracerealtime::Principal_Component_Analysis(PosBuffer,nextPos)` (L7646; window 5, 2 mm outlier threshold) gives the next target. If its distance from the current TCP is between `samplespeed*time/1000` and `errdis`, the robot is sent `cmd_move(nextPos,MOVEP,speed,tcp)` (L7662).
  4. If the jump exceeds `errdis`, tracking aborts with "坐标位置超过容错距离" (L7684–L7688), and the arc is set back to `STATIC`.
  5. Sensor results keep being appended while the robot moves.
- **Power source.**
  - Arc state is a register write (`ROB_MOVEFIER_REG_ADD`), with current, voltage and AC/DC mode written to `ROB_WELD_CURRENT/VOLTAGE` registers. — [tosendbuffer.cpp L8019–L8060](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L8019-L8060)
  - On Dobot, FIRE becomes digital-output groups plus analog outputs scaled from 10–50 V and 60–500 A to 1–9.6 V. On Kawasaki it becomes a `w1set` weld-condition string with speed, current, voltage and weave. — [robotcontrol.cpp L1290–L1330, L1960–L1990](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/robotcontrol.cpp#L1960-L1990)
  - No arc-established feedback is checked before tracking starts: the code waits a fixed `usleep(ROB_WORK_DELAY)` of 100 ms. — [tosendbuffer.cpp L7637–L7640](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7637-L7640); [global.h L85](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/global.h#L85)
- **Evidence of physical use.** No README, photos, videos, papers or weld data were found in qtwelding, mysunny or sunny. The company "Zhushi Tech, Inc." could not be identified: web searches for "Zhushi Tech" laser seam and "筑石" 激光焊缝跟踪 returned nothing. — WebSearch queries run on 2026-12-21 (no matching result)

**B. StoicLee/codeit (`weldplanner/`), open TAST arc tracking with an Aotai welder and a Chuangxiang laser driver, on a closed controller framework**
- **Repository health.** One commit, "Initial code import", dated 2026-06-08. No licence, CI or releases. The owner's profile says "undergraduate from Southeast University". — [repo](https://github.com/StoicLee/codeit); `gh api users/StoicLee`
- **Dependencies.** The project is "基于 CodeIt 框架的机器人控制系统部署工程" (a deployment project on the CodeIt framework) for the 泰科臂 (TaikeArm). The build needs `find_package(codeit REQUIRED PATHS /usr/codeit/current_version)`. That library is not in the repository, and no public source for it was found. — [README.md](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/README.md); [CMakeLists.txt L65–L86](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/CMakeLists.txt#L65-L86)
- **Tracking design.** `TastSourceType` selects `ArcCurrent` ("基于焊机电流的摆动补偿 (I_left - I_right)", weave compensation from welder current) or `LaserSensor` ("横向/高度误差 mm", lateral/height error in mm).
  - `TrackingParams` holds `sampleRate` (50 ms by default, "建议比 Modbus Poll 200ms 更快", i.e. should be faster than the 200 ms Modbus poll), `deadBand` (5 A), `maxCorrection` and `maxTaskCorrection` (5 mm), PID gains and `trapezoidSamplingWindow` (0.6).
  - `TouchSenseParams` stores touch-sensing offsets in 50 slots.
  — [weave_fusion_planner.hpp L61–L215](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/weldplanner/include/weave_fusion_planner.hpp#L61-L215)
- **Tracking implementation.** `TastPlanner::tastMotionFusion` integrates a correction velocity `v_des = -(Kp*err + Kd*d_err)/1000`. The error is updated once per weave period (`dt_step = pitch/v_seam`), integrated at the controller sample period (`samplePeriodNs()`), passed through a deadband and velocity-limited. The first arc cycle is forced to zero. The comment "仅保留电流跟踪" says only current tracking is kept, so the laser path is not wired into the fusion. — [weave_fusion_planner.cpp L1909–L2000](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/weldplanner/src/weave_fusion_planner.cpp#L1909-L2000)
  - A built-in `WeldSimulator` produces synthetic current from the weave offset plus a fixed 5 mm seam error, which indicates the loop was at least simulated. — [weave_fusion_planner.cpp L1700–L1730](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/weldplanner/src/weave_fusion_planner.cpp#L1700-L1730)
- **Power source.** `WeldModbusTCPATR` decodes status bits `arc_stable` ("引弧成功", arc ignited), `has_current` ("用来判断是否起弧成功", used to judge whether the arc started), `torch_collision` and fault bits. It supports gradual arc-on current and voltage ramps. Comments map current and voltage to "奥太 Reg 2004/2008" (Aotai registers). — [weld_modbus.hpp L77–L100](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/subsystem_module/weld_modbus_tcp_module/weld_modbus.hpp#L77-L100); [weave_fusion_planner.hpp L103–L118](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/weldplanner/include/weave_fusion_planner.hpp#L103-L118)
- **Laser sensor.** `LaserCRNTStatus` exposes left/right and high/low offsets in mm, seam width and depth, seam valid, laser on/off, tracker enable, process number, calibration, heartbeat, tilt height, a 寻位 (seam-finding) result, laser-line break ratio and system time in ms. — [laser_modbus_tcp_CRNT.hpp L45–L103](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/subsystem_module/laser_modbus_tcp_CRNT/laser_modbus_tcp_CRNT.hpp#L45-L103)
- **Other modules.** An Estun ERI module, grippers, cameras (Hikvision, Tuyang, RealSense) and mobile bases are also included, so this is a general cell framework, not a welding product. — `gh api …/git/trees` listing of [codeit](https://github.com/StoicLee/codeit/tree/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d)

**C. lazyshawn/NeoRobotController, a through-arc tracking library plus a multi-robot welding controller interface**
- **Repository health.** 140 commits from 2025-08-20 to 2026-08-02 (≥100 since 2025-12-21), single author, release [v1.3.0](https://github.com/lazyshawn/NeoRobotController/releases) dated 2026-08-02, no licence, no CI. — `gh api`
- **Tracking library.** `arc_tracker.h` describes "电弧跟踪算法库共包括三部分：滤波、周期参考值计算、偏差值估计" (filtering, per-cycle reference value, deviation estimate). It exposes `filter_construct/process`, `calc_interval_refrence` (quartile, mean or direct-mean reference over a weave interval) and `calc_compensate`, which outputs compensation "机器人坐标系下的偏移" (offset in the robot frame, "左为正", left positive). FIR, Kalman and input-shaping filters are also included. — [arc_tracker.h](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/src/data_process/include/data_process/arc_tracker.h); [arc_tracker.c L168–L400](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/src/data_process/arc_tracker.c#L168-L400)
- **Robot interface.** It adapts "正运动 SP 算法、正运动 RV 算法、飞秒自研算法、飞秒自研仿真器算法" (ZMotion SP and RV algorithms, an in-house algorithm and an in-house simulator), with "起息弧、摆动、跟踪、协同" parameters (arc start/stop, weaving, tracking, coordination) and special trajectories "刮擦起弧、弧坑回填" (scratch start, crater fill). — [robot_interface/README.md](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/src/robot_interface/README.md)
- **Changelog.** Entries from Oct–Nov 2025 read like field fixes: "FSAI - feat: 新增abb接口robot web services" (new ABB RWS interface), "ZMotion - fix: 修复清除报警后起弧标志未复位的问题" (arc-on flag not reset after clearing an alarm), "保留旧版本急停" (keep the old E-stop), "新增焊机节点读写接口" (new welder-node read/write interface) and "修复起弧息弧时间未读取的问题" (arc start/stop times not read). — [doc/change_log.md](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/doc/change_log.md)
- **Analysis script.** `script/view_arc_tracking.py` plots `raw_current.txt`, `fine_current.txt` and `index.txt`, i.e. it analyses logged welding current. No data files are included. — [view_arc_tracking.py](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/script/view_arc_tracking.py)
- **README.** The README is two lines ("a general teachpad demo build with Qt"). — [README.md](https://github.com/lazyshawn/NeoRobotController/blob/23ea0396d71ca06e31751d1f4e614227780817ff/README.md)

**D. Smaller or older Chinese items (algorithm-only, simulation or offline)**
- **Mamamya/LaserSeamTrackingSystem** (7 commits, 2019-05, no licence). The system is "ScanSonic的TH6I型号的激光传感器；KUKA的KR16机械臂和KRC4控制柜；工控机" (ScanSonic TH6I laser sensor, KUKA KR16 arm with KRC4 controller, industrial PC).
  - Deviations arrive as UDP broadcasts on port 59998, in units of 0.01 mm.
  - Commands go to the KRC4 over OPC-XML (`172.31.1.147:8081`), "发送控制信号的周期为90ms" (a 90 ms send period), with a buffer queue for the sensor-to-torch look-ahead.
  - No weld results are given. — [README](https://github.com/Mamamya/LaserSeamTrackingSystem)
- **jx-ing/weldone** ("大界焊接软件", MIT, 37 commits, 2026-11-09 to 2026-11-19). A browser app: STEP import, weld extraction, weld templates and process library, multi-pass, coarse/fine *virtual* locating scans, an AI assistant. `weldTracking.mjs` only flags each segment for `arcTracking` or `laserTracking` (电弧跟踪/激光跟踪) for downstream execution. No tracking algorithm or real robot driver was found. — [README](https://github.com/jx-ing/weldone); [weldTracking.mjs](https://github.com/jx-ing/weldone/blob/main/src/weldTracking.mjs)
- **Mr0wang10/OCC-welding-robot-system** (16 commits, 2026-06 to 07, no licence). "基于 OCCT 与 MFC 的工业机器人焊接离线编程与数字孪生仿真平台" (an OCCT/MFC offline-programming and digital-twin platform). It needs an external `Kine6Dof.lib`. Simulation only. — [README](https://github.com/Mr0wang10/OCC-welding-robot-system)
- **maojum/fr3_welding** (12 commits, 2026-01 to 02, no licence). A university course lab: Fairino FR3 URDF, MoveIt 2 and PCL butt-seam extraction from a `.pcd`. The executor only calls `MoveGroupInterface::plan` to a pose topic, with no Fairino SDK and no arc. — [README](https://github.com/maojum/fr3_welding); [fr3_weld_executing.cpp](https://github.com/maojum/fr3_welding/blob/main/fr3_weld_executing/src/fr3_weld_executing.cpp)
- **romi-lab/robotic-welding-demo** (PolyU Hong Kong, 60 stars, last commit 2024-11, no licence). Groove detection on point clouds, trajectory and multilayer planning on ROS Kinetic. It supports the paper "Path Planning with Automatic Seam Extraction over Point Cloud Models for Robotic Arc Welding" (RA-L), and has a Vimeo video. Offline only. — [README](https://github.com/romi-lab/robotic-welding-demo)
- **welding-robot** GitHub organisation (created 2026-11-26 to 2026-12-20, no licences). A UR5 + D415 + torch description, Isaac Sim USD files, a MoveIt 2 config, a ROS 2 `welding_interface` and a bringup package. Early-stage simulation. — [org](https://github.com/welding-robot)
- **SilentUniverse/Qt_OpenCV_Weld_Tracking** (2020, 34 stars, no licence; Gitee mirror [huyunsong](https://gitee.com/huyunsong/Qt_OpenCV_Weld_Tracking)). A Raspberry Pi plus industrial camera, Steger stripe centre and Shi-Tomasi corner detection, sending the groove position "给下位机" (to a lower-level controller). Sensor and GUI only. — [README](https://github.com/SilentUniverse/Qt_OpenCV_Weld_Tracking)
- **bingbogamer/LaserVisionSensor** (2023, no licence; Gitee [ye-bingbo/laser-vision-sensor](https://gitee.com/ye-bingbo/laser-vision-sensor), head 2023-12-05). Seam recognition with a cross-structured-light sensor. Sensor algorithm only. — [repo](https://github.com/bingbogamer/LaserVisionSensor)
- **hanhiver/welding_seam** (2019–2020, no licence). A Daheng GigE camera, laser-line groove position, and output as hex frames to an Arduino over serial (`arduino_serial.py`). Prototype only. — [TraceMain.py](https://github.com/hanhiver/welding_seam/blob/master/welding_trace_beginning/production/TraceMain.py)
- **xuzilong123/LineStructLightReconstruction** (Gitee, LICENSE added 2024-08-23). Basler capture, calibration, stripe-centre extraction and pixel-to-world conversion for line structured light. Not welding-specific. — [Gitee repo](https://gitee.com/xuzilong123/LineStructLightReconstruction)
- **lk5689416/seam_detection** ("pcl加ros实现焊缝检测", PCL plus ROS seam detection, 2024), **Babapei/seam-FIND** (2026, depth-map/point-cloud seam localisation) and **echo-cheems/deepstream-weld-seam-detection** (YOLOv8 plus Modbus TCP to a PLC, 2026). Detection only, no licences. — `gh api repos/...` metadata

### Inferences
- qtwelding is the closest thing found to an open copy of a Chinese **commercial laser-seam-tracker product**. It has a sensor appliance (RPi + camera + Modbus result server), a host app with laser 寻位, scan-to-trace, real-time tracking, weaving, PLC and multi-brand robot programs, and installer repositories. The point-by-point `MOVEP` streaming, which waits for robot idle between points, is a buffered look-ahead tracker rather than a high-rate servo correction. The achievable rate depends on each robot's protocol and is not stated.
- codeit's TAST is the first open **in-arc lateral-correction** implementation found that is coded against a real power-source register map with arc-established feedback (Aotai). It cannot run without the closed CodeIt runtime. Its provenance (an undergraduate's one-off import of what appears to be company framework code) also makes its reuse status doubtful.
- NeoRobotController looks like in-house production code from a small integrator ("FSAI"/"飞秒"; the name is unconfirmed). The changelog's alarm, E-stop and arc-flag fixes suggest it runs on real cells, but nothing published shows welds.

### Gaps
- No physical-weld evidence (videos, papers, weld data) was found for qtwelding/sunny, codeit or NeoRobotController. Bilibili and WeChat channels could not be searched effectively, and the companies behind them ("Zhushi Tech", "FSAI/飞秒", TaikeArm/CodeIt) could not be identified.
- The tracking rate and accuracy of qtwelding, and the TAST gains used in practice by codeit and NeoRobotController, are not documented.
- Whether "Zhushi Tech" authorised the Apache-2.0 headers, and whether StoicLee was permitted to publish codeit, cannot be determined from the repositories.

## Q3. What do Chinese vendor and sensor ecosystems open up (Fairino, Aotai, Inexbot, STEP, Dobot, Chuangxiang and other laser sensors)?

### Takeaway
The pattern from `vendor_and_industry_open_software.md` holds for Chinese vendors: **open documentation or SDK clients, closed tracking implementations inside controllers or sensors.** Inexbot (纳博特) publishes extensive Chinese docs for laser 寻位 and tracking but no code. Fairino's open SDK and ROS 2 driver headers repeat its 激光焊缝跟踪 and 电弧跟踪 calls. The genuinely useful open artefacts are the **Modbus register maps of Chinese laser seam sensors** embedded in community code: the ALS map in qtwelding and the 创想 "CRNT" map in codeit.

### Cited Findings
- **Inexbot (纳博特) docs.** They describe "激光跟踪即采用激光视觉传感器超前焊枪进行检测 … 当滞后于激光线的焊枪抵达对应的检测位置时，将偏差补偿到当前的…" (the sensor looks ahead of the torch, and the deviation is applied when the torch reaches that point). They claim "保证工具手精度<2mm，那么激光寻位的精度就可以精确到 ±0.5mm" (with tool accuracy under 2 mm, laser seam finding reaches ±0.5 mm) and support up to 99 process-parameter sets. The docs link Bilibili demo videos. No source is provided. — [激光寻位-跟踪.md](https://github.com/inexbot/inexbot-document-zh/blob/main/docs/zh/%E8%A1%8C%E4%B8%9A%E6%96%B9%E6%A1%88/%E6%BF%80%E5%85%89%E5%AF%BB%E4%BD%8D-%E8%B7%9F%E8%B8%AA.md)
- **Inexbot SDK repository.** The repo has no licence (pushed 2026-12-11). It is the docs source for open.inexbot.com, covering C++/C#/Python host SDKs, a JSON protocol and ROS. Its command list includes arc-tracking command words. — [inexbot-sdk README](https://github.com/inexbot/inexbot-sdk); [JSON 命令字列表](https://github.com/inexbot/inexbot-sdk/blob/main/docs/zh/05.JSON-%E5%8D%8F%E8%AE%AE/01.RTL-22.07/01.%E5%8D%8F%E8%AE%AE/04.%E9%99%84%E5%BD%95-%E5%91%BD%E4%BB%A4%E5%AD%97%E5%88%97%E8%A1%A8%282207%29.md)
- **Fairino ROS 2 driver.** `robot.h` in `frcobot_ros2` (several `fairino_hardware_v3_9_x` copies) contains 激光焊缝 and 电弧跟踪 API comments, and `command_server.cpp` exposes 电弧跟踪 commands. As documented earlier, these are XML-RPC calls to the closed controller. — [frcobot_ros2](https://github.com/FAIR-INNOVATION/frcobot_ros2); GitHub code search hits on 2026-12-21
- **STEP (新时达) manuals.** Text extracts of STEP "线激光焊接功能使用说明书" (line-laser welding function manual) V1.8.x appear in a third-party repository, On-aroll/STEPROBOT (no licence). These are copies of vendor manuals, not code. — [STEPROBOT](https://github.com/On-aroll/STEPROBOT)
- **Laser seam sensor registers.** In codeit, the Chuangxiang (创想, "CRNT") sensor register map and the Aotai welder status bits are recorded in code comments (see Q2-B). In qtwelding, the ALS result register map is on port 1502 (see Q2-A). Fairino's controller lists drivers for "101-Ruineng 102-Chuangxiang 103-Quanshi 104-Tongzhou 105-Aotai". — [vendor_and_industry_open_software.md](vendor_and_industry_open_software.md); [laser_modbus_tcp_CRNT.hpp](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/subsystem_module/laser_modbus_tcp_CRNT/laser_modbus_tcp_CRNT.hpp#L45-L103)
- **Other vendor names.** GitHub code search for 睿牛 hit the rate limit and was not retried. 明图 激光, 熠焜, 全视 焊缝 and 同舟 焊缝 returned no relevant code. 中科慧灵 matched only news and job-listing repositories. — `gh search code`, 2026-12-21

### Inferences
- In China, as elsewhere, industry-standard online tracking (laser look-ahead, through-arc TAST, touch 寻位) lives inside controllers (Fairino, Inexbot, STEP, Dobot) or sensor appliances (Chuangxiang and others). Open community code talks to these devices through simple Modbus TCP register maps: offsets in mm, seam valid, heartbeat, timestamp. For OpenWeld, these maps are a concrete, vendor-proven **interface schema** for a tracker, and a design reference for a look-ahead buffer with an outlier filter and an abort on error distance (qtwelding), and for a deadband/PID TAST with a per-cycle update and correction limits (codeit, NeoRobotController). Code reuse is blocked by the missing licences, but re-implementation from the documented behaviour is not.

### Gaps
- No Chinese laser-sensor maker (创想, 明图, 睿牛, 全视, 同舟, 中科慧灵, 博清) was found with an official open SDK or ROS driver on GitHub, or on the few Gitee pages reachable. Official register documents were not located.

## Q4. How do the Chinese candidates score, and is any closer to real-world deployment than the current shortlist?

### Takeaway
**No.** The best Chinese stack, qtwelding + sunny, scores **10/22 overall and 4/10 on the subset**, below the RPI WAAM stack (11/22, 7/10) on both. It ties OpenWeld overall and sits under final_st on the subset (5/10). The cause is the same as for the other shortlist entries: no published physical welds with the tracking active, no licence, and staleness. It does have the most complete **industrial-shaped** online laser-tracking design found in any open repository. If physical-weld evidence surfaced, it could reach about 13/22 and 7/10. codeit (6/22, 4/10) and NeoRobotController (7/22, 3/10) contribute open through-arc tracking logic but are not deployable as published.

### Cited Findings

**Scorecard (same rubric; hardware-bound criteria are capped at 1 without hardware evidence)**

| Project | Real welds | Offline | Online | Power src | Safety | Calib. | Usability | Eng. | Maint. | Licence | Portability | **Total /22** | **Subset /10** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qubo188612/qtwelding + mysunny/sunny | 0 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 0 | 1 | 2 | **10** | **4** |
| jx-ing/weldone | 0 | 1 | 0 | 0 | 0 | 0 | 2 | 1 | 1 | 2 | 1 | **8** | **1** |
| lazyshawn/NeoRobotController | 0 | 0 | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 0 | 1 | **7** | **3** |
| StoicLee/codeit (weldplanner) | 0 | 1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 | 0 | 0 | **6** | **4** |
| maojum/fr3_welding | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 1 | **4** | **1** |
| romi-lab/robotic-welding-demo | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 | **3** | **1** |
| Mr0wang10/OCC-welding-robot-system | 0 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | **3** | **1** |
| Mamamya/LaserSeamTrackingSystem | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | **2** | **1** |
| *Benchmark: RPI WAAM stack* | 2 | 1 | 1 | 2 | 1 | 2 | 0 | 0 | 1 | 1 | 0 | *11* | *7* |
| *Benchmark: Curious-Dolphin/final_st* | 1 | 0 | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | *5* | *5* |

Benchmarks are from [deployment_readiness_audit.md](deployment_readiness_audit.md).

**Evidence per cell for the top three**
- **qtwelding + sunny.**
  - **Online 1:** look-ahead laser tracking while the arc is on, with buffer, PCA filter and error-distance abort (Q2-A). It is capped at 1 because there is no hardware evidence, no stated rate and no published accuracy.
  - **Offline 1:** scan-, search- and trace-based path generation with craft postures and weaving. There is no CAD-to-path and no collision checking.
  - **Power source 1:** current, voltage and arc on/off through robot I/O and commands; no arc-established check.
  - **Safety 1:** manual stop (`b_cmdlist_build`), error-distance abort, arc off at the end, and an arc-off option (`weld=false`). No E-stop chain or sensor-dropout watchdog was seen.
  - **Calibration 1:** hand-eye calibration (eye-in-hand/eye-to-hand) and TCP dialogs, use unverified.
  - **Usability 1:** a Qt GUI with robot, weld and PLC settings dialogs and installer repositories, but no README or documentation.
  - **Engineering 1:** mysunny has pytest files and a Docker CI workflow. qtwelding has neither tests nor releases.
  - **Maintenance 0:** last commit 2024-01-25.
  - **Licence 1:** Apache-2.0 headers on the sensor files only, with no LICENSE file. The host app, which contains the tracking loop, is unlicensed. Scored 0 if the headers are disregarded, giving 9/22.
  - **Portability 2:** six robot brands and a Raspberry Pi sensor.
- **NeoRobotController.**
  - **Online 1:** through-arc compensation library, use unverified.
  - **Power source 1:** welder node read/write, arc start/stop times, scratch start, crater fill.
  - **Safety 1:** E-stop and alarm handling in the changelog.
  - **Engineering 1:** v1.3.0 release and changelog, but no automated tests.
  - **Maintenance 1:** active, single author.
  - **Portability 1:** ZMotion controllers and ABB RWS.
- **codeit.**
  - **Online 1:** TAST PID implemented and simulated.
  - **Power source 1:** Aotai Modbus with `arc_stable`/`has_current`, untested on hardware as far as can be seen.
  - **Safety 1:** torch-collision bit and correction limits.
  - **Usability 0:** it cannot be built without the closed `codeit` library.
  - **Maintenance 1:** one-off drop in 2026-06.

**Staleness flags (no substantive commit since 2025-12-21).**
- Stale: qtwelding (2024-01), mysunny (2023-11), qtmysunny (2023-10), zhuoqiw/sunny (2022-06), Mamamya (2019-05), SilentUniverse (2020-02), hanhiver (2020-03), bingbogamer (2023-08), romi-lab (2024-11, README only).
- Active in the last 12 months: NeoRobotController (to 2026-08), codeit (single drop 2026-06), weldone (2026-11), Mr0wang10 (2026-07), maojum (2026-02), the welding-robot org (2026-12).
- Source: `gh api repos/<r>/commits`

### Inferences
- **Sensitivity.** If evidence appeared that qtwelding/sunny shipped in welding cells (for example, vendor videos), real welds could reach 1 and online 2, giving about 12–13/22 and 6–7/10. That would match or beat RPI on the subset, but with **lateral seam tracking**, which RPI lacks. This is the single most valuable follow-up lead from the Chinese ecosystem, but on the published evidence it does not outrank RPI.
- For a "closest to deployable with both features" recommendation, Chinese findings strengthen the existing conclusion: deployable online tracking is in closed controllers and sensors (Fairino, Inexbot, Aotai, Chuangxiang-class sensors). The open code that drives them (qtwelding, codeit, NeoRobotController) is unlicensed integrator code, not a maintained open project.
- For OpenWeld specifically (PAROL6, TIG), the reusable ideas are:
  - qtwelding's look-ahead buffer → PCA smoothing → distance-gated next-point streaming → abort on jump;
  - the sensor Modbus result schema (offset, seam valid, heartbeat, timestamp);
  - codeit's TAST guard rails (deadband, per-cycle step limit, whole-task limit, zeroed first cycle).
  The code itself cannot be copied without licences.

### Gaps
- Gitee-only projects and Bilibili/WeChat demonstrations remain unsampled because Gitee search, AtomGit cloning and Bilibili search were unavailable. A Gitee API token, or a manual browser search of `so.gitee.com` for 焊缝跟踪, 激光跟踪, 电弧跟踪 and 焊接机器人 ROS, is the next step.
- The scores for codeit's calibration and NeoRobotController's usability rest on brief reads of a sparse checkout and a two-line README. They could move by ±1.
