"""Offline comparison of matching reference and measured T30 station surveys."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

import numpy as np

from tools.supplier_review import rows

FIELDS = ["run", "station", "x_mm", "state", "y_mm", "z_mm"]


def point(r, expected):
    if r["state"] == "absent" or (not expected and r["state"] == "lost"):
        if r["y_mm"] or r["z_mm"]:
            raise ValueError("coordinates on missing observation")
        return None
    if r["state"] != "present":
        raise ValueError("unknown station state")
    pair = np.array([float(r[k]) for k in ("y_mm", "z_mm")])
    if not np.isfinite(pair).all() or np.max(abs(pair)) > 1e5:
        raise ValueError("invalid position")
    return pair


def compare(reference, observations, *, limit_mm=None):
    if limit_mm is not None and (
        type(limit_mm) not in (int, float) or not np.isfinite(limit_mm) or limit_mm <= 0
    ):
        raise ValueError("expected positive finite comparison limit")
    exceeded = []
    if len(reference) != 95 or len(observations) != 95:
        raise ValueError("expected a full T30 survey")
    run = reference[0]["run"]
    if not run.strip():
        raise ValueError("missing survey identity")
    errors = []
    misses = []
    spurious = []
    invalid = []
    for i, (ref, obs) in enumerate(zip(reference, observations, strict=True)):
        for row in (ref, obs):
            if row["run"] != run or row["station"] != str(i) or float(row["x_mm"]) != 143 + i:
                raise ValueError("survey identity, sequence or station mismatch")
        truth = point(ref, True)
        reading = point(obs, False)
        if obs["state"] == "lost":
            invalid.append(i)
        if truth is not None and reading is not None:
            errors.append(reading - truth)
            if limit_mm is not None and np.linalg.norm(errors[-1]) > limit_mm:
                exceeded.append(i)
        elif truth is not None:
            misses.append(i)
        elif reading is not None:
            spurious.append(i)
    if not len(errors) + len(misses):
        raise ValueError("no reference seam")
    metrics = None
    if errors:
        err = np.array(errors)
        distance = np.linalg.norm(err, axis=1)
        metrics = {
            "bias_yz_mm": err.mean(0).round(7).tolist(),
            "rms_mm": round(float(np.sqrt(np.mean(distance**2))), 7),
            "p95_mm": round(float(np.quantile(distance, 0.95)), 7),
            "peak_mm": round(float(distance.max()), 7),
        }
    return {
        "machine_release": False,
        "review_only": True,
        "matched": len(errors),
        "limit_mm": limit_mm,
        "outside_limit": exceeded if limit_mm is not None else None,
        "missed": misses,
        "spurious": spurious,
        "invalid": invalid,
        "matched_error": metrics,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path)
    p.add_argument("observations", type=Path)
    p.add_argument("--limit-mm", type=float, help="optional external radial YZ comparison criterion")
    a = p.parse_args()
    if a.reference.samefile(a.observations):
        p.error("reference and observed surveys must be separate files")
    print(
        json.dumps(
            compare(rows(a.reference, FIELDS), rows(a.observations, FIELDS), limit_mm=a.limit_mm),
            indent=2,
        )
    )
