"""Measure offline joint locations and displacement of a synthetically shifted second frame."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from openweld.tracking.junction import compare, detect
from tools.stripe_trial import OUT, annotated, write


def evaluate(folder):
    seen = set()
    for _, photo, label, img, *_, kind in annotated(folder, "images"):
        digest = hashlib.sha256(img.tobytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        rng = np.random.default_rng(int(digest[:8], 16))
        dx, dy = rng.integers(-12, 13, 2)
        moved = np.roll(img, (dy, dx), axis=(0, 1))
        if dx:
            moved[:, slice(None, dx) if dx > 0 else slice(dx, None)] = 0
        if dy:
            moved[slice(None, dy) if dy > 0 else slice(dy, None)] = 0
        base = detect(img)
        current = detect(moved)
        pair = compare(base, current)
        # Compare with the midpoint of the two annotated inner endpoints.
        arms = np.array(json.loads(label.read_text())["shapes"][0]["points"])
        if arms.shape != (2, 4) or arms[0, 0] < arms[0, 2] or arms[1, 0] > arms[1, 2]:
            raise ValueError(f"unexpected annotation {photo.name}")
        x, y = arms[:, :2].mean(axis=0)
        yield [
            photo.name,
            kind,
            digest,
            hashlib.sha256(label.read_bytes()).hexdigest(),
            base.feature if base else "missing",
            round(float(np.hypot(base.x - x, base.y - y)), 4) if base else "",
            dx,
            dy,
            round(float(np.hypot(pair[0] - dx, pair[1] - dy)), 4) if pair else "",
            round(float(np.hypot(current.x - x - dx, current.y - y - dy)), 4) if pair else "",
            "HOLD",
        ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, default=OUT.parent / "evidence")
    args = p.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    write(
        args.out / "junction.csv",
        [
            "image",
            "label",
            "grey_sha256",
            "annotation_sha256",
            "feature",
            "midpoint_error_px",
            "dx",
            "dy",
            "delta_error_px",
            "follow_error_px",
            "release",
        ],
        evaluate(args.folder),
    )
