"""Audit an independent four-axis Pico recording against a shadow follow pass."""

from .metric import scalar
from .recorder import fit_axis
from .shadow import natural

AXES = ("X", "Y1", "Y2", "Z")


def reference_period(survey):
    """Fit the gate and a closing reference only. Hold out two interior edges."""
    start = natural(survey["gate_ns"])
    clock = survey["clock"]
    if (
        not isinstance(clock, dict)
        or clock["schema"] != "openweld.clock.v1"
        or clock["run_id"] != survey["run_id"]
        or clock["serial"] != survey["serial"]
        or not isinstance(clock["instrument"], str)
        or not clock["instrument"].strip()
        or len(clock["checks"]) != 2
    ):
        raise ValueError("unmatched clock reference")
    ticks, stop = map(natural, clock["closing"])
    if not 3000000 <= ticks <= 4000000 or abs(stop - start - ticks * 10000) > 2 * ticks:
        raise ValueError("reference period outside study")
    period = (stop - start) / ticks
    for (tick, stamp), low, high in zip(clock["checks"], (0.2, 0.6), (0.4, 0.8), strict=True):
        if (
            not low * ticks <= natural(tick) <= high * ticks
            or abs(natural(stamp) - start - period * tick) > 20000
        ):
            raise ValueError("independent clock check failed")
    return period, ticks


def compare(stream, review, survey):
    if (
        review["schema"] != "openweld.metric.review.v1"
        or review["observation_only"] is not True
        or review["run_id"] != survey["run_id"]
        or review["config"]["calibration"]["serial"] != survey["serial"]
        or len(review["follow"]) != 95
    ):
        raise ValueError("unmatched recording")
    if next(stream, "").strip() != "OWLAT1,100000,95":
        raise ValueError("incomplete or faulted latch")
    gauges = [fit_axis(**survey["gauges"][axis]) for axis in AXES]
    if any(abs(abs(g.mm_per_count) - 0.001) > 0.000005 for g in gauges):
        raise ValueError("expected nominal one micrometre counts")
    start_ns = natural(survey["gate_ns"])
    period, limit = reference_period(survey) if "clock" in survey else (10000, 4000000)
    first = natural(survey["first_exposure_id"])
    peak = [0.0] * 4
    peak_us = 0
    last = None
    for i, rec in enumerate(review["follow"]):
        w = rec["witness"]
        index, tick, tag, *counts = map(int, next(stream, "").strip().split(","))
        if (
            index != i
            or not 1 <= tick < limit
            or len(counts) != 4
            or tag != ((first + i) & 31)
            or natural(w["exposure_id"]) != first + i
            or w["serial"] != survey["serial"]
            or w["schema"] != "openweld.witness.v1"
            or w["run_id"] != survey["run_id"]
            or natural(w["id"]) != i
            or natural(rec["id"]) != i
            or w["valid"] is not True
        ):
            raise ValueError(f"exposure association at {i}")
        if last:
            dt = tick - last[0]
            if not 31333 <= dt <= 35334 or any(
                abs(c - o) > dt for c, o in zip(counts, last[1], strict=True)
            ):
                raise ValueError("impossible sample interval")
        if any(abs(c) > tick for c in counts):
            raise ValueError("impossible displacement from gate")
        last = tick, counts
        delta = abs(natural(w["capture_ns"]) - start_ns - tick * period) / 1000
        if delta > 100:
            raise ValueError(f"exposure time disagreement at {i}")
        peak_us = max(peak_us, delta)
        measured = [g.position(c) for g, c in zip(gauges, counts, strict=True)]
        if abs(measured[1] - measured[2]) > 0.05:
            raise ValueError("Y skew")
        for j, key in enumerate(("x_mm", "y1_mm", "y2_mm", "z_mm")):
            error = abs(measured[j] - scalar(w[key]))
            if error > 0.025:
                raise ValueError(f"{AXES[j]} disagreement at {i}")
            peak[j] = max(peak[j], error)
    if next(stream, "").strip() != "END,95" or any(s.strip() for s in stream):
        raise ValueError("bad latch trailer")
    report = {
        "observation_only": True,
        "pairs": 95,
        "peak_us": peak_us,
        "peak_mm": dict(zip(AXES, peak, strict=True)),
        "run_id": review["run_id"],
        "full_id_source": "external anchor and witness",
        "machine_release": False,
    }
    if "clock" in survey:
        report["reference_period_ns"] = period
        report["reference_instrument"] = survey["clock"]["instrument"]
    return report
