"""Conservative translation envelopes of the 64 M92 contacts. Requires original M92 STEP."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import tempfile
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import numpy as np

from .sweep import OUT, PRODUCT, identify, read, write


def volume(shape):
    if not shape.isValid():
        raise ValueError("invalid CAD boolean")
    return round(sum(abs(s.Volume()) for s in shape.Solids()), 7)


def envelope(obj, axis, travel):
    unit = np.eye(3)[axis]
    end = min(obj.Faces(), key=lambda f: f.Center().toTuple()[axis])
    if end.geomType() != "PLANE" or end.normalAt().dot(cq.Vector(*unit)) > -0.999999999:
        raise ValueError("expected flat end")

    # Include the entire axial travel at both ends, including all the material
    # removed by counterbores. Verify the input solid is contained before use.
    def extrude(extra):
        wire = end.outerWire().translate(tuple(-extra * unit))
        return cq.Solid.extrudeLinear(wire, [], tuple((length + 2 * extra) * unit))

    box = obj.BoundingBox()
    length = (box.xlen, box.ylen, box.zlen)[axis]
    if volume(obj.cut(extrude(0))):
        raise ValueError("end profile does not enclose rail")
    return extrude(travel)


def examine(solid, dest):
    from tools.travel_review import CENTER

    index = {r["ref"]: int(r["index"]) for r in read(OUT / "solids.csv") if r["ref"].isdecimal()}
    rows, prisms = [], {}
    for pair in read(OUT / "donor.csv"):
        if not pair["start_mm"]:
            continue
        a, b, letter = (pair[k] for k in ("first", "second", "axis"))
        rail, block = (b, a) if letter == "Z" else (a, b)
        axis = "XZY".index(letter)
        travel = max(abs(float(pair[k]) - CENTER["XYZ".index(letter)]) for k in ("start_mm", "end_mm"))
        if rail not in prisms:
            prisms[rail] = envelope(solid(index[rail]), axis, 1000)
        prism = prisms[rail]
        part = solid(index[block])
        if travel > 1000:
            raise ValueError("range")
        normal = [np.eye(3)[j] for j in range(3) if j != axis]
        values = [
            volume(prism.intersect(part.translate(tuple(v * d)))) for v in normal for d in (-0.02, 0.02)
        ]
        rows.append(
            [
                rail,
                block,
                letter,
                pair["start_mm"],
                pair["end_mm"],
                volume(prism.intersect(part)),
                round(prism.distance(part), 7),
                *values,
                "HOLD",
            ]
        )
    if len(rows) != 64 or len(prisms) != 10:
        raise ValueError("incomplete contacts")
    write(
        dest,
        [
            "rail_or_screw",
            "slider",
            "axis",
            "start_mm",
            "end_mm",
            "common_mm3",
            "gap_mm",
            "u_minus_mm3",
            "u_plus_mm3",
            "v_minus_mm3",
            "v_plus_mm3",
            "release",
        ],
        rows,
    )


def generate(archive, dest):
    with tempfile.TemporaryDirectory() as d, ZipFile(archive) as z:
        path = Path(d) / "master.step"
        path.write_bytes(z.read("OpenWeld-M92-cell.step"))
        solids = cq.importers.importStep(str(path)).val().Solids()
        boxes = []
        for obj in solids:
            b = obj.BoundingBox()
            boxes.append([b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax])
        identify(np.asarray(boxes).reshape(-1, 2, 3))
        examine(lambda i: solids[i].copy(), dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--out", type=Path, default=PRODUCT.parent / "production/prisms.csv")
    args = p.parse_args()
    generate(args.archive, args.out)
