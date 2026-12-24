# SPDX-License-Identifier: Apache-2.0
from collections import Counter

import numpy as np
import pytest

from openweld.tracking.forecast import forecast, predict_layer, rotary
from openweld.tracking.zero_gap import DualGainReview
from tools.adaptive_trial import OUT, read
from tools.stripe_stress import continuous
from tools.zero_gap_trial import bursts, survey


def prediction():
    row = {"capture_s": 10.4, "ready_s": 10.5, "target": [290.0, 100.0]}
    history = [[t, t * 0.002, t * 0.003] for t in (-6, -4, -2, 0)]
    samples = np.array([[t, t * 0.002, t * 0.003] for t in range(1, 11)])
    return row, history, samples


def test_linear():
    row, history, witness = prediction()
    _, delta = forecast(row, 30.4, history, witness)
    assert np.allclose(delta, [0.04, 0.06])


@pytest.mark.parametrize("error", ["time", "outlier", "future", "short", "nan", "late"])
def test_bad_forecast(error):
    row, history, witness = prediction()
    if error == "time":
        witness[-1, 0] += 1
    if error == "outlier":
        witness[-1, 2] += 0.003
    if error == "future":
        witness = np.vstack([witness, [11, 0, 0]])
    if error == "short":
        witness = witness[:-1]
    if error == "nan":
        witness[1, 1] = np.nan
    if error == "late":
        row["ready_s"] = 30
    with pytest.raises(ValueError):
        forecast(row, 30, history, witness)


def test_separate_sections():
    first = np.r_[np.full(38, 1.0), np.full(40, 1.3)]
    result = predict_layer(np.zeros(78), first)
    assert np.allclose(result[:38], 2)
    assert np.allclose(result[38:], 2.525)
    first[20] += 0.35
    with pytest.raises(ValueError):
        predict_layer(np.zeros(78), first)


@pytest.mark.parametrize("v", [[0, 0, 0], [1, 0, 0], [0, 0, -1], [np.nan, 0, 1]])
def test_rotary_rejection(v):
    with pytest.raises(ValueError):
        rotary(v)


def test_geometry():
    angles, displacement = rotary([0, 0, 1])
    assert not np.any(angles) and not np.any(displacement)
    values = read(OUT / "rotary.csv")
    assert [r["station"] for r in values if not r["peak_axis_deg_s"]] == ["4", "50"]
    for row in read(OUT / "layers.csv"):
        if row["method"] == "survey":
            if row["shape"] == "unexpected":
                assert float(row["checked_gap_mm"]) < 0
            elif row["shape"] == "spike":
                assert row["result"] == "isolated crown"
            else:
                assert float(row["checked_gap_mm"]) >= 0.5


@pytest.mark.parametrize("fault", ["disagreement", "missing", "invalid", "wrong layout", "clipped"])
def test_gain(fault):
    m = DualGainReview(survey=survey(42))
    packet = next(bursts(42, False, {}))
    low = np.asarray(packet.intensities) / 2
    if fault == "disagreement":
        low[1, 17] += 0.1
    if fault == "invalid":
        low[0, 2] = np.nan
    if fault == "wrong layout":
        low = low[1:]
    if fault == "clipped":
        low[:] = 1.0
    with pytest.raises(ValueError):
        m.push(packet) if fault == "missing" else m.paired(packet, low)
    assert m.failed


def test_repeat_stress():
    rows = read(OUT / "exposures.csv")
    assert len(rows) == 384
    assert sum(int(r["last_tick"]) for r in rows) > 2 * 3600 * 5000000
    assert Counter(r["result"] for r in rows) == {"review": 310, "close edge": 40, "withheld": 34}
    for r in rows:
        assert (r["result"] == "review") == (
            r["planner"] == "complete" and r["recorder"] == "done" and int(r["minimum_ticks"]) >= 7
        )
        if r["jitter_ticks"] == "9":
            assert r["planner"] == "clock"


def test_replays():
    rows = read(OUT / "motion.csv")
    assert len(rows) == 6
    for r in rows:
        assert (int(r["stations"]), int(r["frames"])) == (80, 475)
        if r["case"] == "accelerating":
            assert float(r["adaptive_rms_mm"]) < float(r["linear_rms_mm"]) / 3
        if r["case"] == "linear":
            assert float(r["adaptive_rms_mm"]) > float(r["linear_rms_mm"])
    gains = read(OUT / "gain.csv")
    assert len(gains) == 336
    for event, n in [
        ("glare", 141),
        ("clean", 141),
        ("small scratch", 0),
        ("scratch in glare", 0),
        ("blank", 0),
        ("both clipped", 0),
        ("reflection", 0),
    ]:
        assert sum(int(r["during"]) for r in gains if r["event"] == event and r["method"] == "dual") == n


def test_external():
    a = np.zeros((100, 120))
    assert np.isnan(continuous(a)).all()
    a[35:40] = 200
    assert np.max(abs(continuous(a) - 37)) < 0.01
    rows = read(OUT / "external.csv")
    assert len(rows) == 924
    assert set(Counter(r["grey_sha256"] for r in rows).values()) == {3}
    for case in ["original", "bloom", "reflection"]:
        group = [r for r in rows if r["split"] == "new" and r["case"] == case]
        assert len(group) == 153
        assert sum(int(r["supported_within5"]) - int(r["ridge_within5"]) for r in group) > 0


def test_clipping_still_checks_registration():
    from dataclasses import replace

    m = DualGainReview(survey=survey(42))
    packet = next(bursts(42, False, {}))
    raw = np.array(packet.intensities)
    raw[:, 10:20] = 1.0
    low = raw / 2
    low[:, 10:20] = 1.0
    with pytest.raises(ValueError, match="registration"):
        m.paired(replace(packet, intensities=tuple(raw), ready_s=packet.capture_s + 1), low)
    assert m.failed
