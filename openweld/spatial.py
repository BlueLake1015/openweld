"""Rigid-body math: rotations, homogeneous transforms, interpolation.

Conventions used throughout OpenWeld
-------------------------------------
* SI units internally: metres, radians, seconds, kilograms, newtons.
  Conversions to millimetres / degrees happen only at I/O boundaries
  (robot adapters, job files, reports).
* A *pose* is a 4x4 homogeneous transform ``T`` (numpy array).  ``T_a_b`` is
  the pose of frame *b* expressed in frame *a*, so ``p_a = T_a_b @ p_b`` and
  ``T_a_c = T_a_b @ T_b_c``.
* ``rpy`` (roll, pitch, yaw) follows the URDF convention: fixed-axis X, then
  Y, then Z, i.e. ``R = Rz(yaw) @ Ry(pitch) @ Rx(roll)``.
* ``xyz_intrinsic`` angles follow ``R = Rx(a) @ Ry(b) @ Rz(c)``; this is the
  convention of the PAROL6 Python API poses (see docs/learn/04-kinematics.md).
"""
from __future__ import annotations

import numpy as np

ArrayLike = np.ndarray


def rot_x(a: float) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def rot_y(a: float) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def rot_z(a: float) -> np.ndarray:
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rpy_to_matrix(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """URDF fixed-axis roll/pitch/yaw -> rotation matrix (Rz @ Ry @ Rx)."""
    return rot_z(yaw) @ rot_y(pitch) @ rot_x(roll)


def matrix_to_rpy(R: np.ndarray) -> np.ndarray:
    """Inverse of :func:`rpy_to_matrix`. Returns (roll, pitch, yaw)."""
    sy = -R[2, 0]
    sy = float(np.clip(sy, -1.0, 1.0))
    pitch = np.arcsin(sy)
    if abs(np.cos(pitch)) > 1e-9:
        roll = np.arctan2(R[2, 1], R[2, 2])
        yaw = np.arctan2(R[1, 0], R[0, 0])
    else:  # gimbal lock: roll and yaw share one axis; put it all in roll
        yaw = 0.0
        roll = np.arctan2(-R[1, 2], R[1, 1])
    return np.array([roll, pitch, yaw])


def xyz_intrinsic_to_matrix(a: float, b: float, c: float) -> np.ndarray:
    """Intrinsic X-Y-Z Euler angles -> rotation (Rx(a) @ Ry(b) @ Rz(c))."""
    return rot_x(a) @ rot_y(b) @ rot_z(c)


def matrix_to_xyz_intrinsic(R: np.ndarray) -> np.ndarray:
    """Inverse of :func:`xyz_intrinsic_to_matrix`. Returns (a, b, c)."""
    sb = float(np.clip(R[0, 2], -1.0, 1.0))
    b = np.arcsin(sb)
    if abs(np.cos(b)) > 1e-9:
        a = np.arctan2(-R[1, 2], R[2, 2])
        c = np.arctan2(-R[0, 1], R[0, 0])
    else:  # gimbal lock
        c = 0.0
        a = np.arctan2(R[2, 1], R[1, 1])
    return np.array([a, b, c])


def make_T(R: np.ndarray | None = None, p: ArrayLike | None = None) -> np.ndarray:
    T = np.eye(4)
    if R is not None:
        T[:3, :3] = R
    if p is not None:
        T[:3, 3] = np.asarray(p, dtype=float).reshape(3)
    return T


def inv_T(T: np.ndarray) -> np.ndarray:
    """Inverse of a rigid transform (cheaper and better conditioned than inv)."""
    R = T[:3, :3]
    p = T[:3, 3]
    Ti = np.eye(4)
    Ti[:3, :3] = R.T
    Ti[:3, 3] = -R.T @ p
    return Ti


def axis_angle_to_matrix(axis: ArrayLike, angle: float) -> np.ndarray:
    """Rodrigues' formula."""
    k = np.asarray(axis, dtype=float)
    n = np.linalg.norm(k)
    if n < 1e-15:
        return np.eye(3)
    k = k / n
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(angle) * K + (1 - np.cos(angle)) * (K @ K)


def matrix_to_rotvec(R: np.ndarray) -> np.ndarray:
    """Rotation matrix -> rotation vector (axis * angle), robust near 0 and pi."""
    cos_t = (np.trace(R) - 1.0) / 2.0
    cos_t = float(np.clip(cos_t, -1.0, 1.0))
    theta = np.arccos(cos_t)
    if theta < 1e-9:
        # first-order: R ~ I + [w]x
        return 0.5 * np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    if np.pi - theta < 1e-6:
        # axis from the symmetric part: R = 2 k k^T - I
        M = (R + np.eye(3)) / 2.0
        k = np.sqrt(np.clip(np.diag(M), 0.0, None))
        i = int(np.argmax(k))
        k[i] = np.sqrt(M[i, i])
        for j in range(3):
            if j != i:
                k[j] = M[i, j] / k[i]
        k /= np.linalg.norm(k)
        return k * theta
    w = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return w * theta / (2.0 * np.sin(theta))


def rotation_angle(R: np.ndarray) -> float:
    """Magnitude (rad) of a rotation."""
    return float(np.linalg.norm(matrix_to_rotvec(R)))


def pose_error(T_target: np.ndarray, T_actual: np.ndarray) -> np.ndarray:
    """6-vector error [dp; dtheta] in the base frame (target minus actual).

    Used by the IK solver and in path-accuracy reports.
    """
    dp = T_target[:3, 3] - T_actual[:3, 3]
    dR = T_target[:3, :3] @ T_actual[:3, :3].T
    return np.concatenate([dp, matrix_to_rotvec(dR)])


def slerp_R(R0: np.ndarray, R1: np.ndarray, s: float) -> np.ndarray:
    """Spherical interpolation between two rotations, s in [0, 1]."""
    w = matrix_to_rotvec(R0.T @ R1)
    return R0 @ axis_angle_to_matrix(w, np.linalg.norm(w) * s) if np.linalg.norm(w) > 0 else R0.copy()


def interp_T(T0: np.ndarray, T1: np.ndarray, s: float) -> np.ndarray:
    """Straight-line position + slerp orientation interpolation."""
    return make_T(slerp_R(T0[:3, :3], T1[:3, :3], s), (1 - s) * T0[:3, 3] + s * T1[:3, 3])


def skew(v: ArrayLike) -> np.ndarray:
    v = np.asarray(v, dtype=float)
    return np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])


