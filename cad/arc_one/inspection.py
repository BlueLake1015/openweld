"""Generate draft T30–34 coordinate sheets from the saved neutral geometry."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
from pathlib import Path

import cadquery as cq
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle

from tools.pilot_cabinet import ROOT, read, write

CAD = ROOT / "cad/arc_one/conversion"
OUT = CAD / "inspection"

NAVY = "#15364a"
TEAL = "#03736b"
PARTS = [
    ("T30", "Spine", "T35 through the seats, T36 to shelf, T37 through posts"),
    ("T31", "Shelf blank", "No torch retention pattern. Keep the flange interface open."),
    ("T32", "Scanner plate", "60 mm lead study. Verify scanner and hood datums."),
    ("T33", "Post", "Four per head. Check the through stack against T37."),
    ("T34", "Seat", "Four per head. Verify the extrusion slot and T35 reach."),
]


def holes(obj, part):
    rows = [r for r in read(CAD / "bores.csv") if r["part"] == part]
    hits = []
    for f in obj.Faces():
        if f.geomType() != "CYLINDER":
            continue
        surface = f._geomAdaptor()
        axis = surface.Axis()
        xyz = axis.Location().Coord()
        j = max(range(3), key=lambda j: abs(axis.Direction().Coord()[j]))
        box = f.BoundingBox()
        depth = (box.xlen, box.ylen, box.zlen)[j]
        d = 2 * surface.Radius()
        if abs(f.Area() - math.pi * d * depth) > 1e-4:
            continue
        hits.append(("XYZ"[j], xyz[0], xyz[1 if j == 2 else 2], d, depth))
    for k, r in enumerate(rows, 1):
        a = r["axis"]
        coords = [float(r[field]) for field in ("x_mm", "y_or_z_mm", "diameter_mm", "through_mm")]
        if (
            sum(
                h[0] == a and max(abs(x - y) for x, y in zip(h[1:], coords, strict=True)) < 1e-5
                for h in hits
            )
            != 1
        ):
            raise ValueError(f"{part} bore {k} does not match STEP")
        yield [part, k, a, *coords, 0.05, 0.15 if coords[2] < 10 else "open", "HOLD"]


def sheet(pdf, part, title, note, obj, rows, index):
    fig = plt.figure(figsize=(14, 9))

    def label(x, y, s, size=11, c=NAVY, bold=False):
        fig.text(x, y, s, size=size, color=c, weight="bold" if bold else "normal")

    label(0.05, 0.926, "OPENWELD    /    ARC ONE      +      INSPECTION STUDY", 13, TEAL, True)
    label(0.805, 0.926, f"M92     /     B     /     {index:02} of 05", 12, TEAL, True)
    label(0.05, 0.856, part + "    " + title, 24, NAVY, True)
    label(0.05, 0.81, note, 12)
    box = obj.BoundingBox()
    sizes = [round(s, 3) for s in (box.xlen, box.ylen, box.zlen)]
    label(0.56, 0.85, "OVERALL    " + "  ×  ".join(f"{n:g}" for n in sizes) + "   mm", 14, TEAL, True)
    for axis, rect in (
        [("Z", [0.065, 0.492, 0.42, 0.265]), ("Y", [0.065, 0.15, 0.42, 0.245])]
        if part == "T31"
        else [("Z", [0.063, 0.155, 0.42, 0.58])]
    ):
        ax = fig.add_axes(rect)
        j = 1 if axis == "Z" else 2
        for edge in obj.Edges():
            pts = edge.sample(96 if edge.geomType() == "CIRCLE" else 2)[0]
            xy = [(v.x, v.toTuple()[j]) for v in pts]
            if edge.IsClosed():
                xy.append(xy[0])
            ax.plot(*zip(*xy), color=NAVY, lw=1.1)
        for _, k, a, x, y, d, *_ in rows:
            if axis != a:
                continue
            ax.plot(x, y, "+", ms=7, color=TEAL)
            ax.annotate(
                str(k),
                (x, y),
                xytext=(-15, -4) if part == "T32" and k == 8 else (5, 5),
                textcoords="offset points",
                color=TEAL,
                weight="bold",
                size=10,
            )
        ax.set_aspect("equal")
        ax.set(xlabel="X  /  mm", ylabel="XYZ"[j] + "  /  mm")
        ax.grid(alpha=0.22)
        ax.margins(0.12)
        ax.tick_params(labelsize=9)
        for spine in ax.spines.values():
            spine.set_visible(False)
    values = [row[1:7] for row in rows]
    ax = fig.add_axes([0.55, 0.745 - 0.034 * (len(values) + 1), 0.408, 0.034 * (len(values) + 1)])
    ax.axis("off")
    tab = ax.table(
        cellText=values,
        colLabels=["ID", "Axis", "X", "Y or Z", "Ø", "Depth"],
        cellLoc="center",
        bbox=[0, 0, 1, 1],
    )
    tab.auto_set_font_size(False)
    tab.set_fontsize(11)
    for (r, c), cell in tab.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_facecolor(NAVY if r == 0 else ("#e5f1f1" if r % 2 else "#f2f6f7"))
        cell.get_text().set_color("white" if r == 0 else NAVY)
    label(0.55, 0.245, "ASSUMED INSPECTION LIMITS    /    mm", 12, TEAL, True)
    label(0.55, 0.205, "Through diameters ±0.05   •   Stack thickness ±0.10")
    label(0.55, 0.173, "Radial centre error ≤0.15 for bores below Ø10 only.")
    label(0.55, 0.141, "Use minimum X, Y, Z of the local STEP as reference planes.")
    label(0.55, 0.109, "Open items include profile, finish, stock and datum tolerances.")
    fig.add_artist(Rectangle((0.05, 0.076), 0.91, 0.0015, transform=fig.transFigure, color=TEAL))
    label(
        0.05,
        0.04,
        "HOLD     /     Do not fabricate     •     Orthographic study     •     All edges shown     •     Do not scale",
        11,
        "#944222",
        True,
    )
    label(0.809, 0.04, part + ".step     /     mm", 11)
    pdf.savefig(fig)
    plt.close(fig)


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    with PdfPages(out / "inspection.pdf", metadata={"CreationDate": None, "ModDate": None}) as pdf:
        for i, (part, title, note) in enumerate(PARTS, 1):
            obj = cq.importers.importStep(str(CAD / (part + ".step"))).val()
            rows = list(holes(obj, part))
            records.extend(rows)
            sheet(pdf, part, title, note, obj, rows, i)
    write(
        out / "bores.csv",
        [
            "part",
            "id",
            "axis",
            "x_mm",
            "y_or_z_mm",
            "diameter_mm",
            "depth_mm",
            "plus_minus_d_mm",
            "radial_position_mm",
            "release",
        ],
        records,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
