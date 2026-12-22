"""Loopback only. Generate two timed ROS 2 sweeps on dedicated synthetic topics."""

import argparse
import base64
import hashlib
import json
import os
import select
import subprocess
import sys
import time
from contextlib import ExitStack
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from tools.pilot_trial import CAL, SETUP, cloud
from tools.shadow_motion import EXE, FAULTS, inputs, simulate

CONFIG = {"setup": asdict(replace(SETUP, lead_mm=30)), "calibration": asdict(CAL), "joint": "groove"}


def pair(i, run, start, shift=0, y=290, z=100):
    root = 0.25 * np.sin(i / 15) + shift
    raw = cloud(100 + i, root - (y - 290))
    data = np.frombuffer(base64.b64decode(raw["data"]), dtype="<f4").copy().reshape(-1, 8)
    if i < 4 or i > 90:
        data[:-2, 2] = 0.085
    else:
        data[:-2, 2] -= shift / 2000
    data[:-2, 2] += (z - 100) / 1000
    payload = data.tobytes()
    raw["data"] = base64.b64encode(payload).decode()
    capture = start + round(i * 1e9 / 3)
    raw["stamp_ns"] = capture + 1_000_000
    w = {
        "schema": "openweld.witness.v1",
        "run_id": run,
        "serial": CAL.serial,
        "exposure_id": 100 + i,
        "id": i,
        "valid": True,
        "capture_ns": capture,
        "stamp_ns": raw["stamp_ns"],
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "x_mm": 113 + i,
        "y1_mm": y,
        "y2_mm": y,
        "z_mm": z,
    }
    return raw, w


def sweep(out, run, follow):
    import rclpy
    from sensor_msgs.msg import PointCloud2, PointField
    from std_msgs.msg import String

    topic = f"/openweld_test_{os.getpid()}/{run}"
    node = rclpy.create_node("ow_fixture_" + run)
    clouds = node.create_publisher(PointCloud2, topic + "/cloud", 2)
    witness = node.create_publisher(String, topic + "/witness", 2)
    args = [
        sys.executable,
        "-m",
        "openweld.cli",
        "track",
        "shadow",
        "--config",
        str(out / "config.json"),
        "--out",
        str(out / (run + ".json")),
        "--run-id",
        run,
        "--cloud",
        topic + "/cloud",
        "--witness",
        topic + "/witness",
    ]
    if follow:
        args += ["--baseline", str(out / "scan.json")]
    with ExitStack() as stack:
        stack.callback(node.destroy_node)
        log = stack.enter_context((out / (run + ".jsonl")).open("x"))
        if follow:
            reference = json.loads((out / "scan.json").read_text())
            model = stack.enter_context(
                subprocess.Popen([EXE, "pose"], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            )
            stack.callback(model.kill)
            inbox = []
            lines = inputs(reference, iter(inbox))
            print(next(lines), file=model.stdin, flush=True)
        with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as child:
            try:
                until = time.monotonic() + 12
                while not (clouds.get_subscription_count() and witness.get_subscription_count()):
                    if child.poll() is not None or time.monotonic() > until:
                        raise RuntimeError("no loopback subscriber")
                    time.sleep(0.02)
                start = time.time_ns() + 250_000_000
                for i in range(95):
                    y, z = 290, 100
                    if follow:
                        if not select.select([model.stdout], [], [], 2)[0]:
                            raise RuntimeError("no simulated pose")
                        index, py, pz = model.stdout.readline().split()
                        if int(index) != i:
                            raise ValueError("unexpected simulated station")
                        y, z = float(py), float(pz)
                    raw, w = pair(i, run, start, 0.12 if follow else 0, y, z)
                    msg = PointCloud2(
                        height=1,
                        width=2048,
                        point_step=32,
                        row_step=65536,
                        fields=[PointField(**f) for f in raw["fields"]],
                    )
                    msg.data = base64.b64decode(raw["data"])
                    msg.header.frame_id = raw["frame_id"]
                    msg.header.stamp.sec, msg.header.stamp.nanosec = divmod(raw["stamp_ns"], 10**9)
                    time.sleep(max(0, (raw["stamp_ns"] - time.time_ns()) / 1e9))
                    if child.poll() is not None:
                        raise RuntimeError("receiver exited early")
                    clouds.publish(msg)
                    witness.publish(String(data=json.dumps(w)))
                    if not select.select([child.stdout], [], [], 2)[0]:
                        raise RuntimeError("no observation")
                    event = json.loads(child.stdout.readline())
                    print(json.dumps(event), file=log, flush=True)
                    if follow:
                        inbox.append(event)
                        print(next(lines), file=model.stdin, flush=True)
                if follow:
                    if next(lines, None) is not None:
                        raise ValueError("unexpected extra request")
                    response, _ = model.communicate(timeout=5)
                    motion = json.loads(response)
                    if not motion["finished"] or motion["ack"] != 95:
                        raise ValueError(motion)
                if child.wait(timeout=5):
                    raise RuntimeError("receiver rejected sweep")
            finally:
                if child.poll() is None:
                    child.terminate()
    rows = [json.loads(line) for line in (out / (run + ".jsonl")).read_text().splitlines()]
    targets = [r["target"] for r in rows if r["target"]]
    if len(rows) != 95 or len(targets) != (87 if follow else 0):
        raise ValueError("unexpected event count")
    result = {
        "pairs": len(rows),
        "targets": len(targets),
        "peak_processed_ms": max(r["processed_ms"] for r in rows),
    }
    if follow:
        residual = np.array([r["target_yz_mm"] for r in targets]) - np.array(
            [r["baseline_yz_mm"] for r in targets]
        )
        result["motion"] = motion
        result["diagnostics"] = {key: simulate(reference, rows, key) for key in FAULTS}
        if result["diagnostics"]["none"] != motion:
            raise ValueError("live and replay model disagree")
        result["peak_error_mm"] = np.max(abs(residual - [0.12, 0.06]), axis=0).tolist()
        if max(result["peak_error_mm"]) > 0.026:
            raise ValueError(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    os.environ.pop("ROS_STATIC_PEERS", None)
    import rclpy

    out.mkdir()
    (out / "config.json").write_text(json.dumps(CONFIG, indent=2) + "\n")
    rclpy.init(args=[])
    try:
        report = {
            "synthetic_only": True,
            "scan": sweep(out, "scan", False),
            "follow": sweep(out, "follow", True),
        }
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(report)
    finally:
        rclpy.shutdown()


if __name__ == "__main__":
    main()
