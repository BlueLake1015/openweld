"""Offline geometry only. Rigid calibration and registered profile bursts on arbitrary paths."""

# SPDX-License-Identifier: Apache-2.0
import math
from itertools import pairwise

import numpy as np

from .metric import feature, scalar

FIELD = np.linspace(-12, 12, 1201)


def matrix(value, shape):
    a = np.asarray(value, dtype=float)
    if a.shape != shape or not np.isfinite(a).all():
        raise ValueError("invalid numeric data")
    return a


def rigid(value):
    m = matrix(value, (4, 4))
    r = m[:3, :3]
    if (
        np.max(abs(r.T @ r - np.eye(3))) > 1e-6
        or abs(np.linalg.det(r) - 1) > 1e-6
        or not np.array_equal(m[3], [0, 0, 0, 1])
    ):
        raise ValueError("expected right-handed rigid pose")
    return m


def calibrate(data):
    """Fit sensor XYZ to tool XYZ. The reference targets must be in the tool frame."""
    if (
        data["schema"] != "openweld.fiducials.v1"
        or not isinstance(data["serial"], str)
        or not data["serial"].strip()
    ):
        raise ValueError("unidentified calibration")
    sets = []
    for key, minimum in (("fit", 6), ("check", 3)):
        rows = data[key]
        if not minimum <= len(rows) <= 1000:
            raise ValueError("fiducial count")
        points = matrix(rows, (len(rows), 6))
        sets.append((points[:, :3], points[:, 3:]))
    a, b = sets[0]
    coordinates = np.vstack([u for u, _ in sets])
    if len(np.unique(coordinates.round(5), axis=0)) != len(coordinates):
        raise ValueError("repeated fiducial")
    a0 = a.mean(axis=0)
    b0 = b.mean(axis=0)
    u, s, vt = np.linalg.svd((a - a0).T @ (b - b0))
    if s[1] < 1 or s[1] < 0.02 * s[0]:
        raise ValueError("poor calibration spread")
    rotation = vt.T @ np.diag([1, 1, np.linalg.det(vt.T @ u.T)]) @ u.T
    result = np.eye(4)
    result[:3, :3] = rotation
    result[:3, 3] = b0 - rotation @ a0
    peak = []
    for src, dst in sets:
        err = src @ rotation.T + result[:3, 3] - dst
        peak.append(float(np.linalg.norm(err, axis=1).max()))
    if max(peak) > 0.05:
        raise ValueError("fit or independent check exceeds 0.05 mm")
    return {
        "serial": data["serial"],
        "sensor_to_tool": rigid(result).tolist(),
        "fit_peak_mm": peak[0],
        "check_peak_mm": peak[1],
        "machine_release": False,
    }


def search(values):
    """Use a full-width shoulder check before centering a 12 mm crop on one valley."""
    z = matrix(values, FIELD.shape)
    if max(abs(z)) > 7.5:
        raise ValueError("out of range")
    edge = abs(FIELD) > 10
    m, b = np.polyfit(FIELD[edge], z[edge], 1)
    depth = m * FIELD + b - z
    if abs(m) > 0.08 or np.max(abs(depth[edge])) > 0.06:
        raise ValueError("unreliable shoulders")
    smooth = np.median(
        np.lib.stride_tricks.sliding_window_view(np.pad(depth, 2, mode="edge"), 5), axis=1
    )
    runs = np.flatnonzero(np.diff(np.r_[False, smooth > 0.15, False]))
    if len(runs) != 2 or smooth.min() < -0.09 or np.count_nonzero(abs(depth - smooth) > 0.1) > 3:
        raise ValueError("ambiguous seam or obstruction")
    center = int(np.argmax(smooth))
    if not 300 <= center <= 900:
        raise ValueError("outside search")
    pos = feature("groove", z[center - 300 : center + 301])
    if pos is None:
        raise ValueError("no groove")
    y, h = pos
    return np.array([FIELD[center] + y, h, m * (FIELD[center] + y) + b - h])


