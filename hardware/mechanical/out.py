"""Write the files a workshop and a buyer need."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

import cadquery as cq
import numpy as np

from . import assembly, base, chains, drawing, fume, loads, routing
from .part import bounds
from .sheet import write_dxf

OUT = Path(__file__).parent / "out"


def table(path, header, rows):
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def save_step(shape, path):
    shape.exportStep(str(path))
    text = re.sub(r"FILE_NAME\((.*?)\);", f"FILE_NAME('{path.stem}','',('OpenWeld'),(''),'','','');", path.read_text(), count=1, flags=re.S)
    text = re.sub(r"Open CASCADE STEP translator [\d.]+ \d+", path.stem, text)  # a counter that changes on every run
    path.write_text("\n".join(line.rstrip() for line in text.splitlines()) + "\n")


def save_dxf(path, write):
    """Keep the old file if only its dates and internal numbers would change."""

    def content(p):
        dates = r"^(\{[0-9A-F-]{36}\}|2\d{6}\.\d+|.* @ \d{4}-\d\d-\d\dT.*)$"
        return sorted(line for line in p.read_text().splitlines() if not re.match(dates, line))

    with tempfile.TemporaryDirectory() as d:
        new = Path(d) / path.name
        write(new)
        if not path.exists() or content(new) != content(path):
            path.write_text(new.read_text())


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
            save_dxf(out / f"{p.ref}.dxf", lambda f, p=p: cq.exporters.export(outline(p), str(f)))
        if p.sheet:
            save_dxf(out / f"{p.ref}_flat.dxf", lambda f, p=p: write_dxf(p.sheet, f))
        b = bounds(p.solid)
        size = " x ".join(f"{v:.4g}" for v in sorted((b[k + 3] - b[k] for k in range(3)), reverse=True))
        rows.append([p.ref, p.name, p.qty, p.material, p.process, size, round(p.mass_kg, 3), p.finish])
    table(out / "parts.csv", ["part", "name", "qty", "material", "make by", "size mm", "kg each", "finish"], rows)
    write_cables(out)
    table(out / "original.csv", ["name in the original Arc One model", "true length mm", "qty"], original_rows())
    if drawings:
        drawing.write(assembly.parts(), out / "drawings.pdf")


def cable_rows():
    rows = []
    for ref, c in routing.CABLES.items():
        rows.append([ref, c.name, c.start, c.end, c.kind, c.od, routing.order_length(c), round(routing.cable_length(c) / 1000, 2),
                     "yes" if any(w.startswith("chain ") for w in c.way) else "no", "; ".join(c.way)])
    return rows


def write_cables(out: Path = OUT):
    table(out / "cables.csv", ["id", "name", "from", "to", "type", "outside mm", "order m", "calculated m", "flexing", "way"], cable_rows())
    rows = []
    for name, r in routing.ROUTES.items():
        points = "  ".join("|".join(f"{v:.0f}" for v in p) for p in r.points)
        rows.append([name, {"fixed": "frame", "Y": "bridge", "XY": "carriage", "XYZ": "Z column"}[r.group], " ".join(r.cables), round(routing.bundle(r), 1),
                     round(routing.needed_radius(r)), round(routing.path_length(r)), r.fixings, points])
    head = ["route", "carried by", "cables", "bundle mm", "smallest bend radius mm", "length mm", "fixings", "corner points x|y|z mm with the wire tip at machine zero"]
    table(out / "routes.csv", head, rows)
    rows = []
    for row in chains.fill_report(routing.CABLES):
        for layer, place in zip(row["layers"], ("outside of the bend", "inside of the bend"), strict=True):
            rows.append([row["chain"], row["links"], round(row["length_mm"]), place, " ".join(layer["cables"]), round(layer["width_used_mm"], 1), row["inside_mm"][0]])
    table(out / "chains.csv", ["chain", "links", "length mm", "layer", "cables in order", "width used mm", "width inside mm"], rows)


def tidy(v):
    if isinstance(v, dict):
        return {k: tidy(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [tidy(x) for x in v]
    return float(f"{v:.4g}") if isinstance(v, (float, np.floating)) else v


def write_loads(out: Path = OUT):
    out.mkdir(parents=True, exist_ok=True)
    for name, values in (("loads", loads.summary()), ("fume", fume.summary())):
        (out / f"{name}.json").write_text(json.dumps(tidy(values), indent=2) + "\n")


def write_assembly(path: Path):
    """The whole machine in one STEP file. Large, so it is not kept in Git."""
    from .view import cables, pose

    a = cq.Assembly(name="OpenWeld gantry")
    for it in assembly.posed(assembly.new_items() + assembly.original_items(), pose()) + cables(pose()):
        a.add(it.shape, name=it.ref.replace("/", " "), color=cq.Color(it.color))
    path.parent.mkdir(parents=True, exist_ok=True)
    a.export(str(path))
