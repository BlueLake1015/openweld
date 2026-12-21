import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from openweld.cli import main
from openweld.tracking.metric import GRID, KINDS, analyze, feature, load_scans
from tools.metric_trials import fixture
from tools.pilot_trial import SETUP, capture

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("kind", KINDS)
def test_reconstruct(kind, tmp_path):
    data, truth = fixture(kind, 2, 60)
    result = analyze(data)
    assert (result["first_x_mm"], result["last_x_mm"]) == (147, 233)
    target = np.array([p["target_yz_mm"] for p in result["targets"]])
    assert np.max(abs(target - truth)) < 0.025
    assert np.ptp(target[:, 1]) > 0.1
    out = tmp_path / "review.json"
    assert (
        main(
            [
                "track",
                "metric",
                "--input",
                str(ROOT / f"docs/results/metric/{kind}.json.gz"),
                "--out",
                str(out),
            ]
        )
        == 0
    )
    assert json.loads(out.read_text())["simulation_only"]


@pytest.mark.parametrize(
    "damage",
    [
        "missing",
        "delayed",
        "duplicate",
        "split",
        "wrong_kind",
        "flat",
        "glare",
        "tack",
        "height",
        "shift",
        "edge",
        "no-return",
    ],
)
def test_metric_rejects(damage):
    job, _ = fixture("groove")
    r = job["follow"][40]
    if damage == "missing":
        job["scan"].pop()
    if damage == "delayed":
        r["ready_s"] += 0.15
    if damage == "duplicate":
        r["id"] = 39
    if damage == "split":
        job["scan"][44]["height_mm"] = [0] * 601
    if damage == "wrong_kind":
        job["joint"] = "lap"
    if damage == "flat":
        r["height_mm"] = [0] * 601
    if damage == "glare":
        r["height_mm"][10:20] = [7] * 10
    if damage == "tack":
        r["height_mm"][244:341] = [0.5] * 97
    if damage == "height":
        r["z_mm"] += 1
    if damage == "shift":
        r["y_mm"] += 2
    if damage == "edge":
        job["scan"][2] = dict(job["scan"][2], height_mm=r["height_mm"])
    if damage == "no-return":
        r["height_mm"][250] = None
    with pytest.raises(ValueError):
        analyze(job)


def test_lap_handedness_and_outliers():
    z = np.where(GRID < 0.3, 1.0, -0.2)
    z[300] = 5.5
    y, h = feature("lap", z)
    assert y == pytest.approx(0.30, abs=0.012)
    assert h == pytest.approx(-0.2)


def test_contrast_without_visible_mark_is_rejected():
    j, _ = fixture("contrast")
    for p in j["scan"]:
        p["intensity"] = [0.75] * 2048
    with pytest.raises(ValueError):
        analyze(j)


def test_metric_registration(tmp_path):
    setup = replace(SETUP, lead_mm=30)
    path = tmp_path / "scan.jsonl.gz"
    capture(path, np.full(95, 290.0), np.full(95, 290.0), setup)
    job = load_scans(setup, "groove", path, path)
    assert len(job["scan"]) == 95
    y, z = feature("groove", job["scan"][0]["height_mm"])
    assert y == pytest.approx(0, abs=0.001)
    assert z == pytest.approx(-1.5, abs=0.001)
    # A full-length groove cannot establish boundaries.
    with pytest.raises(ValueError, match="boundary"):
        analyze(job)
