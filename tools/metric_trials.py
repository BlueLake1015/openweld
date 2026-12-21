"""Generate metric fixtures and simulated tracking checks with known geometry."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from openweld.tracking.metric import GRID, KINDS, analyze


def fixture(kind, seed=0, lead=30):
    rng = np.random.default_rng(seed)
    job = {"schema": "openweld.metric.v1", "joint": kind, "lead_mm": lead, "scan": [], "follow": []}
    truth = []
    for run in ("scan", "follow"):
        for i in range(95):
            t = i / 94
            f = int(run == "follow")
            y = 0.56 * np.sin(2 * np.pi * t) + f * 0.65 * np.sin(np.pi * t) ** 2
            z = 0.4 * np.cos(2 * np.pi * t) + f * 0.36 * np.sin(np.pi * t) ** 2
            dy = 0.23 * np.sin(6 * t)
            dz = 0.12 * np.cos(7 * t)
            x = GRID - y + dy
            profile = np.zeros(601) + z - dz
            row = {
                "id": i,
                "capture_s": i / 3,
                "ready_s": i / 3 + 0.04,
                "x_mm": 143 + i - lead,
                "y_mm": float(290 + dy),
                "z_mm": float(100 + dz),
            }
            on = 4 <= i <= 90
            if on:
                if kind == "groove":
                    profile += np.minimum(0, 0.625 * abs(x) - 1.5)
                if kind == "fillet":
                    profile += 0.92 * abs(x)
                if kind == "corner":
                    profile -= 0.92 * abs(x)
                if kind == "lap":
                    profile += 1.2 * (x >= 0)
                if f:
                    truth.append([290 + y, 100 + z - (1.5 if kind == "groove" else 0)])
            if kind == "contrast":
                light = 0.75 + rng.normal(0, 0.006, 2048)
                if on:
                    light -= 0.55 * np.exp(-0.5 * ((np.linspace(-6, 6, 2048) - y + dy) / 0.015) ** 2)
                row["intensity"] = light.round(5).tolist()
            row["height_mm"] = (profile + rng.normal(0, 0.004, 601)).round(5).tolist()
            job[run].append(row)
    return job, np.asarray(truth)


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for kind in KINDS:
        errors = []
        for seed in range(3):
            job, truth = fixture(kind, seed)
            result = analyze(job)
            errors.append(np.array([p["target_yz_mm"] for p in result["targets"]]) - truth)
            if seed == 0:
                (out / f"{kind}.json.gz").write_bytes(
                    gzip.compress(json.dumps(job, separators=(",", ":")).encode(), mtime=0)
                )
                (out / f"{kind}-review.json").write_text(json.dumps(result, indent=2) + "\n")
        e = np.concatenate(errors)
        summary[kind] = {
            "synthetic_only": True,
            "seeds": 3,
            "samples": len(e),
            "rms_yz_mm": np.sqrt(np.mean(e**2, axis=0)).tolist(),
            "peak_yz_mm": np.max(abs(e), axis=0).tolist(),
        }
    (out / "results.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    generate(parser.parse_args().out)
