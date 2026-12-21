"""PAROL6 data, each value traced to a file in the PAROL6 project.

Sources (pinned):
  [URDF]  Source-Robotics/robot_descriptions v3.1.0 @ 6b1c1de,
          urdf/parol6_description/parol6_flange.urdf  (vendored in third_party/)
  [MJCF]  same release, mujoco/parol6/parol6_flange.xml (vendored)
  [API]   PCrnjak/PAROL6-python-API @ 6f17f41, parol6/PAROL6_ROBOT.py
  [FW]    Source-Robotics/PAROL6-Desktop-robot-arm @ bfa5555,
          "PAROL6 control board main software/src/constants.h"
  [DOCS]  Source-Robotics/PAROL-docs @ 63481d3, docs/03-technical-data/*.md,
          docs/end-effectors/flange.md
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..robot_model import SerialChain

REPO_ROOT = Path(__file__).resolve().parents[2]
URDF_PATH = REPO_ROOT / "third_party" / "parol6_description" / "parol6_flange.urdf"
MJCF_PATH = REPO_ROOT / "third_party" / "parol6_description" / "parol6_flange_mjcf.xml"
MJCF_DYN_PATH = REPO_ROOT / "third_party" / "parol6_description" / "parol6_dynamics.xml"

JOINT_NAMES = ["base_joint", "shoulder_joint", "elbow_joint", "wrist_1_joint", "wrist_2_joint", "wrist_3_joint"]

# --- drives [DOCS drives-and-ratios.md] [API _joint_ratio] -----------------
GEAR_RATIO = np.array([6.4, 20.0, 20.0 * 38.0 / 42.0, 4.0, 4.0, 10.0])
MOTOR_HOLDING_TORQUE_NM = np.array([0.65, 0.65, 0.45, 0.45, 0.45, 0.16])  # NEMA17 N*cm / 100
FULL_STEPS_PER_REV = 200
MICROSTEP = 32  # [FW constants.h MICROSTEP]
STEPS_PER_MOTOR_REV = FULL_STEPS_PER_REV * MICROSTEP  # 6400
# Python API speed limits, steps/s [API _joint_max_speed_hw]
MAX_SPEED_STEPS = np.array([15000, 25000, 32000, 10000, 10000, 27000], dtype=float)
MAX_ACC_STEPS = MAX_SPEED_STEPS * 3.0  # [API: a_max = 3 * v_max]
# Motor RMS current limits in mA [FW constants.h]; firmware runs at 85 %
MOTOR_MAX_CURRENT_MA = np.array([2000, 2000, 1900, 1700, 1700, 965])

# --- published performance [DOCS specifications.md, flange.md] -------------
PAYLOAD_NEAR_BASE_KG = 1.0
PAYLOAD_FULL_REACH_KG = 0.5
REPEATABILITY_M = 0.1e-3
REACH_FLANGE_M = 0.408

# --- model dimensions [DOCS kinematics.md], for teaching / cross-checks ----
DIMENSIONS_MM = {
    "a1_base_height": 110.5,
    "a2_shoulder_offset": 23.42,
    "a3_upper_arm": 180.0,
    "a4_elbow_offset": 43.5,
    "a5_forearm": 177.0,  # the Python API's built-in URDF still uses 176.35
    "a6_flange": 50.5,  # J6 centre to flange face (bare flange TCP)
}
API_A5_MM = 176.35
API_BARE_FLANGE_FROM_WRIST_MM = 37.0  # [DOCS reference-frames.md] vs 50.5 in the model

# --- joint limits ----------------------------------------------------------
# Three published sets disagree (Dec 2026), so OpenWeld plans inside their
# intersection (model joint angles, degrees):
#   [URDF]  robot_descriptions v3.1.0 soft limits (measured on PAR6 arms)
#   [API]   limits enforced by firmware 1 / Python API @ 6f17f41, converted
#           from robot angles with ROBOT_ANGLE_OFFSET_DEG
#   [DOCS]  PAROL-docs @ 63481d3 joint-limits.md table ("keep to the table")
URDF_LIMITS_DEG = np.array([[-163, 164], [-46, 82], [-66, 196], [-150, 145], [-96, 91], [-190, 190]], dtype=float)
API_LIMITS_ROBOT_DEG = np.array(
    [[-123.046875, 123.046875], [-145.0088, -3.375], [107.866, 287.8675], [-105.46975, 105.46975], [-90.0, 90.0], [0.0, 360.0]]
)
DOCS_LIMITS_ROBOT_DEG = np.array([[-97.40, 97.40], [-146.15, -32.70], [105.52, 294.59], [-114.59, 114.59], [-120.32, 120.32], [-1e9, 1e9]])
# robot angle = model angle + offset  [robot_descriptions docs/LIMITS_AND_POSES.md]
ROBOT_ANGLE_OFFSET_DEG = np.array([0.0, -90.0, 180.0, 0.0, 0.0, 180.0])


def safe_limits_deg() -> np.ndarray:
    """Intersection of the URDF, API and docs limits, in model angles (deg)."""
    api = API_LIMITS_ROBOT_DEG - ROBOT_ANGLE_OFFSET_DEG[:, None]
    docs = DOCS_LIMITS_ROBOT_DEG - ROBOT_ANGLE_OFFSET_DEG[:, None]
    lo = np.max(np.column_stack([URDF_LIMITS_DEG[:, 0], api[:, 0], docs[:, 0]]), axis=1)
    hi = np.min(np.column_stack([URDF_LIMITS_DEG[:, 1], api[:, 1], docs[:, 1]]), axis=1)
    return np.column_stack([lo, hi])


def model_to_robot_deg(q_model_rad: np.ndarray) -> np.ndarray:
    """Model joint angles (rad) -> PAROL6 robot/API joint angles (deg)."""
    return np.degrees(np.asarray(q_model_rad, dtype=float)) + ROBOT_ANGLE_OFFSET_DEG


def robot_deg_to_model(q_robot_deg: np.ndarray) -> np.ndarray:
    return np.radians(np.asarray(q_robot_deg, dtype=float) - ROBOT_ANGLE_OFFSET_DEG)


# --- poses [MJCF keyframes], radians, URDF joint convention ----------------
Q_STANDBY = np.array([0.0, -0.261799, -0.261799, 0.0, -0.698132, 0.0])
Q_PARK = np.array([0.0, -0.767945, -1.117011, 0.0, -0.523599, 0.0])
Q_ZERO = np.zeros(6)

# --- thermal limits [DOCS operating-temperatures.md] -----------------------
PETG_SOFTENING_C = 80.0
WRIST_MOTOR_TEMP_AFTER_2H_MOTION_C = 73.0  # joint 4 (joint 5: 72)


def joint_rad_per_step() -> np.ndarray:
    """Joint angle per microstep (rad) = 2*pi / (6400 * ratio)."""
    return 2.0 * np.pi / (STEPS_PER_MOTOR_REV * GEAR_RATIO)


def max_joint_speed() -> np.ndarray:
    """Python API joint speed limits converted to rad/s."""
    return MAX_SPEED_STEPS * joint_rad_per_step()


def max_joint_acc() -> np.ndarray:
    return MAX_ACC_STEPS * joint_rad_per_step()


def rated_joint_torque() -> np.ndarray:
    """Motor holding torque x gear ratio (N m), ignoring gear losses.

    This is an upper bound; the URDF 'effort' values are the project's own
    numbers and are what OpenWeld checks against."""
    return MOTOR_HOLDING_TORQUE_NM * GEAR_RATIO


def load(tool_T: np.ndarray | None = None, limits: str = "safe") -> SerialChain:
    """The PAROL6 kinematic/inertial chain, base_link -> flange.

    The flange frame is the model's: on the J6 axis at the flange face,
    +Z pointing out of the flange.  ``limits='safe'`` (default) applies
    :func:`safe_limits_deg`; ``'urdf'`` keeps the v3.1.0 model limits.
    """
    chain = SerialChain.from_urdf(URDF_PATH, base="base_link", tip="flange")
    if limits == "safe":
        lim = np.radians(safe_limits_deg())
        for jt, (lo, hi) in zip(chain.movable_joints, lim):
            jt.lower, jt.upper = float(lo), float(hi)
    if tool_T is not None:
        chain.set_tool(tool_T)
    return chain


@dataclass(frozen=True)
class DriveCheck:
    joint: int
    speed_used: float  # fraction of the API limit
    torque_used: float  # fraction of the URDF effort


def steps_from_rad(q: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(q) / joint_rad_per_step()).astype(np.int64)
