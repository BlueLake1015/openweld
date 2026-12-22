"""Receive scanCONTROL clouds and exposure witnesses. Diagnostics only, no machine outputs."""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import time

import numpy as np

from .gantry import Setup
from .metric import GRID, KINDS, Follower, baseline_path, scalar, station
from .pilot import Calibration, profile


def cloud_record(msg):
    """Preserve the ROS wire layout. The driver header contains callback time."""
    stamp = msg.header.stamp
    if not 0 <= stamp.nanosec < 10**9 or len(msg.data) > 2048 * 128:
        raise ValueError("invalid cloud header or payload")
    return {
        "stamp_ns": stamp.sec * 10**9 + stamp.nanosec,
        "frame_id": msg.header.frame_id,
        **{k: getattr(msg, k) for k in ("height", "width", "point_step", "row_step", "is_bigendian")},
        "fields": [
            {k: getattr(f, k) for k in ("name", "offset", "datatype", "count")} for f in msg.fields
        ],
        "data": base64.b64encode(msg.data).decode(),
    }


def natural(x):
    if type(x) is not int or x < 0:
        raise ValueError("expected unsigned integer")
    return x


class Shadow:
    """Single-use receiver. Exactly one exposure may be in flight in either order."""

    def __init__(self, config, run_id, baseline=None):
        self.setup = s = Setup(**config["setup"])
        self.cal = Calibration(**config["calibration"])
        self.kind = config["joint"]
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("missing run identity")
        if (
            (s.sensor, s.stations, s.x_start_mm, s.y_nominal_mm, s.z_mm, s.spacing_mm, s.speed_mm_s)
            != ("groove", 95, 143, 290, 100, 1, 3)
            or s.lead_mm not in (30, 60)
            or self.kind not in KINDS[:-1]
        ):
            raise ValueError("unsupported pilot geometry or joint")
        axis = (np.arange(2048) - s.center_index) * s.mm_per_index
        self.order = np.argsort(axis)
        self.axis = axis[self.order]
        if self.axis[0] > GRID[0] or self.axis[-1] < GRID[-1]:
            raise ValueError("missing transverse coverage")
        self.run_id = run_id
        self.config = config
        self.follower = None
        if baseline is not None:
            if (
                not isinstance(baseline, dict)
                or baseline.get("observation_only") is not True
                or baseline.get("schema") != "openweld.metric.v1"
            ):
                raise ValueError("expected shadow reference")
            if (
                baseline["config"] != config
                or baseline["run_id"] == run_id
                or baseline["joint"] != self.kind
                or baseline["lead_mm"] != s.lead_mm
            ):
                raise ValueError("incompatible reference or repeated run")
            self.follower = Follower(baseline)
            self._check_reference(baseline)
        self.rows = []
        self.pending = {}
        self.failed = False
        self.last_stamp = self.last_seq = self.last_seen = None

    def _check_reference(self, baseline):
        # The saved crop is sufficient to replay feature detection. Original cloud
        # bytes are not retained, so this checks metadata consistency only.
        first = baseline["scan"][0]["witness"]
        for i, row in enumerate(baseline["scan"]):
            w = row["witness"]
            y1, y2 = scalar(w["y1_mm"]), scalar(w["y2_mm"])
            capture = natural(w["capture_ns"])
            stamp = natural(w["stamp_ns"])
            if (
                w["schema"] != "openweld.witness.v1"
                or w["run_id"] != baseline["run_id"]
                or w["serial"] != self.cal.serial
                or w["valid"] is not True
                or natural(w["id"]) != i
                or natural(w["exposure_id"]) != natural(first["exposure_id"]) + i
                or row["capture_s"] != (capture - first["capture_ns"]) / 1e9
                or not capture <= stamp <= first["capture_ns"] + round(row["ready_s"] * 1e9)
                or row["x_mm"] != scalar(w["x_mm"])
                or row["z_mm"] != scalar(w["z_mm"])
                or abs(y1 - y2) > 0.05
                or row["y_mm"] != (y1 + y2) / 2 + self.setup.sensor_y_mm
            ):
                raise ValueError("inconsistent reference witness")

    def feed(self, source, item, now_ns):
        if self.failed or len(self.rows) == 95:
            raise ValueError("pass closed")
        self.failed = True
        now = natural(now_ns)
        if not isinstance(item, dict):
            raise TypeError("invalid input record")
        if self.last_seen is not None and now < self.last_seen:
            raise ValueError("receiver time reversal")
        self.last_seen = now
        if source not in ("cloud", "witness") or source in self.pending:
            raise ValueError("duplicate or unmatched input")
        stamp = natural(item["stamp_ns"])
        if not 0 <= now - stamp <= 100_000_000 or (
            self.last_stamp is not None and stamp <= self.last_stamp
        ):
            raise ValueError("stale or future callback")
        self.pending[source] = item
        result = None
        if len(self.pending) == 2:
            result = self._pair(self.pending["cloud"], self.pending["witness"], now)
            self.pending.clear()
        self.failed = False
        return result

    def _pair(self, cloud, w, now):
        i = len(self.rows)
        capture = natural(w["capture_ns"])
        seq = natural(w["exposure_id"])
        if (
            w["schema"] != "openweld.witness.v1"
            or w["run_id"] != self.run_id
            or w["serial"] != self.cal.serial
            or w["valid"] is not True
            or natural(w["id"]) != i
            or w["stamp_ns"] != cloud["stamp_ns"]
            or (self.last_seq is not None and seq != self.last_seq + 1)
        ):
            raise ValueError("unmatched exposure, identity or status")
        if not capture <= w["stamp_ns"] <= now <= capture + 100_000_000:
            raise ValueError("invalid exposure timing")
        if (
            hashlib.sha256(base64.b64decode(cloud["data"], validate=True)).hexdigest()
            != w["payload_sha256"]
        ):
            raise ValueError("exposure payload mismatch")
        if i == 0:
            self.start_ns = capture
        y1, y2 = scalar(w["y1_mm"]), scalar(w["y2_mm"])
        if abs(y1 - y2) > 0.05:
            raise ValueError("dual-Y disagreement")
        raw = profile({**cloud, "serial": w["serial"]}, self.setup, self.cal)
        height = np.interp(GRID, self.axis, np.asarray(raw)[self.order] / self.cal.height_units_per_mm)
        row = {
            "id": i,
            "capture_s": (capture - self.start_ns) / 1e9,
            "ready_s": (now - self.start_ns) / 1e9,
            "x_mm": w["x_mm"],
            "y_mm": (y1 + y2) / 2 + self.setup.sensor_y_mm,
            "z_mm": w["z_mm"],
            "height_mm": height.tolist(),
            "witness": w,
        }
        target = None
        if self.follower is None:
            station(row, i, self.kind, self.setup.lead_mm)
        else:
            target = self.follower.step(row)
        self.last_seq, self.last_stamp = seq, w["stamp_ns"]
        self.rows.append(row)
        return {
            "id": i,
            "exposure_id": seq,
            "capture_ns": capture,
            "latency_ms": (now - capture) / 1e6,
            "target": target,
        }

    def finish(self):
        if self.failed or self.pending or len(self.rows) != 95:
            raise ValueError("incomplete or rejected stream")
        meta = {"config": self.config, "run_id": self.run_id, "observation_only": True}
        if self.follower is not None:
            return dict(self.follower.review(), **meta, follow=self.rows)
        result = dict(
            schema="openweld.metric.v1",
            joint=self.kind,
            lead_mm=int(self.setup.lead_mm),
            scan=self.rows,
            **meta,
        )
        baseline_path(result)
        return result


