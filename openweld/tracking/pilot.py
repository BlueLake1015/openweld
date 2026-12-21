"""Read-only adapters for recorded scanCONTROL profiles and RI FB PRO/i telemetry."""

from __future__ import annotations

import base64
import gzip
import json
from dataclasses import dataclass
from math import isfinite

import numpy as np

from .gantry import Frame, Setup, replay


@dataclass(frozen=True)
class Calibration:
    serial: str
    frame_id: str
    height_units_per_mm: float
    reference_z_mm: float

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.serial, self.frame_id)):
            raise ValueError("missing scanner identity")
        for v in (self.height_units_per_mm, self.reference_z_mm):
            if type(v) not in (int, float) or not isfinite(v) or v <= 0:
                raise ValueError("invalid calibration")
        if not 77.5 <= self.reference_z_mm <= 92.5:
            raise ValueError("reference outside LLT3000-25 working range")


def profile(cloud, setup: Setup, cal: Calibration):
    """Read one full-width ROS PointCloud2 layout in metres. Never infer exposure time."""
    if setup.sensor != "groove" or cloud["frame_id"] != cal.frame_id or cloud["serial"] != cal.serial:
        raise ValueError("incorrect scanner, frame or sensor mode")
    stride = cloud["point_step"]
    if (
        type(stride) is not int
        or not 12 <= stride <= 128
        or cloud["width"] != 2048
        or cloud["height"] != 1
        or cloud["row_step"] != 2048 * stride
        or type(cloud["is_bigendian"]) is not bool
    ):
        raise ValueError("expected a full 2048 point line")
    data = base64.b64decode(cloud["data"], validate=True)
    if len(data) != cloud["row_step"]:
        raise ValueError("truncated cloud")
    arrays = {}
    for name in ("x", "z"):
        cols = [f for f in cloud["fields"] if f["name"] == name]
        if len(cols) != 1 or cols[0]["datatype"] != 7 or cols[0]["count"] != 1:
            raise ValueError("expected one FLOAT32 x and z field")
        pos = cols[0]["offset"]
        if type(pos) is not int or not 0 <= pos <= stride - 4 or pos % 4:
            raise ValueError("invalid cloud offset")
        arrays[name] = np.ndarray(
            (2048,),
            dtype=">f4" if cloud["is_bigendian"] else "<f4",
            buffer=data,
            offset=pos,
            strides=(stride,),
        )
    if np.shares_memory(arrays["x"], arrays["z"]):
        raise ValueError("overlapping cloud fields")
    x, z = (arrays[key].astype(float) * 1000 for key in ("x", "z"))
    # The SAM XL driver marks missing returns and the timestamp tail with +inf.
    usable = np.isfinite(x) & np.isfinite(z) & (z >= 77.5) & (z <= 92.5)
    x, z = x[usable], z[usable]
    if len(x) < 1946:
        raise ValueError("too many invalid returns")
    if x[0] > x[-1]:
        x, z = x[::-1], z[::-1]
    dx = np.diff(x)
    if (dx <= 0).any() or dx.max() > 0.050:
        raise ValueError("folded scan or gap over 50 micrometres")
    # Keep the transverse orientation in the signed machine calibration.
    grid = (np.arange(2048) - setup.center_index) * abs(setup.mm_per_index)
    if grid[0] < x[0] or grid[-1] > x[-1]:
        raise ValueError("measurement does not cover calibration grid")
    return ((cal.reference_z_mm - np.interp(grid, x, z)) * cal.height_units_per_mm).tolist()


def recording_header(stream):
    header = json.loads(stream.readline())
    if header["format"] != "ow.scancontrol.1":
        raise ValueError("unexpected recording format")
    return Calibration(**header["calibration"])


