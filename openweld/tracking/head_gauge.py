"""Translation-only fit for the OW-G01 chevron. No automatic calibration changes."""

from math import isfinite
from statistics import mean

from .detectors import locate
from .gantry import Setup

STATIONS = (-48, -40, -32, -24, -16, -8, 8, 16, 24, 32, 40, 48)
HOLD_OUT = (16, 40)
SLOPE = 0.15
APEX = 4.5
HALF_WIDTH = 4.25
DEPTH = 1.5


def root_y(x):
    return APEX - SLOPE * abs(x)


def _number(v):
    if type(v) not in (float, int) or not isfinite(v):
        raise ValueError("invalid calibration coordinate")
    return v


def fit(setup: Setup, frames, datum_x_mm, datum_y_mm):
    if setup.sensor != "groove" or setup.lead_mm not in (30, 60):
        raise ValueError("expected 30 or 60 mm nominal groove setup")
    dx, dy = _number(datum_x_mm), _number(datum_y_mm)
    if not (60 <= dx <= 320 and 24 <= dy <= 556):
        raise ValueError("gauge outside model travel")
    readings = []
    previous = -1.0
    for expected, frame in zip(STATIONS, frames, strict=True):
        t, ready = _number(frame.capture_s), _number(frame.received_s)
        if not (0 <= t <= ready and t > previous and ready - t <= 0.1000001):
            raise ValueError("stale or overlapping gauge exposures")
        previous = ready
        x, y = _number(frame.x_mm), _number(frame.y_mm)
        local = x + setup.lead_mm - dx
        if not (0 <= x <= 380 and abs(local - expected) <= 0.05 and abs(y - dy) <= 1):
            raise ValueError("unexpected coupon position")
        index = locate(frame.profile, "groove")
        relative = (index - setup.center_index) * setup.mm_per_index
        residual = dy + root_y(local) - y - relative
        readings.append(
            {
                "nominal_x_mm": local,
                "root_index": index,
                "difference_mm": residual,
                "slope": SLOPE if local < 0 else -SLOPE,
                "held_out": abs(expected) in HOLD_OUT,
            }
        )
    # For each arm, difference = sensor_y - arm_slope * lead_error.
    left, right = (
        mean(r["difference_mm"] for r in readings if r["slope"] == s and not r["held_out"])
        for s in (SLOPE, -SLOPE)
    )
    lateral = (left + right) / 2
    correction = (right - left) / (2 * SLOPE)
    if abs(correction) > 2 or abs(lateral) > 2:
        raise ValueError("outside assumed mount adjustment range")
    for r in readings:
        r["residual_mm"] = r["difference_mm"] - lateral + r["slope"] * correction
    fit_peak, check_peak = (
        max(abs(r["residual_mm"]) for r in readings if r["held_out"] == k) for k in (False, True)
    )
    if fit_peak > 0.05 or check_peak > 0.05:
        raise ValueError("coupon fit or independent check exceeds 0.05 mm")
    return {
        "review_only": True,
        "nominal_lead_mm": setup.lead_mm,
        "estimated_lead_mm": setup.lead_mm + correction,
        "estimated_sensor_y_mm": lateral,
        "fit_peak_mm": fit_peak,
        "holdout_peak_mm": check_peak,
        "readings": readings,
    }


def review(setup, recording, datum_x_mm, datum_y_mm):
    from dataclasses import asdict

    from .pilot import calibration, frames

    cal = calibration(recording)
    data = fit(setup, frames(recording, setup, cal), datum_x_mm, datum_y_mm)
    return {**data, "scanner": asdict(cal), "coupon_center_mm": [datum_x_mm, datum_y_mm]}
