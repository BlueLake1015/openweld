"""Reproduce the product review and retain its negative controls."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import subprocess
from collections import Counter
from contextlib import closing

import numpy as np
import pytest

from openweld.tracking.metric import GRID
from openweld.tracking.residual import (
    ResidualReview,
    consensus,
    contrast_line,
    flat_root,
    registered_line,
)
from tools.desk_copy import duplicate
from tools.desk_report import archive, report
from tools.product_audit import OUT, ROOT, boards, channels, read
from tools.stripe_trial import ridge
from tools.workflow import Desk, actor


def test_phase_evidence():
    phases = read(OUT / "phases.csv")
    assert [int(r["phase"]) for r in phases] == list(range(72, 142))
    assert all(
        int(r["batch"]) == 16 + (int(r["phase"]) - 72) // 10
        and (ROOT / r["evidence"]).is_file()
        and r["remaining"]
        for r in phases
    )
    assert len(read(OUT / "takeoff.csv")) == 89
    assert len(read(OUT / "placements.csv")) == 165
    assert len(read(OUT / "dependencies.csv")) == len(
        (ROOT / "tools/review-py312.txt").read_text().splitlines()
    )


def test_mask_controls():
    masks = read(OUT / "glare.csv")
    for case in ("clean", "stress", "shift"):
        rows = [r for r in masks if r["case"] == case]
        assert [int(r["id"]) for r in rows] == list(range(2901, 3001))
        assert np.mean([int(r["intersection"]) / int(r["union"]) for r in rows]) > 0.53
    assert sum(int(r["positive_pixels"]) for r in masks if r["case"] in ("blank", "glare_only")) == 0


@pytest.mark.parametrize("name,count", [("exp_ori", 441), ("exp_val", 222), ("UNLS", 10)])
def test_external(name, count):
    rows = [r for r in read(OUT / "ridge.csv") if r["set"] == name]
    assert len(rows) == count
    assert sum(int(r["new_within5"]) - int(r["old_within5"]) for r in rows) > 0
    assert all(0 <= int(r["new_within5"]) <= int(r["new_found"]) <= int(r["columns"]) for r in rows)


def test_stripe():
    a = np.zeros((90, 120))
    assert np.isnan(ridge(a)).all()
    a[35:40] = 200
    a[10, 12] = 255
    assert np.allclose(ridge(a), 37, atol=0.5)
    a[12, 12] = np.nan
    with pytest.raises(ValueError):
        ridge(a)


def test_intensity():
    a = np.full((5, 2048), 0.75)
    assert contrast_line(a) is None
    a[:, 1010:1016] = 0.55
    r = contrast_line(a)
    assert abs(r - ((1012.5 / 2047) * 12 - 6)) < 0.003
    assert registered_line(r, None) is None and registered_line(r, r + 0.4) is None
    assert registered_line(r, r + 0.02) == r
    a[:, 1200:1206] = 0.55
    assert contrast_line(a) is None
    with pytest.raises(ValueError):
        contrast_line(a[:4])
    rows = read(OUT / "contrast.csv")
    assert sum(int(r["gated_wrong_over_50um"]) for r in rows if r["case"] == "near-scratch") > 200


def test_flanks():
    z = np.clip(abs(GRID - 0.12) - 0.7, 0, 1.3) - 1.3
    assert flat_root(z) == pytest.approx((0.12, -1.3))
    assert flat_root(GRID * 0) is None
    z[300] += 0.3
    with pytest.raises(ValueError):
        flat_root(z)
    assert not any(int(r["located"]) for r in read(OUT / "trapezoid.csv") if r["case"] != "clear")


def test_diagnostic_only():
    assert consensus(None, (1, 2, 3)) is None
    assert consensus(100, (20, 30, 40)) is None
    assert consensus(100, (101, 100, 120)) is None
    assert 100 < consensus(100, (80, 103, 120)) < 103
    rows = read(OUT / "fusion.csv")
    assert not any(r["fused"] for r in rows if r["case"].startswith("flat"))
    assert all(r["geometry"] for r in rows if r["fused"])


@pytest.mark.parametrize(
    "key,bad",
    [
        ("stamp", 0),
        ("s", 0),
        ("ready", 0.5),
        ("quality", 0.2),
        ("measured", None),
        ("measured", [0.42, 0]),
        ("measured", [np.nan, 0]),
        ("reference", [0]),
    ],
)
def test_latch(key, bad):
    review = ResidualReview()
    review.observe(0, 0, 0.03, [0, 0], [0, 0], 0.85)
    good = {
        "s": 1,
        "stamp": 0.3,
        "ready": 0.34,
        "reference": [0, 0],
        "measured": [0.01, 0],
        "quality": 0.9,
    }
    with pytest.raises(ValueError):
        review.observe(**{**good, key: bad})
    with pytest.raises(ValueError, match="closed"):
        review.observe(**good)


def test_station_trials():
    rows = read(OUT / "endurance.csv")
    assert sum(int(r["samples"]) for r in rows) == 73728
    assert np.mean([float(r["filtered_rms"]) for r in rows]) < 0.01
    assert [int(r["station"]) for r in read(OUT / "residual.csv")] == [*range(4, 43), *range(50, 91)]
    b = read(OUT / "bow.csv")
    assert any(float(r["minimum_gap_mm"]) < 0 for r in b)
    assert all(float(r["minimum_gap_mm"]) > 0 for r in b if int(r["compensated"]))


def test_master():
    m = json.loads((OUT / "assembly.json").read_text())
    rows = read(OUT / "assembly.csv")
    assert len(rows) == m["added"] == 147
    assert m["retained"] + sum(int(r["solids"]) for r in rows) == m["roundtrip"] == 1444
    assert not m["machine_release"] and not m["new_part_intersections"]
    assert len({r["ref"] for r in rows}) == 147


def test_drills_and_pinout():
    assert len(list(boards())) == 7
    assert [r[0] for r in channels()] == list(range(16))


def test_injection():
    rows = read(OUT / "transport.csv")
    assert len(rows) == 24 and all(r["iec_fault"] == "3" and r["final_phase"] == "90" for r in rows)
    stats = Counter((r["shot_drift_ticks"], r["result"]) for r in read(OUT / "async.csv"))
    assert stats == {("0", "complete"): 96, ("0", "ambiguous"): 4, ("2", "ambiguous"): 100}


def test_shadow_diagnostics(tmp_path):
    exe = tmp_path / "shadow"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            "firmware/weld_supervisor/src",
            "firmware/supervisor_bench/test.cpp",
            "firmware/weld_supervisor/src/wis_core.cpp",
            "-o",
            exe,
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run([exe], check=True)


def test_migration(tmp_path):
    policy = tmp_path / "roles.json"
    login, _ = actor({})
    src, dest, bak = [tmp_path / p for p in ("src", "dest", "bak")]
    desk = Desk(src, "first", "designer")
    with closing(desk.db):
        rid = desk.save("trial", "groove", 14, 73, False, [])
        desk.user, desk.role = "second", "reviewer"
        desk.approve(rid)
        desk.user, desk.role = "third", "operator"
        desk.execute(rid, "PART", "normal")
        old = report(desk.db)
        assert old["completed"] == 1
        policy.write_text("{}")
        with pytest.raises(PermissionError):
            archive(src, dest, policy)
        policy.write_text(json.dumps({login: "administrator"}))
        assert archive(src, dest, policy) == old
        with pytest.raises(FileExistsError):
            archive(src, dest, policy)
        duplicate(dest, bak)
        assert desk.db.execute("pragma user_version").fetchone()[0] == 0
        with closing(sqlite3.connect(bak)) as db:
            assert db.execute("pragma user_version").fetchone()[0] == 1
            assert report(db) == old
            db.execute("UPDATE runs SET operator='first'")
            with pytest.raises(ValueError, match="provenance"):
                report(db)


def test_reacquisition_windows():
    from openweld.tracking.residual import reacquisition_windows

    data = [(i, i * 0.3, 0.5 if i == 4 else 0.8, 0.0, 0.0) for i in range(16) if i != 10]
    assert list(reacquisition_windows(data)) == [(0, 3), (5, 8), (11, 14)]
    with pytest.raises(ValueError):
        list(reacquisition_windows(data + data))


def test_access_review():
    from tools.access_review import doors, dynamics, services

    candidates = list(doors())
    assert len({r[0] for r in candidates}) == 20
    assert sum(1 for r in candidates if r[-1] == "candidate") == 16
    assert all(r[2] >= 0 for r in services())
    assert len(list(dynamics())) == 90


def test_workspace_check():
    from tools.desk_check import check

    if not (ROOT / "build/motion/stream").exists():
        pytest.skip("requires the local simulation build")
    result = check()["temporary_demo"]
    assert result["completed"] == 1 and len(result["alarms"]) == 1
    assert result["alarms"][0]["case"] == "late"


def test_market_observations_are_separate():
    from decimal import Decimal

    rows = read(OUT / "market.csv")
    baseline = {r["id"]: r for r in read(OUT / "takeoff.csv")}
    assert rows[0]["status"] == "EOL" and "EOL" in baseline["IPC1"]["constraint"]
    for row in rows:
        item = baseline[row["id"]]
        assert item["qty"] == row["qty"] and item["catalog_each_EUR"] == ""
        assert row["status"] in ("EOL", "HOLD")
        if row["unit"]:
            assert Decimal(row["unit"]) * int(row["qty"]) == Decimal(row["extended"])
