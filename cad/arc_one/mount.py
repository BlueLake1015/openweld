"""Generate an unqualified scanner mount and check the exported Arc One pose."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import zipfile
from pathlib import Path

import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

HERE = Path(__file__).resolve().parent
ARC = HERE.parents[1] / "hardware/arc_one/sources/arcResearch/arcOne/arcOneFullAssembly.STEP.zip"
# Local coordinates use the source STEP axes. Origin is the nozzle envelope bottom centre.
ORIGIN = (203.37475428, 279.19254703, -370.12322368)
LEADS = (30, 60)
BODY_BASE = 85.0
THICK = 6.0


# Fig. 15 in the manufacturer's 30xx manual. Optical axis 6.5 from the first bore.
def sensor_bores(lead):
    x = lead - 6.5
    return [(x, BODY_BASE + 5.5), (x + 100, BODY_BASE + 5.5), (x + 100, BODY_BASE + 77)]


SENSOR = [p for lead in LEADS for p in sensor_bores(lead)]
CARRIAGE = [(29.9974, 209.3975), (29.9974, 316.3825)]


def plate():
    outline = [
        (12, 330),
        (12, 80),
        (169, 80),
        (169, 178),
        (76, 178),
        (44, 218),
        (44, 330),
    ]
    part = cq.Workplane("XY").polyline(outline).close().extrude(THICK).edges("|Z").fillet(4)
    part = part.cut(cq.Workplane("XY").pushPoints(CARRIAGE).circle(3.3).extrude(THICK))
    part = part.cut(cq.Workplane("XY").pushPoints(SENSOR).circle(2.75).extrude(THICK))
    window = cq.Workplane("XY").center(104, 129).rect(76, 46).extrude(THICK).edges("|Z").fillet(9)
    return part.cut(window).val()


def build():
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    blank = plate()
    blank.exportStep(str(out / "OW-S01.step"))
    cq.exporters.export(cq.Workplane(obj=blank).faces("<Z").wires(), str(out / "OW-S01.dxf"))
    parts = {"OW-S01": blank.translate((0, 0, 20))}
    boss = cq.Workplane("XY").circle(7).circle(3.3).extrude(32.7).val()
    boss.exportStep(str(out / "OW-S02.step"))
    for i, (x, y) in enumerate(CARRIAGE):
        parts[f"OW-S02-{i + 1}"] = boss.translate((x, y, -12.7))
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(ARC) as z:
        path = Path(tmp) / "gantry.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        solids = cq.importers.importStep(str(path)).val().Solids()
    if len(solids) != 1257:
        raise ValueError("Arc assembly order requires reinspection")
    offset = tuple(-p for p in ORIGIN)
    local = [s.translate(offset) for s in solids]
    holes = []
    for f in local[1240].Faces():
        if f.geomType() == "CYLINDER":
            geom = f._geomAdaptor()
            if abs(geom.Radius() - 3.25) < 0.001:
                loc = geom.Axis().Location()
                holes.append((loc.X(), loc.Y()))
    for x, y in CARRIAGE:
        if not any(abs(x - u) < 0.005 and abs(y - v) < 0.005 for u, v in holes):
            raise ValueError("missing attachment bore")
    for lead in LEADS:
        inspect(lead, parts.copy(), local, blank, out)


def inspect(lead, parts, local, blank, out):
    # Coarse keep-out for connectors, main body and lower projection. No optical model.
    body = (
        cq.Workplane("XY")
        .box(112, 108, 40, centered=False)
        .translate((lead - 12.5, BODY_BASE - 12, -20))
    )
    for x, y in sensor_bores(lead):
        body = body.cut(cq.Workplane("XY").center(x, y).circle(2.75).extrude(45, both=True))
    parts["LLT-envelope"] = body.val()
    overlaps = []

    def check(a, b, u, v):
        inter = a.intersect(b).Volume()
        if inter > 1e-4:
            overlaps.append([u, v, round(inter, 4)])

    for name, p in parts.items():
        if not p.isValid():
            raise ValueError(name)
        for k, o in parts.items():
            if k > name:
                check(p, o, name, k)
    # Fast broad phase, then actual solid intersection. No motion sweep.
    for i, s in enumerate(local):
        bb = Bnd_Box()
        BRepBndLib.Add_s(s.wrapped, bb, False)
        x, y, z, xx, yy, zz = bb.Get()
        if xx < 10 or yy < 70 or zz < -21 or x > 170 or y > 335 or z > 27:
            continue
        for name, p in parts.items():
            check(s, p, i, name)
    a = cq.Assembly(name="ArcOne-study")
    for name, p in parts.items():
        a.add(p, name=name, color=cq.Color("orange" if name == "LLT-envelope" else "steelblue"))
    for i in range(1238, 1255):
        a.add(local[i], name=f"ArcOne-{i}", color=cq.Color("lightgray"))
    a.export(str(out / f"sensor-fit-{lead}.step"))
    results = {
        "lead_mm": lead,
        "nominal_face_to_work_mm": BODY_BASE,
        "carriage_centres_mm": CARRIAGE,
        "active_sensor_centres_mm": sensor_bores(lead),
        "plate_volume_mm3": round(blank.Volume(), 2),
        "arc_solids_checked": len(local),
        "overlap_mm3": overlaps,
        "limits": "One static STEP pose. Envelope only. No fasteners, approach path, cables, deflection or TIG gun fit.",
    }
    (out / f"fit-{lead}.json").write_text(json.dumps(results, indent=2) + "\n")
    print(results)
    if overlaps:
        raise ValueError("Static interference in this concept")


if __name__ == "__main__":
    build()
