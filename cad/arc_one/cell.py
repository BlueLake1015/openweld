"""Generate the combined Arc One layout with removable shield and cabinet space reservations."""

# SPDX-License-Identifier: Apache-2.0
import csv
import json
import tempfile
import zipfile
from pathlib import Path

import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

from .mount import ARC, CARRIAGE, ORIGIN, plate, sensor_bores

OUT = Path(__file__).parent / "cell"
STEEL = "slategray"
BLUE = "steelblue"


def box(x, y, z, w, h, d):
    return cq.Solid.makeBox(w, h, d, (x, y, z))


def bounds(obj):
    b = Bnd_Box()
    BRepBndLib.Add_s(obj.wrapped, b, False)
    return b.Get()


def overlap(a, b):
    return all(a[i + 3] > b[i] + 0.0001 and b[i + 3] > a[i] + 0.0001 for i in range(3))


def head(lead):
    parts = {}
    screws = [(46, 85), (105, 85)]
    blank = plate()
    for x, y in screws:
        blank = blank.cut(cq.Solid.makeCylinder(1.7, 6, (x, y, 0)))
    parts["S01B-plate"] = (blank.translate((0, 0, 20)), BLUE)
    for i, (x, y) in enumerate(CARRIAGE):
        ring = cq.Workplane("XY").circle(7).circle(3.3).extrude(32.7).val()
        parts[f"S02-spacer-{i}"] = (ring.translate((x, y, -12.7)), STEEL)
    body = box(lead - 12.5, 73, -20, 112, 108, 40)
    for x, y in sensor_bores(lead):
        body = body.cut(cq.Solid.makeCylinder(2.75, 40, (x, y, -20), (0, 0, 1)))
    parts["S1-clearance"] = (body, "orange")
    # Two positions share the bracket. Window extends beyond the lens block.
    left = lead - 14
    frame = box(left, 60, -24, 119, 8, 50).cut(box(left + 5, 59, -18, 109, 11, 36))
    frame = frame.cut(box(left + 2, 65, -21, 115, 4, 42))
    for x, y in screws:
        ear = box(x - 5, 60, 26, 10, 33, 4).cut(cq.Solid.makeCylinder(1.7, 4, (x, y, 26), (0, 0, 1)))
        frame = frame.fuse(ear)
    parts["S03-window-frame"] = (frame.clean(), BLUE)
    parts["S04-sacrificial-pane"] = (box(left + 2.5, 65, -20.5, 114, 2, 41), "lightblue")
    # Removable keeper with four clearance holes. Fastener seats are provisional.
    keeper = box(left, 68, -24, 119, 2, 50).cut(box(left + 5, 67, -18, 109, 4, 36))
    for x in (left + 9, left + 110):
        for z in (-22.5, 23):
            bore = cq.Solid.makeCylinder(1.1, 10, (x, 60, z), (0, 1, 0))
            keeper = keeper.cut(bore)
            frame = frame.cut(bore)
    parts["S03-window-frame"] = (frame.clean(), BLUE)
    parts["S05-keeper"] = (keeper, STEEL)
    parts["S06-air-knife-reservation"] = (box(left + 3, 53, -24, 111, 7, 5), "turquoise")
    return parts


def cabinet():
    origin = (1090, 60, -850)
    x, y, z = origin
    items = {}
    items["Cabinet-open-front"] = (
        box(x, y, z, 1000, 1200, 350).cut(box(x + 3, y + 3, z + 3, 994, 1194, 348)),
        STEEL,
    )
    items["Backplate"] = (box(x + 30, y + 30, z + 24, 940, 1140, 4), "lightgray")
    # Reserved space, not vendor models. Separate powered components and bench instruments.
    positions = [
        ("D-X", 65, 855, 110, 210, 200),
        ("D-Y1", 200, 855, 110, 210, 200),
        ("D-Y2", 335, 855, 110, 210, 200),
        ("D-Z", 470, 855, 110, 210, 200),
        ("SR1-safety", 650, 855, 270, 210, 200),
        ("PWR-drive", 65, 550, 340, 185, 225),
        ("PWR-aux", 430, 550, 160, 185, 190),
        ("PLC1", 650, 550, 270, 185, 190),
        ("CNC1-7I95T", 65, 280, 300, 160, 120),
        ("IPC1", 400, 280, 220, 160, 190),
        ("FB-A", 650, 300, 90, 120, 75),
        ("FB-B", 755, 300, 90, 120, 75),
        ("TB-drive", 65, 85, 330, 95, 90),
        ("TB-aux", 420, 85, 190, 95, 90),
        ("TB-safety", 650, 85, 270, 95, 90),
    ]
    for name, l, b, w, h, d in positions:
        items[name] = (box(x + l, y + b, z + 28, w, h, d), "orange" if "safety" in name else BLUE)
    for i, bot in enumerate((210, 475, 770, 1100)):
        items[f"Duct-{i}"] = (box(x + 50, y + bot, z + 28, 890, 35, 55), "gray")
    for i, l in enumerate((610,)):
        items[f"Partition-{i}"] = (box(x + l, y + 820, z + 28, 15, 265, 80), "gray")
    return items


