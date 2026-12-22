"""Check replacement NEMA23 envelopes and source drive stacks against Arc One."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import cadquery as cq

from .cell import bounds, overlap
from .mount import ARC
from .station import save_step

OUT = Path(__file__).parent / "drivetrain"
# source motor, coupler, screw, fasteners, direction from face to screw
AXES = {
    "X": (529, 531, 523, (582, 583, 584), (1, 0, 0)),
    "Y1": (44, 45, 46, (357, 359, 360), (0, 0, 1)),
    "Y2": (55, 54, 53, (363, 365, 367), (0, 0, 1)),
    "Z": (824, 825, 826, (839, 847, 848), (0, -1, 0)),
}
SHIM = 2.5


def envelope(length):
    body = cq.Workplane("XY").rect(57.3, 57.3).extrude(-56)
    body = body.cut(
        cq.Workplane("XY")
        .pushPoints([(x, y) for x in (-23.57, 23.57) for y in (-23.57, 23.57)])
        .circle(2.6)
        .extrude(-56)
    )
    # No assumed chamfers, corner relief or shaft flat. Conservative cylinder.
    return (
        body.union(cq.Workplane("XY").circle(19.05).extrude(1.6))
        .union(cq.Workplane("XY").circle(3.175).extrude(length))
        .val()
        .rotate((0, 0, 0), (0, 0, 1), 45)
    )


def place(shape, direction, origin):
    if direction[0]:
        shape = shape.rotate((0, 0, 0), (0, 1, 0), 90)
    elif direction[1]:
        shape = shape.rotate((0, 0, 0), (1, 0, 0), 90)
    return shape.translate(origin)


def build():
    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "arc.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        solids = cq.importers.importStep(str(path)).val().Solids()
    if len(solids) != 1257:
        raise ValueError("unexpected source")
    boxes = [bounds(s) for s in solids]
    ring = cq.Workplane("XY").circle(5).circle(2.8).extrude(SHIM)
    save_step(ring.val(), OUT / "M01.step")
    cq.exporters.export(ring.faces(">Z").wires(), str(OUT / "M01.dxf"))
    save_step(envelope(21), OUT / "motor-envelope.step")
    results = {}
    for axis, (idx, coupler, screw, fasteners, vec) in AXES.items():
        direction = cq.Vector(*vec)
        face = next(
            f
            for f in solids[idx].Faces()
            if f.geomType() == "PLANE" and 1940 < f.Area() < 1942 and f.normalAt().dot(direction) > 0.999
        )
        origin = face.Center()

        def span(j, origin=origin, direction=direction):
            b = boxes[j]
            return sorted((cq.Vector(*b[k : k + 3]) - origin).dot(direction) for k in (0, 3))

        shoulder = span(screw)[0]
        entry = span(coupler)[0]
        if abs(shoulder - 20.6) > 0.005 or abs(entry - 8.1) > 0.005:
            raise ValueError((axis, shoulder, entry))
        mount = origin - direction * SHIM
        assembly = cq.Assembly(name=axis + "-review")
        assembly.add(place(envelope(21), vec, mount), name="motor", color=cq.Color("slategray"))
        for j in (screw, coupler):
            assembly.add(solids[j], name=f"reference-{j}", color=cq.Color("steelblue"))
        proposed = {"motor": place(envelope(22), vec, mount)}
        for j in fasteners:
            b = boxes[j]
            center = (cq.Vector(*b[:3]) + cq.Vector(*b[3:])) * 0.5
            v = center - origin
            radial = v - direction * v.dot(direction)
            if abs(radial.Length - 47.14 / 2**0.5) > 0.02:
                raise ValueError((axis, j, radial.Length))
            name = f"M01-{j}"
            proposed[name] = place(ring.val(), vec, mount + radial)
            assembly.add(proposed[name], name=name, color=cq.Color("gold"))
        hits = []
        for name, obj in proposed.items():
            bb = bounds(obj)
            for i, b in enumerate(boxes):
                if i == idx or i in fasteners or not overlap(bb, b):
                    continue
                volume = obj.intersect(solids[i]).Volume()
                if volume > 0.0001:
                    hits.append([name, i, round(volume, 4)])
        save_step(assembly, OUT / (axis + ".step"))
        if len(cq.importers.importStep(str(OUT / (axis + ".step"))).val().Solids()) != 6:
            raise ValueError(axis)
        results[axis] = {
            "origin_mm": [round(v, 5) for v in origin.toTuple()],
            "source_motor": idx,
            "fasteners_to_reselect": list(fasteners),
            "unshimmed_min_gap_mm": round(shoulder - 22, 3),
            "shimmed_min_gap_mm": round(shoulder + SHIM - 22, 3),
            "min_insertion_mm": round(20 - SHIM - entry, 3),
            "max_insertion_mm": round(22 - SHIM - entry, 3),
            "envelope_intersections_mm3": hits,
        }
    result = {
        "engineering_only": True,
        "model": "23HS22-2804S dimensional study",
        "shim_mm": SHIM,
        "candidate_shaft_from_face_mm": [20, 22],
        "axes": results,
    }
    (OUT / "fit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    build()
