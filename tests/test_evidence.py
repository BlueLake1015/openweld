# SPDX-License-Identifier: Apache-2.0
"""Recorded-image interface and envelope regression tests. No machine transport."""

import csv
import io
import json

import numpy as np
import pytest

from openweld.cli import main
from openweld.tracking.junction import detect, digest, recorded
from openweld.tracking.texture import register
from openweld.tracking.zero_gap import PITCH
from tools.evidence_trial import OUT, example
from tools.material_bounds import BASE, FIELDS, labels, parse, template
from tools.production import read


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
    rows = read(OUT / "replay.csv")
    assert len(rows) == 144
    for r in rows:
        if r["case"] == "shift":
            assert r["retained"] == "1" and float(r["delta_error_px"]) < 2
        else:
            assert r["retained"] == "0"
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


@pytest.mark.parametrize("shift", [-7, -1, 0, 4, 9])
def test_texture(shift):
    rng = np.random.default_rng(12)
    pixels = rng.uniform(0.25, 0.55, (5, 2048))
    moved = np.roll(pixels, shift, axis=1) * 0.7 + 0.05
    assert all(v.offset_mm == pytest.approx(shift * PITCH, abs=1e-4) for v in register(pixels, moved))
    assert register(pixels, np.roll(pixels, 12, axis=1)) == (None, None)
    with pytest.raises(ValueError):
        register(pixels, moved[0])


def test_ambiguous():
    uniform = np.full((5, 2048), 0.5)
    periodic = uniform + 0.2 * np.sin(np.arange(2048) * np.pi / 4)
    for a in (uniform, periodic):
        assert register(a, a) == (None, None)
    data = read(OUT / "texture.csv")
    for case, accepted, wrong in [
        ("clean", 1184, 0),
        ("persistent scratch", 0, 0),
        ("shared bias", 1184, 1184),
        ("bad reference", 1184, 1184),
        ("no texture", 0, 0),
        ("one side slips", 0, 0),
        ("decorrelated", 0, 0),
    ]:
        rows = [r for r in data if r["case"] == case]
        assert len(rows) == 16
        assert sum(int(r["retained"]) for r in rows) == accepted
        assert sum(int(r["wrong_retained"]) for r in rows) == wrong


def sheet(items):
    f = io.StringIO()
    csv.writer(f).writerows([FIELDS, *items])
    return f.getvalue()


@pytest.mark.parametrize(
    "bad", [(1, "2"), (3, "nan"), (4, -1), (4, 0), (5, 0), (5, 2), (5, "inf"), (4, "")]
)
def test_bounds(tmp_path, bad):
    path = tmp_path / "bounds.csv"
    template(path)
    with pytest.raises(FileExistsError):
        template(path)
    with pytest.raises(ValueError):
        parse(path.read_text())
    rows = [[*key, 0.1, 0.02, BASE[i]] for i, key in enumerate(labels())]
    assert np.allclose(parse(sheet(rows)), BASE + 0.1)
    with pytest.raises(ValueError):
        parse(sheet(rows[:-1]))
    rows[0][bad[0]] = bad[1]
    with pytest.raises(ValueError):
        parse(sheet(rows))


def test_unreported_contact():
    results = read(OUT / "bounds.csv")
    assert len(results) == 14
    for r in results:
        assert r["release"] == "HOLD"
        if r["case"] in ("missing", "uniform", "understated"):
            assert r["strips"] == "0"
        if r["case"] == "local":
            assert r["strips"] == "234" and float(r["audit_gap_mm"]) >= 0.5
        if r["case"] == "shared error":
            assert float(r["audit_gap_mm"]) < 0


def test_streamed_follow():
    from openweld.tracking.texture import review_stream
    from tools.evidence_demo import lines, survey

    seed = 33000
    source = list(lines(seed, "scan"))
    clean = list(lines(seed, "clean"))
    for data, expected in [(clean, 74), (lines(seed, "scratch"), 0)]:
        records = list(review_stream(source, data, survey(seed)))
        assert len(records) == 95 and all(not r["machine_release"] for r in records)
        assert sum(r["point_yz_mm"] is not None for r in records) == expected
    for bad in (
        clean[:-1],
        [clean[1]],
        ["{}"],
        [clean[0].replace('"clean"', '"scan"')],
        [clean[0], clean[1].replace('"clean"', '"another"')],
        [clean[0].replace('"role":', '"role":"follow","role":')],
    ):
        with pytest.raises(ValueError):
            list(review_stream(source, bad, survey(seed)))
    with pytest.raises(ValueError):
        list(review_stream(source[:-1], clean, survey(seed)))


def test_page_install(tmp_path):
    from tools.evidence_page import page
    from tools.review_install import install

    text = page()
    assert text == (OUT / "review.html").read_text()
    assert "__DATA__" not in text and "https://" not in text
    assert (install(tmp_path) / "evidence.html").read_text() == text
