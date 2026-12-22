"""Engineering regression checks. None of these qualify hardware."""

import json
from collections import Counter
from contextlib import closing
from datetime import date

import numpy as np
import pytest

from openweld.tracking.adaptive import Review
from openweld.tracking.metric import KINDS
from tools.cabinet_study import OUT as CAB
from tools.coupled import OUT as VALID
from tools.desk_copy import duplicate
from tools.image_validation import stripe
from tools.pilot_cabinet import ROOT, read
from tools.release64 import OUT, estimate, quotes
from tools.structure import OUT as CAD
from tools.structure import beam
from tools.workflow import COUPLED, HOME, Desk, actor, policy_identity, project_sensor


def test_sweep():
    pairs = read(CAD / "projection.csv")
    assert len({(r["first"], r["second"]) for r in pairs}) == 276
    assert Counter(r["classification"] for r in pairs) == {"separated mesh": 212, "review": 64}
    assert sum(float(r["projected_overlap_mm2"]) > 0 for r in pairs) == 4
    samples = read(CAD / "travel.csv")
    assert len(samples) == 8 and all(not r["against_T30"] for r in samples)
    for name in ("G14", "G14-open", "C12", "F10C", "C13", "F17C"):
        assert (CAD / (name + ".step")).read_text().rstrip().endswith("END-ISO-10303-21;")


def test_compliance_sensitivity():
    for r in read(CAD / "beam.csv"):
        y, hz, stress = beam(float(r["payload_kg"]), float(r["thickness_mm"]) / 1000, 16)
        assert [y, hz, stress] == pytest.approx(
            [float(r[k]) for k in ("tip_mm", "mode_Hz", "root_MPa")], abs=2e-5
        )
    assert beam(4, 0.01, 8)[0] == pytest.approx(beam(2, 0.01, 16)[0] * 2)
    assert beam(4, 0.01, 8)[1] < beam(2, 0.01, 8)[1]
    fits = read(CAD / "fit.csv")
    assert len(fits) == 32
    assert any(r["allowance_mm"] == "0" and r["state"] == "interference" for r in fits)


def test_power_hold():
    assert len(read(CAB / "branches.csv")) == 36
    pads = read(CAB / "pads.csv")
    assert len(pads) == 165 and len({p["board"] for p in pads}) == 7
    assert all(r["status"] == "HOLD" for r in pads)
    assert all(len(r["changed_signals"].split()) == 2 for r in read(CAB / "swaps.csv"))
    assert sum(r["model"] == "missed" for r in read(CAB / "faults.csv")) == 11
    assert all(r["unresolved"] for r in read(CAB / "loads.csv"))


def test_external():
    counts = json.loads((VALID / "external.json").read_text())
    rows = read(VALID / "stripe.csv")
    assert len({r["image"] for r in rows}) == 441
    for field, value in counts["stripe"]["all"].items():
        assert sum(int(r[field]) for r in rows) == value
    test = read(VALID / "tig.csv")
    for mode, score in counts["tig_mean_iou"].items():
        values = [float(r["IoU"]) for r in test if r["mode"] == mode]
        assert len(values) == 100 and np.mean(values) == pytest.approx(score, abs=0.000001)
    assert counts["tig_mean_iou"]["augmented_stress"] < 0.1
    assert len(read(VALID / "inputs.csv")) == 1282
    flat = np.zeros((100, 100))
    assert np.isnan(stripe(flat)).all()
    flat[42:47] = 200
    assert np.allclose(stripe(flat), 44)


@pytest.mark.parametrize("kind", KINDS)
def test_adaptive_joints(kind):
    rows = [r for r in read(VALID / "joint.csv") if r["model"] == kind]
    assert len(rows) == 3 and rows[0]["outcome"] == "complete"
    assert float(rows[0]["peak_Y_mm"]) < 0.02 and float(rows[0]["peak_Z_mm"]) < 0.01
    assert "endpoint" in rows[1]["outcome"] and "tack" in rows[2]["outcome"]
    with pytest.raises(ValueError, match="mismatch"):
        Review(Review(kind=kind), kind="lap" if kind != "lap" else "groove")


def test_limits():
    assert not any(int(r["localized"]) for r in read(VALID / "visibility.csv") if float(r["dip"]) == 0.0)
    assert sum(float(r["minimum_gap_mm"]) < 0 for r in read(VALID / "distortion.csv")) == 2


def test_virtual_plant():
    data = json.loads((VALID / "coupled.json").read_text())
    soak = data["endurance"]
    assert soak["active_instances"] == 1 and soak["sections"] == 4000 and soak["plc_cycles"] == 9470000
    assert soak["final_fault"] == 1 and soak["held_start_checks"] == 100
    assert len(data["runs"]) == 18
    for r in data["runs"]:
        assert (r["fault"] == 0) == (r["case"] in ("normal", "jitter"))
        assert r["peak_planner_mm"] < 0.003 and not r["machine_release"]
        if r["case"] == "late":
            assert r["max_transport_ms"] == 132 and r["frames"] == 74
    for name in ("scan", "follow"):
        head, *rows, tail = (VALID / (name + ".owlat2")).read_text().splitlines()
        assert head == "OWLAT2,100000,475" and len(rows) == 475 and tail == "END,475"
        assert [int(r.split(",")[2]) for r in rows] == [(100 + i) % 32 for i in range(475)]


def test_desktop_role_and_revision(tmp_path):
    login, _ = actor({})
    policy = tmp_path / "roles.json"
    policy.write_text(json.dumps({login: "designer"}))
    d = Desk(tmp_path / "roles.db", *policy_identity(policy), policy=policy)
    with closing(d.db):
        d.save("job", COUPLED, 1, 1, False, [])
        policy.write_text("{}")
        with pytest.raises(PermissionError):
            d.save("job", COUPLED, 1, 1, False, [])
    fid = json.loads((ROOT / "docs/results/station/fiducials.json").read_text())
    point = project_sensor(HOME, [0, 0, 0], fid)
    assert 136 < point[0] < 138
    with pytest.raises(ValueError):
        project_sensor(HOME, [200, 0, 0], fid)
    db = tmp_path / "jobs.db"
    d = Desk(db, "a", "designer")
    with closing(d.db):
        rid = d.save("burst", COUPLED, 42, 41, False, [point], fid)
        d.user, d.role = "b", "reviewer"
        d.approve(rid)
        d.role = "operator"
        with pytest.raises(PermissionError):
            d.execute(rid, "test", "normal")
        d.role = "reviewer"
        d.withdraw(rid)
        d.user, d.role = "c", "operator"
        with pytest.raises(ValueError, match="unreviewed"):
            d.execute(rid, "test", "normal")
        assert duplicate(db, tmp_path / "copy.db")["counts"]["history"] == 3


def test_release():
    assert len(read(OUT / "materials.csv")) == 265
    rows = read(OUT / "quotes.csv")
    assert len(rows) == 89 and rows == quotes()
    assert len(estimate(rows, date.today(), quotes())["missing"]) == 89
    phases = read(OUT / "phases.csv")
    assert [int(r["phase"]) for r in phases] == list(range(29, 65))
    assert all(r["release"] == "HOLD" and (ROOT / r["evidence"]).is_file() for r in phases)
    assert len(read(OUT / "fmea.csv")) == 17
    forms = read(OUT / "acceptance.csv")
    assert len(forms) == 34 and all(r["status"] == "UNEXECUTED" for r in forms)
