"""Simulation and static checks. No machine or transport calls."""

import base64
import csv
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from openweld.tracking.detectors import locate
from openweld.tracking.gantry import Frame
from openweld.tracking.pilot import (
    audit_status,
    frames,
    profile,
    ri_status,
    staged_targets,
)
from tools.pilot_trial import CAL, SETUP, cloud, run, sample


def test_end_to_end(tmp_path):
    out = tmp_path / "run"
    run(out)
    result = json.loads((out / "results.json").read_text())
    assert result["stations"] == 95
    assert result["baseline_rms_mm"] > 0.4 and result["target_rms_mm"] < 0.01
    assert result["minimum_commit_margin_s"] == pytest.approx(20 - 1 / 3 - 0.5 - 0.04)
    assert json.loads((out / "plan.json").read_text())["scancontrol"]["serial"] == CAL.serial
    with pytest.raises(ValueError, match="calibration"):
        list(frames(out / "scan.jsonl.gz", SETUP, replace(CAL, reference_z_mm=83)))


@pytest.mark.parametrize("big", [True, False])
def test_metric_cloud(big):
    line = profile(cloud(33, -0.46, big), SETUP, CAL)
    assert locate(line, "groove") == pytest.approx(978, abs=0.05)


@pytest.mark.parametrize(
    "fault", ["serial", "frame", "overlap", "truncated", "partial", "reflection", "gap", "fold"]
)
def test_cloud_reject(fault):
    entry = cloud(0, 0.0)
    if fault == "serial":
        entry["serial"] = "unidentified"
    elif fault == "frame":
        entry["frame_id"] = "base"
    elif fault == "overlap":
        entry["fields"][2]["offset"] = 0
    elif fault == "truncated":
        entry["data"] = entry["data"][:-4]
    elif fault == "partial":
        entry["width"] = 1024
    else:
        raw = np.frombuffer(base64.b64decode(entry["data"]), dtype="<f4").copy().reshape(-1, 8)
        if fault == "reflection":
            raw[550:670, 2] = np.inf
        elif fault == "gap":
            raw[1010:1016, 2] = 0
        else:
            raw[1024, 0] = raw[1025, 0]
        entry["data"] = base64.b64encode(raw.tobytes()).decode()
    with pytest.raises(ValueError):
        profile(entry, SETUP, CAL)


def test_mismatched_exposure(tmp_path):
    p = tmp_path / "record.jsonl"
    p.write_text(
        json.dumps({"format": "ow.scancontrol.1", "calibration": vars(CAL)})
        + "\n"
        + json.dumps({"exposure_id": 30, "pose": {"exposure_id": 31}, "cloud": cloud(30, 0)})
    )
    with pytest.raises(ValueError, match="exposure"):
        list(frames(p, SETUP))


def test_deadline():
    f = Frame(0, 0.04, 83, 290, profile(cloud(0, 0), SETUP, CAL))
    with pytest.raises(ValueError, match="commit"):
        next(staged_targets(SETUP, [290] * 95, [f], 19.7))


def test_decoder():
    data = bytes.fromhex(sample(0)["hex"])
    for order in ["big", "little"]:
        b = bytearray(data)
        b[8:10] = (1234).to_bytes(2, order)
        b[10:12] = (456).to_bytes(2, order)
        status = ri_status(b, order)
        assert status["voltage_v"] == 12.34 and status["current_a"] == 45.6
    with pytest.raises(ValueError):
        ri_status(data[:-1], "big")


@pytest.mark.parametrize(
    "fault",
    ["heartbeat", "gap", "motion", "current", "touch", "collision", "error", "overload", "warning"],
)
def test_feedback_faults(fault):
    rows = [sample(i) for i in range(31)]
    if fault == "heartbeat":
        for r in rows:
            r["hex"] = rows[0]["hex"]
    elif fault == "gap":
        del rows[4:9]
    else:
        offset, mask = {
            "motion": (1, 2),
            "current": (0, 16),
            "touch": (0, 128),
            "collision": (1, 1),
            "error": (17, 1),
            "overload": (1, 8),
            "warning": (0, 4),
        }[fault]
        data = bytearray.fromhex(rows[11]["hex"])
        data[offset] ^= mask
        rows[11]["hex"] = data.hex()
    with pytest.raises(ValueError):
        audit_status(rows, "big")


def test_monitor_pin_map():
    root = Path(__file__).resolve().parents[1]
    d = root / "hardware/arc_one/pilot/monitor"

    def read(path):
        with path.open() as f:
            return list(csv.DictReader(f))

    wis = {
        r["signal"]: r
        for r in read(root / "electrical/netlist.csv")
        if r["circuit_cell"].startswith("24V opto")
    }
    cables = read(d / "harness.csv")
    schematic = ET.parse(d / "nets.xml")
    nodes = {
        n.attrib["ref"] + "." + n.attrib["pin"]: net.attrib["name"].lstrip("/")
        for net in schematic.findall(".//nets/net")
        for n in net.findall("node")
    }
    assert len(cables) == 11
    assert {r["net"] for r in cables} == set(wis) | {"3V3", "GND_A", "GND_B"}
    upstream = read(root / "hardware/arc_one/electrical/feedback.csv")
    for row in cables:
        n = row["net"]
        pin = row["pico_pin"]
        socket = "J3." + pin if int(pin) <= 20 else "J4." + str(41 - int(pin))
        assert nodes[socket] == nodes[row["monitor"]] == n
        if n in wis:
            assert wis[n]["pico_pin"] == pin
            assert any(
                r["signal"] == n and r["board"] == row["board"] and r["logic"] == row["logic"]
                for r in upstream
            )
    assert all(nodes[f"J3.{i}"].startswith("unconnected-") for i in range(12, 21))
    assert not re.search(
        r"gpio_(put|set_mask)|GPIO_OUT", (root / "firmware/monitor/monitor.c").read_text()
    )


def test_ros_message_adapter(tmp_path):
    from types import SimpleNamespace

    from openweld.tracking.pilot import registered_record

    c = cloud(17, 0.0)
    msg = SimpleNamespace(
        header=SimpleNamespace(frame_id=CAL.frame_id, stamp=None),
        fields=[SimpleNamespace(**v) for v in c["fields"]],
        data=base64.b64decode(c["data"]),
        **{k: c[k] for k in ("height", "width", "row_step", "point_step", "is_bigendian")},
    )
    pose = {"exposure_id": 17, "capture_s": 0.0, "x_mm": 83, "y_mm": 290}
    with pytest.raises(ValueError):
        registered_record(msg, serial=CAL.serial, exposure_id=16, pose=pose, received_s=0.04)
    entry = registered_record(msg, serial=CAL.serial, exposure_id=17, pose=pose, received_s=0.04)
    assert c == entry["cloud"]
    path = tmp_path / "cloud.jsonl"
    path.write_text(
        json.dumps({"format": "ow.scancontrol.1", "calibration": vars(CAL)}) + "\n" + json.dumps(entry)
    )
    f = next(frames(path, SETUP))
    assert f.capture_s == 0.0 and f.received_s == 0.04
    assert locate(f.profile, "groove") == pytest.approx(1024, abs=0.05)
