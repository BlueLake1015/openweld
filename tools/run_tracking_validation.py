"""Generate reproducible simulation results. Retain every rejected run in the table."""

import json
import tempfile
from pathlib import Path

import numpy as np
import pandas
import scipy
import sklearn

from openweld.tracking.demo import experiment


def main():
    report = {
        "simulation_only": True,
        "versions": {m.__name__: m.__version__ for m in (np, scipy, sklearn, pandas)},
        "trials": [],
    }
    for sensor, severity, burst in (
        ("groove", 0, 1),
        ("groove", 1, 1),
        ("groove", 1, 5),
        ("groove", 2, 5),
        ("contrast", 0, 1),
    ):
        for seed in range(3):
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    row = experiment(Path(tmp) / "run", sensor, seed, severity, burst)
                except ValueError as exc:
                    row = {
                        "sensor": sensor,
                        "reflections": severity,
                        "burst": burst,
                        "seed": seed,
                        "rejection": str(exc),
                    }
                report["trials"].append(row)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
