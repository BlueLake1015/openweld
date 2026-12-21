"""Joint-load check with MuJoCo on the project's own PAROL6 dynamic model.

The vendored MJCF (Source Robotics robot_descriptions v3.1.0) carries
identified masses, inertias, armature, damping and friction.  We attach the
torch tool as a rigid body at the flange, apply the residual cable force,
and run inverse dynamics (``mj_inverse``) along a recorded joint trajectory
to get the torque every joint must deliver.  Those torques are compared with

* the URDF/MJCF effort limits (the project's own numbers), and
* the motor holding torque x gear ratio, derated to 50 % because a stepper's
  torque falls with speed and a stepper that is overloaded loses steps
  silently (PAROL6 has no encoders).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..models import parol6
from ..tool import TorchTool

# Usable fraction of (motor holding torque x gear ratio).  A stepper's
# pull-out torque falls with speed; near standstill it is close to the
# holding torque.  We allow 70 % at low joint speed falling linearly to 40 %
# at the Python API's joint speed limit, keeping >= 30 % margin everywhere
# because an overloaded open-loop stepper loses steps silently.
DERATE_LOW_SPEED = 0.70
DERATE_MAX_SPEED = 0.40


def derate(joint_speed_fraction: np.ndarray) -> np.ndarray:
    f = np.clip(np.abs(joint_speed_fraction), 0.0, 1.0)
    return DERATE_LOW_SPEED - (DERATE_LOW_SPEED - DERATE_MAX_SPEED) * f


STEPPER_DERATE = DERATE_LOW_SPEED  # static checks


@dataclass
class LoadReport:
    t: np.ndarray
    tau: np.ndarray  # (N, 6) required joint torque, N m
    effort_limit: np.ndarray  # (6,)
    motor_limit: np.ndarray  # (6,) derated motor torque x ratio
    peak: np.ndarray  # (6,) max |tau|
    utilisation: np.ndarray  # peak / min(effort, motor_limit)

    def ok(self, max_util: float = 1.0) -> bool:
        return bool(np.all(self.utilisation <= max_util))


def build_model(tool: TorchTool):
    import mujoco

    spec = mujoco.MjSpec.from_file(str(parol6.MJCF_DYN_PATH))
    mount = spec.body("tool_mount")
    # body frame = flange frame; the COM is given explicitly as the inertial
    # position (setting both 'pos' and an implicit inertial would apply the
    # offset twice)
    body = mount.add_body(name="torch")
    body.explicitinertial = True
    body.mass = tool.mass_kg
    body.ipos = tool.com_flange_m.tolist()
    # treat the tool as a 60 mm x 60 mm x 140 mm box for its rotational inertia
    a, b, c = 0.06, 0.06, 0.14
    m = tool.mass_kg
    body.inertia = [m * (b * b + c * c) / 12, m * (a * a + c * c) / 12, m * (a * a + b * b) / 12]
    body.add_site(name="cable_attach", pos=tool.cable_attach_flange_m.tolist())
    model = spec.compile()
    return model


def joint_loads(
    t: np.ndarray,
    q: np.ndarray,
    tool: TorchTool | None = None,
    cable_force_base: np.ndarray | None = None,
    smooth: int = 5,
) -> LoadReport:
    """Inverse dynamics along a joint trajectory sampled at times ``t``.

    Velocities/accelerations come from finite differences (after a short
    moving-average to avoid amplifying sampling noise)."""
    import mujoco

    tool = tool or TorchTool()
    model = build_model(tool)
    data = mujoco.MjData(model)
    t = np.asarray(t, dtype=float)
    q = np.asarray(q, dtype=float)
    if smooth > 1 and len(q) > smooth:
        k = np.ones(smooth) / smooth
        qs = np.column_stack([np.convolve(q[:, j], k, mode="same") for j in range(q.shape[1])])
        qs[: smooth // 2] = q[: smooth // 2]
        qs[-(smooth // 2) :] = q[-(smooth // 2) :]
    else:
        qs = q
    qd = np.gradient(qs, t, axis=0)
    qdd = np.gradient(qd, t, axis=0)
    if cable_force_base is None:
        cable_force_base = np.array([0.0, 0.0, -tool.cable_force_n])  # worst case: pulls down
    cable_force_base = np.asarray(cable_force_base, dtype=float)
    # inverse dynamics without the soft-constraint solver; joint dry friction
    # (frictionloss) is added explicitly below, always against the motor
    model.opt.disableflags |= mujoco.mjtDisableBit.mjDSBL_CONSTRAINT
    site = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, "cable_attach")
    jacp = np.zeros((3, model.nv))
    fric = model.dof_frictionloss.copy()
    tau = np.zeros_like(q)
    for i in range(len(t)):
        data.qpos[:] = q[i]
        data.qvel[:] = qd[i]
        data.qacc[:] = qdd[i]
        mujoco.mj_inverse(model, data)
        tau_i = data.qfrc_inverse.copy()  # = M qacc + bias - passive(damping)
        # the cable pulls on the robot: the motors must cancel J^T F
        mujoco.mj_jacSite(model, data, jacp, None, site)
        tau_i -= jacp.T @ cable_force_base
        # dry friction opposes motion; at rest assume the worst-case sign
        sgn = np.where(np.abs(qd[i]) > 1e-4, np.sign(qd[i]), np.sign(tau_i))
        tau[i] = tau_i + fric * sgn
    effort = np.array([model.actuator_forcerange[j, 1] for j in range(6)])
    vfrac = np.abs(qd) / parol6.max_joint_speed()[None, :]
    limit_t = np.minimum(effort[None, :], parol6.rated_joint_torque()[None, :] * derate(vfrac))
    util_t = np.abs(tau) / limit_t
    motor = parol6.rated_joint_torque() * derate(vfrac.max(axis=0))
    peak = np.max(np.abs(tau), axis=0)
    util = util_t.max(axis=0)
    return LoadReport(t, tau, effort, motor, peak, util)


def static_loads(q: np.ndarray, tool: TorchTool | None = None, cable_force_base=None) -> np.ndarray:
    """Gravity + cable torques at one configuration (MuJoCo)."""
    q = np.asarray(q, dtype=float)
    rep = joint_loads(np.array([0.0, 0.01, 0.02]), np.vstack([q, q, q]), tool, cable_force_base, smooth=1)
    return rep.tau[1]
