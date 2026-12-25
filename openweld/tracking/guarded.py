"""Experimental causal checks for the virtual 250 Hz fixture. No device I/O."""

# SPDX-License-Identifier: Apache-2.0
import itertools
import math
from dataclasses import dataclass

import numpy as np

from .forecast import forecast
from .preview import drift, project
from .spatial import matrix
from .synchronization import COUNT, LEAD, TimingHold, anchor, select


def select_drift(row, arrival, history, witness):
    """Choose acceleration only when constant velocity cannot explain the survey."""
    goal, delta = forecast(row, arrival, history, witness)
    v = drift(history)
    if not len(witness):
        return goal, delta, (False, False)
    # Intersect the interval allowed by each observation with the independent
    # pre-pass velocity interval. Use all prior readings, not later stations.
    data = np.asarray(witness)
    t = data[:, :1]
    tol = 0.000401
    lo = np.maximum(v - 0.000201, ((data[:, 1:] - tol) / t).max(axis=0))
    hi = np.minimum(v + 0.000201, ((data[:, 1:] + tol) / t).min(axis=0))
    curved = lo > hi
    linear = np.clip(v, lo, hi)
    blended = np.where(curved, delta / (arrival - row["capture_s"]), linear)
    return *project(row, arrival, blended), tuple(map(bool, curved))


def line_witness(candidate, readings):
    """Independent co-registered lateral readings may veto, never create, a position."""
    values = matrix(readings, (3,))
    if np.max(abs(values - 290)) > 4 or np.ptp(values) > 0.004:
        raise ValueError("unreliable line witness")
    if candidate is None:
        return None
    y, z = matrix(candidate, (2,))
    if abs(y - 290) > 4 or abs(z - 100) > 2:
        raise ValueError("line outside fixture")
    return candidate if max(abs(values - y)) <= 0.004 else None


@dataclass(frozen=True)
class Height:
    strip: int
    stamp_ms: int
    top_mm: float


class StripGuard:
    """Check a receipt against precomputed clearance limits before the next simulated leg."""

    def __init__(self, limits, forecast_mm):
        self.limits = matrix(limits, (234,)).copy()
        self.plan = matrix(forecast_mm, (234,)).copy()
        if np.any(self.limits < self.plan) or np.any(self.plan <= 0):
            raise ValueError("invalid strip budget")
        self.count = 0
        self.last = -1
        self.failure = None

    def observe(self, item, now_ms):
        if self.failure or self.count >= 234:
            raise ValueError("closed strip review")
        self.failure = "identity"
        i = self.count
        if not isinstance(item, Height) or type(item.strip) != int or item.strip != i:
            raise ValueError(self.failure)
        self.failure = "timing"
        if (
            type(item.stamp_ms) != int
            or type(now_ms) != int
            or not self.last < item.stamp_ms <= now_ms
            or now_ms - item.stamp_ms > 40
        ):
            raise ValueError(self.failure)
        self.failure = "measurement"
        if (
            type(item.top_mm) not in (int, float)
            or not math.isfinite(item.top_mm)
            or not 0 < item.top_mm < 10
        ):
            raise ValueError(self.failure)
        upper = item.top_mm + 0.025
        self.failure = "clearance"
        if upper > self.limits[i]:
            raise ValueError(self.failure)
        self.failure = "profile change"
        if abs(item.top_mm - self.plan[i]) > 0.20:
            raise ValueError(self.failure)
        self.last = now_ms
        self.count += 1
        self.failure = None
        return self.limits[i] - upper

    def finish(self):
        if self.failure or self.count != 234:
            self.failure = self.failure or "incomplete"
            raise ValueError(self.failure)


def reserve(index, source_tick, prior_error, edges):
    """Edge lists from a hypothetical motion plan, before applying clock and encoder noise."""
    if (
        type(index) != int
        or not 0 <= index < COUNT
        or type(source_tick) != int
        or source_tick < 0
        or type(prior_error) != int
        or abs(prior_error) > 50
    ):
        raise TimingHold("reservation")
    t = anchor(index)
    if len(edges) != 4 or any(
        len(axis) < 2
        or axis[0] > t - 50
        or axis[-1] < t + 310
        or any(type(a) != int for a in axis)
        or any(b - a < 5 for a, b in itertools.pairwise(axis))
        for axis in edges
    ):
        raise TimingHold("edge coverage")

    def distance(tick):
        # Eleven ticks cover seven required, one encoder tick and three predicted clock ticks.
        return min(abs(tick - e) for axis in edges for e in axis)

    return select(
        index,
        t,
        t - LEAD - source_tick,
        prior_error,
        source_tick + 250,
        distance,
        closing=index == COUNT - 1,
    )


class RiseReview:
    """One outstanding height prediction at a time. A fault closes the virtual pass."""

    def __init__(self, budget, reserve):
        self.budget = matrix(budget, (234,)).copy()
        if not 0 <= reserve <= 0.20 or np.any(self.budget <= 0):
            raise ValueError("invalid rise budget")
        self.reserve = reserve
        self.pending = None
        self.count = 0
        self.failure = None

    def before(self, index, base, increment):
        if self.failure:
            raise ValueError("closed rise review")
        self.failure = "sequence"
        if type(index) != int or index != self.count or index >= 234 or self.pending is not None:
            raise ValueError(self.failure)
        self.failure = "survey missing"
        if base is None or not math.isfinite(base) or base < 0 or (index < 78) != (base == 0):
            raise ValueError(self.failure)
        self.failure = "height budget"
        if increment is None or not 0 < increment < 10:
            raise ValueError(self.failure)
        upper = base + 0.025 + increment
        if upper + self.reserve > self.budget[index]:
            raise ValueError(self.failure)
        self.pending = upper
        self.failure = None

    def after(self, index, measured):
        if self.failure:
            raise ValueError("closed rise review")
        self.failure = "sequence"
        if type(index) != int or index != self.count or self.pending is None:
            raise ValueError(self.failure)
        self.failure = "rise exceeded"
        if not 0 < measured <= self.pending:
            raise ValueError(self.failure)
        self.pending = None
        self.count += 1
        self.failure = None
