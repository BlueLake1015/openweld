"""Offline and streaming simulation with five co-registered repeats and explicit gaps."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

import numpy as np

from openweld.tracking.adaptive import Burst, Review
from openweld.tracking.metric import GRID
from openweld.tracking.passes import passes
from tools.travel_review import ROOT, check, intervals, layout, rail_limits, simulator

OUT = ROOT / "docs/results/digital"
FAULTS = {
    "missing": "missing or misplaced",
    "blind": "insufficient",
    "glare": "insufficient",
    "tack": "possible tack",
    "stale": "clock",
    "clock": "cadence",
    "shift": "lost seam",
    "double": "inconsistent",
    "jump": "root jump",
}


def drive():
    # Integrate feed at 1 ms. The exposure trigger is the encoder crossing, never callback time.
    t = np.arange(90000) * 0.001
    v = 3.25 + 1.10 * np.sin(t * 0.8) + 0.35 * np.cos(t * 2.7)
    x = 83 + np.r_[0, np.cumsum(v[:-1])] * 0.001
    return t, x, v


def truth(i, follow):
    t = i / 94
    change = 0.5 * np.sin(np.pi * t) ** 2 if follow else 0
    return [
        290 + 0.6 * np.sin(2 * np.pi * t) + change,
        99.1 + 0.18 * np.sin(4 * np.pi * t) + 0.35 * change,
    ]


def synthetic(seed, follow, case="normal"):
    rng = np.random.default_rng(seed + int(follow) * 10000)
    t, x, _ = drive()
    for i, k in enumerate(np.searchsorted(x, 83 + np.arange(95))):
        bad = case if i == 64 else ""
        if bad == "missing":
            continue
        visible = (4 <= i <= 42 or 50 <= i <= 90) and bad != "shift"
        y, z = truth(i, follow)
        # Repeated inputs are pre-registered to a common exposure pose.
        py, pz = 290 + 0.22 * np.sin(i * 0.22), 100 + 0.12 * np.cos(i * 0.17)
        width = 3.1 + 1.2 * np.sin(i * 0.17)
        raw = []
        for j in range(5):
            pos = y - py + (0.2 if bad == "double" and j == 2 else 0.65 if bad == "jump" else 0)
            h = np.minimum(1, 2 * abs(GRID - pos) / width) if visible else np.ones_like(GRID)
            h = h + z - pz + rng.normal(0, 0.002, GRID.size)
            if bad == "tack":
                h = np.where(abs(GRID) < 0.6, 0.6, 0)
            if bad == "blind" or (j == 0 and i % 3 == 0):
                h = None
            elif bad == "glare" or (j == 1 and i % 4 == 0):
                h[270:324] = 8
            raw.append(h)
        capture = float(t[k] + (0.55 if bad == "clock" else 0))
        delay = 0.14 if bad == "stale" else float(rng.uniform(0.005, 0.096))
        yield Burst(i, capture, capture + delay, float(x[k]), float(py), float(pz), tuple(raw))


def plan(segments, layers=3, keepouts=(), *, rises=(0, 0.5, 0.5)):
    """Connect ordered groove sections at clearance height. Screen every linear segment."""
    if type(layers) != int or not 1 <= layers <= 3 or not segments or len(rises) != 3:
        raise ValueError("invalid plan")
    lo, hi, home = simulator("t30.ini")
    route = [["home", 0, 0, *home.tolist()]]
    last = -np.inf
    paths = []
    for segment in segments:
        if not len(segment) or segment[0][0] <= last:
            raise ValueError("segment order")
        last = segment[-1][0]
        paths.append(
            passes(
                {
                    "simulation_only": True,
                    "targets": [{"x_mm": p[0], "target_yz_mm": p[1:]} for p in segment],
                },
                offsets=tuple(zip((0, -0.6, 0.6), rises, strict=True)),
            )[:layers]
        )
    for layer in range(layers):
        for j, group in enumerate(paths, 1):
            p = group[layer]["xyz_mm"]
            route.append(["transfer", layer + 1, j, *p[0][:2], 128.0])
            route.append(["approach", layer + 1, j, *p[0]])
            route.extend(["track", layer + 1, j, *xyz] for xyz in p[1:])
            route.append(["retract", layer + 1, j, *p[-1][:2], 128.0])
    route.append(["return", 0, 0, *home.tolist()])
    points = np.array([r[3:] for r in route])
    if np.any(points < lo) or np.any(points > hi):
        raise ValueError("outside T30 bounds")
    model = layout()
    pairs = intervals(*model)
    # Optional boxes already expanded into forbidden tip positions in pilot coordinates.
    for j, box in enumerate(keepouts):
        b = np.asarray(box, dtype=float)
        if b.shape != (6,) or not np.isfinite(b).all() or np.any(b[:3] >= b[3:]):
            raise ValueError("invalid keepout")
        pairs.append([f"keepout-{j}", "tool", "fixed", "XYZ", *b])
    report = check(points, pairs, rail_limits(*model))
    if report["added_box_candidates"] or min(report["rail_end_margins_mm"].values()) <= 0:
        raise ValueError("possible intersection")
    return {
        "simulation_only": True,
        "machine_release": False,
        "route": route,
        "screen": report,
        "length_mm": round(float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum()), 5),
    }


def run(seed=41, inject=True):
    scan = Review()
    for b in synthetic(seed, False):
        scan.push(b)
    cases = {}
    for case, reason in FAULTS.items() if inject else ():
        follower = Review(scan)
        try:
            for b in synthetic(seed, True, case):
                follower.push(b)
        except ValueError as exc:
            if reason not in str(exc) or not follower.closed:
                raise
            cases[case] = {"index": len(follower.records), "diagnostic": str(exc)}
        else:
            raise ValueError("missed fault " + case)
    # Fresh pass after all rejection cases.
    follower = Review(scan)
    for b in synthetic(seed, True):
        follower.push(b)
    review = follower.finish()
    t, x, v = drive()
    observed = review["observations"]
    good = [r for r in observed if r["target"] is not None]
    error = np.array([np.subtract(r["target"], truth(r["index"], True)) for r in good])
    stats = {
        "faults": cases,
        "seed": seed,
        "segments": [len(s) for s in review["segments"]],
        "peak_error_mm": abs(error).max(axis=0).round(6).tolist(),
        "min_score": round(min(r["score"] for r in observed), 5),
        "min_margin_s": round(min(r["margin_s"] for r in observed), 5),
        "max_callback_shift_mm": round(
            max(np.interp(r["ready_s"], t, x) + 60 - r["x_mm"] for r in observed), 5
        ),
        "feed_range_mm_s": np.round([min(v[x <= 237]), max(v[x <= 237])], 5).tolist(),
    }
    return {
        **review,
        "summary": stats,
        "offline": plan(scan.finish()["segments"]),
        "updated": plan(review["segments"]),
    }


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    data = run()
    print(data["summary"])
    (out / "path.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
