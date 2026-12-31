"""Reproduce the product review and retain its negative controls."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import subprocess
from collections import Counter
from contextlib import closing

import numpy as np
import pytest

from tools.stripe_trial import ridge


def test_stripe():
    a = np.zeros((90, 120))
    assert np.isnan(ridge(a)).all()
    a[35:40] = 200
    a[10, 12] = 255
    assert np.allclose(ridge(a), 37, atol=0.5)
    a[12, 12] = np.nan
    with pytest.raises(ValueError):
        ridge(a)


