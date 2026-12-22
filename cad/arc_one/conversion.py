"""T30 conversion concept. Z extrusion face is 120 mm behind the nominal tip axis."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import cadquery as cq

from tools.pilot_cabinet import read, write

from .bench import hood
from .cell import bounds, box, cabinet, overlap, pair_check
from .inventory import OUT, grouping
from .mount import ARC, ORIGIN, sensor_bores
from .station import BED, drill, fixture, save_step, world

TIP = (BED[0], ORIGIN[1], BED[2])
REACH = 120.0
LEAD = 60
# The original tip is 25.4 forward of the face of the Z extrusion.
Z_REBASE = -40.0
SHIFT = (TIP[0] - ORIGIN[0], Z_REBASE, TIP[2] - ORIGIN[2] - (REACH - 25.4))
FEET = [(x, y) for x in (-30, 30) for y in (210, 320)]
SHELF = [(x, y) for x in (-48, 48) for y in (365, 412)]
LINKS = [(x, y) for x in (86, 143) for y in (225, 292)]


def cylinder(x, y, z, r, h):
    return cq.Solid.makeCylinder(r, h, (x, y, z))


def conversion():
    parts = {k: v for k, v in hood(LEAD).items() if not k.startswith(("S01", "S02"))}
    # Machined spine. Relief on the left of the sensor support and between feet.
    spine = box(-68, 190, -100, 231, 252, 10)
    spine = spine.cut(box(70, 332, -101, 94, 112, 12)).cut(box(-69, 189, -101, 24, 144, 12))
    spine = spine.cut(box(-15, 235, -101, 30, 62, 12)).clean()
    spine = drill(spine, FEET, 2.75, -100, 10)
    spine = drill(spine, SHELF + LINKS, 3.3, -100, 10)
    parts["T30-spine"] = (spine, "slategray")
    for j, (x, y) in enumerate(FEET):
        ring = cylinder(x, y, -REACH, 9, 20).cut(cylinder(x, y, -REACH, 2.75, 20))
        parts[f"T34-seat-{j + 1}"] = (ring, "gold")
    # Bracket blank only. Coupling retention and insulating interface are unresolved.
    shelf = box(-68, 350, -90, 136, 92, 12).fuse(box(-68, 430, -78, 136, 12, 143))
    shelf = shelf.cut(cq.Solid.makeCylinder(27, 12, (0, 430, 0), (0, 1, 0)))
    parts["T31-flange-blank"] = (drill(shelf, SHELF, 3.3, -90, 12), "steelblue")
    plate = box(40, 80, 20, 129, 232, 6).cut(box(38, 189, 19, 30, 125, 8))
    plate = plate.cut(box(66, 106, 19, 76, 46, 8)).cut(box(102, 207, 19, 24, 86, 8))
    plate = drill(plate, sensor_bores(LEAD), 2.75, 20, 6)
    plate = drill(plate, [(46, 85), (105, 85)], 1.7, 20, 6)
    parts["T32-scanner"] = (drill(plate, LINKS, 3.3, 20, 6), "steelblue")
    for j, (x, y) in enumerate(LINKS):
        ring = cylinder(x, y, -90, 10, 110).cut(cylinder(x, y, -90, 3.3, 110))
        parts[f"T33-post-{j + 1}"] = (ring, "gold")
    # Length and crash device OD/height from Fronius. All other profiles are placeholders.
    parts["T1-nozzle-space"] = (cq.Solid.makeCylinder(12, 50, (0, 0, 0), (0, 1, 0)), "peru")
    parts["T1-body-space"] = (cq.Solid.makeCylinder(22, 250, (0, 50, 0), (0, 1, 0)), "darkslategray")
    parts["T1-coupler-space"] = (cq.Solid.makeCylinder(32, 40, (0, 300, 0), (0, 1, 0)), "gray")
    parts["CB1-space"] = (cq.Solid.makeCylinder(57.5, 90, (0, 340, 0), (0, 1, 0)), "darkorange")
    return parts


def shift(group):
    x, y, z = SHIFT
    return (x if "X" in group else 0, y if "Z" in group else 0, z if "Y" in group else 0)


def generate():
    OUT.mkdir(exist_ok=True)
    pose = {"nominal_tip_mm": TIP, "source_shift_mm": SHIFT, "lead_mm": LEAD, "reach_mm": REACH}
    (OUT / "pose.json").write_text(json.dumps(pose, indent=2) + "\n")
    parts = conversion()
    hits = pair_check(parts)
    if hits:
        raise ValueError(hits)
    a = cq.Assembly(name="T30")
    rows = []
    for name, (s, c) in parts.items():
        a.add(s, name=name, color=cq.Color(c))
        rows.append(
            [
                name,
                *[round(x, 5) for x in bounds(s)],
                round(s.Volume(), 3),
                *[round(v, 5) for v in s.Center().toTuple()],
            ]
        )
        if name.startswith("T3") and (not name.startswith(("T33", "T34")) or name.endswith("-1")):
            prefix = name[:3]
            base = s.translate(tuple(-round(x, 4) for x in bounds(s)[:3]))
            save_step(base, OUT / f"{prefix}.step")
            if prefix != "T31":
                cq.exporters.export(
                    cq.Workplane(obj=base).faces(">Z").wires(), str(OUT / f"{prefix}.dxf")
                )
    save_step(a, OUT / "T30-head.step")
    model = cq.importers.importStep(str(OUT / "T30-head.step")).val()
    if not model.isValid() or len(model.Solids()) != len(parts):
        raise ValueError("round trip")
    static = {k: world(s) for k, (s, _) in fixture().items()}
    static.update({k: s for k, (s, _) in cabinet().items()})
    write(
        OUT / "static.csv",
        ["name", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax"],
        [[k, *[round(x, 5) for x in bounds(s)]] for k, s in static.items()],
    )
    write(
        OUT / "head.csv",
        ["name", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax", "mm3", "cx", "cy", "cz"],
        rows,
    )
    return parts


def combined(parts, output, *, e24=False, master=None):
    name = "M92" if master else ("E24" if e24 else "T30")
    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "source.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        source = cq.importers.importStep(str(path)).val().Solids()
        a = cq.Assembly(name=name + "-cell")
        records = read(OUT / "source-solids.csv")
        groups = {k: [] for k in ("fixed", "Y", "XY", "XYZ")}
        for i, (obj, r) in enumerate(zip(source, records, strict=True)):
            if int(r["id"]) != i or r["motion"] != grouping(i):
                raise ValueError(i)
            b = obj.BoundingBox()
            if (
                max(
                    abs(x - float(r[k]))
                    for x, k in zip(
                        (b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax),
                        ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax"),
                        strict=True,
                    )
                )
                > 0.02
            ):
                raise ValueError(f"source mismatch {i}")
            if r["motion"] == "removed":
                continue
            groups[r["motion"]].append(obj.translate(shift(r["motion"])))
        retained = [s for group in groups.values() for s in group]
        boxes = [bounds(s) for s in retained]
        added = {k: (s.translate(TIP), c) for k, (s, c) in parts.items()}
        report = OUT
        if master:
            report, additions = master
            if added.keys() & additions.keys():
                raise ValueError("duplicate master reference")
            added.update(additions)
        elif e24:
            from .extension import OUT as study
            from .extension import carrier, panelboard, panels, stops

            report = study
            for batch in (stops(), panelboard(), panels(), carrier()):
                if added.keys() & batch.keys():
                    raise ValueError("duplicate assembly part")
                added.update(batch)
        else:
            added.update({k: (world(s), c) for k, (s, c) in fixture().items()})
            added.update(cabinet())
        hits = pair_check(added)
        indices = [i for g in groups for i in range(len(source)) if grouping(i) == g]
        for n, (s, c) in added.items():
            bb = bounds(s)
            for i, b in enumerate(boxes):
                if overlap(bb, b) and s.intersect(retained[i]).Volume() > 1e-4:
                    hits.append([n, indices[i]])
            a.add(s, name=n, color=cq.Color(c))
        if hits:
            raise ValueError(hits)
        for group, objects in groups.items():
            a.add(
                cq.Compound.makeCompound(objects),
                name=group,
                color=cq.Color("lightgray" if group == "fixed" else "lightsteelblue"),
            )
        # Compare rigid reference switch geometry with its moving bracket in both registrations.
        samples = []
        for dz in (0.0, Z_REBASE):
            for z_value in (98, 100, 104, 108, 115, 128, 130, 140, 148, 155, 168):
                flag = source[1231].translate((0, dz + z_value - 100, 0))
                for i in (1083, 1084, 1085, 1122, 1123):
                    obj = source[i]
                    volume = flag.intersect(obj).Volume() if overlap(bounds(flag), bounds(obj)) else 0
                    samples.append([dz, z_value, i, round(volume, 6)])
        if not e24 and not master:
            write(OUT / "flag.csv", ["z_rebase_mm", "pilot_z_mm", "against", "overlap_mm3"], samples)
        target = Path(d) / f"OpenWeld-{name}-cell.step"
        a.export(str(target))
        n = len(cq.importers.importStep(str(target)).val().Solids())
        if n != len(retained) + sum(len(s.Solids()) for s, _ in added.values()):
            raise ValueError(n)
        with ZipFile(output, "x", ZIP_DEFLATED) as archive:
            archive.write(target, target.name)
        summary = {
            "machine_release": False,
            "retained": len(retained),
            "added": len(added),
            "roundtrip": n,
            "new_part_intersections": hits,
            "source_shift_mm": SHIFT,
            "nominal_tip_mm": TIP,
        }
        (report / "assembly.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--combined", type=Path)
    opt = p.parse_args()
    head = generate()
    if opt.combined:
        combined(head, opt.combined)
