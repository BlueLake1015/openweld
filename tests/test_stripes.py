import json
from dataclasses import asdict

import numpy as np
import pytest

from openweld.cli import main
from openweld.tracking.gantry import Setup
from openweld.tracking.stripes import stripe_profile

H = [[1.61, 0, -6], [0, -1, 200], [0, 0, 1]]


def stripe(root=1024):
    x = 1.61 * np.arange(1280) - 6
    row = 200 + np.maximum(0, 150 - abs(x - root) * (150 / 425))
    image = np.zeros((800, 1280), dtype=np.uint8)
    base = np.floor(row).astype(int)
    # Centre of gravity falls between these two bright pixels.
    left = np.rint(149 * (1 - (row - base))).astype(int)
    image[base, np.arange(1280)] = 100 + left
    image[base + 1, np.arange(1280)] = 249 - left
    return image


def test_recorded_scan_and_replay(tmp_path):
    setup = Setup("groove", 100, 200, 50, 3, 1, 3, 2, 1024, 0.025, 0)
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps(asdict(setup)))
    stack, meta, plan, report = (
        tmp_path / f for f in ("imgs.npy", "meta.json", "plan.json", "report.json")
    )
    poses = [
        {"x_mm": 98 + i, "y_mm": 200, "capture_s": i / 3, "received_s": i / 3 + 0.04} for i in range(3)
    ]
    meta.write_text(json.dumps({"homography": H, "poses": poses}))
    np.save(stack, np.stack([stripe()] * 3))
    args = ["--stripe-stack", str(stack), "--input", str(meta)]
    assert main(["track", "scan", "--setup", str(cfg), "--out", str(plan), *args]) == 0
    assert json.loads(plan.read_text())["y_mm"] == pytest.approx([200] * 3, abs=0.01)
    np.save(stack, np.stack([stripe(1040)] * 3))
    replay = ["track", "replay", "--plan", str(plan), "--out", str(report), *args]
    assert main(replay) == 0
    out = json.loads(report.read_text())
    assert out["simulation_only"] and out["targets"][-1]["y_mm"] == pytest.approx(200.4, abs=0.03)
    report.unlink()
    poses[1]["received_s"] += 0.2
    meta.write_text(json.dumps({"homography": H, "poses": poses}))
    assert main(replay) == 2 and not report.exists()
    np.save(stack, np.stack([stripe()] * 2))
    assert main(replay) == 2 and not report.exists()


@pytest.mark.parametrize(
    "fault", ["blank", "double", "saturation", "edge", "dtype", "coverage", "singular", "fold"]
)
def test_reject_invalid(fault):
    image = stripe()
    matrix = np.array(H)
    if fault == "blank":
        image[:, 7] = 0
    elif fault == "double":
        image[50:52, 9] = 145
    elif fault == "saturation":
        image[200, 2] = 255
    elif fault == "edge":
        image[0, 6] = 110
    elif fault == "dtype":
        image = image.astype(float)
    elif fault == "coverage":
        matrix[0, 0] = 1.2
    elif fault == "singular":
        matrix[1] = 0
    elif fault == "fold":
        matrix[2, 0] = -0.002
    with pytest.raises(ValueError):
        stripe_profile(image, matrix)
