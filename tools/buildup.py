"""Chronological clearance screen for simulated material on the F10B fixture."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from itertools import pairwise
from pathlib import Path

import numpy as np

from openweld.tracking.moving import read_pass
from tools.digital_trial import plan
from tools.moving_scan import OUT
from tools.pilot_cabinet import read, write
from tools.travel_review import BOUNDS, CAD, CENTER, layout, simulator

# Hypothetical absolute heights above the flat CAD coupons. No process prescription.
STUDIES = {"low": (0.5, 1.0, 1.5), "high": (1.0, 2.0, 3.0)}
HALF_WIDTH = 1.5


def carrier():
    """The loop bend and moving foot are monotone in X. Enclose the entire range."""
    names, groups, boxes = layout()
    lo, hi, _ = simulator("t30.ini")
    mask = np.array([[c in g for c in "XYZ"] for g in groups])
    boxes += mask[:, None, :] * (np.array([lo, hi]) - CENTER)
    additions = read(CAD.parent / "extension/screen.csv")
    fixed = [r for r in additions if not r["part"].startswith("C")]
    boxes = np.concatenate(
        (boxes, np.array([[float(r[k]) for k in BOUNDS] for r in fixed]).reshape(-1, 2, 3))
    )
    names.extend(r["part"] for r in fixed)
    report = {}
    for name in ("C10-X-loop", "C11-moving", "C11-fixed"):
        samples = [r for r in additions if r["part"] == name]
        if sorted(float(r["X_sample"]) for r in samples) != [lo[0], CENTER[0], hi[0]]:
            raise ValueError("unexpected carrier travel")
        bounds = np.array([[float(r[k]) for k in BOUNDS] for r in samples])
        low = bounds[:, :3].min(axis=0)
        high = bounds[:, 3:].max(axis=0)
        hits = np.flatnonzero(((boxes[:, 0] < high) & (boxes[:, 1] > low)).all(axis=1))
        report[name] = {
            "bounds_mm": [*low.tolist(), *high.tolist()],
            "candidates": [names[i] for i in hits],
        }
    return report


def head_and_plate():
    names, _, boxes = layout()
    tip = np.array(json.loads((CAD / "pose.json").read_text())["nominal_tip_mm"])[[0, 2, 1]] * [1, -1, 1]
    head = [r["name"] for r in read(CAD / "head.csv")]
    offsets = boxes[[names.index(n) for n in head]] - tip
    tops = boxes[[names.index("coupon-" + str(i)) for i in range(2)], 1, 2] - tip[2] + CENTER[2]
    if not np.allclose(tops, 97, atol=0.00001, rtol=0) or len(head) != 21:
        raise ValueError("unexpected T30 fixture")
    return head, offsets.round(5), round(float(max(tops)), 4)


def clearance(start, finish, parts, material):
    """Minimum vertical separation over the interval of XY overlap for each pair.

    Each row of material is xmin, ymin, xmax, ymax, top. Parts are relative to the tip.
    Return the part and material indices, station on this leg, and count of nonpositive gaps.
    """
    if not len(material):
        return None
    d = finish - start
    low = material[None, :, :2] - parts[:, None, 1, :2]
    high = material[None, :, 2:4] - parts[:, None, 0, :2]
    parallel = d[:2] == 0
    ratio = np.where(parallel, 1.0, d[:2])
    s, t = (low - start[:2]) / ratio, (high - start[:2]) / ratio
    enter = np.maximum(0, np.where(parallel, 0, np.minimum(s, t)).max(axis=2))
    leave = np.minimum(1, np.where(parallel, 1, np.maximum(s, t)).min(axis=2))
    valid = (enter <= leave) & (~parallel | ((low <= start[:2]) & (start[:2] <= high))).all(axis=2)
    if not valid.any():
        return None
    u = enter if d[2] >= 0 else leave
    gaps = np.where(valid, start[2] + u * d[2] + parts[:, None, 0, 2] - material[None, :, 4], np.inf)
    i, j = np.unravel_index(gaps.argmin(), gaps.shape)
    return float(gaps[i, j]), int(i), int(j), float(u[i, j]), int((gaps <= 0).sum())


def screen(route, heights):
    if (
        len(heights) != 3
        or not np.isfinite(heights).all()
        or not 0 < heights[0] < heights[1] < heights[2]
    ):
        raise ValueError("expected increasing build heights")
    head, parts, plate = head_and_plate()
    witnesses = []
    envelopes = []
    summaries = []
    clipped = 0
    for leg, (prior, row) in enumerate(pairwise(route), 1):
        a, b = np.asarray(prior[3:], float), np.asarray(row[3:], float)
        kind, layer, section = row[:3]
        hit = clearance(a, b, parts, np.asarray([r[3:] for r in envelopes]))
        if hit:
            gap, i, j, u, n = hit
            clipped += n
            witnesses.append(
                {
                    "gap_mm": round(gap, 6),
                    "leg": leg,
                    "action": kind,
                    "pass": layer,
                    "section": section,
                    "part": head[i],
                    "prior_leg": envelopes[j][0],
                    "prior_pass": envelopes[j][1],
                    "position_mm": (a + u * (b - a)).round(6).tolist(),
                    "nonpositive_pairs": n,
                }
            )
        # Complete one strip only AFTER traversing its leg. It is included from the next move on.
        if kind == "track":
            if prior[0] not in ("approach", "track") or prior[1:3] != row[1:3] or b[0] <= a[0]:
                raise ValueError("broken material path")
            envelopes.append(
                [
                    leg,
                    layer,
                    section,
                    float(a[0]),
                    round(float(min(a[1], b[1])) - HALF_WIDTH, 6),
                    float(b[0]),
                    round(float(max(a[1], b[1])) + HALF_WIDTH, 6),
                    plate + heights[layer - 1],
                ]
            )
    if len(envelopes) != 234 or not witnesses:
        raise ValueError("unexpected study route")
    for action in ("transfer", "approach", "track", "retract", "return"):
        group = [r for r in witnesses if r["action"] == action]
        if group:
            summaries.append(min(group, key=lambda r: r["gap_mm"]))
    return {
        "machine_release": False,
        "simulation_only": True,
        "absolute_heights_mm": heights,
        "coupon_top_mm": plate,
        "half_width_mm": HALF_WIDTH,
        "legs": len(route) - 1,
        "strips": len(envelopes),
        "minimum": min(witnesses, key=lambda r: r["gap_mm"]),
        "minimum_by_action": summaries,
        "nonpositive_pairs": clipped,
        "status": "interference" if clipped else "positive modeled gap",
    }, envelopes


def generate(out, source=OUT):
    out.mkdir(exist_ok=True, parents=True)
    ref = read_pass(source / "scan.jsonl.gz")
    follow = read_pass(source / "follow.jsonl.gz", ref)
    results = {"machine_release": False, "simulation_only": True, "carrier": carrier()}
    for name, session in (("offline", ref), ("updated", follow), ("raised", follow)):
        rises = (0, 1, 2) if name == "raised" else (0, 0.5, 0.5)
        route = plan(session.finish()["segments"], rises=rises)
        route["rises_mm"] = rises
        results[name] = route
        for label, heights in STUDIES.items():
            report, rows = screen(route["route"], heights)
            route[label] = report
            print(name, label, report["minimum"], report["nonpositive_pairs"])
            if name == "updated" and label == "low":
                write(
                    out / "strips.csv",
                    ["leg", "pass", "section", "xmin", "ymin", "xmax", "ymax", "top"],
                    rows,
                )
    (out / "clearance.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--source", type=Path, default=OUT)
    args = p.parse_args()
    generate(args.out, args.source)
