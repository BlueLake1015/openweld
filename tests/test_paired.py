"""Simulated paired profile, clock and drift controls."""

# SPDX-License-Identifier: Apache-2.0
import gzip
import io
import json
from dataclasses import replace

import numpy as np
import pytest

from openweld.tracking.edge import parse
from openweld.tracking.moving import WITNESSED, MovingReview, read_pass
from openweld.tracking.paired import TICKS, forecast, latched, signature
from openweld.tracking.preview import drift, frames_for_section, project, shoulder
from openweld.tracking.synchronization import Scheduler, TimingHold, anchor
from openweld.tracking.zero_gap import ZeroGapReview
from tools.datum_trial import Metrology
from tools.edge_trial import build, trial
from tools.moving_scan import header, scan
from tools.paired_trial import OUT, Motion, check, verify_rows
from tools.pilot_cabinet import read
from tools.sync_trial import challenges, schedule
from tools.zero_gap_trial import survey


def first():
    with gzip.open(OUT / "scan.jsonl.gz", "rt") as s:
        return json.loads(next(s)), json.loads(next(s))


def test_fixture():
    report = check(OUT)
    assert not report["machine_release"] and report["simulation_only"]
    assert report["reviewed_stations"] == 80
    for role in ["scan", "follow"]:
        assert report[role] == {"pairs": 475, "min_gap_ticks": 9, "peak_repeat_error_ticks": 15}


@pytest.mark.parametrize(
    "key",
    [
        "id",
        "tag",
        "payload",
        "run_id",
        "tick",
        "source_tick",
        "request",
        "pair_tick",
        "counts",
        "joint",
        "empty",
        "missing",
    ],
)
def test_receipt_rejection(key):
    h, row = first()
    review = MovingReview(h)
    r = row["receipts"][4]
    if key == "counts":
        r[key][2] += 1
    elif key == "missing":
        row["receipts"].pop()
    elif key == "empty":
        row["receipts"][-1] = None
    elif key in ("run_id", "joint", "payload"):
        r[key] = "different"
    else:
        r[key] += 32 if key == "id" else 1
    with pytest.raises(ValueError):
        review.push(row)
    assert review.failed and not review.review.records
    with pytest.raises(ValueError, match="closed"):
        review.push(first()[1])
    with pytest.raises(ValueError):
        review.finish()


def test_same_tag_after_wrap():
    h, row = first()
    frame = row["frames"][4]
    frame["id"] += 32
    frame["witness"]["id"] += 32
    r = row["receipts"][4]
    r.update(id=frame["id"], payload=signature(frame))
    with pytest.raises(ValueError, match="identity"):
        MovingReview(h).push(row)


