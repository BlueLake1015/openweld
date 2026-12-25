"""Engineering regression and negative controls for Batches 35–38."""

# SPDX-License-Identifier: Apache-2.0
import json
from collections import Counter

import numpy as np
import pytest

from openweld.tracking.guarded import (
    Height,
    StripGuard,
    line_witness,
    reserve,
    select_drift,
)
from openweld.tracking.synchronization import TimingHold
from tools.control_trial import OUT as CTRL
from tools.control_trial import book
from tools.electronics_trial import OUT as ELEC
from tools.electronics_trial import VARIANT, assembly, budget, response
from tools.frame_trial import CENTER, analyze, element, geometry
from tools.frame_trial import OUT as MECH
from tools.review_install import install, version
from tools.robust_trial import changes
from tools.twin_trial import SCENARIOS, cases, read, scenario, studies


def guard():
    return StripGuard(np.full(234, 1.3), np.ones(234))


@pytest.mark.parametrize(
    "event",
    [
        None,
        Height(1, 10, 1.0),
        Height(0, -1, 1.0),
        Height(0, 51, 1.0),
        Height(0, 9, 1.0),
        Height(0, 10, np.nan),
        Height(0, 10, 1.4),
        Height(0, 10, 0.5),
        Height(0, 10, True),
        Height(False, 10, 1.0),
    ],
)
def test_bad_height_latches(event):
    review = guard()
    with pytest.raises(ValueError):
        review.observe(event, 50)
    assert review.count == 0
    with pytest.raises(ValueError, match="closed"):
        review.observe(Height(0, 12, 1.0), 50)


def test_sequential():
    g = guard()
    for i in range(234):
        assert g.observe(Height(i, 100 * i, 0.98), 100 * i + 5) == pytest.approx(0.295)
    g.finish()
    with pytest.raises(ValueError):
        g.observe(Height(234, 23400, 0.98), 23405)
    g = guard()
    with pytest.raises(ValueError, match="incomplete"):
        g.finish()
    with pytest.raises(ValueError):
        g.observe(Height(0, 1, 1.0), 10)


@pytest.mark.parametrize("candidate,ok", [(None, False), ((290, 100), True), ((290.008, 100), False)])
def test_veto(candidate, ok):
    assert (line_witness(candidate, [290, 290.001, 289.999]) is not None) == ok


@pytest.mark.parametrize("bad", [[290, 290], [290, np.nan, 290], [290, 290.02, 290]])
def test_disagreement(bad):
    with pytest.raises(ValueError):
        line_witness((290.0, 100.0), bad)


def test_choice():
    h = [[t, t * 0.002, t * 0.003] for t in [-6, -4, -2, 0]]
    t = np.arange(1, 21)[:, None]
    data = np.column_stack([t, t * [0.002, 0.003]])
    r = {"capture_s": 20.5, "ready_s": 20.52, "target": [290, 100]}
    assert select_drift(r, 35, h, data)[2] == (False, False)
    data[:, 2] += 0.00004 * t[:, 0] ** 2
    assert select_drift(r, 35, h, data)[2] == (False, True)
    with pytest.raises(ValueError):
        select_drift(r, 35, h, data[:-1])
    data[-1, 2] += 0.01
    with pytest.raises(ValueError):
        select_drift(r, 35, h, data)


@pytest.mark.parametrize(
    "edges", [[[9900, 11000]] * 3, [[9900, 10000]] * 4, [[9900, 9901, 11000]] * 4, [[9980, 11000]] * 4]
)
def test_bad_reservations(edges):
    with pytest.raises(TimingHold):
        reserve(0, 8000, 0, edges)


def test_timing():
    rows = read(CTRL / "timing.csv")
    assert Counter(r["planned"] for r in rows) == {"complete": 351, "clock": 32, "no slot": 1}
    for r in rows:
        if r["planned"] == "complete":
            assert int(r["min_ticks"]) >= 7 and int(r["count"]) == 475
            assert int(r["C_verified"]) == 1
    for seed, _, axes, delays, ppm in changes():
        if seed in (0, 1, 261):
            assert book(axes, delays, ppm)[1] == rows[seed]["planned"]


def test_counterexamples():
    for r in read(CTRL / "clearance.csv"):
        k = r["case"]
        if k == "shared bias":
            assert r["result"] == "complete" and float(r["prefix_gap_mm"]) < 0
        if k == "unexpected":
            assert r["result"] == "clearance" and float(r["prefix_gap_mm"]) >= 0.5
        if k == "step":
            assert r["result"] == "clearance" and float(r["prefix_gap_mm"]) < 0
    optical = read(CTRL / "optical.csv")
    for title, expected in [
        ("clean", 144),
        ("onset scratch", 0),
        ("late scratch", 0),
        ("shared bias", 144),
    ]:
        assert sum(int(x["witnessed"]) for x in optical if x["case"] == title) == expected


def test_external():
    rows = read(CTRL / "images.csv")
    previous = {
        r["grey_sha256"]
        for key in ["adaptive/external", "product/ridge"]
        for r in read(CTRL.parent / (key + ".csv"))
    }
    assert len(rows) == 462 and all(r["grey_sha256"] not in previous for r in rows)
    for name in ("original", "shift", "occlusion"):
        selected = [r for r in rows if r["case"] == name]
        assert len({r["grey_sha256"] for r in selected}) == 154
        assert sum(int(r["supported_within5"]) - int(r["ridge_within5"]) for r in selected) > 0


