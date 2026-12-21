"""Generate and run a synthetic, file-only integration trial in a new directory."""

import argparse
import base64
import gzip
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from openweld.cli import main
from openweld.tracking.gantry import Setup, plan
from openweld.tracking.pilot import Calibration, frames

SETUP = Setup("groove", 143, 290, 100, 95, 1, 3, 60, 1024, 0.01, 0)
CAL = Calibration("SYNTHETIC-25-BL", "scancontrol_frame", 100.0, 85.0)


def cloud(i, root_mm, big=False):
    # A PCL-style padded 32-byte stride, with two tail values lost to the device timestamp.
    data = np.zeros((2048, 8), dtype=">f4" if big else "<f4")
    x = np.linspace(-12.5, 12.5, 2048)
    data[:, 0] = x / 1000
    data[:, 2] = (85 + np.maximum(0, 1.5 - abs(x - root_mm) * 1.5 / 4.25)) / 1000
    data[-2:, 2] = np.inf
    return {
        "serial": CAL.serial,
        "frame_id": CAL.frame_id,
        "exposure_id": i,
        "width": 2048,
        "height": 1,
        "point_step": 32,
        "row_step": 2048 * 32,
        "is_bigendian": big,
        "fields": [
            {"name": k, "offset": v, "datatype": 7, "count": 1}
            for k, v in [("x", 0), ("y", 4), ("z", 8), ("intensity", 16)]
        ],
        "data": base64.b64encode(data.tobytes()).decode(),
    }


def capture(path, truth, trajectory, setup):
    with gzip.open(path, "wt") as f:
        print(json.dumps({"format": "ow.scancontrol.1", "calibration": asdict(CAL)}), file=f)
        for i, y in enumerate(truth):
            t = i * setup.period
            earlier = i - round(setup.lead_mm / setup.spacing_mm)
            carriage = trajectory[earlier] if earlier >= 0 else setup.y_nominal_mm
            pose = {
                "exposure_id": i,
                "capture_s": t,
                "x_mm": setup.x(i) - setup.lead_mm,
                "y_mm": carriage,
            }
            print(
                json.dumps(
                    {
                        "exposure_id": i,
                        "pose": pose,
                        "received_s": t + 0.04,
                        "cloud": cloud(i, y - carriage),
                    }
                ),
                file=f,
            )


def sample(i):
    # Synthetic feedback for decoder verification only. No command image.
    data = bytearray(40)
    data[0] = 0x7A | ((i // 10) % 2)
    data[1] = 0x03
    data[8:10] = (1234).to_bytes(2, "big")
    data[10:12] = (456).to_bytes(2, "big")
    return {"time_s": i * 0.05, "hex": data.hex()}


def run(out,lead=60):
    setup=replace(SETUP,lead_mm=lead)
    out.mkdir(parents=True, exist_ok=False)
    (out / "setup.json").write_text(json.dumps(asdict(setup), indent=2))
    t = np.linspace(0, 1, setup.stations)
    measured = 290 + 0.55 * np.sin(2 * np.pi * t)
    truth = measured + 0.8 * np.sin(np.pi * t) ** 2
    scan = out / "scan.jsonl.gz"
    follow = out / "follow.jsonl.gz"
    capture(scan, measured, np.full_like(t, 290.0),setup)
    baseline = plan(setup, frames(scan, setup))
    # Replay a recording with the original carriage path and a shifted seam.
    capture(follow, truth, baseline,setup)
    (out / "ri.jsonl").write_text("".join(json.dumps(sample(i)) + "\n" for i in range(31)))

    def invoke(action, *args):
        if main(["track", action, *map(str, args)]) != 0:
            raise RuntimeError(action)

    invoke(
        "scan",
        "--setup",
        out / "setup.json",
        "--input",
        scan,
        "--scancontrol",
        "--out",
        out / "plan.json",
    )
    invoke(
        "replay",
        "--plan",
        out / "plan.json",
        "--input",
        follow,
        "--scancontrol",
        "--out",
        out / "review.json",
    )
    invoke(
        "audit-ri", "--input", out / "ri.jsonl", "--word-order", "big", "--out", out / "ri-review.json"
    )
    targets = json.loads((out / "review.json").read_text())["targets"]

    def rms(ys):
        return float(np.mean((np.array(ys) - truth) ** 2) ** 0.5)

    result = {
        "synthetic_only": True,
        "stations": len(targets),
        "lead_time_s": setup.lead_mm / setup.speed_mm_s,
        "minimum_commit_margin_s": min(r["margin_s"] for r in targets),
        "baseline_rms_mm": rms(baseline),
        "target_rms_mm": rms([r["y_mm"] for r in targets]),
    }
    # Sensitivity only. No deformation measurements are implied by these rates.
    elapsed = result["lead_time_s"]
    command = np.array([r["y_mm"] for r in targets])
    result["unobserved_motion"] = [
        {
            "drift_mm_s": rate,
            "shift_mm": rate * elapsed,
            "target_rms_mm": float(np.sqrt(np.mean((command - truth - rate * elapsed) ** 2))),
        }
        for rate in (0.0, 0.005, 0.01, 0.025)
    ]
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--lead",type=int,choices=(30,60),default=60)
    args=parser.parse_args()
    run(args.out,args.lead)
