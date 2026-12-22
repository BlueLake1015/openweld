"""Model selection and offset geometry for unpowered review of a registered scan."""

# SPDX-License-Identifier: Apache-2.0
import numpy as np

from .metric import GRID, KINDS, baseline_path


def classify(job):
    """Choose one supported model using only the first pass. Do not rank bad fits."""
    matches = []
    for kind in KINDS:
        try:
            baseline_path({**job, "joint": kind})
        except ValueError:
            continue
        matches.append(kind)
    if len(matches) != 1:
        raise ValueError("ambiguous or unsupported first pass")
    return matches[0]


def obstruction(row):
    """Diagnostic hints for rejected scans only. Never substitute a target."""
    z = np.asarray(row["height_mm"], dtype=float)
    if z.shape != GRID.shape or not np.isfinite(z).all():
        return "missing return"
    if np.count_nonzero(abs(z) >= 7.4) >= 4:
        return "possible clipping"
    shoulders = abs(GRID) > 5.3
    fit = np.polyfit(GRID[shoulders], z[shoulders], 1)
    residual = z - np.polyval(fit, GRID)
    if np.max(abs(residual[shoulders])) < 0.05:
        runs = np.flatnonzero(np.diff(np.r_[False, residual > 0.25, False]))
        if len(runs) == 2 and 15 <= runs[1] - runs[0] <= 130 and np.max(abs(GRID[runs - 1])) < 2.5:
            return "raised obstruction / possible tack"
    return "unresolved observation"


def passes(review, offsets=((0, 0), (-0.6, 0.5), (0.6, 0.5))):
    """Reference path and transverse offsets at fixed tool attitude. No process parameters."""
    if review.get("simulation_only") is not True:
        raise ValueError("simulation input required")
    pts = np.array([[r["x_mm"], *r["target_yz_mm"]] for r in review["targets"]], dtype=float)
    if (
        pts.ndim != 2
        or pts.shape[1] != 3
        or not 5 <= len(pts) <= 91
        or not np.isfinite(pts).all()
        or not np.all(np.diff(pts[:, 0]) == 1)
        or np.any(abs(np.diff(pts[:, 1:], axis=0)) > [0.5, 0.3])
    ):
        raise ValueError("invalid pilot path")
    tangent = np.gradient(pts[:, :2], axis=0)
    normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    layers = []
    if not 1 <= len(offsets) <= 5 or tuple(offsets[0]) != (0, 0):
        raise ValueError("expected root first")
    for lateral, rise in offsets:
        if not (abs(lateral) <= 1.5 and 0 <= rise <= 2):
            raise ValueError("unsupported pass offsets")
        path = pts.copy()
        path[:, :2] += normal * lateral
        path[:, 2] += rise
        if (
            np.any(np.diff(path[:, 0]) < 0.5)
            or np.any(abs(path - [190, 290, 100]) > [47, 5, 5])
            or np.any(abs(np.diff(path[:, 1:], axis=0)) > [0.5, 0.3])
        ):
            raise ValueError("offset path outside pilot envelope")
        layers.append({"lateral_mm": lateral, "rise_mm": rise, "xyz_mm": path.round(6).tolist()})
    return layers
