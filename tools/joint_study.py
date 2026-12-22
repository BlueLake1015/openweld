"""Variable-feed burst trials on known joint models, plus displacement sensitivities."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import product
from pathlib import Path

import numpy as np

from openweld.tracking.adaptive import Burst, Review
from openweld.tracking.metric import GRID, KINDS, feature
from openweld.tracking.moving import read_pass
from tools.buildup import STUDIES, screen
from tools.digital_trial import drive, plan
from tools.metric_trials import fixture
from tools.moving_scan import OUT as MOVING
from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "docs/results/validation"


def trial(kind, case):
    job, actual = fixture(kind, 29, 60)
    t, x, _ = drive()
    crossing = np.searchsorted(x, 83 + np.arange(95))
    base = None
    rng = np.random.default_rng(721)
    for name in ("scan", "follow"):
        session = Review(base, kind=kind)
        for i, row in enumerate(job[name]):
            stamp = float(t[crossing[i]])
            heights, lamp = [], []
            for j in range(5):
                h = np.array(row["height_mm"]) + rng.normal(0, 0.001, GRID.size)
                light = np.array(row["intensity"]) if kind == "contrast" else None
                if j == 0:
                    h = None
                elif j == 1:
                    h[300:317] = 8
                if name == "follow":
                    if case == "endpoint" and i == 4:
                        h = np.zeros_like(GRID)
                        light = np.full(2048, 0.75)
                    if case == "tack" and i == 40 and j == 2:
                        h = np.where(abs(GRID) < 0.4, 0.6, 0)
                heights.append(h)
                lamp.append(light)
            try:
                session.push(
                    Burst(
                        i,
                        stamp,
                        stamp + 0.04,
                        float(x[crossing[i]]),
                        row["y_mm"],
                        row["z_mm"],
                        tuple(heights),
                        intensities=tuple(lamp),
                    )
                )
            except ValueError as exc:
                if (
                    not session.closed
                    or name != "follow"
                    or (case, i) not in [("tack", 40), ("endpoint", 4)]
                ):
                    raise
                return [kind, case, i, str(exc), "", ""]
        data = session.finish()
        base = session
    if case != "normal":
        raise ValueError("undetected error")
    points = np.array(data["segments"][0])
    peak = np.max(abs(points[:, 1:] - actual), axis=0)
    return [kind, case, len(points), "complete", *peak.round(6)]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "joint.csv",
        ["model", "case", "stations_before_end", "outcome", "peak_Y_mm", "peak_Z_mm"],
        [trial(k, c) for k, c in product(KINDS, ("normal", "endpoint", "tack"))],
    )
    rows = []
    for contrast, noise in product((0, 0.1, 0.2, 0.3, 0.4, 0.55), (0.003, 0.012, 0.03)):
        rng = np.random.default_rng(71)
        errors = []
        for _ in range(60):
            y = rng.uniform(-1.5, 1.5)
            intensity = (
                0.75
                - contrast * np.exp(-0.5 * ((np.linspace(-6, 6, 2048) - y) / 0.015) ** 2)
                + rng.normal(0, noise, 2048)
            )
            try:
                root = feature("contrast", np.zeros_like(GRID), intensity)
            except ValueError:
                continue
            if root is not None:
                errors.append(abs(root[0] - y))
        rows.append([contrast, noise, 60, len(errors), round(max(errors), 6) if errors else ""])
    write(out / "visibility.csv", ["dip", "noise_sigma", "samples", "localized", "peak_error_mm"], rows)
    follow = read_pass(MOVING / "follow.jsonl.gz", read_pass(MOVING / "scan.jsonl.gz"))
    path = plan(follow.finish()["segments"], rises=(0, 1, 2))
    changes = []
    for distortion, crown in product((0, 0.25, 0.5, 1), (0.1, 0.3, 0.5)):
        # Sensitivity to plate bow and excess material relative to a previously planned route.
        copy = [list(r) for r in path["route"]]
        for r in copy:
            if r[0] in ("approach", "track"):
                r[5] -= distortion * np.sin(np.pi * (r[3] - 140) / 100) ** 2
        report, _ = screen(copy, [h + crown for h in STUDIES["high"]])
        changes.append([distortion, crown, report["minimum"]["gap_mm"], report["status"]])
    write(
        out / "distortion.csv",
        ["relative_bow_mm", "extra_crown_mm", "minimum_gap_mm", "status"],
        changes,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
