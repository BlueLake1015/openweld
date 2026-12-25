"""Plan simulated five-shot reservations and delay optical decisions until section review."""

# SPDX-License-Identifier: Apache-2.0
import itertools
import math
from dataclasses import dataclass

from .synchronization import CLEARANCE, CLOSE, COUNT, SHIFT, TimingHold, anchor
from .zero_gap import Observation

# One tick of edge error and three ticks of paired-clock error leave seven
# ticks at the recorder. Keep the existing absolute and interval guards too.
CLOCK = 3
WIDTH = 2 * SHIFT + 1
ALL = (1 << WIDTH) - 1
ORDER = sorted(range(-SHIFT, SHIFT + 1), key=abs)


def slots(index, edges):
    """Bit i represents a permissible phase of i - SHIFT sampler ticks."""
    t = anchor(index)
    mask = ALL
    if len(edges) != 4:
        raise TimingHold("axis count")
    for axis in edges:
        if (
            len(axis) < 2
            or any(type(v) != int for v in axis)
            or axis[0] > t - 50
            or axis[-1] < t + 310
            or any(b - a < 5 for a, b in itertools.pairwise(axis))
        ):
            raise TimingHold("edge coverage")
        for edge in axis:
            for center in (t, t + CLOSE) if index == COUNT - 1 else (t,):
                bit = SHIFT + edge - center
                lo = max(0, bit - CLEARANCE + 1)
                hi = min(WIDTH, bit + CLEARANCE)
                if lo < hi:
                    mask &= ~(((1 << (hi - lo)) - 1) << lo)
    return mask


def plan_burst(start, windows):
    """Backward reachability followed by nearest feasible choices, no measured future edges."""
    if type(start) != int or not 0 <= start < COUNT or start % 5 or len(windows) != 5:
        raise TimingHold("burst identity")
    possible = [slots(start + i, w) for i, w in enumerate(windows)]
    # A prior capture can be up to CLOCK ticks off its planned phase.
    step = SHIFT - CLOCK
    for i in range(3, -1, -1):
        after = possible[i + 1]
        reachable = 0
        while after:
            bit = (after & -after).bit_length() - 1
            lo, hi = max(0, bit - step), min(WIDTH, bit + step + 1)
            reachable |= ((1 << (hi - lo)) - 1) << lo
            if reachable == ALL:
                break
            after &= after - 1
        possible[i] &= reachable
    if not possible[0]:
        raise TimingHold("no burst")
    phases = []
    for mask in possible:
        phase = next(
            p for p in ORDER if (mask >> (p + SHIFT)) & 1 and (not phases or abs(p - phases[-1]) <= step)
        )
        phases.append(phase)
    return tuple(phases)


@dataclass(frozen=True)
class Section:
    outcome: str
    ready: float
    positions: tuple


def confirm_section(records, first, last, arrival):
    """Withhold a whole contiguous follow section if the track broke after startup."""
    if (
        type(first) != int
        or type(last) != int
        or not 0 <= first <= last - 3 < 92
        or len(records) != last - first + 1
        or type(arrival) not in (int, float)
        or not math.isfinite(arrival)
    ):
        raise ValueError("section range")
    previous = -1
    for i, r in enumerate(records, first):
        if (
            not isinstance(r, Observation)
            or type(r.station) != int
            or r.station != i
            or not math.isfinite(r.stamp)
            or not math.isfinite(r.ready)
            or r.stamp < 0
            or not previous < r.stamp <= r.ready <= r.stamp + 0.1000001
        ):
            raise ValueError("section receipt")
        previous = r.ready
    if previous >= arrival:
        return Section("late", previous, ())
    if any(r.state != "confirming" or r.point is not None for r in records[:3]):
        return Section("startup", previous, ())
    group = records[3].section
    if (
        type(group) != int
        or group < 1
        or any(
            r.state != "tracked"
            or r.section != group
            or r.point is None
            or len(r.point) != 2
            or not all(math.isfinite(a) for a in r.point)
            for r in records[3:]
        )
    ):
        return Section("discontinuity", previous, ())
    return Section("continuous", previous, tuple(records[3:]))
