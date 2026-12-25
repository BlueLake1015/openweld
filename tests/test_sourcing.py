# SPDX-License-Identifier: Apache-2.0
from datetime import date

import pytest

from tools.pilot_cabinet import write
from tools.sourcing import (
    CAD,
    INTAKE,
    OUT,
    alternatives,
    geometry,
    requests,
    screen,
    screen_curve,
)


def test_supplier_holds():
    review = screen(INTAKE / "blank", date(2026, 12, 24))
    assert len(list(requests(review))) == 56
    assert all(r["release"] == "HOLD" for r in review["phases"].values())
    assert len(review["pricing"]["missing"]) == 89
    assert len(review["open_stock_conflicts"]) == 10
    assert not review["purchase_authorized"] and not review["machine_release"]
    assert [r[3:6] for r in alternatives()] == [
        [140.0, 10.0, 65.0],
        [140.0, 10.0, 65.0],
        [110.0, 10.0, 65.0],
    ]


def test_step():
    data = geometry(CAD / "T33.step")
    assert data["release"] == "HOLD" and not data["alignment_verified"]
    assert data["extent_mm"] == [20, 20, 110]


def curve(folder, values):
    (folder / "source.txt").write_text("simulated data")
    write(folder / "curve.csv", (OUT / "curve.csv").read_text().strip().split(","), values)
    return list(screen_curve(folder))


def test_torque(tmp_path):
    p = ["23HS22-2804S", "EM542S", "study", 125, 0.5, "source.txt"]
    rows = curve(tmp_path, [p])
    assert len(rows) == 8 and all(r["release"] == "HOLD" for r in rows)
    assert sum(r["available_Nm"] is None for r in rows) == 7
    assert rows[-1]["residual_Nm"] == pytest.approx(-0.36099)
    with pytest.raises(ValueError):
        curve(tmp_path, [p, p])


@pytest.mark.parametrize(
    "index,value",
    [(0, "other"), (1, "unknown"), (2, ""), (3, 0), (3, "nan"), (4, -1), (4, "inf"), (5, "../outside")],
)
def test_bad_curve(tmp_path, index, value):
    p = ["23HS22-2804S", "EM542S", "study", 125, 0.5, "source.txt"]
    p[index] = value
    with pytest.raises(ValueError):
        curve(tmp_path, [p])


def test_private_rails(tmp_path):
    import json

    from tools.sourcing import RAILS, forms, rail_template

    base = tmp_path / "blank"
    forms(base)
    assert (base / "rails.csv").read_bytes() == (OUT / "rails.csv").read_bytes()
    path = base / "request.json"
    data = json.loads(path.read_text())
    data["150_procurement"]["stock_reconciliation_file"] = "rails.csv"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        screen(base, date.today())
    (base / "survey.txt").write_text("synthetic only")
    values = [row[:4] + [row[3], "0.1", "survey.txt"] for row in rail_template()]
    values[1][4] = "1100.1"
    values[2][4] = "1140"
    values[3][4:6] = ["1150", "50"]
    write(base / "rails.csv", RAILS.split(), values)
    report = screen(base, date.today())
    assert len(report["stock_intervals"]) == len(report["open_stock_conflicts"]) == 10
    assert [r["consistent_with"] for r in report["stock_intervals"][:4]] == [
        ["geometry_mm"],
        ["name_mm"],
        [],
        ["name_mm", "geometry_mm"],
    ]
    assert not report["machine_release"] and not report["purchase_authorized"]
    for index, value in [
        (0, "0000"),
        (3, "1234"),
        (4, "nan"),
        (5, "inf"),
        (5, "0"),
        (6, "rails.csv"),
        (6, "../bad"),
    ]:
        bad = values[0].copy()
        bad[index] = value
        write(base / "rails.csv", RAILS.split(), [bad, *values[1:]])
        with pytest.raises(ValueError):
            screen(base, date.today())