def consensus(burst):
    """Require two independent registered profiles to agree. No interpolation across stations."""
    if len(burst) != 3:
        raise ValueError("three exposures required")
    detections = []
    for profile in burst:
        try:
            detections.append(search(profile))
        except ValueError:
            continue
    if len(detections) < 2:
        raise ValueError("profile loss")
    middle = np.median(detections, axis=0)
    good = [v for v in detections if np.all(abs(v - middle) <= [0.035, 0.035, 0.05])]
    if len(good) < 2:
        raise ValueError("profile disagreement")
    return np.median(good, axis=0), len(good)


def unit(v):
    lengths = np.linalg.norm(v, axis=1)
    if np.min(lengths) < 1e-6:
        raise ValueError("degenerate frame")
    return v / lengths[:, None]


def reconstruct(job):
    if job["schema"] != "openweld.spatial.v1":
        raise ValueError("unknown geometry file")
    fit = calibrate(job["calibration"])
    mount = rigid(fit["sensor_to_tool"])
    poses, points, support, depth = [], [], [], []
    last = -1
    if not 5 <= len(job["stations"]) <= 1000:
        raise ValueError("invalid station count")
    for i, row in enumerate(job["stations"]):
        t = scalar(row["time_s"])
        if (
            row["serial"] != fit["serial"]
            or type(row["id"]) != int
            or row["id"] != i
            or t < 0
            or t <= last
            or (i and t - last > 0.5)
        ):
            raise ValueError("station identity or clock")
        last = t
        transform = rigid(row["tool_to_work"]) @ mount
        (y, z, d), n = consensus(row["burst"])
        points.append((transform @ [0, y, z, 1])[:3])
        poses.append(transform[:3, 2])
        support.append(n)
        depth.append(d)
    points = np.array(points)
    steps = np.diff(points, axis=0)
    lengths = np.linalg.norm(steps, axis=1)
    if min(lengths) < 0.1 or max(lengths) > 2:
        raise ValueError("discontinuous path")
    forward = unit(steps)
    if np.min(np.sum(forward[:-1] * forward[1:], axis=1)) < 0.90:
        raise ValueError("sharp reversal")
    tangent = unit(np.gradient(points, axis=0))
    lateral = unit(np.cross(poses, tangent))
    normal = unit(np.cross(tangent, lateral))
    if (
        np.min(np.sum(normal * poses, axis=1)) < 0.95
        or np.min(np.sum(lateral[:-1] * lateral[1:], axis=1)) < 0.90
    ):
        raise ValueError("inconsistent approach directions")
    arc = np.r_[0, np.cumsum(lengths)]
    # Equal arc-length stations. The third axis represents an assumed surface normal.
    dist = np.linspace(0, arc[-1], 1 + math.ceil(arc[-1]))

    def interp(arr):
        return np.column_stack([np.interp(dist, arc, col) for col in arr.T])

    path = interp(points)
    side = unit(interp(lateral))
    along = unit(np.cross(side, interp(normal)))
    up = unit(np.cross(along, side))
    frame = np.stack([along, side, up], axis=2)
    if np.min(np.linalg.det(frame)) < 0.99999:
        raise ValueError("orientation discontinuity")
    d = np.interp(dist, arc, depth)
    lift = np.clip(0.35 * d, 0.2, 0.7)
    layers = [path, path - 0.55 * side + lift[:, None] * up, path + 0.55 * side + lift[:, None] * up]
    links = []
    for before, after in pairwise(layers):
        links.append(
            np.vstack([before[-1], before[-1] + 4 * up[-1], after[::-1] + 4 * up[::-1], after[0]])
            .round(6)
            .tolist()
        )
    return {
        "schema": "openweld.spatial.review.v1",
        "machine_release": False,
        "simulation_only": True,
        "requires_orientation_review": True,
        "calibration": fit,
        "support": support,
        "roots_mm": points.round(6).tolist(),
        "arc_mm": dist.round(6).tolist(),
        "frames": frame.round(8).tolist(),
        "layers_mm": [v.round(6).tolist() for v in layers],
        "return_previews_mm": links,
        "relative_fill_index": (d / 1.5).round(5).tolist(),
    }
