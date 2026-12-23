"""Reproducible, position-indexed diagnostic experiments on synthetic and saved bursts."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import product
from pathlib import Path

import numpy as np

from openweld.tracking.metric import GRID
from openweld.tracking.moving import read_pass
from openweld.tracking.residual import (
    ResidualReview,
    contrast_line,
    flat_root,
    registered_line,
)
from tools.buildup import STUDIES, screen
from tools.digital_trial import plan, truth
from tools.moving_scan import OUT as MOVING
from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "docs/results/product"


def contrast_samples(case, noise):
    """Keep the original single-survey draws identical for paired comparisons."""
    x = np.linspace(-6, 6, 2048)
    rng = np.random.default_rng(591)
    for _ in range(80):
        y = rng.uniform(-2, 2)
        v = 0.65 + 0.015 * x + rng.normal(0, noise, (5, len(x)))
        dip = np.exp(-0.5 * ((x - y) / 0.015) ** 2)
        if case in ("dark", "faint", "double"):
            v -= (0.07 if case == "faint" else 0.23) * dip
        if case == "flash":
            v[:2] -= 0.3 * dip
        if case in ("scratch", "near-scratch", "double"):
            distance = 0.09 if case == "near-scratch" else 0.6
            v -= 0.23 * np.exp(-0.5 * ((x - y - distance) / 0.015) ** 2)
        yield y, np.clip(v, 0, 1), y + rng.normal(0, 0.025)


def visibility():
    for case, noise in product(
        ("blank", "faint", "dark", "double", "flash", "scratch", "near-scratch"), (0.006, 0.02, 0.035)
    ):
        errors = []
        gated = []
        for y, frames, prior in contrast_samples(case, noise):
            root = contrast_line(frames)
            if root is not None:
                errors.append(abs(root - y))
            if registered_line(root, prior) is not None:
                gated.append(abs(root - y))
        yield [
            case,
            noise,
            80,
            len(errors),
            sum(e > 0.05 for e in errors),
            round(max(errors), 6) if errors else "",
            len(gated),
            sum(e > 0.05 for e in gated),
        ]


def replay():
    before = read_pass(MOVING / "scan.jsonl.gz")
    after = read_pass(MOVING / "follow.jsonl.gz", before)
    observer = None
    for i, (a, b) in enumerate(zip(before.review.records, after.review.records, strict=True)):
        if a["measured"] is None:
            observer = None
            continue
        if observer is None:
            observer = ResidualReview()
        point, confidence = observer.observe(
            i, b["capture_s"], b["ready_s"], a["measured"], b["measured"], b["score"]
        )
        yz = truth(i, True)
        yield [
            i,
            b["x_mm"],
            *np.round(
                [
                    *a["measured"],
                    *b["measured"],
                    *point,
                    *yz,
                    confidence,
                    (b["ready_s"] - b["capture_s"]) * 1000,
                ],
                6,
            ),
        ]


def path(s, bow):
    # Local lateral and vertical coordinates in a simulated station frame.
    angle = 2 * np.pi * s / 96
    return (
        np.array([0.65 * np.sin(2 * angle) + 0.25 * np.cos(angle), 0.32 * np.sin(3 * angle)])
        + bow * np.sin(angle / 2) ** 2
    )


def endurance(seed, feed, latency, n=192):
    rng = np.random.default_rng(seed)
    bow = np.array([rng.uniform(-0.75, 0.75), rng.uniform(0.2, 0.6)])
    speeds = feed * (1 + 0.18 * np.sin(np.arange(n) * 0.143))
    ds = 0.5
    stamps = np.cumsum(ds / speeds)
    waits = rng.uniform(0.005, latency, n)
    errors = []
    observer = ResidualReview()
    for i, (t, v, delay) in enumerate(zip(stamps, speeds, waits, strict=True)):
        s = i * ds
        ref = path(s, 0)
        actual = path(s, bow)
        measured = actual + rng.normal(0, 0.009, 2)
        estimate, score = observer.observe(s, t, t + delay, ref, measured, rng.uniform(0.65, 1))
        # Callback-only registration would assign a stale observation to a later station.
        errors.append(
            [
                np.linalg.norm(ref - actual),
                np.linalg.norm(measured - path(s + v * delay, bow)),
                np.linalg.norm(measured - actual),
                np.linalg.norm(estimate - actual),
                score,
            ]
        )
    a = np.array(errors)
    return [
        seed,
        feed,
        latency,
        n,
        *np.round(
            [
                *np.sqrt(np.mean(a[:, :4] ** 2, axis=0)),
                np.quantile(a[:, 3], 0.95),
                max(a[:, 3]),
                min(a[:, 4]),
            ],
            6,
        ),
    ]


def buildup():
    after = read_pass(MOVING / "follow.jsonl.gz", read_pass(MOVING / "scan.jsonl.gz"))
    route = plan(after.finish()["segments"], rises=(0, 1, 2))["route"]
    for bow, extra, bias in product((0.5, 1.0), (0.3, 0.5), (-0.25, 0, 0.25)):
        for compensation in (False, True):
            test = [list(row) for row in route]
            for row in test:
                if row[0] in ("approach", "track"):
                    phase = np.pi * (row[3] - 140) / 100
                    # Interpolate simulated sparse plate survey, relative to nominal coupon.
                    nodes = np.linspace(0, np.pi, 11)
                    observed = np.interp(phase, nodes, (bow + bias) * np.sin(nodes) ** 2)
                    row[5] += (observed if compensation else 0) - bow * np.sin(phase) ** 2
            result, _ = screen(test, [h + extra for h in STUDIES["high"]])
            yield [bow, extra, bias, int(compensation), result["minimum"]["gap_mm"], result["status"]]


def trapezoid():
    for case, noise in product(("clear", "partial", "tack", "margin", "tilted"), (0.003, 0.008)):
        rng = np.random.default_rng(814)
        errors = []
        flat = 0
        for _ in range(100):
            y = rng.uniform(-1.3, 1.3)
            width = rng.uniform(0.65, 1.85)
            depth = rng.uniform(0.7, 1.5)
            a, b = rng.uniform(0.6, 1.2, size=2)
            offset = rng.uniform(-0.03, 0.03) if case != "tilted" else 0.2
            x = GRID - y
            z = np.clip(np.maximum(-a * (x + width / 2), b * (x - width / 2)), 0, depth) - depth
            if case == "margin":
                z[:] = 0
            if case == "tack":
                z[abs(x) < 0.31] += 0.35
            if case == "partial":
                z[x > 0.25] = 0
            z += rng.normal(0, noise, len(x)) + offset * GRID
            try:
                result = flat_root(z)
            except ValueError:
                continue
            if result is None:
                flat += 1
            else:
                errors.append(abs(result[0] - y))
        yield [case, noise, 100, len(errors), flat, round(max(errors), 6) if errors else ""]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "trapezoid.csv", ["case", "noise", "count", "located", "flat", "max_y_error"], trapezoid()
    )
    write(
        out / "contrast.csv",
        [
            "case",
            "noise",
            "count",
            "located",
            "wrong_over_50um",
            "max_error_mm",
            "gated",
            "gated_wrong_over_50um",
        ],
        visibility(),
    )
    write(
        out / "residual.csv",
        [
            "station",
            "x",
            "scan_y",
            "scan_z",
            "raw_y",
            "raw_z",
            "review_y",
            "review_z",
            "truth_y",
            "truth_z",
            "confidence",
            "delay_ms",
        ],
        replay(),
    )
    write(
        out / "endurance.csv",
        [
            "seed",
            "feed",
            "max_delay_s",
            "samples",
            "scan_rms",
            "callback_rms",
            "registered_rms",
            "filtered_rms",
            "p95",
            "peak",
            "min_score",
        ],
        [endurance(*r) for r in product(range(64), (2.0, 3.0, 4.0), (0.03, 0.095))],
    )
    write(
        out / "bow.csv", ["bow", "excess", "bias", "compensated", "minimum_gap_mm", "result"], buildup()
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
