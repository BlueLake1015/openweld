"""Translation-only travel comparison of the T30 conversion and the reference LinuxCNC simulation."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import configparser
import json
from itertools import combinations, pairwise
from pathlib import Path

import numpy as np

from tools.pilot_cabinet import ROOT, read, write

CAD = ROOT / "cad/arc_one/conversion"
REPORT = ROOT / "docs/results/travel"
CENTER = np.array([190.0, 290.0, 100.0])
BOUNDS = ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax")
GROUPS = ("fixed", "Y", "XY", "XYZ")


def layout():
    base = read(CAD / "source-solids.csv")
    if len(base) != 1257 or any(int(r["id"]) != i for i, r in enumerate(base)):
        raise ValueError("unexpected source inventory")
    pose = json.loads((CAD / "pose.json").read_text())
    shift = np.array(pose["source_shift_mm"])
    tip = np.array(pose["nominal_tip_mm"])
    names = []
    group = []
    boxes = []

    def add(name, g, r, offset):
        world = np.array([float(r[k]) for k in BOUNDS]).reshape(2, 3) + offset
        local = world[:, [0, 2, 1]] * [1, -1, 1]
        boxes.append([local.min(axis=0), local.max(axis=0)])
        names.append(name)
        group.append(g)

    for r in base:
        g = r["motion"]
        if g == "removed":
            continue
        add(r["id"], g, r, shift * [c in g for c in "XZY"])
    for r in read(CAD / "static.csv"):
        add(r["name"], "fixed", r, np.zeros(3))
    for r in read(CAD / "head.csv"):
        add(r["name"], "XYZ", r, tip)
    if len(set(names)) != len(names) or len(names) != 1286 or set(group) != set(GROUPS):
        raise ValueError("incomplete assembly")
    boxes = np.asarray(boxes)
    if not np.isfinite(boxes).all() or not (boxes[:, 1] > boxes[:, 0]).all():
        raise ValueError("bad bounds")
    return names, np.asarray(group), boxes


def rail_limits(names, groups, boxes):
    limits = []
    for axis, (rails, blocks) in enumerate([((521, 522), 742), ((41, 507), 533), ((821, 822), 976)]):

        def span(ids, axis=axis):
            b = boxes[[names.index(str(j)) for j in ids], :, axis]
            return b[:, 0].min(), b[:, 1].max()

        rail = span(rails)
        if any(not np.allclose(span([i]), rail) for i in rails):
            raise ValueError("rail ends disagree")
        block = span(range(blocks, blocks + 40))
        c = "XYZ"[axis]
        sign = 1 if c in groups[names.index(str(blocks))] else -1
        if (c in groups[names.index(str(rails[0]))]) == (sign == 1):
            raise ValueError("unknown relative motion")
        lo, hi = sorted(CENTER[axis] + sign * (np.array(rail) - block))
        limits.append(
            [
                c,
                round(rail[1] - rail[0], 3),
                round(block[1] - block[0], 3),
                round(float(lo), 4),
                round(float(hi), 4),
            ]
        )
    return limits


def simulator(filename="gantry.ini"):
    ini = configparser.ConfigParser()
    ini.read(ROOT / "motion/bench" / filename)
    keys = ("MIN_LIMIT", "MAX_LIMIT", "HOME")
    values = np.array([[ini.getfloat(f"JOINT_{i}", k) for i in range(4)] for k in keys])
    if not np.array_equal(values[:, 1], values[:, 2]):
        raise ValueError("different tandem ranges")
    return values[:, [0, 1, 3]]


def intervals(names, groups, boxes):
    # Minkowski differences give the translation intervals for a box overlap.
    # Shared motion cancels. Contact alone does not count as positive penetration.
    low, high, _ = simulator()
    pairs = []
    for a, b in combinations(GROUPS, 2):
        ia, ib = np.flatnonzero(groups == a), np.flatnonzero(groups == b)
        fixed = boxes[ia, None]
        moving = boxes[ib]
        lo = fixed[:, :, 0] - moving[:, 1]
        hi = fixed[:, :, 1] - moving[:, 0]
        active = np.array([c in b and c not in a for c in "XYZ"])
        candidates = (
            (lo + 1e-4 < (high - CENTER) * active) & (hi - 1e-4 > (low - CENTER) * active)
        ).all(axis=2)
        for i, j in zip(*np.where(candidates), strict=True):
            lower = np.where(active, np.maximum(low, lo[i, j] + CENTER), low)
            upper = np.where(active, np.minimum(high, hi[i, j] + CENTER), high)
            pairs.append([names[ia[i]], names[ib[j]], a, b, *lower.round(5), *upper.round(5)])
    return pairs


def check(points, pairs, limits):
    """Report candidates along the complete piecewise-linear path using a slab test."""
    p = np.asarray(points, dtype=float)
    low, high, _ = simulator()
    if (
        p.ndim != 2
        or p.shape[1] != 3
        or not 2 <= len(p) <= 2000
        or not np.isfinite(p).all()
        or np.any(p < low)
        or np.any(p > high)
    ):
        raise ValueError("pilot coordinates outside simulator")
    l, h = np.array([r[4:] for r in pairs]).reshape(-1, 2, 3).transpose(1, 0, 2)
    hit = np.zeros(len(pairs), bool)
    for start, end in pairwise(p):
        delta = end - start
        parallel = delta == 0
        ratio = np.where(parallel, 1.0, delta)
        s, t = (l - start) / ratio, (h - start) / ratio
        enter = np.where(parallel, 0, np.minimum(s, t)).max(axis=1)
        leave = np.where(parallel, 1, np.maximum(s, t)).min(axis=1)
        within = (~parallel | ((l <= start) & (h >= start))).all(axis=1)
        hit |= within & (np.maximum(enter, 0) <= np.minimum(leave, 1))
    limits_array = np.array([r[3:] for r in limits])
    margin = np.minimum(p.min(axis=0) - limits_array[:, 0], limits_array[:, 1] - p.max(axis=0))
    indices = np.flatnonzero(hit)
    added = [pairs[i][:2] for i in indices if not all(name.isdecimal() for name in pairs[i][:2])]
    return {
        "machine_release": False,
        "rail_end_margins_mm": dict(zip("XYZ", margin.round(4).tolist(), strict=True)),
        "reference_box_candidates": len(indices) - len(added),
        "added_box_candidates": added,
    }


def scope(pairs, limits):
    low, high, home = simulator("t30.ini")
    if np.any(home < low) or np.any(home > high) or np.any(low >= high):
        raise ValueError("invalid study range")
    candidates = [r for r in pairs if np.all(low <= r[7:]) and np.all(high >= r[4:7])]
    new = [r[:2] for r in candidates if not all(name.isdecimal() for name in r[:2])]
    margins = [min(l - a, b - h) for l, h, (_, _, _, a, b) in zip(low, high, limits, strict=True)]
    return {
        "minimum": low.tolist(),
        "maximum": high.tolist(),
        "home": home.tolist(),
        "candidate_count": len(candidates),
        "added_candidates": new,
        "rail_margins_mm": np.round(margins, 4).tolist(),
        "machine_release": False,
    }


def audit(trace, targets, pairs, limits):
    """Check actual-position samples exported from the isolated POSIX sim, including approach."""
    low, high, home = simulator("t30.ini")
    commands = np.array([[r["x_mm"], *r["target_yz_mm"]] for r in targets])
    if len(commands) != 87:
        raise ValueError("expected 87 reference targets")
    points = [home]
    last_time = -1
    index = 0
    stops = []
    for r in trace:
        t = float(r["elapsed_s"])
        x, y, y2, z = [float(r[k]) for k in ("x", "y1", "y2", "z")]
        pt = np.array([x, y, z])
        if (
            int(r["index"]) != index
            or not np.isfinite([x, y, y2, z, t]).all()
            or t < 0
            or t <= last_time
            or np.any(pt < low)
            or np.any(pt > high)
            or abs(y - y2) > 1e-5
            or r["event"] not in ("POS", "AT")
            or index >= len(commands)
        ):
            raise ValueError("invalid trace sample")
        start = home if index == 0 else commands[index - 1]
        delta = commands[index] - start
        progress = (x - start[0]) / delta[0]
        if (
            not -1e-5 <= progress <= 1.00001
            or x < points[-1][0] - 1e-5
            or np.max(abs(start + delta * progress - pt)) > 1e-5
        ):
            raise ValueError("departed simulated segment")
        if r["event"] == "AT":
            if np.max(abs(pt - commands[index])) > 1e-5:
                raise ValueError("incorrect arrival")
            stops.append(t)
            index += 1
        last_time = t
        points.append(pt)
    if index != len(commands):
        raise ValueError("incomplete trial")
    result = check(points, pairs, limits)
    result.update(
        {
            "arrivals": index,
            "samples": len(trace),
            "travel_s": round(stops[-1] - stops[0], 5),
            "continuous_reference_s": round((commands[-1, 0] - commands[0, 0]) / 3, 5),
        }
    )
    return result


def buffered(rows, targets, pairs, limits):
    """Compare buffered virtual joint samples with linear interpolation at their measured X."""
    v = np.asarray([[float(r[k]) for k in ("elapsed_s", "x", "y1", "y2", "z")] for r in rows])
    goal = np.array([[r["x_mm"], *r["target_yz_mm"]] for r in targets])
    low, high, _ = simulator("t30.ini")
    if len(goal) != 87 or not 2 <= len(v) <= 2000 or not np.isfinite(v).all():
        raise ValueError("invalid buffered pass")
    t, x, y, y2, _z = v.T
    points = v[:, [1, 2, 4]]
    if (
        t[0] < 0
        or np.any(np.diff(t) <= 0)
        or np.any(np.diff(x) <= 0)
        or max(np.diff(x)) > 0.25
        or max(abs(y - y2)) > 1e-5
        or np.any(points < low)
        or np.any(points > high)
        or np.max(abs(points[[0, -1]] - goal[[0, -1]])) > 1e-5
    ):
        raise ValueError("buffered coverage or joint disagreement")
    reference = np.column_stack([np.interp(x, goal[:, 0], goal[:, k]) for k in (1, 2)])
    residual = points[:, 1:] - reference
    peak = np.max(abs(residual), axis=0)
    if np.max(peak) > 0.01:
        raise ValueError("buffered path discrepancy")
    result = check(points, pairs, limits)
    result.update(
        {
            "samples": len(rows),
            "travel_s": round(float(t[-1] - t[0]), 6),
            "peak_yz_mm": peak.round(7).tolist(),
            "max_sample_gap_s": round(float(max(np.diff(t))), 6),
        }
    )
    return result


def build():
    model = layout()
    pairs = intervals(*model)
    limits = rail_limits(*model)
    REPORT.mkdir(exist_ok=True, parents=True)
    write(
        REPORT / "rail-span.csv",
        ["axis", "rail_length_mm", "guide_extent_mm", "lower_mm", "upper_mm"],
        limits,
    )
    write(REPORT / "candidates.csv", ["first", "second", "group_a", "group_b", *BOUNDS], pairs)
    low, high, home = simulator()
    runs = {"home": check([home, home], pairs, limits), "diagonal": check([low, high], pairs, limits)}
    from openweld.tracking.metric import analyze
    from openweld.tracking.passes import passes
    from tools.metric_trials import KINDS, fixture

    study = scope(pairs, limits)
    if study["added_candidates"] or min(study["rail_margins_mm"]) <= 0:
        raise ValueError("study range conflict")
    for kind in KINDS:
        job, _ = fixture(kind, 0, 60)
        record = analyze(job)
        if kind == "groove":
            trace = read(REPORT / "positions.csv")
            runs["linuxcnc"] = audit(trace, record["targets"], pairs, limits)
            runs["buffered"] = buffered(read(REPORT / "buffered.csv"), record["targets"], pairs, limits)
        for stage in ("scan", "follow"):
            runs[f"{kind}-{stage}"] = check(
                [[r[k + "_mm"] for k in "xyz"] for r in job[stage]], pairs, limits
            )
        for k, layer in enumerate(passes(record)):
            runs[f"{kind}-{k}"] = check(layer["xyz_mm"], pairs, limits)
    for key, r in runs.items():
        if key not in ("home", "diagonal") and (
            r["added_box_candidates"] or min(r["rail_end_margins_mm"].values()) < 0
        ):
            raise ValueError(key)
    first_boxes = model[2].copy()
    first_boxes[model[1] == "XYZ", :, 2] += 40
    initial = rail_limits(*model[:2], first_boxes)
    report = {
        "machine_release": False,
        "t30_simulation": study,
        "original_z_upper_mm": initial[2][-1],
        "sim_min": low.tolist(),
        "sim_max": high.tolist(),
        "sim_home": home.tolist(),
        "candidate_count": len(pairs),
        "paths": runs,
    }
    (REPORT / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(limits, len(pairs), runs["home"], runs["groove-0"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--path", type=Path, help="local JSON array of [X,Y,Z] pilot positions")
    args = p.parse_args()
    if args.path:
        model = layout()
        print(
            json.dumps(
                check(json.loads(args.path.read_text()), intervals(*model), rail_limits(*model)),
                indent=2,
            )
        )
    else:
        build()
