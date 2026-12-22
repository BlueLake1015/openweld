"""Static fixture replacement and optical encoder interface study. Dimensions in mm."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import cadquery as cq

from .cell import bounds, box, head, overlap, pair_check
from .mount import ARC, ORIGIN

OUT = Path(__file__).parent / "station"
BED = (359.47862202, 183.2, -416.221703235)
# The top of the original substrate is 19.05 above the table, excluding the bead.
DECK = ORIGIN[1] - BED[1] - 3 - 1
POST = DECK - 19.05 - 16
BOLTS = [(x, y) for x in (-73, 73) for y in (-48, 48)]


def drill(part, xy, r, z, length):
    for x, y in xy:
        part = part.cut(cq.Solid.makeCylinder(r, length, (x, y, z)))
    return part.clean()


def fixture():
    # Local XY plan, +Z up. Nominal tapped holes use tap drill diameters.
    pieces = {}
    pieces["F10-base"] = (
        drill(box(-127, -76.2, 0, 254, 152.4, 19.05), BOLTS, 3.4, 0, 19.05),
        "slategray",
    )
    for x in (-73, 73):
        post = box(x - 14, -65, 19.05, 28, 130, POST)
        pieces[f"F11-post-{x}"] = (drill(post, [(x, -48), (x, 48)], 4.5, 19.05, POST), "steelblue")
    deck = box(-90, -70, DECK - 16, 180, 140, 16)
    deck = deck.cut(box(-56, -3, DECK - 4, 112, 6, 4))
    deck = drill(drill(deck, BOLTS, 4.5, DECK - 16, 16), BOLTS, 7.5, DECK - 9, 9)
    deck = drill(deck, [(x, y) for x in (-36, 36) for y in (-56, 56)], 2.5, DECK - 16, 16)
    pins = [(-52, -20), (-52, 20)]
    deck = drill(deck, pins, 2, DECK - 10, 10)
    pieces["F12-deck"] = (deck, "lightsteelblue")
    for i, (x, y) in enumerate(pins):
        pieces[f"F14-locator-{i}"] = (cq.Solid.makeCylinder(2, 12, (x, y, DECK - 10)), "orange")
    # Heel contacts deck, toe bears on top of coupon. One part rotated 180 degrees.
    bar = box(-55, 35, DECK + 1, 110, 33, 10).fuse(box(-55, 63, DECK, 110, 5, 1)).clean()
    bar = drill(bar, [(-36, 56), (36, 56)], 3.3, DECK + 1, 10)
    for i, y in enumerate((0, -50)):
        pieces[f"F13-bar-{i}"] = (bar.rotate((0, 0, 0), (0, 0, 1), 180 * i), "teal")
        pieces[f"coupon-{i}"] = (box(-50, y, DECK, 100, 50, 1), ("gold", "wheat")[i])
    return pieces


def encoder():
    # Coordinates from the RTLC40 installation drawing. Scale runs along X.
    # Side face at Y=6.75. Bore centres 4.8 above substrate, 23 apart.
    parts = {}
    body = box(-17.5, -6.75, 2.3, 35, 13.5, 10)
    flange = box(-25, 6.75, 1.5, 50, 4, 36)
    for x in (-11.5, 11.5):
        body = body.cut(cq.Solid.makeCylinder(1.25, 13.5, (x, -6.75, 4.8), (0, 1, 0)))
        slot = cq.Workplane("XZ", origin=(x, 10.75, 4.8)).slot2D(4.4, 2.9, 90).extrude(4).val()
        flange = flange.cut(slot)
    for x in (-16, 16):
        slot = cq.Workplane("XZ", origin=(x, 10.75, 28)).slot2D(9, 5.5, 0).extrude(4).val()
        flange = flange.cut(slot)
    parts["E10-adjuster"] = (flange, "steelblue")
    parts["QUANTiC-envelope"] = (body, "orange")
    parts["cable-exit"] = (cq.Solid.makeCylinder(2.175, 12, (-17.5, -4, 8), (-1, 0, 0)), "gray")
    parts["FASTRACK-envelope"] = (box(-78, -9, 0, 156, 18, 0.4), "gray")
    # Combined envelope only. Do not treat this as the tape cross-section.
    parts["substrate"] = (box(-100, -15, -6, 200, 30, 6), "slategray")
    return parts


def save_step(shape, path):
    if isinstance(shape, cq.Assembly):
        shape.export(str(path))
    else:
        shape.exportStep(str(path))
    # Keep exported multiline entity records clean in text diffs.
    path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")


def export(parts, name):
    hits = pair_check(parts)
    if hits:
        raise ValueError(hits)
    a = cq.Assembly(name=name)
    for ref, (s, col) in parts.items():
        a.add(s, name=ref, color=cq.Color(col))
    path = OUT / (name + ".step")
    save_step(a, path)
    restored = cq.importers.importStep(str(path)).val()
    if not restored.isValid() or len(restored.Solids()) != len(parts):
        raise ValueError("assembly roundtrip")
    return restored


def world(part):
    return part.rotate((0, 0, 0), (1, 0, 0), -90).translate(BED)


def combined(source, fx, destination, hood=None):
    """Emit the complete static cell variant without duplicating vendor STEP in git."""
    folder = OUT.parent / "cell"
    additions = cq.importers.importStep(str(folder / "additions.step")).val().Solids()
    with (folder / "placement.csv").open() as stream:
        names = [row["item"] for row in csv.DictReader(stream)]
    assembly = cq.Assembly(name="OW-F10-cell")
    assembly.add(
        cq.Compound.makeCompound(source[:1071] + source[1072:]),
        name="Arc-One-minus-substrate",
        color=cq.Color("lightgray"),
    )
    for name, obj in zip(names, additions, strict=True):
        if name in ("OW-G01", "FX-riser"):
            continue
        if overlap(bounds(fx), bounds(obj)) and fx.intersect(obj).Volume() > 0.0001:
            raise ValueError(name)
        assembly.add(obj, name=name, color=cq.Color("steelblue"))
    if hood is not None:
        for obj in [*source, *additions, fx]:
            if overlap(bounds(obj), bounds(hood)) and hood.intersect(obj).Volume() > 0.0001:
                raise ValueError("S07 interference")
        assembly.add(hood, name="S07-hood", color=cq.Color("teal"))
    for name, (obj, col) in fixture().items():
        assembly.add(world(obj), name=name, color=cq.Color(col))
    with tempfile.TemporaryDirectory() as td:
        step = Path(td) / ("OpenWeld-S07-cell.step" if hood is not None else "OpenWeld-F10-cell.step")
        assembly.export(str(step))
        n = len(cq.importers.importStep(str(step)).val().Solids())
        if n != 1300 + int(hood is not None):
            raise ValueError(n)
        with ZipFile(destination, "x", ZIP_DEFLATED) as z:
            z.write(step, step.name)
        return n


def build(destination=None):
    OUT.mkdir(exist_ok=True)
    fx = fixture()
    enc = encoder()
    f = export(fx, "OW-F10")
    export(enc, "OW-E10")
    with (OUT / "blanks.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["item", "qty", "x_mm", "y_mm", "z_mm", "volume_each_mm3"])
        for prefix in ("F10", "F11", "F12", "F13", "F14", "coupon", "E10"):
            matches = [p for n, (p, _) in {**fx, **enc}.items() if n.startswith(prefix)]
            s = matches[0]
            bb = s.BoundingBox()
            writer.writerow(
                [prefix, len(matches), *[round(v, 5) for v in (bb.xlen, bb.ylen, bb.zlen, s.Volume())]]
            )
            if prefix == "E10":
                s = s.rotate((0, 0, 0), (1, 0, 0), 90)
            s = s.translate(tuple(-v for v in bounds(s)[:3]))
            save_step(s, OUT / (prefix + ".step"))
            if prefix not in ("coupon", "F14"):
                cq.exporters.export(
                    cq.Workplane(obj=s).faces(">Z").wires(), str(OUT / (prefix + ".dxf"))
                )
    with tempfile.TemporaryDirectory() as td, ZipFile(ARC) as z:
        path = Path(td) / "arc.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        source = cq.importers.importStep(str(path)).val().Solids()
    if len(source) != 1257:
        raise ValueError("source changed")
    old = bounds(source[1071])
    if max(abs(x - y) for x, y in zip((old[0] + 127, old[1], old[2] + 76.2), BED, strict=True)) > 0.001:
        raise ValueError("substrate changed")
    placed = world(f)
    save_step(placed, OUT / "F10-in-Arc-One.step")
    static = [
        i
        for i, s in enumerate(source)
        if i != 1071 and overlap(bounds(placed), bounds(s)) and placed.intersect(s).Volume() > 0.0001
    ]
    # Conservative boxes throughout 94 mm plus lead, +/-5 lateral and +/-2 vertical.
    # Scope is only the proposed fixture against the translated head.
    passes = {}
    for lead in (30, 60):
        moving = {n: p for n, (p, _) in head(lead).items()}
        moving.update(
            {str(i): source[i].translate(tuple(-v for v in ORIGIN)) for i in range(1238, 1255)}
        )
        hits = []
        for n, s in moving.items():
            b = bounds(s.translate((BED[0] - 47 - lead, ORIGIN[1], BED[2])))
            sweep = (b[0], b[1] - 2, b[2] - 5, b[3] + 94 + lead, b[4] + 2, b[5] + 5)
            for ref, (body, _) in fx.items():
                if overlap(sweep, bounds(world(body))):
                    hits.append([n, ref])
        passes[lead] = hits
    report = {
        "review_only": True,
        "removed_solid": 1071,
        "world_origin_mm": BED,
        "post_mm": POST,
        "nominal_surface_gap_mm": 3,
        "vertical_study_mm": 2,
        "lateral_study_mm": 5,
        "source_interferences": static,
        "swept_box_candidates": passes,
        "fixture_solids": len(fx),
        "encoder_study_solids": len(enc),
    }
    if destination and not static and not any(passes.values()):
        print("Combined solids", combined(source, placed, destination))
    (OUT / "fit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)
    if static or any(passes.values()):
        raise ValueError("clearance review required")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--combined", type=Path, help="new output STEP zip")
    build(parser.parse_args().combined)
