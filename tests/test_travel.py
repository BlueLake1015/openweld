"""Reconcile saved component geometry and travel evidence without a CAD installation."""

import json
from collections import Counter

import numpy as np
import pytest

from openweld.tracking.metric import analyze
from tools.metric_trials import fixture
from tools.travel_review import (
    CAD,
    REPORT,
    audit,
    buffered,
    check,
    intervals,
    layout,
    rail_limits,
    read,
    scope,
    simulator,
)


@pytest.fixture(scope="module")
def study():
    model = layout()
    return intervals(*model), rail_limits(*model)


@pytest.fixture(scope="module")
def targets():
    return analyze(fixture("groove", 0, 60)[0])["targets"]


def test_source_inventory():
    rows = read(CAD / "source-solids.csv")
    bom = read(CAD / "source-bom.csv")
    assert len(bom) == 89
    assert sum(int(r["source_occurrences"]) for r in bom) == 1046
    assert sum(int(r["source_occurrences"]) * int(r["solids_each"]) for r in bom) == 1257
    assert sum(int(r["T30_retained"]) * int(r["solids_each"]) for r in bom) == 1233
    assert {int(r["id"]) for r in rows if r["motion"] == "removed"} == {1071, *range(1232, 1255)}
    counts = Counter((r["product"], int(r["occurrence"])) for r in rows)
    assert counts == Counter(
        {
            (r["product"], i + 1): int(r["solids_each"])
            for r in bom
            for i in range(int(r["source_occurrences"]))
        }
    )
    assert sum(r["product"] == "Linear Rail Guide - MGN12H" for r in rows) == 120
    stock = read(CAD / "stock.csv")
    assert Counter(float(r["delta_mm"]) for r in stock if r["status"] == "CONFLICT") == {100: 6, 150: 4}
    for r in stock:
        assert float(r["geometry_mm"]) - float(r["name_mm"]) == float(r["delta_mm"])


def test_conversion():
    assembly = json.loads((CAD / "assembly.json").read_text())
    pose = json.loads((CAD / "pose.json").read_text())
    assert assembly["roundtrip"] == 1286 and not assembly["new_part_intersections"]
    assert assembly["source_shift_mm"] == pose["source_shift_mm"]
    assert pose["source_shift_mm"][1] == -40 and pose["lead_mm"] == 60
    assert len(read(CAD / "head.csv")) == 21
    assert len(read(CAD / "static.csv")) == 32
    assert Counter(r["part"] for r in read(CAD / "bores.csv")) == {
        "T30": 12,
        "T31": 5,
        "T32": 9,
        "T33": 1,
        "T34": 1,
    }
    loads = json.loads((CAD / "load-study.json").read_text())
    assert loads["partial_kg"] == pytest.approx(4.444, abs=0.001)
    assert "T1-body-space" in loads["unknown_envelopes"]
    assert not assembly["machine_release"] and not loads["machine_release"]


def test_flag_interference():
    data = read(CAD / "flag.csv")
    assert len(data) == 110
    hits = {
        (float(r["z_rebase_mm"]), int(r["pilot_z_mm"]), int(r["against"]))
        for r in data
        if float(r["overlap_mm3"]) > 0.0001
    }
    assert (0, 100, 1084) in hits and (-40, 140, 1084) in hits and (0, 115, 1122) in hits
    assert not any(dz == -40 and z <= 130 for dz, z, _ in hits)


def test_legacy_and_limited_ranges(study):
    pairs, limits = study
    report = json.loads((REPORT / "review.json").read_text())
    assert limits[1][-1] == pytest.approx(511.6283)
    assert limits[2][-1] == pytest.approx(268.9674)
    assert report["original_z_upper_mm"] == pytest.approx(228.9674)
    assert len(pairs) == 1816
    old = simulator()
    assert check([old[1], old[1]], *study)["rail_end_margins_mm"]["Y"] < 0
    assert check([old[2], old[2]], *study)["added_box_candidates"]
    narrow = scope(*study)
    assert narrow == report["t30_simulation"]
    assert narrow["candidate_count"] == 298 and not narrow["added_candidates"]
    assert min(narrow["rail_margins_mm"]) > 0
    samples = read(REPORT / "sampled-contacts.csv")
    assert len(samples) == 3 * narrow["candidate_count"]
    low, high, _ = simulator("t30.ini")
    candidates = {(r[0], r[1]): 3 for r in pairs if np.all(low <= r[7:]) and np.all(high >= r[4:7])}
    assert Counter((r["first"], r["second"]) for r in samples) == candidates
    assert max(float(r["overlap_mm3"]) for r in samples) < 0.0001


def test_segment_interior(study):
    # Both ends miss the pin, but crossing it at this height flags the nozzle.
    a, b = [100, 270, 97], [180, 270, 97]
    pin = ["F14-locator-0", "T1-nozzle-space"]
    assert pin not in check([a, a], *study)["added_box_candidates"]
    assert pin not in check([b, b], *study)["added_box_candidates"]
    assert pin in check([a, b], *study)["added_box_candidates"]
    assert pin in check([b, a], *study)["added_box_candidates"]
    for end in ([float("nan"), 270, 97], [381, 270, 97], [100, 270]):
        with pytest.raises(ValueError):
            check([a, end], *study)


@pytest.mark.parametrize(
    "filename,fn,log",
    [("positions.csv", audit, "simulation.log"), ("buffered.csv", buffered, "buffered.log")],
)
def test_virtual_trace(filename, fn, log, study, targets):
    data = read(REPORT / filename)
    report = json.loads((REPORT / "review.json").read_text())["paths"]
    result = fn(data, targets, *study)
    assert result == report["linuxcnc" if fn == audit else "buffered"]
    assert not result["machine_release"] and not result["added_box_candidates"]
    assert "STATUS=0" in (REPORT / log).read_text()
    assert report["buffered"]["travel_s"] < report["linuxcnc"]["travel_s"]
    for key, value in [("elapsed_s", "0"), ("y2", "290.3"), ("x", "nan"), ("z", "105")]:
        bad = [r.copy() for r in data]
        bad[20][key] = value
        with pytest.raises(ValueError):
            fn(bad, targets, *study)
    with pytest.raises(ValueError):
        fn(data[:-1], targets, *study)


def test_viewer_data():
    page = (REPORT / "viewer.html").read_text()
    values = json.loads(page.split("const {meshes,discrete,continuous}=")[1].split(";\n")[0])
    assert len(values["meshes"]) == 31 and sum(m[2] for m in values["meshes"]) == 21
    assert len(values["continuous"]) == 1897
    assert len(values["discrete"]) == 1586
    assert "fetch(" not in page
