"""Read the pinned AP203 assembly tree without losing repeated products or multi-solid parts."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label, TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFDoc import XCAFDoc_DocumentTool

from tools.pilot_cabinet import read, write

from .mount import ARC

OUT = Path(__file__).parent / "conversion"
SHA = "a7cd50fea1dafe2a1871a94cfe2ec9e362c8c983a9a57f0e4911d5c73a4b87c7"


def grouping(i):
    # Translation groups for the reference study. The nut and slider stay with their carriage.
    if i == 1071 or 1232 <= i <= 1254:
        return "removed"
    if 820 <= i <= 975 or i == 1231:
        return "XYZ"
    if 742 <= i <= 819 or 976 <= i <= 1067 or 1082 <= i <= 1085 or 1122 <= i <= 1124:
        return "XY"
    if 520 <= i <= 741 or 1086 <= i <= 1089 or 1222 <= i <= 1230 or i == 1256:
        return "Y"
    return "fixed"


def extract(path):
    doc = TDocStd_Document(TCollection_ExtendedString("MDTV-XCAF"))
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.Transfer(doc):
        raise ValueError("STEP transfer failed")
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    seq = TDF_LabelSequence()
    tool.GetFreeShapes(seq)
    if seq.Length() != 1:
        raise ValueError("expected one assembly")
    solids = []
    products = defaultdict(list)

    def visit(label, loc, parents):
        name = TDataStd_Name()
        if not label.FindAttribute(TDataStd_Name.GetID_s(), name):
            raise ValueError("missing name")
        n = name.Get().ToExtString()
        children = TDF_LabelSequence()
        if tool.GetComponents_s(label, children):
            for j in range(1, children.Length() + 1):
                inst = children.Value(j)
                ref = TDF_Label()
                if not tool.GetReferredShape_s(inst, ref):
                    raise ValueError("missing instance")
                visit(ref, loc * tool.GetLocation_s(inst), parents + [n])
        else:
            shape = cq.Shape.cast(tool.GetShape_s(label).Moved(loc))
            bodies = shape.Solids()
            if not bodies:
                raise ValueError(n)
            start = len(solids)
            product = products[n]
            product.append((start, len(bodies), grouping(start)))
            for obj in bodies:
                i = len(solids)
                if grouping(i) != grouping(start):
                    raise ValueError("part split across moving groups")
                bb = obj.BoundingBox()
                solids.append(
                    [
                        i,
                        grouping(i),
                        n,
                        len(product),
                        "/".join(parents),
                        *[round(v, 5) for v in (bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax)],
                    ]
                )

    visit(seq.Value(1), TopLoc_Location(), [])
    if len(solids) != 1257:
        raise ValueError("unexpected source")
    return solids, products


def stock():
    rows = []
    for r in read(OUT / "source-solids.csv"):
        n = r["product"]
        if "V-Slot" not in n:
            continue
        sizes = re.search(r"V-Slot (\d+)x(\d+)x(\d+)", n)
        if not sizes:
            raise ValueError(n)
        a, b, length = map(int, sizes.groups())
        x, y, z = sorted(round(float(r[k + "max"]) - float(r[k + "min"]), 3) for k in "xyz")
        if sorted([a, b]) != [x, y]:
            raise ValueError("check cross section")
        rows.append(
            [r["id"], n, a, b, length, z, round(z - length, 3), "CONFLICT" if length != z else "review"]
        )
    write(
        OUT / "stock.csv",
        ["id", "product", "width_mm", "height_mm", "name_mm", "geometry_mm", "delta_mm", "status"],
        rows,
    )


def generate():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "source.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
            raise ValueError("reinspect motion groups")
        solids, products = extract(path)
    rows = []
    for n, instances in sorted(products.items()):
        spans = {length for _, length, _ in instances}
        if len(spans) != 1:
            raise ValueError(f"ambiguous product {n}")
        qty = len(instances)
        retained = sum(state != "removed" for _, _, state in instances)
        action = "review"
        if not retained:
            action = "excluded in T30"
        elif "MGN" in n or "T8x" in n:
            action = "description conflict"
        elif n.startswith(("Top V-Slot", "Middle V-Slot", "Bottom V-Slot", "V-Slot 40x40x1600")):
            action = "check measured length"
        elif n.startswith(("Duet", "NEW Duet", "Stepper Motor")) or ".PRT.stp" in n:
            action = "reference only"
        rows.append([n, qty, retained, spans.pop(), action])
    write(
        OUT / "source-bom.csv",
        ["product", "source_occurrences", "T30_retained", "solids_each", "review"],
        rows,
    )
    write(
        OUT / "source-solids.csv",
        [
            "id",
            "motion",
            "product",
            "occurrence",
            "assembly",
            "xmin",
            "ymin",
            "zmin",
            "xmax",
            "ymax",
            "zmax",
        ],
        solids,
    )
    stock()
    print(len(products), sum(len(v) for v in products.values()), len(solids))


if __name__ == "__main__":
    generate()
