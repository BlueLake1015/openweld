"""Moving-profile registration and stream rejection."""

from copy import deepcopy

import numpy as np
import pytest

from openweld.tracking.adaptive import resolve
from openweld.tracking.metric import GRID
from openweld.tracking.moving import MovingReview, read_pass
from tools.moving_scan import header, save, scan


@pytest.fixture(scope="module")
def reference():
    return scan()


def test_registration(tmp_path, reference):
    receiver, rows = reference
    path = tmp_path / "scan.gz"
    save(path, rows, False)
    obj = read_pass(path).finish()
    assert obj == receiver.finish()
    assert [len(s) for s in obj["segments"]] == [39, 41]
    for i, rec in enumerate(obj["observations"]):
        assert rec["first_id"] == 100 + 5 * i
        assert len(rec["poses"]) == 5
        assert 0.013 < rec["span_mm"] < 0.04
        assert abs(rec["poses"][0][0] - 83 - i) < 0.003
    with pytest.raises(ValueError, match="incompatible"):
        read_pass(path, receiver)
    save(path, rows[:-1], False)
    with pytest.raises(ValueError, match="incomplete"):
        read_pass(path)


def test_repeat_displacement():
    offsets = np.array([[j * 0.02, -j * 0.01] for j in range(5)])
    profiles = [np.minimum(0, abs(GRID + y) - 1) - z for y, z in offsets]
    with pytest.raises(ValueError, match="inconsistent"):
        resolve(profiles)
    root, score = resolve(profiles, offsets)
    np.testing.assert_allclose(root, [0, -1], atol=1e-10)
    assert score > 0.9999


@pytest.mark.parametrize(
    "fault",
    [
        "serial",
        "id",
        "clock",
        "capture_ns",
        "alarm",
        "skew",
        "sequence",
        "late",
        "missing",
        "height",
        "travel",
        "valid",
        "stamp",
    ],
)
def test_failed_pass(reference, fault):
    row = deepcopy(reference[1][0])
    f = row["frames"][2]
    b = f["before"]
    if fault == "late":
        row["ready_ns"] = 100_500_001
    elif fault == "missing":
        row["frames"].pop()
    elif fault == "height":
        f["height_um"][12] = True
    elif fault == "skew":
        b["counts"]["Y2"] += 55
    elif fault == "travel":
        for key in ["before", "after"]:
            f[key]["counts"]["X"] -= 10
    elif fault == "sequence":
        b["sequence"] -= 2
    elif fault == "alarm":
        b["alarms"] = 2
    elif fault == "stamp":
        b["time_ns"] += 600_000
    else:
        f[fault] = False
    receiver = MovingReview(header(False))
    with pytest.raises(ValueError):
        receiver.push(row)
    with pytest.raises(ValueError, match="closed"):
        receiver.push(reference[1][0])
    with pytest.raises(ValueError, match="rejected"):
        receiver.finish()
