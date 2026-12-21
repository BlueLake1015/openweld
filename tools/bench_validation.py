"""Generate self-contained synthetic fixtures for the passive recorder and coupon."""

import argparse
import csv
import gzip
import json
import subprocess
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

from openweld.cli import main
from openweld.tracking.head_gauge import STATIONS, root_y
from tools.pilot_trial import CAL, SETUP, cloud

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT / "firmware/recorder"


def coupon(path, lead, dx=0.65, sy=-0.35):
    rng = np.random.default_rng(42)
    with gzip.open(path, "wt") as f:
        print(json.dumps({"format": "ow.scancontrol.1", "calibration": asdict(CAL)}), file=f)
        for i, x in enumerate(STATIONS):
            y = 290 + rng.uniform(-0.25, 0.25)
            error = rng.normal(0, 0.006)
            pose = {"exposure_id": i, "capture_s": i, "x_mm": 180 + x - lead, "y_mm": y}
            signal = root_y(x + dx) + 290 - y - sy + error
            print(
                json.dumps(
                    {"exposure_id": i, "pose": pose, "received_s": i + 0.04, "cloud": cloud(i, signal)}
                ),
                file=f,
            )


def invoke(*args):
    status = main(["track", *map(str, args)])
    if status:
        raise RuntimeError(f"Trial failed, code {status}")


def replay_log(binary, lead, trace, output):
    # The controller trace starts at the weld entry. In the model the earlier
    # carriage travels at nominal Y. Include the last sample after the end tick.
    rows = list(trace)
    signals = "".join(f"{round(row[0] * 100)} {round((row[5] - 290) * 400)}\n" for row in rows)
    subprocess.run([binary, str(lead), "--trace"], input=signals, text=True, stdout=output, check=True)


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as d:
        binary = Path(d) / "encoder"
        subprocess.run(
            ["cc", "-Wall", "-Werror", "-O2", "-std=c11", REC / "test_capture.c", "-o", binary],
            check=True,
        )
        from tools.feedback_trial import prescan, trial

        for lead in (30, 60):
            target = out / str(lead)
            target.mkdir()
            setup = target / "setup.json"
            setup.write_text(json.dumps(asdict(replace(SETUP, lead_mm=lead)), indent=2) + "\n")
            gauge = json.loads((REC / "example-gauge.json").read_text())
            gauge["x"]["origin_mm"] = 143 - lead
            gauge["x"]["fit"][-1] = [64000, 160]
            gauge["fixture_id"] = f"SYNTHETIC-HOST-{lead}"
            (target / "gauge.json").write_text(json.dumps(gauge, indent=2) + "\n")
            baseline = prescan(replace(SETUP, lead_mm=lead))
            _, trace = trial(lead, baseline)
            with (target / "encoder.csv").open("w") as f:
                replay_log(binary, lead, trace, f)
            invoke(
                "audit-capture",
                "--setup",
                setup,
                "--gauge",
                target / "gauge.json",
                "--input",
                target / "encoder.csv",
                "--out",
                target / "audit.json",
            )
            poses = json.loads((target / "audit.json").read_text())["trigger_poses"]
            observed = {round(row[0]): row[5] for row in trace}
            latched = {
                int(r[1]): r[3]
                for r in csv.reader((target / "encoder.csv").read_text().splitlines())
                if len(r) == 6
            }
            checks = [
                abs(float(latched[tick * 100]) / 400 + 290 - y)
                for tick, y in observed.items()
                if tick % 10 == 0
            ]
            if not checks or max(checks) > 1e-8:
                raise ValueError("firmware did not reproduce controller encoder history")
            result = {
                "synthetic_only": True,
                "checked_periodic_positions": len(checks),
                "peak_count_conversion_error_mm": max(checks),
                "trigger_count": len(poses),
                "last_exposure_y_mm": poses[-1]["y_mm"],
            }
            (target / "roundtrip.json").write_text(json.dumps(result, indent=2) + "\n")
            coupon(target / "coupon.jsonl.gz", lead)
            invoke(
                "calibrate-head",
                "--setup",
                setup,
                "--input",
                target / "coupon.jsonl.gz",
                "--datum-x-mm",
                180,
                "--datum-y-mm",
                290,
                "--out",
                target / "fit.json",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
