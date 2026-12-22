"""Evaluate neural and geometric agreement on unseen synthetic seeds and local scans."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path

import numpy as np
import torch

from openweld.tracking._weldscan import model
from openweld.tracking._weldscan.profiles import load_profiles
from openweld.tracking._weldscan.synthetic import make_dataset
from openweld.tracking.detectors import locate
from openweld.tracking.residual import consensus
from tools.check_tracking import SAMPLES, flat_profiles
from tools.learning_review import OUT as NETWORK
from tools.learning_review import restore
from tools.pilot_cabinet import ROOT, write


def generate(out):
    torch.set_num_threads(1)
    net = restore(NETWORK / "keypoints.npz")
    groups = []
    for level in range(3):
        data, truth = make_dataset(100, 7310 + level, level)
        groups.extend(
            [
                (f"level-{level}", data, truth),
                (f"flat-{level}", np.stack(list(flat_profiles(level))), None),
            ]
        )
    groups.append(("recorded", load_profiles(SAMPLES / "lds_scan1.csv")[140:200], None))
    rows = []
    for label, images, truth in groups:
        for i, (signal, prediction) in enumerate(zip(images, model.predict(net, images), strict=True)):
            try:
                geo = locate(signal, "groove")
            except ValueError:
                geo = None
            candidate = consensus(geo, tuple(map(float, prediction)))
            rows.append(
                [
                    label,
                    i,
                    geo,
                    float(prediction[1]),
                    candidate,
                    None if truth is None else float(truth[i, 1]),
                ]
            )
    out.mkdir(exist_ok=True, parents=True)
    write(out / "fusion.csv", ["case", "index", "geometry", "neural", "fused", "truth"], rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "docs/results/product")
    generate(p.parse_args().out)
