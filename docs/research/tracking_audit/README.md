# Product decision for a welding robot with seam tracking

> Some files mentioned here were removed when the project was focused on the gantry. They are in the Git tag `archive-2026-12-30`.

21 December 2026 · OpenWeld reference joint · [Earlier sensor tests](../seam_tracking_selection.md)

**No verified match.** Arc One is excluded because its released programs follow preset trajectories. FAIRINO exposes the features through an SDK while keeping the controller implementation outside it. Neither satisfies the complete product requirement.

A qualifying project must release buildable mechanical designs, electronics, controller firmware and software under licences suitable for product development. The same system must implement **pre-weld measurement and replay of the actual seam** and **sensor-driven lateral correction during welding**. A CAD path, two height touches, an arc-on camera recording or bead-height regulation alone cannot demonstrate both. For deployment I also looked for active maintenance, physical tracked welds and evidence of what happens when sensing fails.

## Closest implementation of both modes

**[qtwelding](https://github.com/qubo188612/qtwelding/tree/22f6c34eeacfb18e23e3d57354e1243f211d8013) with [mysunny](https://github.com/qubo188612/mysunny/tree/d02215e9d1760151bbd6ea5f567508e88adf085c)** is the clearest public example of both software paths. Source inspection established the following.

- **Pre-weld.** The host [stores a measured scan](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L6849-L6863), [transforms it into weld points](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L3099-L3121) and [executes the processed path](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L6868-L6904).
- **Online.** The [tracking branch](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7634-L7734) can request an arc, take the next target from a buffer, send a movement command and append new sensor-derived points. It waits for the robot to become idle between commands. This establishes implementation in source. No verified physical in-arc error trace was found.
- **New reliability finding.** The [filter](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/MytracerealtimeFunction.cpp#L16-L58) returns the first raw point on acceptance. Rejection returns 1 without consuming the point. The caller advances only on success and appends measurements at the back. A rejected window can therefore be retried unchanged, potentially stalling travel. The [excessive-distance return](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7684-L7693) also bypasses [normal arc shutdown](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/tosendbuffer.cpp#L7761-L7766). These are static findings. Hardware behavior was not tested.
- **Hardware and rights.** The host sends commands to third-party controllers. Its [UR welding branch](https://github.com/qubo188612/qtwelding/blob/22f6c34eeacfb18e23e3d57354e1243f211d8013/robotcontrol.cpp#L2024-L2075) leaves start and stop empty, whereas KUKA has a message implementation. No full robot CAD, board source, motor firmware or host reuse licence was found. The [sensor package](https://github.com/qubo188612/mysunny/blob/d02215e9d1760151bbd6ea5f567508e88adf085c/src/seam_tracking/package.xml#L4-L8) still has a licence placeholder. The host last changed in January 2024. [GitHub explains the limits on reuse without a licence](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).

## A through-arc controller with archived logs

[SinWookRyu/DANDY_WeldingRobot](https://github.com/SinWookRyu/DANDY_WeldingRobot/tree/4c0db573066e309eeb66cf5535c1440625e7ead4) was absent from the earlier shortlist. One [test program](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/DANDY_2015/Debug/job/sensor_test.pgm#L5-L29) touches two positions before welding, then enables arc sensing during a weave. This locates endpoints. It does not show a complete pre-scanned seam replay.

I followed the [current sampling](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/servocon/servocon_src/run_thread.c#L135-L156) through the [correction calculation](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/taskexec/taskexec_src/sensor.c#L569-L596) to the [lateral and depth updates in the motion planner](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/taskexec/src/weave.c#L779-L841). This is an implemented feedback path.

The logger [names its correction files](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/servocon/servocon_src/save_file.c#L46-L47) and [writes two deltas per row](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/servocon/servocon_src/save_file.c#L374-L381). Across the [38 timestamped files](dandy_corrections.csv), 18 were empty and all 904 rows in the other 20 had zero in both columns at the recorded precision. Some directories contain duplicates. These files are not 38 independent weld trials. This leaves physical correction unverified. The controller carries an [all-rights-reserved notice](https://github.com/SinWookRyu/DANDY_WeldingRobot/blob/4c0db573066e309eeb66cf5535c1440625e7ead4/taskexec/taskexec_src/argument.c#L36-L38), has no complete machine design release and last changed in 2021.

## Other leads checked

| Candidate | What the evidence supports | Missing for this product |
|---|---|---|
| [Orbital TIG pipe robot](https://zenodo.org/records/1335924/files/9996797.pdf) | The paper describes a preliminary circumference survey, live laser tracing and pipe weld experiments. | The archive supplies a paper. No reproducible CAD, electronics and firmware release was found. The preliminary survey determines joint area and pass count. Full trajectory replay is unverified. |
| [In-pipe welding robot](https://www.mdpi.com/2673-4052/7/6/211/review_report) | The authors explicitly distinguish groove identification before each pass from live tracking. | No in-pass seam feedback. |
| [Underwater welding robot](https://github.com/Taotaole-max/underwater-welding-robot/blob/88f1ddf81693d527eb2db2bc223d978f6b5585c7/control/task_servo.py#L26-L86) | Parametric CAD, BOM, perception and lateral correction prototype. | Sensor readings come from a synthetic seam with added noise. No verified in-arc hardware loop, controller firmware or project licence. |
| [Laser Seam Tracking](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/7d9b8c0a3596bc7ff430d166736529856e3da3a5/robot/Seam_follow.arl#L35-L59) | Modbus camera observations change robot X targets. The [tests](https://github.com/vomolexandr/Laser_Seam_Tracking/blob/7d9b8c0a3596bc7ff430d166736529856e3da3a5/README.md#L129-L138) distinguish gapped plate following from arc-light recognition. | No verified weld combining both tests, full pre-scan replay, open arm design or project licence. |
| [CodeIt welding planner](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/weldplanner/src/weave_fusion_planner.cpp#L2405-L2500) | Laser observation error feeds a trajectory correction. There is also a through-arc planner. | [External controller dependency](https://github.com/StoicLee/codeit/blob/1ca4dd986da6a4f1bef6faf3ee8813ff7916f91d/CMakeLists.txt#L65-L82), no full open machine or project licence. |
| [Cartesian Welding Robot](https://github.com/marco-ceballos-juarez/Cartesian-Welding-Robot/tree/1327a9a69365053279e9b4f7c847a9d97d6951c0/software) | Mechanical assets, KiCad boards and CAN tests. | Motion and trajectory directories contain documentation. No implemented seam feedback. |
| [FORGE](https://github.com/NSSRS/FORGE/blob/2de8931f19e91b7c4edc65fb49187a61e0735a59/README.md#L28-L36) | Wall-climbing robot chassis, motor interface and teleoperation. | Even automatic chassis tracking is listed as future work. |
| [Arc One](../foundation_selection.md#product-hardware-follow-up) and OpenWeld | Physical metal deposition on one platform and simulated height-corrected travel on the other. | Neither implements the required sensing and lateral correction. |

## Scope and reproducibility

The [search log](search_log.csv) records 93 queries and result counts. The supplementary pass returned 660 distinct GitHub repositories, 560 Gitee URLs and 53 GitLab projects before relevance filtering. Many were unrelated. The counts describe search coverage, not completed code audits. Searches included English and Chinese terms, firmware, electronics, carriages, gantries, orbital welding and through-arc sensing. I also checked OpenAlex, Zenodo, DataCite and targeted web results. Repository queries used the first 100 results at most, Zenodo 25. Public searches can miss unpublished or poorly indexed projects.

For the DANDY audit, check out the pinned revision and run the following read-only check at its root. The undated empty file named `cdata.dat` is excluded. No robot programs were executed.

```python
from pathlib import Path
import subprocess

files = subprocess.check_output(["git", "ls-files", "*_cdata.dat"], text=True).splitlines()
rows = [[list(map(float, s.split())) for s in Path(p).read_text().splitlines() if s.strip()]
        for p in files]
assert all(len(row) == 2 for log in rows for row in log)
print(len(files), sum(not log for log in rows), sum(map(len, rows)),
      sum(any(row) for log in rows for row in log))  # 38 18 904 0
```
