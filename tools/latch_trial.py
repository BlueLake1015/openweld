"""Synthesize four independent quadrature inputs from saved ROS poses, testing serialization only."""

import io
import json
import subprocess
import tempfile
from pathlib import Path

from openweld.tracking.latch import AXES, compare
from openweld.tracking.shadow import read_baseline

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/results/bench"


def trial():
    job = read_baseline(ROOT / "docs/results/shadow/follow.json.gz")
    poses = [r["witness"] for r in job["follow"]]
    survey = {
        "synthetic_only": True,
        "gate_ns": poses[0]["capture_ns"] - 2000000,
        "first_exposure_id": poses[0]["exposure_id"],
        "serial": poses[0]["serial"],
        "run_id": job["run_id"],
        "gauges": {},
    }
    origins = [113, 290, 290, 100]
    signs = [1, 1, -1, 1]
    for name, origin, sign in zip(AXES, origins, signs, strict=True):
        survey["gauges"][name] = {
            "origin_mm": origin,
            "fit": [[-100000, sign * -100], [100000, sign * 100]],
            "check": [[-2000, sign * -2], [8000, sign * 8]],
        }
    request = []
    for p in poses:
        counts = [
            round((p[k] - o) * s * 1000)
            for k, o, s in zip(("x_mm", "y1_mm", "y2_mm", "z_mm"), origins, signs, strict=True)
        ]
        request.append(" ".join(map(str, [p["exposure_id"], *counts])))
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d) / "trial"
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-std=c11",
                ROOT / "firmware/latch/trial.c",
                "-o",
                exe,
            ],
            check=True,
        )
        log = subprocess.run(
            [exe], input="\n".join(request) + "\n", check=True, capture_output=True, text=True
        ).stdout
    return survey, log, compare(io.StringIO(log), job, survey)


if __name__ == "__main__":
    survey, log, report = trial()
    (OUT / "survey.json").write_text(json.dumps(survey, indent=2) + "\n")
    (OUT / "latch.csv").write_text(log)
    (OUT / "latch.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)
