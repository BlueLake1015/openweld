"""Create and replay simulated moving acquisitions. No field-device interface."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from openweld.tracking.metric import GRID
from openweld.tracking.moving import FULL_FIELD, SCHEMA, MovingReview, read_pass
from openweld.tracking.registration import AXES
from tools.digital_trial import OUT as DIGITAL
from tools.digital_trial import drive, truth

OUT = DIGITAL.parent / "moving"


def header(follow, period_ms=2):
    if type(period_ms) != int or period_ms not in (2, 4):
        raise ValueError("unsupported repeat cadence")
    survey = json.loads((DIGITAL.parent / "bench/survey.json").read_text())
    survey.pop("gate_ns")
    survey.update(clock="model-ms", run_id="follow" if follow else "scan")
    survey["gauges"]["X"]["origin_mm"] = 160
    return {
        "schema": SCHEMA if period_ms == 2 else FULL_FIELD,
        "simulation_only": True,
        "survey": survey,
    }


def sample(tick, pose, run):
    counts = [
        round((v - p) * s)
        for v, p, s in zip(pose, (160, 290, 290, 100), (1000, 1000, -1000, 1000), strict=True)
    ]
    return {
        "time_ns": tick * 1000000,
        "sequence": tick,
        "clock": "model-ms",
        "run_id": run,
        "valid": True,
        "alarms": 0,
        "counts": dict(zip(AXES, counts, strict=True)),
    }


def crossings(x):
    return np.maximum(0, np.searchsorted(x, 83 + np.arange(95)) - 1)


def capture(i, start, poses, rng, follow, period_ms=2):
    """Interpolate a moving virtual head at the simulated exposure time."""
    run = "follow" if follow else "scan"
    frames = []
    for j in range(5):
        k = start + period_ms * j
        a, b = poses[k], poses[k + 1]
        left, right = sample(k, a, run), sample(k + 1, b, run)
        stamp = k * 1000000 + 500000
        x, l, r, z = [(u + v) * 0.5 for u, v in zip(a, b, strict=True)]
        s = x - 83
        y0, z0 = truth(s, follow)
        width = 3.1 + 1.2 * np.sin(s * 0.17)
        visible = 3.5 <= s < 42.5 or 49.5 <= s < 90.5
        h = np.minimum(1, 2 * abs(GRID - y0 + (l + r) / 2) / width) if visible else np.ones_like(GRID)
        raw = np.rint((h + z0 - z) * 1000 + rng.normal(0, 2, GRID.size)).astype(int)
        if j == 1 and i % 4 == 0:
            raw[270:324] = 8000
        frames.append(
            {
                "id": 100 + 5 * i + j,
                "capture_ns": stamp,
                "valid": True,
                "run_id": run,
                "clock": "model-ms",
                "serial": "SYNTHETIC-25-BL",
                "before": left,
                "after": right,
                "height_um": None if j == 0 and i % 3 == 0 else raw.tolist(),
            }
        )
    return {
        "station": i,
        "ready_ns": (start + int(rng.integers(4 * period_ms + 4, 97))) * 1000000,
        "frames": frames,
    }


def scan(seed=41, *, period_ms=2, observation_model=None):
    rng = np.random.default_rng(seed)
    t, x, _ = drive()
    y = 290 + 0.22 * np.sin(t * 0.8)
    poses = np.column_stack((x, y, y, 100 + 0.12 * np.cos(t * 0.6)))
    receiver = MovingReview(header(False, period_ms))
    rows = []
    for i, k in enumerate(crossings(x)):
        row = capture(i, int(k), poses, rng, False, period_ms)
        if observation_model is not None:
            observation_model(row)
        receiver.push(row)
        rows.append(row)
    receiver.finish()
    return receiver, rows


def save(path, rows, follow, *, period_ms=2):
    data = "".join(
        json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n"
        for r in [header(follow, period_ms), *rows]
    )
    path.write_bytes(gzip.compress(data.encode(), mtime=0))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scan", type=Path, required=True)
    p.add_argument("--follow", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    ref = read_pass(args.scan)
    result = (read_pass(args.follow, ref) if args.follow else ref).finish()
    with args.out.open("x") as f:
        json.dump(result, f, allow_nan=False, indent=2)


if __name__ == "__main__":
    main()
