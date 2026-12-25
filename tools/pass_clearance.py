"""Plan and independently recheck simulated M92 three-layer clearance. No machine output."""

# SPDX-License-Identifier: Apache-2.0
from itertools import pairwise

import numpy as np

from tools.buildup import HALF_WIDTH, clearance
from tools.m92_motion import CENTER, HIGH, HOME, LOW, assembly

TOP = 97.0
TARGET = 0.5
MAX_LIFT = 2.5


class Blocked(ValueError):
    """No proposal within the study bounds."""


def head():
    model = assembly()
    ids = np.flatnonzero(model.groups == "head")
    return [model.names[i] for i in ids], (model.boxes[ids] - CENTER).round(5)


def fixtures(*, clamp_travel=0.0, post=None):
    """Enclose both fixed clamps and the whole hypothetical inward stroke of bar 1."""
    model = assembly()
    ids = np.flatnonzero(model.groups == "fixture")
    names = [model.names[i] for i in ids]
    boxes = model.boxes[ids].round(5)
    if not np.isfinite(clamp_travel) or not 0 <= clamp_travel <= 40:
        raise ValueError("invalid clamp stroke")
    boxes[names.index("F13-bar-1"), 1, 1] += clamp_travel
    if not all(boxes[names.index(f"coupon-{j}"), 1, 2] == TOP for j in (0, 1)):
        raise ValueError("plate datum")
    if post is not None:
        if not np.isfinite(post) or not TOP < post < 200:
            raise ValueError("post height")
        names.append("test-post")
        boxes = np.concatenate([boxes, [[[107, 287, TOP], [113, 293, post]]]])
    return names, boxes.reshape(-1, 6)[:, [0, 1, 3, 4, 5]]


def validate(route):
    expected = [["home", 0, 0]]
    for layer in (1, 2, 3):
        for section, count in ((1, 38), (2, 40)):
            expected.extend(
                [
                    [kind, layer, section]
                    for kind in ("transfer", "approach", *(["track"] * count), "retract")
                ]
            )
    expected.append(["return", 0, 0])
    if len(route) != len(expected) or any(
        len(row) != 6 or row[:3] != tag or type(row[1]) != int or type(row[2]) != int
        for row, tag in zip(route, expected, strict=True)
    ):
        raise ValueError("incomplete or misordered pass")
    pts = np.array([r[3:] for r in route], float)
    if (
        not np.isfinite(pts).all()
        or np.any(pts < LOW)
        or np.any(pts > HIGH)
        or not np.all(pts[[0, -1]] == HOME)
    ):
        raise ValueError("travel or home")
    for i, (a, b) in enumerate(pairwise(pts), 1):
        kind = route[i][0]
        if kind == "track" and not (0 < b[0] - a[0] <= 1.1 and abs(b[1] - a[1]) <= 0.5):
            raise ValueError("broken strip")
        if kind in ("approach", "retract") and not np.array_equal(a[:2], b[:2]):
            raise ValueError("diagonal entry")
        if kind in ("track", "approach") and b[2] >= HOME[2]:
            raise ValueError("invalid work height")
        if kind in ("retract", "transfer", "return") and b[2] != HOME[2]:
            raise ValueError("transfer height")
    return pts


def obstacles(route, tops, fixture, xy, z):
    """Build absolute material columns with an activation leg per completed strip."""
    levels = np.asarray(tops, float)
    if (
        levels.shape != (234,)
        or not np.isfinite(levels).all()
        or np.any(levels <= 0)
        or np.any(np.diff(levels.reshape(3, 78), axis=0) <= 0)
    ):
        raise ValueError("expected three increasing strip surveys")
    if not np.isfinite([xy, z]).all() or xy < 0 or z < 0:
        raise ValueError("invalid tolerance")
    ids = np.array([i for i, row in enumerate(route) if row[0] == "track"])
    if len(ids) != len(levels):
        raise ValueError("missing material")
    a = np.array([route[i - 1][3:5] for i in ids])
    b = np.array([route[i][3:5] for i in ids])
    strips = np.column_stack(
        [
            a[:, 0],
            np.minimum(a[:, 1], b[:, 1]) - HALF_WIDTH,
            b[:, 0],
            np.maximum(a[:, 1], b[:, 1]) + HALF_WIDTH,
            TOP + levels,
        ]
    )
    names, boxes = fixture
    if (
        len(names) != len(boxes)
        or boxes.shape[1:] != (5,)
        or not np.isfinite(boxes).all()
        or np.any(boxes[:, :2] >= boxes[:, 2:4])
    ):
        raise ValueError("invalid fixture")
    columns = np.vstack([boxes, strips]) + [-xy, -xy, xy, xy, z]
    return [*names, *(f"strip-{i}" for i in ids)], columns, np.r_[np.zeros(len(boxes), int), ids]


