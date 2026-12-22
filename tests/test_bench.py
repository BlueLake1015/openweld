"""Integration boundaries for the unpowered development cell."""

import configparser
import io
import json
import threading
import time
from urllib.request import urlopen
from zipfile import ZipFile

import pytest

from openweld.cli import main
from tools.bench_console import (
    OUT,
    ROOT,
    SHADOW,
    Feed,
    read_baseline,
    server,
    standalone,
)
from tools.drive_study import AXES, PD, read, resolve
from tools.hal_events import generate
from tools.latch_trial import trial


@pytest.mark.parametrize("lead", [4, 8])
def test_survey(lead):
    rows = [
        {"axis": axis, "plus_10_rev_mm": 10 * lead, "minus_10_rev_mm": -10 * lead, "return_mm": 0}
        for axis in AXES
    ]
    assert set(resolve(rows)["study_pulses_per_mm"].values()) == {3200 // lead}
    for fault in [
        {"axis": "X"},
        {"return_mm": 0.06},
        {"plus_10_rev_mm": 0},
        {"plus_10_rev_mm": "NaN"},
        {"plus_10_rev_mm": -10 * lead, "minus_10_rev_mm": 10 * lead},
        {"plus_10_rev_mm": 120 - 10 * lead, "minus_10_rev_mm": 10 * lead - 120},
    ]:
        with pytest.raises(ValueError):
            resolve([rows[0], {**rows[1], **fault}, *rows[2:]])
    with pytest.raises(ValueError):
        resolve(rows[:-1])


def netlist(name):
    d = PD.parent / name
    assert "Errors 0  Warnings 0" in (d / "erc.rpt").read_text()
    for message in ["DRC violations", "unconnected pads", "Footprint errors"]:
        assert f"Found 0 {message}" in (d / "drc.rpt").read_text()
    with ZipFile(d / "review-plots.zip") as z:
        assert z.testzip() is None
        assert sum(n.endswith(".drl") for n in z.namelist()) == 2
    return {(r["ref"], int(r["pin"])): r["net"] for r in read(d / "pins.csv")}


def test_pulse_board():
    p = netlist("OW-PD2")
    for j, key in enumerate(("STEP", "DIR"), 1):
        up = f"U{j}"
        q = f"Q{j}"
        assert [p[up, i] for i in range(1, 9)] == [
            key + "_RX",
            *(["COM"] * 4),
            key + "_N",
            key + "_P",
            "V485",
        ]
        assert p[f"J{j}", 1] == p[up, 7] and p[f"J{j}", 2] == p[up, 6]
        assert p[q, 2] == "V485"
        assert p[q, 3] == p[f"J{j + 2}", 1] == p[f"R{3 * j}", 1]
        assert p[q, 1] == p[f"R{3 * j - 2}", 1] == p[f"R{3 * j - 1}", 2]
        assert p[f"R{3 * j - 2}", 2] == p[up, 1]
    harness = read(PD / "harness.csv")
    assert len({r["reference"] for r in harness}) == len(harness) == 60
    assert {r["reference"] for r in harness if r["reference"].startswith("W")} == {
        f"W{101 + i}" for i in range(16)
    }
    cases = read(PD / "transient.csv")
    assert len(cases) == 32 and all(
        r["screen"] == "True" and float(r["max_edge_us"]) < 15 for r in cases
    )
    fit = json.loads((ROOT / "cad/arc_one/drivetrain/fit.json").read_text())
    assert set(fit["axes"]) == set(AXES)
    for axis, r in fit["axes"].items():
        assert r["unshimmed_min_gap_mm"] < 0 < r["shimmed_min_gap_mm"]
        assert not r["envelope_intersections_mm3"]
        assert (ROOT / f"cad/arc_one/drivetrain/{axis}.step").exists()


def test_latch_pins():
    p = netlist("OW-LAT")
    signals = [
        "XA",
        "XB",
        "Y1A",
        "Y1B",
        "Y2A",
        "Y2B",
        "ZA",
        "ZB",
        "STROBE",
        "WINDOW",
        "VALID",
        "GRAY0",
        "GRAY1",
        "GRAY2",
        "GRAY3",
        "GRAY4",
    ]
    for i, pad in enumerate([4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 21, 22]):
        gpio = f"GP{i + 2}"
        assert p[("J1", pad) if pad <= 20 else ("J2", 41 - pad)] == gpio
        assert {p[f"R{i + 1}", j] for j in (1, 2)} == {gpio, signals[i]}
    assert [p["J7", j] for j in (1, 2, 3)] == ["GND", "GRAY4", "GRAY3"]
    assert all(p[f"J{j}", 1] == "GND" for j in range(3, 8))
    assert (
        "pio_sm_set_consecutive_pindirs(io,sm,2,16,false)"
        in (ROOT / "firmware/latch/latch.c").read_text()
    )


def test_latch_trial_and_cli(tmp_path):
    survey, log, data = trial()
    assert data["pairs"] == 95 and not data["machine_release"]
    assert (OUT / "latch.csv").read_text() == log
    assert json.loads((OUT / "survey.json").read_text()) == survey
    args = [
        "track",
        "audit-latch",
        "--survey",
        str(OUT / "survey.json"),
        "--input",
        str(OUT / "latch.csv"),
        "--follow",
        str(SHADOW / "follow.json.gz"),
        "--out",
        str(tmp_path / "report.json"),
    ]
    assert main(args) == 0
    assert json.loads((tmp_path / "report.json").read_text()) == data


@pytest.mark.parametrize("column", [0, 1, 2, 3, 4, 5, 6])
def test_latch_reject(column):
    from openweld.tracking.latch import compare

    lines = (OUT / "latch.csv").read_text().splitlines()
    fields = lines[42].split(",")
    fields[column] = str(int(fields[column]) + 53)
    lines[42] = ",".join(fields)
    with pytest.raises(ValueError):
        compare(
            iter(lines),
            read_baseline(SHADOW / "follow.json.gz"),
            json.loads((OUT / "survey.json").read_text()),
        )


def test_machine_configuration():
    c = configparser.ConfigParser()
    c.read(ROOT / "motion/bench/gantry.ini")
    assert c["KINS"]["KINEMATICS"] == "trivkins coordinates=xyyz kinstype=BOTH"
    assert [int(c[f"JOINT_{i}"]["HOME_SEQUENCE"]) for i in range(4)] == [1, -2, -2, 0]
    assert [int(c[f"JOINT_{i}"]["MAX_LIMIT"]) for i in range(4)] == [380, 580, 580, 245]
    log = (OUT / "gantry.log").read_text()
    assert "Homed (1, 1, 1, 1)" in log and "STATUS=0" in log
    assert "0x0000005F  ow-shadow.acknowledged" in (OUT / "normal.log").read_text()
    assert "0x0000001E  ow-shadow.fault-code" in (OUT / "skew.log").read_text()
    assert "arrivals[95]" in generate()


def test_process_vectors():
    rows = read(OUT / "process.csv")
    for big in ("0", "1"):
        for fault in (*range(13), 14, 15, 16):
            sub = [r for r in rows if r["big_endian"] == big and int(r["scenario"]) == fault]
            if not fault:
                assert [int(r["phase"]) for r in sub] == [0, 10, 20, 30, 40, 50]
            else:
                assert int(sub[-1]["phase"]) == 90 and int(sub[-1]["fault"]) == {15: 1, 16: 2}.get(
                    fault, fault
                )
            assert sub[-1]["virtual_ready"] == sub[-1]["virtual_start"] == "0"


def test_observer():
    assert standalone() == (OUT / "station.html").read_text()
    ref = read_baseline(SHADOW / "scan.json.gz")
    events = (SHADOW / "follow.jsonl").read_text()
    for raw in [events[:-100], events + events, events.replace('"id": 0', '"id": 1', 1), "{"]:
        feed = Feed(ref)
        feed.consume(io.StringIO(raw))
        assert feed.snapshot()["status"] == "Rejected"
    feed = Feed(ref)
    feed.consume(io.StringIO(events))
    with server(feed, 0) as listener:
        worker = threading.Thread(target=listener.serve_forever, daemon=True)
        worker.start()
        try:
            with urlopen(f"http://127.0.0.1:{listener.server_port}/events", timeout=3) as response:
                data = json.load(response)
            assert data["status"] == "Complete" and len(data["rows"]) == 95
            assert data["rows"][0][2] == str(json.loads(events.splitlines()[0])["capture_ns"])
        finally:
            listener.shutdown()
            worker.join()
    feed.status = "Receiving"
    feed.last = time.monotonic() - 1
    assert feed.snapshot()["status"] == "Stale"


def test_scanner_callback_patch(tmp_path):
    import shutil
    import subprocess

    directory = ROOT / "integrations/scancontrol"
    rel = "third_party/scancontrol/micro_epsilon_scancontrol_driver/src/driver.cpp"
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / rel, target)
    subprocess.run(["git", "apply", directory / "registered.patch"], cwd=tmp_path, check=True)
    cpp = target.read_text()
    start = cpp.index("int ScanControlDriver::Profile2PointCloud()")
    end = cpp.index("/* Retrieve the current value", start)
    (tmp_path / "methods.inc").write_text(cpp[start:end])
    subprocess.run(
        ["c++", "-std=c++17", "-I", tmp_path, directory / "fixture.cpp", "-o", tmp_path / "verify"],
        check=True,
    )
    subprocess.run([tmp_path / "verify"], check=True)
