"""One exposure at a time, independent of ROS Python packages or physical devices."""

import copy
import csv
import json
import math
import subprocess
from pathlib import Path

import pytest

from openweld.tracking.metric import analyze
from openweld.tracking.shadow import Shadow
from tools.ros_trial import CONFIG, pair
from tools.shadow_motion import FAULTS, inputs, simulate

ROOT = Path(__file__).resolve().parents[1]
START = 10**14


def sweep(receiver, lead):
    events = []
    for i in range(95):
        raw, w = pair(i, receiver.run_id, START, 0.12 if receiver.follower else 0)
        w["x_mm"] += 30 - lead
        parts = [("cloud", raw), ("witness", w)]
        if i % 2:
            parts.reverse()
        t = raw["stamp_ns"]
        assert receiver.feed(*parts[0], t) is None
        event = receiver.feed(*parts[1], t + 1_000_000)
        assert event["latency_ms"] == 2
        events.append(dict(event, observation_only=True, processed_ms=4.5))
    return receiver.finish(), events


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    build = tmp_path_factory.mktemp("shadow")
    subprocess.run(
        ["make", "-C", str(ROOT / "motion"), f"BUILD={build}", str(build / "shadow")], check=True
    )
    return build / "shadow"


@pytest.mark.parametrize("lead", [30, 60])
def test_stream_and_planner(exe, lead):
    config = copy.deepcopy(CONFIG)
    config["setup"]["lead_mm"] = lead
    reference, _ = sweep(Shadow(config, "one"), lead)
    follow, events = sweep(Shadow(config, "two", reference), lead)
    assert follow["targets"] == analyze(dict(reference, follow=follow["follow"]))["targets"]
    assert len(follow["targets"]) == 87
    assert [r["target"] for r in events if r["target"]] == follow["targets"]
    for key, code in FAULTS.items():
        result = simulate(reference, events, key, exe)
        assert result["fault"] == code
        if key == "none":
            assert result["finished"] and result["last_counts"] == [48, 24] and result["ack"] == 95
            assert max(result["peak_lag_mm"]) < 0.01
        else:
            assert not result["finished"] and result["ack"] < 95
    for bad in (events[:-1], events + [events[-1]], events[1:]):
        with pytest.raises(ValueError):
            list(inputs(reference, bad))
    with pytest.raises(ValueError):
        Shadow(config, "one", reference)
    damaged = copy.deepcopy(reference)
    damaged["scan"][15]["witness"]["valid"] = False
    with pytest.raises(ValueError, match="reference witness"):
        Shadow(config, "two", damaged)
    original = events[8]["target"]["baseline_yz_mm"]
    events[8]["target"]["baseline_yz_mm"] = [math.nextafter(original[0], math.inf), original[1]]
    assert len(list(inputs(reference, events))) == 96
    for changed in ([original[0] + 1e-10, original[1]], [original[0]], [original[0], float("nan")]):
        events[8]["target"]["baseline_yz_mm"] = changed
        with pytest.raises(ValueError):
            list(inputs(reference, events))
    events[8]["target"]["baseline_yz_mm"] = original
    events[8]["target"]["baseline_yz_mm"][0] += 0.001
    with pytest.raises(ValueError):
        list(inputs(reference, events))


@pytest.mark.parametrize(
    "field,bad",
    [
        ("valid", False),
        ("valid", 1),
        ("exposure_id", 105),
        ("exposure_id", True),
        ("run_id", "two"),
        ("serial", "other"),
        ("stamp_ns", START + 333333333),
        ("capture_ns", START),
        ("payload_sha256", "x"),
        ("x_mm", 113),
        ("y2_mm", 290.06),
        ("z_mm", float("nan")),
        ("id", 0),
        ("schema", "invalid"),
    ],
)
def test_bad_pair_latches(field, bad):
    rec = Shadow(CONFIG, "one")
    for i in range(2):
        c, w = pair(i, "one", START)
        rec.feed("cloud", c, c["stamp_ns"])
        if i == 0:
            rec.feed("witness", w, c["stamp_ns"])
    with pytest.raises(ValueError):
        rec.feed("witness", {**w, field: bad}, c["stamp_ns"])
    with pytest.raises(ValueError, match="closed"):
        rec.feed("witness", w, c["stamp_ns"])
    with pytest.raises(ValueError):
        rec.finish()


