# SPDX-License-Identifier: Apache-2.0
"""Negative controls for the engineering alternatives. No hardware connections."""

from collections import Counter
from dataclasses import replace
from itertools import pairwise

import numpy as np
import pytest

from openweld.tracking.burst_plan import (
    CLOCK,
    WIDTH,
    confirm_section,
    plan_burst,
    slots,
)
from openweld.tracking.synchronization import (
    CLEARANCE,
    CLOSE,
    COUNT,
    SHIFT,
    TimingHold,
    anchor,
)
from openweld.tracking.zero_gap import Observation
from tools.envelope_trial import (
    Blocked,
    capacity,
    cooling,
    crossing,
    delay,
    reserve_material,
    routes,
)
from tools.reservation_trial import OUT, changes, read, schedule, window
from tools.sync_trial import challenges, stimulus


def test_recovery():
    rows = read(OUT / "burst.csv")
    assert len(rows) == 384
    assert Counter(r["result"] for r in rows) == {"complete": 352, "clock": 32}
    assert [r["seed"] for r in rows if r["previous"] != r["result"]] == ["261"]
    for row in rows:
        if row["result"] == "complete":
            assert row["shots"] == "475" and int(row["gap_ticks"]) >= 7
            assert row["C_verified"] == "1"
        else:
            assert row["C_verified"] == "0"
    _, _, axes, delays, ppm = next(c for c in changes() if c[0] == 261)
    shots, status = schedule(axes, delays, ppm)
    assert status == "complete" and len(shots) == COUNT
    assert shots[1].phase > 0
    assert all(abs(s.phase) <= SHIFT and abs(s.actual - s.nominal - s.phase) <= CLOCK for s in shots)
    for left, right in pairwise(shots):
        if right.index % 5:
            assert abs(left.phase - right.phase) <= SHIFT - CLOCK
            assert abs(right.actual - left.actual - 20000) <= 50
    # Change an unseen clock delay. No earlier request should change.
    delays[3] = 9
    early, status = schedule(axes, delays, ppm)
    assert status == "clock" and [s.request for s in early] == [s.request for s in shots[:4]]


def test_unannounced(tmp_path):
    from tools.edge_trial import build, trial

    exe = tmp_path / "watch"
    build(exe, full_field=True, watch=True)
    tested = 0
    for case, _, _, axes, delays in challenges():
        if case == "late speed step":
            forecast = [replace(a, second=a.period) for a in axes]
            shots, status = schedule(forecast, delays, 0)
            assert status == "complete"
            raw = trial(exe, "scheduled", stimulus(axes, shots))
            assert raw.startswith("OWLAT3F,FAULT,9,")
            tested += 1
    assert tested == 3


@pytest.mark.parametrize("index", [0, 1, COUNT - 1])
def test_mask_matches_distance(index):
    t = anchor(index)
    edges = [[t - 100, t + j * 12, t + 257 - j * 6, t + 500] for j in range(4)]
    result = slots(index, edges)
    assert result.bit_length() <= WIDTH
    for phase in range(-SHIFT, SHIFT + 1):
        bases = (t, t + CLOSE) if index == COUNT - 1 else (t,)
        expected = min(abs(b + phase - x) for b in bases for axis in edges for x in axis) >= CLEARANCE
        assert bool(result & (1 << (phase + SHIFT))) == expected


def test_no_burst_and_missing_edges():
    axes = next(changes())[2]
    frames = [window(axes, i) for i in range(5)]
    for bad in (-1, 1, COUNT, False):
        with pytest.raises(TimingHold):
            plan_burst(bad, frames)
    with pytest.raises(TimingHold):
        plan_burst(0, frames[:-1])
    t = anchor(3)
    frames[3][0] = list(range(t - 60, t + 321, 10))
    with pytest.raises(TimingHold, match="no burst"):
        plan_burst(0, frames)
    frames[3][0] = [t - 49, t + 330]
    with pytest.raises(TimingHold, match="coverage"):
        plan_burst(0, frames)


def test_confirm_section():
    receipts = [Observation(i, i, i + 0.04, "confirming") for i in range(3)]
    receipts.append(Observation(3, 3, 3.04, "tracked", (290, 100), 1))
    assert confirm_section(receipts, 0, 3, 4).positions == (receipts[3],)
    assert not confirm_section(receipts, 0, 3, 3.04).positions
    for invalid in [receipts[:-1], receipts[::-1], receipts + [receipts[-1]]]:
        with pytest.raises(ValueError):
            confirm_section(invalid, 0, 3, 4)
    for fields in [{"state": "gap"}, {"section": None}, {"point": (np.nan, 1)}]:
        assert not confirm_section([*receipts[:3], replace(receipts[3], **fields)], 0, 3, 4).positions


