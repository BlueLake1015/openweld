"""M92 service path and multipass witness STEP studies. Unconnected simulated geometry."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import cadquery as cq
import numpy as np

from tools.buildup import STUDIES, screen
from tools.clearance_trial import attempt, routes
from tools.m92_motion import CENTER, HIGH, HOME, LOW, ORIGIN, assembly
from tools.pilot_cabinet import write

from .buildup import slab
from .extension import carrier
from .service import services


def world(p):
    x, y, z = ORIGIN + np.asarray(p) - CENTER
    return cq.Vector(float(x), float(z), float(-y))


def line(a, b):
    return cq.Edge.makeLine(world(a), world(b))


def arc(a, b, c):
    return cq.Edge.makeThreePointArc(world(a), world(b), world(c))


def fillets(points, radius):
    """Round each corner with the arc tangent to both adjoining segments."""
    p = np.asarray(points, float)
    if radius <= 0 or not np.isfinite(p).all():
        raise ValueError("invalid path")
    last = p[0]
    for a, b, c in zip(p, p[1:], p[2:]):
        u, v = b - a, c - b
        u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
        cosine = u @ v
        if not abs(cosine) < 0.999999:
            raise ValueError("degenerate corner")
        reach = radius * np.sqrt((1 - cosine) / (1 + cosine))
        first, end = b - reach * u, b + reach * v
        if (first - last) @ u <= 0 or (c - end) @ v <= 0:
            raise ValueError("insufficient bend run")
        normal = (v - u) / np.linalg.norm(v - u)
        center = b + normal * np.hypot(radius, reach)
        yield line(last, first)
        yield arc(first, center - normal * radius, end)
        last = end
    yield line(last, p[-1])


def wires(pose):
    # Straight legs and a semicircle on the same centreline as the C10/C12 reservations.
    x, y, z = pose - CENTER
    for lane, diameter, kind in [(-6, 10, "hose"), (6, 7, "cable")]:
        for axis, length, radius, travel, origin, along, across in [
            ("X", 590, 60, 119.47862 + x, (240, 740 + lane, 866), (1, 0, 0), (0, 0, 1)),
            ("Y", 420, 50, 60 + y, (-165 + lane, 260, 870), (0, 1, 0), (0, 0, 1)),
            ("Z", 370, 42, 60 + z, (400 + x, 340 + y + lane, 905), (0, 0, 1), (-1, 0, 0)),
        ]:
            start = np.array(origin) + CENTER - ORIGIN
            u, v = np.array(along), np.array(across)
            run = (length - np.pi * radius + travel) / 2
            if run - max(0, travel) < 25:
                raise ValueError("folded service loop")
            a = start + run * u
            b = a + 2 * radius * v
            end = start + travel * u + 2 * radius * v
            edges = [line(start, a), arc(a, a + radius * (u + v), b), line(b, end)]
            if abs(sum(e.Length() for e in edges) - length) > 1e-5:
                raise ValueError("loop length")
            if axis == "Z":
                # Both tails move rigidly with the head. Terminate short of the
                # assumed coupler or scanner port, pending actual end fittings.
                px, py, _ = end - (pose - CENTER)
                if kind == "hose":
                    points = [(px, py, 680), (190, py, 600), (190, py, 420), (190, 250, 420)]
                    bend = 36
                else:
                    points = [(px, py, 650), (308, py, 650), (308, 290, 650), (308, 290, 300)]
                    bend = 28
                edges.extend(fillets([end, *(np.array(points) + pose - CENTER)], bend))
            wire = cq.Wire.assembleEdges(edges)
            circle = cq.Wire.makeCircle(diameter / 2, world(start), world(start + u) - world(start))
            solid = cq.Solid.sweep(circle, [], wire)
            if (
                not solid.isValid()
                or len(solid.Solids()) != 1
                or abs(solid.Volume() / (np.pi * (diameter / 2) ** 2) - wire.Length()) > 0.01
            ):
                raise ValueError("service sweep")
            yield (
                axis + "-" + kind,
                solid,
                diameter,
                wire.Length(),
                radius if axis != "Z" else bend,
                edges,
            )


def bounds(obj):
    b = obj.BoundingBox()
    return np.array([[b.xmin, -b.zmax, b.ymin], [b.xmax, -b.zmin, b.ymax]]) + CENTER - ORIGIN


def service_check(pose):
    """Separate the six run solids from each other and all non-reservation boxes."""
    m = assembly()
    model = m.at(pose)
    flex = {**carrier(pose[0]), **services(*pose)}
    for name, (s, _) in flex.items():
        if np.max(abs(bounds(s) - model[m.names.index(name)])) > 0.00002:
            raise ValueError(f"carrier motion mismatch {name}")
    runs = list(wires(pose))
    for i, (tag, s, diameter, length, bend, edges) in enumerate(runs):
        own = {"X": "C10-X-loop", "Y": "Y-loop", "Z": "Z-loop"}[tag[0]]
        for k, edge in enumerate(edges):
            box = bounds(edge) + np.array([[-1], [1]]) * diameter / 2
            # The rigid drop follows XYZ. Enclose all relative motion across
            # the full travel box. The folding loops use their swept parent.
            if k >= 3:
                delta = m.rates - 1
                lo = LOW - pose
                hi = HIGH - pose
                lower = model[:, 0] + np.minimum(delta[:, 0] * lo, delta[:, 0] * hi)
                upper = model[:, 1] + np.maximum(delta[:, 1] * lo, delta[:, 1] * hi)
            else:
                lower, upper = model[:, 0], model[:, 1]
            if k >= 3 and edge.geomType() == "CIRCLE":
                # All tail arcs turn at most 90 degrees. Expand each chord
                # by the maximum arc sagitta to enclose intermediate positions.
                samples = np.array([edge.positionAt(t).toTuple() for t in np.linspace(0, 1, 17)])
                pts = samples[:, [0, 2, 1]] * [1, -1, 1] + CENTER - ORIGIN
                margin = diameter / 2 + edge.radius() * (1 - np.cos(np.pi / 64))
                pieces = [
                    np.sort([a, b], axis=0) + np.array([[-1], [1]]) * margin for a, b in pairwise(pts)
                ]
            else:
                pieces = [box]
            for part in pieces:
                ids = np.flatnonzero(((lower < part[1]) & (upper > part[0])).all(axis=1))
                hits = [m.names[n] for n in ids if m.names[n] != own]
                if hits:
                    raise ValueError((tag, k, hits, part))
        for other_tag, other, *_ in runs:
            if other_tag[0] != tag[0]:
                a, b = bounds(s), bounds(other)
                if ((a[0] <= b[1]) & (a[1] >= b[0])).all():
                    raise ValueError("cross-axis route candidate")
        gap = min(
            s.distance(other)
            for j, (other_tag, other, *_) in enumerate(runs)
            if i != j and other_tag[0] == tag[0]
        )
        if gap <= 0:
            raise ValueError("touching runs")
        yield [tag, diameter, round(length, 5), bend, round(gap, 5), own]


def placed(solids, pose):
    m = assembly()
    flex = {**carrier(pose[0]), **services(*pose)}
    for i, (name, g, s) in enumerate(zip(m.names, m.groups, solids, strict=True)):
        if name.endswith("-loop"):
            continue
        if name in flex:
            s = flex[name][0]
        elif g not in ("fixed", "guard", "fixture", "cabinet"):
            dx, dy, dz = (pose - CENTER) * m.rates[i, 0]
            s = s.translate((dx, dz, -dy))
        yield name, g, s


def deposits(route, leg):
    _, rows = screen(route, STUDIES["high"])
    for section in (1, 2):
        for layer in (1, 2, 3):
            subset = [r for r in rows if r[0] < leg and r[2] == section and r[1] >= layer]
            if subset:
                yield f"deposit-{section}-{layer}", slab(subset, 96 + layer, 97 + layer)


def export(scene, path, expected):
    with TemporaryDirectory() as d:
        target = Path(d) / path.with_suffix("").name
        scene.export(str(target))
        count = len(cq.importers.importStep(str(target)).val().Solids())
        if count != expected:
            raise ValueError(f"STEP count {count}, expected {expected}")
        with ZipFile(path, "x", ZIP_DEFLATED) as z:
            z.write(target, target.name)
    print(path, expected, flush=True)


def build(solids, out, full):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    route = dict(routes())["online"]
    study = attempt(route, "high")
    leg = study["original"]["leg"]
    for label, path in [("before", route), ("after", study["route"])]:
        pose = np.array(path[leg][3:])
        material = dict(deposits(path, leg))
        parts = list(placed(solids, pose))
        nozzle = next(s for name, _, s in parts if name == "T1-nozzle-space")
        distance = min(nozzle.distance(s) for s in material.values())
        volume = sum(nozzle.intersect(s).Volume() for s in material.values())
        if (label == "before" and volume <= 0) or (
            label == "after" and (volume > 1e-6 or abs(distance - 0.7) > 1e-5)
        ):
            raise ValueError("unexpected CAD witness")
        records.append([label, leg, *pose.round(7), round(volume, 6), round(distance, 6)])
        scene = cq.Assembly(name="M92-" + label)
        n = 0
        for name, g, s in parts:
            if g in ("head", "fixture", "service", "carrier"):
                color = {"head": "slategray", "fixture": "steelblue"}.get(g, "gray")
                if name.startswith("S1-MB25"):
                    color = "teal"
                if name == "T1-nozzle-space":
                    color = "peru"
                scene.add(s, name=name.replace("/", "_"), color=cq.Color(color))
                n += len(s.Solids())
        for name, s in material.items():
            scene.add(s, name=name, color=cq.Color("gold"))
            n += 1
        for name, s, *_ in wires(pose):
            scene.add(s, name=name, color=cq.Color("darkorange" if name.endswith("hose") else "green"))
            n += 1
        export(scene, out / f"M92-{label}.step.zip", n)
        if full and label == "after":
            for group in ("fixed", "Y", "XY", "XYZ", "guard", "cabinet"):
                shapes = [s for _, g, s in parts if g == group]
                scene.add(cq.Compound.makeCompound(shapes), name=group, color=cq.Color("lightgray"))
                n += len(shapes)
            export(scene, out / "M92-clearance-cell.step.zip", n)
    write(
        out / "witness.csv",
        ["case", "leg", "x", "y", "z", "nozzle_overlap_mm3", "nozzle_distance_mm"],
        records,
    )
    write(
        out / "services.csv",
        ["position", "run", "OD_mm", "length_mm", "min_radius_mm", "same_loop_gap_mm", "reservation"],
        (
            [tag, *row]
            for tag, xyz in (
                ("low", LOW),
                ("center", CENTER),
                ("high", HIGH),
                ("home", HOME),
                ("witness", pose),
            )
            for row in service_check(xyz)
        ),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--full", action="store_true")
    args = p.parse_args()
    with TemporaryDirectory() as d, ZipFile(args.archive) as z:
        path = Path(d) / "input.step"
        path.write_bytes(z.read("OpenWeld-M92-cell.step"))
        solids = cq.importers.importStep(str(path)).val().Solids()
        model = assembly()
        if len(solids) != 1444 or any(
            np.max(abs(bounds(s) - model.boxes[i])) > 0.00002 for i, s in enumerate(solids)
        ):
            raise ValueError("M92 ledger mismatch")
        build(solids, args.out, args.full)
