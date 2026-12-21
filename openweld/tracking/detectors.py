"""One calibrated transverse profile per observation. Return a subpixel index."""

import numpy as np


def locate(profile, sensor):
    """For a registered burst, require a majority of agreeing single exposures."""
    data = np.asarray(profile, dtype=float)
    if data.shape == (2048,):
        return _single(data, sensor)
    if data.shape not in ((3, 2048), (5, 2048)):
        raise ValueError("expected one profile or a registered burst of 3 or 5")
    roots = []
    for row in data:
        try:
            roots.append(_single(row, sensor))
        except ValueError:
            continue
    needed = len(data) // 2 + 1
    if len(roots) >= needed:
        # Require a majority within three samples of the robust centre.
        # Overlapping subsets alone can otherwise bridge two separate edges.
        centre = np.median(roots)
        consensus = [root for root in roots if abs(root - centre) <= 3 + 1e-9]
        if len(consensus) >= needed:
            return float(np.median(consensus))
    raise ValueError("no consistent majority in profile burst")


def _single(raw, sensor):
    if raw.shape != (2048,) or np.isinf(raw).any():
        raise ValueError("expected 2048 samples, use null for a missing return")
    if sensor == "contrast":
        return _dark_line(raw)
    if sensor != "groove":
        raise ValueError("unknown sensor")
    if np.isfinite(raw).mean() < 0.75 or np.nanstd(raw) < 1:
        raise ValueError("missing or flat laser profile")
    from ._weldscan.profiles import analyse_profile

    fit = analyse_profile(raw, seed=0)
    if not fit["ok"]:
        raise ValueError("no groove edges")
    left, right, root = fit["left"], fit["right"], fit["root"]
    walls = fit["walls"]
    # Conservative gates for this V-groove experiment in weldscan sensor units.
    if not (
        left < root < right
        and right - left >= 100
        and walls.left[0] < -0.1
        and walls.right[0] > 0.1
        and min(walls.left_inliers.mean(), walls.right_inliers.mean()) >= 0.25
        and min(fit["clean"][left], fit["clean"][right]) - fit["root_y"] > 20
    ):
        raise ValueError("inconsistent groove geometry or weak wall fits")
    return float(root)


def _dark_line(raw):
    """Experimental intensity mode for a visible dark line on a bright surface."""
    if not np.all(np.isfinite(raw) & (raw >= 0) & (raw <= 1)):
        raise ValueError("invalid normalized intensity")
    background = np.median(raw)
    darkness = background - raw
    runs = np.flatnonzero(np.diff(np.r_[False, darkness > 0.15, False]))
    if len(runs) != 2:
        raise ValueError("missing or ambiguous contrast line")
    start, end = runs
    if not (
        2 <= end - start <= 20 and start >= 10 and end <= len(raw) - 10 and darkness[start:end].max() >= 0.3
    ):
        raise ValueError("contrast line outside expected width or strength")
    return float(np.average(np.arange(start, end), weights=darkness[start:end]))