def frame_from_z_x(z_axis: ArrayLike, x_hint: ArrayLike, origin: ArrayLike) -> np.ndarray:
    """Build a right-handed frame whose Z is ``z_axis`` and whose X is as close
    as possible to ``x_hint`` (Gram-Schmidt)."""
    z = np.asarray(z_axis, dtype=float)
    z = z / np.linalg.norm(z)
    x = np.asarray(x_hint, dtype=float)
    x = x - np.dot(x, z) * z
    nx = np.linalg.norm(x)
    if nx < 1e-9:
        raise ValueError("x_hint is parallel to z_axis")
    x = x / nx
    y = np.cross(z, x)
    return make_T(np.column_stack([x, y, z]), origin)


def kabsch(P: np.ndarray, Q: np.ndarray) -> np.ndarray:
    """Best-fit rigid transform T with Q ~ R P + t (least squares, no scale).

    P, Q: (N, 3) arrays of corresponding points, N >= 3 and not collinear.
    Returns T (4x4) such that ``Q_i ~ T @ [P_i, 1]``.
    """
    P = np.asarray(P, dtype=float)
    Q = np.asarray(Q, dtype=float)
    if P.shape != Q.shape or P.shape[0] < 3:
        raise ValueError("need >= 3 corresponding points")
    cp, cq = P.mean(axis=0), Q.mean(axis=0)
    H = (P - cp).T @ (Q - cq)
    U, _, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    return make_T(R, cq - R @ cp)
