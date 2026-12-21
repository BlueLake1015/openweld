"""Trajectories: speed profiles and IK tracking along straight TCP lines.

A straight TCP line is only executable if one continuous IK branch covers
it.  Numerical IK seeded from the previous sample (what the PAROL6 Python
API and most controllers do) silently jumps to another branch near a wrist
singularity or a joint limit; :func:`track_linear` detects that so the
planner can choose a different torch spin or layout *before* the robot
tries it.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .robot_model import SerialChain
from .spatial import interp_T, matrix_to_rotvec


def trapezoid_s(t: float, L: float, v: float, a: float) -> tuple[float, float]:
    """Rest-to-rest trapezoidal profile: (distance at time t, total time).

    Accelerate at ``a`` to ``v``, cruise, decelerate.  If L < v^2/a the
    profile is triangular and never reaches ``v``."""
    if L <= 0:
        return 0.0, 0.0
    ta = v / a
    if a * ta * ta >= L:
        ta = np.sqrt(L / a)
        T = 2 * ta
        vp = a * ta
    else:
        T = L / v + ta
        vp = v
    t = min(max(t, 0.0), T)
    if t < ta:
        s = 0.5 * a * t * t
    elif t <= T - ta:
        s = 0.5 * a * ta * ta + vp * (t - ta)
    else:
        td = T - t
        s = L - 0.5 * a * td * td
    return float(min(s, L)), float(T)


@dataclass
class Tracked:
    ok: bool
    q: np.ndarray  # (N, dof)
    s: np.ndarray  # path parameter in [0, 1]
    reason: str = ""
    max_pos_err_m: float = 0.0


def track_linear(
    chain: SerialChain,
    q0: np.ndarray,
    T0: np.ndarray,
    T1: np.ndarray,
    max_step_m: float = 0.002,
    max_step_rad: float = 0.02,
    flip_rad: float = 0.25,
    pos_tol_m: float = 2e-5,
) -> Tracked:
    """Follow the straight line T0 -> T1 with warm-started IK."""
    L = float(np.linalg.norm(T1[:3, 3] - T0[:3, 3]))
    ang = float(np.linalg.norm(matrix_to_rotvec(T0[:3, :3].T @ T1[:3, :3])))
    n = max(2, int(np.ceil(max(L / max_step_m, ang / max_step_rad))) + 1)
    ss = np.linspace(0.0, 1.0, n)
    q = np.asarray(q0, dtype=float)
    qs = []
    worst = 0.0
    for s in ss:
        r = chain.ik(interp_T(T0, T1, s), q)
        worst = max(worst, r.pos_err)
        if r.pos_err > pos_tol_m:
            return Tracked(False, np.array(qs), ss[: len(qs)], f"IK failed at s={s:.3f} (err {r.pos_err*1e3:.3f} mm)", worst)
        if qs and np.max(np.abs(r.q - q)) > flip_rad:
            j = int(np.argmax(np.abs(r.q - q)))
            return Tracked(False, np.array(qs), ss[: len(qs)], f"branch flip at s={s:.3f} (J{j+1} jumps {np.degrees(abs(r.q[j]-q[j])):.1f} deg)", worst)
        q = r.q
        qs.append(q)
    return Tracked(True, np.array(qs), ss, "", worst)


def joint_rates(qs: np.ndarray, ts: np.ndarray) -> np.ndarray:
    """Finite-difference joint velocities (rad/s), shape (N-1, dof)."""
    return np.diff(qs, axis=0) / np.diff(ts)[:, None]


def time_linear(L: float, v: float, a: float, n: int) -> np.ndarray:
    """Times at which a trapezoidal move reaches n evenly spaced fractions."""
    _, T = trapezoid_s(0.0, L, v, a)
    tt = np.linspace(0, T, 4000)
    ss = np.array([trapezoid_s(t, L, v, a)[0] for t in tt]) / max(L, 1e-12)
    return np.interp(np.linspace(0, 1, n), ss, tt)
