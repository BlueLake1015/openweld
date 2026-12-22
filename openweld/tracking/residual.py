"""Diagnostic spatial residuals for simulated passes. No motion interface."""

# SPDX-License-Identifier: Apache-2.0
from math import hypot, isfinite

import numpy as np


def consensus(geometric, network):
    """Diagnostic agreement in profile index units. Geometry remains mandatory."""
    if geometric is None or network is None or len(network) != 3:
        return None
    left, root, right = network
    if not all(isfinite(x) and 0 <= x < 2048 for x in (*network, geometric)):
        return None
    if not left < root < right or abs(root - geometric) > 15:
        return None
    return geometric + 0.2 * (root - geometric) * (1 - abs(root - geometric) / 15)


def contrast_line(frames):
    """Subpixel dark-line hypothesis across five co-registered intensity profiles."""
    raw = np.asarray(frames, float)
    if raw.shape != (5, 2048) or not np.isfinite(raw).all() or raw.min() < 0 or raw.max() > 1:
        raise ValueError("invalid intensity burst")
    # Symmetric flanks cancel a local linear brightness gradient.
    window = np.lib.stride_tricks.sliding_window_view(raw, 5, axis=1).mean(-1)
    response = 0.5 * (window[:, :-32] + window[:, 32:]) - window[:, 16:-16]
    center = np.median(response, axis=0)
    k = int(center.argmax())
    if not 16 <= k < len(center) - 16:
        return None
    noise = 1.4826 * np.median(abs(center - np.median(center)))
    if center[k] < max(0.025, 7 * noise) or np.count_nonzero(response[:, k] > 0.6 * center[k]) < 4:
        return None
    if max(center[: k - 12].max(), center[k + 13 :].max()) > 0.6 * center[k]:
        return None
    weights = np.maximum(0, center[k - 5 : k + 6])
    index = k + 18 + np.average(np.arange(-5, 6), weights=weights)
    return float(index * 12 / 2047 - 6)


class ResidualReview:
    """Compare Y/Z residuals in increasing arc distance. Loss closes this section."""

    def __init__(self):
        self.last = None
        self.closed = False

    def observe(self, s, stamp, ready, reference, measured, quality):
        if self.closed:
            raise ValueError("closed section")
        self.closed = True
        if measured is None:
            raise ValueError("missing seam")
        if (
            len(reference) != 2
            or len(measured) != 2
            or not all(isfinite(v) for v in (s, stamp, ready, quality, *reference, *measured))
        ):
            raise ValueError("nonfinite observation")
        if s < 0 or stamp < 0 or not 0 <= ready - stamp <= 0.1000001 or not 0.45 <= quality <= 1:
            raise ValueError("quality or timing")
        raw = tuple(a - b for a, b in zip(measured, reference, strict=True))
        if abs(raw[0]) > 1.25 or abs(raw[1]) > 0.75:
            raise ValueError("residual range")
        value, rate, confidence = raw, (0.0, 0.0), quality
        if self.last:
            prior, time, delivered, old, slope = self.last
            ds = s - prior
            if (
                not 0.25 <= ds <= 1.1
                or stamp <= time
                or ready <= delivered
                or ds / (stamp - time) > 5.01
            ):
                raise ValueError("station spacing or order")
            pred = tuple(p + ds * v for p, v in zip(old, slope, strict=True))
            delta = tuple(m - p for m, p in zip(raw, pred, strict=True))
            size = hypot(*delta)
            if size > 0.14:
                raise ValueError("innovation jump")
            confidence = quality / (1 + (size / 0.08) ** 2)
            gain = 0.42 + 0.36 * confidence
            value = tuple(p + gain * d for p, d in zip(pred, delta, strict=True))
            rate = tuple(
                max(-0.08, min(0.08, v + 0.16 * confidence * d / ds))
                for v, d in zip(slope, delta, strict=True)
            )
        self.last = (s, stamp, ready, value, rate)
        self.closed = False
        return tuple(v + p for v, p in zip(value, reference, strict=True)), confidence


def registered_line(candidate, prior):
    """Require a separately surveyed local reference. Cannot resolve coincident scratches."""
    if candidate is None or prior is None:
        return None
    if not all(isfinite(x) and abs(x) <= 6 for x in (candidate, prior)):
        return None
    return candidate if abs(candidate - prior) <= 0.15 else None


def flat_root(values):
    """Trapezoid with two planar flanks and a resolvable flat floor. Review only."""
    from .metric import GRID as x
    from .metric import line

    z = np.asarray(values, dtype=float)
    if z.shape != x.shape or not np.isfinite(z).all() or np.max(abs(z)) > 7.5:
        raise ValueError("bad profile")
    edges = abs(x) >= 5.3
    m, b = line(x[edges], z[edges])
    if abs(m) > 0.08:
        raise ValueError("shoulder tilt")
    relative = z - (x * m + b)
    if np.max(abs(relative)) < 0.035:
        return None
    depth = -np.min(relative)
    floor = relative < -0.96 * depth
    if not 0.4 < depth < 2.6 or floor.sum() < 25:
        raise ValueError("floor unresolved")
    center = np.mean(x[floor])
    if abs(center) > 2:
        raise ValueError("off center")
    fit = relative < -0.1
    walls = fit & (relative > -0.87 * depth)
    ml, bl = line(x[walls & (x < center)], relative[walls & (x < center)])
    mr, br = line(x[walls & (x > center)], relative[walls & (x > center)])
    if not (0.3 < -ml < 1.6 and 0.3 < mr < 1.6):
        raise ValueError("flank slopes")
    bottom = np.median(relative[floor])
    left, right = (bottom - bl) / ml, (bottom - br) / mr
    root = (left + right) / 2
    model = np.minimum(0, np.maximum(bottom, np.maximum(x * ml + bl, x * mr + br)))
    if not 0.5 <= right - left <= 2.5 or abs(root) > 2 or np.max(abs(model - relative)) > 0.05:
        raise ValueError("unsupported geometry or obstruction")
    return float(root), float(root * m + b + bottom)


def reacquisition_windows(observations):
    """Report where a new survey could be reviewed. Never reopen a failed section.

    Rows are (station index, timestamp, quality, lateral error, height error)
    relative to a separate surveyed reference. Yield once per uninterrupted run.
    """
    prior = None
    count = 0
    for station, t, q, dy, dz in observations:
        if type(station) != int or station < 0 or not all(isfinite(x) for x in (t, q, dy, dz)):
            raise ValueError("invalid review record")
        if t < 0 or not 0 <= q <= 1 or (prior and (t <= prior[1] or station <= prior[0])):
            raise ValueError("invalid sequence")
        coherent = (
            prior is not None
            and station == prior[0] + 1
            and 0.199 <= t - prior[1] <= 0.601
            and hypot(dy - prior[2], dz - prior[3]) <= 0.045
        )
        if not coherent:
            count = 0
        count = count + 1 if q >= 0.7 and abs(dy) <= 0.15 and abs(dz) <= 0.1 else 0
        if count == 4:
            yield station - 3, station
        prior = station, t, dy, dz
