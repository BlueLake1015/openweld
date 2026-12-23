"""Review one recorded demand, stop and manual reset. No run permission or I/O."""

import argparse
import csv
import json
import math
from pathlib import Path

FIELDS = ("demand", "reset", "start", "moving", "energized", "laser", "z_held")
LIMITS = {"max_gap_ms", "max_stop_ms", "max_displacement_mm", "settled_ms"}


def review(rows, limits, *, witness_ms=None):
    """If supplied, compare an independent demand time on the same recorded clock."""
    if witness_ms is not None and (
        type(witness_ms) not in (int, float) or not math.isfinite(witness_ms) or witness_ms < 0
    ):
        raise ValueError("invalid independent demand time")
    if set(limits) != LIMITS or any(
        type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in limits.values()
    ):
        raise ValueError("supply positive, independently determined review thresholds")
    if limits["max_gap_ms"] >= min(limits["max_stop_ms"], limits["settled_ms"]):
        raise ValueError("clock too coarse for the specified observation window")
    last = None
    demand_at = None
    stopped_at = None
    reset_at = None
    peak = 0
    before = None
    prev_inactive = True
    prev_demand = False
    resting = None
    anchor = None
    for i, r in enumerate(rows):
        if any(str(r[k]) not in ("0", "1") for k in FIELDS):
            raise ValueError("missing or nonbinary evidence")
        demand, reset, start, moving, arc, laser, held = [int(r[k]) for k in FIELDS]
        t = float(r["time_ms"])
        pos = tuple(float(r[a + "_mm"]) for a in "xyz")
        if t < 0 or not all(math.isfinite(v) for v in (t, *pos)):
            raise ValueError("nonfinite reading")
        if last is not None and not 0 < t - last <= limits["max_gap_ms"]:
            raise ValueError("invalid log clock")
        if i == 0 and demand:
            raise ValueError("no pre-event evidence")
        if start or (reset and demand):
            raise ValueError("start or reset during observation")
        if demand_at is None:
            if reset:
                raise ValueError("reset before demand")
            if demand:
                if prev_inactive:
                    raise ValueError("expected an active pre-event sample")
                # Use the preceding sample for a conservative sampled interval.
                if witness_ms is not None and not last < witness_ms <= t:
                    raise ValueError("independent demand time outside sample bracket")
                demand_at = last
                anchor = before
            else:
                prev_inactive = not (moving or arc or laser)
        if demand_at is not None:
            if demand and not prev_demand and demand_at != last:
                raise ValueError("new stop demand needs a separate trace")
            elapsed = t - demand_at
            peak = max(peak, math.dist(anchor, pos))
            if peak > limits["max_displacement_mm"]:
                raise ValueError("sampled displacement exceeded")
            inactive = not (moving or arc or laser) and bool(held)
            if stopped_at is None:
                if elapsed > limits["max_stop_ms"]:
                    raise ValueError("late response")
                if inactive:
                    stopped_at = t
                    resting = pos
                elif not demand:
                    raise ValueError("demand released before stop")
            elif not inactive or pos != resting:
                raise ValueError("re-energization, movement or restraint loss after indicated stop")
            if reset:
                if stopped_at is None or t - stopped_at < limits["settled_ms"] or reset_at is not None:
                    raise ValueError("early, repeated or stuck reset")
                if prev_demand:
                    raise ValueError("need a distinct release before manual reset")
                reset_at = t
        before = pos
        prev_demand = demand
        last = t
    if reset_at is None or last - reset_at < limits["settled_ms"]:
        raise ValueError("incomplete post-reset interval")
    return {
        "review_only": True,
        "sampled_stop_interval_ms": stopped_at - demand_at,
        "peak_sampled_displacement_mm": peak,
        "recorded_after_reset_ms": last - reset_at,
        "release_authorized": False,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    p.add_argument("criteria", type=Path)
    p.add_argument("--witness-ms", type=float, help="independent demand timestamp on the trace clock")
    a = p.parse_args()
    try:
        with a.trace.open() as f:
            print(
                json.dumps(
                    review(
                        csv.DictReader(f), json.loads(a.criteria.read_text()), witness_ms=a.witness_ms
                    ),
                    indent=2,
                )
            )
    except (OSError, ValueError, TypeError, KeyError) as exc:
        p.error(str(exc))
