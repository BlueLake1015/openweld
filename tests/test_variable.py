"""Variable speed controller evidence and optional compiled regression."""

import json
from contextlib import closing

import pytest

from tools.digital_trial import OUT
from tools.pilot_cabinet import ROOT, read
from tools.variable_trial import CASES, simulate
from tools.workflow import VARIABLE, Desk


def test_long_run():
    runs = json.loads((OUT / "controller.json").read_text())
    assert len(runs) == 10
    assert {(r["case"], r["big_endian"]) for r in runs} == {(c, b) for c in CASES for b in (True, False)}
    for r in runs:
        assert r["fault"] == CASES[r["case"]]
        assert r["simulation_only"] and not r["machine_release"]
    record = runs[0]
    assert record["elapsed_ms"] > 86400000
    assert record["standby_cycles"] >= 8640000 and record["standby_final_fault"] == 1
    assert record["frames"] == 190000 and record["sections"] == 4000
    assert record["peak_follow_mm"] < 0.01 and record["peak_skew_mm"] < 0.01
    track = read(OUT / "trace.csv")
    assert all(
        147 <= float(r["x"]) <= 185 or 193 <= float(r["x"]) <= 233 for r in track if r["phase"] == "30"
    )
    assert {r["phase"] for r in track} == {"0", "10", "20", "30", "40", "50"}
    assert track[-1]["ack"] == "95" and track[-1]["phase"] == "50"


native = pytest.mark.skipif(
    not (ROOT / "build/process/variable").is_file(), reason="run tools/build_station.sh"
)


@native
@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("big", [True, False])
def test_controller(case, big):
    result, trace = simulate(json.loads((OUT / "path.json").read_text()), case, 1, big)
    assert result["fault"] == CASES[case]
    if case in ("gas", "link", "skew"):
        assert trace[-1][6] == "30"
        assert (float(trace[-1][1]) > 193) == big


@native
def test_variable_job(tmp_path):
    desk = Desk(tmp_path / "job.db", "A", "designer")
    with closing(desk.db):
        rid = desk.save("short", VARIABLE, 92, 3, True, [])
        desk.user, desk.role = "B", "reviewer"
        desk.approve(rid)
        desk.user, desk.role = "C", "operator"
        for case in ("gas", "normal"):
            _, status, r = desk.execute(rid, "PART01", case)
            assert status == ("completed" if case == "normal" else "latched")
            assert r["section_sizes"] == [39, 41]
        assert desk.snapshot()["alarms"] == 1
