"""Simulated deformation forecasts and work-frame orientation review. No machine outputs."""

# SPDX-License-Identifier: Apache-2.0
from itertools import groupby

import numpy as np

from .metric import GRID
from .spatial import matrix, unit


def drift(samples):
    """Fit three historical displacement readings. Reserve a fourth for checking the estimate."""
    data = matrix(samples, (4, 3))
    if not np.array_equal(data[:, 0], [-6, -4, -2, 0]):
        raise ValueError("deformation times")
    velocity = (data[2, 1:] - data[0, 1:]) / 4
    predicted = data[0, 1:] + (data[:, 0:1] + 6) * velocity
    if np.max(abs(velocity)) > 0.006 or np.max(abs(predicted - data[:, 1:])) > 0.002:
        raise ValueError("unreliable deformation reference")
    # Opposite 0.4 µm endpoint errors across a four-second baseline.
    return np.where(abs(velocity) <= 0.0002, 0.0, velocity)


def project(row, arrival, velocity):
    delta = matrix(velocity, (2,)) * (arrival - row["capture_s"])
    if not np.isfinite(arrival) or arrival <= row["ready_s"] or np.max(abs(delta)) > 0.15:
        raise ValueError("deformation forecast limit")
    goal = matrix(row["target"], (2,)) + delta
    if np.any(abs(goal - [290, 100]) > [4, 2]):
        raise ValueError("projected target outside fixture")
    return goal, delta


def shoulder(frames):
    slopes = []
    edges = abs(GRID) > 5.3
    for frame in frames:
        if frame["height_um"] is None:
            continue
        z = matrix(frame["height_um"], GRID.shape) * 0.001
        if np.max(abs(z)) > 7.5:
            continue
        m, b = np.polyfit(GRID[edges], z[edges], 1)
        if abs(m) < 0.08 and np.max(abs(m * GRID[edges] + b - z[edges])) < 0.035:
            slopes.append(m)
    if len(slopes) < 3 or np.ptp(slopes) > 0.005:
        raise ValueError("shoulder disagreement")
    return float(np.median(slopes))


def frames_for_section(points, slopes):
    """Right-handed seam frames from a measured 3-D path and transverse shoulder slopes."""
    if len(points) < 5:
        raise ValueError("short path")
    path = matrix(points, (len(points), 3))
    slope = matrix(slopes, (len(points),))
    step = np.diff(path, axis=0)
    if not np.all(step[:, 0] == 1) or np.any(abs(step[:, 1:]) > [0.5, 0.3]) or np.max(abs(slope)) > 0.08:
        raise ValueError("invalid section")
    tangent = unit(np.gradient(path, axis=0))
    across = np.column_stack([np.zeros(len(path)), np.ones(len(path)), slope])
    normal = unit(np.cross(tangent, across))
    lateral = unit(np.cross(normal, tangent))
    rotation = np.stack([tangent, lateral, normal], axis=2)
    if np.min(np.linalg.det(rotation)) < 0.999999 or np.min(normal[:, 2]) < 0.95:
        raise ValueError("orientation outside study")
    return rotation


def orientations(goals, rows):
    """Preview only. Never take a finite difference across a missing seam."""
    for section, (_, group) in enumerate(groupby(enumerate(goals), lambda x: x[1][0] - x[0]), 1):
        segment = [g for _, g in group]
        path = [[143 + i, y, z] for i, _, y, z, *_ in segment]
        slopes = [shoulder(rows[i]["frames"]) for i, *_ in segment]
        rotation = frames_for_section(path, slopes)
        for k, ((i, arrival, *rest), xyz, r) in enumerate(zip(segment, path, rotation, strict=True)):
            if rows[segment[min(k + 1, len(segment) - 1)][0]]["ready_ns"] >= arrival * 1e9:
                raise ValueError("late orientation support")
            tilt = np.rad2deg(np.arccos(np.clip(r[2, 2], -1, 1)))
            # A scanner fixed on a hypothetical rotating head would no
            # longer observe the point 60 mm ahead on the machine X axis.
            shift = (r - np.eye(3)) @ [60, 0, 0]
            yield [section, i, *np.round([*xyz, *r[:, 2], tilt, np.linalg.norm(shift), *rest[2:]], 7)]