def test_timeout_order_and_frame():
    c, w = pair(0, "one", START)
    for time in (START, START + 101_000_001):
        with pytest.raises(ValueError):
            Shadow(CONFIG, "one").feed("cloud", c, time)
    for item in (c, dict(c, frame_id="bad"), dict(c, point_step=16)):
        rec = Shadow(CONFIG, "one")
        rec.feed("cloud", item, c["stamp_ns"])
        with pytest.raises(ValueError):
            if item is c:
                rec.feed("cloud", c, c["stamp_ns"])
            else:
                rec.feed("witness", w, c["stamp_ns"])


def test_placement_and_feedback_nets():
    directory = ROOT / "hardware/arc_one/cell/OW-FB4"
    assert "Errors 0  Warnings 0" in (directory / "erc.rpt").read_text()
    with (directory / "pins.csv").open() as stream:
        p = {(row["ref"], row["pin"]): row["net"] for row in csv.DictReader(stream)}
    assert len(p) == 128
    for i, axis in enumerate(("X", "Y1", "Y2", "Z")):
        enc, j, xt, ls = [f"{label}{i + 1}" for label in ("ENC", "J", "XT", "LS")]
        for d, t, n in [
            (14, 1, "A+"),
            (6, 2, "A-"),
            (13, 4, "B+"),
            (5, 5, "B-"),
            (12, 7, "Z+"),
            (4, 8, "Z-"),
        ]:
            assert p[enc, str(d)] == p[j, str(8 * (i % 3) + t)] == axis + "_" + n
        assert p[enc, "7"] == p[enc, "8"] == p[xt, "1"] == "V5_" + axis
        assert p[enc, "2"] == p[enc, "9"] == p[xt, "2"] == "L0V"
        assert p[j, str(8 * (i % 3) + 6)].startswith("unconnected-")
        assert p[ls, "2"] == p["J5", str([1, 2, 4, 5][i])] == axis + "_HOME"
        assert p[xt, "4"] == p[enc, "3"] == axis + "_ALARM"
    assert p["J5", "3"] == p["J5", "6"] == "F0V"
    d = ROOT / "cad/arc_one/station"
    fit = json.loads((d / "fit.json").read_text())
    assert fit["review_only"] and not fit["source_interferences"]
    assert fit["swept_box_candidates"] == {"30": [], "60": []}
    assert fit["post_mm"] + 19.05 + 16 + 1 + fit["world_origin_mm"][1] == pytest.approx(276.192547)
    for part in ("F10", "F11", "F12", "F13", "E10"):
        assert (d / (part + ".dxf")).stat().st_size > 10000
        assert (d / (part + ".step")).read_text().startswith("ISO-10303-21")


def test_saved_loopback(exe):
    from openweld.tracking.shadow import read_baseline

    d = ROOT / "docs/results/shadow"
    scan = read_baseline(d / "scan.json.gz")
    report = read_baseline(d / "follow.json.gz")
    events = [json.loads(line) for line in (d / "follow.jsonl").read_text().splitlines()]
    summary = json.loads((d / "results.json").read_text())
    assert summary["synthetic_only"] and scan["config"] == CONFIG
    assert report["baseline_run_id"] == scan["run_id"]
    assert report["targets"] == [e["target"] for e in events if e["target"]]
    assert len(report["targets"]) == 87
    assert max(abs(p["y_mm"] - 290) for p in report["follow"]) > 0.1
    assert max(abs(p["z_mm"] - 100) for p in report["follow"]) > 0.05
    assert simulate(scan, events, exe=exe) == summary["follow"]["motion"]
    with pytest.raises(ValueError):
        Shadow(CONFIG, "new", report)
