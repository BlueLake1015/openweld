"""Regression cases for optical review, including known wrong-feature controls."""

# SPDX-License-Identifier: Apache-2.0
from collections import Counter
from dataclasses import replace

import numpy as np
import pytest

from openweld.tracking.zero_gap import ZeroGapReview, optical_line, surveyed_line
from tools.pilot_cabinet import ROOT, read
from tools.zero_gap_trial import CASES, OUT, X, bursts, controller, dip, replay, survey


def light(y=0.1, width=0.015):
    return np.tile(0.64 + 0.012 * X - 0.21 * dip(y, width), (5, 1))


@pytest.mark.parametrize("y", [-1.3, -0.001, 0.0, 1.52])
def test_location(y):
    frames = light(y)
    assert optical_line(frames) == pytest.approx(y, abs=0.002)
    frames[0] = 0.6
    assert optical_line(frames) == pytest.approx(y, abs=0.002)
    frames[1] = 0.6
    assert optical_line(frames) is None


@pytest.mark.parametrize(
    "frames", [light(width=0.065), light() - 0.25 * dip(-0.05), np.ones((5, 2048)), light(5.96)]
)
def test_ambiguous_shape(frames):
    assert optical_line(frames) is None


@pytest.mark.parametrize("value", [np.nan, -0.01, 1.01, np.inf])
def test_invalid_input(value):
    frames = light()
    frames[1, -1] = value
    with pytest.raises(ValueError):
        optical_line(frames)
    with pytest.raises(ValueError):
        optical_line(frames[:4])


def test_survey():
    assert surveyed_line(0.044, [0]) == 0.044
    assert surveyed_line(0.046, [0]) is None
    assert surveyed_line(0.02, [0, -0.02, 0.01, 0, 0.1]) == 0.02
    assert surveyed_line(0.02, [0, -0.02, 0.01, 0, 0.2]) is None
    assert surveyed_line(None, [0]) is None
    assert surveyed_line(0.09, [0.09] * 5) == 0.09


@pytest.mark.parametrize("bad", [[], [0] * 2, [0] * 6, [True], [float("inf")], [7]])
def test_invalid_survey(bad):
    with pytest.raises(ValueError):
        surveyed_line(0.1, bad)


@pytest.fixture(scope="module")
def scan():
    review = ZeroGapReview(survey=survey(41))
    for b in bursts(41, False, {}):
        review.push(b)
    return review


def test_scan_required(scan):
    with pytest.raises(ValueError):
        ZeroGapReview()
    with pytest.raises(ValueError):
        ZeroGapReview(scan=ZeroGapReview(survey=survey(41)))
    with pytest.raises(ValueError):
        ZeroGapReview(scan=ZeroGapReview(scan=scan))
    with pytest.raises(ValueError):
        ZeroGapReview(survey=survey(41), scan=scan)
    with pytest.raises(ValueError):
        ZeroGapReview(survey=survey(41)[1:])
    assert Counter(r.state for r in scan.finish()) == {"surveyed": 80, "gap": 15}


@pytest.mark.parametrize(
    "changes",
    [
        {"index": False},
        {"index": 1},
        {"capture_s": -0.1},
        {"x_mm": 83.1},
        {"y_mm": np.nan},
        {"z_mm": 97},
        {"ready_s": 0.11},
        {"intensities": light()[:4]},
        {"profiles": None},
        {"offsets_yz": ((0, 0),) * 5},
    ],
)
def test_bad_stream_is_terminal(scan, changes):
    first = next(bursts(41, True, {}))
    review = ZeroGapReview(scan=scan)
    with pytest.raises(ValueError):
        review.push(replace(first, **changes))
    assert review.failed
    with pytest.raises(ValueError):
        review.interrupt(0, 0)
    with pytest.raises(ValueError):
        review.push(first)
    with pytest.raises(ValueError):
        review.finish()


def test_interrupted_order(scan):
    review = ZeroGapReview(scan=scan)
    assert review.interrupt(0, 0).point is None
    with pytest.raises(ValueError, match="station time"):
        review.interrupt(1, 1)
    with pytest.raises(ValueError):
        review.interrupt(1, 0.3)


