"""Private per-strip envelope screening against both fixed-head routes. No motion output."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np

from tools.clearance_trial import minimum, routes, sweep
from tools.pass_clearance import Blocked, fixtures, propose

FIELDS = ["layer", "section", "strip", "max_extra_mm", "uncertainty_mm", "measured_top_mm"]
BASE = np.repeat([1.18, 2.36, 3.54], 78)


def labels():
    for layer in (1, 2, 3):
        for section, count in ((1, 38), (2, 40)):
            for strip in range(1, count + 1):
                yield (str(layer), str(section), str(strip))


def template(path):
    with path.open("x", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows([*row, "", "", ""] for row in labels())


def parse(text):
    reader = csv.reader(io.StringIO(text))
    if next(reader, None) != FIELDS:
        raise ValueError("unexpected envelope columns")
    data = []
    for label, row in zip(labels(), reader, strict=True):
        if len(row) != len(FIELDS) or tuple(row[:3]) != label:
            raise ValueError("strip identity")
        data.append([float(v) for v in row[3:]])
    extra, error, measured = np.array(data).T
    if not np.isfinite(data).all() or np.any(extra < 0) or np.any(error <= 0) or np.any(measured <= 0):
        raise ValueError("invalid envelope values")
    declared = BASE + extra
    if any(np.any(np.diff(t.reshape(3, 78), axis=0) <= 0) for t in (declared, measured)):
        raise ValueError("layer order")
    # Independent prior records can invalidate a proposed bound. Never let a
    # low measurement relax the design allowance.
    if np.any(measured + error > declared):
        raise ValueError("observations exceed declared envelope")
    return declared


def evaluate(route, upper):
    try:
        revised, records = propose(route, upper, fixtures(), xy=0.30, z=0.06, during=True)
    except Blocked as e:
        return {"result": str(e), "strips": 0}
    pairs = list(sweep(np.array([r[3:] for r in revised])))
    if any(not a.isdecimal() or not b.isdecimal() for a, b, *_ in pairs):
        return {"result": "added collision candidate", "strips": 0}
    peak = max(v[5] - u[5] for u, v in zip(route, revised, strict=True))
    return {
        "result": "fits model",
        "strips": 234,
        "lift_mm": round(peak, 6),
        "min_gap_mm": minimum(records)["gap"],
        "donor_candidates": len(pairs),
    }


def review(path):
    raw = path.read_bytes()
    upper = parse(raw.decode("utf-8-sig"))
    return {
        "machine_release": False,
        "release": "HOLD",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "routes": {mode: evaluate(route, upper) for mode, route in routes()},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", type=Path)
    mode.add_argument("--input", type=Path)
    args = p.parse_args()
    if args.template:
        template(args.template)
    else:
        try:
            print(json.dumps(review(args.input), indent=2))
        except (ValueError, OSError, csv.Error) as e:
            p.error(f"withheld: {e}")
