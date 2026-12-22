"""Cross-check exported E24 records without requiring KiCad or OpenCascade."""

import zipfile

import pytest

from tools.pilot_cabinet import ROOT, read
from tools.terminal_review import CELL, DEST, schedule

CAD = ROOT / "cad/arc_one/extension"


def test_loom():
    def pins(name):
        return {(r["ref"], r["pin"]): r["net"] for r in read(CELL / name / "pins.csv")}

    breakout = pins("OW-B22")
    latch = pins("OW-LAT")
    for r in read(CELL / "inspection/reference.csv"):
        if r["group"] != "B22":
            continue
        ref, pin = r["node"].split()[1].split(".")
        assert r["net"].split("/")[1] == latch[ref, pin]
        net = latch[ref, pin] if pin != "1" else "RET" + ref[1:]
        assert breakout.pop((ref, pin)) == net
        assert breakout.pop(("J1" + ref[1:], pin)) == net
    assert not breakout


@pytest.mark.parametrize("name", ["LAT", "SIM", "SUP", "EA4", "PD2", "RX4", "B22"])
def test_board_reports(name):
    p = CELL / ("OW-" + name)
    assert "Errors 0  Warnings 0" in (p / "erc.rpt").read_text()
    for message in ["0 DRC violations", "0 unconnected pads", "0 Footprint errors"]:
        assert message in (p / "drc.rpt").read_text()
    with zipfile.ZipFile(p / "review-plots.zip") as f:
        assert f.testzip() is None and "REVIEW-ONLY.txt" in f.namelist()


def test_terminal_schedule():
    assert [[str(v) for v in row] for row in schedule()] == [
        list(r.values()) for r in read(DEST / "terminals.csv")
    ]
    assert len(read(DEST / "bundles.csv")) == 8


def test_additions():
    rows = read(CAD / "screen.csv")
    assert len(rows) == 22 and all(not r["candidates"] for r in rows)
    for r in read(CAD / "blanks.csv"):
        for d, c in [("width", "x"), ("height", "y")]:
            radius = float(r["diameter"]) / 2
            assert radius < float(r[c]) < float(r[d]) - radius
        assert (CAD / (r["part"] + ".dxf")).is_file()


def test_cabinet_sheet():
    pins = read(CELL / "OW-CAB2/pins.csv")
    assert len(pins) == 96
    for wire, controller, terminal, bundle, _, signal, end, _ in schedule():
        net = "_".join([wire, bundle.split("-")[1], signal])
        rows = [r for r in pins if r["net"] == net]
        assert len(rows) == 3
        assert rows[0]["device"] + "." + rows[0]["pin"] == controller
        assert rows[1]["device"] + "-" + rows[1]["pin"] == terminal
        if terminal.startswith("XE"):
            assert rows[2]["device"] + "." + rows[2]["pin"] == end


def test_assembly_records():
    import json

    report = json.loads((CAD / "assembly.json").read_text())
    assert report["roundtrip"] == report["retained"] + report["added"] == 1334
    assert report["new_part_intersections"] == [] and not report["machine_release"]
    cq = pytest.importorskip("cadquery")
    for name, count in (("G10", 11), ("C10", 3), ("F10B", 12), ("CAB2", 54)):
        obj = cq.importers.importStep(str(CAD / (name + ".step"))).val()
        assert obj.isValid() and len(obj.Solids()) == count
