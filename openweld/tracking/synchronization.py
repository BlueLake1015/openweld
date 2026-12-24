"""Causal exposure timing experiment in 5 MHz sample ticks. Simulation only."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from itertools import pairwise

from .edge import COUNT, RATE

LEAD = 2000
RESIDUAL = 7
SHIFT = 50 - RESIDUAL
EDGE_ERROR = 2
CLEARANCE = 2 + RESIDUAL + EDGE_ERROR
HISTORY = 6
CLOSE = 257


def anchor(index):
    """Fixed reference independent of all earlier adjustments."""
    return 10000 + index // 5 * 1250000 + index % 5 * 20000


@dataclass(frozen=True)
class Decision:
    index: int
    nominal: int
    phase: int
    delay: int
    predicted_gap: int

    @property
    def request(self):
        return self.nominal + self.phase - self.delay


class TimingHold(ValueError):
    """The simulated source must abandon this pass."""


def recent_period(times, cutoff):
    # Five intervals with endpoint jitter of up to one tick each recover
    # a constant integer period by rounding. Changes can invalidate this model.
    if len(times) != HISTORY or any(type(t) != int or not 10 < t <= cutoff for t in times):
        raise TimingHold("history")
    period = (times[-1] - times[0] + 2) // 5
    if period < 5 or any(b - a < 5 or abs(b - a - period) > EDGE_ERROR for a, b in pairwise(times)):
        raise TimingHold("unstable")
    if cutoff - times[-1] > period + EDGE_ERROR:
        raise TimingHold("stale")
    return period


def choose(index, histories, delay, previous_error, clock_pair=None, *, lead=LEAD):
    target = anchor(index)
    if lead not in (LEAD, 600):
        raise TimingHold("lead")
    earliest = target - lead + 250
    if clock_pair is not None:
        # Simultaneous (sampler, source) counter values at the decision.
        if (
            not isinstance(clock_pair, tuple)
            or len(clock_pair) != 2
            or any(type(t) != int or not 0 <= t < 40 * RATE for t in clock_pair)
            or clock_pair[0] != target - lead
        ):
            raise TimingHold("clock pair")
        delay = clock_pair[0] - clock_pair[1]
        earliest = clock_pair[1] + 250
    if len(histories) != 4:
        raise TimingHold("history")
    models = [(recent_period(times, target - lead), times[-1]) for times in histories]

    def distance(t):
        return min(abs((t - last + p // 2) % p - p // 2) for p, last in models)

    return select(index, target, delay, previous_error, earliest, distance, closing=index == COUNT - 1)


def select(index, target, delay, previous_error, earliest, distance, *, closing=False):
    """Choose one bounded phase from the supplied transition forecast."""
    # Order candidates by displacement, preferring earlier on a tie.
    for magnitude in range(SHIFT + 1):
        for phase in (-magnitude, magnitude) if magnitude else (0,):
            # Reserve the full residual on both the absolute reference
            # and intra-burst spacing from the actual previous exposure.
            if index % 5 and abs(phase - previous_error) > SHIFT:
                continue
            gap = distance(target + phase)
            if closing and distance(target + phase + CLOSE) < CLEARANCE:
                continue
            if gap >= CLEARANCE:
                item = Decision(index, target, phase, delay, gap)
                if item.request < earliest:
                    raise TimingHold("lead")
                return item
    raise TimingHold("no slot")


class Scheduler:
    """One outstanding request. No fallback after a missing or invalid observation."""

    def __init__(self):
        self.index = 0
        self.delay = 0
        self.previous_error = 0
        self.pending = None
        self.failed = False
        self.paired = None

    def plan(self, histories, *, clock_pair=None, lead=LEAD):
        if self.failed or self.pending is not None or self.index >= COUNT:
            self.failed = True
            raise TimingHold("sequence")
        self.failed = True
        if self.paired is None:
            self.paired = clock_pair is not None
        elif self.paired != (clock_pair is not None):
            raise TimingHold("clock pair")
        self.pending = choose(
            self.index, histories, self.delay, self.previous_error, clock_pair, lead=lead
        )
        self.failed = False
        return self.pending

    def observe(self, index, tick):
        item = self.pending
        if self.failed or item is None or type(index) != int or item.index != index:
            self.failed = True
            raise TimingHold("sequence")
        self.failed = True
        if (
            type(tick) != int
            or not 0 <= tick < 40 * RATE
            or abs(tick - item.nominal - item.phase) > RESIDUAL
        ):
            raise TimingHold("clock")
        self.previous_error = tick - item.nominal
        self.delay = tick - item.request
        self.index += 1
        self.pending = None
        self.failed = False
