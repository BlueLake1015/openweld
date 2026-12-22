"""Experimental, fixed-view metric joint review. No command or device outputs."""

from __future__ import annotations

import math

import numpy as np

from .detectors import locate

KINDS = ("groove", "fillet", "corner", "lap", "contrast")
# A pilot fixture expects a transverse 12 mm crop with a 0.02 mm grid.
GRID = np.linspace(-6, 6, 601)


def scalar(n):
    if type(n) not in (int, float) or not math.isfinite(n):
        raise ValueError("nonfinite metric observation")
    return n


def line(x, z):
    if len(x) < 20 or np.ptp(x) < 0.35:
        raise ValueError("insufficient wall support")
    slope, offset = np.polyfit(x, z, 1)
    return float(slope), float(offset)


def feature(kind, values, intensity=None):
    """Return local (Y,Z) or None for a valid flat lead-in or lead-out."""
    if kind not in KINDS:
        raise ValueError("unknown joint type")
    x = GRID
    raw = np.asarray(values, dtype=float)
    if raw.shape != x.shape or not np.isfinite(raw).all() or np.max(np.abs(raw)) > 7.5:
        raise ValueError("missing or out-of-range profile")
    z = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(raw, 2, mode="edge"), 5), axis=1)
    if np.count_nonzero(abs(raw - z) > 0.10) > 3:
        raise ValueError("excessive outliers")
    m, b = line(x, z)
    flat = np.max(abs(z - (m * x + b))) < 0.04 and abs(m) < 0.10
    if kind == "contrast":
        light = np.asarray(intensity, dtype=float)
        if (
            not flat
            or light.shape != (2048,)
            or not np.isfinite(light).all()
            or light.min() < 0
            or light.max() > 1
        ):
            raise ValueError("expected flat height and normalized intensity")
        if np.ptp(light) < 0.08 and 0.4 < np.mean(light) < 0.95:
            return None
        y = (locate(light, "contrast") - 1023.5) * 12 / 2047
        if abs(y) > 2.0:
            raise ValueError("contrast feature outside search window")
        return float(y), float(m * y + b)
    if flat:
        return None
    if kind == "lap":
        edge = int(np.argmax(abs(np.diff(z))))
        y = (x[edge] + x[edge + 1]) / 2
        if abs(y) > 2 or abs(z[edge + 1] - z[edge]) < 0.25:
            raise ValueError("unresolved lap step")
        ml, bl = line(x[: edge + 1], z[: edge + 1])
        mr, br = line(x[edge + 1 :], z[edge + 1 :])
        if (
            max(abs(ml), abs(mr)) > 0.1
            or abs(ml - mr) > 0.04
            or not 0.3 <= abs((ml - mr) * y + bl - br) <= 3
        ):
            raise ValueError("inconsistent lap faces")
        model = np.where(x < y, ml * x + bl, mr * x + br)
        height = min(ml * y + bl, mr * y + br)
    else:
        oriented = -z if kind == "corner" else z
        at = x[int(np.argmin(oriented))]
        if abs(at) > 2.1:
            raise ValueError("root outside search band")
        if kind == "groove":
            # Use two planar shoulders to estimate the local surface and isolate the walls.
            outer = abs(x) >= 5.3
            mp, bp = line(x[outer], z[outer])
            if abs(mp) > 0.1:
                raise ValueError("excessive shoulder tilt")
            support = mp * x + bp - z > 0.12
        else:
            support = np.ones(len(x), dtype=bool)
        left = (x < at - 0.12) & support
        right = (x > at + 0.12) & support
        ml, bl = line(x[left], z[left])
        mr, br = line(x[right], z[right])
        sign = -1 if kind == "corner" else 1
        limit = (0.18, 2) if kind == "groove" else (0.75, 1.3)
        if not all(limit[0] < v < limit[1] for v in (-sign * ml, sign * mr)):
            raise ValueError("inconsistent flank slopes")
        y = (br - bl) / (ml - mr)
        height = ml * y + bl
        model = np.where(x < y, ml * x + bl, mr * x + br)
        if kind == "groove":
            if not 0.25 < mp * y + bp - height < 3.0:
                raise ValueError("groove depth outside model")
            model = np.minimum(model, mp * x + bp)
    if abs(y) > 2 or np.max(abs(z - model)) > 0.07:
        raise ValueError("unmodeled joint, obstruction or multiple returns")
    return float(y), float(height)


def station(row, i, kind, lead):
    # Frames are pre-registered in a common work frame. X is carriage position at exposure.
    if type(row["id"]) is not int or row["id"] != i:
        raise ValueError("missing or out-of-order station")
    t, ready = scalar(row["capture_s"]), scalar(row["ready_s"])
    if t < 0 or abs(t - i / 3) > 0.010 or not 0 <= ready - t <= 0.1000001:
        raise ValueError("capture clock or latency")
    x, y, z = map(scalar, (row["x_mm"], row["y_mm"], row["z_mm"]))
    if abs(x + lead - 143 - i) > 0.00125 or not 285 <= y <= 295 or not 95 <= z <= 105:
        raise ValueError("incorrect frame registration")
    pos = feature(kind, row["height_mm"], row.get("intensity"))
    if pos is None:
        return None
    result = np.array([y + pos[0], z + pos[1]])
    if np.any(np.abs(result - [290, 100]) > 5):
        raise ValueError("outside work envelope")
    return result


