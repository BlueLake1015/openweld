"""Seam path from the first scan, and live corrections while welding.

Positions are machine millimetres. The scanner looks ahead of the torch, so each
correction is known before the torch reaches it. Readings that do not fit are
ignored. After a short distance without good readings tracking is declared lost,
and the welding sequence turns the arc off.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

from ..machine import Machine
from ..process.wps import Groove
from .groove import NoGroove, detect

STEP = 1.0  # mm between path stations and between corrections


class TrackingLost(RuntimeError):
    pass


@dataclass(frozen=True)
class Reading:
    x: float
    y: float
    z: float  # plate surface at the groove centre
    tilt: float = 0.0  # plate slope across the joint


@dataclass(frozen=True)
class Knot:
    """Correction at one X position."""

    x: float
    dy: float
    dz: float
    final: bool = False
    coasted: bool = False


@dataclass
class SeamPath:
    """Scanned groove centre and plate height, one row per station."""

    x: np.ndarray
    y: np.ndarray
    z: np.ndarray
    tilt: float = 0.0  # typical plate slope across the joint
    bridged_mm: float = 0.0
    rejected: Counter = field(default_factory=Counter)

    def at(self, x: float) -> tuple[float, float]:
        return float(np.interp(x, self.x, self.y)), float(np.interp(x, self.x, self.z))

    def corrected(self, knots: list[Knot]) -> SeamPath:
        if len(knots) != self.x.size or not np.allclose([k.x for k in knots], self.x):
            raise ValueError("corrections do not cover the path")
        return SeamPath(
            self.x, self.y + [k.dy for k in knots], self.z + [k.dz for k in knots], self.tilt, self.bridged_mm, self.rejected
        )


def locate(profile, pose, machine: Machine, joint: Groove) -> Reading:
    """Groove position in machine coordinates for one exposure."""
    s = machine.scanner
    fit = detect(profile.y_mm, profile.z_mm, joint)
    x, y, z = pose
    return Reading(x + s.lead_mm, y + s.offset_y_mm + fit.y_mm, z + s.offset_z_mm + fit.z_mm, fit.tilt)


def stations(start_x: float, end_x: float) -> np.ndarray:
    n = max(2, int(np.ceil((end_x - start_x) / STEP - 1e-9)) + 1)
    return np.linspace(start_x, end_x, n)


def build_path(readings: list[Reading], start_x: float, end_x: float, max_bridge_mm: float, rejected=None) -> SeamPath:
    """Turn scan readings into a path. Short gaps, such as tacks, are bridged."""
    xs = stations(start_x, end_x)
    points = np.array([(r.x, r.y, r.z) for r in readings]).reshape(-1, 3)
    rows = []
    for x in xs:
        near = points[abs(points[:, 0] - x) <= 0.75]
        rows.append(np.median(near[:, 1:], axis=0) if len(near) >= 2 else [np.nan, np.nan])
    rows = np.array(rows)
    good = np.isfinite(rows[:, 0])
    if not good[:3].any() or not good[-3:].any():
        raise TrackingLost("scan does not reach both ends of the seam")
    gaps = np.diff(xs[good])
    if gaps.max(initial=0) > max_bridge_mm + STEP + 1e-6:
        raise TrackingLost(f"scan has a {gaps.max():.0f} mm gap")
    y, z = (np.interp(xs, xs[good], rows[good, k]) for k in (0, 1))
    if np.any(abs(np.diff(y)) > 0.5) or np.any(abs(np.diff(z)) > 0.3):
        raise TrackingLost("scanned path has a jump")
    # Light smoothing. A straight ramp stays unchanged, including at the ends.
    for v in (y, z):
        v[1:-1] = np.convolve(v, [0.25, 0.5, 0.25], mode="valid")
    tilt = float(np.median([r.tilt for r in readings]))
    return SeamPath(xs, y, z, tilt, float((~good).sum() * STEP), rejected or Counter())


class LiveTracker:
    """Corrections against the scanned path for one weld pass."""

    def __init__(self, path: SeamPath, machine: Machine, joint: Groove, now: float):
        self.path, self.machine, self.joint = path, machine, joint
        self.lim = machine.tracking
        self.readings: deque = deque()  # x, dy, dz of accepted readings
        self.jumps: deque = deque(maxlen=200)  # readings that disagree with the trend
        self.knots: list[Knot] = []
        self.rejected: Counter = Counter()
        self.accepted = 0
        self.coast = 0.0
        self.longest_coast = 0.0
        self.last_frame = now

    def frame(self, profile, pose, now: float) -> None:
        """Add one scanner exposure. `pose` is the torch position at exposure."""
        if not 0 <= now - profile.capture_s <= self.machine.scanner.max_latency_s:
            self.rejected["late"] += 1
            return
        self.last_frame = now
        try:
            r = locate(profile, pose, self.machine, self.joint)
        except NoGroove as e:
            self.rejected[str(e)] += 1
            return
        if not self.path.x[0] - 5 <= r.x <= self.path.x[-1] + 5:
            return
        y, z = self.path.at(r.x)
        dy, dz = r.y - y, r.z - z
        if self.knots:
            jump = max(abs(dy - self.knots[-1].dy), abs(dz - self.knots[-1].dz))
            if jump > self.lim.jump_mm:
                self.rejected["jump"] += 1
                self.jumps.append((r.x, dy, dz))
                return
        self.accepted += 1
        self.readings.append((r.x, dy, dz))

    def _estimate(self, x: float, source):
        w = self.lim.window_mm
        near = np.array([r for r in source if abs(r[0] - x) <= w]).reshape(-1, 3)
        if len(near) < self.lim.min_readings:
            return None
        middle = np.median(near[:, 1:], axis=0)
        keep = np.all(abs(near[:, 1:] - middle) < 0.4, axis=1)
        if keep.sum() < self.lim.min_readings:
            return None
        return near[keep, 1:].mean(axis=0)

    def advance(self, scan_x: float, now: float) -> list[Knot]:
        """Corrections that became ready, given where the scanner is looking."""
        if now - self.last_frame > self.lim.sensor_timeout_s:
            raise TrackingLost("scanner stopped sending usable frames")
        out = []
        while len(self.knots) < self.path.x.size:
            i = len(self.knots)
            x = float(self.path.x[i])
            if scan_x < x + self.lim.window_mm + 0.2:
                break
            step = x - self.knots[-1].x if self.knots else STEP
            est = self._estimate(x, self.readings)
            coasted = est is None
            if coasted:
                if not self.knots:
                    raise TrackingLost("no seam at the start")
                if self._estimate(x, self.jumps) is not None:
                    # A tack hides the groove. This is a clear groove in the wrong place.
                    raise TrackingLost(f"seam jumped near X {x:.0f} mm")
                self.coast += step
                self.longest_coast = max(self.longest_coast, self.coast)
                if self.coast > self.lim.coast_mm + 1e-6:
                    why = self.rejected.most_common(1)
                    raise TrackingLost(f"seam lost for {self.coast:.0f} mm ({why[0][0] if why else 'no readings'})")
                est = np.array([self.knots[-1].dy, self.knots[-1].dz])
            else:
                self.coast = 0.0
                if self.knots:
                    last = np.array([self.knots[-1].dy, self.knots[-1].dz])
                    limit = self.lim.max_slope * step
                    est = last + np.clip(est - last, -limit, limit)
            if abs(est[0]) > self.lim.max_y_mm or abs(est[1]) > self.lim.max_z_mm:
                raise TrackingLost(f"seam moved further than allowed ({est[0]:.1f}, {est[1]:.1f} mm)")
            k = Knot(x, float(est[0]), float(est[1]), i == self.path.x.size - 1, coasted)
            self.knots.append(k)
            out.append(k)
            while self.readings and self.readings[0][0] < x - 2 * self.lim.window_mm:
                self.readings.popleft()
        return out

    @property
    def complete(self) -> bool:
        return len(self.knots) == self.path.x.size
