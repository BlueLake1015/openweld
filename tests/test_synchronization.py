"""Synthetic timing and PIO replay regression checks."""

# SPDX-License-Identifier: Apache-2.0
import io
import subprocess
from collections import Counter
from dataclasses import replace
from itertools import product

import pytest

from openweld.tracking.edge import COUNT, parse
from openweld.tracking.synchronization import (
    CLEARANCE,
    CLOSE,
    LEAD,
    RESIDUAL,
    Scheduler,
    TimingHold,
    anchor,
    recent_period,
)
from tools.edge_trial import build, trial
from tools.pilot_cabinet import read
from tools.sync_trial import (
    OUT,
    Axis,
    capture,
    challenges,
    schedule,
    stagger,
    stimulus,
    verify_capture,
)


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    path = tmp_path_factory.mktemp("recorder") / "sim"
    build(path, full_field=True)
    return path


def histories(index=0):
    return [a.history(anchor(index) - LEAD, j) for j, a in enumerate(stagger(200, 0))]


def test_period_rounding():
    for jitter in product((-1, 0, 1), repeat=6):
        times = tuple(1000 + i * 201 + x for i, x in enumerate(jitter))
        assert recent_period(times, 2100) == 201


@pytest.mark.parametrize(
    "bad,reason",
    [
        ([], "history"),
        ([100] * 6, "unstable"),
        ([200, 400, 600, 800, 1000, 1200], "stale"),
        ([7000, 7200, 7400, 7600, 7800, 8001], "history"),
        ([7000, 7200, 7400, 7600, 7800, 8000.0], "history"),
        ([7000, 7200, 7400, 7600, 7795, 8000], "unstable"),
    ],
)
def test_bad_history(bad, reason):
    s = Scheduler()
    data = histories()
    data[2] = bad
    with pytest.raises(TimingHold, match=reason):
        s.plan(data)
    with pytest.raises(TimingHold):
        s.plan(histories())


@pytest.mark.parametrize("index,offset", [(1, 0), (False, 0), (0, 8), (0, -8), (0, 0.5)])
def test_bad_feedback(index, offset):
    s = Scheduler()
    p = s.plan(histories())
    with pytest.raises(TimingHold):
        s.observe(index, p.request + offset)
    with pytest.raises(TimingHold):
        s.observe(0, p.request)


def test_no_fallback():
    s = Scheduler()
    s.plan(histories())
    with pytest.raises(TimingHold):
        s.plan(histories(1))
    with pytest.raises(TimingHold):
        s.plan(histories())
    with pytest.raises(TimingHold):
        Scheduler().observe(0, 10000)
    with pytest.raises(TimingHold):
        Scheduler().plan(histories()[:3])


@pytest.mark.parametrize("residual", [-7, 7])
def test_residual_bound_and_feedback(residual):
    s = Scheduler()
    first = s.plan(histories())
    assert first.phase == -CLEARANCE
    s.observe(0, first.request + residual)
    second = s.plan(histories(1))
    assert second.delay == residual
    assert second.request == anchor(1) - CLEARANCE - residual


def test_causal():
    axes = stagger(200, 40)
    changed = (replace(axes[0], change=48, second=161), *axes[1:])
    a, _ = schedule(axes, [0] * COUNT)
    b, _ = schedule(changed, [3 * i for i in range(COUNT)])
    assert a[0].request == b[0].request
    assert a[0].gap >= CLEARANCE and b[0].gap == 0


def test_grid():
    original = read(OUT.parent / "commissioning/timing.csv")
    comparison = read(OUT / "comparison.csv")
    assert len(comparison) == 200
    assert Counter(row["original"] for row in comparison) == {"done": 96, "ambiguous": 104}
    for r, old in zip(comparison, original, strict=True):
        assert r["original"] == old["state"]
        assert all(r[k] == old[k] for k in ("period_ticks", "drift_ticks", "phase_ticks"))
        assert r["scheduled"] == "done" and r["requests"] == "475"
        assert int(r["min_gap_ticks"]) >= 9
        assert int(r["peak_repeat_error_ticks"]) <= 50


def test_challenges():
    rows = read(OUT / "stress.csv")
    assert len(rows) == 104
    assert Counter(r["case"] for r in rows if r["accepted"] == "1") == {
        "jitter": 16,
        "mixed speeds": 46,
        "held out": 31,
    }
    for r in rows:
        assert (r["accepted"] == "1") == (r["recorder"] == "done" and r["planner"] == "complete")
        if r["accepted"] == "1":
            assert int(r["requests"]) == 475 and int(r["min_gap_ticks"]) >= 2
            assert max(int(r[key]) for key in ("peak_repeat_error_ticks", "peak_error_ticks")) <= 50
        if r["case"] == "last clock jump":
            assert r["planner"] == "clock" and r["recorder"] == "done" and r["accepted"] == "0"


