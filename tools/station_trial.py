"""One-way sensor data, bidirectional virtual motion and PLC. No controller transport."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import base64
import hashlib
import json
import math
import select
import subprocess
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path

import numpy as np

from openweld.tracking.metric import baseline_path
from openweld.tracking.shadow import Shadow
from tools.pilot_cabinet import ROOT, write
from tools.pilot_trial import CAL, SETUP, cloud

OUT = ROOT / "docs/results/station"
CONFIG = {"setup": asdict(SETUP), "calibration": asdict(CAL), "joint": "groove"}
EXPECTED = {
    "normal": (0, 0),
    "drop": (6, 3),
    "correction": (32, 3),
    "clock": (2, 3),
    "frame": (20, 3),
    "alarm": (20, 3),
    "skew": (30, 3),
    "x": (21, 3),
    "z": (31, 3),
    "limit": (8, 3),
    **{n: (40, 3) for n in ("counter", "delay", "hash", "seam", "early", "pose")},
    **{
        n: (0, c)
        for n, c in (
            ("job", 4),
            ("gas", 2),
            ("coolant", 2),
            ("link", 1),
            ("heartbeat", 1),
            ("process", 5),
            ("voltage", 9),
        )
    },
}


def truth(i, follow):
    t = i / 94
    change = math.sin(math.pi * t) ** 2 if follow else 0
    return 290 + 0.38 * math.sin(math.tau * t) + 0.47 * change, 100 + 0.16 * math.cos(
        math.tau * t
    ) + 0.21 * change


def observation(receiver, i, tick, position, case, rng):
    x, y1, y2, z = position
    follow = receiver.follower is not None
    root, top = truth(i, follow)
    bad = follow and i == (1 if case == "early" else 74)
    raw = cloud(100 + i, root - (y1 + y2) / 2)
    data = np.frombuffer(base64.b64decode(raw["data"]), dtype="<f4").copy().reshape(-1, 8)
    if i < 4 or i > 90 or (bad and case == "seam"):
        data[:-2, 2] = 0.085
    data[:-2, 2] += (z - top + rng.normal(0, 0.0015, 2046)) / 1000
    payload = data.tobytes()
    epoch = 2_000_000_000 if follow else 0
    capture = (epoch + tick) * 1_000_000
    raw.update(data=base64.b64encode(payload).decode(), stamp_ns=capture + 2_000_000)
    w = {
        "schema": "openweld.witness.v1",
        "id": i,
        "exposure_id": 100 + i,
        "run_id": receiver.run_id,
        "valid": True,
        "serial": CAL.serial,
        "capture_ns": capture,
        "stamp_ns": raw["stamp_ns"],
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "x_mm": x,
        "y1_mm": y1,
        "y2_mm": y2,
        "z_mm": z,
    }
    delay = int(rng.integers(6, 75))
    if bad:
        if case in ("counter", "early"):
            w["exposure_id"] += 1
        if case == "hash":
            w["payload_sha256"] = "0" * 64
        if case == "pose":
            w["y2_mm"] += 0.1
        if case == "delay":
            delay = 101
    items = [("cloud", raw), ("witness", w)]
    if i % 2:
        items.reverse()
    if receiver.feed(*items[0], raw["stamp_ns"]) is not None:
        raise ValueError("unpaired")
    return receiver.feed(*items[1], capture + delay * 1_000_000)


def baseline(seed):
    s = Shadow(CONFIG, "scan")
    rng = np.random.default_rng(seed)
    for i in range(95):
        tick = round(i * 1000 / 3)
        observation(s, i, tick, (83 + 0.003 * tick, 290, 290, 100), "normal", rng)
    return s.finish()


def line(proc):
    if not select.select([proc.stdout], [], [], 5)[0]:
        raise TimeoutError("simulator response timeout")
    fields = proc.stdout.readline().split()
    if not fields:
        raise RuntimeError(f"simulator stopped {proc.args} {proc.wait(timeout=2)}")
    return fields


def run(case="normal", seed=0, big=False, job=42, reference=None, build=ROOT / "build"):
    if case not in EXPECTED or type(job) != int or not 1 <= job <= 1000 or type(big) != bool:
        raise ValueError("invalid test")
    if reference is None:
        reference = baseline(seed)
    path, start, end = baseline_path(reference)
    if (start, end) != (4, 90):
        raise ValueError("T30 fixture boundary")
    s = Shadow(CONFIG, "follow", reference)
    rng = np.random.default_rng(10000 + seed)
    phases = []
    trace = []
    offsets = [0.0, 0.0]
    reason = ""
    previous = -1
    with ExitStack() as stack:

        def spawn(name):
            p = stack.enter_context(
                subprocess.Popen(
                    [build / name, case], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
                )
            )
            stack.callback(p.kill)
            return p

        motion = spawn("motion/station")
        peer = spawn("process/peer")
        print(job, int(big), file=peer.stdin, flush=True)
        for i in range(95):
            print(*path[min(end, max(start, i))], file=motion.stdin)
        motion.stdin.flush()
        for _ in range(5400):
            kind, *fields = line(motion)
            if kind == "END":
                tick, code, fault, ack = map(int, fields[:4])
                skew = float(fields[4])
                break
            if kind == "S":
                i, t = map(int, fields[:2])
                try:
                    event = observation(s, i, t, tuple(map(float, fields[2:])), case, rng)
                except ValueError as exc:
                    if case not in ("counter", "delay", "hash", "seam", "early", "pose"):
                        raise
                    reason = str(exc)
                    print(i, 0, 0, 0, file=motion.stdin, flush=True)
                    continue
                target = event["target"]
                if target:
                    offsets = np.subtract(target["target_yz_mm"], target["baseline_yz_mm"])
                print(i, int(event["latency_ms"]), *offsets, file=motion.stdin, flush=True)
                continue
            if kind != "P":
                raise RuntimeError("unexpected record")
            t, diagnostic, count = map(int, fields[:3])
            x, y1, y2, z = map(float, fields[3:])
            cycle = (t + 9) // 10
            if cycle != previous + 1:
                raise RuntimeError("virtual clock")
            previous = cycle
            print(cycle, int(not diagnostic), file=peer.stdin, flush=True)
            phase, plc, ready, request, voltage, current = map(int, line(peer))
            if not phases or phase != phases[-1][1]:
                phases.append([cycle * 10, phase, plc, ready, request, voltage, current])
            trace.append([t, x, y1, y2, z, count, phase, diagnostic, plc])
            print(phase, plc, file=motion.stdin, flush=True)
        else:
            raise RuntimeError("missing terminal state")
        peer.stdin.close()
        if peer.wait(timeout=3) or motion.wait(timeout=3):
            raise RuntimeError("incomplete replay")
    if (
        (code, fault) != EXPECTED[case]
        or phases[-1][1] != (90 if fault else 50)
        or phases[-1][3:5] != [0, 0]
        or phases[-1][2] != fault
    ):
        raise ValueError((case, code, fault, phases))
    result = {
        "simulation_only": True,
        "machine_release": False,
        "case": case,
        "seed": seed,
        "job": job,
        "big_endian": big,
        "elapsed_ms": tick,
        "ack": ack,
        "motion_fault": code,
        "plc_fault": fault,
        "peak_skew_mm": skew,
        "rejection": reason,
        "phases": phases,
        "targets": 0,
    }
    if not fault:
        targets = s.finish()["targets"]
        if ack != 95 or len(targets) != 87:
            raise ValueError("incomplete scan")
        q = np.array(trace)
        actual = np.column_stack(
            [np.interp(np.arange(147, 234), q[:, 1], v) for v in ((q[:, 2] + q[:, 3]) / 2, q[:, 4])]
        )
        expected = np.array([truth(i, True) for i in range(4, 91)]) - [0, 1.5]
        err = actual - expected
        result.update(
            targets=len(targets),
            peak_yz_mm=abs(err).max(axis=0).round(6).tolist(),
            rms_yz_mm=np.sqrt((err**2).mean(axis=0)).round(6).tolist(),
        )
        if abs(err).max() > 0.03:
            raise ValueError(result)
    return result, trace


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    for seed in range(2):
        scan = baseline(seed)
        for case in EXPECTED:
            r, trace = run(case, seed, bool(seed), 427, scan)
            records.append(r)
            if case == "normal" and not seed:
                write(
                    out / "stream.csv",
                    ["tick_ms", "x", "y1", "y2", "z", "ack", "phase", "motion_fault", "plc_fault"],
                    trace,
                )
    (out / "stream.json").write_text(json.dumps(records, indent=2) + "\n")
    print(len(records), records[0])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
