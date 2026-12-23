"""Simulated absolute position witnesses and zero corrections."""

# SPDX-License-Identifier: Apache-2.0
import gzip
import json
from copy import deepcopy

import pytest

from openweld.tracking.moving import FULL_FIELD, MovingReview, read_pass
from tools.datum_trial import OUT, Metrology
from tools.moving_scan import header
from tools.pilot_cabinet import read


def first():
    with gzip.open(OUT / "scan.jsonl.gz", "rt") as f:
        return json.loads(next(f)), json.loads(next(f))


def test_replay():
    scan = read_pass(OUT / "scan.jsonl.gz")
    follow = read_pass(OUT / "follow.jsonl.gz", scan)
    with pytest.raises(ValueError, match="incompatible"):
        MovingReview(header(True, 4, Metrology(99, True)), follow)
    report = follow.finish()
    for r in (scan.finish(), report):
        assert r["simulation_only"] and not r["machine_release"]
        assert [len(s) for s in r["segments"]] == [39, 41]
        assert len(r["observations"]) == 95
        d = r["datum"]
        assert d["subtracted_yz_mm"] == pytest.approx([0.1, 0], abs=0.0005)
        assert d["exposure_peak_mm"] + d["witness_bound_mm"] < d["residual_limit_mm"]
    with pytest.raises(ValueError, match="wrong datum pass"):
        read_pass(OUT / "follow.jsonl.gz")
    with pytest.raises(ValueError, match="incompatible"):
        MovingReview(header(True, 4), scan)
    other = header(True, 4, Metrology(41, True))
    other["datum"]["fixture"] = "elsewhere"
    with pytest.raises(ValueError, match="incompatible"):
        MovingReview(other, scan)


def test_only_fit_sites_determine_constant_correction():
    head, row = first()
    a = MovingReview(head)
    b = deepcopy(head)
    b["datum"]["check"][0]["position_mm"]["Y2"] += 0.003
    c = MovingReview(b)
    assert a.datum.zero == c.datum.zero
    assert a.datum.check_peak != c.datum.check_peak
    altered = deepcopy(row)
    for f in altered["frames"]:
        f["witness"]["position_mm"]["Z"] -= 0.003
    assert a.push(row) == c.push(altered)
    assert a.datum.zero == c.datum.zero
    assert a.datum.peak != c.datum.peak


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "schema",
        "instrument",
        "serial",
        "run_id",
        "clock",
        "duplicate",
        "counts",
        "valid",
        "nan",
        "scale",
        "skew",
        "check",
        "too-large",
        "no-check",
    ],
)
def test_bad_preflight(bad):
    head, _ = first()
    d = head["datum"]
    f = d["fit"][0]
    if bad == "missing":
        del head["datum"]
    elif bad == "schema":
        head["schema"] = FULL_FIELD
    elif bad == "instrument":
        d["instrument"] = d["serial"]
    elif bad in ("serial", "run_id", "clock"):
        d[bad] = "unknown"
    elif bad == "duplicate":
        d["check"][1] = f
    elif bad == "counts":
        f["counts"]["Z"] = False
    elif bad == "valid":
        f["valid"] = 1
    elif bad == "nan":
        f["position_mm"]["Y1"] = float("nan")
    elif bad == "scale":
        for point in d["fit"] + d["check"]:
            point["counts"]["Z"] = round(point["counts"]["Z"] * 1.01)
    elif bad == "skew":
        f["counts"]["Y2"] += 70
    elif bad == "check":
        d["check"][1]["counts"]["Z"] += 12
    elif bad == "too-large":
        for point in d["fit"] + d["check"]:
            point["counts"]["Z"] += 220
    elif bad == "no-check":
        d["check"].pop()
    with pytest.raises(ValueError):
        MovingReview(head)


@pytest.mark.parametrize(
    "bad",
    [
        "missing",
        "id",
        "clock",
        "run_id",
        "fixture",
        "instrument",
        "serial",
        "capture_ns",
        "valid",
        "late",
        "early",
        "Y1",
        "Y2",
        "Z",
        "skew",
        "coordinate",
        "payload",
        "span",
    ],
)
def test_no_partial_burst_or_retry(bad):
    head, row = first()
    receiver = MovingReview(head)
    frame = row["frames"][-1]
    w = frame["witness"]
    if bad == "missing":
        frame.pop("witness")
    elif bad == "late":
        w["ready_ns"] = row["ready_ns"] + 1
    elif bad == "early":
        w["ready_ns"] = frame["capture_ns"] - 1
    elif bad in ("Y1", "Y2", "Z"):
        w["position_mm"][bad] += 0.012
    elif bad == "skew":
        frame["after"]["counts"]["Y2"] += 100
    elif bad == "coordinate":
        w["position_mm"]["Z"] = float("inf")
    elif bad == "payload":
        del w["position_mm"]["Y1"]
    elif bad == "span":
        for f in row["frames"]:
            for key in ("before", "after"):
                f[key]["counts"]["Z"] = 3500
            f["witness"]["position_mm"]["Z"] = 103.5
    else:
        w[bad] = False
    with pytest.raises(ValueError):
        receiver.push(row)
    assert receiver.review.records == []
    with pytest.raises(ValueError, match="closed"):
        receiver.push(first()[1])
    with pytest.raises(ValueError, match="rejected"):
        receiver.finish()


def test_no_implicit_downgrade():
    head, row = first()
    head["schema"] = FULL_FIELD
    del head["datum"]
    with pytest.raises(ValueError, match="unexpected position witness"):
        MovingReview(head).push(row)


def test_synthetic_controls():
    results = read(OUT / "correction.csv")
    assert len(results) == 30
    for r in results:
        assert int(r["stations"]) == 80
        if int(r["witness_bias_y_um"]):
            # A common error in both instruments is unobservable.
            assert float(r["rms_mm"]) > 0.09
            assert r["previous_rms_mm"] == r["rms_mm"]
        else:
            assert float(r["rms_mm"]) < 0.003
            if r["injected_y_um"] == r["injected_z_um"] == "0":
                assert r["rms_mm"] == r["previous_rms_mm"]
            elif r["previous_rms_mm"]:
                assert float(r["rms_mm"]) < float(r["previous_rms_mm"]) / 30
    passes = read(OUT / "repeated.csv")
    assert len(passes) == 24 and float(passes[-1]["previous_peak_y_mm"]) > 0.12
    assert max(float(r["peak_y_mm"]) for r in passes) < 0.008
    failures = read(OUT / "faults.csv")
    assert len(failures) == 20
    for r in failures:
        assert r["plc_fault"] == "3" and r["rejection"]
        i = int(r["accepted_bursts"])
        if r["fault"] == "early-offset":
            assert i == 0
        elif r["fault"] == "ramp":
            assert 0 < i < 30
        else:
            assert i == 74 and r["preceding_phase"] == "30"


def test_comparison_page(tmp_path):
    from tools.datum_trial import page

    for name in ("correction.csv", "repeated.csv", "faults.csv"):
        (tmp_path / name).write_bytes((OUT / name).read_bytes())
    page(tmp_path)
    assert (tmp_path / "review.html").read_bytes() == (OUT / "review.html").read_bytes()
    assert all(r["previous_rms_mm"] for r in read(OUT / "correction.csv") if r["seed"] == "41")