def observe(node, receiver, cloud_topic, witness_topic, emit):
    """Receive one pass on an isolated ROS graph. Use wall time plus a monotonic timeout."""
    import rclpy
    from sensor_msgs.msg import PointCloud2
    from std_msgs.msg import String

    deadline = time.monotonic() + 10

    def receive(source, item):
        nonlocal deadline
        if time.monotonic() > deadline:
            raise ValueError("input timeout")
        event = receiver.feed(source, item, time.time_ns())
        if event is not None:
            event["processed_ms"] = (time.time_ns() - event["capture_ns"]) / 1e6
            if not event["latency_ms"] <= event["processed_ms"] <= 100:
                raise ValueError("processing deadline missed")
            deadline = time.monotonic() + 0.5
            emit(event)

    node.create_subscription(
        PointCloud2, cloud_topic, lambda msg: receive("cloud", cloud_record(msg)), 2
    )
    node.create_subscription(
        String, witness_topic, lambda msg: receive("witness", json.loads(msg.data)), 2
    )
    while len(receiver.rows) < 95:
        if time.monotonic() > deadline or not rclpy.ok():
            raise ValueError("input timeout or shutdown")
        rclpy.spin_once(node, timeout_sec=0.05)
    return receiver.finish()


def read_baseline(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def listen(a):
    import rclpy

    reference = read_baseline(a.baseline) if a.baseline else None
    receiver = Shadow(json.loads(a.config.read_text()), a.run_id, reference)
    if a.out.exists():
        raise ValueError("output exists")
    rclpy.init(args=[])
    try:
        node = rclpy.create_node("openweld_shadow", enable_rosout=False, start_parameter_services=False)
        try:

            def emit(row):
                print(json.dumps({"observation_only": True, **row}, allow_nan=False), flush=True)

            result = observe(node, receiver, a.cloud, a.witness, emit)
            if reference:
                result["baseline_run_id"] = reference["run_id"]
            return result
        finally:
            node.destroy_node()
    finally:
        rclpy.try_shutdown()
