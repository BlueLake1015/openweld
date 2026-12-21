import json
import subprocess

import pytest

from tools.build_console import build
from tools.cell_package import OUT, boards, cost, power, read, sheets
from tools.metric_motion import KINDS, ROOT, simulate
from tools.stop_review import review


def test_bill_of_materials():
    data = json.loads((OUT / "summary.json").read_text())
    equipment = read(OUT / "equipment.csv")
    assert len({r["id"] for r in equipment}) == len(equipment)
    assert cost(equipment) == data["pricing"]
    assert data["pricing"]["total"] is None
    assert power(read(OUT / "power.csv")) == data["loads"]
    assert data["loads"]["24V"]["unknown"]
    assert [list(r.values()) for r in read(OUT / "board-bom.csv")] == [
        list(map(str, v)) for v in boards()
    ]
    assert all(v[-2] == 0 for v in boards() if v[-1] == "DNP")


def test_mesa_interfaces():
    pins = read(OUT / "interfaces.csv")
    assert len(pins) == sum(len(p[2]) for p in sheets())
    assert len({p["wire"] for p in pins}) == len(pins)
    assert len({p["from"] for p in pins if p["sheet"] == "LC-01" and p["status"] == "HOLD"}) == 16
    assert len({p["to"] for p in pins if p["sheet"] == "LC-02"}) == 16
    assert all(r["status"] == "HOLD" for r in read(OUT / "functions.csv"))


def test_stop_review():
    limits = json.loads((OUT / "example-synthetic-only.json").read_text())
    rows = read(OUT / "example-stop.csv")
    result = review(rows, limits)
    assert result["sampled_stop_interval_ms"] == 20
    assert not result["release_authorized"]
    with pytest.raises(ValueError):
        review(rows[:-1], limits)
    with pytest.raises(ValueError):
        review(rows, {})
    for i, key, value in [
        (2, "moving", "1"),
        (4, "start", "1"),
        (3, "reset", "1"),
        (7, "x_mm", "100.14"),
        (4, "z_held", "0"),
        (6, "laser", "1"),
        (4, "energized", "1"),
        (3, "time_ms", "29"),
        (6, "reset", "1"),
        (3, "x_mm", "nan"),
    ]:
        bad = [r.copy() for r in rows]
        bad[i][key] = value
        with pytest.raises(ValueError):
            review(bad, limits)


def test_console_and_planner(tmp_path):
    d = ROOT / "docs/results/metric"
    assert build() == (d / "console.html").read_text()
    subprocess.run(["make", "-C", ROOT / "motion", f"BUILD={tmp_path}", "all"], check=True)
    for kind in KINDS:
        record = json.loads((d / f"{kind}-review.json").read_text())
        result = simulate(record, tmp_path / "metric")
        assert result["simulation_only"] and max(result["peak_yz_mm"]) < 0.002
        record["targets"][5]["target_yz_mm"][1] += 1
        with pytest.raises(ValueError):
            simulate(record, tmp_path / "metric")