def test_service():
    rows = read(OUT / "service.csv")
    assert [r["recorder"] for r in rows] == ["done"] * 4 + ["overrun"] * 2 + ["done", "overrun"]
    assert int(rows[3]["peak_words"]) == 2852 and int(rows[-2]["peak_words"]) == 8026


@pytest.mark.parametrize("variant", [-1, 0, 1])
def test_abrupt_change_still_rejected(exe, variant):
    axes = (Axis(240, 200, 48, 161 + variant, 0), *stagger(200, 40)[1:])
    shots, status = schedule(axes, [0] * COUNT)
    assert status == "complete" and shots[0].gap == abs(variant)
    state, _, raw = capture(exe, axes, shots)
    assert state == "ambiguous" and len(raw.splitlines()) == 1
    with pytest.raises(ValueError, match="ambiguous"):
        parse(io.StringIO(raw), period_ms=4)


@pytest.mark.parametrize("seed", [48, 59, 77])
def test_closing_gate_and_speed_change(exe, seed):
    _, _, _, axes, delays = next(c for c in challenges() if c[1] == seed)
    shots, status = schedule(axes, delays)
    state, _, _ = capture(exe, axes, shots)
    if seed == 77:
        assert status == "unstable" and state == "count"
        return
    assert status == "complete" and state == "done"
    close = shots[-1].actual + CLOSE
    assert min(a.distance(close, j) for j, a in enumerate(axes)) >= 2


def test_example(exe):
    axes = stagger(200, 0)
    shots, status = schedule(axes, [i * 2 for i in range(COUNT)])
    assert status == "complete"
    raw = (OUT / "example.owlat3f").read_text()
    assert trial(exe, "scheduled", stimulus(axes, shots)) == raw
    assert verify_capture(raw, axes, shots) == ("done", 2)
    assert all(abs(s.actual - s.nominal - s.phase) <= RESIDUAL for s in shots)
    with pytest.raises(ValueError, match="capture mismatch"):
        verify_capture(raw, stagger(200, 24), shots)
    with pytest.raises(ValueError):
        parse(io.StringIO(raw))
    with pytest.raises(subprocess.CalledProcessError):
        trial(exe, "scheduled", stimulus(axes, shots) + "1\n")
    with pytest.raises(subprocess.CalledProcessError):
        trial(exe, "scheduled", stimulus(axes, shots[:-1]).replace("474 0 0", "475 0 0"))


@pytest.mark.parametrize(
    "pair", [(7999, 8000), (8001, 8000), (8000, True), (8000, -1), (), (8000, 8001, 1)]
)
def test_bad_clock_pair(pair):
    planner = Scheduler()
    with pytest.raises(TimingHold, match="clock pair"):
        planner.plan(histories(), clock_pair=pair)
    with pytest.raises(TimingHold):
        planner.plan(histories())


def test_offset_pair_with_wrong_source():
    planner = Scheduler()
    first = planner.plan(histories(), clock_pair=(8000, 8020))
    assert first.request == first.nominal + first.phase + 20
    with pytest.raises(TimingHold, match="clock"):
        planner.observe(0, first.request)


@pytest.mark.parametrize("ppm", [-100, -50, -10, -2, 0, 2, 10, 50, 100])
def test_elapsed_drift(ppm):
    previous, paired = [r for r in read(OUT / "clock.csv") if int(r["source_ppm"]) == ppm]
    assert paired["feedback"] == "paired" and paired["accepted"] == "1"
    assert paired["requests"] == "475" and int(paired["min_gap_ticks"]) >= 6
    assert previous["feedback"] == "previous"
    assert previous["accepted"] == str(int(abs(ppm) <= 2))
    if abs(ppm) > 2:
        assert previous["requests"] == "6" and previous["planner"] == "clock"


def test_missing_clock_pair_cannot_switch_to_previous():
    planner = Scheduler()
    first = planner.plan(histories(), clock_pair=(8000, 8000))
    planner.observe(0, first.request)
    with pytest.raises(TimingHold, match="clock pair"):
        planner.plan(histories(1))
    with pytest.raises(TimingHold):
        planner.plan(histories(1), clock_pair=(28000, 28000))
