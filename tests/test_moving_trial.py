"""One persistent simulated PLC and delayed feedback from the moving gantry."""

import json
from contextlib import closing

import pytest

from tools.moving_trial import CASES, OPTICAL, OUT, ROOT, interpolate, run
from tools.pilot_cabinet import read
from tools.workflow import MOVING, Desk


def test_persistent_peer():
    runs = json.loads((OUT / "runs.json").read_text())
    assert len(runs) == 2 * len(CASES)
    assert {(r["case"], r["big_endian"]) for r in runs} == {
        (case, b) for case in CASES for b in (True, False)
    }
    for r in runs:
        assert r["simulation_only"] and not r["machine_release"]
        assert r["fault"] == CASES[r["case"]]
        phases = [p[1] for p in r["phases"]]
        assert r["phases"][-1][3:5] == [0, 0]
        if r["fault"]:
            assert phases[-1] == 90
            if r["case"] in OPTICAL:
                assert r["frames"] == 74 and phases[-2] == 30 and r["rejection"]
            if r["case"].startswith("gap-") or r["case"] == "held-next":
                assert phases[-2] == 55
        else:
            assert phases == [0, 10, 20, 30, 40, 50, 55, 10, 20, 30, 40, 50]
            assert r["frames"] == 95 and max(r["peak_station_mm"]) < 0.01
    trace = read(OUT / "motion.csv")
    active = [r for r in trace if r["phase"] == "30"]
    assert all(147 <= float(r["x"]) <= 185 or 193 <= float(r["x"]) <= 233 for r in active)
    assert 0 < int(active[0]["bursts"]) < 95
    assert int(active[-1]["bursts"]) == 95
    assert max(float(r["cmd_z"]) for r in trace if r["phase"] == "55") > 100


def test_no_future_targets():
    with pytest.raises(ValueError, match="unavailable"):
        interpolate(187, [{"target": [290, 99]}] * 50)
    with pytest.raises(ValueError, match="missing"):
        interpolate(147, [{"target": None}] * 6)


native = pytest.mark.skipif(
    not (ROOT / "build/process/peer").is_file(), reason="run tools/build_station.sh"
)


@native
def test_feedback():
    result, trace, rows = run(seed=327, big=True)
    assert result["fault"] == 0 and len(rows) == 95
    assert max(result["peak_target_mm"]) < 0.01
    # The same ticks that are visible in the external trace must drive the optical model.
    ticks = {r[0]: r for r in trace}
    paired = 0
    for row in rows:
        for frame in row["frames"]:
            for name in ("before", "after"):
                br = frame[name]
                if br["sequence"] in ticks:
                    sample = ticks[br["sequence"]]
                    for axis, v, origin, scale in zip(
                        ["Y1", "Y2", "Z"], sample[2:5], [290, 290, 100], [1000, -1000, 1000], strict=True
                    ):
                        assert br["counts"][axis] == round((v - origin) * scale)
                    paired += 1
    assert paired > 8


@native
def test_moving_desk(tmp_path):
    desk = Desk(tmp_path / "job.db", "writer", "designer")
    with closing(desk.db):
        rid = desk.save("profile", MOVING, 998, 221, True, [])
        desk.user, desk.role = "review", "reviewer"
        desk.approve(rid)
        desk.user, desk.role = "tester", "operator"
        for case in ("held-next", "late", "normal"):
            _, status, r = desk.execute(rid, "TEST01", case)
            assert status == ("completed" if case == "normal" else "latched")
            assert r["fault"] == CASES[case] and r["job"] == 998 and r["big_endian"]
        assert desk.snapshot()["alarms"] == 2


def test_viewer_coverage():
    from tools.moving_page import payload

    data = payload(OUT)
    assert data["trace"][0][1] == 83 and data["trace"][-1][1] == 237
    assert data["trace"][-1][0] == data["runs"][0]["elapsed_ms"]
    for row in data["follow"]:
        assert any(p[1] >= row["x"] for p in data["trace"])
        assert len(row["raw"]) == 5
    assert data["plans"]["updated"]["high"]["minimum"]["gap_mm"] < 0
    assert data["plans"]["raised"]["high"]["minimum"]["gap_mm"] > 0
