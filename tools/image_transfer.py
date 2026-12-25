"""New split of annotated stripes under simulated translation, occlusion and bloom."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
from pathlib import Path

import numpy as np

from tools.production import OUT, export, read
from tools.stripe_stress import annotated, continuous, ridge


def measure(path):
    known = {
        r["grey_sha256"]
        for name in ("product/ridge", "adaptive/external")
        for r in read(OUT.parent / (name + ".csv"))
    }
    for _, photo, label, img, x, y, kind in annotated(path, "additional"):
        digest = hashlib.sha256(img.tobytes()).hexdigest()
        if digest in known:
            continue
        known.add(digest)
        rng = np.random.default_rng(int(digest[:8], 16))
        dy = int(rng.integers(-20, 21))
        shifted = np.roll(img, dy, axis=0)
        if dy > 0:
            shifted[:dy] = 0
        elif dy < 0:
            shifted[dy:] = 0
        v, u = np.ogrid[: img.shape[0], : img.shape[1]]
        cx = rng.uniform(0, img.shape[1])
        cy = rng.uniform(0, img.shape[0])
        bloom = 310 * np.exp(-0.5 * (((u - cx) / 110) ** 2 + ((v - cy) / 125) ** 2))
        disturbed = np.where(abs(u - cx) < 12, 0, np.minimum(255, shifted + bloom))
        for name, a, yy in [
            ("original", img, y),
            ("shift", shifted, y + dy),
            ("occlusion", disturbed, y + dy),
        ]:
            use = (yy >= 0) & (yy < img.shape[0])
            row = [
                photo.name,
                kind,
                digest,
                hashlib.sha256(label.read_bytes()).hexdigest(),
                name,
                dy if name != "original" else 0,
                int(use.sum()),
            ]
            for fn in (ridge, continuous):
                e = abs(fn(a)[x[use]] - yy[use])
                row.extend([int(np.isfinite(e).sum()), int((e <= 5).sum()), int((e > 20).sum())])
            yield row


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--out", type=Path, default=OUT.parent / "control")
    opt = p.parse_args()
    opt.out.mkdir(exist_ok=True, parents=True)
    export(
        opt.out,
        "images",
        "photo label grey_sha256 annotation_sha256 case dy_pixels columns ridge_found ridge_within5 ridge_over20 supported_found supported_within5 supported_over20",
        measure(opt.folder),
    )
