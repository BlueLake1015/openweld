"""Rebuild software evidence in fresh temporary directories without modifying the checkout reports."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.station_trial import OUT, ROOT


def verify(full=False):
    checks = []

    def execute(*args):
        subprocess.run(args, cwd=ROOT, check=True)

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
                if left != right:
                    raise ValueError(f"{filename} differs from recorded evidence")
                checks.append(filename)

        execute("bash", "tools/build_station.sh")
        execute(sys.executable, "-m", "tools.check_electrical")
        run("registration_trial", ["scan.jsonl.gz", "follow.jsonl.gz"], OUT / "brackets")
        run("station_trial", ["stream.json", "stream.csv"])
        run("commission_review", ["commission.json", "evidence-template.csv"])
        run("spatial_trial", ["curve-review.json", "curve.json.gz", "fiducials.json"])
        digital = OUT.parent / "digital"
        run("digital_trial", ["path.json"], digital)
        run("material_review", ["equipment.csv", "components.csv", "cost.json"], digital)
        if full:
            run("variable_trial", ["controller.json", "trace.csv"], digital)
            run(
                "dry_acceptance",
                ["matrix.csv", "report.json", "replay.html"],
                OUT.parent / "integration",
            )
            execute(sys.executable, "-m", "tools.endurance", "--out", folder / "endurance.json")
            if json.loads((folder / "endurance.json").read_text()) != json.loads(
                (OUT / "endurance.json").read_text()
            ):
                raise ValueError("endurance regression")
            checks.append("endurance.json")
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
            )
    return {"machine_release": False, "simulation_only": True, "reproduced": checks}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    print(json.dumps(verify(p.parse_args().full), indent=2))
