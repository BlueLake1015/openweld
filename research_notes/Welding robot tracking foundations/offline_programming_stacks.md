# Open-source offline programming (OLP) and CAD/scan-to-path stacks for an arc-welding robot (state as of 2026-12-21)

Method note: repository facts come from `gh api` queries run on 2026-12-21 (commit counts are commits on the default branch since 2025-12-21; PR and issue counts come from the GitHub search API) and from reading shallow clones under `/tmp/owresearch/<repo>/src`. Nothing was built or executed. "12mo" means 2025-12-21 to 2026-12-21. Where only a search-engine summary was available because the page could not be fetched, the note says so.

## Q1. What does each candidate actually do for welding (seam extraction, torch orientation, weaving, approach/depart, collision checking, external axes/positioners)?

### Takeaway
No maintained open-source stack does CAD-to-weld-program end to end. The strongest open pieces each cover one layer. Tesseract + Descartes/TrajOpt (SwRI/ROS-I) does collision- and redundancy-aware Cartesian process planning, including a free tool-Z spin, positioner kinematics and constant-TCP-speed timing. Noether generates mesh tool paths with lead-in/out and approach/depart modifiers, but its only edge planner follows mesh boundary edges; it has no fillet-seam or weaving logic. MoveIt 2 Pilz gives LIN/CIRC/PTP and, since late 2025, POLYLINE with blending. COMPAS FAB has a `PointAxisWaypoints` target with free spin about the torch axis. visose/Robots is the only active open project with multi-brand post-processors. CAD seam extraction exists only in small single-author repos (hold_and_weld, Apache-2.0; WeldForge, proprietary).

### Cited Findings

