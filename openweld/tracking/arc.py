"""Does the weld run to one side? The welding current knows, without the scanner.

While the torch weaves, the wire comes closer to the left and right groove wall in turn,
and each time the current rises. In the middle of the groove both rises are equal. Off
to one side, one is larger. This check needs no scanner, so it also sees what happens
after the scanner has passed, and in passes that cannot be tracked.

It only watches. It does not steer. The limit has to come from test welds.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from collections import deque

import numpy as np


def weave(points: np.ndarray, amplitude: float, wavelength: float) -> np.ndarray:
    """Add a sideways sine to a path along X. Starts and ends in the middle."""
    x = points[:, 0]
    n = max(2, math.ceil((x[-1] - x[0]) / wavelength * 16)) + 1
    xs = np.linspace(x[0], x[-1], n)
    ys, zs = (np.interp(xs, x, points[:, i]) for i in (1, 2))
    fade = np.clip(np.minimum(xs - xs[0], xs[-1] - xs) / (wavelength / 4), 0, 1)
    return np.column_stack([xs, ys + fade * amplitude * np.sin(2 * np.pi * (xs - xs[0]) / wavelength), zs])


def length(points: np.ndarray) -> float:
    return float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())


class ArcBalance:
    """Compares the current with the sideways position over the last few weave cycles."""

    CYCLES = 3

    def __init__(self, amplitude: float, wavelength: float):
        self.amplitude, self.window = amplitude, self.CYCLES * wavelength
        self.rows: deque[tuple[float, float, float]] = deque()  # x, sideways from the middle of the path, current
        self.value: float | None = None
        self.worst = 0.0

    def add(self, x: float, side: float, current: float) -> float | None:
        """Current on the +Y side minus current on the -Y side, in A, or None until enough cycles are seen."""
        self.rows.append((x, side, current))
        while self.rows and x - self.rows[0][0] > self.window:
            self.rows.popleft()
        if x - self.rows[0][0] < 0.97 * self.window or len(self.rows) < 60:
            return None
        _, s, i = np.array(self.rows).T
        s = s - s.mean()
        self.value = float(2 * self.amplitude * np.dot(s, i - i.mean()) / np.dot(s, s))
        if abs(self.value) > abs(self.worst):
            self.worst = self.value
        return self.value
