"""Experimental pairing of optical heights and simulated encoder transitions."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json

from .datum import coordinates
from .registration import AXES
from .shadow import natural
from .synchronization import LEAD, RESIDUAL, select

SCHEMA = "openweld.moving.250hz.paired.v1"
TICKS = 5000
NS = 200


def signature(frame):
    # Comparison for accidental substitutions in the fixture, not authentication.
    items = [frame[k] for k in ("run_id", "clock", "serial", "id", "capture_ns", "height_um")]
    return hashlib.sha256(json.dumps(items, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def counts(record):
    return tuple(record["counts"][a] for a in AXES)


def forecast(start, finish):
    """Integer count crossings along a single planned linear millisecond."""
    if len(start) != 4 or len(finish) != 4:
        raise ValueError("axis count")
    result = []
    for a, b in zip(start, finish, strict=True):
        if type(a) != int or type(b) != int or abs(a - b) > 27:
            raise ValueError("invalid planned displacement")
        n = abs(a - b)
        result.extend(((2 * k + 1) * TICKS + 2 * n - 1) // (2 * n) for k in range(n))
    return result


def decide(index, ms, start, finish, source_tick, previous_error):
    base = ms * TICKS
    target = base + TICKS // 2
    delay = target - LEAD - source_tick
    edges = forecast(start, finish)

    def distance(t):
        # The next segment cannot contribute an edge near this midpoint.
        return min((abs(t - base - edge) for edge in edges), default=TICKS // 2)

    return select(index, target, delay, previous_error, source_tick + 250, distance)


def latched(start, finish, offset):
    """Signed integer position at one exposure, with halfway ties away from the segment start."""
    result = []
    for a, b in zip(start, finish, strict=True):
        steps = (2 * offset * abs(b - a) + TICKS) // (2 * TICKS)
        result.append(a + steps if b >= a else a - steps)
    return result


class Pairing:
    """Check all receipts before allowing a burst into the existing geometric reviewer."""

    def __init__(self, header):
        survey = header["survey"]
        if survey["first_exposure_id"] != 100 or survey["clock"] != "model-ms":
            raise ValueError("paired fixture identity")
        # These absolute check sites belong to the simulation fixture. They
        # are independent of the fitted offset and of the observed seam.
        for obs, expected in zip(
            header["datum"]["check"], ((288, 288, 101.5), (292, 292, 99)), strict=True
        ):
            if max(abs(x - y) for x, y in zip(coordinates(obs), expected, strict=True)) > 0.002:
                raise ValueError("fixture check disagrees")
        self.joint = header.get("joint")
        self.last = None
        self.rows = []
        self.clearance = TICKS
        self.peak = 0

    def verify(self, frame, receipt):
        if not isinstance(receipt, dict) or not receipt:
            raise ValueError("missing receipt")
        tick, rem = divmod(frame["capture_ns"], NS)
        ms, offset = divmod(tick, TICKS)
        a, b = frame["before"], frame["after"]
        index = len(self.rows)
        if (
            rem
            or ms >= 40000
            or receipt.get("joint") != self.joint
            or a["sequence"] != ms
            or a["time_ns"] != ms * 1_000_000
            or b["time_ns"] != (ms + 1) * 1_000_000
            or (index == 0 and ms != 0)
            or natural(receipt.get("id")) != frame["id"]
            or natural(receipt.get("tick")) != tick
            or receipt.get("run_id") != frame["run_id"]
            or natural(receipt.get("tag")) != frame["id"] % 32
            or receipt.get("payload") != signature(frame)
        ):
            raise ValueError("optical receipt mismatch")
        if index % 5:
            error = tick - self.last - 20000
            if abs(error) > 50:
                raise ValueError("paired burst cadence")
            self.peak = max(self.peak, abs(error))
        elif index and not 995000 <= tick - self.rows[-5][0] <= 3005000:
            raise ValueError("paired station cadence")
        start, finish = counts(a), counts(b)
        pair = natural(receipt.get("source_tick"))
        sample = ms * TICKS + TICKS // 2 - LEAD
        if natural(receipt.get("pair_tick")) != sample or abs(pair - sample) > 1 + sample * 0.0001:
            raise ValueError("clock correlation")
        plan = decide(index, ms, start, finish, pair, self.previous_error if index else 0)
        if (
            natural(receipt.get("request")) != plan.request
            or abs(tick - plan.nominal - plan.phase) > RESIDUAL
        ):
            raise ValueError("trigger residual")
        gap = min((abs(offset - edge) for edge in forecast(start, finish)), default=TICKS // 2)
        actual = receipt.get("counts")
        if (
            gap <= 1
            or not isinstance(actual, list)
            or any(type(v) != int for v in actual)
            or actual != latched(start, finish, offset)
        ):
            raise ValueError("encoder latch mismatch")
        if index == 0:
            self.origin = start
        self.rows.append((tick, frame["id"] % 32, *actual))
        self.clearance = min(self.clearance, gap)
        self.previous_error = tick - plan.nominal
        self.last = tick

    def report(self):
        if len(self.rows) != 475:
            raise ValueError("incomplete exposure pairs")
        return {
            "pairs": len(self.rows),
            "min_gap_ticks": self.clearance,
            "peak_repeat_error_ticks": self.peak,
        }