@pytest.mark.parametrize("axis", range(3))
def test_beam(axis):
    length = 0.5
    basis, k, area, I, _ = element(np.zeros(3), length * np.eye(3)[axis], 0.04, 0.002)
    global_k = basis.T @ k @ basis
    assert np.allclose(global_k, global_k.T)
    compliance = np.linalg.inv(global_k[6:, 6:])
    assert compliance[axis, axis] == pytest.approx(length / (69e9 * area))
    for j in range(3):
        if j != axis:
            assert compliance[j, j] == pytest.approx(length**3 / (3 * 69e9 * I))


def test_mesh():
    coarse, _ = analyze(CENTER, True, 3, 7.444, n=2)
    fine, _ = analyze(CENTER, True, 3, 7.444, n=4)
    assert 0 < abs(coarse[0] / fine[0] - 1) < 0.01
    assert abs(coarse[4] - fine[4]) < 0.001
    with pytest.raises(ValueError):
        geometry(CENTER + 1000, True)
    assert len(read(MECH / "modes.csv")) == 72


def test_rotary():
    from pathlib import Path

    import cadquery as cq

    from cad.arc_one.gimbal import __file__ as source

    folder = Path(source).with_name("gimbal")
    rows = read(folder / "rotary_pairs.csv")
    for pose, count in [("neutral", 13), ("tilted", 13), ("revised", 12), ("revised-tilted", 12)]:
        model = cq.importers.importStep(str(folder / (pose + ".step"))).val()
        assert len(model.Solids()) == count and model.isValid()
        pairs = [r for r in rows if r["pose"] == pose]
        assert len(pairs) == count * (count - 1) // 2
        assert any(float(r["overlap_mm3"]) > 0 for r in pairs) == (not pose.startswith("revised"))
    assert sum(r["in_range"] == "0" for r in read(folder / "travel.csv")) == 63


def test_board():
    rows = list(assembly())
    assert len(rows) == 65 and len({r[0] for r in rows}) == 8
    assert all(r[-2] > 0 for r in rows if r[0] == VARIANT.name)
    assert sum(r["value"] == "330R" for r in read(VARIANT / "parts.csv")) == 16
    for r in read(ELEC / "spice330.csv"):
        assert abs(float(r["rising_ns"]) - float(r["step_ns"])) < 0.01
    assert [sum(r[5] < 0 for r in response() if r[0] == v) for v in (1000, 330)] == [8, 4]


def test_budget():
    data = list(budget())
    assert len(data) == 216
    assert sum(min(r[6:9]) < 0 for r in data if r[1] == "original") == 32
    assert all(min(r[6:9]) > 0 for r in data if r[1] == "separate IPC")
    assert max(r[11] for r in data if r[1] == "cooling loss") > 50


@pytest.mark.parametrize("case", SCENARIOS)
def test_trace(case):
    rows = list(scenario(studies(), case))
    assert len(rows) == 120
    if case == "cooling loss":
        assert next(r[1] for r in rows if r[-1]) == 1620
    if case == "nominal":
        assert not any(r[-1] for r in rows)
    alarms = [r[-1] for r in rows if r[-1]]
    if alarms:
        assert [r[-1] for r in rows[-len(alarms) :]] == alarms


def test_combined():
    result = list(cases(studies()))
    assert len(result) == 20 and all(r[-1] == "HOLD" for r in result)
    for mode in ("online", "offline"):
        table = {r[1]: r for r in result if r[0] == mode}
        assert table["nominal"][2] == 234
        assert table["unbounded rise"][2] == 156
        assert table["unexpected rise"][4] == "rise exceeded"
        assert {k for k, v in table.items() if v[-2]} == {"unexpected rise", "common bias"}


def test_install(tmp_path):
    target = install(tmp_path)
    assert install(tmp_path) == target
    assert not json.loads((target / "manifest.json").read_text())["machine_release"]
    (target / "index.html").write_text("changed")
    with pytest.raises(ValueError):
        version(target)
    with pytest.raises(ValueError):
        install(tmp_path)
    assert (target / "index.html").read_text() == "changed"


@pytest.mark.parametrize(
    "event", ["order", "double", "missing", "height", "after", "nan", "silent", "over"]
)
def test_predicted_rise_latches(event):
    from openweld.tracking.guarded import RiseReview

    g = RiseReview(np.full(234, 1.3), 0.05)
    with pytest.raises(ValueError):
        if event == "after":
            g.after(0, 1.0)
        g.before(
            1 if event == "order" else 0,
            None if event == "missing" else 0,
            {"height": 1.3, "nan": np.nan, "silent": None}.get(event, 1.18),
        )
        if event == "double":
            g.before(0, 0, 1.18)
        g.after(0, 1.4)
    assert g.failure and g.count == 0
    with pytest.raises(ValueError, match="closed"):
        g.before(0, 0, 1.0)


def test_twin_missing_input():
    inputs = studies()
    for r in inputs["modes"]:
        r["dynamic_x"] = "nan"
    with pytest.raises(ValueError):
        list(scenario(inputs, "nominal"))


def test_pivot_kinematics():
    from tools.rotary_limits import study

    rows = list(study())
    assert [r[1] for r in rows] == [80, 80, 80, 80, 80, 28, 17]
    assert all(r[-1] == "HOLD" for r in rows)
    assert [list(map(str, r)) for r in rows] == [list(r.values()) for r in read(MECH / "pivot.csv")]


def test_hidden_step_still_rejected(tmp_path):
    from dataclasses import replace

    from tools.edge_trial import build, trial
    from tools.sync_trial import challenges, stimulus

    exe = tmp_path / "watch"
    build(exe, full_field=True, watch=True)
    for case, _, _, axes, delays in challenges():
        if case != "late speed step":
            continue
        unchanged = [replace(a, second=a.period) for a in axes]
        shots, _ = book(unchanged, delays, 0)
        raw = trial(exe, "scheduled", stimulus(axes, shots))
        assert raw.startswith("OWLAT3F,FAULT,9,")
