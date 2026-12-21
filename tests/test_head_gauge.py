from dataclasses import replace

import pytest

from openweld.tracking.gantry import Frame
from openweld.tracking.head_gauge import STATIONS, fit, review
from openweld.tracking.pilot import profile
from tools.bench_validation import coupon
from tools.pilot_trial import CAL, SETUP, cloud


def samples(setup, lead_delta, lateral):
    result = []
    for i, x in enumerate(STATIONS):
        # Independent piecewise geometry in the coupon work frame.
        y = 290 + (0.1 if i % 2 else -0.2)
        value = 294.5 - 0.15 * abs(x + lead_delta) - y - lateral
        signal = profile(cloud(i, value), setup, CAL)
        result.append(Frame(i, i + 0.03, x + 180 - setup.lead_mm, y, signal))
    return result


@pytest.mark.parametrize("lead,delta,offset", [(30, 0.55, -0.3), (60, -1.15, 0.85)])
def test_coupon_sensor_pose(lead, delta, offset):
    setup = replace(SETUP, lead_mm=lead)
    result = fit(setup, samples(setup, delta, offset), 180, 290)
    assert result["estimated_sensor_y_mm"] == pytest.approx(offset, abs=0.001)
    assert result["estimated_lead_mm"] == pytest.approx(lead + delta, abs=0.001)
    assert sum(r["held_out"] for r in result["readings"]) == 4


def test_recording(tmp_path):
    p = tmp_path / "coupon.jsonl.gz"
    coupon(p, 60)
    data = review(SETUP, p, 180, 290)
    assert data["review_only"]
    assert abs(data["estimated_lead_mm"] - 60.65) < 0.04
    assert abs(data["estimated_sensor_y_mm"] + 0.35) < 0.02


@pytest.mark.parametrize(
    "bad", ["missing", "position", "holdout", "order", "mirror", "late", "flat", "lead"]
)
def test_bad_coupon(bad):
    setup = SETUP
    data = samples(setup, 2.4 if bad == "lead" else 0.1, 0.1)
    if bad == "missing":
        data.pop()
    elif bad == "position":
        data[0] = replace(data[0], x_mm=88)
    elif bad == "holdout":
        data[1] = replace(data[1], y_mm=data[1].y_mm + 0.13)
    elif bad == "order":
        data[3], data[4] = data[4], data[3]
    elif bad == "mirror":
        setup = replace(setup, mm_per_index=-0.01)
    elif bad == "late":
        data[0] = replace(data[0], received_s=0.4)
    elif bad == "flat":
        data[1] = replace(data[1], profile=[0] * 2048)
    with pytest.raises(ValueError):
        fit(setup, data, 180, 290)
