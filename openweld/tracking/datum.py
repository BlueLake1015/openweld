"""Fixed common Y and Z zero estimates for witnessed moving-profile simulations."""

# SPDX-License-Identifier: Apache-2.0
from itertools import combinations
from statistics import median

from .shadow import natural

CHANNELS = ("Y1", "Y2", "Z")
# Parameters of this synthetic experiment only, in mm per channel.
MAX_ZERO = 0.2
RESIDUAL_LIMIT = 0.010
WITNESS_BOUND = 0.002


def coordinates(record):
    values = record.get("position_mm")
    if not isinstance(values, dict) or set(values) != set(CHANNELS):
        raise ValueError("missing witness coordinates")
    positions = tuple(values[k] for k in CHANNELS)
    if any(type(v) not in (int, float) or not 0 <= v <= 300 for v in positions):
        raise ValueError("invalid witness coordinates")
    return positions


def in_volume(y1, y2, z):
    return 285 <= min(y1, y2) <= max(y1, y2) <= 295 and 98 <= z <= 105


class Datum:
    """One pre-pass fit. Exposure witnesses can veto but never update the fit."""

    def __init__(self, data, survey, axes, *, follow):
        keys = ("role", "instrument", "fixture", "run_id", "clock", "serial")
        if not isinstance(data, dict) or not all(
            isinstance(data.get(k), str) and data[k].strip() for k in keys
        ):
            raise ValueError("missing datum identity")
        if data["role"] != ("follow" if follow else "scan"):
            raise ValueError("wrong datum pass")
        if data["instrument"].strip() == data["serial"].strip() or any(
            data[k] != survey[k] for k in ("run_id", "clock", "serial")
        ):
            raise ValueError("datum source mismatch")
        self.identity = {k: data[k] for k in keys}
        self.pair = (data["instrument"], data["fixture"], data["clock"])
        errors = []
        sites = []
        for name, size in (("fit", 3), ("check", 2)):
            rows = data.get(name)
            if not isinstance(rows, list) or len(rows) != size:
                raise ValueError("incomplete datum readings")
            for row in rows:
                if not isinstance(row, dict) or row.get("valid") is not True:
                    raise ValueError("invalid datum reading")
                counts = row.get("counts")
                if (
                    not isinstance(counts, dict)
                    or set(counts) != set(CHANNELS)
                    or any(type(v) is not int for v in counts.values())
                ):
                    raise ValueError("invalid datum counts")
                pos = [g.position(counts[k]) for g, k in zip(axes[1:], CHANNELS, strict=True)]
                site = coordinates(row)
                if (
                    not in_volume(*site)
                    or not in_volume(*pos)
                    or abs(site[0] - site[1]) > 0.05
                    or abs(pos[0] - pos[1]) > 0.05
                ):
                    raise ValueError("datum pose or skew")
                sites.append(site)
                errors.append(tuple(p - q for p, q in zip(pos, site, strict=True)))
        for channel in zip(*sites, strict=True):
            lo, hi = min(channel[:3]), max(channel[:3])
            if (
                hi - lo < 2
                or min(abs(a - b) for a, b in combinations(channel, 2)) < 0.1
                or not all(lo < v < hi for v in channel[3:])
            ):
                raise ValueError("insufficient or repeated datum sites")
        self.span = [(min(c), max(c)) for c in zip(*sites[:3], strict=True)]

        # Leave a nominal axis unchanged if the estimated offset could be explained
        # by witness error and half a count of encoder quantization.
        def offset(values, gauges):
            estimate = median(values)
            noise = WITNESS_BOUND + max(abs(g.mm_per_count) for g in gauges) / 2
            return estimate if abs(estimate) > noise else 0.0

        self.dy = offset(((a + b) / 2 for a, b, _ in errors[:3]), axes[1:3])
        self.dz = offset((z for _, _, z in errors[:3]), axes[3:])
        if max(abs(self.dy), abs(self.dz)) + WITNESS_BOUND > MAX_ZERO:
            raise ValueError("datum correction too large")
        self.zero = (self.dy, self.dy, self.dz)
        self.fit_peak = max(self.residual(e) for e in errors[:3])
        self.check_peak = max(self.residual(e) for e in errors[3:])
        if max(self.fit_peak, self.check_peak) + WITNESS_BOUND > RESIDUAL_LIMIT:
            raise ValueError("inconsistent datum readings")
        self.peak = 0.0

    def residual(self, differences):
        return max(abs(d - z) for d, z in zip(differences, self.zero, strict=True))

    def correct(self, pose, frame, ready):
        w = frame.get("witness")
        t = frame["capture_ns"]
        if (
            not isinstance(w, dict)
            or w.get("valid") is not True
            or any(w.get(k) != v for k, v in self.identity.items())
            or natural(w.get("id")) != frame["id"]
            or natural(w.get("capture_ns")) != t
            or not t <= natural(w.get("ready_ns")) <= ready
        ):
            raise ValueError("missing or unmatched position witness")
        site = coordinates(w)
        corrected = [p - z for p, z in zip(pose[1:], self.zero, strict=True)]
        if (
            not in_volume(*corrected)
            or not in_volume(*site)
            or any(not lo <= p <= hi for p, (lo, hi) in zip(corrected, self.span, strict=True))
        ):
            raise ValueError("outside datum span")
        for axis, value, independent in zip(CHANNELS, corrected, site, strict=True):
            error = abs(value - independent)
            if error + WITNESS_BOUND > RESIDUAL_LIMIT:
                raise ValueError(f"{axis} position witness disagreement")
            self.peak = max(self.peak, error)
        return [pose[0], *corrected]

    def report(self):
        return {
            **self.identity,
            "subtracted_yz_mm": [self.dy, self.dz],
            "fit_peak_mm": self.fit_peak,
            "check_peak_mm": self.check_peak,
            "exposure_peak_mm": self.peak,
            "witness_bound_mm": WITNESS_BOUND,
            "residual_limit_mm": RESIDUAL_LIMIT,
        }
