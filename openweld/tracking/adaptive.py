"""Variable-feed, encoder-indexed joint review. No transport or machine commands."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass

import numpy as np

from .metric import GRID, KINDS, feature, scalar
from .passes import obstruction


@dataclass(frozen=True)
class Burst:
    index: int
    capture_s: float
    ready_s: float
    x_mm: float
    y_mm: float
    z_mm: float
    profiles: tuple
    offsets_yz: tuple | None = None
    intensities: tuple | None = None


def resolve(profiles, offsets_yz=None, kind="groove", intensities=None):
    """Five registered repeats per station. A missing repeat has value None."""
    if kind not in KINDS or (kind == "contrast" and (intensities is None or len(intensities) != 5)):
        raise ValueError("joint or intensity layout")
    if len(profiles) != 5:
        raise ValueError("burst size")
    offsets = None if offsets_yz is None else np.asarray(offsets_yz, dtype=float)
    if offsets is not None and (
        offsets.shape != (5, 2) or not np.isfinite(offsets).all() or np.max(abs(offsets)) > 0.21
    ):
        raise ValueError("invalid repeat displacement")
    roots = []
    flats = 0
    for j, raw in enumerate(profiles):
        if raw is None:
            continue
        row = np.asarray(raw, dtype=float)
        if row.shape != GRID.shape:
            raise ValueError("profile layout")
        try:
            root = feature(kind, row, intensities[j] if kind == "contrast" else None)
        except ValueError:
            hint = obstruction({"height_mm": row})
            if "tack" in hint:
                raise ValueError(hint) from None
            continue
        if root is None:
            flats += 1
        else:
            roots.append(root if offsets is None else root + offsets[j])
    if flats and roots:
        raise ValueError("mixed endpoint evidence")
    if flats >= 3:
        return None, flats / 5
    if len(roots) < 3:
        raise ValueError("insufficient returns")
    spread = np.max(np.ptp(roots, axis=0))
    if spread > 0.04:
        raise ValueError("inconsistent roots")
    return np.median(roots, axis=0), float(len(roots) / 5 / (1 + spread / 0.04))


class Review:
    """One reference or follow pass. A rejected pass cannot supply more targets."""

    def __init__(self, reference=None, *, kind="groove"):
        if kind not in KINDS or (reference is not None and kind != reference.kind):
            raise ValueError("reference joint mismatch")
        self.kind = kind
        self.base = None if reference is None else reference.finish()["observations"]
        self.records = []
        self.closed = False
        self.delta = np.zeros(2)

    def push(self, burst):
        if self.closed or len(self.records) >= 95:
            raise ValueError("closed pass")
        self.closed = True
        i = len(self.records)
        t, ready, x, y, z = map(
            scalar, (burst.capture_s, burst.ready_s, burst.x_mm, burst.y_mm, burst.z_mm)
        )
        if type(burst.index) != int or burst.index != i or abs(x + 60 - 143 - i) > 0.005:
            raise ValueError("missing or misplaced acquisition")
        if t < 0 or not 0 <= ready - t <= 0.1000001 or not 285 <= y <= 295 or not 98 <= z <= 105:
            raise ValueError("clock or pose")
        previous = self.records[-1] if i else None
        if previous and not 0.199 <= t - previous["capture_s"] <= 0.601:
            raise ValueError("encoder cadence")
        root, score = resolve(burst.profiles, burst.offsets_yz, self.kind, burst.intensities)
        observed = None if root is None else root + [y, z]
        base = None if self.base is None else self.base[i]["measured"]
        if self.base is not None and (base is None) != (root is None):
            raise ValueError("lost seam or changed endpoint")
        target = None
        if observed is not None:
            if np.any(abs(observed - [290, 100]) > [4, 2]):
                raise ValueError("root outside fixture")
            if previous is None or previous["measured"] is None:
                self.delta[:] = 0
            elif np.any(abs(observed - previous["measured"]) > [0.5, 0.3]):
                raise ValueError("root jump")
            target = observed
            if base is not None:
                residual = observed - base
                if np.any(abs(residual) > [1.25, 0.75]):
                    raise ValueError("correction range")
                # The next section starts with a new approach from clearance.
                if previous is None or previous["target"] is None:
                    self.delta = residual.copy()
                gain = 0.55 + 0.4 * score
                self.delta += np.clip(gain * (residual - self.delta), [-0.25, -0.15], [0.25, 0.15])
                target = base + self.delta
                if np.any(abs(target - observed) > [0.12, 0.08]):
                    raise ValueError("filter lag")
                if (
                    previous
                    and previous["target"] is not None
                    and np.any(abs(target - previous["target"]) > [0.5, 0.3])
                ):
                    raise ValueError("target jump")
        # Earliest commit at maximum synthetic feed (5 mm/s), independent of callback time.
        margin = (143 + i - x - 2.5) / 5 - (ready - t)
        if margin <= 0:
            raise ValueError("late observation")
        record = {
            "index": i,
            "x_mm": 143 + i,
            "capture_s": t,
            "ready_s": ready,
            "margin_s": margin,
            "score": score,
            "measured": None if observed is None else observed.tolist(),
            "target": None if target is None else target.tolist(),
        }
        self.records.append(record)
        self.closed = False
        return record

    def finish(self):
        if self.closed or len(self.records) != 95:
            raise ValueError("incomplete pass")
        mask = np.array([r["target"] is not None for r in self.records])
        edges = np.flatnonzero(np.diff(np.r_[False, mask, False])).reshape(-1, 2)
        if (
            not len(edges)
            or edges[0, 0] < 3
            or edges[-1, 1] > 92
            or any(b - a < 5 for a, b in edges)
            or any(np.diff(edges.ravel())[1::2] < 3)
        ):
            raise ValueError("short or unconfirmed segment")
        return {
            "simulation_only": True,
            "machine_release": False,
            "observations": self.records,
            "segments": [[[r["x_mm"], *r["target"]] for r in self.records[a:b]] for a, b in edges],
        }
