"""Commissioning rehearsals only. No physical acceptance records."""

# SPDX-License-Identifier: Apache-2.0
import io
import json
from collections import Counter
from datetime import date

import pytest

from openweld.tracking.edge import parse as parse_position
from openweld.tracking.trace import parse
from tools.commission_pack import OUT, PHASES, assess, initialize
from tools.harness_review import CELL
from tools.pilot_cabinet import read, write
from tools.station_errors import compare
from tools.stop_review import review
from tools.trace_trial import first_collision
from tools.vendor_inputs import attachment

DATE = date(2026, 12, 23)


def test_diagnostics():
    with (OUT / "ambiguous.owtrace").open() as f:
        r = parse(f)
    assert r["diagnostic_only"] and not r["machine_release"]
    assert r["state"] == "ambiguous" and r["events_consumed"] == 39
    assert len(r["tail"]) == 32 and r["tail"][0][0] == 2250
    assert r["adjacent_edges"] == [
        {"axis": "X", "edge_tick": 10000, "strobe_tick": 10000, "offset_ns": 0}
    ]
    with (OUT / "done.owtrace").open() as f:
        r = parse(f)
    assert r["state"] == "done" and not r["adjacent_edges"] and r["captured_frames"] == 475
    with (OUT / "done.owtrace").open() as f, pytest.raises(ValueError):
        parse_position(f, period_ms=4)


@pytest.mark.parametrize(
    "bad", ["truncated", "extra", "checksum", "frequency", "size", "order", "bits", "broken"]
)
def test_bad_log(bad):
    data = (OUT / "ambiguous.owtrace").read_text()
    text = {
        "truncated": data[:-3],
        "extra": data + "x",
        "checksum": data.replace("2250", "2249"),
        "frequency": data.replace("5000000", "6000000"),
        "size": data.replace(",39,32", ",39,31"),
        "order": data.replace("2500,", "2250,"),
        "bits": data.replace("1695", "65536"),
        "broken": "",
    }
    with pytest.raises(ValueError):
        parse(io.StringIO(text[bad]))


def test_analytic_agreement():
    results = read(OUT / "timing.csv")
    assert len(results) == 200
    assert Counter(r["state"] for r in results) == {"done": 96, "ambiguous": 104}
    for r in results:
        pred = first_collision(*[int(r[k]) for k in ("period_ticks", "drift_ticks", "phase_ticks")])
        if r["state"] == "done":
            assert pred is None
        else:
            assert pred == (int(r["frames"]), r["axis"], int(r["strobe_tick"]), 0)


@pytest.mark.parametrize("mode", ["offline", "online"])
def test_bias(mode):
    truth = read(OUT / (mode + "-reference.csv"))
    data = read(OUT / (mode + "-observed.csv"))
    r = compare(truth, data, limit_mm=0.05)
    assert r["matched"] == 80 and len(r["outside_limit"]) == 80
    assert not r["machine_release"] and not r["missed"] and not r["spurious"]
    assert r["matched_error"]["bias_yz_mm"][0] == pytest.approx(0.1, abs=0.0002)
    data[4].update(state="lost", y_mm="", z_mm="")
    data[43].update(state="present", y_mm="290", z_mm="100")
    data[0].update(state="lost")
    r = compare(truth, data)
    assert r["missed"] == [4] and r["invalid"] == [0, 4] and r["spurious"] == [43]
    assert r["outside_limit"] is None and r["matched"] == 79
    for row in data:
        row.update(state="lost", y_mm="", z_mm="")
    r = compare(truth, data)
    assert not r["matched"] and r["matched_error"] is None and len(r["missed"]) == 80


@pytest.mark.parametrize(
    "field,value",
    [
        ("station", "2"),
        ("run", "wrong"),
        ("x_mm", "147.001"),
        ("y_mm", "NaN"),
        ("state", "absent"),
        ("z_mm", "inf"),
    ],
)
def test_bad_survey(field, value):
    a = read(OUT / "online-reference.csv")
    b = read(OUT / "online-observed.csv")
    b[4][field] = value
    with pytest.raises(ValueError):
        compare(a, b)


