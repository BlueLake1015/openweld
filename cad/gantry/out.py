"""Write the files a workshop and a buyer need."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

import cadquery as cq
import numpy as np

from . import assembly, base, drawing, loads
from .part import bounds

OUT = Path(__file__).parent / "out"


def table(path, header, rows):
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def save_step(shape, path):
    shape.exportStep(str(path))
    text = re.sub(r"FILE_NAME\((.*?)\);", f"FILE_NAME('{path.stem}','',('OpenWeld'),(''),'','','');", path.read_text(), count=1, flags=re.S)
    path.write_text("\n".join(line.rstrip() for line in text.splitlines()) + "\n")


def outline(part):
    """Flat outline with the smallest hole sizes, turned onto the XY plane."""
    b = np.array(bounds(part.solid)).reshape(2, 3)
    axis = int(np.argmin(b[1] - b[0]))
    faces = [f for f in part.solid.Faces() if f.geomType() == "PLANE" and abs(f.normalAt().toTuple()[axis]) > 0.999]
    top = max(faces, key=lambda f: f.Area())
    face = cq.Workplane(obj=top)
    if axis == 1:
        face = face.rotate((0, 0, 0), (1, 0, 0), -90)
    elif axis == 0:
        face = face.rotate((0, 0, 0), (0, 1, 0), 90)
    return face.wires()


def original_rows():
    """What to buy or build of the original Arc One machine.

    Extrusions, rails and screws get their length from the model: some product names
    there give a wrong one, e.g. "1600" for a 1750 mm upright.
    """
    names, seen, out = base.inventory(), set(), Counter()
    for i, (shape, _) in base.solids().items():
        name, one = names[i]["product"], names[i]["occurrence"]
        if (name, one) in seen:
            continue
        seen.add((name, one))
        length = ""
        if any(k in name for k in ("V-Slot", "Linear Rail - MGN", "Leadscrew - ")):
            b = bounds(shape)
            length = round(max(b[k + 3] - b[k] for k in range(3)))
        out[name, length] += 1
    return [(name, length, n) for (name, length), n in sorted(out.items(), key=str)]


def write(out: Path = OUT, drawings=True):
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in assembly.parts():
        save_step(p.solid, out / f"{p.ref}.step")
        if p.flat:
            cq.exporters.export(outline(p), str(out / f"{p.ref}.dxf"))
        b = bounds(p.solid)
        size = " x ".join(f"{v:.4g}" for v in sorted((b[k + 3] - b[k] for k in range(3)), reverse=True))
        rows.append([p.ref, p.name, p.qty, p.material, p.process, size, round(p.mass_kg, 3), p.finish])
    table(out / "parts.csv", ["part", "name", "qty", "material", "make by", "size mm", "kg each", "finish"], rows)
    table(out / "original.csv", ["name in the original Arc One model", "true length mm", "qty"], original_rows())
    if drawings:
        drawing.write(assembly.parts(), out / "drawings.pdf")


def write_loads(out: Path = OUT):
    def tidy(v):
        if isinstance(v, dict):
            return {k: tidy(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [tidy(x) for x in v]
        return float(f"{v:.4g}") if isinstance(v, (float, np.floating)) else v

    out.mkdir(parents=True, exist_ok=True)
    (out / "loads.json").write_text(json.dumps(tidy(loads.summary()), indent=2) + "\n")


def write_assembly(path: Path):
    """The whole machine in one STEP file. Large, so it is not kept in Git."""
    from .view import pose

    a = cq.Assembly(name="OpenWeld gantry")
    for it in assembly.posed(assembly.new_items() + assembly.original_items(), pose()):
        a.add(it.shape, name=it.ref.replace("/", " "), color=cq.Color(it.color))
    path.parent.mkdir(parents=True, exist_ok=True)
    a.export(str(path))
