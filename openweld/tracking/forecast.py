"""Causal displacement, layer and orientation studies. No device interface."""

# SPDX-License-Identifier: Apache-2.0
import math

import numpy as np

from .preview import drift, project
from .spatial import matrix


def forecast(row, arrival, history, witness):
    """Use only the independent whole-second displacement samples available at capture."""
    capture = row["capture_s"]
    if not 0 <= capture <= 40 or not capture <= row["ready_s"] < arrival <= 60:
        raise ValueError("forecast timing")
    n = math.floor(capture)
    data = matrix(witness, (n, 3))
    if not np.array_equal(data[:, 0], np.arange(1, n + 1)):
        raise ValueError("missing displacement")
    velocity = drift(history)
    acceleration = np.zeros(2)
    if n:
        # Keep the latest reading out of the fit. A prior toward the measured
        # pre-pass rate suppresses extreme extrapolation during startup.
        t = data[:-1, 0]
        design = np.column_stack([t, 0.5 * t**2])
        regularized = design.T @ design + np.diag([64.0, 25.0])
        prior = np.stack([64 * velocity, np.zeros(2)])
        velocity, acceleration = np.linalg.solve(regularized, design.T @ data[:-1, 1:] + prior)
        times = data[:, 0:1]
        errors = data[:, 1:] - times * (velocity + 0.5 * times * acceleration)
        if np.max(abs(errors)) > 0.002 or max(abs(acceleration)) > 0.00015:
            raise ValueError("displacement disagreement")
    if np.max(abs(velocity + arrival * acceleration)) > 0.008:
        raise ValueError("projected rate")
    return project(row, arrival, velocity + 0.5 * (arrival + capture) * acceleration)


def predict_layer(previous, survey, increment=1.0):
    """Forecast one layer from a completed layer survey and the last confirmed surface."""
    last = matrix(previous, (78,))
    observed = matrix(survey, (78,))
    change = observed - last
    if np.any(last < 0) or not 0.5 <= increment <= 1.5 or np.any((change < 0.5) | (change > 1.5)):
        raise ValueError("unexpected layer change")
    # Keep discontinuities between the two independent sections.
    smooth = np.concatenate(
        [
            np.convolve(np.pad(s, 1, mode="edge"), [0.25, 0.5, 0.25], "valid")
            for s in np.split(change, [38])
        ]
    )
    if np.max(abs(change - smooth)) > 0.12:
        raise ValueError("isolated crown")
    return observed + 0.75 * smooth + 0.25 * increment


def rotary(normal, pivot=300.0):
    """X roll after Y pitch at a hypothetical pivot on the tool axis."""
    x, y, z = matrix(normal, (3,))
    if abs(x * x + y * y + z * z - 1) > 1e-6 or z < 0.95 or not 0 < pivot <= 500:
        raise ValueError("invalid rotary frame")
    roll, pitch = math.atan2(-y, z), math.asin(x)
    axis = np.array(
        [math.sin(pitch), -math.sin(roll) * math.cos(pitch), math.cos(roll) * math.cos(pitch)]
    )
    return np.rad2deg([roll, pitch]), pivot * (axis - [0, 0, 1])
