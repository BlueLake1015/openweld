"""Continuous box-overlap intervals for the translated M92 assembly. No machine transport."""

# SPDX-License-Identifier: Apache-2.0
import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from tools.pilot_cabinet import read
from tools.travel_review import (
    BOUNDS,
    CAD,
    CENTER,
    GROUPS,
    layout,
    rail_limits,
    simulator,
)

MODEL = CAD.parent / "m92"
ORIGIN = np.array(json.loads((CAD / "pose.json").read_text())["nominal_tip_mm"])[[0, 2, 1]] * [1, -1, 1]
LOW, HIGH, HOME = simulator("t30.ini")


def pilot(box):
    return np.sort(np.asarray(box).reshape(2, 3)[:, [0, 2, 1]] * [1, -1, 1], axis=0) + CENTER - ORIGIN


def rates(group, ref):
    # Each box face is affine in the corresponding pilot coordinate. The loop
    # bends move at half carriage speed. Y and Z loops have different parents.
    axes = {"cabinet": "", "guard": "", "fixture": "", "head": "XYZ"}
    if group in ("service", "carrier"):
        axis = {"C10-X-loop": "X", "C11-fixed": "X", "C11-moving": "X"}.get(ref, ref[0])
        base = "XY" if axis == "Z" else ""
        rate = np.array([[float(c in base) for c in "XYZ"]] * 2)
        if ref.endswith("-loop"):
            rate[1, "XYZ".index(axis)] = 0.5
        elif ref.endswith("-moving"):
            rate[:, "XYZ".index(axis)] = 1
        elif not ref.endswith(("-tray", "-fixed")):
            raise ValueError("unrecognized service part")
        return rate
    moving = group if group in GROUPS else axes[group]
    return np.array([[float(c in moving) for c in "XYZ"]] * 2)


@dataclass(frozen=True)
class Assembly:
    names: tuple
    groups: np.ndarray
    boxes: np.ndarray
    rates: np.ndarray

    def at(self, xyz):
        return self.boxes + self.rates * (xyz - CENTER)


@lru_cache(maxsize=1)
def assembly():
    rows = read(MODEL / "solids.csv")
    if len(rows) != 1444 or any(int(r["index"]) != i for i, r in enumerate(rows)):
        raise ValueError("M92 assembly inventory")
    boxes = np.array([pilot([float(r[k]) for k in BOUNDS]) for r in rows])
    rates_all = np.array([rates(r["group"], r["ref"]) for r in rows])
    names = tuple(r["ref"] if int(r["body"]) == 1 else f"{r['ref']}/{r['body']}" for r in rows)
    if (
        not np.isfinite(boxes).all()
        or (boxes[:, 0] >= boxes[:, 1]).any()
        or len(set(names)) != len(names)
    ):
        raise ValueError("invalid M92 bounds")
    return Assembly(names, np.array([r["group"] for r in rows]), boxes, rates_all)


def constraints(gap, rate, lo, hi):
    """Clip the feasible travel box by gap + rate * (position - CENTER) >= 0."""
    bound = CENTER - np.divide(gap, rate, out=np.zeros_like(gap), where=rate != 0)
    lo[:] = np.where(rate > 0, np.maximum(lo, bound), lo)
    hi[:] = np.where(rate < 0, np.minimum(hi, bound), hi)
    return ((rate != 0) | (gap >= 0)).all(axis=1)


@lru_cache(maxsize=3)
def candidates(margin=0.0):
    """Only relative motion changes pair status. Positive margin expands each pair once."""
    if not np.isfinite(margin) or margin < -0.0001:
        raise ValueError("invalid box margin")
    model = assembly()
    b, r = model.boxes, model.rates
    near = model.at(LOW)[:, 0]
    far = model.at(HIGH)[:, 1]
    pairs = []
    for i in range(len(b) - 1):
        ids = (
            np.flatnonzero(
                ((near[i] <= far[i + 1 :] + margin) & (near[i + 1 :] <= far[i] + margin)).all(axis=1)
            )
            + i
            + 1
        )
        ids = ids[((r[i, 0] != r[ids, 1]) | (r[i, 1] != r[ids, 0])).any(axis=1)]
        if len(ids):
            pairs.extend((i, j) for j in ids)
    i, j = np.array(pairs).T
    lo = np.tile(LOW, (len(i), 1))
    hi = np.tile(HIGH, (len(i), 1))
    ok = constraints(b[i, 1] - b[j, 0] + margin, r[i, 1] - r[j, 0], lo, hi)
    ok &= constraints(b[j, 1] - b[i, 0] + margin, r[j, 1] - r[i, 0], lo, hi)
    ok &= (lo <= hi).all(axis=1)
    return i[ok], j[ok], lo[ok], hi[ok]


def crossings(points, low, high):
    """First and last fractional times on each leg, including parallel and endpoint cases."""
    a = points[:-1, None, :]
    delta = np.diff(points, axis=0)[:, None, :]
    parallel = delta == 0
    d = np.where(parallel, 1.0, delta)
    x, y = (low - a) / d, (high - a) / d
    enter = np.where(parallel, 0, np.minimum(x, y)).max(axis=2).clip(min=0)
    leave = np.where(parallel, 1, np.maximum(x, y)).min(axis=2).clip(max=1)
    hits = (enter <= leave) & (~parallel | ((low <= a) & (a <= high))).all(axis=2)
    return hits, enter, leave


def sweep(points, margin=-0.0001):
    points = np.asarray(points, float)
    if (
        points.ndim != 2
        or points.shape[1] != 3
        or len(points) < 2
        or not np.isfinite(points).all()
        or np.any(points < LOW)
        or np.any(points > HIGH)
    ):
        raise ValueError("outside M92 study range")
    names = assembly().names
    i, j, lo, hi = candidates(margin)
    hits, enter, leave = crossings(points, lo, hi)
    for k in np.flatnonzero(hits.any(axis=0)):
        legs = np.flatnonzero(hits[:, k])
        a, b = names[i[k]], names[j[k]]
        if b.isdecimal() and not a.isdecimal():
            a, b = b, a
        yield [
            a,
            b,
            int(legs[0]) + 1,
            round(float(enter[legs[0], k]), 7),
            int(legs[-1]) + 1,
            round(float(leave[legs[-1], k]), 7),
            len(legs),
        ]


def rail_margin(points):
    bounds = np.array([r[3:] for r in rail_limits(*layout())])
    return (
        np.minimum(points.min(axis=0) - bounds[:, 0], bounds[:, 1] - points.max(axis=0))
        .round(5)
        .tolist()
    )