def pair_check(parts):
    hits = []
    for i, (a, (s, _)) in enumerate(parts.items()):
        if not s.isValid():
            raise ValueError(a)
        for b, (o, _) in list(parts.items())[:i]:
            if overlap(bounds(s), bounds(o)) and s.intersect(o).Volume() > 0.0001:
                hits.append([a, b])
    return hits


def build():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with zipfile.ZipFile(ARC) as z:
            path = tmp / "gantry.step"
            path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        print("Reading source", flush=True)
        reference = cq.importers.importStep(str(path)).val()
        solids = reference.Solids()
        if len(solids) != 1257:
            raise ValueError("reinspect source")
        background = [bounds(s) for s in solids]
        cab = cabinet()
        summary = {"source_solids": len(solids), "cabinet_conflicts": pair_check(cab), "variants": {}}
        extra = dict(cab)
        for lead in (30, 60):
            local = head(lead)
            hits = pair_check(local)
            design = {n: (s.translate(ORIGIN), c) for n, (s, c) in local.items()}
            risks = []
            for n, (obj, color) in design.items():
                lo = bounds(obj)
                # Screen X translation across a 94 mm pass plus approach. Y is held at the reference plane.
                swept = (*lo[:3], lo[3] + lead + 94, *lo[4:])
                for j, b in enumerate(background):
                    if overlap(lo, b) and obj.intersect(solids[j]).Volume() > 0.0001:
                        hits.append([n, j])
                    if j not in range(1238, 1255) and overlap(swept, b):
                        risks.append([n, j])
                if lead == 30 and n.startswith(("S01B", "S03", "S04", "S05")):
                    obj.translate(tuple(-p for p in ORIGIN)).exportStep(str(OUT / (n + ".step")))
            summary["variants"][lead] = {"static_conflicts": hits, "swept_box_candidates": risks}
            if lead == 30:
                extra.update(design)
        # Coupon fixture on existing base plate, with an explicit 3 mm study gap.
        gauge = cq.importers.importStep(str(OUT.parent / "out/OW-G01.step")).val()
        work_y = ORIGIN[1] - 3
        extra["OW-G01"] = (
            gauge.rotate((0, 0, 0), (1, 0, 0), -90).translate((350, work_y, ORIGIN[2])),
            "gold",
        )
        top = solids[1071].BoundingBox().ymax
        riser = box(285, top, ORIGIN[2] - 29, 130, work_y - 12 - top, 58)
        for x in (300, 400):
            for z in (ORIGIN[2] - 16, ORIGIN[2] + 16):
                riser = riser.cut(cq.Solid.makeCylinder(3.3, work_y - top, (x, top, z), (0, 1, 0)))
        extra["FX-riser"] = (riser, STEEL)
        riser.exportStep(str(OUT / "FX-riser.step"))
        # Straight route envelopes only. The gaps at panel and enclosure are deliberate.
        extra["Scanner-service-loop-zone"] = (box(250, ORIGIN[1] + 181, -375, 12, 310, 12), "turquoise")
        extra["Overhead-trunk-zone"] = (box(250, 790, -375, 680, 16, 16), "turquoise")
        extra["Field-trunk-zone"] = (box(1030, 790, -420, 340, 16, 16), "turquoise")
        extra["Drop-zone"] = (box(1354, 530, -420, 16, 260, 16), "turquoise")
        summary["additional_conflicts"] = pair_check(extra)
        outside = []
        for n, (obj, _) in extra.items():
            bb = bounds(obj)
            for i, b in enumerate(background):
                if overlap(bb, b) and obj.intersect(solids[i]).Volume() > 0.0001:
                    outside.append([n, i])
        summary["original_conflicts"] = outside
        summary["additional_solids"] = sum(len(s.Solids()) for s, _ in extra.values())
        summary["scope"] = (
            "30 mm assembly, static source pose, simplified devices and routes. X sweep is bounding boxes for added head parts only."
        )
        print(summary, flush=True)
        with (OUT / "placement.csv").open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["item", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax"])
            for n, (obj, _) in extra.items():
                b = obj.BoundingBox()
                w.writerow(
                    [n]
                    + [round(getattr(b, p), 3) for p in ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax")]
                )
        assembly = cq.Assembly(name="OpenWeld-cell-study")
        for n, (obj, col) in extra.items():
            assembly.add(obj, name=n, color=cq.Color(col))
        assembly.export(str(OUT / "additions.step"))
        assembly.add(reference, name="Arc-One-reference", color=cq.Color("lightgray"))
        merged = tmp / "OpenWeld-cell.step"
        print("Exporting", flush=True)
        assembly.export(str(merged))
        with zipfile.ZipFile(OUT / "OpenWeld-cell.step.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(merged, merged.name)
        summary["roundtrip_solids"] = len(cq.importers.importStep(str(merged)).val().Solids())
        if summary["roundtrip_solids"] != summary["source_solids"] + summary["additional_solids"]:
            raise ValueError(summary)
        (OUT / "fit.json").write_text(json.dumps(summary, indent=2) + "\n")
        print("Round trip", summary["roundtrip_solids"])


if __name__ == "__main__":
    build()
