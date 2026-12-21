# Open-source online weld seam tracking modules (laser-line, through-arc, AVC, vision/IR): status as of 2026-12-21

Scope: standalone seam-sensing / tracking software and sensor modules that could be the online-tracking part of an OpenWeld base project (PAROL6, open-loop steppers, 0.5–1 kg payload, TIG). Complete welding cells and robot drivers are covered by other researchers.

Method: GitHub repo and code search (`gh search repos/code`), blobless read-only clones in `/tmp/owresearch/<owner_repo>` (fresh clones, not the older `/tmp/owrefs` copies; nothing was built or run), `gh api` for metadata, commits, issues and releases, plus web and paper searches (SciSpace, vendor datasheets, LinuxCNC docs). Quoted parameter values and function names come from the source files named. Where a link points at a repository, the fact was read from the named file in that repository at its default-branch HEAD on 2026-12-21.

OpenWeld baseline (for context): the cell logs arc voltage through an isolated transducer (0.027 V/LSB, about 0.017 mm of arc length per LSB under the 1.6 V/mm `wps.py` model) but "logs it; it does not control on it". The laser-line seam sensor is described only on paper, as "a project after the basic cell works" — [docs/learn/07-sensing.md](../../docs/learn/07-sensing.md).

---

## Q1. What does each candidate really implement? (files/functions, sensor, update rate, latency handling, accuracy, robot interface)

### Takeaway
Very few open repositories close a real-time loop between a seam sensor and a robot while welding:
- **Curious-Dolphin/final_st**: coaxial grayscale camera to ABB EGM at 250 Hz, with PID and look-ahead delay compensation, for laser welding.
- **vomolexandr/Laser_Seam_Tracking**: Raspberry Pi with a 532 nm line laser, sending corrections to the robot over Modbus RTU at about 10 Hz, in 1 mm steps.
- **rpiRobotics/Convergent_Manufacturing_WAAM**: FLIR IR camera updating travel speed and wire feed at 1 Hz, on 125 Hz MotoPlus joint streaming.
- **romi-lab/robotic-sealing**: camera to UR `speedl`, but for sealing, not welding.

Everything else falls into one of these groups:
- offline processing of recorded laser-stripe frames (thillRobot, 2026, recorded under GMAW arcs);
- PyBullet simulation (CSSunYifeng, 2026);
- pre-weld scan-then-plan (ilaya2606 and the PCL repos);
- deep-learning segmentation without a robot loop.

No open implementation of through-arc seam tracking or of TIG arc-voltage control was found. LinuxCNC's plasma THC (QtPlasmaC/plasmac) is the only maintained open arc-voltage height controller, and it is for plasma cutting.

### Cited Findings

#### A. Repos that close a sensor-to-robot loop during the process

