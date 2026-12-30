"""Engineering regression and negative controls for Batches 35–38."""

# SPDX-License-Identifier: Apache-2.0

import numpy as np
import pytest

from tools.frame_trial import CENTER, analyze, element, geometry
from tools.frame_trial import OUT as MECH
from tools.pilot_cabinet import read






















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






def test_twin_missing_input():
    inputs = studies()
    for r in inputs["modes"]:
        r["dynamic_x"] = "nan"
    with pytest.raises(ValueError):
        list(scenario(inputs, "nominal"))




