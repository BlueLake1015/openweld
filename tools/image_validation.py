"""Offline diagnostic comparisons against two externally annotated datasets. No robot outputs."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, uniform_filter1d
from sklearn.ensemble import ExtraTreesClassifier

from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "docs/results/validation"
TIG = "bed7fed3eea64c15aa5a181bf365f1d32c9fb918"
CHU = "4fe19470f5a4548e9c85bf3b461d90bacd0aae9b"


def stripe(image):
    """Bandpass along columns, suppress isolated spots, then centroid over a local window."""
    a = np.asarray(image, dtype=np.float32)
    sm = uniform_filter1d(a, 5, axis=1)
    response = uniform_filter1d(sm, 5, axis=0) - uniform_filter1d(sm, 41, axis=0)
    x = np.arange(a.shape[1])
    y = response.argmax(axis=0)
    rows = np.clip(y[None, :] + np.arange(-6, 7)[:, None], 0, len(a) - 1)
    weights = np.maximum(response[rows, x], 0)
    center = (weights * rows).sum(axis=0) / np.maximum(weights.sum(axis=0), 0.001)
    return np.where(response[y, x] > 12, center, np.nan)


def laser(folder):
    totals = []
    for f in sorted(folder.glob("*.json")):
        record = json.loads(f.read_text())
        (shape,) = record["shapes"]
        path = folder / Path(record["imagePath"]).name
        if path.stem != f.stem:
            raise ValueError("filename mismatch")
        with Image.open(path) as im:
            a = np.asarray(im.convert("L"))
        if a.shape != (record["imageHeight"], record["imageWidth"]):
            raise ValueError("size mismatch")
        center = stripe(a)
        brightest = a.argmax(axis=0)
        for side, (x0, y0, x1, y1) in enumerate(shape["points"]):
            if abs(x0 - x1) < 10:
                continue
            # Compare the central 60% of each annotated line. Labels are never passed to stripe().
            xx = np.unique(
                np.rint(np.linspace(x0 * 0.8 + x1 * 0.2, x0 * 0.2 + x1 * 0.8, 100)).astype(int)
            )
            xx = xx[(xx >= 0) & (xx < a.shape[1])]
            errors = abs(center[xx] - (y0 + (y1 - y0) * (xx - x0) / (x1 - x0)))
            totals.append(
                [
                    path.name,
                    shape["label"],
                    side,
                    len(xx),
                    int(np.isfinite(errors).sum()),
                    int(np.sum(errors <= 5)),
                    int(np.sum(abs(brightest[xx] - (y0 + (y1 - y0) * (xx - x0) / (x1 - x0))) <= 5)),
                ]
            )
    if len({r[0] for r in totals}) != 441:
        raise ValueError("incomplete test split")
    return totals


def features(a):
    s = gaussian_filter(a, 2)
    y, x = np.indices(a.shape)
    return np.stack((a, s, s - gaussian_filter(a, 6), *np.gradient(s), x, y), axis=2).reshape(-1, 7)


def tig(folder):
    def frame(i):
        with Image.open(folder / "images" / f"{i}.jpg") as f:
            a = np.asarray(f.convert("L"), float)
        with Image.open(folder / "labels" / f"{i}.png") as f:
            mask = np.asarray(f)
        if a.shape != (140, 120) or mask.shape != a.shape or not set(np.unique(mask)) <= {0, 1, 2}:
            raise ValueError(i)
        return a, mask == 1

    rng = np.random.default_rng(42)
    X, Y, more = [], [], []
    aug = np.random.default_rng(763)
    prior = np.zeros((140, 120))
    for i in range(1001, 1101):
        a, b = frame(i)
        prior += b
        keep = (b | (rng.random(a.shape) < 0.055)).ravel()
        X.append(features(a)[keep])
        Y.append(b.ravel()[keep])
        y, x = np.indices(a.shape)
        added = aug.uniform(70, 220) * np.exp(
            -((y - aug.uniform(78, 100)) ** 2 + (x - aug.uniform(48, 72)) ** 2) / aug.uniform(125, 400)
        )
        image = np.clip(a + added + 255 * (aug.random(a.shape) < aug.uniform(0.002, 0.02)), 0, 255)
        more.append(features(image)[keep])
    model = ExtraTreesClassifier(
        n_estimators=24, max_depth=14, min_samples_leaf=4, random_state=42, n_jobs=2
    )
    model.fit(np.vstack(X), np.concatenate(Y))
    enhanced = ExtraTreesClassifier(
        n_estimators=24, max_depth=14, min_samples_leaf=4, random_state=42, n_jobs=2
    )
    enhanced.fit(np.vstack(X + more), np.concatenate(Y + Y))
    rows = []
    for i in range(2901, 3001):
        a, b = frame(i)
        y, x = np.indices(a.shape)
        added = 180 * np.exp(-((y - 90) ** 2 + (x - 60) ** 2) / 250)
        noisy = np.clip(a + added + 255 * (rng.random(a.shape) < 0.01), 0, 255)
        for mode, img in (
            ("position", None),
            ("held", a),
            ("stress", noisy),
            ("augmented", a),
            ("augmented_stress", noisy),
        ):
            if img is None:
                pred = prior >= 50
            else:
                pred = (enhanced if mode.startswith("augmented") else model).predict_proba(
                    features(img)
                )[:, 1].reshape(a.shape) >= 0.9
            tp = int((pred & b).sum())
            fp = int((pred & ~b).sum())
            fn = int((~pred & b).sum())
            rows.append([i, mode, tp, fp, fn, round(tp / (tp + fp + fn), 6)])
    return rows


def generate(a, b, out):
    out.mkdir(exist_ok=True, parents=True)
    stats = {
        "simulation_only": True,
        "machine_release": False,
        "tig_revision": TIG,
        "laser_revision": CHU,
    }
    digests = []
    for folder in (a, b):
        for f in sorted(folder.rglob("*")):
            if f.suffix.lower() in {".png", ".jpg", ".bmp", ".json"} and ".git" not in f.parts:
                digests.append([f.relative_to(folder), hashlib.sha256(f.read_bytes()).hexdigest()])
    write(out / "inputs.csv", ["relative_path", "sha256"], digests)
    t = tig(a)
    write(out / "tig.csv", ["image", "mode", "TP", "FP", "FN", "IoU"], t)
    stats["tig_mean_iou"] = {
        k: round(float(np.mean([r[-1] for r in t if r[1] == k])), 6)
        for k in ("position", "held", "stress", "augmented", "augmented_stress")
    }
    rows = laser(b)
    write(
        out / "stripe.csv",
        ["image", "label", "side", "columns", "accepted", "within5", "brightest_within5"],
        rows,
    )
    stats["stripe"] = {}
    for k in ["all", 0, 1, 2, 3, 4]:
        n, ok, good, base = map(int, np.sum([r[3:] for r in rows if k == "all" or r[1] == k], axis=0))
        stats["stripe"][k] = {"columns": n, "accepted": ok, "within5": good, "brightest_within5": base}
    print(stats)
    (out / "external.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tig", type=Path)
    p.add_argument("laser", type=Path)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args()
    generate(args.tig, args.laser, args.out)
