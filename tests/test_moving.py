"""Moving-profile registration and stream rejection."""

from copy import deepcopy

import numpy as np
import pytest

from openweld.tracking.adaptive import resolve
from openweld.tracking.metric import GRID


def test_repeat_displacement():
    offsets = np.array([[j * 0.02, -j * 0.01] for j in range(5)])
    profiles = [np.minimum(0, abs(GRID + y) - 1) - z for y, z in offsets]
    with pytest.raises(ValueError, match="inconsistent"):
        resolve(profiles)
    root, score = resolve(profiles, offsets)
    np.testing.assert_allclose(root, [0, -1], atol=1e-10)
    assert score > 0.9999


