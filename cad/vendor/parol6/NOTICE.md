<!-- SPDX-License-Identifier: CERN-OHL-S-2.0 -->
# Vendored PAROL6 design files (unmodified)

| File | Source | SHA-256 |
|---|---|---|
| `Pneumatic_gripper_holder.STL` | Source-Robotics/PAROL6-Desktop-robot-arm @ `bfa5555`, `STL/GRIPPER_ATTACHMENTS/Pneumatic_gripper_holder.STL` | `4782e7177f6ad036075ee0b04f97b879455700ff1150498493146fbe98dc72ec` |
| `small_base.STEP` | same commit, `STL/mounting plates/small_base.STEP` | `89a780d33d763e21aa1aad5468ef7a0182837223530adb241d790c4d3d43696b` |

Copyright (c) Source Robotics (Petar Crnjak and contributors). Licensed under the
CERN Open Hardware Licence Version 2 - Strongly Reciprocal (CERN-OHL-S-2.0), the
licence of the PAROL6 hardware: https://ohwr.org/cern_ohl_s_v2.txt

They are copied byte-for-byte so that `cad/analyse_refs.py` and `cad/build_cad.py`
are reproducible offline. OpenWeld prints the holder exactly as published: the
holder carries the joint 5 homing surface and the joint 6 homing pin, so leaving
it unmodified keeps the firmware's `j5_homing_offset` (8900 steps) valid.
