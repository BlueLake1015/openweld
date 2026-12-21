"""Rigid-body math and the PAROL6 kinematic model.

Expected results are stated in docs/learn/04-kinematics.md, so a learner
can run these tests and compare."""
import numpy as np
import pytest

from openweld import spatial as S
from openweld.models import parol6

RNG = np.random.default_rng(42)


def rand_R():
    return S.axis_angle_to_matrix(RNG.normal(size=3), RNG.uniform(0, np.pi))


def test_rpy_roundtrip():
    for _ in range(200):
        r = RNG.uniform([-np.pi, -1.5, -np.pi], [np.pi, 1.5, np.pi])
        assert np.allclose(S.matrix_to_rpy(S.rpy_to_matrix(*r)), r, atol=1e-9)


def test_xyz_intrinsic_roundtrip_and_convention():
    for _ in range(200):
        a = RNG.uniform([-np.pi, -1.5, -np.pi], [np.pi, 1.5, np.pi])
        R = S.xyz_intrinsic_to_matrix(*a)
        assert np.allclose(R, S.rot_x(a[0]) @ S.rot_y(a[1]) @ S.rot_z(a[2]))
        assert np.allclose(S.matrix_to_xyz_intrinsic(R), a, atol=1e-9)


def test_rotvec_roundtrip_including_pi():
    for ang in (0.0, 1e-12, 0.3, np.pi - 1e-9, np.pi):
        ax = RNG.normal(size=3)
        ax /= np.linalg.norm(ax)
        R = S.axis_angle_to_matrix(ax, ang)
        R2 = S.axis_angle_to_matrix(S.matrix_to_rotvec(R), np.linalg.norm(S.matrix_to_rotvec(R)))
        assert np.allclose(R, R2, atol=1e-6)


def test_inverse_transform():
    T = S.make_T(rand_R(), RNG.normal(size=3))
    assert np.allclose(T @ S.inv_T(T), np.eye(4))


def test_kabsch_recovers_rigid_motion():
    P = RNG.normal(size=(10, 3))
    T = S.make_T(rand_R(), RNG.normal(size=3))
    Q = (T @ np.c_[P, np.ones(10)].T).T[:, :3]
    assert np.allclose(S.kabsch(P, Q), T, atol=1e-9)


# ------------------------------------------------------------- PAROL6 model
def test_parol6_drive_data_matches_docs():
    # docs/03-technical-data/drives-and-ratios.md: steps per joint turn
    steps_per_turn = 6400 * parol6.GEAR_RATIO
    assert np.allclose(steps_per_turn, [40960, 128000, 115810, 25600, 25600, 64000], rtol=1e-4)
    # docs/03-technical-data/specifications.md: Python API max speeds, deg/s
    assert np.allclose(np.degrees(parol6.max_joint_speed()), [132, 70, 99, 141, 141, 152], atol=1.0)


def test_fk_dimensions_at_zero_pose():
    # docs/03-technical-data/kinematics.md: a1=110.5, a2=23.42, a3=180,
    # a4=43.5, a5=177, a6=50.5 (flange).  At q=0 the flange points along +X:
    # x = a2 + a4 + a5 + a6 = 294.42?  No - a3 is vertical at q=0 and a4 is
    # the elbow offset: x = a2 + a5 + a6, z = a1 + a3 + a4.
    ch = parol6.load()
    T = ch.fk(np.zeros(6))
    assert T[:3, 3] * 1000 == pytest.approx([23.42 + 177.0 + 50.5, 0.0, 110.5 + 180.0 + 43.5], abs=0.01)
    assert np.allclose(T[:3, 2], [1, 0, 0], atol=1e-9)  # flange Z points forward


def test_fk_matches_mujoco_model():
    mujoco = pytest.importorskip("mujoco")
    m = mujoco.MjModel.from_xml_path(str(parol6.MJCF_DYN_PATH))
    d = mujoco.MjData(m)
    ch = parol6.load()
    bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "flange")
    worst = 0.0
    for _ in range(200):
        q = RNG.uniform(ch.lower, ch.upper)
        d.qpos[:] = q
        mujoco.mj_kinematics(m, d)
        worst = max(worst, np.linalg.norm(ch.fk(q)[:3, 3] - d.xpos[bid]))
    assert worst < 10e-6  # 10 micrometres (MJCF quaternions are rounded to 6 digits)


def test_jacobian_matches_finite_differences():
    ch = parol6.load()
    q = parol6.Q_STANDBY + 0.1
    J = ch.jacobian(q)
    eps = 1e-7
    for i in range(6):
        dq = np.zeros(6)
        dq[i] = eps
        dT = (ch.fk(q + dq)[:3, 3] - ch.fk(q - dq)[:3, 3]) / (2 * eps)
        assert np.allclose(J[:3, i], dT, atol=1e-6)


def test_ik_roundtrip_random_reachable_poses():
    ch = parol6.load()
    ok = 0
    for _ in range(50):
        q_true = RNG.uniform(ch.lower * 0.6, ch.upper * 0.6)
        T = ch.fk(q_true)
        r = ch.ik(T, q_true + RNG.normal(scale=0.15, size=6))
        if r.success:
            ok += 1
            assert np.allclose(ch.fk(r.q), T, atol=1e-5)
    assert ok >= 45  # local solver from a nearby seed


def test_gravity_torques_match_mujoco():
    pytest.importorskip("mujoco")
    from openweld.sim.dynamics import build_model, static_loads
    from openweld.tool import TorchTool

    tool = TorchTool()
    ch = parol6.load(tool.T_flange_tcp)
    fr = build_model(tool).dof_frictionloss
    Rft, pft = tool.T_flange_tcp[:3, :3], tool.T_flange_tcp[:3, 3]
    F = np.array([0.4, -0.8, -3.0])
    for _ in range(20):
        q = RNG.uniform(ch.lower, ch.upper)
        tm = static_loads(q, tool, F)
        tj = ch.gravity_torques(q, tool.mass_kg, Rft.T @ (tool.com_flange_m - pft), F, Rft.T @ (tool.cable_attach_flange_m - pft))
        assert np.allclose(tm - fr * np.sign(tm), tj, atol=5e-3)
