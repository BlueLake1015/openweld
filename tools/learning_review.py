"""Diagnostic-only CNN/RANSAC comparison. No network use or machine output."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from openweld.tracking._weldscan import model
from openweld.tracking._weldscan.profiles import load_profiles
from openweld.tracking._weldscan.synthetic import make_dataset
from openweld.tracking.detectors import locate
from tools.check_tracking import SAMPLES, flat_profiles
from tools.pilot_cabinet import write

OUT = Path(__file__).resolve().parents[1] / "docs/results/station"
STEPS = 1600
SEED = 71


def restore(path):
    net = model.KeypointNet()
    with np.load(path, allow_pickle=False) as data:
        if set(data.files) != set(net.state_dict()) or not all(
            np.isfinite(data[k]).all() for k in data.files
        ):
            raise ValueError("invalid review weights")
        net.load_state_dict({k: torch.from_numpy(data[k]) for k in data.files}, strict=True)
    return net.eval()


def compare(net, profiles, truth=None):
    rows = []
    predicted = model.predict(net, profiles)
    for i, raw in enumerate(profiles):
        try:
            geometry = locate(raw, "groove")
        except ValueError:
            geometry = None
        left, root, right = map(float, predicted[i])
        agree = bool(geometry is not None and left < root < right and abs(geometry - root) <= 15)
        rows.append([i, geometry, root, agree, None if truth is None else float(truth[i, 1])])

    def error(col, gate):
        values = [abs(r[col] - r[4]) for r in rows if r[col] is not None and (not gate or r[3])]
        return {
            "count": len(values),
            "mae_indices": round(float(np.mean(values)), 3) if values else None,
            "p95_indices": round(float(np.quantile(values, 0.95)), 3) if values else None,
        }

    result = {
        "profiles": len(rows),
        "geometric_accept": sum(r[1] is not None for r in rows),
        "within_15_indices": sum(r[3] for r in rows),
    }
    if truth is not None:
        result.update(
            cnn_all=error(2, False), geometry_accepted=error(1, False), geometry_if_agree=error(1, True)
        )
    return result, rows


def generate(out, train):
    torch.set_num_threads(4)
    out.mkdir(exist_ok=True, parents=True)
    path = out / "keypoints.npz"
    if train:
        net = model.train(
            SEED,
            steps=STEPS,
            batch=16,
            device=torch.device("cpu"),
            log=lambda n, v: print(n, v, flush=True),
        )
        np.savez_compressed(path, **{k: v.detach().numpy() for k, v in net.state_dict().items()})
    net = restore(path)
    report = {"steps": STEPS, "batch": 16, "seed": SEED, "machine_release": False, "comparisons": {}}
    groups = []
    for level in range(3):
        data, truth = make_dataset(120, 3900 + level, level)
        groups.extend(
            [
                (f"reflection-{level}", data, truth),
                (f"negative-{level}", np.stack(list(flat_profiles(level))), None),
            ]
        )
    groups.append(("recorded-140-199", load_profiles(SAMPLES / "lds_scan1.csv")[140:200], None))
    combined = []
    for name, data, labels in groups:
        result, rows = compare(net, data, labels)
        report["comparisons"][name] = result
        print(name, result, flush=True)
        combined.extend([[name, *r] for r in rows])
    write(
        out / "comparison.csv",
        ["group", "row_in_group", "geometric", "cnn", "agreement", "truth"],
        combined,
    )
    (out / "learning.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train", action="store_true")
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    generate(a.out, a.train)
