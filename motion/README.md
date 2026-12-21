# Arc One Y correction on a simulated LinuxCNC axis

This is a **controller alternative** for evaluation. The Duet controller remains separate. No HAL session, drives, G-code, fieldbus or welder are accessed by these commands. Run from the repository root with a C11 compiler and Make.

```bash
make -C motion test
python3 tools/motion_review.py docs/results/pilot/review.json
# Optional, with LinuxCNC userspace development files and halcompile installed
make -C motion hal-check
```

[ow_track.comp](linuxcnc/ow_track.comp) wraps the same bounded C logic as the simulator. The wrapper was preprocessed and built as a shared object against Debian's LinuxCNC userspace development package 2.9.0~pre1+git20230208.f1270d6ed7-1+deb12u2. No live module load was tested. The standalone harness compiles unmodified [LinuxCNC v2.9.4 motion sources](https://github.com/LinuxCNC/linuxcnc/tree/b8ccac8f835c0610233fdf799255c63f2b9738ac/src/emc/motion) against [in-memory HAL stubs](sim/shim/). It executes axis_plan_external_offsets and axis_update_coord_with_bound, including the single-axis planner. It supplies ideal X motion, linear interpolation of baseline Y, a synthetic heartbeat and homed state. There is no step generator, physical feedback or complete G-code trajectory planner in this test.

## Fixed pilot contract

Only the [95-station pilot](../docs/build/09-arc-one-pilot.md) at 3 mm/s and Z = 100 mm is supported. A 1 ms simulated cycle starts at X = 143 minus the lead, with zero Y offset, sequence zero and the pass already at speed. Lead is either 30 or 60 mm. The controller assumes an independently registered X position and a valid observation stream. The synthetic timing guard rejects deviations over 0.005 mm from the constant-speed model. No jog, resume, dwell or direction reversal is implemented.

The producer holds each signed correction in millimetres and its one-based sequence stable through acknowledgement, with a coherent snapshot required at the servo boundary. The first message must arrive after initialization. Arrival is limited to about 100 ms after the corresponding exposure. The heartbeat is independent of the station sequence and must change within 100 ticks. Integration with an actual synchronized producer is outstanding.

The core stores at most 95 corrections, limits magnitude to 1.25 mm and adjacent increments to 0.25 mm, and interpolates by measured X. It ramps the first offset over the preceding millimetre. The count scale is 0.0025 mm/count. The simulator allocates 2 mm/s and 50 mm/s² to the external offset only. These are engineering assumptions. See [LinuxCNC external offsets](https://www.linuxcnc.org/docs/stable/html/motion/external-offsets.html) for the distinction between requested and applied offsets.

Any time, input, limit, sequencing or following fault latches and holds the last count. Holding a count does **not** stop motion or an arc. Completion also holds the final value. A host stop policy, return to zero away from the workpiece, independent protection and restart validation remain mandatory design work. There is no automatic rearm. This component is for simulation only.

## Evidence

The [30 mm](../docs/results/pilot/motion-30.json) and [60 mm](../docs/results/pilot/motion-60.json) fixed recording trials each cover 31,335 travel samples. Peak deviation from the interpolated corrected target is about 0.00128 mm. The recordings use the same synthetic groove and different arrival times. Identical results are expected once the corrections are available. These numbers omit sensing error, thermal drift, axis mechanics and OS jitter. The LinuxCNC source has two unused parameter warnings in unrelated jogging functions.

The [tests](../tests/test_motion_review.py) also reject nonfinite, inconsistent, truncated and late inputs, and force a simulated LinuxCNC travel limit. The C tests exercise homing and signal loss, clock faults, excessive correction, negative correction and a latched hold. The standalone harness and component are GPL-2.0-only. See [licence and attribution](../third_party/linuxcnc/COPYING.more).
