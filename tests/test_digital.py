"""Variable speed, burst confidence and complete offline route checks."""

import json
from dataclasses import replace

import numpy as np
import pytest

from openweld.tracking.adaptive import Review, resolve
from openweld.tracking.metric import GRID


def test_quality():
    flat = np.zeros_like(GRID)
    groove = np.minimum(0, abs(GRID) - 1)
    assert resolve([flat] * 3 + [None, None]) == (None, 0.6)
    assert resolve([groove] * 5)[1] == 1
    for profiles in [
        [flat] * 2 + [None] * 3,
        [groove] * 4 + [flat],
        [flat] * 4,
        [groove] * 4 + [np.where(abs(GRID) < 0.6, 0.6, 0)],
    ]:
        with pytest.raises(ValueError):
            resolve(profiles)


