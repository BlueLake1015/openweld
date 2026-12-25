"""Lateral displacement veto from two outer regions of registered intensity bursts."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass

import numpy as np

from .zero_gap import PITCH, Observation

SEARCH = 12
REGIONS = ((80, 560), (1488, 1968))


@dataclass(frozen=True)
class Match:
    offset_mm: float
    correlation: float


def normalize(data):
    data = data - data.mean(axis=-1, keepdims=True)
    lengths = np.linalg.norm(data, axis=-1, keepdims=True)
    return data / np.maximum(lengths, 1e-12)


def match(before, after, start, stop):
    ref = before[start:stop]
    alternatives = np.lib.stride_tricks.sliding_window_view(
        after[start - SEARCH : stop + SEARCH], stop - start
    )
    # Detrend each window. Ignore overall gain and offset changes.
    slope = np.linspace(-1, 1, len(ref))
    slope /= np.linalg.norm(slope)
    ref = ref - (ref @ slope) * slope
    alternatives = alternatives - (alternatives @ slope)[:, None] * slope
    if np.std(ref) < 0.012:
        return None
    scores = normalize(alternatives) @ normalize(ref)
    k = int(scores.argmax())
    if not 0 < k < len(scores) - 1 or scores[k] < 0.60 or np.std(alternatives[k]) < 0.012:
        return None
    other = abs(np.arange(len(scores)) - k) >= 5
    if scores[other].max() >= scores[k] - 0.15:
        return None
    a, b, c = scores[k - 1 : k + 2]
    if 2 * b - a - c <= 0:
        return None
    shift = k - SEARCH + 0.5 * (c - a) / (2 * b - a - c)
    return Match(float(shift * PITCH), float(b))


def register(before, after):
    arrays = []
    for raw in (before, after):
        a = np.asarray(raw, dtype=float)
        if a.shape != (5, 2048) or not np.isfinite(a).all() or a.min() < 0 or a.max() > 1:
            raise ValueError("intensity layout")
        arrays.append(a.mean(axis=0))
    return tuple(match(*arrays, start, stop) for start, stop in REGIONS)


def check(scan, follow, reference, current):
    """Compare measured local shifts. No texture-derived positions are substituted."""
    if (
        scan.index != follow.index
        or not isinstance(reference, Observation)
        or not isinstance(current, Observation)
        or reference.station != scan.index
        or current.station != follow.index
        or reference.stamp != scan.capture_s
        or current.stamp != follow.capture_s
        or reference.ready != scan.ready_s
        or current.ready != follow.ready_s
    ):
        raise ValueError("unmatched observation")
    if (
        reference.state != "surveyed"
        or current.state != "tracked"
        or reference.point is None
        or current.point is None
    ):
        return "missing", None
    local0 = reference.point[0] - scan.y_mm
    local1 = current.point[0] - follow.y_mm
    if not (abs(local0) <= 2 and abs(local1) <= 2):
        return "outside", None
    left, right = register(scan.intensities, follow.intensities)
    if left is None or right is None:
        return "weak", None
    error = max(abs(local1 - local0 - m.offset_mm) for m in (left, right))
    if abs(left.offset_mm - right.offset_mm) > 0.003:
        return "disagreement", error
    return ("consistent" if error <= 0.004 else "innovation"), error


def review_stream(reference_stream, follow_stream, survey):
    """Match one registered follow burst at a time to an already complete optical scan."""
    import json

    from .adaptive import Burst
    from .zero_gap import ZeroGapReview

    def unique(pairs):
        row = {}
        for k, v in pairs:
            if k in row:
                raise ValueError("duplicate recording field")
            row[k] = v
        return row

    def receive(stream, expected):
        fields = {
            "run",
            "role",
            "index",
            "capture_s",
            "ready_s",
            "x_mm",
            "y_mm",
            "z_mm",
            "profiles",
            "intensities",
        }
        run = None
        for line in stream:
            row = json.loads(line, object_pairs_hook=unique)
            if not isinstance(row, dict) or set(row) != fields or row.pop("role") != expected:
                raise ValueError("unexpected burst format")
            key = row.pop("run")
            if type(key) != str or not key.strip() or (run is not None and run != key):
                raise ValueError("changed run")
            run = key
            yield key, Burst(**row)

    scan = ZeroGapReview(survey=survey, strict=True)
    records = []
    for scan_id, item in receive(reference_stream, "scan"):
        records.append((item, scan.push(item)))
    follow = ZeroGapReview(scan=scan, strict=True)
    for run_id, item in receive(follow_stream, "follow"):
        if run_id == scan_id:
            raise ValueError("reused run")
        current = follow.push(item)
        before, reference = records[item.index]
        status, error = check(before, item, reference, current)
        yield {
            "reference_run": scan_id,
            "follow_run": run_id,
            "index": item.index,
            "state": current.state,
            "texture": status,
            "disagreement_mm": error,
            "point_yz_mm": current.point if status == "consistent" else None,
            "machine_release": False,
        }
    follow.finish()
