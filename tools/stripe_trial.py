"""Diagnostic stripe recovery on local annotated images. No image redistribution."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter1d, median_filter, uniform_filter1d

from tools.image_validation import stripe
from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "docs/results/product"


def ridge(image):
    """Reward bands that continue across neighbouring columns, including sloping stripes."""
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2 or min(a.shape) < 41 or not np.isfinite(a).all():
        raise ValueError("image layout")
    local = uniform_filter1d(a, 5, axis=1)
    response = uniform_filter1d(local, 5, axis=0) - uniform_filter1d(local, 41, axis=0)
    peaks = np.maximum(response, 0)
    support = uniform_filter1d(maximum_filter1d(np.minimum(peaks, 55), 17, axis=0), 25, axis=1)
    score = np.sqrt(peaks) * support
    x = np.arange(a.shape[1])
    y = score.argmax(0)
    # Repair isolated column jumps only if the replacement has local evidence.
    trend = median_filter(y, size=11)
    y = np.where((abs(y - trend) > 14) & (response[trend, x] > 6), trend, y)
    rows = np.clip(y[None, :] + np.arange(-6, 7)[:, None], 0, len(a) - 1)
    weights = peaks[rows, x]
    center = (weights * rows).sum(0) / np.maximum(weights.sum(0), 0.001)
    return np.where((support[y, x] > 5) & (response[y, x] > 4), center, np.nan)


def annotated(folder, group):
    for f in sorted(folder.glob("*.json")):
        record = json.loads(f.read_text())
        (shape,) = record["shapes"]
        path = folder / Path(record["imagePath"]).name
        if path.stem != f.stem:
            raise ValueError("unpaired label")
        with Image.open(path) as im:
            a = np.array(im.convert("L"))
        if a.shape != (record["imageHeight"], record["imageWidth"]):
            raise ValueError("resolution")
        xx, yy = [], []
        for x0, y0, x1, y1 in shape["points"]:
            if abs(x0 - x1) < 10:
                continue
            x = np.unique(
                np.rint(np.linspace(x0 * 0.8 + x1 * 0.2, x0 * 0.2 + x1 * 0.8, 100)).astype(int)
            )
            x = x[(x >= 0) & (x < a.shape[1])]
            xx.extend(x)
            yy.extend(y0 + (y1 - y0) * (x - x0) / (x1 - x0))
        yield group, path, f, a, np.array(xx, int), np.array(yy), shape["label"]


def examples(folder):
    for path in sorted((folder / "Images").glob("*.jpg")):
        f = folder / "Labels" / (path.stem + "_label.png")
        with Image.open(path) as im:
            a = np.array(im.convert("L"))
        with Image.open(f) as im:
            mask = np.array(im) > 0
        if mask.shape != a.shape:
            raise ValueError("mask shape")
        # Omit columns with multiple separate mask segments.
        start = mask & ~np.vstack((np.zeros((1, mask.shape[1]), bool), mask[:-1]))
        xx = np.where(start.sum(0) == 1)[0]
        yy = (mask.argmax(0)[xx] + len(mask) - 1 - mask[::-1].argmax(0)[xx]) / 2
        yield "UNLS", path, f, a, xx, yy, "single"


def generate(original, extra, unls, out):
    out.mkdir(exist_ok=True, parents=True)
    stats = []
    seen = set()
    for data, count in [
        (annotated(original, "exp_ori"), 441),
        (annotated(extra, "exp_val"), 222),
        (examples(unls), 10),
    ]:
        rows = []
        for group, path, label, a, x, y, kind in data:
            digest = hashlib.sha256(a.tobytes()).hexdigest()
            row = [
                group,
                path.name,
                kind,
                digest,
                hashlib.sha256(label.read_bytes()).hexdigest(),
                int(digest in seen),
                len(x),
            ]
            seen.add(digest)
            for detector in (stripe, ridge):
                err = abs(detector(a)[x] - y)
                row.extend([int(np.isfinite(err).sum()), int((err <= 5).sum())])
            rows.append(row)
        if len(rows) != count:
            raise ValueError("incomplete evaluation")
        print(group, np.sum([r[5:] for r in rows], axis=0), flush=True)
        stats.extend(rows)
    write(
        out / "ridge.csv",
        [
            "set",
            "image",
            "label",
            "grey_sha256",
            "annotation_sha256",
            "duplicate",
            "columns",
            "old_found",
            "old_within5",
            "new_found",
            "new_within5",
        ],
        stats,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("original", "extra", "unls"):
        p.add_argument(k, type=Path)
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    generate(a.original, a.extra, a.unls, a.out)