**Tesseract / tesseract_planning / descartes_light / trajopt (SwRI, ROS-Industrial)**
- tesseract_planning ships five motion-planner families: `descartes`, `ompl`, `simple`, `trajopt` and `trajopt_ifopt` — [motion_planners/](https://github.com/tesseract-robotics/tesseract_planning/tree/master/motion_planners)
- Tool-axis redundancy is built in. `descartes_utils.h` provides `sampleToolAxis`, `sampleToolXAxis` and `sampleToolZAxis(tool_pose, resolution, minimum, maximum)`, which generate candidate poses rotated about the tool axis for the Descartes ladder-graph search — [descartes_utils.h](https://github.com/tesseract-robotics/tesseract_planning/blob/master/motion_planners/descartes/include/tesseract/motion_planners/descartes/descartes_utils.h)
- descartes_light describes itself as "a simple ladder graph building library. The core algorithm only requires vertex samplers and edge evaluators", with `core` and `bgl` (Boost Graph) solvers — [descartes_light README](https://github.com/swri-robotics/descartes_light)
- Process pipelines in the task composer include `DescartesFPipeline`, `TrajOptPipeline`, `CartesianPipeline`, `FreespacePipeline`, and `RasterFtPipeline`/`RasterCtPipeline` and their "Only"/"Global" variants. Raster = process segments plus transitions — [task_composer_plugins.yaml](https://github.com/tesseract-robotics/tesseract_planning/blob/master/task_composer/config/task_composer_plugins.yaml)
- Planning task nodes include `ConstantTCPSpeedParameterizationTask` (KDL-based constant TCP speed, the time law a weld bead needs), `DiscreteContactCheckTask` and `ContinuousContactCheckTask`, `KinematicLimitsCheckTask`, `FixStateCollisionTask`, `UpsampleTrajectoryTask` and `RuckigTrajectorySmoothingTask` — [planning/nodes](https://github.com/tesseract-robotics/tesseract_planning/tree/master/task_composer/planning/include/tesseract/task_composer/planning/nodes)
- Time parameterization options: `isp` (iterative spline), `kdl` (constant TCP speed), `ruckig`, `totg` (time-optimal) — [time_parameterization/](https://github.com/tesseract-robotics/tesseract_planning/tree/master/time_parameterization)
- Kinematics plugins: `opw` (analytic, for ortho-parallel spherical-wrist industrial arms), `ur`, `kdl`, `ikfast`. Core also has REP ("Robot With External Positioner") and ROP ("Robot on Positioner") inverse kinematics, i.e. positioner/track support — [kinematics/](https://github.com/tesseract-robotics/tesseract/tree/master/kinematics), [rep_inv_kin.h](https://github.com/tesseract-robotics/tesseract/blob/master/kinematics/core/include/tesseract/kinematics/rep_inv_kin.h), [rop_inv_kin.h](https://github.com/tesseract-robotics/tesseract/blob/master/kinematics/core/include/tesseract/kinematics/rop_inv_kin.h)
- The README claims process planning "for a wide variaty of process found industrial automation like painting, griding, welding, pick and place and more". A grep of the source found no weld-specific code (no weaving, no arc start/end, no weld-process data) — [tesseract_planning README](https://github.com/tesseract-robotics/tesseract_planning/blob/master/README.md)
- The Scan-N-Plan reference app shows how to free the tool-Z spin in TrajOpt with `createTrajOptToolZFreePlanProfile(cart_tolerance, cart_coeff)` — [planner_profiles.hpp](https://github.com/ros-industrial-consortium/scan_n_plan_workshop/blob/master/snp_motion_planning/src/planner_profiles.hpp)
- Python access: `tesseract_python` provides SWIG wrappers for "scene loading and management (URDF,SRDF, meshes), collision checking (Bullet, FCL), kinematics (KDL, OPW, UR), planning (OMPL, Descartes, TrajOpt), and visualization". The project calls them "low level wrappers" whose object lifetimes can cause memory errors — [tesseract_python README](https://github.com/tesseract-robotics/tesseract_python)

**Noether (ROS-I tool-path planner)**
- Noether's goal is "tool path planning on arbitrary mesh surfaces". Planners: raster (`plane_slicer_raster_planner`, `plane_slicer_legacy_raster_planner`, cross-hatch) and a single edge planner, `BoundaryEdgePlanner`, which "creates paths around the boundary edges of a mesh (exterior and interior)" — [noether README](https://github.com/ros-industrial/noether), [boundary_edge_planner.h](https://github.com/ros-industrial/noether/blob/master/noether_tpp/include/noether_tpp/tool_path_planners/edge/boundary_edge_planner.h)
- Tool-path modifiers relevant to welding: `linear_approach_modifier`, `linear_departure_modifier`, `circular_lead_in/out_modifier`, `direction_of_travel_orientation_modifier`, `fixed_orientation_modifier`, `uniform_orientation_modifier`, `moving_average_orientation_smoothing_modifier`, `offset_modifier`, `uniform_spacing_modifier`, `spline_extrapolation_modifier`, `standard_edge_paths_organization_modifier`. The `tool_drag_orientation` modifiers are documented as being for a grinding tool — [tool_path_modifiers/](https://github.com/ros-industrial/noether/tree/master/noether_tpp/include/noether_tpp/tool_path_modifiers)
- Mesh modifiers include RANSAC plane/cylinder/primitive fitting, Euclidean clustering, normal estimation, hole filling and polygon subset extraction — [mesh_modifiers/](https://github.com/ros-industrial/noether/tree/master/noether_tpp/include/noether_tpp/mesh_modifiers)
- A grep of the source and docs for "weld", "seam" and "fillet" returned nothing — [noether repo](https://github.com/ros-industrial/noether)

**Scan-N-Plan workshop + industrial_reconstruction (scan-to-path reference app)**
- SNP is "a ROS2-based software framework for performing perception-based surface processing applications". It is built on industrial_calibration, industrial_reconstruction, Noether, Tesseract/TrajOpt/OMPL/Descartes and BehaviorTree.CPP. Its stated domains are "painting, sanding, grinding" — [SNP README](https://github.com/ros-industrial-consortium/scan_n_plan_workshop), [page_about.dox](https://github.com/ros-industrial-consortium/scan_n_plan_workshop/blob/master/docs/page_about.dox)
- industrial_reconstruction builds meshes from an RGB-D feed at known camera poses and "makes heavy use of the python library Open3D" (TSDF parameters) — [industrial_reconstruction](https://github.com/ros-industrial/industrial_reconstruction)
- Godel, the earlier ROS-I scan-n-plan project, was a "Robotic Blending" FTP (2014–2017) and is now in `ros-industrial-attic`. It was blending, not welding — [godel](https://github.com/ros-industrial-attic/godel)

**MoveIt 2 (Pilz industrial motion planner, Cartesian interpolation)**
- The Pilz planner provides PTP, LIN and CIRC planning contexts, sequence blending (`blend_radius` in `trajectory_blend_request.hpp`, `command_list_manager.hpp`), joint-limit aggregation and a trapezoidal velocity profile (`velocity_profile_atrap.hpp`) — [pilz_industrial_motion_planner](https://github.com/moveit/moveit2/tree/main/moveit_planners/pilz_industrial_motion_planner/include/pilz_industrial_motion_planner)
- PR #3610, "Feature: New POLYLINE command in Pilz planner for space trajectory generation", merged 2025-12-04. It uses `KDL::Path_RoundedComposite` through `path_polyline_generator.hpp`. The feature is in tags 2.15.0 (2026-08-12) and 2.15.3 (2026-11-18) but not in `kilted-2.14.3` — [PR #3610](https://github.com/moveit/moveit2/pull/3610), [path_polyline_generator.hpp](https://github.com/moveit/moveit2/blob/main/moveit_planners/pilz_industrial_motion_planner/include/pilz_industrial_motion_planner/path_polyline_generator.hpp)
- Core MoveIt Cartesian paths go through `CartesianInterpolator::computeCartesianPath` with a `JumpThreshold`. This is fixed-orientation interpolation; neither it nor Pilz samples the tool-axis spin — [cartesian_interpolator.hpp](https://github.com/moveit/moveit2/blob/main/moveit_core/robot_state/include/moveit/robot_state/cartesian_interpolator.hpp)
- hold_and_weld's roadmap notes that curved seams must be "divided into short line pieces Pilz can run" and welded "as one blended Pilz sequence", because "separate Pilz motions would stop the torch between pieces" — [hold_and_weld ROADMAP.md](https://github.com/silanus23/hold_and_weld/blob/main/ROADMAP.md)

**COMPAS FAB (ETH Zurich, Gramazio Kohler Research)**
- Target types: `FrameTarget`, `PointAxisTarget`, `ConfigurationTarget`, `ConstraintSetTarget`, `FrameWaypoints` and `PointAxisWaypoints`. `PointAxisTarget` "allows one degree of rotational freedom, enabling the end-effector to rotate around the target axis". The `Waypoints` docstring says they "are useful for tasks like painting, welding, or 3D printing" — [targets.py](https://github.com/compas-dev/compas_fab/blob/main/src/compas_fab/robots/targets.py)
- `PointAxisWaypoints` Cartesian planning works only in the PyBullet backend, which rejects an IK solution that jumps and "tr[ies] a different tool orientation" around the axis. The MoveIt backend raises `NotImplementedError("PointAxisWaypoints are not supported by MoveIt backend")`, and so does the analytical backend — [pybullet_plan_cartesian_motion.py](https://github.com/compas-dev/compas_fab/blob/main/src/compas_fab/backends/pybullet/backend_features/pybullet_plan_cartesian_motion.py), [move_it_plan_cartesian_motion.py](https://github.com/compas-dev/compas_fab/blob/main/src/compas_fab/backends/ros/backend_features/move_it_plan_cartesian_motion.py), [analytical_plan_cartesian_motion.py](https://github.com/compas-dev/compas_fab/blob/main/src/compas_fab/backends/kinematics/backend_features/analytical_plan_cartesian_motion.py)
- Backends: PyBullet, ROS (MoveIt via roslibpy; the docs call ROS 2 Jazzy + MoveIt 2 "the current ROS-based planning back-end"), and analytical kinematics (`spherical_wrist`, `offset_wrist` solvers) — [docs/backends/ros2.md](https://github.com/compas-dev/compas_fab/blob/main/docs/backends/ros2.md), [kinematics/solvers](https://github.com/compas-dev/compas_fab/tree/main/src/compas_fab/backends/kinematics/solvers)
- No weld-specific code was found beyond the docstring mention — [compas_fab repo](https://github.com/compas-dev/compas_fab)

**visose/Robots (Grasshopper plug-in and .NET library)**
- Manufacturers enum: `ABB, KUKA, UR, Staubli, FrankaEmika, Doosan, Fanuc, Igus, Jaka`. Post-processors: `Rapid.cs` (ABB), `Krl.cs` (KUKA), `UrScript.cs` (UR `.script`/`.urp`), `FanucPostProcessor.cs` (writes `.LS`), `Val3.cs` (Stäubli), `Drl.cs` (Doosan), `Frankx.cs`/`Franky.cs`, `Jks.cs` (Jaka), `IgusPostProcessor.cs` — [Manufacturer.cs](https://github.com/visose/Robots/blob/master/src/Robots/Manufacturers/Manufacturer.cs), [Manufacturers/](https://github.com/visose/Robots/tree/master/src/Robots/Manufacturers)
- External axes: `Mechanisms/Positioner.cs` and `Track.cs`, plus `PositionerKinematics.cs`, `TrackKinematics.cs` and `FixedRedundancyKinematics.cs` — [Mechanisms/](https://github.com/visose/Robots/tree/master/src/Robots/Mechanisms), [Kinematics/](https://github.com/visose/Robots/tree/master/src/Robots/Kinematics)
- Collision checking exists only in the Rhino build. The rhino3dm build throws "Collisions are not available when Robots is built against rhino3dm." — [Program/Collision.cs](https://github.com/visose/Robots/blob/master/src/Robots/Program/Collision.cs)
- Commands are generic I/O (`SetDO`, `SetAO`, `PulseDO`, `WaitDI`, `SpeedProportionalAO`, `Custom`). There is no weld or weave command; arc start/end must be injected as `Custom` controller code (inference from file list) — [Commands/](https://github.com/visose/Robots/tree/master/src/Robots/Commands)

**RobotComponents (Grasshopper, ABB only)**
- "A plugin for intuitive robot programming for ABB robots inside Rhinoceros Grasshopper". It creates toolpaths, simulates and generates RAPID. Controller utilities need ABB PC SDK 2025.3 and are Windows-only — [RobotComponents README](https://github.com/RobotComponents/RobotComponents)

**RoboDK (commercial OLP with an MIT API)**
- RoboDK ships "over 100 post processors by default to support generating robot programs for over 50 robot manufacturers". These include "ABB RAPID IRC5", "KUKA KRC4", "Fanuc R30iA Arc: for Fanuc Arc welding", "Motoman/Yaskawa … Inform II and Inform III (JBI)", Universal Robots (URP/MoveP variants) and G-code styles (GCode NCP, A3200, BnR) — [Available Post Processors](https://www.robodk.com/doc/en/Post-Processors-Available-Post-Processors.html)
- "each post processor is defined by a Python script" in `C:/RoboDK/Posts/`, and users can create or modify them (some ship compiled) — [Post Processors](https://robodk.com/doc/en/Post-Processors.html)
- A RoboDK forum thread says welding support on other controllers may need post-processor modification (search-engine summary; page not fetched) — [forum thread](https://robodk.com/forum/Thread-Welding-functions-automatic)

**FreeCAD Robot Workbench**
- `Edge2TracObject` "generates a trajectory from selected edges", and export is KUKA KRL only ("compact KRL subroutine" / "full KRL subroutine", in `KukaExporter.py`). Kinematics use KDL DH frames (`Robot6Axis.cpp`) — [Robot Workbench (wiki mirror)](https://reqrefusion.github.io/FreeCAD-Documentation-html/wiki/Robot_Workbench.html), [src/Mod/Robot](https://github.com/FreeCAD/FreeCAD/tree/main/src/Mod/Robot)

**Weld-specific CAD/scan seam extraction repos**
- **silanus23/hold_and_weld** (ROS 2 Jazzy, MoveIt 2): `hold_and_weld_planning` is "a weld path creator for 6 DOF robots. Built on OCCT, manifold3d, trimesh and scipy". It has an OCCT seam extractor (`occt/seam_extractor_occt.py`, exact intersection edges), a mesh contact-boundary extractor, line/arc/PTP segment types and JSON output. Parameters include `work_angle_deg`, `travel_angle_deg` and `gap`. It is self-described "Currently at PoC stage" — [README](https://github.com/silanus23/hold_and_weld), [planning README](https://github.com/silanus23/hold_and_weld/blob/main/hold_and_weld_planning/README.md), [PARAMS.md](https://github.com/silanus23/hold_and_weld/blob/main/hold_and_weld_planning/PARAMS.md)
- **AntonioMoccia/weldforge** covers the chain "CAD file ─▶ seams ─▶ procedures ─▶ placement ─▶ torch paths ─▶ report ─▶ robot program". It detects seams by shared topology and by body contact ("every edge belongs to exactly one body" in exported assemblies), handles weaving, and has posts for RAPID (`ArcLStart`/`ArcL`/`ArcLEnd` with `welddata`), KRL, URScript, Fanuc TP `.ls` (`Arc Start`/`Arc End`) and ROS 2. **However, `pyproject.toml` says `license = { text = "Proprietary" }`, the repo has no LICENSE file, and it has 3 commits from one author (2026-11-22 to 2026-11-23)** — [weldforge README](https://github.com/AntonioMoccia/weldforge), [pyproject.toml](https://github.com/AntonioMoccia/weldforge/blob/main/pyproject.toml)
- **Yunkai-Ma/PathGeneration** (MIT) is reference code for "From Model to Reality: A Robust Framework for Automatic Generation of Welding Paths" (IEEE TIE 71(12), 2024) and for "WeldNet" (Expert Systems with Applications 238:121700, 2024). WeldNet identifies weld types and key points; PointROINet extracts the workpiece ROI from point clouds — [PathGeneration](https://github.com/Yunkai-Ma/PathGeneration)
- **romi-lab/robotic-welding-demo** (no license) finds the groove in a point cloud (Open3D 0.9), computes the centreline trajectory and does multilayer V-groove planning. It was built on ROS Kinetic — [robotic-welding-demo](https://github.com/romi-lab/robotic-welding-demo)
- **Tanneguydv/pyolp_robotics** (GPL-3.0) is a pythonOCC-based OLP sketch tool: IK via a fork of IKPY, FCL/AIS collision, and edge-to-pose generation. It ships only UR10/UR10e and KUKA iiwa models and calls itself "mainly a pedagogic tool" — [pyolp_robotics](https://github.com/Tanneguydv/pyolp_robotics)

### Inferences
- For welding, the closest open equivalent of a commercial "CAD-to-path" module is: OCCT seam extraction (hold_and_weld-style) → torch-frame generation (work/travel angle, gap) → Noether-style modifiers (approach/depart, lead-in/out, spacing) → Tesseract Raster pipeline with a tool-Z-free Descartes/TrajOpt profile → `ConstantTCPSpeedParameterization`. Every block except the seam extractor is in maintained SwRI code. Weaving, stitch welding, multi-pass and weld-process data would all have to be written.
- Noether's `BoundaryEdgePlanner` follows open mesh boundaries. It cannot find fillet seams between two touching parts, because those are not boundary edges of either mesh (hold_and_weld's and WeldForge's READMEs make the same point about contact seams). A custom Noether `ToolPathPlanner` plug-in would be needed.
- Redundancy (torch spin) handling ranks Tesseract (Descartes sampling + TrajOpt Z-free) first, COMPAS FAB PyBullet `PointAxisWaypoints` second, and MoveIt/Pilz last (no native spin sampling).

### Gaps
- No source code was found for a weave generator in any maintained open stack. Whether Tesseract's raster pipelines behave well with dense, weave-superimposed waypoints was not tested.
- hold_and_weld's actual seam-extraction accuracy on real weldments is unknown; it is simulation-only.

## Q2. Maintenance status (latest commits and releases, 12-month cadence, responsiveness)

### Takeaway
The Tesseract family is the most actively maintained open motion-planning base in this space. Tesseract has 242 commits and 158 merged PRs in 12mo, tesseract_planning 112 commits and 85 merged PRs, and TrajOpt 198 commits; all had commits in the week of 2026-12-21, and 0.35.0 shipped in May/June 2026. MoveIt 2 and COMPAS FAB are also active. Noether, SNP and descartes_light are maintained at a low cadence by essentially one SwRI engineer each. reach, Godel, compas_rrc, pyolp_robotics, romi-lab's demo and WeldNet's PathGeneration are stale (no commits in more than 12 months).

### Cited Findings
| Repo | Last commit | Latest release/tag | Commits 12mo | Merged PRs 12mo | Issues opened/closed 12mo | Top committers 12mo | Stars | Status |
|---|---|---|---|---|---|---|---|---|
| [tesseract-robotics/tesseract](https://github.com/tesseract-robotics/tesseract/commits/master) | 2026-12-17 | [0.35.0, 2026-05-28](https://github.com/tesseract-robotics/tesseract/releases) | 242 | 158 | 42 / 33 | rjoomen 69, jf--- 45, Levi-Armstrong 43, johnwason 21 | 411 | Very active |
| [tesseract_planning](https://github.com/tesseract-robotics/tesseract_planning/commits/master) | 2026-12-21 | [0.35.0, 2026-05-28](https://github.com/tesseract-robotics/tesseract_planning/releases) | 112 | 85 | 24 / 27 | rjoomen 23, Levi-Armstrong 23, jf--- 19 | 85 | Very active |
| [tesseract_ros2](https://github.com/tesseract-robotics/tesseract_ros2) | 2026-12-17 | [0.35.0, 2026-06-16](https://github.com/tesseract-robotics/tesseract_ros2/releases) | 51 | – | – | – | 55 | Active |
| [tesseract_python](https://github.com/tesseract-robotics/tesseract_python) | 2026-06-02 | [0.35.0, 2026-06-01](https://github.com/tesseract-robotics/tesseract_python/releases); [PyPI 0.35.0, 2026-06-02](https://pypi.org/project/tesseract-robotics/) | 21 | 21 | 2 / 2 | johnwason 12 | 40 | Active, single maintainer (Wason Technology) |
| [tesseract-robotics/trajopt](https://github.com/tesseract-robotics/trajopt) | 2026-12-17 | 0.35.0, 2026-05-28 | 198 | – | – | – | 540 | Very active |
| [swri-robotics/descartes_light](https://github.com/swri-robotics/descartes_light) | 2026-08-28 (CI) / 2026-06-15 (release) | [0.4.11, 2026-06-15](https://github.com/swri-robotics/descartes_light/releases) | 11 | 4 | 1 / 0 | Levi-Armstrong 4, rjoomen 3, johnwason 3 | 44 | Maintained, low cadence |
| [ros-industrial/noether](https://github.com/ros-industrial/noether) | 2026-01-08 | tag 0.16.0 (2026-01-08); last GitHub "release" object 0.0.1 (2020) | 17 | 11 | 1 / 6 | marip8 17 (only committer) | 185 | Maintained, no commits for ~11.5 months, bus factor 1 |
| [ros-industrial/noether_ros2](https://github.com/ros-industrial/noether_ros2) | 2026-01-08 | 0.2.0 | 25 | – | – | – | 11 | Created 2025-09-16 |
| [scan_n_plan_workshop](https://github.com/ros-industrial-consortium/scan_n_plan_workshop) | 2026-11-18 | [8.0.0, 2026-03-27](https://github.com/ros-industrial-consortium/scan_n_plan_workshop/releases) | 8 | 6 | 1 / 0 | marip8 7 | 102 | Maintained, low cadence |
| [industrial_reconstruction](https://github.com/ros-industrial/industrial_reconstruction) | 2026-12-17 | no releases/tags | 15 | – | – | – | 76 | Active |
| [ros-industrial/reach](https://github.com/ros-industrial/reach) | 2025-03-06 | tag 1.7.2 (2024-12-05) | 0 | 0 | 0 / 0 | – | 116 | **Stale (>12 months)** |
| [godel](https://github.com/ros-industrial-attic/godel) | 2020-07-07 | 0.1.0 (2016) | 0 | – | – | – | 83 | **Dead (attic)** |
| [moveit/moveit2](https://github.com/moveit/moveit2) | 2026-12-18 | tags 2.15.3, kilted-2.14.3 | 101 | 112 | 140 / 36 | nbbrooks 36, rhaschke 22 | 2169 | Very active; large issue backlog (548 open) |
| [moveit_task_constructor](https://github.com/moveit/moveit_task_constructor) | 2026-11-23 | – | 37 | – | – | – | 300 | Active |
| [compas-dev/compas_fab](https://github.com/compas-dev/compas_fab) | 2026-11-10 (push 2026-12-12) | [v2.1.0, 2026-11-08](https://github.com/compas-dev/compas_fab/releases) | 267 | 19 | 3 / 4 | gonzalocasas 253 | 146 | Active, bus factor ~1 |
| [compas-rrc/compas_rrc](https://github.com/compas-rrc/compas_rrc) | 2024-03-27 | v2.0.0 (2024-03-27) | 0 | – | – | – | 25 | **Stale** |
| [visose/Robots](https://github.com/visose/Robots) | 2026-12-05 | [2.4.6, 2026-12-05](https://github.com/visose/Robots/releases) | 42 | 4 | 10 / 13 | visose 42 (only committer) | 400 | Active, bus factor 1 |
| [RobotComponents](https://github.com/RobotComponents/RobotComponents) | 2026-10-23 | [4.2.0, 2026-10-23](https://github.com/RobotComponents/RobotComponents/releases) | 34 | 2 | 3 / 3 | arjendeetman 34 | 77 | Active, bus factor 1 |
| [RoboDK/RoboDK-API](https://github.com/RoboDK/RoboDK-API) | 2026-12-20 | tag 5.9.2 | 112 | 18 | 2 / 0 | albertrdk 86 | 316 | Active (vendor) |
| [FreeCAD src/Mod/Robot](https://github.com/FreeCAD/FreeCAD/commits/main/src/Mod/Robot) | 2026-11-27 (tree-wide lint/refactor commits only) | FreeCAD 1.1 | refactors only | – | – | – | – | "unmaintained", "disabled by default" since 1.1 ([wiki mirror](https://reqrefusion.github.io/FreeCAD-Documentation-html/wiki/Robot_Workbench.html)) |
| [silanus23/hold_and_weld](https://github.com/silanus23/hold_and_weld) | 2026-10-12 | [v0.3.0, 2026-10-06](https://github.com/silanus23/hold_and_weld/releases) | 163 | 0 (direct commits) | 0 / 0 | silanus23 163 | 30 | Active PoC, single author |
| [AntonioMoccia/weldforge](https://github.com/AntonioMoccia/weldforge) | 2026-11-23 | – | 3 | – | – | AntonioMoccia 3 | 3 | Code drop, proprietary |
| [Yunkai-Ma/PathGeneration](https://github.com/Yunkai-Ma/PathGeneration) | 2024-11-12 | – | 0 | – | – | – | 16 | **Stale** |
| [romi-lab/robotic-welding-demo](https://github.com/romi-lab/robotic-welding-demo) | 2024-11-15 | – | 0 | – | – | – | 60 | **Stale** |
| [Tanneguydv/pyolp_robotics](https://github.com/Tanneguydv/pyolp_robotics) | 2024-05-30 | – | 0 | – | – | – | 16 | **Stale** |
| [rpiRobotics/dx200_motion_progam_exec](https://github.com/hehonglu123/dx200_motion_progam_exec) | 2024-09-05 | – | 0 | – | – | – | 2 | **Stale** |

- Recent tesseract_planning commits (2026-12-21) fix simple-planner behaviour on out-of-limit starts and IK failures. This is evidence of maintainers fixing robustness bugs that a weld planner would hit — [tesseract_planning commits](https://github.com/tesseract-robotics/tesseract_planning/commits/master)
- pick_ik merged "docs/deprecate-pick-ik" on 2026-09-19 (worth knowing if a MoveIt route relies on it) — [pick_ik](https://github.com/PickNikRobotics/pick_ik)

### Inferences
- "Bus factor" risk: Noether, SNP, COMPAS FAB, Robots, RobotComponents and tesseract_python each depend on one dominant committer. Tesseract core and planning have four or more regular committers.
- Noether's last commit (2026-01-08) is just inside the 12-month window. Treat it as low-activity but not abandoned.

### Gaps
- Median time to first maintainer response on issues was not measured; only opened/closed counts were collected (the GitHub search API was rate-limited).

## Q3. Licenses and restrictions

### Takeaway
The SwRI/ROS-I stack (Tesseract, tesseract_planning, descartes_light, trajopt, noether, SNP, industrial_reconstruction, reach) is Apache-2.0, with some BSD-2/3 files. MoveIt 2 and Pilz are BSD-3-Clause; COMPAS FAB and visose/Robots are MIT; the RoboDK API is MIT. All of these are compatible with OpenWeld's Apache-2.0 code and with linking against the GPL-3.0 PAROL6 API. The restricted items are the RoboDK core (commercial), KUKA|prc (membership/commercial), RobotComponents (GPL-3.0), WeldForge ("Proprietary"), and repos with no license at all (romi-lab demo).

### Cited Findings
- Tesseract and tesseract_planning: "This package contains code licensed under Apache-2.0, BSD-2-Clause and BSD-3-Clause. Each file is marked at the top with the license that applies to the file." (GitHub shows NOASSERTION because of the multi-file layout) — [tesseract LICENSE](https://github.com/tesseract-robotics/tesseract/blob/master/LICENSE), [tesseract_planning LICENSE](https://github.com/tesseract-robotics/tesseract_planning/blob/master/LICENSE)
- tesseract_ros2 has no top-level LICENSE file. Its package manifests declare `<license>Apache 2.0</license>` (e.g. `tesseract_planning_server`) — [package.xml](https://github.com/tesseract-robotics/tesseract_ros2/blob/master/tesseract_planning_server/package.xml)
- tesseract_python is Apache-2.0; the PyPI `tesseract-robotics` 0.35.0 metadata also says Apache-2.0 — [tesseract_python](https://github.com/tesseract-robotics/tesseract_python), [PyPI](https://pypi.org/project/tesseract-robotics/)
- descartes_light: `LICENSE.Apache-2.0` plus `<license>Apache 2.0</license>` in package.xml — [descartes_light](https://github.com/swri-robotics/descartes_light)
- noether, scan_n_plan_workshop, industrial_reconstruction and reach: Apache-2.0 (GitHub SPDX detection and LICENSE files) — [noether LICENSE](https://github.com/ros-industrial/noether/blob/master/LICENSE), [SNP](https://github.com/ros-industrial-consortium/scan_n_plan_workshop)
- MoveIt 2: BSD-3-Clause; the Pilz package.xml declares `<license>BSD-3-Clause</license>` — [moveit2](https://github.com/moveit/moveit2), [pilz package.xml](https://github.com/moveit/moveit2/blob/main/moveit_planners/pilz_industrial_motion_planner/package.xml)
- COMPAS FAB: MIT — [compas_fab](https://github.com/compas-dev/compas_fab)
- visose/Robots: MIT. Its NOTICE lists third-party libraries such as Kdl.NetStandard (MIT). Full features (collisions, UI) need Rhino/Grasshopper, which is commercial software — [Robots](https://github.com/visose/Robots), [Collision.cs](https://github.com/visose/Robots/blob/master/src/Robots/Program/Collision.cs)
- RobotComponents: GPL-3.0 — [RobotComponents](https://github.com/RobotComponents/RobotComponents)
- RoboDK API: the LICENSE file is the MIT text ("Copyright (c) 2026 RoboDK Global … Permission is hereby granted, free of charge…") plus a trademark line, which is why GitHub shows NOASSERTION — [RoboDK-API LICENSE](https://github.com/RoboDK/RoboDK-API/blob/master/LICENSE)
- The RoboDK application is commercial. Trial: "Simulation and offline programming features available for 30 days", "Program generation limited to 50 instructions". Professional is €3995 one-time with 1 year of maintenance (then €1500/yr). Educational is €145/yr, "Up to 1000 instructions per generated program". Post-processor customization is listed as an Enterprise service — [RoboDK pricing](https://robodk.com/pricing)
- The API needs a running RoboDK instance: "When RoboDK is running it behaves like a server and it exposes a set of commands through TCP/IP protocol". It can run headless — [RoboDK API doc](https://robodk.com/doc/en/RoboDK-API.html)
- KUKA|prc: a Regular Membership is €450/yr for non-commercial/research use; a commercial license is required for industrial applications (price not published); a free Community Version has a reduced feature set (search-engine summary of the licensing pages) — [PRC licensing](https://www.prc.robotsinarchitecture.org/getting-started/licensing/), [food4rhino](https://www2.food4rhino.com/en/node/1780)
- WeldForge: `license = { text = "Proprietary" }` and no LICENSE file — [pyproject.toml](https://github.com/AntonioMoccia/weldforge/blob/main/pyproject.toml)
- hold_and_weld: Apache-2.0 — [LICENSE](https://github.com/silanus23/hold_and_weld/blob/main/LICENSE)
- FreeCAD (including the Robot WB): GitHub reports LGPL-2.1 — [FreeCAD](https://github.com/FreeCAD/FreeCAD)
- rpiRobotics/Convergent_Manufacturing_WAAM and romi-lab/robotic-welding-demo have no licence on GitHub (SPDX null). RPI's dx200_motion_progam_exec is Apache-2.0 — [Convergent_Manufacturing_WAAM](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM), [robotic-welding-demo](https://github.com/romi-lab/robotic-welding-demo), [dx200_motion_progam_exec](https://github.com/hehonglu123/dx200_motion_progam_exec)

### Inferences
- An Apache-2.0 OpenWeld can depend on Tesseract, Noether, MoveIt and COMPAS FAB without licence friction. Copying RobotComponents code would pull in GPL-3.0; OpenWeld already accepts GPL-3.0 at runtime through the PAROL6 API, but OpenWeld's own source would then need to be GPL.
- WeldForge (proprietary) and the unlicensed repos (romi-lab demo, RPI WAAM) can be studied but not copied. RPI's INFORM generator (Apache-2.0) can be reused.

### Gaps
- The terms for reusing RoboDK's bundled post-processor `.py` files outside RoboDK are not stated on the post-processor documentation page.

## Q4. Evidence of use with physical welding

### Takeaway
Physical welding evidence for open OLP stacks is thin and mostly academic. Descartes was evaluated for arc-welding paths at ETFA 2017. RPI's ARM-Institute WAAM cell (Motoman DX200 + Fronius) uses `tesseract_robotics` (Python) for collision checking and visualization and generates INFORM JBI. A 2026 MDPI paper reports 188/195 welds on an ABB IRB 2600 + Fronius MIG cell planned with stock MoveIt 1 + OMPL. SwRI's 2020 fillet-welding demo used Tesseract for perception labelling. No physical welding evidence was found for Noether, COMPAS FAB, visose/Robots, hold_and_weld or WeldForge.

### Cited Findings
- Descartes for arc welding: "Cartesian Path Planning for Arc Welding Robots: Evaluation of the Descartes Algorithm" by J. De Maeyer, B. Moyaers and E. Demeester, IEEE ETFA 2017 (DOI 10.1109/ETFA.2017.8247616). The abstract says an in-depth description and experimental evaluation of Descartes "is lacking in literature". The paper evaluates it "on several robot welding tasks" and says performance improves when the graph-search cost function is changed. The introduction notes that torch rotation about its axis does not affect weld quality — [IEEE Xplore](https://ieeexplore.ieee.org/document/8247616/), [CORE record](https://core.ac.uk/works/73324968), [UHasselt repository](https://documentserver.uhasselt.be/handle/1942/26480). (Only the abstract and metadata were accessible, so whether arc-on trials were run is unconfirmed.)
- SwRI / ROS-I 2020: "an example high-mix fillet welding application was developed where each part was a set of tack welded aluminum plates", whose "exact size and location was unknown". It used yak_ros TSDF, an FCN8 2D detector and Tesseract collision interfaces to label mesh voxels. The post does not say whether arcs were struck — [ROS-I blog, 2020-06-11](https://rosindustrial.org/news/2020/6/11/hybrid-perception-systems-for-process-feature-detection)
- RPI Convergent Manufacturing WAAM (ARM Institute project ARM-TEC-22-01-C-07): a multi-robot WAAM cell with a "DX200 Driver: Create Motoman INFORM code (*.JBI) and upload it to the robot controller", a "Fronius Driver: Robot Raconteur driver for Fronius TPS welder control", and MotoPlus joint streaming — [Convergent_Manufacturing_WAAM README](https://github.com/rpiRobotics/Convergent_Manufacturing_WAAM)
- Its sister repo `Welding_Motoman` imports `tesseract_robotics.tesseract_environment`, `tesseract_collision` and `tesseract_robotics_viewer` in `toolbox/tesseract_env.py` (class `Tess_Env` with `check_collision_single`, `viewer_trajectory`) — [tesseract_env.py](https://github.com/iamnotedible/Welding_Motoman/blob/main/toolbox/tesseract_env.py)
- MDPI Robotics 15(9):178 (2026-09-21), Bulganbayev et al., "Feasibility-Driven Assembly and Welding Planning for a Dual-Robot Steel Fabrication Cell". Its stack is "ROS Noetic (roscpp 1.17.4) with MoveIt 1.1.16, OMPL 1.6.0", and "All motions in this work are planned with this stack, unmodified". Output is "executable ABB RAPID code with inter-robot synchronization". Hardware is an ABB IRB 2600-series on a 14.62 m track with a Fronius MIG torch. "188 of 195 welds (96.4%)" are executor-reported successes, not inspected welds. Seams come from the plant CAD export ("seam start, mid, and end points together with the nominal torch vector"). Code availability is not stated — [MDPI](https://www.mdpi.com/2218-6581/15/9/178)
- WeldNet / PathGeneration's IEEE TIE 2024 paper is titled "From Model to Reality: A Robust Framework for Automatic Generation of Welding Paths" (lab robot experiments implied by the title; not verified) — [PathGeneration](https://github.com/Yunkai-Ma/PathGeneration)
- hold_and_weld is self-described "Currently at PoC stage"; OpenWeld's own survey classes it as "simulation only" — [hold_and_weld](https://github.com/silanus23/hold_and_weld), local `/home/ubuntu/projects/robot_workspace/openweld/docs/research/foundation_selection.md`
- The search found no documentation of compas_fab driving a welding process. ETH's steel welding projects (two-robot welded tube structures, Mesh Mould Metal) exist, but the sources found do not tie them to compas_fab — [ETH research collection](https://www.research-collection.ethz.ch/entities/publication/92b39f3c-5dbb-4a4c-a2d0-4e2f2bf07a40)

### Inferences
- The only open planning library with verified use in a real arc-based process cell is Tesseract, and there it is used for collision checking and visualization from Python (RPI WAAM). Its use for full weld-path planning on hardware is plausible (SwRI demos) but not documented in what was found.
- MoveIt (even MoveIt 1, "unmodified") is enough for production-like weld execution when the controller does the actual weld motion from generated RAPID. The open stack plans and checks; the vendor controller interpolates and runs the arc.

### Gaps
- No public video or paper was found showing Noether + Tesseract producing an arc-on weld.
- The Descartes ETFA 2017 full text (whether physical welding was done) is paywalled or restricted.

## Q5. Output formats/drivers, and whether each could drive a PAROL6-class arm (URDF, Python)

### Takeaway
The open planning stacks (Tesseract, MoveIt, COMPAS FAB) output joint trajectories or ROS `FollowJointTrajectory` goals, not vendor programs. Vendor-program generation in open source comes from visose/Robots (ABB/KUKA/UR/Fanuc/Stäubli/Doosan/Igus/Jaka/Franka, no Yaskawa) and RobotComponents (ABB). There are also niche Apache/MIT generators such as RPI's INFORM JBI writer, and the commercial RoboDK posts (100+, including Yaskawa INFORM and G-code dialects). For PAROL6, the practical routes are: Tesseract via the `tesseract-robotics` pip wheels (including aarch64), feeding joint trajectories to the PAROL6 Python API; or MoveIt 2 via the existing MIT-licensed PAROL6-ROS2-MOVEIT `ros2_control` stack.

### Cited Findings
- tesseract_python is "Standalone packages … on PyPi … for Windows and Linux … for Python 3.8 - 3.14". PyPI 0.35.0 (2026-06-02) ships `manylinux_2_39_x86_64`, `manylinux_2_39_aarch64`, `macosx_15_0_arm64/x86_64` and `win_amd64` wheels — [tesseract_python README](https://github.com/tesseract-robotics/tesseract_python), [PyPI](https://pypi.org/project/tesseract-robotics/)
- The Tesseract ROS 2 layer (`tesseract_planning_server`, `tesseract_monitoring`, `tesseract_rviz`, `tesseract_ros_examples`) is at 0.35.0 — [tesseract_ros2](https://github.com/tesseract-robotics/tesseract_ros2)
- PAROL6-ROS2-MOVEIT (MIT) is "ROS 2 and MoveIt 2 integration for the PAROL6 robot arm"; last commit 2026-11-05 — [PAROL6-ROS2-MOVEIT](https://github.com/Source-Robotics/PAROL6-ROS2-MOVEIT). OpenWeld's survey records that real-hardware `ros2_control` was merged 2026-08-08, and that the PAROL6 Python API (GPL-3.0) offers `move_j`, `move_l`, `move_c` and `move_p` (constant tool speed) — local `/home/ubuntu/projects/robot_workspace/openweld/docs/research/foundation_selection.md`
- PAROL6 URDF geometry: `wrist_2_joint` origin is `0 0 -0.177` along the wrist_1 z-axis, and `wrist_3_joint` origin is `0 0 0`, so J4/J5/J6 axes intersect (spherical wrist). The shoulder has offset 0.0234 m / 0.1105 m, the upper arm 0.18 m, the elbow offset 0.0435 m — local `/home/ubuntu/projects/robot_workspace/openweld/third_party/parol6_description/parol6_flange.urdf`
- visose/Robots post-processor outputs: ABB RAPID, KUKA KRL, UR `.script`/`.urp`, Fanuc `.LS`, Stäubli VAL3, Doosan DRL, Jaka JKS, Igus, Franka (frankx/franky). There is no Yaskawa INFORM and no G-code — [Manufacturers/](https://github.com/visose/Robots/tree/master/src/Robots/Manufacturers)
- RoboDK posts cover ABB RAPID, KUKA KRC1–KRC5, Fanuc (including "R30iA Arc"), Motoman INFORM II/III JBI, UR, and G-code dialects (NCP, A3200, BnR) — [RoboDK Available Post Processors](https://www.robodk.com/doc/en/Post-Processors-Available-Post-Processors.html)
- A search found no PAROL6 model in RoboDK's library (search-engine result, not a library query) — [RoboDK Library](https://robodk.com/doc/en/Basic-Guide-RoboDK-Library.html)
- RPI's `dx200_motion_progam_exec` (Apache-2.0) generates Motoman INFORM JBI and uploads it over FTP — [dx200_motion_progam_exec](https://github.com/hehonglu123/dx200_motion_progam_exec)
- COMPAS FAB's ROS 2 Jazzy + MoveIt 2 backend runs over Zenoh in Docker (`compas-fab/ros-jazzy-moveit2`); its PyBullet backend loads URDF directly — [docs/backends/ros2.md](https://github.com/compas-dev/compas_fab/blob/main/docs/backends/ros2.md)
- FreeCAD Robot WB exports only KUKA KRL — [wiki mirror](https://reqrefusion.github.io/FreeCAD-Documentation-html/wiki/Robot_Workbench.html)
- MDPI 2026 shows the "plan in ROS, emit vendor RAPID" pattern on a production-like cell — [MDPI](https://www.mdpi.com/2218-6581/15/9/178)

### Inferences
- PAROL6 has an intersecting-axis (spherical) wrist with small shoulder and elbow offsets, so Tesseract's `opw` analytic IK plug-in is likely applicable (closed-form IK enables exhaustive Descartes sampling of torch spin). This needs checking against OPW's ortho-parallel assumptions (J2 ∥ J3, J1 ⟂ J2) and sign conventions. KDL numerical IK is the fallback.
- A "vendor-program" post-processor for PAROL6 does not exist anywhere. The natural export is a timed joint trajectory (CSV/JSON) streamed through the PAROL6 Python API or `ros2_control`. OpenWeld could also add an RAPID/KRL/Fanuc writer modelled on visose/Robots' formatters (MIT) so the same weld job can target industrial cells.
- RoboDK could drive PAROL6 only through a custom robot model plus a custom Python post or driver. The core is closed and needs a licence beyond 50-instruction trial programs.

### Gaps
- Whether visose/Robots can define a non-catalogue robot (PAROL6) via its XML library format was not verified.
- The OPW parameter fit for PAROL6 was not computed.

## Q6. Most credible "industry-standard-like" open OLP foundation, and remaining gaps versus commercial OLP

### Takeaway
The most credible open foundation is the SwRI/ROS-Industrial Tesseract stack: tesseract + tesseract_planning (Descartes, TrajOpt, OMPL, constant-TCP-speed timing, REP/ROP positioner kinematics), with Noether for tool-path modifiers and Scan-N-Plan + industrial_reconstruction as the scan-to-path reference app. It is Apache-2.0, very actively maintained, pip-installable for Python, and it is the only open stack with built-in torch-spin redundancy sampling and positioner kinematics. MoveIt 2 + Pilz (LIN/CIRC/POLYLINE) is the simpler, widely used alternative, and it already has a PAROL6 integration. visose/Robots is the best open reference for multi-brand post-processing. Versus RoboDK, RobotStudio ArcWelding PowerPac, ROBOGUIDE WeldPRO and OCTOPUZ, every open option lacks the weld-process layer: CAD seam picking/extraction, weld procedures, weaving, multi-pass, arc start/end and crater handling, touch-sense/seam-finding instructions, coordinated positioner gravity-optimal orientation, and controller-accurate simulation.

### Cited Findings
- ABB's arc-welding software page (search-engine summary; direct fetch timed out) describes ArcWelding PowerPac as geometry-based: the user picks weld locations on CAD and the software generates robot positions with approach and departure. Listed features: weaving, automatic re-strike after a weld error, seam finding and tracking, and wire burn-back — [ABB Arc Welding software](https://new.abb.com/products/robotics/application-software/arc-welding), [ArcWeld PowerPac 4.0 User Guide](https://library.e.abb.com/public/73c18675b2b787fdc125766d003a35d1/ArcWeld_PowerPac_4.0_Users_Guide_English.pdf)
- An ABB community thread says weave data is set in the process template and appears when the weld path is created (search-engine summary) — [ABB tech community](https://tech-community.robotics.abb.com/t/how-to-activate-weaving-arcwelding-powerpac/3410)
- FANUC ROBOGUIDE WeldPRO simulates arc welding in 3D from imported CAD and defines weld paths "with proper torch angles and process parameters" in TP-style programming. ArcTool provides programmable weave patterns, and Coordinated Motion synchronizes robots and external axes (search-engine summaries of FANUC pages) — [WeldPRO](https://www.fanucamerica.com/products/software/roboguide-weldpro), [ArcTool](https://www.fanucamerica.com/products/software/arctool)
- OCTOPUZ (ESAB) is a multi-brand OLP with collision detection and path optimization and a weld-sequence workflow. A case study lists a Fanuc arm on a 2-axis track with two positioners using weave, stitch, laser searching and multi-layer options (search-engine summary) — [OCTOPUZ welding](https://octopuz.com/offline-robot-programming-industry-applications/offline-robot-programming-for-welding/), [ESAB OCTOPUZ](https://esab.com/gb/eur_en/products-solutions/product/robotics/software/octopuz/)
- RoboDK: 100+ posts across 50+ manufacturers, Python-editable posts, and a Fanuc Arc post; it is commercial (€3995 Professional) — [posts](https://www.robodk.com/doc/en/Post-Processors-Available-Post-Processors.html), [pricing](https://robodk.com/pricing)
- Tesseract features matching "industrial OLP" building blocks: process pipelines, Descartes tool-axis sampling, TrajOpt tool-Z-free profiles, constant TCP speed, continuous collision checking, and REP/ROP positioner IK — see Q1 citations ([task_composer_plugins.yaml](https://github.com/tesseract-robotics/tesseract_planning/blob/master/task_composer/config/task_composer_plugins.yaml), [rep_inv_kin.h](https://github.com/tesseract-robotics/tesseract/blob/master/kinematics/core/include/tesseract/kinematics/rep_inv_kin.h))
- Pilz offers industrial-robot-style motion semantics (PTP/LIN/CIRC, blending, and POLYLINE since MoveIt 2.15.0) — [Pilz](https://github.com/moveit/moveit2/tree/main/moveit_planners/pilz_industrial_motion_planner), [PR #3610](https://github.com/moveit/moveit2/pull/3610)

### Inferences
- Recommended layering for OpenWeld's offline side:
  1. CAD import and seam extraction in OCCT/pythonOCC (hold_and_weld's approach as a reference; WeldForge's contact-based detection only as an idea, since its code is proprietary).
  2. Torch frames from work angle, travel angle and stick-out, with weave and lead-in/out as OpenWeld code or a Noether plug-in.
  3. Tesseract (Python wheels) Raster pipeline with Descartes `sampleToolZAxis` + TrajOpt tool-Z-free + `ConstantTCPSpeedParameterization`, collision-checked against the cell URDF.
  4. Export a timed joint trajectory to the PAROL6 API (`move_j` streaming or `move_p`), plus optional industrial post-processors modelled on visose/Robots for portability.
  MoveIt 2 + Pilz POLYLINE is the lower-effort alternative if ROS 2 is accepted, using PAROL6-ROS2-MOVEIT, but it has no native torch-spin search.
- Gaps against commercial OLP that OpenWeld would have to fill itself:
  - weld-procedure data model (WPS: current, voltage/arc length, travel speed, filler)
  - weave patterns and multi-pass offsets
  - arc start/end, crater fill and re-strike semantics
  - touch-sense/search instruction generation (OpenWeld already does touch sensing)
  - positioner coordination for gravity-optimal posture (Tesseract has REP/ROP IK, but no "keep seam flat" optimizer was found)
  - calibrated, controller-faithful cycle-time simulation (commercial tools use vendor virtual controllers; this point is inference, not sourced here)
  - an operator GUI comparable to RobotStudio, ROBOGUIDE or OCTOPUZ (Noether GUI and SNP's BehaviorTree app are the closest open UIs)
- For a stepper-driven, open-loop PAROL6, controller-faithful simulation matters less than staying inside joint velocity limits at constant TCP speed. Tesseract's `KinematicLimitsCheckTask` + `ConstantTCPSpeedParameterization` cover this directly.

### Gaps
- The ABB, FANUC and OCTOPUZ feature lists come from search-engine summaries of vendor pages (direct fetch failed or was not attempted). Exact feature sets and versions should be confirmed from current vendor documentation.
- No open-source project was found that implements gravity-optimal positioner orientation for welding.
- There is no published head-to-head benchmark of Tesseract vs MoveIt/Pilz on weld seams.
