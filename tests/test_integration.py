"""Cross-check generated artifacts without requiring the external PLC or CAD toolchains."""

import io
import json
import sqlite3
from contextlib import closing
from zipfile import ZipFile

import numpy as np
import pytest

from openweld.tracking.latch import compare
from openweld.tracking.metric import analyze
from openweld.tracking.passes import classify, passes
from openweld.tracking.shadow import read_baseline
from tools.dry_acceptance import pattern_check
from tools.fixture_study import AXES, EA, SIM, harness, torque
from tools.integration import CAD, EXPECTED, FAULTS, OUT, ROOT, screen, store
from tools.metric_trials import KINDS, fixture
from tools.pilot_cabinet import read


def test_alarm_and_source():
    for board in (EA, SIM):
        assert "Errors 0  Warnings 0" in (board / "erc.rpt").read_text()
        assert all(
            "Found 0 " + msg in (board / "drc.rpt").read_text()
            for msg in ("DRC violations", "unconnected pads", "Footprint errors")
        )
        with ZipFile(board / "review-plots.zip") as z:
            assert z.testzip() is None
            assert len([n for n in z.namelist() if n.endswith(".drl")]) == 2
    p = {(r["ref"], int(r["pin"])): r["net"] for r in read(EA / "pins.csv")}
    for i, axis in enumerate(AXES):
        nets = [p[f"U{i + 1}", j] for j in range(1, 6)]
        assert nets == [axis + "_REF", "COM", axis + "_LP", axis + "_TRIP", "V5"]
        ref, _, sense, out, _ = nets
        raw = p[f"J{i + 1}", 1]
        assert p[f"J{i + 5}", 1] == out
        for n, pair in enumerate([("V5", ref), ("COM", ref), (raw, "COM"), (raw, sense), (out, "V5")]):
            assert tuple(p[f"R{i * 5 + n + 1}", j] for j in (1, 2)) == pair
        assert p[f"C{2 * i + 1}", 1] == sense and p[f"C{2 * i + 1}", 2] == "COM"
    rows = read(EA / "corners.csv")
    assert len(rows) == 32 and max(float(r["trip_us"]) for r in rows) < 2000
    assert len(harness()) == 21
    assert [list(r.values()) for r in read(SIM / "harness.csv")] == harness()
    assert read(SIM / "pins.csv") == read(SIM.parent / "OW-LAT/pins.csv")


def test_torque_and_quotes():
    assert [list(r.values()) for r in read(EA.parent / "torque.csv")] == [
        list(map(str, r)) for r in torque()
    ]
    assert len(torque()) == 16 and all(r[-1] == "HOLD" for r in torque())
    quotes = read(EA.parent / "rfq.csv")
    assert [r["id"] for r in quotes] == json.loads((EA.parent / "summary.json").read_text())["pricing"][
        "unpriced_ids"
    ]


def test_pattern_evidence(tmp_path):
    audit, job = pattern_check(tmp_path)
    assert audit == json.loads((OUT / "report.json").read_text())["pattern"]
    assert classify(job) == "groove"
    assert len(audit["clock_screen"]) == 9
    for ppm, period, peak in audit["synthetic_anchored_ppm_period_ns_peak_us"]:
        assert peak < 10 and period == 10000 + ppm / 100


