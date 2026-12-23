"""Simulated M92 envelope, clamp, tolerance and multipass clearance comparisons."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

import numpy as np

from openweld.tracking.moving import read_pass
from tools.buildup import STUDIES, clearance, screen
from tools.digital_trial import plan
from tools.m92_motion import MODEL, assembly, candidates, rail_margin, sweep
from tools.pass_clearance import TARGET, Blocked, fixtures, head, inspect_route, propose
from tools.pilot_cabinet import ROOT, read, write

OUT = ROOT / "docs/results/clearance"
SOURCE = OUT.parent / "intake"


def routes():
    scan = read_pass(SOURCE / "scan.jsonl.gz")
    for mode, capture in (("offline", scan), ("online", read_pass(SOURCE / "follow.jsonl.gz", scan))):
        yield mode, plan(capture.finish()["segments"], rises=(0, 0.5, 0.5))["route"]


def levels(route, case):
    """Absolute buildup above flat coupons. Variable cases use the higher strip endpoint."""
    if case in STUDIES:
        return np.repeat(STUDIES[case], 78)
    if case not in ("bow", "excess"):
        raise ValueError("unknown scenario")
    x = np.array([[route[i - 1][3], r[3]] for i, r in enumerate(route) if r[0] == "track"])
    bump = np.sin((x - 140) * np.pi / 100) ** 2
    return np.repeat([1.0, 2.0, 3.0], 78) + bump.max(axis=1) * (0.75 if case == "bow" else 2.5)


def minimum(rows, group="head"):
    return min((r for r in rows if r["group"] == group), key=lambda r: r["gap"])


def attempt(route, case, *, clamp=0.0, post=None, xy=0.25, z=0.20):
    fixture = fixtures(clamp_travel=clamp, post=post)
    tops = levels(route, case)
    old = minimum(inspect_route(route, tops, fixture))
    if case in STUDIES and clamp == 0 and post is None:
        baseline = screen(route, STUDIES[case])[0]["minimum"]
        if abs(old["gap"] - baseline["gap_mm"]) > 1e-6 or old["leg"] != baseline["leg"]:
            raise ValueError("original buildup mismatch")
    result = {"original": old, "status": "blocked", "reason": "", "route": []}
    try:
        revised, guarded = propose(route, tops, fixture, xy=xy, z=z)
    except Blocked as exc:
        result["reason"] = str(exc)
        return result
    points = np.array([r[3:] for r in revised])
    pairs = list(sweep(points))
    if any(not a.isdecimal() or not b.isdecimal() for a, b, *_ in pairs):
        raise ValueError("added M92 candidate")
    nominal = inspect_route(revised, tops, fixture)
    lifts = [
        v[5] - u[5]
        for u, v in zip(route, (revised if len(route) == len(revised) else revised[1:-1]), strict=True)
        if v[0] in ("approach", "track")
    ]
    result.update(
        status="proposal",
        route=revised,
        nominal=minimum(nominal),
        guarded=minimum(guarded),
        scanner=minimum(guarded, "scanner"),
        peak_lift=round(float(max(lifts)), 7),
        plane=float(points[:, 2].max()),
        donor_pairs=len(pairs),
        rail=rail_margin(points),
    )
    return result


def tolerance(route, corrected):
    """Hold the proposed route fixed. Disturb the stock and clamp after planning."""
    tops = levels(route, "bow")
    for xy in (0.25, 1.0, 2.0):
        for z in (0.0, 0.20, 0.50, 0.75):
            for clamp in (0.0, 21.0):
                obs = minimum(inspect_route(corrected, tops, fixtures(clamp_travel=clamp), xy=xy, z=z))
                gap = obs["gap"]
                status = (
                    "interference" if gap <= 0 else "below target" if gap < TARGET else "within model"
                )
                yield [xy, z, clamp, gap, obs["leg"], obs["part"], obs["obstacle"], status]


def bar_trial(route):
    """Move bar 1 in and out during one leg. Evaluate in its translating frame."""
    names, columns = fixtures()
    bar = columns[[names.index("F13-bar-1")]]
    parts, boxes = head()
    for leg in (33, 42, 76):
        a, b = np.array([p[3:] for p in route[leg - 1 : leg + 1]])
        for stroke in (0, 20, 25):
            mid = (a + b) * 0.5 - [0, stroke, 0]
            tests = [clearance(p, q, boxes, bar) for p, q in ((a, a), (b, b), (a, mid), (mid, b))]
            worst = min((w for w in tests[2:] if w), default=None)
            end_hits = sum(int(w is not None and w[0] <= 0) for w in tests[:2])
            yield [
                leg,
                route[leg][0],
                stroke,
                end_hits,
                parts[worst[1]] if worst else "",
                round(worst[0], 6) if worst else "",
                int(worst is not None and worst[0] <= 0),
            ]


def inventory():
    model = assembly()
    ledger = {(r["first"], r["second"]): r for r in read(MODEL / "donor.csv")}
    i, j, _, _ = candidates(-0.0001)
    if {(model.names[a], model.names[b]) for a, b in zip(i, j, strict=True)} != ledger.keys():
        raise ValueError("donor comparison mismatch")
    sampled = [r for r in ledger.values() if float(r["mesh_gap_mm"]) < 0.05]
    if any(float(r[k]) > 1e-5 for r in sampled for k in ("start_mm3", "middle_mm3", "end_mm3")):
        raise ValueError("sampled solid interference")
    return {
        "machine_release": False,
        "simulation_only": True,
        "solids": len(model.names),
        "donor_candidates": len(ledger),
        "mesh_separated": len(ledger) - len(sampled),
        "unresolved": len(sampled),
        "boolean_samples": 3 * len(sampled),
    }


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    records, pairs, stress, paths, clamps = [], [], [], [], []
    summary = inventory()
    for mode, route in routes():
        for label, case, options in [
            ("low", "low", {}),
            ("high", "high", {}),
            ("bow", "bow", {}),
            ("excess", "excess", {}),
            ("clamp", "high", {"clamp": 24.0}),
            ("post", "high", {"post": 127.9}),
            ("tall post", "high", {"post": 129.8}),
        ]:
            r = attempt(route, case, **options)
            old = r["original"]
            row = [mode, label, r["status"], r["reason"], old["gap"], old["leg"], old["obstacle"]]
            if r["route"]:
                row.extend(
                    [
                        r["nominal"]["gap"],
                        r["guarded"]["gap"],
                        r["scanner"]["gap"],
                        r["peak_lift"],
                        r["plane"],
                        len(r["route"]) - 1,
                        r["donor_pairs"],
                        *r["rail"],
                    ]
                )
            else:
                row.extend([""] * 10)
            records.append(row)
            if label not in ("low", "high", "bow", "post"):
                continue
            revised = r["route"]
            if label == "bow":
                clamps.extend([[mode, *t] for t in bar_trial(revised)])
                stress.extend([[mode, *t] for t in tolerance(route, revised)])
                for allowance in (-0.0001, 0.25):
                    pairs.extend(
                        [
                            [mode, allowance, *pair]
                            for pair in sweep(np.array([p[3:] for p in revised]), allowance)
                        ]
                    )
            fixture = fixtures(**options)
            tops = levels(route, case)
            for tag, path in (("before", route), ("after", revised)):
                gaps = {(r["leg"], r["group"]): r for r in inspect_route(path, tops, fixture)}
                for i, point in enumerate(path):
                    hit = gaps.get((i, "head"), {})
                    paths.append(
                        [
                            mode,
                            label,
                            tag,
                            i,
                            *point[:5],
                            round(point[5], 7),
                            hit.get("gap", ""),
                            hit.get("obstacle", ""),
                            gaps.get((i, "scanner"), {}).get("gap", ""),
                        ]
                    )
    write(
        out / "cases.csv",
        [
            "mode",
            "case",
            "status",
            "reason",
            "before_mm",
            "leg",
            "obstacle",
            "after_mm",
            "guarded_mm",
            "scanner_guarded_mm",
            "lift_mm",
            "transfer_mm",
            "legs",
            "donor_pairs",
            "rail_x",
            "rail_y",
            "rail_z",
        ],
        records,
    )
    write(
        out / "paths.csv",
        [
            "mode",
            "case",
            "version",
            "leg",
            "action",
            "layer",
            "section",
            "x",
            "y",
            "z",
            "gap_mm",
            "obstacle",
            "scanner_mm",
        ],
        paths,
    )
    write(
        out / "sweep.csv",
        ["mode", "expansion_mm", "first", "second", "first_leg", "entry", "last_leg", "exit", "legs"],
        pairs,
    )
    write(
        out / "tolerance.csv",
        ["mode", "xy_mm", "z_mm", "clamp_mm", "gap_mm", "leg", "part", "obstacle", "result"],
        stress,
    )
    write(
        out / "clamps.csv",
        ["mode", "leg", "action", "stroke_mm", "endpoint_hits", "part", "gap_mm", "interference"],
        clamps,
    )
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    data = {name: read(out / (name + ".csv")) for name in ("cases", "tolerance", "clamps")}
    data["paths"] = [
        [
            r[k]
            for k in (
                "mode",
                "case",
                "version",
                "leg",
                "action",
                "layer",
                "section",
                "x",
                "y",
                "z",
                "gap_mm",
                "scanner_mm",
            )
        ]
        for r in read(out / "paths.csv")
    ]
    template = Path(__file__).with_name("clearance.html").read_text()
    (out / "review.html").write_text(
        template.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