@pytest.mark.parametrize(
    "case,last,first",
    [
        ("blank", 20, 24),
        ("interruption", 22, 26),
        ("relapse", 24, 28),
        ("competing", 20, 24),
        ("scratch", 25, 29),
        ("tack", 20, 24),
    ],
)
def test_new_section(case, last, first):
    _, rows = replay(41, CASES[case])
    assert len(rows) == 95
    assert rows[19].section == 1
    assert all(r.point is None and r.section is None for r in rows[20:first])
    assert [r.state for r in rows[last + 1 : first]] == ["confirming"] * 3
    assert rows[first].section == 2
    assert rows[42].section == 2
    assert all(r.point is None for r in rows[43:53])
    assert rows[53].section == 3


def test_no_backfill_or_use_of_future_data(scan):
    review = ZeroGapReview(scan=scan)
    observations = []
    for b in bursts(41, True, {20: "blank"}):
        observations.append(review.push(b))
        if b.index == 24:
            break
    assert all(r.point is None for r in observations[20:24])
    assert observations[24].point is not None
    with pytest.raises(ValueError):
        review.finish()


def test_unconfirmed_tail_and_lost_reference():
    _, rows = replay(41, CASES["short tail"])
    assert all(r.point is None for r in rows[87:])
    offline, rows = replay(41, {}, scan_events={20: "scratch"})
    assert offline[20].state == "survey" and rows[20].state == "unverified"
    assert all(r.point is None for r in rows[20:24])
    assert rows[24].section == 2


def test_original_cases():
    data = read(OUT / "comparison.csv")
    assert len(data) == 21

    def totals(case):
        return [
            sum(int(r[k]) for r in data if r["case"] == case)
            for k in ("old_single", "optical", "single", "five")
        ]

    assert totals("dark") == [240, 240, 222, 240]
    assert totals("faint") == [174, 239, 221, 239]
    assert totals("near-scratch") == [237, 240, 12, 0]
    assert totals("blank") == totals("double") == totals("flash") == [0] * 4
    stress = read(OUT / "stress.csv")
    shared = next(r for r in stress if r["case"] == "shared bias")
    assert shared["five"] == shared["wrong_over_50um"] == "240"


def test_held_out_limits():
    data = read(OUT / "held_out.csv")
    assert len(data) == 120
    for event, accepted, resumed in [
        ("clean", 144, 24),
        ("scratch", 0, 23),
        ("interrupt", 0, 23),
        ("close scratch", 1, 22),
        ("small scratch", 144, 24),
    ]:
        rows = [r for r in data if r["event"] == event]
        assert len(rows) == 24 and all(r["prior"] == "tracked" for r in rows)
        assert sum(int(r["tracked_during"]) for r in rows) == accepted
        assert sum(bool(r["next_tracked"]) for r in rows) == resumed


@pytest.mark.parametrize("big", [0, 1])
def test_plc_latch(big):
    if not (ROOT / "build/process/peer").exists():
        pytest.skip("requires the isolated IEC peer")
    _, follow = replay(41, {74: "interrupt"})
    assert follow[78].state == "tracked"
    assert controller(follow, big) == [2272, 2399, 100, 90, 3, 0, 0]
    assert controller(replay(41, {})[1], big) == ["", "", 0, 50, 0, 0, 0]


def test_delayed_detection():
    rows = read(OUT / "controller.csv")
    assert len(rows) == 16
    for row in rows:
        if row["event"] == "clean":
            assert row["fault"] == "0"
        else:
            assert row["start"] == row["ready"] == "0"
            assert row["retry_cycles"] == "100" and row["fault"] == "3"
        if row["event"] == "small scratch":
            assert row["station_74"] == "tracked" and row["loss_cycle"] == "2311"


def test_survey_boundary():
    with pytest.raises(ValueError):
        surveyed_line(6.01, [5.99])


def test_real_shift_can_look_like_a_scratch(scan):
    review = ZeroGapReview(scan=scan)
    for burst in bursts(41, True, {}):
        if burst.index == 20:
            # One possible physical explanation of an identical new line position.
            assert review.push(replace(burst, y_mm=burst.y_mm + 0.09)).state == "displacement"
            return
        review.push(burst)
    pytest.fail("missing shifted station")


def test_tack_in_offline_gap_cannot_confirm_gap():
    first = next(bursts(41, False, {}))
    heights = np.array(first.profiles)
    heights[0, 220:260] += 0.35
    result = ZeroGapReview(survey=survey(41)).push(replace(first, profiles=tuple(heights)))
    assert result.state == "surface" and result.point is None
