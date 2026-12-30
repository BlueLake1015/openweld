"""Find a V-groove in one laser profile.

The plate surface and both groove walls must match the job's joint. A flat mark
such as a scratch has no walls, so it can never be reported as a groove.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..process.wps import Groove

_PAIRS = np.random.default_rng(7).random((60, 2))  # fixed, so results repeat exactly


class NoGroove(ValueError):
    """The profile does not show the expected joint. The text says why."""


@dataclass(frozen=True)
class GrooveFit:
    y_mm: float  # groove centre, in profile coordinates
    z_mm: float  # plate surface above the centre
    tilt: float  # plate slope across the joint
    width_mm: float
    depth_mm: float
    rms_mm: float


def _line(a, b):
    """Least squares b = p*a + q with one trimming step."""
    keep = np.ones(a.size, dtype=bool)
    for _ in range(2):
        p, q = np.polyfit(a[keep], b[keep], 1)
        error = abs(b - p * a - q)
        keep = error <= max(3 * float(np.median(error)), 0.05)
    return p, q, float(np.sqrt(np.mean((b[keep] - p * a[keep] - q) ** 2)))


def detect(y, z, joint: Groove) -> GrooveFit:
    """`y` ascending in mm, `z` up in mm, NaN where the laser line is missing."""
    y, z = np.asarray(y, dtype=float), np.asarray(z, dtype=float)
    if y.ndim != 1 or y.shape != z.shape:
        raise NoGroove("profile layout")
    seen = np.isfinite(z)
    if seen.sum() < max(60, 0.5 * y.size):
        raise NoGroove("too much of the line is missing")
    y, z = y[seen], z[seen]
    padded = np.pad(z, 3, mode="edge")
    middle = np.median(np.lib.stride_tricks.sliding_window_view(padded, 7), axis=1)
    clean = abs(z - middle) < 0.35
    y, z = y[clean], z[clean]
    if y.size < 60:
        raise NoGroove("noise")

    # Plate surface: the line through two distant points that most others agree with.
    i, j = (_PAIRS * y.size).astype(int).T
    apart = abs(y[i] - y[j]) > 4
    i, j = i[apart], j[apart]
    slope = (z[j] - z[i]) / (y[j] - y[i])
    level = abs(slope) < 0.15
    i, slope = i[level], slope[level]
    if not slope.size:
        raise NoGroove("no plate surface")
    error = z[None, :] - (z[i][:, None] + slope[:, None] * (y[None, :] - y[i][:, None]))
    on = abs(error) < 0.12
    # Ignore candidates with much material above them, such as the backing bar.
    votes = on.sum(axis=1) - 2 * (error > 0.4).sum(axis=1)
    plate = on[int(np.argmax(votes))]
    if plate.sum() < 40:
        raise NoGroove("no plate surface")
    tilt, height = np.polyfit(y[plate], z[plate], 1)
    down = tilt * y + height - z

    depth = joint.depth_mm
    inside = np.flatnonzero(down > 0.2 * depth)
    if inside.size < 16:
        raise NoGroove("no groove")
    runs = np.split(inside, np.flatnonzero(np.diff(y[inside]) > joint.gap_mm + 1.5) + 1)
    widths = np.array([y[r[-1]] - y[r[0]] for r in runs])
    best = int(np.argmax(widths))
    if np.sum(widths > 0.4 * widths[best]) > 1:
        raise NoGroove("more than one groove")
    run = runs[best]
    left_y, right_y = y[run[0]], y[run[-1]]
    if (y[plate] < left_y).sum() < 15 or (y[plate] > right_y).sum() < 15:
        raise NoGroove("plate visible on one side only")
    if np.quantile(down[run], 0.9) < 0.75 * depth:
        raise NoGroove("groove too shallow, tack or filled")

    centre = (left_y + right_y) / 2
    band = run[(down[run] > 0.2 * depth) & (down[run] < 0.8 * depth)]
    left, right = band[y[band] < centre], band[y[band] > centre]
    if min(left.size, right.size) < 8:
        raise NoGroove("groove wall not visible")
    pl, ql, el = _line(down[left], y[left])
    pr, qr, er = _line(down[right], y[right])
    if abs(pl - joint.wall) > 0.2 or abs(pr + joint.wall) > 0.2:
        raise NoGroove("wall angle does not match the joint")
    width = qr - ql
    if abs(width - joint.width_mm) > 1.5:
        raise NoGroove("groove width does not match the joint")
    if max(el, er) > 0.15:
        raise NoGroove("rough groove walls")
    top, low = (ql + qr) / 2, (ql + qr + (pl + pr) * 0.8 * depth) / 2
    if abs(top - low) > 0.5:
        raise NoGroove("walls are not symmetric")
    y0 = float((top + low) / 2)
    return GrooveFit(
        y0, float(tilt * y0 + height), float(tilt), float(width), float(np.quantile(down[run], 0.9)), max(el, er)
    )
