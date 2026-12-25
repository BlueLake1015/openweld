"""Generate local optical examples and reference images for diagnostic use only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

import numpy as np

from tools.evidence_trial import bursts, example, imprint, pattern, survey, truth
from tools.material_bounds import template


def lines(seed, case):
    if case not in ("scan", "clean", "scratch"):
        raise ValueError("unknown example")
    follow = case != "scan"
    events = dict.fromkeys(range(95), "small scratch") if case == "scratch" else {}
    for b in bursts(seed, follow, events):
        dy = truth(b.index, follow)[0] - truth(b.index, False)[0]
        item = imprint(b, pattern(seed, b.index), dy)
        row = {
            key: getattr(item, key) for key in ("index", "capture_s", "ready_s", "x_mm", "y_mm", "z_mm")
        }
        for key in ("profiles", "intensities"):
            row[key] = np.asarray(getattr(item, key)).round(5).tolist()
        yield (
            json.dumps(dict(row, run=case, role="follow" if follow else "scan"), separators=(",", ":"))
            + "\n"
        )


def generate(out, *, optical=False):
    out.mkdir(exist_ok=False, parents=True)
    for mode in ("scan", "follow"):
        images = [
            example(kind, i, mode == "follow")[0] for i, kind in enumerate(("break", "bend", "step"))
        ]
        np.save(out / (mode + ".npy"), np.stack(images))
    template(out / "limits.csv")
    if optical:
        seed = 33000
        (out / "survey.json").write_text(json.dumps(survey(seed)) + "\n")
        for case in ("scan", "clean", "scratch"):
            with (out / (case + ".jsonl")).open("w") as f:
                f.writelines(lines(seed, case))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--optical", action="store_true")
    args = p.parse_args()
    generate(args.out, optical=args.optical)
