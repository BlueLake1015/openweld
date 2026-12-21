"""Tool centre point (TCP) calibration by the pivot method.

Put the tungsten tip into a conical dimple and, without moving the tip,
record the controller's flange pose in N >= 4 clearly different torch
orientations.  For every pose i:

    R_i @ t + p_i = b

t = tip position in the flange frame (unknown, 3 values)
b = dimple position in the robot base frame (unknown, 3 values)
(R_i, p_i) = flange orientation and position reported by the controller.

Stacking [R_i  -I] [t; b] = -p_i gives 3N equations in 6 unknowns, solved by
linear least squares.  Because the flange poses come from the controller's
own kinematic model, the result is the TCP *in the controller's flange
frame* -- which is exactly what the controller needs, whatever its model
gets wrong elsewhere (the PAROL6 Python API and the v3.1 model disagree by
13.5 mm about where the flange is; pivot calibration makes that moot).

Worked example and exercises: docs/learn/06-calibration.md.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..spatial import matrix_to_rotvec


@dataclass
class PivotResult:
    tip_in_flange: np.ndarray  # m
    pivot_in_base: np.ndarray  # m
    residuals: np.ndarray  # per-pose tip position error (m)
    rms: float  # m
    max_err: float  # m
    condition: float  # condition number of the stacked system
    min_tilt_deg: float  # smallest angle between any two orientations

    # Acceptance.  The residual is NOT only seating error: the controller's
    # kinematic model is wrong by a different amount in every orientation, and
    # the pivot fit absorbs that.  On a printed PAROL6 the calibration Monte
    # Carlo gives RMS p95 ~0.6 mm (docs/results/simulated_results.md), so a
    # 0.1 mm limit would reject good data.  That error does not reach the weld
    # because the work frame is touched in the weld orientation, where it is
    # common to calibration and weld (docs/learn/06-calibration.md).
    RMS_LIMIT_M = 0.75e-3
    MAX_LIMIT_M = 1.5e-3
    RMS_GOOD_M = 0.3e-3

    @property
    def ok(self) -> bool:
        """Accept: RMS <= 0.75 mm, worst <= 1.5 mm, well-conditioned."""
        return self.rms <= self.RMS_LIMIT_M and self.max_err <= self.MAX_LIMIT_M and self.condition < 50

    @property
    def quality(self) -> str:
        if not self.ok:
            return "REJECT"
        return "GOOD" if self.rms <= self.RMS_GOOD_M else "ACCEPTABLE (kinematic error dominated)"


def pivot_calibration(flange_poses: list[np.ndarray]) -> PivotResult:
    n = len(flange_poses)
    if n < 4:
        raise ValueError("pivot calibration needs at least 4 poses")
    A = np.zeros((3 * n, 6))
    y = np.zeros(3 * n)
    for i, T in enumerate(flange_poses):
        A[3 * i : 3 * i + 3, :3] = T[:3, :3]
        A[3 * i : 3 * i + 3, 3:] = -np.eye(3)
        y[3 * i : 3 * i + 3] = -T[:3, 3]
    x, *_ = np.linalg.lstsq(A, y, rcond=None)
    t, b = x[:3], x[3:]
    res = np.array([np.linalg.norm(T[:3, :3] @ t + T[:3, 3] - b) for T in flange_poses])
    tilts = [
        np.degrees(np.linalg.norm(matrix_to_rotvec(flange_poses[i][:3, :3].T @ flange_poses[j][:3, :3])))
        for i in range(n)
        for j in range(i + 1, n)
    ]
    return PivotResult(t, b, res, float(np.sqrt(np.mean(res**2))), float(res.max()), float(np.linalg.cond(A)), float(min(tilts)))


def touch_latency(h_slow: float, v_slow: float, h_fast: float, v_fast: float) -> float:
    """Estimate the stop latency of a touch search from two searches on the
    same surface at two speeds.  Overshoot = v * latency, so

        h_slow - h_fast = (v_fast - v_slow) * latency

    (h = measured surface height along the search direction's opposite, so a
    larger overshoot gives a lower h).  Returns latency in seconds."""
    if v_fast <= v_slow:
        raise ValueError("v_fast must exceed v_slow")
    return (h_slow - h_fast) / (v_fast - v_slow)


def compensate_overshoot(p_contact: np.ndarray, direction: np.ndarray, speed: float, latency: float) -> np.ndarray:
    """Move a recorded contact point back along the search direction by the
    distance travelled during the stop latency."""
    d = np.asarray(direction, dtype=float)
    return np.asarray(p_contact, dtype=float) - d / np.linalg.norm(d) * speed * latency
