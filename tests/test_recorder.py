"""Instrument host simulation through USB text framing to the offline log reviewer."""

import io
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from openweld.cli import main
from openweld.tracking.gantry import Setup
from openweld.tracking.recorder import audit, fit_axis, read_log

DIR = Path(__file__).resolve().parents[1] / "firmware/recorder"
SETUP = Setup(**json.loads((DIR / "example-setup.json").read_text()))


def gauge():
    return json.loads((DIR / "example-gauge.json").read_text())


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    exe = tmp_path_factory.mktemp("recorder") / "capture"
    subprocess.run(
        ["cc", "-Wall", "-Werror", "-O2", "-std=c11", DIR / "test_capture.c", "-o", exe], check=True
    )
    return exe


def log(host, lead=30):
    return subprocess.check_output([host, str(lead)], text=True)


@pytest.mark.parametrize("lead", [30, 60])
def test_capture(host, lead):
    calibration = gauge()
    calibration["x"]["origin_mm"] = 143 - lead
    calibration["x"]["fit"][-1] = [64000, 160]
    result = audit(io.StringIO(log(host, lead)), replace(SETUP, lead_mm=lead), calibration, [290] * 95)
    assert result["exposures"] == 95
    assert result["trigger_poses"][-1]["x_mm"] == 237 - lead
    assert result["clock_peak_mm"] < 0.00002
    assert result["path_comparison"]["rms_mm"] == 0


def test_signed_gauge():
    g = fit_axis(300, [[100, -1], [500, -5]], [[150, -1.5], [300, -3]])
    assert g.position(200) == 298
    with pytest.raises(ValueError):
        g.position(-1)
    with pytest.raises(ValueError, match="residual"):
        fit_axis(300, [[100, -1], [500, -5]], [[150, -1.5], [300, 3]])
    with pytest.raises(ValueError, match="distinct"):
        fit_axis(300, [[100, -1], [500, -5]], [[100, -1], [300, -3]])


@pytest.mark.parametrize(
    "damage",
    [
        "header",
        "short",
        "gap",
        "overlap",
        "timing",
        "truncated",
        "reordered",
        "trigger",
        "trailing",
        "jump",
    ],
)
def test_damage(host, damage):
    lines = log(host).splitlines()
    if damage == "header":
        lines[0] = "OWCAP1,FAULT,5,5000"
    if damage == "short":
        del lines[6]
    if damage == "gap":
        lines[2] = "1,1001,12,0,0,0"
    if damage == "overlap":
        lines[2] = "1,1000,12,0,0,3"
    if damage == "timing":
        lines[2] = "1,1000,50,0,0,0"
    if damage == "truncated":
        lines.pop()
    if damage == "reordered":
        lines[3], lines[4] = lines[4], lines[3]
    if damage == "trigger":
        lines[1] = "0,0,0,0,0,0"
    if damage == "trailing":
        lines.append("END,0")
    if damage == "jump":
        lines[2] = "1,1000,1001,0,0,0"
    with pytest.raises(ValueError):
        audit(iter(lines), SETUP, gauge())


def test_cli(host, tmp_path):
    raw = tmp_path / "raw"
    out = tmp_path / "out"
    args = [
        "track",
        "audit-capture",
        "--setup",
        str(DIR / "example-setup.json"),
        "--gauge",
        str(DIR / "example-gauge.json"),
        "--input",
        str(raw),
        "--out",
        str(out),
    ]
    raw.write_text("OWCAP1,FAULT,5,0\n")
    assert main(args) == 2 and not out.exists()
    raw.write_text(log(host))
    assert main(args) == 0 and json.loads(out.read_text())["observation_only"]
    assert main(args) == 2


def test_illegal_start():
    with pytest.raises(ValueError):
        read_log(iter(["OWCAP1,100000,2", "0,5,0,0,0,0", "1,1000,1,1,0,0", "END,2"]))


def test_realized_y_trace(host, tmp_path):
    from tools.bench_validation import replay_log

    trace = [
        [10000, 0, 0, 0, 0, 290.0],
        [20000, 0, 0, 0, 0, 291.0],
        [30000, 0, 0, 0, 0, 289.0],
        [41334, 0, 0, 0, 0, 290.0],
    ]
    path = tmp_path / "trace.csv"
    with path.open("w") as f:
        replay_log(host, 30, trace, f)
    with path.open() as f:
        rec = audit(f, SETUP, gauge())
    assert rec["trigger_poses"][60]["y_mm"] == 291
    assert rec["trigger_poses"][90]["y_mm"] == 289
