# SPDX-License-Identifier: Apache-2.0
"""Recorded-image interface and envelope regression tests. No machine transport."""

import json

import numpy as np
import pytest

from openweld.cli import main
from openweld.tracking.junction import detect, digest, recorded
from tools.pilot_cabinet import ROOT, read

OUT = ROOT / "docs/results/evidence"


def example(kind, i, follow=False):
    """Known synthetic stripe coordinates for independent replay scoring."""
    y, x = np.ogrid[:360, :640]
    center = 298 + i * 2
    z = 174 + i
    if follow:
        center += 6
        z -= 4
    if kind == "step":
        height = z + 0.04 * (x - center) + np.where(x < center, -16, 16)
    elif kind == "bend":
        height = z - 0.24 * abs(x - center)
    elif kind == "break":
        height = z + 0.04 * (x - center)
    else:
        raise ValueError("unknown feature")
    band = 180 * np.exp(-0.5 * ((y - height) / 4) ** 2)
    if kind == "break":
        band[:, abs(x.ravel() - center) < 10] = 0
    rng = np.random.default_rng(i + 100 * int(follow))
    image = (band + rng.normal(12, 3, band.shape)).clip(0, 255).astype(np.uint8)
    return image, center, z


def stacks(tmp_path):
    a = tmp_path / "a.npy"
    b = tmp_path / "b.npy"
    for path in (a, b):
        np.save(path, np.stack([example(k, 1, path == b)[0] for k in ("step", "bend", "break")]))
    rows = [
        {"index": i, "sha256": digest(f), "point": p}
        for i, (f, p) in enumerate(zip(np.load(a), [[300, 175], None, [3, 10]], strict=True))
    ]
    data = {"schema": "openweld.junction.marks.v1", "shape": [3, 360, 640], "frames": rows}
    return a, b, data


def test_local_review(tmp_path):
    a, b, data = stacks(tmp_path)
    marks = tmp_path / "marks.json"
    marks.write_text(json.dumps(data))
    page = tmp_path / "mark.html"
    out = tmp_path / "inspect.json"
    assert main(["track", "mark-joints", "--input", str(a), "--out", str(page)]) == 0
    assert "data:image/png" in page.read_text() and "__FRAMES__" not in page.read_text()
    assert "http:" not in page.read_text() and "https:" not in page.read_text()
    command = [
        "track",
        "junction",
        "--input",
        str(a),
        "--follow",
        str(b),
        "--marks",
        str(marks),
        "--out",
        str(out),
    ]
    assert main(command) == 0
    report = json.loads(out.read_text())
    assert report["observation_only"] and not report["machine_release"]
    first, second, third = report["records"]
    assert np.linalg.norm(np.array(first["reviewed_delta_px"]) - [6, -4]) < 2
    assert second["reviewed_delta_px"] is None and third["reviewed_delta_px"] is None
    assert third["reference_review"] == "disagreement"
    assert main(command) == 2
    assert recorded(a, b)["records"][0]["reviewed_delta_px"] is None


@pytest.mark.parametrize(
    "event", ["order", "shape", "content", "short", "negative", "nan", "bool", "duplicate"]
)
def test_marks_require_intact_reference(tmp_path, event):
    a, b, data = stacks(tmp_path)
    row = data["frames"][0]
    if event == "order":
        data["frames"].reverse()
    elif event == "shape":
        data["shape"][1] = 640
    elif event == "content":
        row["sha256"] = digest(np.load(b)[0])
    elif event == "short":
        data["frames"].pop()
    else:
        row["point"] = [{"negative": -1, "nan": np.nan, "bool": True, "duplicate": 12}[event], 0]
    raw = json.dumps(data)
    marks = tmp_path / "marks.json"
    marks.write_text(raw.replace('"index": 0', '"index": 2,"index": 0') if event == "duplicate" else raw)
    with pytest.raises(ValueError):
        recorded(a, b, marks)


def test_wrong_stack(tmp_path):
    a, b, _ = stacks(tmp_path)
    for value in (
        np.zeros((2, 360, 640), np.uint8),
        np.zeros((3, 360, 640)),
        np.zeros((3, 12, 16), np.uint8),
    ):
        np.save(b, value)
        with pytest.raises(ValueError):
            recorded(a, b)
    for level in (0, 255):
        assert detect(np.full((300, 400), level)) is None


def test_trial_images():
    photos = read(OUT / "junction.csv")
    prior = {
        r["grey_sha256"]: r["annotation_sha256"]
        for r in read(OUT.parent / "product/ridge.csv")
        if r["set"] == "exp_ori" and r["duplicate"] == "0"
    }
    assert len(photos) == len(prior) == 440
    assert {r["grey_sha256"]: r["annotation_sha256"] for r in photos} == prior
    assert sum(bool(r["delta_error_px"]) and float(r["delta_error_px"]) <= 2 for r in photos) == 390
    assert sum(bool(r["follow_error_px"]) and float(r["follow_error_px"]) > 20 for r in photos) == 77
