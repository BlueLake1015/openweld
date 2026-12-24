"""Diagnostic external image comparison. Retain scores and hashes only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import itertools
from pathlib import Path

import numpy as np
from scipy.ndimage import maximum_filter1d, median_filter, uniform_filter1d

from tools.pilot_cabinet import read
from tools.stripe_trial import OUT, annotated, ridge, write


def continuous(image):
    """Bidirectional bounded-slope support with an explicit restart penalty."""
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2 or min(a.shape) < 41 or not np.isfinite(a).all():
        raise ValueError("invalid input")
    sm = uniform_filter1d(a, 5, axis=1)
    peak = uniform_filter1d(sm, 5, axis=0) - uniform_filter1d(sm, 41, axis=0)
    # Cap bright outliers and discount local background. Fit two directions
    # independently, allowing a discontinuity at a groove shoulder.
    positive = np.maximum(peak, 0)
    support = uniform_filter1d(maximum_filter1d(np.minimum(positive, 55), 17, axis=0), 25, axis=1)
    reward = (np.sqrt(positive) * support / 100).T.copy()

    def propagate(r):
        out = np.zeros_like(r)
        for k in range(1, len(r)):
            prior = out[k - 1] + r[k - 1]
            out[k] = np.maximum(maximum_filter1d(prior, 5), prior.max() - 0.7)
            out[k] -= out[k].max()
        return out

    score = reward + propagate(reward) + propagate(reward[::-1])[::-1]
    y = score.argmax(1)
    x = np.arange(len(y))
    trend = median_filter(y, size=11)
    y = np.where((abs(y - trend) > 14) & (peak[trend, x] > 6), trend, y)
    rows = np.clip(y[None, :] + np.arange(-6, 7)[:, None], 0, len(a) - 1)
    weights = positive[rows, x]
    center = (weights * rows).sum(0) / np.maximum(weights.sum(0), 0.001)
    return np.where((peak[y, x] > 4) & (support[y, x] > 5), center, np.nan)


def evaluate(folder, held, out):
    seen = {r["grey_sha256"] for r in read(OUT / "ridge.csv")}
    rows = []

    for group, path, label, a, x, y, _ in itertools.chain(
        annotated(folder, "development"), annotated(held, "new")
    ):
        digest = hashlib.sha256(a.tobytes()).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        yy, xx = np.ogrid[: len(a), : a.shape[1]]
        bloom = 300 * np.exp(-0.5 * (((xx - a.shape[1] / 2) / 80) ** 2 + ((yy - len(a) / 2) / 140) ** 2))
        reflection = (
            140
            * np.exp(-0.5 * ((yy - len(a) * 0.28 - xx * 0.08) / 2) ** 2)
            * (abs(xx - a.shape[1] / 2) < 90)
        )
        for name, img in [("original", a), ("bloom", a + bloom), ("reflection", a + reflection)]:
            row = [
                group,
                path.name,
                digest,
                hashlib.sha256(label.read_bytes()).hexdigest(),
                name,
                len(x),
            ]
            for detector in (ridge, continuous):
                error = abs(detector(img.clip(0, 255))[x] - y)
                row.extend([int(np.isfinite(error).sum()), int((error <= 5).sum())])
            rows.append(row)
    if {p[0] for p in rows} != {"development", "new"}:
        raise ValueError("no independent images")
    write(
        out,
        [
            "split",
            "image",
            "grey_sha256",
            "annotation_sha256",
            "case",
            "columns",
            "ridge_found",
            "ridge_within5",
            "supported_found",
            "supported_within5",
        ],
        rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("held", type=Path)
    p.add_argument("--out", type=Path, default=OUT.parent / "adaptive/external.csv")
    args = p.parse_args()
    evaluate(args.folder, args.held, args.out)