def test_continuous_false_feature():
    rows = read(OUT / "sections.csv")
    assert len(rows) == 192 and min(float(r["spare_s"]) for r in rows) > 6
    for title, wrong, retained, after in [
        ("early scratch", 288, 0, 0),
        ("short scratch", 96, 0, 0),
        ("persistent scratch", 1184, 1184, 1184),
        ("clean", 0, 1184, 0),
    ]:
        group = [r for r in rows if r["case"] == title]
        assert [sum(int(r[k]) for r in group) for k in ("wrong", "retained", "wrong_retained")] == [
            wrong,
            retained,
            after,
        ]


@pytest.mark.parametrize("x", [None, False, -1, 0.9, np.nan, np.inf, 2])
def test_infeasible_envelope(x):
    for _, route in routes():
        with pytest.raises(Blocked):
            reserve_material(route, x, 0.06)


def test_sweep_bound():
    for mode, route in routes():
        limit, leg = capacity(route, 0.06)
        assert leg == (201 if mode == "offline" else 244)
        assert limit == pytest.approx(0.819438 if mode == "offline" else 0.843506)
        with pytest.raises(Blocked):
            reserve_material(route, limit + 0.00001, 0.06)
        revised, records = reserve_material(route, limit - 0.00001, 0.06)
        assert min(r["gap"] for r in records) >= 0.5
        assert max(b[5] - a[5] for a, b in zip(route, revised, strict=True)) == pytest.approx(2.49999)
        first = next(i for i, r in enumerate(revised) if r[0] == "track")
        assert any(r["leg"] == first and r["obstacle"] == f"strip-{first}" for r in records)


def test_split_load():
    rows = read(OUT / "split.csv")
    assert len(rows) == 45
    for row in rows:
        dt = crossing(*(int(row[k]) for k in ("driver_ohm", "upstream_pF", "local_pF")))
        assert all(abs(dt - float(row[k])) < 0.01 for k in ("rising_ns", "falling_ns"))
    assert sum(r[5] < 0 for r in delay()) == 4
    with pytest.raises(ValueError):
        crossing(0, 90, 90)


def test_thermal_loss():
    data = list(cooling())
    assert len(data) == 216 and min(r[6] for r in data) > 0
    assert all(r[8] < 50 and not r[9] for r in data if r[5])
    assert sum(bool(r[9]) for r in data if not r[5]) == 27


def test_alternate_step():
    import cadquery as cq
    from OCP.BRepAdaptor import BRepAdaptor_Surface

    from cad.arc_one.short_pivot import OUT as CAD
    from tools.rotary_limits import samples

    rows = read(CAD / "travel.csv")
    assert len(rows) == 80 and len(read(CAD / "rigid.csv")) == 184
    for row, (_, station, _, xyz, _, delta) in zip(rows, samples(), strict=True):
        assert int(row["station"]) == station
        assert np.allclose([float(row[k]) for k in "xyz"], xyz + 150 * delta, atol=1e-6, rtol=0)
        assert min(float(row["spare_" + k]) for k in "xyz") > 0
        assert int(row["pairs"]) == 167 and float(row["gap_mm"]) > 0
    for name in ("neutral", "limiting"):
        model = cq.importers.importStep(str(CAD / (name + ".step"))).val()
        assert model.isValid() and len(model.Solids()) == 27
        # Count the cylindrical faces at the changed seat, flange and post bores.
        circles = Counter(
            round(BRepAdaptor_Surface(f.wrapped).Cylinder().Radius(), 4)
            for f in model.Faces()
            if f.geomType() == "CYLINDER"
        )
        for r, n in [(2.9, 8), (3.4, 8), (3.5, 12)]:
            assert circles[r] == n
    table = read(OUT / "fit.csv")
    assert len(table) == 24 and all(float(r["spare_mm"]) > 0 for r in table)


def test_holds():
    for csv in OUT.glob("*.csv"):
        assert {r["release"] for r in read(csv)} == {"HOLD"}


def test_segment_motion_bound():
    from cad.arc_one.short_pivot import OUT as CAD
    from cad.arc_one.short_pivot import segments
    from tools.rotary_limits import samples

    intervals = read(CAD / "segments.csv")
    records = list(samples())
    assert len(intervals) == 78
    assert [(int(r["start"]), int(r["stop"])) for r in intervals] == [
        (a[1], b[1]) for a, b in pairwise(records) if a[0] == b[0]
    ]
    assert min(float(r["minimum_bound_mm"]) for r in intervals) > 0
    # Roll shared between rocker and tool cancels. Only pitch contributes.
    from types import SimpleNamespace

    class Point:
        def BoundingBox(self):
            return SimpleNamespace(xmin=1, xmax=1, ymin=150, ymax=150, zmin=0, zmax=0)

    groups = ({}, {"rocker": Point()}, {"tool": Point()})
    distances = [{("rocker", "tool"): 0.2}] * 2
    poses = [(1, 0, 0, None, np.array([0, 0])), (1, 1, 0, None, np.degrees([0.7, 0.1]))]
    assert next(segments(poses, distances, groups))[-2] == pytest.approx(0.15)
