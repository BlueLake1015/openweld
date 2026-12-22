"""Re-train a small TIG segmentation network on local files. Writes metrics only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch import nn
from torch.nn.functional import binary_cross_entropy_with_logits, interpolate

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/results/product"


def frames(folder):
    with (ROOT / "docs/results/validation/inputs.csv").open() as f:
        manifest = dict(list(csv.reader(f))[1:])

    def read(name):
        p = folder / name
        if hashlib.sha256(p.read_bytes()).hexdigest() != manifest[name]:
            raise ValueError(name)
        with Image.open(p) as im:
            return np.array(im.convert("L") if name.endswith(".jpg") else im)

    ids = [*range(1001, 1101), *range(2901, 3001)]
    return np.stack([read(f"images/{i}.jpg") for i in ids]), np.stack(
        [read(f"labels/{i}.png") == 1 for i in ids]
    )


class Context(nn.Module):
    """Fully convolutional, one quarter resolution context with a fine skip."""

    def __init__(self):
        super().__init__()

        def block(i, o, stride=1):
            return nn.Sequential(nn.Conv2d(i, o, 3, stride, padding=1), nn.BatchNorm2d(o), nn.SiLU())

        self.first = nn.Sequential(block(1, 8, 2), block(8, 8))
        self.low = nn.Sequential(
            block(8, 16, 2), block(16, 16), block(16, 16), block(16, 16), block(16, 16)
        )
        self.head = nn.Sequential(block(24, 12), block(12, 8), nn.Conv2d(8, 1, 1))

    def forward(self, x):
        fine = self.first(x[:, None] / 127.5 - 1)
        low = interpolate(self.low(fine), scale_factor=2, mode="bilinear", align_corners=False)
        return interpolate(
            self.head(torch.cat((fine, low), 1)), scale_factor=2, mode="bilinear", align_corners=False
        )[:, 0]


def train(a, b, steps):
    torch.manual_seed(873)
    model = Context()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.004)
    rng = np.random.default_rng(42)
    y, x = np.indices((140, 120))
    for step in range(steps):
        if step == steps * 4 // 5:
            optimizer.param_groups[0]["lr"] = 0.0008
        images, labels = [], []
        for i in rng.integers(100, size=6):
            img = a[i] * rng.uniform(0.8, 1.15)
            if rng.random() < 0.65:
                img += rng.uniform(60, 230) * np.exp(
                    -((y - rng.uniform(75, 105)) ** 2 + (x - rng.uniform(46, 74)) ** 2)
                    / rng.uniform(120, 390)
                )
                img += 255 * (rng.random(x.shape) < rng.uniform(0, 0.02))
            r, c = rng.integers(0, 25, size=2)
            sl = np.s_[r : r + 116, c : c + 96]
            flip = rng.choice([-1, 1])
            images.append(img[sl][:, ::flip])
            labels.append(b[i][sl][:, ::flip])
        logits = model(torch.tensor(np.clip(images, 0, 255), dtype=torch.float32))
        mask = torch.tensor(np.stack(labels), dtype=torch.float32)
        prob = logits.sigmoid()
        loss = (
            1
            - (2 * (mask * prob).sum() + 1) / (mask.sum() + prob.sum() + 1)
            + binary_cross_entropy_with_logits(logits, mask, pos_weight=torch.tensor(3.0))
        )
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        if step % 100 == 0:
            print(step, loss.item(), flush=True)
    return model.eval()


def evaluate(folder, out, steps=800):
    torch.set_num_threads(1)
    a, b = frames(folder)
    model = train(a[:100], b[:100], steps)
    # Match the previous comparison's noise sequence, including training subsampling.
    rng = np.random.default_rng(42)
    rng.random(a[:100].shape)
    y, x = np.indices(a.shape[1:])
    glare = 180 * np.exp(-((y - 90) ** 2 + (x - 60) ** 2) / 250)
    stress = np.clip(a[100:] + glare + 255 * (rng.random(a[100:].shape) < 0.01), 0, 255)
    out.mkdir(exist_ok=True, parents=True)
    with (out / "glare.csv").open("w", newline="") as f, torch.no_grad():
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "case", "intersection", "union", "iou", "positive_pixels"])
        for case, images, truth in [
            ("clean", a[100:], b[100:]),
            ("stress", stress, b[100:]),
            ("shift", np.roll(stress, 14, 2), np.roll(b[100:], 14, 2)),
            ("blank", np.full_like(stress, 128), np.zeros_like(b[100:])),
            ("glare_only", np.broadcast_to(glare, stress.shape), np.zeros_like(b[100:])),
        ]:
            masks = (
                torch.cat(
                    [model(t) for t in torch.tensor(images, dtype=torch.float32).split(10)]
                ).numpy()
                > 0
            )
            scores = []
            for i, (pred, ref) in enumerate(zip(masks, truth, strict=True)):
                tp, union = (pred & ref).sum(), (pred | ref).sum()
                score = round(float(tp / union), 6) if ref.any() else ""
                w.writerow([2901 + i, case, tp, union, score, pred.sum()])
                if score != "":
                    scores.append(score)
            print(case, np.mean(scores) if scores else None, masks.sum())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tig", type=Path)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args()
    evaluate(args.tig, args.out)
