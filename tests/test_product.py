"""Reproduce the product review and retain its negative controls."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import subprocess
from collections import Counter
from contextlib import closing

import numpy as np
import pytest

from tools.desk_copy import duplicate
from tools.desk_report import archive, report
from tools.product_audit import OUT, ROOT, boards, channels, read
from tools.stripe_trial import ridge
from tools.workflow import Desk, actor


def test_material_records():
    assert len(read(OUT / "takeoff.csv")) == 89
    assert len(read(OUT / "placements.csv")) == 165
    assert len(read(OUT / "dependencies.csv")) == len(
        (ROOT / "tools/review-py312.txt").read_text().splitlines()
    )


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