def floors(points, parts, columns, completed):
    """Conservative height floor from the full swept XY rectangle of every head body."""
    levels = []
    for leg, (a, b) in enumerate(pairwise(points), 1):
        area = columns[completed < leg]
        low = np.minimum(a[:2], b[:2]) + parts[:, 0, :2]
        high = np.maximum(a[:2], b[:2]) + parts[:, 1, :2]
        overlap = ((high[:, None, :] >= area[:, :2]) & (low[:, None, :] <= area[:, 2:4])).all(axis=2)
        need = area[:, 4] - parts[:, None, 0, 2] + TARGET
        levels.append(float(np.where(overlap, need, -np.inf).max(initial=-np.inf)))
    return np.array(levels)


def adapt(route, tops, fixture, *, xy=0.25, z=0.2, during=False):
    points = validate(route)
    _, parts = head()
    _, columns, complete = obstacles(route, tops, fixture, xy, z)
    # Optionally reserve the entire new strip from the start of its forming leg.
    floor = floors(points, parts, columns, complete - int(during))
    need = np.maximum(np.r_[-np.inf, floor], np.r_[floor, -np.inf])
    lift = np.maximum(0, need - points[:, 2])
    transfer = np.array([r[0] in ("home", "transfer", "return", "retract") for r in route])
    # Spread the lift along each trace without lowering either endpoint below its floor.
    for seq in (range(1, len(route)), range(len(route) - 2, -1, -1)):
        for i in seq:
            j = i - seq.step
            if not transfer[i] and not transfer[j]:
                lift[i] = max(lift[i], lift[j] - 0.05 * np.linalg.norm(points[i, :2] - points[j, :2]))
    if np.max(lift[~transfer]) > MAX_LIFT or np.max((points[:, 2] + lift)[~transfer]) >= HOME[2]:
        raise Blocked("tracking lift")
    plane = HOME[2] + max(lift[transfer])
    if plane > HIGH[2]:
        raise Blocked("transfer ceiling")
    lift[transfer] = plane - HOME[2]
    adjusted = [[*row[:5], float(row[5] + dz)] for row, dz in zip(route, lift, strict=True)]
    if plane > HOME[2]:
        # Keep the original home. Vertical departure and arrival precede any XY travel.
        adjusted[0][0] = "depart"
        adjusted[-1][0] = "arrive"
        adjusted = [route[0].copy(), *adjusted, route[-1].copy()]
    return adjusted


def inspect_route(route, tops, fixture, *, xy=0.0, z=0.0, during=False):
    """Independent parametric XY overlap, including vertical legs and the gate at home."""
    pts = np.array([p[3:] for p in route], float)
    if np.any(pts < LOW) or np.any(pts > HIGH) or not np.isfinite(pts).all():
        raise ValueError("invalid positions")
    names, parts = head()
    labels, columns, complete = obstacles(route, tops, fixture, xy, z)
    groups = {
        "head": np.arange(len(parts)),
        "scanner": np.array([i for i, name in enumerate(names) if name.startswith("S1-MB25")]),
    }
    records = []
    for leg, (a, b) in enumerate(pairwise(pts), 1):
        m = np.flatnonzero(complete <= leg if during else complete < leg)
        for group, indices in groups.items():
            hit = clearance(a, b, parts[indices], columns[m])
            if hit is None:
                continue
            gap, i, j, u, n = hit
            records.append(
                {
                    "group": group,
                    "leg": leg,
                    "action": route[leg][0],
                    "layer": route[leg][1],
                    "part": names[indices[i]],
                    "obstacle": labels[m[j]],
                    "gap": round(gap, 7),
                    "fraction": round(u, 7),
                    "nonpositive": n,
                }
            )
    if not records:
        raise ValueError("no overlapping geometry")
    return records


def propose(route, tops, fixture, *, xy=0.25, z=0.2, during=False):
    result = adapt(route, tops, fixture, xy=xy, z=z, during=during)
    review = inspect_route(result, tops, fixture, xy=xy, z=z, during=during)
    if min(r["gap"] for r in review) < TARGET:
        raise Blocked("independent clearance")
    return result, review
