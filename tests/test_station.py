"""Station-level regressions. None of these tests needs a field device."""

import copy
import gzip
import json
from contextlib import closing

import numpy as np
import pytest

from openweld.tracking.registration import Registration
from openweld.tracking.spatial import calibrate, consensus, reconstruct, search
from tools.pilot_cabinet import read
from tools.register import register
from tools.registration_trial import records
from tools.spatial_trial import example
from tools.station_page import render
from tools.station_trial import EXPECTED, OUT, run
from tools.verify_station import same_geometry
from tools.workflow import STREAM, Desk, teaching


def test_registration_pair():
    with gzip.open(OUT / "brackets/scan.jsonl.gz", "rt") as f:
        ref = register(f)
    with gzip.open(OUT / "brackets/follow.jsonl.gz", "rt") as f:
        r = register(f, ref)
    assert r["baseline_run_id"] == "scan" and r["observation_only"]
    assert len(r["targets"]) == 87
    assert [row["x_mm"] for row in r["follow"]] == pytest.approx(np.arange(83, 178), abs=1e-6)


@pytest.mark.parametrize(
    "fault",
    ["count", "alarm", "clock", "id", "time", "gap", "pose", "hash", "invalid", "serial", "sequence"],
)
def test_witness_latches(fault):
    it = records(False)
    reg = Registration(next(it)["survey"])
    first, second = next(it), next(it)

    def feed(r):
        return reg.witness(r["cloud"], r["exposure"], r["before"], r["after"])

    feed(first)
    bad = copy.deepcopy(second)
    if fault == "count":
        bad["after"]["counts"]["X"] += 90
    if fault == "alarm":
        bad["before"]["alarms"] = 2
    if fault == "clock":
        bad["before"]["clock"] = "other"
    if fault == "id":
        bad["cloud"]["exposure_id"] += 1
    if fault == "time":
        bad["before"]["time_ns"] += 500000
    if fault == "gap":
        bad["before"]["time_ns"] -= 150000
    if fault == "pose":
        bad["after"]["counts"]["Y2"] -= 60
    if fault == "hash":
        bad["exposure"]["payload_sha256"] = "f" * 64
    if fault == "invalid":
        bad["exposure"]["valid"] = False
    if fault == "serial":
        bad["cloud"]["serial"] = "other"
    if fault == "sequence":
        bad["before"]["sequence"] = 0
        bad["after"]["sequence"] = 1
    with pytest.raises(ValueError):
        feed(bad)
    with pytest.raises(ValueError, match="closed"):
        feed(second)
    with pytest.raises(ValueError):
        reg.finish()


def test_curve_review():
    job, expected = example()
    data = reconstruct(job)
    assert not data["machine_release"] and data["requires_orientation_review"]
    assert max(np.linalg.norm(data["roots_mm"] - expected, axis=1)) < 0.01
    assert data["support"].count(2) == 24 and data["support"].count(3) == 71
    assert np.min(np.diff(np.asarray(data["roots_mm"])[:, 0])) < 0
    assert np.max(np.diff(data["arc_mm"])) <= 1
    assert np.allclose(np.linalg.det(data["frames"]), 1, atol=1e-6)
    assert len(data["layers_mm"]) == 3
    for i, link in enumerate(data["return_previews_mm"]):
        assert link[0] == data["layers_mm"][i][-1] and link[-1] == data["layers_mm"][i + 1][0]
    with gzip.open(OUT / "curve.json.gz", "rt") as f:
        assert same_geometry(json.load(f), job)


@pytest.mark.parametrize(
    "defect",
    [
        "clock",
        "station",
        "dropout",
        "reversal",
        "serial",
        "rigid",
        "reflection",
        "check",
        "duplicate",
        "line",
    ],
)
def test_curve_rejections(defect):
    job, _ = example()
    r = job["stations"][3]
    if defect == "clock":
        r["time_s"] = 0
    if defect == "station":
        r["id"] = 7
    if defect == "dropout":
        r["burst"][:2] = [[10] * 1201] * 2
    if defect == "reversal":
        r["tool_to_work"][0][3] += 3
    if defect == "serial":
        r["serial"] = "bad"
    if defect == "rigid":
        r["tool_to_work"][3][0] = 0.1
    if defect == "reflection":
        r["tool_to_work"][2][2] *= -1
    survey = job["calibration"]
    if defect == "check":
        survey["check"][0][-1] += 0.1
    if defect == "duplicate":
        survey["check"][0] = survey["fit"][0]
    if defect == "line":
        survey["fit"] = [[0, i, 0, 0, i, 0] for i in range(7)]
    with pytest.raises(ValueError):
        reconstruct(job)


def test_refuse_flat_ambiguous():
    with pytest.raises(ValueError):
        search(np.zeros(1201))
    with pytest.raises(ValueError):
        consensus([[0] * 1201] * 3)
    with pytest.raises(ValueError):
        calibrate({"schema": "unknown"})


