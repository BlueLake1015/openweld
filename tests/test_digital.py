"""Variable speed, burst confidence and complete offline route checks."""

import json
from dataclasses import replace

import numpy as np
import pytest

from openweld.tracking.adaptive import Review, resolve
from openweld.tracking.metric import GRID
from tools.digital_trial import FAULTS, OUT, plan, run, synthetic


@pytest.fixture(scope="module")
def result():
    return run()


def test_sweep(result):
    s = result["summary"]
    assert s == json.loads((OUT / "path.json").read_text())["summary"]
    assert set(s["faults"]) == set(FAULTS)
    assert s["segments"] == [39, 41]
    assert max(s["peak_error_mm"]) < 0.01 and s["min_margin_s"] > 11
    assert s["max_callback_shift_mm"] > 0.3
    assert s["feed_range_mm_s"][0] < 2 and s["feed_range_mm_s"][1] > 4.5
    for name in ("offline", "updated"):
        obj = result[name]
        assert obj["machine_release"] is False
        assert obj["screen"]["added_box_candidates"] == []
        route = obj["route"]
        assert route[0][3:] == route[-1][3:] == [77, 290, 128]
        for kind in ("transfer", "approach", "retract"):
            assert sum(r[0] == kind for r in route) == 6
        assert not any(186 < r[3] < 192 and r[0] == "track" for r in route)
    assert result["offline"]["route"] != result["updated"]["route"]


@pytest.mark.parametrize(
    "box",
    [
        [100, 285, 127, 101, 295, 129],  # between transfer endpoints
        [146, 285, 110, 148, 295, 111],  # vertical approach
        [156.3, 285, 98, 156.4, 295, 101],  # sub-station obstacle
        [222, 285, 127, 223, 295, 129],  # clearance return
        [160, 285, 98, 159, 295, 101],
    ],
)
def test_swept_keepouts(result, box):
    with pytest.raises(ValueError, match="intersection|keepout"):
        plan(result["segments"], keepouts=[box])


def test_closed():
    b = next(synthetic(1, False))
    session = Review()
    with pytest.raises(ValueError):
        session.push(replace(b, x_mm=np.nan))
    with pytest.raises(ValueError, match="closed"):
        session.push(b)
    with pytest.raises(ValueError):
        session.finish()


def test_quality():
    flat = np.zeros_like(GRID)
    groove = np.minimum(0, abs(GRID) - 1)
    assert resolve([flat] * 3 + [None, None]) == (None, 0.6)
    assert resolve([groove] * 5)[1] == 1
    for profiles in [
        [flat] * 2 + [None] * 3,
        [groove] * 4 + [flat],
        [flat] * 4,
        [groove] * 4 + [np.where(abs(GRID) < 0.6, 0.6, 0)],
    ]:
        with pytest.raises(ValueError):
            resolve(profiles)


def test_reject_short_gap():
    r = Review()
    samples = list(synthetic(1, False))
    for row in samples:
        if 44 <= row.index <= 49:
            row = replace(
                row, profiles=samples[50].profiles, y_mm=samples[50].y_mm, z_mm=samples[50].z_mm
            )
        r.push(row)
    with pytest.raises(ValueError, match="segment"):
        r.finish()
