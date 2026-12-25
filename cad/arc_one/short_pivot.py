"""R150 local concept, nominal dimensions only. No actuation, retention or manufacturing release."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import combinations, pairwise
from pathlib import Path

import cadquery as cq
import numpy as np

from tools.rotary_limits import HIGH, LOW, export, samples

from .conversion import FEET, LINKS, SHELF, box, conversion, drill
from .station import save_step

CENTER = (0, 150, 0)
OUT = Path(__file__).parent / "r150"


def ring(outer, inner, axes):
    def shell(r):
        return cq.Solid.makeCylinder(r, 14, (0, 143, 0), (0, 1, 0))

    part = shell(outer).cut(shell(inner))
    for j in axes:
        axis = np.eye(3)[j]
        part = part.cut(cq.Solid.makeCylinder(1.65, 100, tuple(CENTER - 50 * axis), tuple(axis)))
    return part


def neutral():
    fixed, rocker, tool = {}, {}, {}
    for name, (solid, _) in conversion().items():
        if name.startswith("T31-"):
            continue
        if name.startswith(("T1-", "CB1-")):
            tool[name] = solid
            continue
        if name.startswith(("T30-", "T34-")):
            solid = drill(solid, FEET, 2.9, -121, 32)
        if name.startswith(("T30-", "T32-", "T33-")):
            solid = drill(solid, LINKS, 3.5, -101, 128)
        if name.startswith("T30-"):
            solid = drill(solid, SHELF, 3.4, -101, 12)
        fixed[name.replace("T3", "R3")] = solid
    plate = drill(box(-68, 350, -90, 136, 92, 12), SHELF, 3.4, -91, 14)
    # The central rib clears the two seat columns. The underside of the
    # outer ring is joined to the rib along negative CAD Z.
    rib = box(-12, 143, -90, 24, 222, 12).fuse(box(-8, 143, -84, 16, 14, 49))
    fixed["R150-carrier"] = plate.fuse(rib).fuse(ring(38, 34, [0])).clean()
    rocker["roll"] = ring(32, 28, [0, 2])
    tool["pitch"] = ring(26, 22.5, [2])
    for axis, r0, group in [(0, 28.5, fixed), (2, 23, rocker)]:
        for sign in (-1, 1):
            v = sign * np.eye(3)[axis]
            group[f"pin{axis}_{sign}"] = cq.Solid.makeCylinder(1.5, 8, tuple(CENTER + r0 * v), tuple(v))
    for obj in [*fixed.values(), *rocker.values(), *tool.values()]:
        if not obj.isValid() or len(obj.Solids()) != 1:
            raise ValueError("invalid part")
    return fixed, rocker, tool


def orient(groups, angles):
    roll, pitch = angles
    result = {}
    for i, group in enumerate(groups):
        for key, obj in group.items():
            if i == 2:
                obj = obj.rotate(CENTER, (0, 150, -1), pitch)
            result[key] = obj.rotate(CENTER, (1, 150, 0), roll) if i else obj
    return result


def check(parts, pairs):
    for a, b in pairs:
        left, right = parts[a], parts[b]
        distance = left.distance(right)
        if distance < 1e-6:
            common = left.intersect(right)
            if not common.isValid() or sum(abs(s.Volume()) for s in common.Solids()) > 1e-6:
                raise ValueError(f"interference {a} {b}")
        yield distance, a, b


def save(parts, path):
    model = cq.Assembly(name="R150")
    for name, item in parts.items():
        color = (
            "orange"
            if name.startswith(("pin", "CB1"))
            else "steelblue"
            if name.startswith("R")
            else "lightgray"
        )
        model.add(item, name=name, color=cq.Color(color))
    save_step(model, path)
    shape = cq.importers.importStep(str(path)).val()
    if not shape.isValid() or len(shape.Solids()) != len(parts):
        raise ValueError("round trip")


def pose(record, groups, relative, worst, out):
    section, station, _, xyz, angles, delta = record
    parts = orient(groups, angles)
    # Reconstruct the physical tip centre using the CAD rotation convention.
    point = parts["T1-nozzle-space"].Faces()
    tip = min((f for f in point if f.geomType() == "PLANE"), key=lambda f: f.Center().y).Center()
    correction = np.array(tip.toTuple())[[0, 2, 1]] * [-1, 1, -1]
    if max(abs(correction - 150 * delta)) > 1e-6:
        raise ValueError("tip frame")
    path = xyz + correction
    margin = np.minimum(HIGH - path, path - LOW)
    # Use a conservative lower bound for distant pairs and evaluate all
    # candidates inside 0.5 mm with the CAD kernel.
    bounds = {k: v.BoundingBox() for k, v in parts.items()}
    lower = {
        (a, b): max(
            getattr(bounds[x], axis + "min") - getattr(bounds[y], axis + "max")
            for x, y in [(a, b), (b, a)]
            for axis in "xyz"
        )
        for a, b in relative
    }
    near = [pair for pair, gap in lower.items() if gap <= 0.5]
    if not near:
        near = relative
    for d, a, b in check(parts, near):
        lower[a, b] = d
    if min(lower.values()) > 0.5:
        for d, a, b in check(parts, relative):
            lower[a, b] = d
    d, a, b = min((v, *pair) for pair, v in lower.items())
    if station == worst[1]:
        save(parts, out / "limiting.step")
    return lower, [
        section,
        station,
        *np.round(angles, 6),
        *np.round(path, 6),
        *np.round(margin, 6),
        len(relative),
        a,
        b,
        round(d, 6),
        "HOLD",
    ]


def segments(records, distances, groups):
    # For each point use the nearer endpoint in interpolation time. Work in
    # the less mobile member's frame to cancel common translations and roll.
    # Group insertion order always puts this member first in relative pairs.
    classes = {name: i for i, g in enumerate(groups) for name in g}
    radii = {}
    for member in [*groups[1], *groups[2]]:
        box = groups[classes[member]][member].BoundingBox()
        radii[member] = np.linalg.norm(
            [
                max(abs(getattr(box, k + end) - v) for end in ("min", "max"))
                for k, v in zip("xyz", CENTER, strict=True)
            ]
        )
    for (left, right), (start, end) in zip(pairwise(records), pairwise(distances), strict=True):
        if left[0] != right[0]:
            continue
        change = np.radians(abs(right[4] - left[4])) / 2
        bounds = []
        for (a, b), gap in start.items():
            low, high = classes[a], classes[b]
            if not low < high:
                raise ValueError("relative order")
            motion = radii[b] * sum(change[low:high])
            bounds.append((min(gap, end[a, b]) - motion, a, b))
        spare, a, b = min(bounds)
        yield [left[0], left[1], right[1], a, b, round(spare, 6), "HOLD"]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    groups = neutral()
    base = orient(groups, (0, 0))
    pairs = list(combinations(base, 2))
    fixed = [p for p in pairs if any(set(p) <= g.keys() for g in groups)]
    relative = [p for p in pairs if p not in fixed]
    contacts = list(check(base, fixed))
    export(
        out,
        "rigid",
        "first second gap_mm release",
        ([a, b, round(d, 6), "HOLD"] for d, a, b in contacts),
    )
    save(base, out / "neutral.step")
    records = list(samples())
    worst = min(
        records, key=lambda r: min(HIGH[1] - r[3][1] - 150 * r[5][1], r[3][1] + 150 * r[5][1] - LOW[1])
    )
    distances, rows = zip(
        *(pose(record, groups, relative, worst, out) for record in records), strict=True
    )
    export(
        out,
        "segments",
        "section start stop first second minimum_bound_mm release",
        segments(records, distances, groups),
    )
    export(
        out,
        "travel",
        "section station roll_deg pitch_deg x y z spare_x spare_y spare_z pairs first second gap_mm release",
        rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