def baseline_path(job):
    """Validate a first pass independently of any follow measurements."""
    if job["schema"] != "openweld.metric.v1" or job["joint"] not in KINDS:
        raise ValueError("unsupported experiment")
    if type(job["lead_mm"]) is not int or job["lead_mm"] not in (30, 60):
        raise ValueError("expected 30 or 60 mm lead")
    kind, lead = job["joint"], job["lead_mm"]
    scan = job["scan"]
    if len(scan) != 95:
        raise ValueError("expected one complete scan")
    baseline = [station(row, i, kind, lead) for i, row in enumerate(scan)]
    valid = [i for i, p in enumerate(baseline) if p is not None]
    if len(valid) < 5 or len(valid) != valid[-1] - valid[0] + 1:
        raise ValueError("missing, split or short seam")
    start, end = valid[0], valid[-1]
    if start < 2 or end > 92:
        raise ValueError("unconfirmed seam boundary")
    for i in range(start + 1, end + 1):
        if np.any(abs(baseline[i] - baseline[i - 1]) > [0.5, 0.3]):
            raise ValueError(f"station {i}: baseline jump")
    return baseline, start, end


class Follower:
    """One bounded forward pass. Discard the instance after any rejected observation."""

    def __init__(self, job):
        self.baseline, self.start, self.end = baseline_path(job)
        self.kind, self.lead = job["joint"], job["lead_mm"]
        self.correction = np.zeros(2)
        self.last = None
        self.index = 0
        self.failed = False
        self.targets = []

    def step(self, row):
        if self.failed or self.index >= 95:
            raise ValueError("closed follow pass")
        self.failed = True
        target = self._observe(self.index, row)
        if target is not None:
            self.targets.append(target)
        self.index += 1
        self.failed = False
        return target

    def _observe(self, i, row):
        kind, lead, baseline = self.kind, self.lead, self.baseline
        correction, last = self.correction, self.last
        observed = station(row, i, kind, lead)
        base = baseline[i]
        if (base is None) != (observed is None):
            raise ValueError(f"station {i}: boundary changed or seam lost")
        if base is None:
            return None
        residual = observed - base
        if np.any(abs(residual) > [1.25, 0.75]):
            raise ValueError(f"station {i}: excessive displacement")
        correction += np.clip(0.8 * (residual - correction), [-0.25, -0.15], [0.25, 0.15])
        target = base + correction
        if np.any(abs(target - [290, 100]) > 5):
            raise ValueError("target outside envelope")
        if last is not None:
            for now, before in zip((base, observed, target), last, strict=True):
                if np.any(abs(now - before) > [0.5, 0.3]):
                    raise ValueError(f"station {i}: path jump")
        self.last = base, observed, target
        due = (lead + i) / 3
        margin = due - 1 / 3 - 0.5 - row["ready_s"]
        if margin <= 0:
            raise ValueError("missed segment commit")
        return {
            "id": i,
            "x_mm": 143 + i,
            "baseline_yz_mm": base.tolist(),
            "measured_yz_mm": observed.tolist(),
            "target_yz_mm": target.tolist(),
            "due_s": due,
            "margin_s": margin,
        }

    def review(self):
        if self.failed or self.index != 95:
            raise ValueError("incomplete follow pass")
        kind, lead, start, end, targets = self.kind, self.lead, self.start, self.end, self.targets
        return {
            "schema": "openweld.metric.review.v1",
            "simulation_only": True,
            "joint": kind,
            "lead_mm": lead,
            "first_x_mm": 143 + start,
            "last_x_mm": 143 + end,
            "targets": targets,
        }


def analyze(job):
    """Build the offline path, then correct its Y and Z in a second recorded pass."""
    follower = Follower(job)
    for row in job["follow"]:
        follower.step(row)
    return follower.review()


def load_scans(setup, kind, before, follow):
    """Adapt two fixed-height scanCONTROL recordings to the 12 mm metric crop."""
    from .pilot import calibration, frames

    if setup.sensor != "groove" or kind not in KINDS[:-1]:
        raise ValueError("this adapter requires transverse height profiles")
    if (
        setup.stations,
        setup.x_start_mm,
        setup.y_nominal_mm,
        setup.z_mm,
        setup.spacing_mm,
        setup.speed_mm_s,
    ) != (95, 143, 290, 100, 1, 3) or setup.lead_mm not in (30, 60):
        raise ValueError("wrong pilot station grid")
    cal = calibration(before)
    axis = (np.arange(2048) - setup.center_index) * setup.mm_per_index
    if axis.min() > GRID[0] or axis.max() < GRID[-1]:
        raise ValueError("insufficient calibrated width")
    order = np.argsort(axis)
    result = {"schema": "openweld.metric.v1", "joint": kind, "lead_mm": int(setup.lead_mm)}
    for key, path in (("scan", before), ("follow", follow)):
        data = []
        for i, sample in enumerate(frames(path, setup, cal)):
            if i >= 95:
                raise ValueError("excess recording frames")
            height = np.interp(
                GRID, axis[order], np.asarray(sample.profile)[order] / cal.height_units_per_mm
            )
            data.append(
                {
                    "id": i,
                    "capture_s": sample.capture_s,
                    "ready_s": sample.received_s,
                    "x_mm": sample.x_mm,
                    "y_mm": scalar(sample.y_mm) + setup.sensor_y_mm,
                    "z_mm": setup.z_mm,
                    "height_mm": height.tolist(),
                }
            )
        result[key] = data
    return result
