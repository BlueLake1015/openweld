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
from openweld.tracking.pilot import frames, profile, staged_targets
from tools.pilot_trial import CAL, SETUP, cloud, run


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
