"""Fast distances from points to parts, for cables that move through the whole machine.

Extrusions, rails and flat panels count as boxes, which is stricter. Other parts become a
cloud of surface points at most 2 mm apart. The 0.3 mm this can hide is taken off.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import itertools
import math

import numpy as np
from scipy.spatial import cKDTree

from .part import bounds

SPACING = 2.0
STEP = 6.0  # mm between checked positions
_CLOUDS: dict = {}


def surface_points(shape) -> np.ndarray:
    vertices, triangles = shape.tessellate(0.3, 0.4)
    v = np.array([p.toTuple() for p in vertices])
    t = v[np.array(triangles)]
    out = [v]
    size = np.linalg.norm(t - np.roll(t, 1, axis=1), axis=2).max(axis=1)
    for n in np.unique(np.ceil(size / SPACING).astype(int)):
        if n < 2:
            continue
        i, j = np.array([(i, j) for i in range(n + 1) for j in range(n + 1 - i)]).T / n
        some = t[np.ceil(size / SPACING).astype(int) == n]
        out.append((some[:, None, 0] * (1 - i - j)[None, :, None] + some[:, None, 1] * i[None, :, None] + some[:, None, 2] * j[None, :, None]).reshape(-1, 3))
    return np.unique(np.concatenate(out).round(1), axis=0)


def box_distance(points, b) -> np.ndarray:
    b = np.asarray(b)
    return np.linalg.norm(np.maximum(0, np.maximum(b[:3] - points, points - b[3:])), axis=1)


def is_box(item) -> bool:
    from .check import boxy

    if boxy(item) or "Back Plate" in item.ref:
        return True
    b = np.array(bounds(item.shape))
    size = b[3:] - b[:3]
    return size.min() < 3 and size.max() > 400  # panels


def _body(item):
    """A box, or a search tree over the surface points."""
    key = id(item.shape)
    if key not in _CLOUDS:
        _CLOUDS[key] = (item, bounds(item.shape) if is_box(item) else cKDTree(surface_points(item.shape)))
    return _CLOUDS[key][1]


def shell(item, move, around, gap) -> np.ndarray:
    """Surface points of a moved item that lie inside the box `around` plus `gap`."""
    body = _body(item)
    lo, hi = np.asarray(around[:3]) - gap - 1, np.asarray(around[3:]) + gap + 1
    if isinstance(body, tuple):
        a, b = np.maximum(np.array(body[:3]) + move, lo), np.minimum(np.array(body[3:]) + move, hi)
        if (a > b).any():
            return np.empty((0, 3))
        return np.array(list(itertools.product(*(np.linspace(p, q, math.ceil((q - p) / 5) + 1) for p, q in zip(a, b, strict=True)))))
    pts = body.data + move
    return pts[((pts > lo) & (pts < hi)).all(axis=1)]


def distance(points, item) -> np.ndarray:
    """From points in the item's own frame to its surface."""
    body = _body(item)
    if isinstance(body, tuple):
        return box_distance(points, body)
    return np.maximum(0, body.query(points)[0] - 0.3)


def closest(points, group, item, span, limit):
    """Smallest distance below `limit` between points carried by `group` and an item, over the travel.

    Returns (distance, wire tip position) or None.
    """
    b = np.array(bounds(item.shape))
    moves = []
    for k, axis in enumerate("XYZ"):
        way = (axis in group) - (axis in item.group)
        lo, hi = sorted((way * span[k][0], way * span[k][1])) if way else (0.0, 0.0)
        near = (points[:, k] + hi > b[k] - limit) & (points[:, k] + lo < b[k + 3] + limit)
        points = points[near]
        if not len(points):
            return None
        if not way:
            moves.append([0.0])
            continue
        lo = max(lo, b[k] - limit - points[:, k].max())
        hi = min(hi, b[k + 3] + limit - points[:, k].min())
        moves.append(np.linspace(lo, hi, max(2, math.ceil((hi - lo) / STEP) + 1)) if hi > lo else [lo])
    best = None
    for z, y in itertools.product(moves[2], moves[1]):
        # All X positions at once
        q = points + np.array([0, y, z])
        q = q[((q[:, 1:] > b[1:3] - limit) & (q[:, 1:] < b[4:] + limit)).all(axis=1)]
        if not len(q):
            continue
        xs = np.asarray(moves[0], float)
        many = (q[None] + np.stack([xs, 0 * xs, 0 * xs], axis=1)[:, None]).reshape(-1, 3)
        d = np.full(len(many), np.inf)
        close = box_distance(many, b) < limit
        if not close.any():
            continue
        d[close] = distance(many[close], item)
        i = int(d.argmin())
        if d[i] < limit and (best is None or d[i] < best[0]):
            x = xs[i // len(q)]
            sign = [-1 if axis in item.group and axis not in group else 1 for axis in "XYZ"]
            best = (float(d[i]), tuple(round(float(s * v), 1) for s, v in zip(sign, (x, y, z), strict=True)))
    return best