@pytest.mark.parametrize("difference", [1, 8 * 200, 60 * 200])
def test_bad_exposure_times_even_with_matching_metadata(difference):
    h, row = first()
    f = row["frames"][1]
    f["capture_ns"] += difference
    f["witness"]["capture_ns"] = f["capture_ns"]
    row["receipts"][1].update(tick=f["capture_ns"] // 200, payload=signature(f))
    with pytest.raises(ValueError):
        MovingReview(h).push(row)


def test_wrong_profile():
    h, row = first()
    row["frames"][-1]["height_um"][305] += 1
    with pytest.raises(ValueError, match="receipt"):
        MovingReview(h).push(row)


def test_legacy_cadence():
    h, row = first()
    h["schema"] = WITNESSED
    h.pop("joint")
    with pytest.raises(ValueError, match="unexpected exposure"):
        MovingReview(h).push(row)
    row.pop("receipts")
    with pytest.raises(ValueError, match="cadence"):
        MovingReview(h).push(row)


def test_unpaired_reference():
    ref = read_pass(OUT / "scan.jsonl.gz")
    with pytest.raises(ValueError, match="incompatible"):
        MovingReview(header(True, 4, Metrology(41, True)), ref)
    with pytest.raises(ValueError, match="joint"):
        MovingReview(header(True, 4, Metrology(41, True), Motion(42, 0, joint="lap")), ref)
    with pytest.raises(ValueError):
        header(False, 4, timing=Motion(41, 100))


@pytest.mark.parametrize("offset", [-100, 100])
def test_displaced_check_sites(offset):
    instrument = Metrology(41, False, dy=offset, witness_shift=offset)
    old = MovingReview(header(False, 4, instrument))
    assert abs(old.datum.dy) < 0.002
    with pytest.raises(ValueError, match="fixture check"):
        MovingReview(header(False, 4, instrument, Motion(41, 100)))


@pytest.mark.parametrize("step", [-27, -5, -1, 0, 1, 7, 27])
def test_signed_count_crossings(step):
    start = (100, 0, 0, 0)
    end = (100 + step, 0, 0, 0)
    edges = forecast(start, end)
    assert len(edges) == abs(step)
    for offset in range(0, TICKS, 7):
        assert latched(start, end, offset)[0] == 100 + np.sign(step) * sum(t <= offset for t in edges)


@pytest.mark.parametrize("step", [28, -28, True, 1.1])
def test_bad_step(step):
    with pytest.raises(ValueError):
        forecast((0,) * 4, (0, 0, 0, step))


def test_compiled_path(tmp_path):
    exe = tmp_path / "trace"
    build(exe, full_field=True)
    model = Motion(41, -100)
    scan(period_ms=4, metrology=Metrology(41, False), timing=model)
    raw = model.compare(exe)
    assert raw == (OUT / "scan.owlat3f").read_text()
    with pytest.raises(ValueError, match="ambiguous"):
        model.compare(exe, unshifted=True)
    record = parse(io.StringIO(raw), period_ms=4)
    bad = list(record.rows)
    bad[-1] = (*bad[-1][:-1], bad[-1][-1] + 1)
    with pytest.raises(ValueError, match="unmatched latch"):
        verify_rows(model.review, replace(record, rows=tuple(bad)))
    with pytest.raises(ValueError, match="closing"):
        verify_rows(model.review, replace(record, closing_tick=record.closing_tick + 1))


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_adjacent_edge_in_compiled_recorder(tmp_path, offset):
    exe = tmp_path / "trace"
    build(exe, full_field=True)
    raw = trial(exe, "trajectory", f"1\n{2500 + offset} 4 1 0 0 0\n")
    with pytest.raises(ValueError, match="ambiguous"):
        parse(io.StringIO(raw), period_ms=4)


def test_resample():
    for _, seed, _, axes, delays in challenges():
        if seed in (21, 22, 77):
            assert schedule(axes, delays)[1] == "unstable"
            assert schedule(axes, delays, resample=True)[1] == "complete"
    history = [tuple(range(7000, 8001, 200))] * 4
    with pytest.raises(TimingHold, match="lead"):
        Scheduler().plan(history, lead=100)
    assert anchor(0) == 10000
    rows = read(OUT / "timing.csv")
    assert len(rows) == 104 and sum(int(r["accepted"]) for r in rows) == 96
    assert [r["seed"] for r in rows if r["accepted"] != r["previous"]] == ["21", "22", "77"]
    assert not any(int(r["accepted"]) for r in rows[-8:])


def test_normals():
    path = [[x, 0.15 * x, 0.05 * x] for x in range(5)]
    frames = frames_for_section(path, [0.02] * 5)
    assert np.allclose(frames.transpose(0, 2, 1) @ frames, np.eye(3))
    assert np.allclose(np.linalg.det(frames), 1)
    assert np.allclose(frames[:, :, 2] @ [0, 1, 0.02], 0)
    assert np.allclose(frames[:, :, 2] @ [1, 0.15, 0.05], 0)


@pytest.mark.parametrize("bad", ["length", "gap", "steep", "nan", "slope"])
def test_unsupported_section(bad):
    pts = np.array([[i, 290.0, 100.0] for i in range(6)])
    slopes = np.zeros(6)
    if bad == "length":
        pts = pts[:4]
    elif bad == "gap":
        pts[3:, 0] += 1
    elif bad == "steep":
        pts[2, 1] += 1
    elif bad == "nan":
        pts[3, 2] = np.nan
    else:
        slopes[-1] = 0.15
    with pytest.raises(ValueError):
        frames_for_section(pts, slopes)


def test_missing_shoulder():
    with pytest.raises(ValueError, match="shoulder"):
        shoulder([{"height_um": None} for _ in range(5)])


def test_drift_estimation():
    times = [-6, -4, -2, 0]
    samples = [[t, t * 0.002, t * 0.003] for t in times]
    assert np.allclose(drift(samples), [0.002, 0.003])
    assert np.array_equal(drift([[t, t * 0.0001, 0] for t in times]), [0.0, 0.0])
    samples[3][1] += 0.004
    with pytest.raises(ValueError, match="reference"):
        drift(samples)
    samples[3][0] = 1
    with pytest.raises(ValueError, match="times"):
        drift(samples)


@pytest.mark.parametrize(
    "arrival,velocity", [(0, [0, 0]), (1, [np.inf, 0]), (30, [0.006, 0]), (np.nan, [0, 0])]
)
def test_bad_forecast(arrival, velocity):
    row = {"ready_s": 0.06, "capture_s": 0.0, "target": [290, 100]}
    with pytest.raises(ValueError):
        project(row, arrival, velocity)


def test_deformation_and_joint_results():
    data = read(OUT / "motion.csv")
    assert len(data) == 12
    for a, b in zip(data[::2], data[1::2], strict=True):
        assert a["pairs"] == b["pairs"] == "475"
        x, y = float(a["radial_rms_mm"]), float(b["radial_rms_mm"])
        if a["case"] == "stationary":
            assert x == y
        elif a["case"] == "linear":
            assert y < 0.004 and x > 0.06
        else:
            assert 0.03 < y < x
    rows = read(OUT / "joints.csv")
    assert {r["joint"] for r in rows} == {"groove", "lap", "fillet", "corner"}
    assert all(r["stations"] == "80" and r["fault"] == "0" for r in rows)
    faults = read(OUT / "faults.csv")
    assert len(faults) == 18 and all(r["fault"] == "3" and r["bursts"] == "74" for r in faults)


def test_zero_gap_mode_match():
    ref = ZeroGapReview(survey=survey(41))
    with pytest.raises(ValueError, match="offline scan"):
        ZeroGapReview(scan=ref, strict=True)
    with pytest.raises(ValueError):
        ZeroGapReview(survey=survey(41), strict=1)


def test_optical_tradeoff():
    rows = read(OUT / "contrast.csv")
    for event, strict, during, after in [
        ("clean", "1", 144, 24),
        ("small scratch", "0", 140, 22),
        ("small scratch", "1", 0, 23),
        ("close scratch", "1", 0, 24),
        ("blank", "1", 0, 24),
    ]:
        group = [
            r for r in rows if r["set"] == "held out" and r["event"] == event and r["strict"] == strict
        ]
        assert len(group) == 24 and sum(int(r["during"]) for r in group) == during
        assert sum(bool(r["first_after"]) for r in group) == after
    assert (
        sum(
            int(r["during"])
            for r in rows
            if r["set"] == "new" and r["event"] == "small scratch" and r["strict"] == "1"
        )
        == 6
    )
