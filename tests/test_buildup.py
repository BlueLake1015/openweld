"""Chronological material screen and STEP evidence for the updated recipe."""

import json
from zipfile import ZipFile

import numpy as np
import pytest

from tools.buildup import CAD, OUT, carrier, clearance, screen


def test_slab_interior_and_parallel():
    parts = np.array([[[-1, -1, 0], [1, 1, 1]]])
    a, b = np.array([0, 0, 4]), np.array([10, 0, 2])
    material = np.array([[4, -1, 6, 1, 3]])
    gap, i, j, u, hits = clearance(a, b, parts, material)
    assert gap == pytest.approx(-0.4) and i == j == 0 and u == 0.7 and hits == 1
    assert clearance(b, a, parts, material)[0] == pytest.approx(gap)
    assert clearance(a, b, parts, material + [0, 3, 0, 3, 0]) is None
    assert clearance(a, b, parts, material + [0, 2, 0, 2, 0]) is not None


def test_study():
    data = json.loads((OUT / "clearance.json").read_text())
    assert data["carrier"] == carrier()
    assert not any(r["candidates"] for r in data["carrier"].values())
    for name in ("offline", "updated", "raised"):
        d = data[name]
        assert d["screen"]["reference_box_candidates"] > 0
        assert not d["screen"]["added_box_candidates"]
        for key in ("low", "high"):
            r = d[key]
            assert not r["machine_release"]
            assert r["legs"] == 253 and r["strips"] == 234
            assert {a["action"] for a in r["minimum_by_action"]} == {
                "track",
                "approach",
                "retract",
                "return",
                "transfer",
            }
            assert all(a["prior_leg"] < a["leg"] for a in r["minimum_by_action"])
            collision = key == "high" and name != "raised"
            assert (r["nonpositive_pairs"] > 0) == collision
            assert (r["minimum"]["gap_mm"] < 0) == collision
    for bad in ((1, 1, 2), (0.5, 1, float("nan")), (-1, 2, 3)):
        with pytest.raises(ValueError, match="heights"):
            screen(data["updated"]["route"], bad)


def test_steps():
    folder = CAD.parent / "buildup"
    evidence = json.loads((folder / "solids.json").read_text())
    for label in ("low", "high", "raised"):
        record = evidence[label]
        assert record["leg"] == 244 and record["solids"] == 39
        assert not record["machine_release"]
        if label == "high":
            assert record["nozzle_overlap_mm3"] > 18 and record["nozzle_distance_mm"] == 0
        else:
            assert record["nozzle_overlap_mm3"] == 0 and record["nozzle_distance_mm"] > 0.94
        with ZipFile(folder / f"B28-{label}.step.zip") as z:
            assert z.namelist() == [f"B28-{label}.step"] and z.testzip() is None
    assert evidence["high"]["position_mm"] == evidence["low"]["position_mm"]
    assert np.subtract(evidence["raised"]["position_mm"], evidence["high"]["position_mm"]).tolist() == [
        0,
        0,
        1.5,
    ]
