"""Numerical tests for the isolated Arc One dry-run interface."""

import gzip
import json
from dataclasses import replace

import numpy as np
import pytest

from openweld.cli import main
from openweld.tracking._weldscan.synthetic import make_profile
from openweld.tracking.detectors import locate
from openweld.tracking.gantry import Frame, Setup, plan, replay


@pytest.fixture
def cfg():
    return Setup("contrast", 100, 200, 50, 5, 1, 3, 2, 1024, 0.025, 0)


def stripe(x):
    return (0.8 - 0.55 * np.exp(-0.5 * ((np.arange(2048) - x) / 2) ** 2)).tolist()


def frames(cfg, offset=0):
    return [
        Frame(
            i * cfg.period,
            i * cfg.period + 0.04,
            cfg.x(i) - cfg.lead_mm,
            cfg.y_nominal_mm,
            stripe(1024 + offset),
        )
        for i in range(cfg.stations)
    ]


def test_detector_modes_and_burst():
    line = stripe(1024)
    blank = [0.8] * 2048
    for bad in (blank, [None] * 2048, line[:-1], np.minimum(line, stripe(1000))):
        with pytest.raises(ValueError):
            locate(bad, "contrast")
    assert locate([line, blank, stripe(1026)], "contrast") == pytest.approx(1025)
    assert locate([line, stripe(1026), stripe(1200)], "contrast") == pytest.approx(1025)
    for bad in ([line, blank, blank], [line, stripe(1030), stripe(1036)]):
        with pytest.raises(ValueError, match="majority"):
            locate(bad, "contrast")


def test_groove_and_flat_negative_controls():
    rng = np.random.default_rng(42)
    for depth in (150, 0):
        data, _ = make_profile(rng, 0, geometry={"left": 600, "width": 850, "root": 1025, "depth": depth})
        if depth:
            assert locate(data, "groove") == pytest.approx(1025, abs=2)
        else:
            with pytest.raises(ValueError):
                locate(data, "groove")
    with pytest.raises(ValueError):
        locate([None] * 2048, "groove")


def test_calibrated_axis_and_feedforward(cfg):
    cfg = replace(cfg, sensor_y_mm=0.1, mm_per_index=-0.025)
    ys = plan(cfg, frames(cfg, offset=8))
    assert ys == [199.9] * 5
    offline = list(replay(cfg, ys))
    assert all(r["y_mm"] == 199.9 and r["measured_mm"] is None for r in offline)
    seen = []

    def stream():
        for i, f in enumerate(frames(cfg, offset=-12)):
            seen.append(i)
            yield f

    targets = replay(cfg, ys, stream())
    first = next(targets)
    assert seen == [0]  # no peek at future sensor data
    assert first["x_mm"] == 100
    assert first["due_s"] == pytest.approx(2 / 3)
    assert first["measured_mm"] == pytest.approx(200.4)
    assert first["correction_mm"] == pytest.approx(0.25)
    assert list(targets)[-1]["y_mm"] == pytest.approx(200.4, abs=0.003)


@pytest.mark.parametrize(
    "changes",
    [
        {"lead_mm": 0},
        {"x_start_mm": 1},
        {"z_mm": 246},
        {"x_start_mm": 377},
        {"y_nominal_mm": np.nan},
        {"speed_mm_s": 26},
        {"stations": 1},
        {"spacing_mm": 0.0001},
        {"mm_per_index": 0},
    ],
)
def test_machine_limits(cfg, changes):
    with pytest.raises(ValueError):
        replace(cfg, **changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"capture_s": 0},
        {"received_s": 9},
        {"received_s": 0.1},
        {"x_mm": 100},
        {"y_mm": 600},
        {"profile": [None] * 2048},
        {"y_mm": np.nan},
        {"y_mm": 201.5},
    ],
)
def test_frame_fault_stops_at_bad_station(cfg, changes):
    data = frames(cfg)
    data[1] = replace(data[1], **changes)
    targets = replay(cfg, [200] * 5, data)
    assert next(targets)["x_mm"] == 100
    with pytest.raises(ValueError, match="station 1"):
        next(targets)
    with pytest.raises(StopIteration):
        next(targets)