**Curious-Dolphin/final_st** ("seam_track_v2", C++, laser beam welding, ABB EGM)
- The README says: "The seam tracker allows real time correction of the path for laser welding ... Originally written by Davide Boldrin ... partially rewritten to work on a different case" — [README.md](https://github.com/Curious-Dolphin/final_st/blob/main/README.md)
- Architecture: `main()` starts three threads, `Ximea_Camera`, `Egm_Sensor` and `Udp_Server`, that share a `Grey_Alg` object — [main.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/main.cpp)
- Camera: XIMEA camera (xiAPI) at `m_frequency{100}` fps, exposure 400 µs (range 50–800 µs) — [ximea_camera.h](https://github.com/Curious-Dolphin/final_st/blob/main/ximea_camera.h)
- Image algorithm: `Grey_Alg::analyse_image()` takes a grayscale ROI, runs Canny and `cv::HoughLines` to find the joint edge and gap, and stores seam and gap points in world coordinates using the robot pose captured at the image timestamp (`add_rob_pose`) — [grey_alg.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/grey_alg.cpp)
- Robot interface: ABB EGM (Google protobuf `egm.pb.cc`) on UDP port 6510 at `m_f_egm{250}` Hz — [egm_sensor.h](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.h)
- Latency handling, look-ahead: `x_adv = x_egm + verse_x_motion * m_v_steady * m_delay_egm_ms / 1000.0` with `m_delay_egm_ms{30}` and `m_v_steady{35}` mm/s. The seam buffer is then interpolated at `x_adv` (`Interpolate2X`). This is spatial (position-indexed) buffering of seam points measured ahead of the process — [egm_sensor.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.cpp), [egm_sensor.h](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.h)
- Control laws:
  - PID on lateral offset y (Kp 1.25, Ti 300) and on yaw θz (Kp 0.125, Ti 25). θz is averaged over ±5 buffer samples.
  - Corrections are saturated at 2 mm and 1°.
  - Wobble amplitude is set to the interpolated gap width, capped at 3 mm (`wobble_controller.cpp`, serial).
  - Source: [egm_sensor.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.cpp)
- Repo hygiene: the repo includes CMake build outputs (`CMakeFiles/`, object files, an `a.out`, a `seam_track_v2` binary) and hard-coded paths (`/srv/ftp/seam-tracker/img`) — [repo tree](https://github.com/Curious-Dolphin/final_st)
- Matching paper: Boldrin, Molinari Tosatti, Previtali, Demir, "Seam tracking and gap bridging during robotic laser beam welding via grayscale imaging and wobbling", *Robotics and Computer-Integrated Manufacturing* (2024), DOI 10.1016/j.rcim.2024.102774. It describes "an online correction for robot trajectory based on a greyscale coaxial vision system ... and an adaptive wobbling strategy ... two control loops: the first ... change the robot pose ... the second ... vary the amplitude of circular wobbling as a function of the gap" — [SciSpace record](https://scispace.com/papers/seam-tracking-and-gap-bridging-during-robotic-laser-beam-39bg065r8t?utm_source=claude&utm_medium=tool)
- Reported results: "successfully tested on 2 mm thick, planar stainless-steel sheets at a maximum welding speed of 25 mm/s and yielded a maximum positioning and yaw-orientation errors of respectively 0.325 mm and 4.5°. Continuous welds could be achieved with up to 1 mm gaps" — [SciSpace record](https://scispace.com/papers/seam-tracking-and-gap-bridging-during-robotic-laser-beam-39bg065r8t?utm_source=claude&utm_medium=tool)
- Thesis: Boldrin's Politecnico di Milano MSc thesis, "Adaptive robotic laser beam welding: online visual correction of robot trajectory and control of wobbling for seam tracking and gap bridging" (2021/22) — [web search summary of politesi record](https://www.politesi.polimi.it/handle/10589/189054) (the page itself returned HTTP 403 to the fetcher).

**vomolexandr/Laser_Seam_Tracking** (Python/OpenCV on Raspberry Pi; Modbus RTU; AIR50 robot; README in Ukrainian)
- Hardware (README):
  - Raspberry Pi 4 Model B 4 GB;
  - Raspberry Pi HQ Camera (IMX477) at 2028×1520 with a 16 mm lens;
  - 532 nm narrow-band filter plus ND1000 neutral filter;
  - green line laser plus an auxiliary aiming laser;
  - RS485 board, Modbus RTU 9600 8N1;
  - robot AIR50 with R50 controller, programs in `.arl`.
  - Source: [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)
- Algorithm (`src/seam_tracking/seam_detect_modbus.py`):
  - bilateral filter;
  - HSV mask (H 20–120);
  - 3×3 opening and closing, then a 3×300 opening;
  - keep contours wider than 200 px that are straight segments;
  - if exactly two segments are found, the joint edges are (X1, Y1) and (X2, Y2);
  - write them to Modbus registers 0–3.
  - The alternative `seam_detect_profile.py` uses an intensity-profile gap search with smoothing (0.1) and a 5 px/frame rate limit.
  - Source: [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md), [seam_detect_modbus.py](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/src/seam_tracking/seam_detect_modbus.py)
- Robot side (`robot/Seam_follow.arl`):
  - stores the joint center at start as the reference;
  - moves in 1 mm Y steps;
  - corrects X by 0.05 × deviation, with a deadband of 0.125 mm (about 2 px at 15 px/mm);
  - variants with a 0.1 s timer interrupt, triggers, and a `RealTimeCorrectionPose.arl` are labelled experimental.
  - Source: [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)
- Update rate: "not measured on real hardware". The estimate is about 80–110 ms (about 10 Hz) for four separate register writes, or about 30–35 ms (about 30 Hz) for one 4-register write, plus frame processing time — [docs/modbus.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/docs/modbus.md)
- Accuracy claim: joint position "better than 0.1 mm" according to the experiments. This is a self-report; no data files are in the repo — [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)

**rpiRobotics/Convergent_Manufacturing_WAAM** (WAAM: Motoman DX200, Fronius TPS, FLIR A320, MTI 2D laser scanner, Robot Raconteur)
- Stack: the README lists Robot Raconteur drivers for FLIR, Fronius, the MTI 2D laser scanner, a microphone and the M1K clamp-current sensor, and "MotoPlus Streaming ... joint streaming commands" — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/readme.md)
- Online IR loop: `weld/streaming/cylinder_exp/weld_cylinder_spiral_ir_feedback.py`
  - subscribes to `FLIR_RR_PROCESS`;
  - computes the wire length as `norm(weld_pool - torch_bottom)` from the IR image;
  - at `feedrate_update_rate=1.` Hz sets `v_cmd = v_layer + v_gain*(nominal_pixel_reading - mean(pixel_reading))`, clamped to 5–17;
  - pushes the matching Fronius job number (wire feed) via `async_set_job_number`.
  - Source: [weld_cylinder_spiral_ir_feedback.py](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/weld/streaming/cylinder_exp/weld_cylinder_spiral_ir_feedback.py)
- Streaming rate: `streaming_rate=125.` (Hz) in the MotoPlus streaming scripts — [streaming_weld_blade_track.py](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/motoplus_rr/streaming_weld_blade_track.py)
- Scan-n-Print: an MTI 2D laser scanner on a second robot measures layer height between layers. A deposition model (height vs. torch speed and feed rate) is used "during WAAM process along with MTI scanned height profile to achieve a flat deposition surface". This is a layer-to-layer correction, not an in-layer one — [scan_n_print/README.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/scan_n_print/README.md)
- `FLIR/tracking/height_tracking.py` works offline on recorded pickle files — [height_tracking.py](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/FLIR/tracking/height_tracking.py)

**romi-lab/robotic-sealing** (ROS 1, UR via `urx`; sealing, not welding)
- "visual based feedback control on robotic sealing", partially adopted from their robotic-welding demo — [README.md](https://github.com/romi-lab/robotic-sealing/blob/main/README.md)
- `seam_tracking/script/feedback_control/seam_tracking.py` connects with `urx.Robot("192.168.0.2")` and streams `rob.speedl_tool(vel_speed, a, t)`. There is also an archived `Kalman_feedback.py` — [seam_tracking.py](https://github.com/romi-lab/robotic-sealing/blob/main/seam_tracking/script/feedback_control/seam_tracking.py)

**Older closed-loop examples (2019, unlicensed)**
- **Mamamya/LaserSeamTrackingSystem**: a ScanSonic TH6I commercial laser sensor broadcasts deviations by UDP on port 59998. A Qt app (`LaserTrackQt.cpp`) writes `RobotVar.KUKAX/Y/Z/VEL` to a KUKA KRC4 through OPC XML-DA SOAP over HTTP. That is variable polling, not RSI — [README.md](https://github.com/Mamamya/LaserSeamTrackingSystem/blob/master/README.md), [LaserTrackQt.cpp](https://github.com/Mamamya/LaserSeamTrackingSystem/blob/master/LaserTrackQt/LaserTrackQt/LaserTrackQt.cpp)
- **ZWC001/laser-vision-based-seam-track**: Qt app with an `OnlineTrack` class (100 ms / 200 ms timers, `recitifyWeldTorch`), `KalmanOptimization.cpp`, a JHCap camera and a Leadshine DMC1000 motion card (gantry) — [cpp/onlinetrack.cpp](https://github.com/ZWC001/laser-vision-based-seam-track/blob/master/cpp/onlinetrack.cpp)

#### B. Laser-stripe and seam feature extraction without a robot loop (offline or simulation)

**thillRobot/laser-tracking-weld-seams** (C++/OpenCV, GPL-3.0, "IDETC2026")
- README: "code for Laser tracking of weld seams on collaborative robotic systems, IDETC2026" — [README.md](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/README.md)
- `laserExtraction` class (`laser_extraction.h/.cpp`): `extractLaserStripeCentroid` (column centroid), `columnAverageThresh`, `find_lines` (Hough), `find_seam` (line intersection), `distortionModel` — [laser_extraction.h](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_extraction.h)
- `laser_tracking.cpp` `main()` reads recorded frames with `cv::imread` from `src/scans/recording2026022x_*`, chosen per weld process (`"_spray"`, `"_pulse"`, `"_shortarc"`; one trial is commented "with weave"). It then runs:
  - two 6-state constant-acceleration `cv::KalmanFilter`s, one on the seam pixel and one on the two line slopes, with dt = 0.033 s (about 30 fps);
  - noise-weighted stacking of 5 frames (`sum_stdm`, using average intensity as the arc-noise metric);
  - polygon masks around the previous seam (`draw_mask`).
  - Source: [laser_tracking.cpp](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_tracking.cpp)
- An inline comment records "short arc (rmd) run 3, error [x,z]: 0.673162, 0.684531". The units are not stated — [laser_tracking.cpp](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_tracking.cpp)
- There is no camera driver and no robot interface in the code.

**CSSunYifeng/SeamTracking** (Python; code for an IEEE TII 2026 paper)
- Layout: `Detector/` holds the deep-learning seam detection (HRNet/OmniPose-style backbones, DCNv2, train/test/ONNX export). `Motion/` holds "PyBullet-based motion simulation examples for seam tracking" — [README.md](https://github.com/CSSunYifeng/SeamTracking/blob/main/README.md)
- Simulated sensor: `Motion/server/camera.py` renders a 320×200 synthetic stripe image with `p.getCameraImage`, maps it with a stored homography, and runs `hrnet_onnx` — [camera.py](https://github.com/CSSunYifeng/SeamTracking/blob/main/Motion/server/camera.py)
- Tracking loop: `Motion/client/action/motion.py` `seamTracking.seamtrackingLoop()` keeps a `deque` buffer of detected targets, checks step length (`step_length_floor/upper`), computes the orientation from the detected point and vector pair (`getOriOnTCP`/`getOriOnSensor`), and sends line segments over a localhost UDP controller — [motion.py](https://github.com/CSSunYifeng/SeamTracking/blob/main/Motion/client/action/motion.py)
- Robot models are ABB IRB1410, IRB2400 and KUKA URDFs used in simulation. The repo contains no real-robot driver — [Motion tree](https://github.com/CSSunYifeng/SeamTracking/tree/main/Motion/server)
- Paper (Chu et al., *IEEE TII* 2026, DOI 10.1109/TII.2026.3661009): "point-vector pair" superpixels from "a single-stage deep convolutional network, enabling efficient, robust detection under welding glare, spatter, smoke, and reflections", plus "a feedforward leading-direction control algorithm"; "mean absolute laser focal position errors of 0.16 and 0.20 mm and mean absolute 3-D laser incident-direction errors of 0.99° and 1.58°" — [SciSpace record](https://scispace.com/papers/a-robotic-laser-welding-seam-tracking-method-for-complex-3-d-7u7fftlua504?utm_source=claude&utm_medium=tool)
- Data: the dataset (HF `xmuczq/SeamTracking`, 24,918 files) is CC-BY-4.0. The model weights repo declares no license — [HF dataset API](https://huggingface.co/api/datasets/xmuczq/SeamTracking), [HF model API](https://huggingface.co/api/models/xmuczq/SeamTracking)

**baggepinnen/PFSeamTracking.jl** (Julia)
- Implements "Particle Filter Framework for 6D Seam Tracking Under Large External Forces Using 2D Laser Sensors" (Bagge Carlson, Karlsson, Robertsson, Johansson, IROS 2016). `simulate_tracking.jl` runs Monte-Carlo simulations; the package was never registered — [README.md](https://github.com/baggepinnen/PFSeamTracking.jl/blob/master/README.md)
- Last commit 2020-02-09 (a TagBot merge). The CI targets Julia 0.4 — [commits](https://github.com/baggepinnen/PFSeamTracking.jl/commits/master)

**Smaller laser-stripe demos**
- doctor-TZ/Laser-Guided-Weld-Seam-Tracking (Python): gray-centroid sub-pixel stripe, RANSAC lines, intersection and a Kalman filter; triangulation ΔZ model. The README calls it "a technical demonstration for a CV Algorithm Engineer position ... utilizing consumer-grade hardware" — [README.md](https://github.com/doctor-TZ/Laser-Guided-Weld-Seam-Tracking/blob/main/README.md)
- SilentUniverse/Qt_OpenCV_Weld_Tracking (C++/Qt): Raspberry Pi plus industrial camera, Steger centerline and Shi-Tomasi corners for sub-pixel groove points; GUI only — [README.md](https://github.com/SilentUniverse/Qt_OpenCV_Weld_Tracking/blob/master/README.md)
- hrashrafi/weld-vision: classical seam tracking (edges, Hough, optical flow), a YOLOv8 defect model, and exposure fusion against arc glare; "Tested on Apple Silicon"; no robot — [README.md](https://github.com/hrashrafi/weld-vision/blob/main/README.md)

**Deep-learning seam segmentation (models only, no loop)**
- QihaoMa/DL-NBJL (Apache-2.0): "Real-time detection and localization method for weld seam of narrow butt joint based on semantic segmentation". `SegmentNet/` is ENet with strip pooling (PyTorch). `Locate/` is C++ with `KalmanFilter.cpp`, `RANSAC.cpp`, `ZhangSuenThin.cpp` and `NarrowLocate.cpp` — [repo](https://github.com/QihaoMa/DL-NBJL)
- hackerschen/DSNet: "A Dynamic Squeeze Network for Real-time Weld Seam Image Segmentation"; PyTorch 2.1 and an NVIDIA GPU required — [README.md](https://github.com/hackerschen/DSNet/blob/main/README.md)
- DmitriyKras/seamTracker (and the ILT-ITMO copy): training scripts for YOLO, a stripe CNN, a 1-D signal CNN and a 3-D CNN, plus `test_rknn.py` for Rockchip NPU deployment. There is no README content — [repo](https://github.com/DmitriyKras/seamTracker)
- Papers without located code report real-time laser-vision tracking figures:
  - 55.2 FPS and 0.154 mm error with temporal-sequence stripe segmentation — [Chen 2026, Applied Optics](https://scispace.com/papers/real-time-laser-stripe-robust-detection-for-robotic-weld-gx1qkqbmk41o?utm_source=claude&utm_medium=tool)
  - an adaptive Kalman filter plus multi-rate B-spline to bridge "sampling rate mismatches between vision sensors and robot controllers", ±0.5 mm on a UR5 — [Wang et al. 2026](https://scispace.com/papers/adaptive-kalman-filter-based-trajectory-prediction-guided-eqvjxrnisfwm?utm_source=claude&utm_medium=tool)
  - 0.31 mm mean error, laser structured light on an industrial robot — [Nguyen et al. 2024, JMP](https://scispace.com/papers/development-of-a-vision-system-integrated-with-industrial-2p78kw7azd?utm_source=claude&utm_medium=tool)
  - a mean joint-to-beam offset of 0.14 mm with in-head vision — [Nilsen & Sikström 2025](https://scispace.com/papers/integrated-vision-based-seam-tracking-system-for-robotic-thqlpsg138e3?utm_source=claude&utm_medium=tool)
  - 30 FPS at 720p on a Jetson Nano, ±0.23 mm average — [Koçak & Saygın 2025](https://scispace.com/papers/real-time-laser-weld-point-seam-tracking-system-for-robotic-bmcunlv2cjti?utm_source=claude&utm_medium=tool)
  - a pre-arc stripe template, a dynamic ROI and slope-constrained RANSAC during welding — [Chen et al. 2025](https://scispace.com/papers/real-time-seam-extraction-using-laser-vision-sensing-hybrid-b0cfur2kzx6x?utm_source=claude&utm_medium=tool)

#### C. Pre-weld (scan-then-plan) systems, not online tracking
- **ilaya2606/abb-welding-vision** (MIT, ROS 2): "vision-guided robotic welding and offline programming (OLP) system" for an ABB IRB 1600ID / IRC5 with an eye-in-hand RealSense D455. The pipeline runs segmentation, ICP to CAD, MoveIt 2/Pilz planning and RAPID code generation, then uploads over Robot Web Services — [README.md](https://github.com/ilaya2606/abb-welding-vision/blob/main/README.md)
- Its `d455_seam_tracker.py` (YOLOv5 with a Canny/Hough fallback, plus a depth discontinuity check) publishes `/weld_seam/points` (PoseArray) on a 0.1 s (10 Hz) timer or on a trigger service — [d455_seam_tracker.py](https://github.com/ilaya2606/abb-welding-vision/blob/main/src/abb_scanning/abb_scanning/d455_seam_tracker.py)
- `rws_upload.py` states it "Does NOT require EGM", so there is no online correction path — [rws_upload.py](https://github.com/ilaya2606/abb-welding-vision/blob/main/src/abb_scanning/abb_scanning/rws_upload.py)
- **Ermisgc/seam_tracker** (C++): YOLOv8 on TensorRT, a RealSense depth map converted to a point cloud with PCL, seam extraction and path generation for "subsequent tracking" — [README.md](https://github.com/Ermisgc/seam_tracker/blob/main/README.md)
- **thillRobot/seam_detection** (GPL-3.0, ROS 1 Noetic, PCL): "weld seam detection from pointclouds"; RANSAC plus ICP workpiece localization (ASME IDETC/CIE 2022) — [README.md](https://github.com/thillRobot/seam_detection/blob/main/README.md)
- **PatilVrush/3D_Weld_Seam_Detection_and_Tracking_using_PCL_ROS_ANN** (70★) and **indraneelpatil/3D-Weld-Seam-Tracking-using-PCL** (26★): PCL/ROS 1 seam detection from depth, 2019 — [repo](https://github.com/PatilVrush/3D_Weld_Seam_Detection_and_Tracking_using_PCL_ROS_ANN), [repo](https://github.com/indraneelpatil/3D-Weld-Seam-Tracking-using-PCL)
- **Abdulkareem771/PAROL6_URDF**: a PAROL6 welding project using MKS SERVO42C closed-loop steppers, an ESP32 and ROS 2 control. "ROS 2 sends position AND velocity commands at 100Hz". Its vision issue templates (red marker, YOLO, depth, path generator) indicate pre-weld vision-to-path — [CONTROL_SYSTEM_README.md](https://github.com/Abdulkareem771/PAROL6_URDF/blob/main/CONTROL_SYSTEM_README.md), [issue templates](https://github.com/Abdulkareem771/PAROL6_URDF/tree/main/.github/ISSUE_TEMPLATE)
- **couplet-physical-ai/robo-weld** (Apache-2.0): "synthetic seam-tracking correction loop"; "No result here validates a rob[ot]" — [README.md](https://github.com/couplet-physical-ai/robo-weld/blob/main/README.md)

#### D. ROS / ROS 2 "seam_tracking" packages
- **qubo188612/mysunny** (a copy of zhuoqiw/sunny): a ROS 2 laser-line sensor pipeline with these nodes:
  - `camera_tis` (The Imaging Source camera);
  - `laser_line_center` ("High performance line center ridge extraction algorithm with sub-pixel accuracy");
  - `line_center_reconstruction` (homography from the image plane to the laser plane, published as PointCloud2);
  - `seam_tracking` (Python plugin with `window_size`/`gap` connectivity clustering);
  - `modbus` (libmodbus output);
  - `gpio_raspberry`.
  - Every `package.xml` says `<license>TODO: License declaration</license>`.
  - Source: [src/seam_tracking/README.md](https://github.com/qubo188612/mysunny/blob/checktest3.0/src/seam_tracking/README.md), [laser_line_center/package.xml](https://github.com/qubo188612/mysunny/blob/checktest3.0/src/laser_line_center/package.xml), [zhuoqiw/sunny](https://github.com/zhuoqiw/sunny)
- **wrongstory/Welding_Robot_Ros2_ws**: a ROS 2 `seam_tracking` package doing Hailo-8 seam segmentation and centerline extraction (commits July 2026) — [commits](https://github.com/wrongstory/Welding_Robot_Ros2_ws/commits/dev)
- **abhinand4as/weld_seam_ros2**: a lap-joint seam detector, June 2026 — [repo](https://github.com/abhinand4as/weld_seam_ros2)
- MoveIt Servo, the generic ROS 2 online-correction entry point: it accepts `JointJog`, `TwistStamped` and `PoseStamped` commands, outputs `JointTrajectory` or `Float64MultiArray`, and has optional collision checking and singularity slow-down — [MoveIt Servo tutorial](https://moveit.picknik.ai/main/doc/examples/realtime_servo/realtime_servo_tutorial.html)

#### E. Laser-line profile sensor drivers
- **sam-xl/scancontrol** (Apache-2.0): "ROS 2 device driver for the scanCONTROL series of laser line scanners of Micro Epsilon"; publishes point clouds; tested on Jazzy/Ubuntu 24.04 and Humble/22.04. It depends on the vendor scanCONTROL Linux C++ SDK and Aravis — [README](https://github.com/sam-xl/scancontrol)
- **IGMR-RWTH/scancontrol_lls** (LGPL-3.0): ROS 2 lifecycle-node driver for Micro-Epsilon laser line scanners. `get_sdk.sh` downloads and patches the vendor SDK — [README](https://github.com/IGMR-RWTH/scancontrol_lls)
- **iirob/microepsilon_scancontrol** (LGPL-3.0, ROS 1): last commit 2018-05 — [repo](https://github.com/iirob/microepsilon_scancontrol)
- **Keyence**:
  - ros-industrial-attic/keyence_experimental (BSD-3, LJ-V series), last commit 2019-10, now in the "attic" org — [repo](https://github.com/ros-industrial-attic/keyence_experimental)
  - robotsorcerer/keyence (LJ-V7300, no license, 2016) — [repo](https://github.com/robotsorcerer/keyence)
  - no LJ-X ROS driver was found; rafaelbissoli1/keyence-ljx8000-mcp is an FTP push/pull bridge — [repo](https://github.com/rafaelbissoli1/keyence-ljx8000-mcp)
- **LMI Gocator**: only PARKBONG/Gocator-ROS1 (Noetic, 2330D, no license, 2025-06) — [repo](https://github.com/PARKBONG/Gocator-ROS1)
- **SICK Ranger3/Ruler3**: SICKAG/Ranger3PythonExamples (MIT, last push 2025-12-02) — [repo](https://github.com/SICKAG/Ranger3PythonExamples)
- **wenglor**: the official org publishes MIT "robot-vision" robot-side programs (ABB, FANUC, KUKA, UR, generic string API) for its uniVision machine-vision interface. These are generic vision-guidance integrations, not seam tracking — [robot-vision-generic-string](https://github.com/wenglor/robot-vision-generic-string), [org](https://github.com/wenglor)

#### F. Through-arc seam tracking (TAST, ArcTrac-like)
- GitHub repo and code searches for "arc sensing weld", "arc sensor weave", "through-arc tracking weave current" and "seam tracking EgmSensor" returned no implementations — [GitHub search](https://github.com/search?q=arc+sensing+weld&type=repositories)
- Commercial reference for the algorithm (Hirebotics Beacon):
  - lateral tracking compares the current at the left and right weave peaks (90°/270°);
  - vertical tracking compares the voltage at the weave center (0°/180°/360°) against a target;
  - corrections are made "in 0.2 mm steps per weave cycle";
  - the first 2 weave cycles are skipped;
  - $100/month per cobot.
  - Source: [Hirebotics help article](https://help.hirebotics.com/en/articles/11825849-through-arc-seam-tracking-tast-stop-guessing-gap-variations)
- FANUC sells Thru-Arc Seam Tracking as a software option — [FANUC product page](https://www.fanucamerica.com/products/software/thru-arc-seam-tracking)
- The only weave-geometry code found is the `deke-linear` Rust crate design doc on overlaying weave patterns. It is a motion library, not a tracker — [docs.rs](https://docs.rs/crate/deke-linear/2.1.0/source/docs/weaving.md)

#### G. Arc-length / arc-voltage control (AVC, THC analogs)
- No open-source TIG AVC was found. The searches returned commercial AVCs (Lincoln AVC-5) and plasma torch height controllers — [Lincoln AVC-5](https://mechanized.lincolnelectric.com/?p=7475), [web search results incl. ArdunioTHC](https://github.com/regeg/ArdunioTHC)
- **LinuxCNC plasmac / QtPlasmaC** (GPL v2 or later; authors Phillip A Carter and Gregory D Carl). The man page documents:
  - `arc-voltage-in/scale/offset`;
  - `lowpass-frequency`;
  - `height-per-volt` ("torch height change per volt");
  - `thc-delay` ("delay from cut feed rate reached to THC activate");
  - `thc-threshold` ("changes below this have no effect");
  - `pid-p/i/d-gain`;
  - `cornerlock-threshold` ("speeds below this disable THC");
  - `voidlock-slope` (V/s);
  - `use-auto-volts`/`target-samples` ("target voltage for thc, set by arc voltage at cut height").
  - Source: [plasmac(9) man page](https://manpages.debian.org/trixie/linuxcnc-uspace/plasmac.9.en.html)
- LinuxCNC docs describe "a very linear relationship between Torch height (Arc length) and arc voltage" — [LinuxCNC plasma primer](https://www.linuxcnc.org/docs/html/plasma/plasma-cnc-primer.html)
- Hobby Arduino THCs, all stale:
  - HaleDesign/TorchHeightController (GPL-3.0, 56★, last push 2021-03), "read plasma cutter voltage and send Up and Down signals" — [repo](https://github.com/HaleDesign/TorchHeightController)
  - ussserrr/torch-height-control (Apache-2.0, last push 2019-09) — [repo](https://github.com/ussserrr/torch-height-control)
  - kazafog/Plasma-Torch-Height-Controller-Standalone (no license, 2022) — [repo](https://github.com/kazafog/Plasma-Torch-Height-Controller-Standalone)

### Inferences
- The industry-standard architecture of a forerunning laser-line sensor has three parts:
  - a world-frame seam buffer tagged with the robot pose at image time;
  - consumption of that buffer when the torch reaches the measured position, plus a latency advance;
  - a fast external-guidance interface.
- Curious-Dolphin/final_st is the only open repo found that implements all three (EGM at 250 Hz, `x_adv` look-ahead, PID). Its sensor is coaxial (laser welding), so the look-ahead distance is small; a TIG laser-line sensor typically runs 20–50 mm ahead and makes the buffering more important. (Inference from code plus general practice.)
- Linking final_st to the RCIM 2024 paper rests on the README attribution to "Davide Boldrin" and the matching architecture (grayscale coaxial imaging, wobbling, two loops). The repo is a "partially rewritten" derivative and may not be the exact code behind the paper.
- vomolexandr's 1 mm stop-and-go correction over 9600-baud Modbus is "tracking" only in a weak sense. Its value for OpenWeld is the cheap, arc-proofed optical design (532 nm plus ND1000 on a Pi HQ camera), not its control loop.
- For TIG on OpenWeld, an AVC loop is structurally the same as plasma THC: sample the target voltage after arc stabilization, hold off for a delay, apply a deadband, lock during slowdowns and corners, and cap the slope. LinuxCNC plasmac's documented pin set is a ready-made checklist. TIG is constant-current, so voltage tracks arc length, as in plasma; that is the same physics that `wps.py`'s 1.6 V/mm model already encodes.
- Through-arc tracking in its MIG form (current at the weave edges under constant voltage) does not transfer directly to TIG, which is constant-current. A TIG through-arc analog would have to sample *voltage* at the weave extremes. No open code exists for either.

### Gaps
- The IDETC 2026 paper behind thillRobot/laser-tracking-weld-seams was not found online, so its accuracy claims, sensor hardware and whether tracking ran closed-loop on the cobot are unverified. The code alone is offline.
- Whether Chu et al. (TII 2026) ran physical laser welding on a real robot could not be confirmed. The IEEE page did not render; the abstract says "two experiments" with focal errors of 0.16 and 0.20 mm but does not state the robot or the hardware.
- No code was located for the 2024–2026 real-time tracking papers listed above (Chen 2026, Wang 2026, Nguyen 2024, Nilsen 2025, Koçak 2025). Not every paper's supplementary material was checked.
- The Boldrin full text (EGM details, camera model, the actual loop latency) was not accessible: ScienceDirect and IRIS returned 403.

---

## Q2. Evidence of physical welding with the tracker running

### Takeaway
Physical in-process evidence exists for four projects, ranked strongest first:
- the Boldrin et al. laser-welding seam tracker, behind Curious-Dolphin/final_st, with a peer-reviewed paper and quantitative errors;
- rpiRobotics WAAM, with IR feedback during deposition, IR time-lapse GIFs and an ARM-sponsored demonstration;
- thillRobot's laser-stripe recordings, captured during GMAW spray, pulse and short-arc welding but processed offline;
- vomolexandr, with videos of seam following on gapped plates and photos of the laser line under an arc.

CSSunYifeng's repo shows only simulation GIFs. ilaya2606 shows a GUI and digital twin, not welds.

### Cited Findings
- Boldrin et al. (RCIM 2024): tested on 2 mm AISI 301 sheets "at a maximum welding speed of 25 mm/s ... maximum positioning and yaw-orientation errors of respectively 0.325 mm and 4.5°"; "Continuous welds could be achieved with up to 1 mm gaps"; "acceptable weld quality ... up to 0.6 mm gap" — [SciSpace record](https://scispace.com/papers/seam-tracking-and-gap-bridging-during-robotic-laser-beam-39bg065r8t?utm_source=claude&utm_medium=tool)
- Curious-Dolphin/final_st's code saves per-frame debug images (`seam`, `orig`, `doug`, `dist`, `line`, `spot`) and PID logs (`log_pid_y`, `log_pid_tz`) during runs. No data or video is in the repo — [grey_alg.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/grey_alg.cpp), [egm_sensor.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.cpp)
- thillRobot: 9 recordings dated 2026-02-26/27 (thousands of stripe frames) under `src/scans/`, each with `results.csv`. The code selects them by process ("_spray", "_pulse", "_shortarc") and uses the arc frame range `num_arc_frames = end_suffix_idx - start_suffix_idx` — [laser_tracking.cpp](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_tracking.cpp), [scans](https://github.com/thillRobot/laser-tracking-weld-seams/tree/main/src/scans)
- vomolexandr: release v1.0 (2026-10-08) has `seam-following.mp4` (32 MB), `seam-top-view.mp4` (35 MB) and `height-measurement.mp4` (36 MB) — [release](https://github.com/vomolexandr/Laser_Seam_Tracking/releases/latest)
- vomolexandr under arc: a test on a plate with three planes at different heights under the welding arc found that "all laser lines are recognized, no glare from the arc". An earlier rig used plywood to shield the arc and a Canon camera — [docs/principle.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/docs/principle.md)
- The README's verification table lists seam following on gapped plates on the AIR50 robot ("the robot corrects the X position during motion") — [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)
- rpiRobotics: the README shows IR time-lapse GIFs of ER4043 blade and bell builds and says the project was "demonstrated as ARM-TEC-22-01-C-07 ... at Rensselaer Polytechnic Institute" — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/readme.md)
- romi-lab: GIFs of sealing and feedback control, plus a YouTube/bilibili playlist (sealant, not welding) — [README.md](https://github.com/romi-lab/robotic-sealing/blob/main/README.md)
- CSSunYifeng: the Motion README shows PyBullet GIFs (`ts.gif`, `inter.gif`) of the "Right-angle Workpieces" and "Intersecting line workpiece" experiments — [Motion/README.md](https://github.com/CSSunYifeng/SeamTracking/blob/main/Motion/README.md)
- Mamamya (2019): a real ScanSonic TH6I and KUKA KR16/KRC4 setup is described, with no weld evidence in the repo — [README.md](https://github.com/Mamamya/LaserSeamTrackingSystem/blob/master/README.md)

### Inferences
- No open project shows TIG welding with online seam tracking. The closest is GMAW stripe data (thillRobot) and laser welding (Boldrin). TIG arc light is less spatter-heavy than GMAW, but tungsten glare and the short arc favor a narrow-band filter, as in vomolexandr's 532 nm plus ND1000 design.
- The CC-BY-4.0 CSSunYifeng dataset (24,918 files) and thillRobot's GPL-3.0 recordings are the only reusable in-process stripe-image datasets found. They are useful for offline regression tests of a stripe extractor before arc-on trials.

### Gaps
- No quantitative weld-quality data (cross-sections, tracking-error logs) was found in any repo. Evidence is either papers (Boldrin, Chu) or videos and photos (vomolexandr, rpiRobotics).
- It is not stated whether the thillRobot recordings were taken during closed-loop tracking or during a pre-programmed weld with the sensor in passive recording.

---

## Q3. Maintenance (latest substantive commits, 12-month activity, issue responses)

### Takeaway
Among in-process tracking implementations, only thillRobot (May 2026), CSSunYifeng (June–July 2026) and vomolexandr (October 2026) have commits in the last 12 months. All three are one-shot code drops of 2–5 commits with no issues or community. Curious-Dolphin, Mamamya, ZWC001, romi-lab and PFSeamTracking are stale (no substantive commits since 2023 or earlier).

The actively maintained pieces are infrastructure, not trackers:
- the Micro-Epsilon ROS 2 drivers sam-xl/scancontrol (v0.1.0, Oct 2026) and IGMR-RWTH/scancontrol_lls (Nov 2026);
- LinuxCNC (plasmac commits Sep–Oct 2026);
- ROS-I industrial_reconstruction and scan_n_plan (Dec/Nov 2026; pre-weld only).

### Cited Findings
| Repo | Commits (total) | Latest substantive commit | Last 12 mo. | Issues | Source |
|---|---|---|---|---|---|
| Curious-Dolphin/final_st | 6 | 2022-10-13 code; 2023-07-17 README | none (stale) | 0 | [commits](https://github.com/Curious-Dolphin/final_st/commits/main) |
| vomolexandr/Laser_Seam_Tracking | 2 | 2026-10-09 "Laser seam tracking: Raspberry Pi, OpenCV, Modbus RTU"; release v1.0 2026-10-08 | yes (single drop) | 0 | [commits](https://github.com/vomolexandr/Laser_Seam_Tracking/commits/main) |
| thillRobot/laser-tracking-weld-seams | 3 | 2026-05-21 "cleaning up, removing unused code" | yes (single drop) | 0 | [commits](https://github.com/thillRobot/laser-tracking-weld-seams/commits/main) |
| CSSunYifeng/SeamTracking | 5 | 2026-07-06 "Refactoring" (created 2025-08-20; init 2026-06-17) | yes (single drop) | 0 | [commits](https://github.com/CSSunYifeng/SeamTracking/commits/main) |
| ilaya2606/abb-welding-vision | 3 | 2026-10-31 "Complete ABB IRB1600ID vision-guided welding pipeline" | yes | 0 | [commits](https://github.com/ilaya2606/abb-welding-vision/commits/main) |
| rpiRobotics/Convergent_Manufacturing_WAAM | 456 | code 2024-11-25 "add analyzation scripts"; README 2026-08-07 | README only | 0 | [commits](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/commits/main) |
| romi-lab/robotic-sealing | n/a | 2021-02-18 | none (stale) | 0 | [commits](https://github.com/romi-lab/robotic-sealing/commits/main) |
| baggepinnen/PFSeamTracking.jl | 13 | `src/` last touched 2016-07-29; CI tweak 2017-01-27; TagBot 2020-02-09 | none (stale) | 0 | [commits](https://github.com/baggepinnen/PFSeamTracking.jl/commits/master) |
| Mamamya/LaserSeamTrackingSystem | 7 | 2019-05-23 | none (stale) | 0 | [commits](https://github.com/Mamamya/LaserSeamTrackingSystem/commits/master) |
| ZWC001/laser-vision-based-seam-track | 5 | 2019-07-31 | none (stale) | 0 | [commits](https://github.com/ZWC001/laser-vision-based-seam-track/commits/master) |
| SilentUniverse/Qt_OpenCV_Weld_Tracking | 11 | 2020-02-28 | none (stale) | 0 | [commits](https://github.com/SilentUniverse/Qt_OpenCV_Weld_Tracking/commits/master) |
| QihaoMa/DL-NBJL | 17 | 2023-04-05 | none (stale) | 1 open (2024-04, 1 comment) | [issues](https://github.com/QihaoMa/DL-NBJL/issues) |
| hackerschen/DSNet | 13 | 2024-09-01 | none (stale) | 2 open, unanswered (2025-06, 2025-07, "training code and dataset" request) | [issues](https://github.com/hackerschen/DSNet/issues) |
| thillRobot/seam_detection | 902 | 2024-10-09 (main) | none on main | 1 open | [commits](https://github.com/thillRobot/seam_detection/commits/main) |
| qubo188612/mysunny | 330 | 2023-11-02 (history 2022-08 to 2023-11, many commits titled "first commit") | none (stale) | 0 | [commits](https://github.com/qubo188612/mysunny/commits/checktest3.0) |
| sam-xl/scancontrol | n/a | 2026-10-06 tag 0.1.0; 8 commits since 2025-12-21 | yes | #57 (2026-11-09, 1 comment), #55 (3 comments), #54 closed | [issues](https://github.com/sam-xl/scancontrol/issues) |
| IGMR-RWTH/scancontrol_lls | n/a | 2026-11-09 "make scanner driver a lifecycle node"; 6 commits since 2025-12-21 | yes | n/a | [commits](https://github.com/IGMR-RWTH/scancontrol_lls/commits/main) |
| LinuxCNC/linuxcnc (plasmac.comp) | n/a | 2026-10-11 "plasmac: print 64-bit sint values arch-neutrally"; repo pushed 2026-12-14; 2,576★ | yes | n/a | [plasmac.comp history](https://github.com/LinuxCNC/linuxcnc/commits/master/src/hal/components/plasmac.comp) |
| ros-industrial/industrial_reconstruction (pre-weld) | n/a | 2026-12-17 | yes | n/a | [repo](https://github.com/ros-industrial/industrial_reconstruction) |
| ros-industrial-consortium/scan_n_plan_workshop (pre-weld) | n/a | 2026-11-18; tag 8.0.0 2026-03-27 | yes | n/a | [repo](https://github.com/ros-industrial-consortium/scan_n_plan_workshop) |
| ros-industrial-attic/keyence_experimental | n/a | 2019-10-16 | none (attic) | n/a | [repo](https://github.com/ros-industrial-attic/keyence_experimental) |

- Note: GitHub "updatedAt" in search results reflects stars and metadata, not code. For example, PatilVrush shows "2026-11-15" but its last push was 2019-11-28 — [repo](https://github.com/PatilVrush/3D_Weld_Seam_Detection_and_Tracking_using_PCL_ROS_ANN)

### Inferences
- None of the open tracking codebases has a maintainer community. Any choice is a fork-and-own decision; OpenWeld would be the de-facto maintainer.
- Because the tracker repos are unmaintained, OpenWeld should depend on maintained infrastructure (LinuxCNC-style THC logic as a reference, sam-xl/scancontrol if a commercial sensor is ever used, OpenCV) and write its own thin tracking layer.

### Gaps
- Issue-response behaviour could not be assessed for most tracker repos because they have zero issues.

---

## Q4. Licenses (reusability)

### Takeaway
Most of the in-process tracking code is unlicensed, which legally means all rights reserved and not reusable:
- Curious-Dolphin/final_st, vomolexandr, rpiRobotics WAAM, romi-lab, Mamamya, ZWC001, SilentUniverse, doctor-TZ, mysunny/sunny, DSNet and the CSSunYifeng `Motion/` code.

The reusable (OSI-licensed) pieces are:
- thillRobot/laser-tracking-weld-seams (GPL-3.0);
- the CSSunYifeng `Detector/` (MIT) and its dataset (CC-BY-4.0);
- PFSeamTracking.jl (MIT);
- QihaoMa/DL-NBJL (Apache-2.0);
- ilaya2606 (MIT, pre-weld);
- thillRobot/seam_detection (GPL-3.0, pre-weld);
- sam-xl/scancontrol (Apache-2.0) and IGMR-RWTH/scancontrol_lls (LGPL-3.0);
- LinuxCNC plasmac (GPL-2.0+);
- HaleDesign THC (GPL-3.0) and ussserrr THC (Apache-2.0).

### Cited Findings
- Unlicensed (no LICENSE file; the GitHub API reports `license: null`), checked 2026-12-21:
  - [Curious-Dolphin/final_st](https://github.com/Curious-Dolphin/final_st)
  - [vomolexandr/Laser_Seam_Tracking](https://github.com/vomolexandr/Laser_Seam_Tracking)
  - [rpiRobotics/Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM)
  - [romi-lab/robotic-sealing](https://github.com/romi-lab/robotic-sealing)
  - [Mamamya/LaserSeamTrackingSystem](https://github.com/Mamamya/LaserSeamTrackingSystem)
  - [ZWC001/laser-vision-based-seam-track](https://github.com/ZWC001/laser-vision-based-seam-track)
  - [SilentUniverse/Qt_OpenCV_Weld_Tracking](https://github.com/SilentUniverse/Qt_OpenCV_Weld_Tracking)
  - [doctor-TZ/Laser-Guided-Weld-Seam-Tracking](https://github.com/doctor-TZ/Laser-Guided-Weld-Seam-Tracking)
  - [hackerschen/DSNet](https://github.com/hackerschen/DSNet)
  - [Ermisgc/seam_tracker](https://github.com/Ermisgc/seam_tracker)
  - [hrashrafi/weld-vision](https://github.com/hrashrafi/weld-vision)
  - [DmitriyKras/seamTracker](https://github.com/DmitriyKras/seamTracker)
  - [PatilVrush/...](https://github.com/PatilVrush/3D_Weld_Seam_Detection_and_Tracking_using_PCL_ROS_ANN)
  - [indraneelpatil/...](https://github.com/indraneelpatil/3D-Weld-Seam-Tracking-using-PCL)
  - [Abdulkareem771/PAROL6_URDF](https://github.com/Abdulkareem771/PAROL6_URDF)
  - [PARKBONG/Gocator-ROS1](https://github.com/PARKBONG/Gocator-ROS1)
  - [robotsorcerer/keyence](https://github.com/robotsorcerer/keyence)
  - [kazafog THC](https://github.com/kazafog/Plasma-Torch-Height-Controller-Standalone)
- mysunny's packages declare `<license>TODO: License declaration</license>` and upstream zhuoqiw/sunny has no license — [package.xml](https://github.com/qubo188612/mysunny/blob/checktest3.0/src/laser_line_center/package.xml), [zhuoqiw/sunny](https://github.com/zhuoqiw/sunny)
- CSSunYifeng: there is no top-level LICENSE. `Detector/LICENSE` is "MIT License, Copyright (c) 2026 Zhaoqi Chu", so the `Motion/` simulation code is not covered — [Detector/LICENSE](https://github.com/CSSunYifeng/SeamTracking/blob/main/Detector/LICENSE)
- CSSunYifeng data: the dataset on HF is CC-BY-4.0; the model weights repo has no license field — [HF dataset](https://huggingface.co/api/datasets/xmuczq/SeamTracking), [HF model](https://huggingface.co/api/models/xmuczq/SeamTracking)
- thillRobot/laser-tracking-weld-seams: "GNU GENERAL PUBLIC LICENSE Version 3" — [LICENSE](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/LICENSE)
- thillRobot/seam_detection: GPL-3.0 — [repo](https://github.com/thillRobot/seam_detection)
- PFSeamTracking.jl: "licensed under the MIT 'Expat' License, Copyright (c) 2016: Fredrik Bagge Carlson" — [LICENSE.md](https://github.com/baggepinnen/PFSeamTracking.jl/blob/master/LICENSE.md)
- QihaoMa/DL-NBJL: Apache License 2.0 — [LICENSE](https://github.com/QihaoMa/DL-NBJL/blob/main/LICENSE)
- ilaya2606/abb-welding-vision: "MIT License, Copyright (c) 2026 ABB Robotic Welding Vision Contributors" — [LICENSE](https://github.com/ilaya2606/abb-welding-vision/blob/main/LICENSE)
- Infrastructure licenses:
  - sam-xl/scancontrol: Apache-2.0 — [repo](https://github.com/sam-xl/scancontrol)
  - IGMR-RWTH/scancontrol_lls: LGPL-3.0 — [repo](https://github.com/IGMR-RWTH/scancontrol_lls)
  - Both need the proprietary Micro-Epsilon SDK, downloaded separately.
  - LinuxCNC: GPL-2.0, with plasmac "GPLv2 or greater" — [man page](https://manpages.debian.org/trixie/linuxcnc-uspace/plasmac.9.en.html)
  - HaleDesign/TorchHeightController: GPL-3.0 — [repo](https://github.com/HaleDesign/TorchHeightController)
  - ussserrr/torch-height-control: Apache-2.0 — [repo](https://github.com/ussserrr/torch-height-control)
  - SICKAG/Ranger3PythonExamples: MIT — [repo](https://github.com/SICKAG/Ranger3PythonExamples)
  - wenglor robot-vision repos: MIT — [org](https://github.com/wenglor)

### Inferences
- GPL-3.0 code such as thillRobot's would make any OpenWeld component that links it GPL-3.0. That is fine if OpenWeld is itself GPL-compatible; check the project's [LICENSES.md](../../LICENSES.md) policy before copying code.
- The most valuable designs (Boldrin/Curious-Dolphin EGM look-ahead and vomolexandr's arc-proof optics) can only be used as published ideas, from the paper and the READMEs. Reimplement them clean-room; do not copy them.

### Gaps
- Unlicensed authors were not contacted, so it is unknown whether any would relicense on request.

---

## Q5. Sensor hardware: cost, availability, fit on a 0.5–1 kg desktop arm

### Takeaway
Commercial laser-line profilers with open drivers are heavy relative to the PAROL6 payload. A Micro-Epsilon scanCONTROL 30x0 weighs 415 g without its cable, with list prices not published, before the TIG torch is added. The open DIY approach (Raspberry Pi HQ camera or another small camera, a green line laser, a 532 nm band-pass and ND filter) is the realistic fit, with the compute kept off the arm. A coaxial grayscale camera like Boldrin's needs a laser-welding head and does not apply to TIG. Through-arc and AVC need no extra sensor: OpenWeld already has the isolated voltage and Hall current transducers.

### Cited Findings
- Micro-Epsilon scanCONTROL LLT30x0:
  - 2,048 points/profile, profile frequency "up to 10,000 Hz";
  - the -25 model measures 15 mm in z (77.5–92.5 mm standoff) and about 25 mm in x at mid range;
  - laser class 2M at 658 nm or 405 nm;
  - weight 415 g without cable.
  - Source: [scanCONTROL 30x0 datasheet](https://www.micro-epsilon.com/fileadmin/download/excerpts/dax--scanCONTROL-30x0--en.pdf)
  - Micro-Epsilon pages do not list prices (search summary) — [scanCONTROL 30x0 page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/scancontrol-30x0/?sLang=en)
- vomolexandr's DIY bill of materials:
  - Raspberry Pi 4 Model B 4 GB with an active-cooling case, 5.1 V 3 A supply;
  - Raspberry Pi HQ Camera (IMX477) with a 16 mm lens;
  - 1.25" 532 nm narrow-band and ND1000 filters on a CS-to-1.25" adapter;
  - a green line laser and an auxiliary laser;
  - an RS485 CAN board.
  - The camera, laser and Pi are all on the robot head.
  - Source: [README.md](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)
- Raspberry Pi HQ Camera: Sony IMX477R, 12.3 MP, video modes of 1080p50 and 720p120, C/CS or M12 mount; the price is not shown on the product page — [Raspberry Pi product page](https://www.raspberrypi.com/products/raspberry-pi-high-quality-camera/)
- Curious-Dolphin/Boldrin uses a XIMEA industrial camera at 100 fps through a coaxial laser-welding head with external illumination — [ximea_camera.h](https://github.com/Curious-Dolphin/final_st/blob/main/ximea_camera.h), [SciSpace record](https://scispace.com/papers/seam-tracking-and-gap-bridging-during-robotic-laser-beam-39bg065r8t?utm_source=claude&utm_medium=tool)
- Pre-weld systems use RGB-D cameras: a RealSense D455 in ilaya2606 and a RealSense in Ermisgc. vomolexandr tested a RealSense D405 (848×480, 30 fps) and found the gap shows as a "band without data", then continued with laser triangulation — [ilaya2606 README](https://github.com/ilaya2606/abb-welding-vision/blob/main/README.md), [vomolexandr README](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/main/README.md)
- The rpiRobotics WAAM stack uses a FLIR A320 thermal camera and an MTI 2D laser scanner (industrial-grade) — [readme.md](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM/blob/main/readme.md)
- OpenWeld already has an isolated arc-voltage transducer (0–100 V to 0–5 V, 0.027 V/LSB) and a Hall current transducer, which are the sensing needed for AVC or through-arc — [docs/learn/07-sensing.md](../../docs/learn/07-sensing.md)

### Inferences
- With a 0.5–1 kg payload, the TIG torch plus a 415 g profiler leaves little or no margin. A DIY sensor head (board camera of tens of grams plus a laser diode module plus a filter) on a printed bracket is feasible if the compute (Pi or PC) sits off-arm on a USB/CSI extension. I found no weight figures for these parts; they are estimates.
- A tilted-camera laser-line head adds a forerun (lead) distance ahead of the tungsten. On a desktop arm with short reach, the forerun also limits how close to part edges and corners tracking works, which argues for a small triangulation angle and a short lead (around 20–30 mm). This is an inference; no source was found specific to PAROL6.
- Spending order: AVC first (zero hardware cost, sensors already present), then a DIY laser-line sensor (low cost), then a commercial profiler only if the payload allows.

### Gaps
- Prices for scanCONTROL, Keyence LJ-X, Gocator, SICK Ruler and the Pi HQ camera were not found on the official pages fetched.
- No weight data was found for compact low-cost commercial weld-seam sensors (for example Chinese laser seam trackers sold for cobots).

---

## Q6. Most credible reusable open tracking component, and what an implementer still has to build

### Takeaway
No open repository can be dropped in as OpenWeld's online tracker.
- **Most credible as a design reference:** Curious-Dolphin/final_st. It is the only open code with a proven closed loop: a world-frame seam buffer with latency look-ahead, PID on lateral offset and yaw, ABB EGM at 250 Hz, and a peer-reviewed physical laser-welding validation. It is unlicensed and stale, so use it as a reference, not a dependency.
- **Most reusable code (licensed and recent):** thillRobot/laser-tracking-weld-seams (GPL-3.0, 2026). Its stripe extraction (column centroid, Hough, intersection) and its arc-noise handling (noise-weighted frame stacking, a Kalman filter on the seam point and slopes, masks around the previous seam) were exercised on real GMAW arc recordings. It has no camera driver and no robot interface.
- **AVC reference:** LinuxCNC plasmac (GPL-2.0+, maintained) is the most mature open arc-voltage height-control logic to port to TIG.
- **Best DIY optics reference:** vomolexandr (532 nm band-pass plus ND1000 on a Pi HQ camera, proven under an arc).

### Cited Findings
- final_st loop elements: EGM at 250 Hz on port 6510, `m_delay_egm_ms{30}` look-ahead interpolation, PID gains and saturations, wobble from gap width — [egm_sensor.h](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.h), [egm_sensor.cpp](https://github.com/Curious-Dolphin/final_st/blob/main/egm_sensor.cpp). Physical results: 0.325 mm maximum positioning error at 25 mm/s — [SciSpace record](https://scispace.com/papers/seam-tracking-and-gap-bridging-during-robotic-laser-beam-39bg065r8t?utm_source=claude&utm_medium=tool)
- thillRobot extraction and filtering: `laserExtraction::extractLaserStripeCentroid`, `find_lines`, `find_seam`, `cv::KalmanFilter KF(6, 2, 0)`, `sum_stdm`, `draw_mask`; GPL-3.0 — [laser_extraction.h](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_extraction.h), [laser_tracking.cpp](https://github.com/thillRobot/laser-tracking-weld-seams/blob/main/src/laser_tracking.cpp)
- plasmac THC parameter set (threshold, delay, PID, corner lock, void lock, auto target voltage) — [plasmac(9)](https://manpages.debian.org/trixie/linuxcnc-uspace/plasmac.9.en.html)
- A ROS 2 sensor-pipeline decomposition exists as an example (camera, sub-pixel line center, homography reconstruction, seam extraction, Modbus out), but it is unlicensed — [mysunny src](https://github.com/qubo188612/mysunny/tree/checktest3.0/src)
- The ROS 2 online-correction interface MoveIt Servo accepts `TwistStamped`/`PoseStamped` streams — [MoveIt Servo tutorial](https://moveit.picknik.ai/main/doc/examples/realtime_servo/realtime_servo_tutorial.html)
- The "sampling rate mismatch between vision sensors and robot controllers" is a recognized problem; one published remedy is an adaptive Kalman filter plus multi-rate B-spline reconstruction (no code found) — [Wang et al. 2026](https://scispace.com/papers/adaptive-kalman-filter-based-trajectory-prediction-guided-eqvjxrnisfwm?utm_source=claude&utm_medium=tool)
- The CC-BY-4.0 stripe dataset (24,918 files) and the thillRobot GPL-3.0 recordings can serve as offline test sets — [HF dataset](https://huggingface.co/api/datasets/xmuczq/SeamTracking), [thillRobot scans](https://github.com/thillRobot/laser-tracking-weld-seams/tree/main/src/scans)
- OpenWeld's current sequencer corrects only from touch sensing at the seam ends and logs voltage without controlling on it — [docs/learn/07-sensing.md](../../docs/learn/07-sensing.md)

### Inferences
These are an implementation checklist for OpenWeld, derived from the gaps in every candidate.
1. **Sensor head and driver.** Build a camera, laser and filter head (vomolexandr optics), a fixed-exposure capture driver with hardware timestamps, and a laser-plane calibration (homography or plane fit, as in mysunny `line_center_reconstruction`). Add a hand-eye calibration from camera to flange. No open repo offers a reusable, licensed calibration tool for this specific case. The repos found either hard-code homographies (CSSunYifeng `homo*.homo`) or use pixel scales (vomolexandr 15 px/mm).
2. **Profile feature extraction under the arc.** Port or reimplement thillRobot's centroid, Hough-intersection and Kalman stack (GPL-3.0), or write a clean-room equivalent. Add joint-type models (butt, fillet, lap) and validity gating, then regression-test on the CC-BY dataset and the thillRobot recordings.
3. **Time and space bookkeeping, the core missing piece for PAROL6.** Tag each profile with the robot pose at exposure time and store seam points in a world-frame buffer indexed by path arc-length. Consume each point when the tungsten reaches it, with a latency advance (final_st's `x_adv`). On PAROL6 the "robot pose" is the commanded open-loop pose, so lost steps are invisible to the tracker.
4. **Correction law and limits.** Apply a lateral and height correction (PI, with deadband and saturation as in final_st: 2 mm and 1°), rate limits, and fault states when tracking is lost. These must integrate with the sequencer's fault model.
5. **Robot streaming interface.** The tracker needs a 50–250 Hz path-offset channel into the PAROL6 controller. The open designs assume EGM (ABB), `speedl` (UR), MotoPlus streaming (Yaskawa) or MoveIt Servo. Whether PAROL6's firmware/API can accept smooth online offsets is the critical dependency (see the robot-driver research).
6. **AVC loop.** Port the plasmac logic to TIG: sample the target voltage after upslope, apply a THC delay, a deadband, and a lock during slowdowns and corners, then convert volts to height (about 1.6 V/mm from `wps.py`). This needs a filtered voltage stream from the firmware at tens of Hz and a Z-offset channel. It is the cheapest online correction OpenWeld can add.
7. **Through-arc (optional).** No open code exists. For TIG, implement voltage sampling synchronized to the weave phase (the Hirebotics description gives a template: sample at the weave extremes, 0.2 mm steps per cycle). This depends on weave support in the motion layer.

### Gaps
- Whether any unlicensed author would relicense (Curious-Dolphin, vomolexandr, rpiRobotics) is untested.
- Not verified: the achievable streaming rate and latency of PAROL6 path offsets, which is the robot-driver researcher's scope. It decides whether forerun tracking at TIG speeds (around 1–5 mm/s) is practical. At those slow speeds even a 10 Hz loop may suffice; that is a plausible inference that has not been tested.
