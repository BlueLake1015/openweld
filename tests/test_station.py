"""Station-level regressions. None of these tests needs a field device."""

import copy
import gzip
import json
from contextlib import closing

import numpy as np
import pytest

from openweld.tracking.spatial import calibrate, consensus, reconstruct, search
from tools.table import read
from tools.spatial_trial import example


@pytest.mark.parametrize(
    "defect",
    [
        "clock",
        "station",
        "dropout",
        "reversal",
        "serial",
        "rigid",
        "reflection",
        "check",
        "duplicate",
        "line",
    ],
)
def test_curve_rejections(defect):
    job, _ = example()
    r = job["stations"][3]
    if defect == "clock":
        r["time_s"] = 0
    if defect == "station":
        r["id"] = 7
    if defect == "dropout":
        r["burst"][:2] = [[10] * 1201] * 2
    if defect == "reversal":
        r["tool_to_work"][0][3] += 3
    if defect == "serial":
        r["serial"] = "bad"
    if defect == "rigid":
        r["tool_to_work"][3][0] = 0.1
    if defect == "reflection":
        r["tool_to_work"][2][2] *= -1
    survey = job["calibration"]
    if defect == "check":
        survey["check"][0][-1] += 0.1
    if defect == "duplicate":
        survey["check"][0] = survey["fit"][0]
    if defect == "line":
        survey["fit"] = [[0, i, 0, 0, i, 0] for i in range(7)]
    with pytest.raises(ValueError):
        reconstruct(job)


def test_refuse_flat_ambiguous():
    with pytest.raises(ValueError):
        search(np.zeros(1201))
    with pytest.raises(ValueError):
        consensus([[0] * 1201] * 3)
    with pytest.raises(ValueError):
        calibrate({"schema": "unknown"})