def test_late_frame_and_incomplete_path(cfg):
    fast = replace(cfg, speed_mm_s=25, lead_mm=1)
    with pytest.raises(ValueError, match="arrived after"):
        plan(fast, frames(fast))
    for stream in (frames(cfg)[:-1], frames(cfg) * 2):
        with pytest.raises(ValueError):
            list(replay(cfg, [200] * 5, stream))
    for ys in ([200] * 4, [200, 200, 201, 200, 200], [200] * 4 + [np.inf], [600] * 5):
        with pytest.raises(ValueError):
            list(replay(cfg, ys))


def test_cli_round_trip_no_hardware(tmp_path, monkeypatch):
    def forbidden(*args):
        pytest.fail("tracking tried to open a machine")

    monkeypatch.setattr("openweld.io.supervisor.SupervisorWeldIO.__init__", forbidden)
    folder = tmp_path / "demo"
    assert main(["track", "demo", "--sensor", "contrast", "--out", folder.as_posix()]) == 0
    results = json.loads((folder / "results.json").read_text())
    assert results["simulation_only"]
    assert results["corrected"]["rms_mm"] < 0.1 * results["offline"]["rms_mm"]
    path = str(tmp_path / "plan.json")
    assert (
        main(
            [
                "track",
                "scan",
                "--setup",
                str(folder / "setup.json"),
                "--input",
                str(folder / "scan.jsonl.gz"),
                "--out",
                path,
            ]
        )
        == 0
    )
    for mode in ("offline", "corrected"):
        out = tmp_path / (mode + ".json")
        args = ["track", "replay", "--plan", path, "--out", str(out)]
        if mode == "corrected":
            args += ["--input", str(folder / "online.jsonl.gz")]
        assert main(args) == 0
        assert out.read_bytes() == (folder / out.name).read_bytes()
    with gzip.open(folder / "online.jsonl.gz", "rt") as f:
        invalid = tmp_path / "short.jsonl"
        invalid.write_text(f.readline())
    dest = tmp_path / "invalid.json"
    assert main(["track", "replay", "--plan", path, "--input", str(invalid), "--out", str(dest)]) == 2
    assert not dest.exists()
    with pytest.raises(SystemExit):
        main(["track", "replay", "--plan", path, "--out", str(dest), "--live"])


def test_calibrated_replay_moving_sensor_pose(cfg):
    raw = frames(cfg)
    # A moving carriage looking at a seam at fixed machine Y must estimate
    # the same world location, even when the pixel position changes.
    data = [replace(frame, y_mm=200 + i * 0.25, profile=stripe(1024 - 10 * i)) for i, frame in enumerate(raw)]
    assert plan(cfg, data) == [200] * 5
    assert [r["y_mm"] for r in replay(cfg, [200] * 5, data)] == [200] * 5


def test_groove_roundtrip_feedback(cfg):
    from openweld.tracking.demo import simulated_frame

    cfg = replace(cfg, sensor="groove")
    rng = np.random.default_rng(42)
    scan = [simulated_frame(cfg, rng, i, 200, 200, 0) for i in range(5)]
    ys = plan(cfg, scan)
    shifted = [simulated_frame(cfg, rng, i, 200, 200.4, 0) for i in range(5)]
    rows = list(replay(cfg, ys, shifted))
    assert rows[-1]["y_mm"] == pytest.approx(200.4, abs=0.07)
    assert rows[0]["correction_mm"] == pytest.approx(0.25)


def test_lateral_acceleration_and_speed_are_checked(cfg):
    cfg = replace(cfg, spacing_mm=0.1, speed_mm_s=10)
    with pytest.raises(ValueError, match="acceleration"):
        list(replay(cfg, [200, 200.1, 200, 200, 200]))
    with pytest.raises(ValueError, match="speed"):
        list(replay(cfg, [200, 200.3, 200.3, 200.3, 200.3]))


def test_stdin_dry_run_and_existing_output(cfg, tmp_path, monkeypatch):
    from dataclasses import asdict
    from io import StringIO

    setup = tmp_path / "setup.json"
    setup.write_text(json.dumps(asdict(cfg)))
    output = tmp_path / "dry.json"
    text = "\n".join(json.dumps(asdict(f)) for f in frames(cfg))
    args = ["track", "scan", "--input", "-", "--setup", str(setup), "--out", str(output)]
    monkeypatch.setattr("sys.stdin", StringIO(text))
    assert main(args) == 0
    assert json.loads(output.read_text())["y_mm"] == [200] * 5
    output.write_text("existing work")
    monkeypatch.setattr("sys.stdin", StringIO(text))
    assert main(args) == 2
    assert output.read_text() == "existing work"