def calibration(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return recording_header(f)


def frames(path, setup, expected=None):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        cal = recording_header(f)
        if expected is not None and cal != expected:
            raise ValueError("scanCONTROL calibration differs from plan")
        prev = None
        for line_no, line in enumerate(f, 2):
            try:
                entry = json.loads(line)
                seq = entry["exposure_id"]
                if (
                    type(seq) is not int
                    or seq < 0
                    or (prev is not None and seq != prev + 1)
                    or any(
                        type(p["exposure_id"]) is not int or p["exposure_id"] != seq
                        for p in (entry["pose"], entry["cloud"])
                    )
                ):
                    raise ValueError("missing or unsynchronized exposure")
                prev = seq
                pose = entry["pose"]
                yield Frame(
                    pose["capture_s"],
                    entry["received_s"],
                    pose["x_mm"],
                    pose["y_mm"],
                    profile(entry["cloud"], setup, cal),
                )
            except (TypeError, KeyError, ValueError) as e:
                raise ValueError(f"{path} line {line_no}: {e}") from e


def ri_status(data: bytes, byte_order: str):
    """Fronius Standard 40-byte feedback image, documented offsets only, no command path."""
    if len(data) != 40 or byte_order not in ("little", "big"):
        raise ValueError("expected 40 bytes and explicit 16-bit word order")

    def word(i):
        return int.from_bytes(data[i : i + 2], byte_order)

    bits = int.from_bytes(data[:2], "little")
    state = {
        name: bool(bits & (1 << i))
        for i, name in enumerate(
            (
                "heartbeat",
                "ready",
                "warning",
                "process",
                "current_flow",
                "arc_or_touch",
                "main_current",
                "touch",
                "collision_ok",
                "motion_release",
            )
        )
    }
    state.update(
        overload=bool(data[1] & 8),
        value_error=bool(data[2] & 3),
        voltage_v=word(8) / 100,
        current_a=word(10) / 10,
        error=word(16),
        warning_number=word(18),
    )
    return state


def audit_status(records, byte_order):
    """Check a captured, steady TIG travel interval. Never emit a run permissive."""
    last = None
    edge = None
    last_bit = None
    rows = []
    for record in records:
        t = record["time_s"]
        if (
            type(t) not in (float, int)
            or not isfinite(t)
            or t < 0
            or (last is not None and not 0 < t - last <= 0.1000001)
        ):
            raise ValueError("feedback gap or time reversal")
        state = ri_status(bytes.fromhex(record["hex"]), byte_order)
        if edge is not None and t - edge > 0.750001:
            raise ValueError("missing heartbeat transition")
        if state["heartbeat"] != last_bit:
            edge = t
            last_bit = state["heartbeat"]
        last = t
        missing = [
            k
            for k in (
                "ready",
                "process",
                "current_flow",
                "arc_or_touch",
                "main_current",
                "collision_ok",
                "motion_release",
            )
            if not state[k]
        ]
        faults = [
            k
            for k in ("warning", "touch", "error", "warning_number", "value_error", "overload")
            if state[k]
        ]
        if missing or faults or state["current_a"] <= 0:
            raise ValueError(
                f"inconsistent travel feedback at {t}s, missing {missing}, flags {faults}, current {state['current_a']}"
            )
        rows.append({"time_s": t, **state})
    if not rows or rows[-1]["time_s"] - rows[0]["time_s"] < 1:
        raise ValueError("at least one second of recorded travel required")
    return rows


def staged_targets(setup, baseline, stream, horizon_s=0.5):
    """Dry-run controller queue. Lock each segment before its starting station."""
    if not isfinite(horizon_s) or horizon_s < 0:
        raise ValueError("invalid queue horizon")
    received = None

    def inputs():
        nonlocal received
        for frame in stream:
            received = frame.received_s
            yield frame

    for row in replay(setup, baseline, inputs()):
        deadline = row["due_s"] - setup.period - horizon_s
        if received >= deadline:
            raise ValueError("measurement arrived after segment commit")
        yield {**row, "received_s": received, "commit_s": deadline, "margin_s": deadline - received}


def registered_record(msg, *, serial, exposure_id, pose, received_s):
    """Serialize a PointCloud2 and an independently matched exposure-time pose.

    msg.header.stamp is the ROS callback time in the selected driver. The caller
    supplies the synchronized exposure number from a separate acquisition log.
    """
    if type(exposure_id) is not int or exposure_id < 0 or pose["exposure_id"] != exposure_id:
        raise ValueError("cloud does not match exposure log")
    cloud = {
        "serial": serial,
        "exposure_id": exposure_id,
        "frame_id": msg.header.frame_id,
        "width": int(msg.width),
        "height": int(msg.height),
        "point_step": int(msg.point_step),
        "row_step": int(msg.row_step),
        "is_bigendian": bool(msg.is_bigendian),
        "fields": [
            {"name": f.name, "offset": int(f.offset), "datatype": int(f.datatype), "count": int(f.count)}
            for f in msg.fields
        ],
        "data": base64.b64encode(bytes(msg.data)).decode("ascii"),
    }
    return {"exposure_id": exposure_id, "received_s": received_s, "pose": dict(pose), "cloud": cloud}