def test_roles_revisions_and_reject(tmp_path, monkeypatch):
    file = tmp_path / "trials.sqlite"
    author = Desk(file, "alice", "designer")
    reviewer = Desk(file, "bob", "reviewer")
    operator = Desk(file, "carol", "operator")
    args = ("Job-1", STREAM, 427, 0, True, [[88, 290, 110]])
    with closing(author.db), closing(reviewer.db), closing(operator.db):
        with pytest.raises(PermissionError):
            operator.save(*args)
        key = author.save(*args)
        with pytest.raises(ValueError):
            operator.execute(key, "one", "normal")
        reviewer.user = "alice"
        with pytest.raises(ValueError):
            reviewer.approve(key)
        reviewer.user = "bob"
        reviewer.approve(key)
        with pytest.raises(ValueError):
            reviewer.approve(key)
        with pytest.raises(PermissionError):
            reviewer.execute(key, "one", "normal")

        def fake(*args):
            return {"plc_fault": 3, "machine_release": False}, []

        monkeypatch.setattr("tools.workflow.run", fake)
        assert operator.execute(key, "one", "skew")[1] == "latched"
        assert operator.snapshot()["alarms"] == 1 and operator.snapshot()["since_service"] == 1
        operator.service("Inspected simulation trace")
        assert operator.snapshot()["since_service"] == 0
        new = author.save(*args)
        with pytest.raises(ValueError):
            operator.execute(key, "two", "normal")
        reviewer.approve(new)
        with author.db:
            author.db.execute("UPDATE recipes SET content='{}' WHERE id=?", (new,))
        with pytest.raises(ValueError):
            operator.execute(new, "two", "normal")
        assert len(operator.snapshot()["runs"]) == 1
    with pytest.raises(ValueError):
        teaching([[70, 290, 110]])


def test_stream_summary():
    records = json.loads((OUT / "stream.json").read_text())
    assert len(records) == len(EXPECTED) * 2 == 46
    assert {(r["case"], r["big_endian"]) for r in records} == {
        (k, v) for k in EXPECTED for v in (False, True)
    }
    for r in records:
        assert (r["motion_fault"], r["plc_fault"]) == EXPECTED[r["case"]]
        assert not r["machine_release"] and r["phases"][-1][3:5] == [0, 0]
        if r["plc_fault"]:
            assert r["targets"] == 0 and r["phases"][-1][1] == 90
        else:
            assert r["targets"] == 87 and r["ack"] == 95 and max(r["peak_yz_mm"]) < 0.01
    trace = read(OUT / "stream.csv")
    assert len(trace) == 5134 and trace[-1]["phase"] == "50"
    assert render() == (OUT / "station.html").read_text()
    with pytest.raises(ValueError):
        run("invalid")


def test_diagnostics():
    summary = json.loads((OUT / "endurance.json").read_text())
    assert summary["pairs"] == summary["passes"] * 190 and summary["passes"] >= 128
    assert max(summary["worst_peak_yz_mm"]) < 0.03
    results = read(OUT / "comparison.csv")
    assert len(results) == 720
    assert all(not r["truth"] for r in results if r["group"].startswith("recorded"))
    assert not any(r["geometric"] for r in results if r["group"].startswith("negative"))
    with np.load(OUT / "keypoints.npz", allow_pickle=False) as data:
        assert sum(data[k].size for k in data.files) == 81515


def test_harness():
    from tools.harness_review import audit, networks

    data = [
        {"group": g, "terminal": p, "observed_cluster": n, "record": "synthetic"}
        for g, nets in networks().items()
        for p, n in nets.items()
    ]
    result = audit(data)
    assert result["comparisons"] == 16129 and not result["findings"] and not result["machine_release"]
    with pytest.raises(ValueError):
        audit(data[:-1])
    with pytest.raises(ValueError):
        audit(data + [data[0]])
    data[0]["observed_cluster"] = data[1]["observed_cluster"]
    assert {r[3] for r in audit(data)["findings"]} == {"open", "unexpected join"}


def test_restart():
    from tools.commission_review import evidence, policy, restart

    assert policy() == 20480
    assert restart("armed", 1023, True, True) == "hold"
    assert restart("hold", 1023, True, False) == "hold"
    data = read(OUT / "evidence-template.csv")
    result = evidence(data)
    assert not result["machine_release"] and len(result["review"]) == 17
    with pytest.raises(ValueError):
        evidence(data[:3])
    data[0]["result"] = "passed"
    with pytest.raises(ValueError):
        evidence(data)


def test_quote_scope():
    from datetime import date

    from tools.release_review import estimate, template

    as_of = date(2026, 12, 22)
    rows = read(OUT / "quotes-template.csv")
    assert rows == template()
    assert len(rows) == 73 and all(row["id"] not in ("S01B", "S02") for row in rows)
    d = next(row for row in rows if row["id"] == "D1-D4")
    d.update(supplier="example", quote_ref="dummy", net_eur_each="13.00", valid_until="2027-01-01")
    report = estimate(rows, as_of)
    assert report["quoted_net_eur_by_scope"] == {"cell": "52.00"}
    assert report["complete_cell_cost"] is None and not report["purchase_authorized"]
    d["valid_until"] = "2025-01-02"
    assert estimate(rows, as_of)["expired"] == ["D1-D4"]
    d["qty"] = "0"
    with pytest.raises(ValueError):
        estimate(rows, as_of)