@pytest.mark.parametrize(
    "bad", ["instrument", "closing", "check", "coverage", "run_id", "serial", "order", "none"]
)
def test_reference_rejection(bad):
    survey = json.loads((ROOT / "docs/results/bench/survey.json").read_text())

    def edge(tick):
        return [tick, survey["gate_ns"] + tick * 10000]

    clock = {
        "schema": "openweld.clock.v1",
        "instrument": "test",
        "run_id": survey["run_id"],
        "serial": survey["serial"],
        "closing": edge(3200000),
        "checks": [edge(900000), edge(2200000)],
    }
    job = read_baseline(ROOT / "docs/results/shadow/follow.json.gz")
    log = (ROOT / "docs/results/bench/latch.csv").read_text()
    survey["clock"] = clock
    assert compare(io.StringIO(log), job, survey)["pairs"] == 95
    if bad == "check":
        clock["checks"][0][1] += 20001
    if bad == "order":
        clock["checks"].reverse()
    if bad == "none":
        survey["clock"] = None
    if bad in ("instrument", "serial", "run_id"):
        clock[bad] = ""
    if bad == "closing":
        clock["closing"][1] += 8000000
    if bad == "coverage":
        clock["closing"] = edge(3100000)
    with pytest.raises(ValueError):
        compare(io.StringIO(log), job, survey)


@pytest.mark.parametrize("kind", KINDS)
def test_blind_models_and_passes(kind):
    job, _ = fixture(kind, seed=13, lead=60)
    assert classify({**job, "joint": "wrong", "follow": []}) == kind
    result = analyze(job)
    paths = passes(result)
    assert len(paths) == 3
    for row in paths:
        assert screen(row["xyz_mm"], 60)["minimum_box_separation_mm"] > 0.25
    assert np.allclose(
        np.array(paths[0]["xyz_mm"]) * 2 + [0, 0, 1], np.array(paths[1]["xyz_mm"]) + paths[2]["xyz_mm"]
    )
    with pytest.raises(ValueError):
        passes(result, [(0, 0), (2, 0)])
    with pytest.raises(ValueError):
        passes({**result, "simulation_only": False})
    job["scan"][47]["height_mm"] = [7.5] * 601
    with pytest.raises(ValueError):
        classify(job)


@pytest.mark.parametrize("lead", [30, 60])
def test_intermediate_collision(lead):
    # Both endpoints outside the fixture. The connecting line intersects the coupons.
    assert screen([[0, 290, 97], [1, 290, 97]], lead)
    assert screen([[379, 290, 97], [380, 290, 97]], lead)
    with pytest.raises(ValueError, match="overlap"):
        screen([[1, 290, 97], [379, 290, 97]], lead)
    assert len(read(CAD / f"exclusions-{lead}.csv")) == 260
    assert len(read(CAD / "B20-holes.csv")) == 8


def test_trace_rejection():
    with closing(sqlite3.connect(":memory:")) as db:
        for raw in [b"{}", b"[1]", b"\x1f\x8b", b""]:
            status, result = store(db, raw, "fault", "normal", 3, False)
            assert status == "rejected" and not result["paths"] and not result["machine_release"]
        assert db.execute("SELECT COUNT(DISTINCT sha256) FROM trials").fetchone() == (4,)
        assert not db.execute("SELECT * FROM transitions").fetchall()


def test_matrix():
    rows = read(OUT / "matrix.csv")
    assert len(rows) == len({(r["trial"], r["big_endian"], r["case"]) for r in rows}) == 220
    for row in rows:
        code = EXPECTED[FAULTS.index(row["case"])]
        assert int(row["fault"]) == code
        assert row["status"] == ("latched" if code else "simulation")
        assert int(row["accepted_targets"]) == (0 if code else 87)
    report = json.loads((OUT / "report.json").read_text())
    assert report["latched"] == 198 and report["nominal"] == 22 and not report["machine_release"]
    assert len(report["open_or_held"]) == 17


def test_pc_excluded_from_control_supply():
    data = json.loads((EA.parent / "summary.json").read_text())["loads"]
    assert data["24V"]["known_W"] == pytest.approx(48.48)
    assert data["24V_IPC"]["known_W"] == pytest.approx(95.2)
    assert data["24V"]["known_W"] + data["24V_IPC"]["known_W"] > 120
    assert data["SAFETY_TBD"]["unknown"]
    assignments = read(EA.parent / "interfaces.csv")
    assert any(
        r["from"] == "AUX1" and r["to"] == "IPC1" and r["status"] == "BLOCKED" for r in assignments
    )
