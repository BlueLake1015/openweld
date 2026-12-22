"""Form a read-only shadow witness from independently timestamped optical and axis records."""

# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib

from .metric import scalar
from .recorder import fit_axis
from .shadow import natural

AXES = ("X", "Y1", "Y2", "Z")


class Registration:
    """Single pass. Exposure and encoder brackets must use a validated common clock."""

    def __init__(self, survey):
        self.serial = survey["serial"]
        self.run_id = survey["run_id"]
        self.counter = natural(survey["first_exposure_id"])
        self.clock = survey["clock"]
        if not all(isinstance(s, str) and s.strip() for s in (self.clock, self.serial, self.run_id)):
            raise ValueError("missing provenance")
        self.axes = [fit_axis(**survey["gauges"][axis]) for axis in AXES]
        if any(abs(abs(g.mm_per_count) - 0.001) > 0.000005 for g in self.axes):
            raise ValueError("unsupported resolution")
        self.last = None
        self.sequence = None
        self.index = 0
        self.failed = False

    def witness(self, cloud, exposure, left, right):
        if self.failed or self.index >= 95:
            raise ValueError("registration closed")
        self.failed = True
        expected = self.counter + self.index
        t = natural(exposure["capture_ns"])
        stamp = natural(cloud["stamp_ns"])
        if (
            exposure["serial"] != self.serial
            or exposure["run_id"] != self.run_id
            or natural(exposure["exposure_id"]) != expected
            or natural(cloud["exposure_id"]) != expected
            or exposure["valid"] is not True
            or cloud["serial"] != self.serial
            or exposure["clock"] != self.clock
            or not 0 <= stamp - t <= 100000000
            or natural(exposure["stamp_ns"]) != stamp
        ):
            raise ValueError("cloud/exposure association")
        if self.last is not None and not 313_333_333 <= t - self.last <= 353_333_334:
            raise ValueError("exposure cadence")
        digest = hashlib.sha256(base64.b64decode(cloud["data"], validate=True)).hexdigest()
        if exposure["payload_sha256"] != digest:
            raise ValueError("unmatched payload")
        pose = bracket(self.axes, self.clock, self.run_id, self.sequence, t, stamp, left, right)
        self.index += 1
        self.last = t
        self.sequence = right["sequence"]
        self.failed = False
        return {
            "schema": "openweld.witness.v1",
            "id": self.index - 1,
            "serial": self.serial,
            "run_id": self.run_id,
            "exposure_id": expected,
            "stamp_ns": stamp,
            "capture_ns": t,
            "payload_sha256": digest,
            "valid": True,
            **dict(zip(("x_mm", "y1_mm", "y2_mm", "z_mm"), pose, strict=True)),
        }

    def finish(self):
        if self.failed or self.index != 95:
            raise ValueError("incomplete or rejected registration")


def bracket(axes, clock, run_id, sequence, t, stamp, left, right):
    """Interpolate signed axis counts at exposure, independently of profile format."""
    natural(left["sequence"])
    t0, t1 = (natural(r["time_ns"]) for r in (left, right))
    if (
        not t0 <= t <= t1
        or not 1 <= t1 - t0 <= 1_100_000
        or t1 > stamp
        or (sequence is not None and natural(left["sequence"]) <= sequence)
        or natural(right["sequence"]) != natural(left["sequence"]) + 1
    ):
        raise ValueError("missing encoder bracket")
    points = []
    for r in (left, right):
        if (
            r["valid"] is not True
            or r["clock"] != clock
            or r["run_id"] != run_id
            or natural(r["alarms"])
            or set(r["counts"]) != set(AXES)
        ):
            raise ValueError("encoder fault or frame mismatch")
        counts = [r["counts"][a] for a in AXES]
        if any(type(c) != int for c in counts):
            raise ValueError("expected integer relative counts")
        p = [scale.position(c) for scale, c in zip(axes, counts, strict=True)]
        if abs(p[1] - p[2]) > 0.05:
            raise ValueError("dual-Y skew")
        points.append(p)
    pose = []
    for a, b in zip(*points, strict=True):
        if abs(a - b) > 0.002 + 25 * (t1 - t0) / 1e9:
            raise ValueError("excessive counter change")
        pose.append(scalar(a + (b - a) * ((t - t0) / (t1 - t0))))
    return pose
