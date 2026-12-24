"""Experimental fixed-view zero-gap review of co-registered optical bursts. Simulation only."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import dataclass
from itertools import combinations
from math import hypot

import numpy as np

from .metric import GRID, scalar
from .residual import reacquisition_windows

PITCH = 12 / 2047
RADIUS = 20
OFFSET = np.arange(-RADIUS, RADIUS + 1)
DIP = np.exp(-0.5 * (OFFSET * PITCH / 0.015) ** 2)
# Remove constant illumination. The symmetric template also cancels linear gradients.
KERNEL = (DIP.mean() - DIP) / np.sum((DIP - DIP.mean()) ** 2)
LIMIT = 0.045


def optical_line(frames, *, refine=False):
    """Estimate a persistent narrow line in a 12 mm crop. Its identity is still unknown."""
    raw = np.asarray(frames, dtype=float)
    if raw.shape != (5, 2048) or not np.isfinite(raw).all() or raw.min() < 0 or raw.max() > 1:
        raise ValueError("invalid optical burst")
    response = np.array([np.correlate(row, KERNEL, "valid") for row in raw])
    center = response.mean(axis=0)
    k = int(center.argmax())
    if not RADIUS <= k < len(center) - RADIUS:
        return None
    peak = center[k]
    noise = 1.4826 * np.median(abs(center - np.median(center)))
    if peak < max(0.035, 6 * noise) or np.count_nonzero(response[:, k] > 0.5 * peak) < 4:
        return None
    if max(center[: k - 9].max(), center[k + 10 :].max()) > max(0.4 * peak, 5 * noise):
        return None
    # Centroid over the peak only, followed by a local check for blended or broad dips.
    weights = np.maximum(0, center[k - 4 : k + 5])
    delta = float(np.average(np.arange(-4, 5), weights=weights))
    if refine:
        curvature = 2 * peak - center[k - 1] - center[k + 1]
        if curvature <= 0:
            return None
        delta = float((center[k + 1] - center[k - 1]) / (2 * curvature))
    patch = raw[:, k : k + len(OFFSET)].mean(axis=0)
    shape = np.exp(-0.5 * ((OFFSET - delta) * PITCH / 0.015) ** 2)
    corrected = patch + peak * shape
    residual = corrected - corrected.mean() - OFFSET * (OFFSET @ corrected) / (OFFSET @ OFFSET)
    if np.sqrt(np.mean(residual**2)) > max(0.12 * peak, 2.4 * noise):
        return None
    return (k + RADIUS + delta) * PITCH - 6


def surveyed_line(candidate, readings):
    """One local survey or five separate local readings, in the same frame as the candidate."""
    if len(readings) not in (1, 5):
        raise ValueError("survey count")
    values = sorted(scalar(v) for v in readings)
    if max(map(abs, values)) > 6 or (candidate is not None and abs(scalar(candidate)) > 6):
        raise ValueError("survey outside crop")
    if candidate is None or values[-1] - values[0] > 0.15:
        return None
    center = sum(values[1:4]) / 3 if len(values) == 5 else values[0]
    return candidate if abs(candidate - center) <= LIMIT else None


def surface(burst, *, refine=False):
    """Fit five flat, co-registered height returns before interpreting optical contrast."""
    if burst.offsets_yz is not None:
        raise ValueError("expected pre-registered inputs")
    profiles = np.asarray(burst.profiles, dtype=float)
    if profiles.shape != (5, len(GRID)) or not np.isfinite(profiles).all():
        raise ValueError("invalid height burst")
    root = optical_line(burst.intensities, refine=refine)
    slopes = (profiles @ GRID) / (GRID @ GRID)
    intercepts = profiles.mean(axis=1)
    if (
        np.max(abs(profiles)) > 7.5
        or np.max(abs(slopes)) > 0.1
        or np.max(abs(profiles - intercepts[:, None] - slopes[:, None] * GRID)) > 0.04
    ):
        return None, "surface"
    if root is None or abs(root) > 2:
        return None, "contrast"
    heights = slopes * root + intercepts
    if np.ptp(heights) > 0.04:
        return None, "surface"
    point = (burst.y_mm + root, burst.z_mm + float(np.median(heights)))
    if abs(point[0] - 290) > 4 or abs(point[1] - 100) > 2:
        return None, "envelope"
    return point, ""


@dataclass(frozen=True)
class Observation:
    station: int
    stamp: float
    ready: float
    state: str
    point: tuple | None = None
    section: int | None = None


class ZeroGapReview:
    """One offline survey or causal follow replay. No motion or resume commands."""

    def __init__(self, *, survey=None, scan=None, strict=False):
        if type(strict) != bool:
            raise ValueError("invalid optical mode")
        self.strict = strict
        if (survey is None) == (scan is None):
            raise ValueError("expected survey or completed scan")
        if scan is not None:
            if (
                not isinstance(scan, ZeroGapReview)
                or scan.reference is not None
                or isinstance(self, DualGainReview) != isinstance(scan, DualGainReview)
                or strict != scan.strict
            ):
                raise ValueError("expected offline scan")
            self.reference = scan.finish()
        else:
            if len(survey) != 95:
                raise ValueError("survey length")
            self.reference = None
            self.survey = tuple(None if row is None else tuple(scalar(v) for v in row) for row in survey)
            for row in self.survey:
                if row is not None and (len(row) not in (1, 5) or any(abs(v - 290) > 4 for v in row)):
                    raise ValueError("invalid fixture survey")
        self._records = []
        self.failed = False
        self._window = []
        self._sections = 0
        self._suspect = None
        self._confirmed = []

    def _begin(self, index, stamp):
        if self.failed or len(self._records) >= 95:
            raise ValueError("closed stream")
        self.failed = True
        self._ready = stamp
        if type(index) != int or index != len(self._records):
            raise ValueError("station order")
        if scalar(stamp) < 0 or (
            self._records and not 0.199 <= stamp - self._records[-1].stamp <= 0.601
        ):
            raise ValueError("station time")

    def _record(self, stamp, state, point=None, section=None):
        if state != "innovation":
            self._suspect = None
        if state == "gap":
            self._confirmed = []
        if state not in ("confirming", "tracked"):
            self._window.clear()
        record = Observation(len(self._records), stamp, self._ready, state, point, section)
        self._records.append(record)
        self.failed = False
        return record

    def interrupt(self, index, stamp):
        """Mark one known lost acquisition. Duplicate or skipped indices still close the stream."""
        self._begin(index, stamp)
        return self._record(stamp, "interrupted")

    def _register(self, burst):
        i, t = burst.index, burst.capture_s
        self._begin(i, t)
        if (
            not 0 <= scalar(burst.ready_s) - t <= 0.1000001
            or abs(scalar(burst.x_mm) - 83 - i) > 0.005
            or not 285 <= scalar(burst.y_mm) <= 295
            or not 98 <= scalar(burst.z_mm) <= 105
        ):
            raise ValueError("registration or timing")
        self._ready = burst.ready_s

    def push(self, burst):
        self._register(burst)
        i, t = burst.index, burst.capture_s
        point, reason = surface(burst, refine=self.strict)
        if reason in ("surface", "envelope"):
            return self._record(t, reason)
        if self.reference is None:
            readings = self.survey[i]
            if readings is None:
                return self._record(t, "unexpected" if point else "gap")
            if point is None:
                return self._record(t, reason)
            if surveyed_line(point[0] - 290, [v - 290 for v in readings]) is None:
                return self._record(t, "survey")
            if self._records and self._records[-1].point:
                y, z = self._records[-1].point
                if abs(point[0] - y) > 0.5 or abs(point[1] - z) > 0.3:
                    return self._record(t, "jump")
            return self._record(t, "surveyed", point)
        base = self.reference[i]
        if base.point is None:
            return self._record(t, "gap" if base.state == "gap" and point is None else "unverified")
        if point is None:
            return self._record(t, reason)
        dy, dz = point[0] - base.point[0], point[1] - base.point[1]
        if abs(dy) > LIMIT or abs(dz) > 0.10:
            return self._record(t, "displacement")
        # Keep the last confirmed residual as a veto while rebuilding a window.
        # It never supplies positions for missing or unconfirmed observations.
        if self._confirmed:
            last_i, last_y, last_z = self._confirmed[-1]
            # Tighter lateral continuity for this slow-changing optical fixture.
            # A real displacement step and a switching line can look identical.
            # Extrapolate a median slope for at most ten stations. Only use
            # pairs within the most recent uninterrupted run.
            slopes = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(self._confirmed, 2)]
            trend = float(np.clip(np.median(slopes), -0.003, 0.003)) if slopes else 0
            prediction = float(
                np.median([y + trend * (min(i, last_i + 10) - k) for k, y, _ in self._confirmed])
            )
            allowance = min(0.020, 0.012 + 0.001 * (i - last_i - 1))
            if self.strict:
                # A step from an established track can switch to a persistent
                # scratch. Repeated observations of that same line cannot
                # confirm a new section. Wait for another change or a real loss.
                step = i == last_i + 1 and abs(dy - prediction) > 0.005
                repeated = self._suspect is not None and abs(dy - self._suspect) <= 0.005
                if step or repeated:
                    self._suspect = dy
                    return self._record(t, "innovation")
            if abs(dy - prediction) > allowance or hypot(dy - last_y, dz - last_z) > 0.045:
                return self._record(t, "innovation")
        if self._window and abs(dy - self._window[-1][3]) > 0.012:
            return self._record(t, "innovation")
        self._window.append((i, t, 1.0, dy, dz))
        self._window = self._window[-4:]
        if not list(reacquisition_windows(self._window)):
            return self._record(t, "confirming")
        if self._records[-1].section is None:
            self._sections += 1
            self._confirmed.clear()
        self._confirmed.append((i, dy, dz))
        self._confirmed = self._confirmed[-7:]
        return self._record(t, "tracked", point, self._sections)

    def finish(self):
        if self.failed or len(self._records) != 95:
            raise ValueError("incomplete stream")
        return tuple(self._records)


class DualGainReview(ZeroGapReview):
    """Simulated synchronized lower-gain channel. Never synthesize missing samples."""

    def __init__(self, *, survey=None, scan=None):
        super().__init__(survey=survey, scan=scan, strict=True)

    def push(self, burst):
        self.failed = True
        raise ValueError("two channels required")

    def paired(self, burst, low):
        from dataclasses import replace

        try:
            raw = np.asarray(burst.intensities, float)
            low = np.asarray(low, float)
            for a in (raw, low):
                if a.shape != (5, 2048) or not np.isfinite(a).all() or a.min() < 0 or a.max() > 1:
                    raise ValueError("invalid dual gain")
            usable = (raw > 0.02) & (raw < 0.98)
            if np.mean(usable) < 0.4 or np.max(abs(raw[usable] - 2 * low[usable])) > 0.04:
                raise ValueError("gain disagreement")
            if np.any((raw >= 0.98) & (low < 0.47)) or np.any((raw <= 0.02) & (low > 0.03)):
                raise ValueError("inconsistent clipping")
            # Use a single exposure range across the entire line to avoid
            # creating false contrast at a gain boundary.
            if not np.all(usable):
                if np.any(low >= 0.98):
                    self._register(burst)
                    return self._record(burst.capture_s, "clipped")
                burst = replace(burst, intensities=tuple(low))
            return super().push(burst)
        except (ValueError, TypeError):
            self.failed = True
            raise
