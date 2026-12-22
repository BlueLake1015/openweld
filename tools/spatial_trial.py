"""Run a registered offline curve and calibration review, or create deterministic controls."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from openweld.tracking.spatial import FIELD, calibrate, reconstruct


def example():
    rng = np.random.default_rng(42)
    serial = "SYNTHETIC-CURVE"
    angle = 0.04
    c, s = np.cos(angle), np.sin(angle)
    mount = np.array([[1, 0, 0, 60], [0, c, -s, 0.4], [0, s, c, -0.2], [0, 0, 0, 1]])
    samples = []
    for x, z in [(y, z) for y in (-10, -4, 4, 10) for z in (-3, 0, 3)]:
        a = np.array([0, x, z, 1])
        samples.append([*a[:3].tolist(), *((mount @ a)[:3] + rng.normal(0, 0.002, 3)).tolist()])
    data = {
        "schema": "openweld.fiducials.v1",
        "serial": serial,
        "fit": samples[:9],
        "check": samples[9:],
    }
    job = {"schema": "openweld.spatial.v1", "calibration": data, "stations": []}
    truth = []
    for i, t in enumerate(np.linspace(-2.2, 2.2, 95)):
        center = np.array([190 + 18 * np.sin(t), 290 - 18 * np.cos(t), 100 + 0.2 * np.sin(t)])
        c, s = np.cos(t), np.sin(t)
        pose = np.eye(4)
        pose[:3, 3] = center
        pose[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
        y = 4.4 * np.sin(t * 0.8)
        d = 1.5 + 0.25 * np.sin(t * 2)
        truth.append((pose @ [0, y, -d, 1])[:3])
        clean = np.minimum(0, 0.67 * abs(FIELD - y) - d)
        burst = []
        for j in range(3):
            z = clean + rng.normal(0, 0.004, len(clean))
            if i % 4 == 0 and j == 1:
                z[430:520] = 7.8
            burst.append(z.round(5).tolist())
        job["stations"].append(
            {
                "id": i,
                "time_s": i / 3,
                "serial": serial,
                "tool_to_work": (pose @ np.linalg.inv(mount)).tolist(),
                "burst": burst,
            }
        )
    return job, np.array(truth)


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    job, truth = example()
    data = reconstruct(job)
    err = np.linalg.norm(np.asarray(data["roots_mm"]) - truth, axis=1)
    data["synthetic_peak_mm"] = float(max(err))
    (out / "curve.json.gz").write_bytes(
        gzip.compress(json.dumps(job, separators=(",", ":")).encode(), mtime=0)
    )
    (out / "curve-review.json").write_text(json.dumps(data, indent=2) + "\n")
    (out / "fiducials.json").write_text(json.dumps(job["calibration"], indent=2) + "\n")
    print(max(err), len(data["arc_mm"]), data["support"].count(2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.input:
        raw = a.input.read_bytes()
        job = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
        result = calibrate(job) if job["schema"] == "openweld.fiducials.v1" else reconstruct(job)
        with a.out.open("x") as f:
            json.dump(result, f, indent=2)
    else:
        generate(a.out)