def test_stop_witness():
    data = read(CELL / "example-stop.csv")
    limits = json.loads((CELL / "example-synthetic-only.json").read_text())
    assert review(data, limits, witness_ms=10)["sampled_stop_interval_ms"] == 20
    data[1]["demand"] = "0"
    assert review(data, limits)["sampled_stop_interval_ms"] == 10
    for t in (7.5, 10, False, -1, float("nan")):
        with pytest.raises(ValueError):
            review(data, limits, witness_ms=t)
    assert len(read(OUT / "stops.csv")) == 13


def test_inventory():
    assert len(PHASES) == 12 and all(
        r["physical_status"] == "UNEXECUTED" for r in read(OUT / "phases.csv")
    )
    findings = read(OUT / "continuity.csv")
    assert Counter(r["fault"] for r in findings) == {"open": 21, "short": 210, "swap": 210}
    assert all(int(r["open_pairs"]) + int(r["unexpected_pairs"]) > 0 for r in findings)
    pairs = read(OUT / "switches.csv")
    assert len(pairs) == 384
    assert [r["assignment"] for r in pairs if r["grouped_match"] != r["individual_match"]] == [
        "X Y2 Y1 Z"
    ]
    assert sum(float(r["gap_mm"]) < 0 for r in read(OUT / "clearance.csv")) == 2
    repeated = read(OUT / "repeated.csv")
    assert len(repeated) == 24 and all(r["faults"] == "0" and r["bursts"] == "95" for r in repeated)
    assert (
        float(repeated[-1]["peak_y_mm"]) > 0.11 and float(repeated[-1]["peak_internal_follow_mm"]) < 0.01
    )


def test_unexecuted(tmp_path):
    p = tmp_path / "private"
    initialize(p)
    with pytest.raises(FileExistsError):
        initialize(p)
    result = assess(p, DATE)
    assert (
        result["missing"] == 34
        and not result["witnesses_authenticated"]
        and not result["machine_release"]
    )


def add_record(folder, row, record):
    (folder / record).write_text("Synthetic " + record)
    (folder / "criteria").write_text("Example only")
    row.update(
        status="OBSERVED",
        witness="example",
        date=DATE.isoformat(),
        instrument="fixture",
        machine_serial="test",
        configuration="A",
        approved_criteria="example",
        record=record,
        criteria_file="criteria",
        criteria_sha256=attachment(folder / "criteria"),
        record_sha256=attachment(folder / record),
    )


def register(folder, data):
    write(folder / "acceptance.csv", list(data[0]), [r.values() for r in data])
    return assess(folder, DATE)


def test_fat_sat(tmp_path):
    folder = tmp_path / "private"
    initialize(folder)
    data = read(folder / "acceptance.csv")
    add_record(folder, data[1], "sat")
    assert "without factory" in register(folder, data)["issues"][0][1]
    add_record(folder, data[0], "sat")
    assert "same attachment" in register(folder, data)["issues"][0][1]
    add_record(folder, data[0], "fat")
    data[1].update(status="DEVIATION", date="2026-01-01")
    r = register(folder, data)
    assert len(r["issues"]) == 2 and r["missing"] == 32 and not r["machine_release"]
    data[1].update(configuration="B")
    with pytest.raises(ValueError, match="mixed"):
        register(folder, data)
    data[1].update(configuration="A")
    (folder / "sat").write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        register(folder, data)


@pytest.mark.parametrize(
    "field,value",
    [
        ("witness", ""),
        ("status", "PASSED"),
        ("record", "../other"),
        ("date", "2099-01-01"),
        ("objective", "other"),
        ("stage", "ALT"),
    ],
)
def test_reject_evidence(tmp_path, field, value):
    folder = tmp_path / "private"
    initialize(folder)
    data = read(folder / "acceptance.csv")
    add_record(folder, data[0], "fat")
    data[0][field] = value
    with pytest.raises(ValueError):
        register(folder, data)


def test_regenerate_review(tmp_path):
    from tools.commission_page import generate

    generate(tmp_path)
    assert (tmp_path / "review.html").read_bytes() == (OUT / "review.html").read_bytes()


def test_impossible_trace():
    with pytest.raises(ValueError, match="layout"):
        parse(io.StringIO("OWTRACE1,5000000,20000,3,475,0,0\nEND,0\n"))
