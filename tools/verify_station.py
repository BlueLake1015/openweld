"""Rebuild software evidence in fresh temporary directories without modifying the checkout reports."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.station_trial import OUT, ROOT


def same_geometry(left, right):
    """Allow only sub-picometre float variation across BLAS implementations."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_geometry(value, right[k]) for k, value in left.items()
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_geometry(x, y) for x, y in zip(left, right, strict=True)
        )
    if isinstance(left, float):
        return abs(left - right) <= 1e-12
    return left == right


def verify(full=False):
    checks = []

    def execute(*args):
        env = os.environ.copy()
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
        subprocess.run(args, cwd=ROOT, check=True, env=env)

    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)

        def run(tool, outputs, files=OUT):
            dest = folder / tool
            dest.mkdir()
            execute(sys.executable, "-m", "tools." + tool, "--out", dest)
            for filename in outputs:
                left, right = (dest / filename).read_bytes(), (files / filename).read_bytes()
                if filename.endswith(".gz"):
                    left, right = gzip.decompress(left), gzip.decompress(right)
                equal = left == right or (
                    filename in {"curve-review.json", "path.json", "curve.json.gz", "fiducials.json"}
                    and same_geometry(json.loads(left), json.loads(right))
                )
                if not equal:
                    raise ValueError(f"{filename} differs from recorded evidence")
                checks.append(filename)

        execute("bash", "tools/build_station.sh")
        run("registration_trial", ["scan.jsonl.gz", "follow.jsonl.gz"], OUT / "brackets")
        run("station_trial", ["stream.json", "stream.csv"])
        run("commission_review", ["commission.json", "evidence-template.csv"])
        run("spatial_trial", ["curve-review.json", "curve.json.gz", "fiducials.json"])
        digital = OUT.parent / "digital"
        run("digital_trial", ["path.json"], digital)
        moving = OUT.parent / "moving"
        run("buildup", ["clearance.json", "strips.csv"], moving)
        validation = OUT.parent / "validation"
        run("burst_recorder", ["scan.owlat2", "follow.owlat2", "capture.csv"], validation)
        run(
            "edge_trial",
            [
                "summary.json",
                "comparison.csv",
                "backlog.csv",
                "sustained.csv",
                "staggered.csv",
                "faults.csv",
                "scan.owlat3",
                "follow.owlat3",
                "inspect.html",
            ],
            OUT.parent / "encoder",
        )
        product = OUT.parent / "product"
        if full:
            run(
                "product_audit",
                [
                    "travel.csv",
                    "boards.csv",
                    "channels.csv",
                    "diagnostics.csv",
                    "supply.csv",
                    "signals.csv",
                    "async.csv",
                ],
                product,
            )
            run("coupled", ["coupled.json"], validation)
            run("moving_trial", ["scan.jsonl.gz", "follow.jsonl.gz", "motion.csv", "runs.json"], moving)
            run("variable_trial", ["controller.json", "trace.csv"], digital)
            run(
                "frame_trial",
                ["modes.csv", "members.csv", "tolerances.csv"],
                OUT.parent / "mechanics",
            )
            execute(sys.executable, "-m", "pytest")
        else:
            execute(
                sys.executable,
                "-m",
                "pytest",
                "tests/test_station.py",
                "tests/test_travel.py",
                "tests/test_digital.py",
                "tests/test_extension.py",
                "tests/test_variable.py",
                "tests/test_release.py",
                "tests/test_moving.py",
                "tests/test_moving_trial.py",
                "tests/test_buildup.py",
                "tests/test_review64.py",
                "tests/test_edge.py",
                "tests/test_product.py",
            )
    return {"machine_release": False, "simulation_only": True, "reproduced": checks}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    print(json.dumps(verify(p.parse_args().full), indent=2))
