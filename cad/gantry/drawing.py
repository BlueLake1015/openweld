"""Workshop drawings: three views, overall sizes and a table of every hole."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import cadquery as cq
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepLib import BRepLib
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.TopAbs import TopAbs_REVERSED

from .part import TAPPED, Part, bounds

INK, PALE, ACCENT = "#1b2733", "#9fb0be", "#b3400f"
# Viewing side: (towards the viewer, right on paper, up on paper)
SIDES = {
    "-y": ((0, -1, 0), (1, 0, 0), (0, 0, 1)), "+y": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    "+z": ((0, 0, 1), (1, 0, 0), (0, 1, 0)), "-x": ((-1, 0, 0), (0, -1, 0), (0, 0, 1)),
}  # fmt: skip


def lines(solid, towards, right):
    """Visible and hidden edges as 2D polylines."""
    algo = HLRBRep_Algo()
    algo.Add(solid.wrapped)
    algo.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(), gp_Dir(*towards), gp_Dir(*right))))
    algo.Update()
    algo.Hide()
    shapes = HLRBRep_HLRToShape(algo)
    seen, hidden = [], []
    for out, kinds in ((seen, (shapes.VCompound, shapes.OutLineVCompound)), (hidden, (shapes.HCompound,))):
        for get in kinds:
            found = get()
            if found.IsNull():
                continue
            BRepLib.BuildCurves3d_s(found)
            for e in cq.Shape.cast(found).Edges():
                pts = GCPnts_QuasiUniformDeflection(BRepAdaptor_Curve(e.wrapped), 0.05)
                out.append([(pts.Value(i).X(), pts.Value(i).Y()) for i in range(1, pts.NbPoints() + 1)])
    return seen, hidden


def cylinders(solid):
    """Full round holes: axis, position, diameter and depth range."""
    found = defaultdict(float)
    for f in solid.Faces():
        if f.geomType() != "CYLINDER" or f.wrapped.Orientation() != TopAbs_REVERSED:
            continue
        s = BRepAdaptor_Surface(f.wrapped)
        c = s.Cylinder()
        d, p = c.Axis().Direction(), c.Location()
        axis = next((k for k, v in enumerate((d.X(), d.Y(), d.Z())) if abs(v) > 0.9999), None)
        if axis is None:
            continue
        b = f.BoundingBox()
        lo, hi = (b.xmin, b.ymin, b.zmin)[axis], (b.xmax, b.ymax, b.zmax)[axis]
        at = tuple(round(v, 2) for k, v in enumerate((p.X(), p.Y(), p.Z())) if k != axis)
        found[axis, at, round(2 * c.Radius(), 2), round(lo, 2), round(hi, 2)] += s.LastUParameter() - s.FirstUParameter()
    return [k for k, turn in found.items() if turn > 2 * math.pi - 0.01]


def size_text(d, fits):
    if d in fits:
        return fits[d]
    return f"{TAPPED[d]} (drill {d:g})" if d in TAPPED else f"⌀{d:g}"


def holes(part: Part, towards, right, up):
    """Holes seen from one side, as {description: [(x, y), ...]} from the lower left corner."""
    solid, axis = part.solid, int(np.flatnonzero(towards)[0])
    sign = towards[axis]
    b = bounds(solid)
    corners = np.array([[b[0], b[1], b[2]], [b[3], b[4], b[5]]])
    x0, y0 = (corners @ right).min(), (corners @ up).min()
    stacks = defaultdict(list)
    for a, at, d, lo, hi in cylinders(solid):
        if a == axis:
            stacks[at].append((d, lo, hi))
    out = defaultdict(list)
    for at, steps in stacks.items():
        p = np.insert(np.array(at, float), axis, 0.0)
        # Separate features on one axis, e.g. aligned holes in the two walls of a tube.
        steps.sort(key=lambda s: s[1])
        chains = [[steps[0]]]
        for s in steps[1:]:
            if s[1] <= chains[-1][-1][2] + 0.02:
                chains[-1].append(s)
            else:
                chains.append([s])
        for chain in chains:
            lo, hi = min(s[1] for s in chain), max(s[2] for s in chain)

            def open_at(v, p=p):
                q = p.copy()
                q[axis] = v
                return not solid.isInside(cq.Vector(*q), 1e-6)

            low, high = open_at(lo - 0.05), open_at(hi + 0.05)
            front = high if sign > 0 else low
            words = []
            for d, s_lo, s_hi in sorted(set(chain)):
                whole = low and high and d == min(s[0] for s in chain)
                near = (s_hi >= hi - 0.02) if sign > 0 else (s_lo <= lo + 0.02)
                depth = "through" if whole else f"{s_hi - s_lo:.4g} deep" + ("" if near and front else ", far side")
                words.append(f"{size_text(d, part.fits)} {depth}")
            out[" / ".join(dict.fromkeys(words))].append((round(float(p @ right - x0), 2), round(float(p @ up - y0), 2)))
    return {k: sorted(set(v)) for k, v in sorted(out.items())}


def draw_view(ax, part, towards, right, up, title, letters, table):
    seen, hidden = lines(part.solid, towards, right)
    pts = np.array([q for line in seen for q in line])
    lo, hi = pts.min(0), pts.max(0)
    w, h = hi - lo
    ax.add_collection(LineCollection([np.array(q) - lo for q in hidden], colors=PALE, linewidths=0.4, linestyles=(0, (4, 3))))
    ax.add_collection(LineCollection([np.array(q) - lo for q in seen], colors=INK, linewidths=0.9))
    for text, spots in holes(part, towards, right, up).items():
        tag = next(letters)
        table.append((tag, len(spots), text, spots, title))
        for x, y in spots:
            ax.annotate(tag, (x, y), textcoords="offset points", xytext=(5, 5), fontsize=7, color=ACCENT, weight="bold")
    pad = 0.09 * max(w, h) + 4
    for a, b, text, turn in (((0, -pad), (w, -pad), f"{w:.4g}", 0), ((-pad, 0), (-pad, h), f"{h:.4g}", 90)):
        ax.annotate("", a, b, arrowprops=dict(arrowstyle="<->", color=INK, lw=0.7))
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, text, ha="center", va="center", rotation=turn, fontsize=9, color=INK,
                bbox=dict(fc="white", ec="none", pad=1.5))
    ax.set_xlim(-2 * pad, w + pad)
    ax.set_ylim(-2 * pad, h + pad)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=9, color=INK, loc="left")
    ax.axis("off")


def tags():
    for i in range(700):
        yield chr(65 + i % 26) + (str(i // 26) if i >= 26 else "")


def wrap(spots, room=60):
    rows, line = [], ""
    for x, y in spots:
        item = f"{x:g}|{y:g}"
        if line and len(line) + len(item) + 2 > room:
            rows.append(line)
            line = ""
        line += ("  " if line else "") + item
    return [*rows, line]


def sheet(part: Part):
    fig = plt.figure(figsize=(16.54, 11.69))  # A3
    towards, right, up = SIDES[part.face]
    letters, table = tags(), []
    minus = tuple(-v for v in towards)
    places = [
        ((0.03, 0.40, 0.40, 0.50), towards, right, up, "Main view"),
        ((0.44, 0.40, 0.17, 0.50), right, minus, up, "From the right"),
        ((0.03, 0.08, 0.40, 0.29), up, right, minus, "From above"),
    ]
    for spot, t, r, u, title in places:
        draw_view(fig.add_axes(spot), part, t, r, u, title, letters, table)
    iso = fig.add_axes((0.44, 0.08, 0.17, 0.29))
    t = np.array(towards) * 1.0 + np.array(right) * 0.8 + np.array(up) * 0.7
    r = np.cross(up, t)
    iso.add_collection(LineCollection(lines(part.solid, tuple(t), tuple(r))[0], colors=INK, linewidths=0.6))
    iso.autoscale()
    iso.set_aspect("equal")
    iso.axis("off")

    y = 0.90
    fig.text(0.63, y, "Holes", fontsize=11, weight="bold", color=INK)
    fig.text(0.63, y - 0.018, "Positions x|y in mm from the lower left corner of each view", fontsize=7.5, color=INK)
    y -= 0.042
    for tag, n, text, spots, title in table:
        fig.text(0.63, y, tag, fontsize=9, weight="bold", color=ACCENT)
        fig.text(0.65, y, f"{n} × {text}   ({title.lower()})", fontsize=8.5, color=INK)
        for row in wrap(spots):
            y -= 0.0155
            fig.text(0.65, y, row, fontsize=7.5, color=INK, family="monospace")
        y -= 0.024
    if not table:
        fig.text(0.63, y, "None", fontsize=8.5, color=INK)
        y -= 0.024
    if y < 0.33:
        raise ValueError(f"{part.ref}: hole table does not fit")
    fig.text(0.63, 0.315, "Notes", fontsize=11, weight="bold", color=INK)
    notes = [*part.notes, part.finish, "General tolerance ISO 2768-m. The STEP file is the master for all other shapes."]
    for i, n in enumerate(notes):
        fig.text(0.63, 0.293 - 0.0185 * i, f"{i + 1}.  {n}", fontsize=8.5, color=INK)
    rows = [("Part", f"{part.ref}  {part.name}"), ("Material", part.material), ("Make by", part.process),
            ("Quantity", str(part.qty)), ("Mass each", f"{part.mass_kg:.3g} kg")]
    for i, (a, b) in enumerate(rows):
        fig.text(0.63, 0.155 - 0.021 * i, a, fontsize=8.5, color=PALE, weight="bold")
        fig.text(0.70, 0.155 - 0.021 * i, b, fontsize=10 if i == 0 else 9, color=INK, weight="bold" if i == 0 else "normal")
    fig.text(0.63, 0.035, "OpenWeld gantry  ·  CERN-OHL-S-2.0  ·  mm  ·  not to scale  ·  design never built or tested", fontsize=8, color=ACCENT)
    fig.add_artist(plt.Rectangle((0.015, 0.02), 0.97, 0.955, fill=False, ec=INK, lw=1))
    return fig


def flat_sheet(part: Part):
    """Unfolded blank with its bend lines."""
    face, bends = part.sheet.flat()
    b = bounds(face)
    w, h = b[3], b[4]
    fig = plt.figure(figsize=(16.54, 11.69))
    ax = fig.add_axes((0.05, 0.10, 0.55, 0.80))
    for e in face.Edges():
        c = BRepAdaptor_Curve(e.wrapped)
        pts = GCPnts_QuasiUniformDeflection(c, 0.05)
        ax.plot(*zip(*[(pts.Value(i).X(), pts.Value(i).Y()) for i in range(1, pts.NbPoints() + 1)], strict=True), color=INK, lw=1.0)
    size = max(w, h)
    for i, (e, up) in enumerate(bends):
        (x0, y0, _), (x1, y1, _) = e.startPoint().toTuple(), e.endPoint().toTuple()
        ax.plot((x0, x1), (y0, y1), color=ACCENT, lw=0.9, ls=(0, (8, 3, 2, 3)))
        flat = abs(y1 - y0) < abs(x1 - x0)
        far = (w, y0) if flat else (x0, h)
        ax.text((x0 + x1) / 2, (y0 + y1) / 2, str(i + 1), fontsize=8, color=ACCENT, ha="center", va="center", bbox=dict(fc="white", ec="none", pad=1))
        at = f"y = {y0:.1f}" if flat else f"x = {x0:.1f}"
        ax.annotate(f"{i + 1}: {at}, {'up' if up else 'down'}", far, textcoords="offset points", xytext=(6, -3) if flat else (-3, 6),
                    fontsize=8, color=ACCENT, rotation=0 if flat else 90, va="center" if flat else "bottom", ha="left" if flat else "center")
    pad = 0.05 * size + 3
    for a, c, text, turn in (((0, -pad), (w, -pad), f"{w:.1f}", 0), ((-pad, 0), (-pad, h), f"{h:.1f}", 90)):
        ax.annotate("", a, c, arrowprops=dict(arrowstyle="<->", color=INK, lw=0.7))
        ax.text((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, text, ha="center", va="center", rotation=turn, fontsize=10, color=INK, bbox=dict(fc="white", ec="none", pad=1.5))
    ax.set_xlim(-2 * pad, w + 0.25 * size)
    ax.set_ylim(-2 * pad, h + 0.25 * size)
    ax.set_aspect("equal")
    ax.axis("off")
    s = part.sheet
    fig.text(0.63, 0.90, "Flat pattern", fontsize=11, weight="bold", color=INK)
    notes = [
        f"Cut from {s.t:g} mm sheet. DXF file: {part.ref}_flat.dxf",
        "Its layers are CUT, BEND_UP and BEND_DOWN.",
        f"All bends 90 degrees, inside radius {s.r:g} mm.",
        "Bend lines are the middle of the bend. Up means towards the viewer.",
        f"Neutral line at K = {s.k:.3g} of the thickness (DIN 6935).",
        f"Every bend takes {s.deduction:.2f} mm off the sum of its two outside lengths.",
        "Workshops use their own K. If yours differs, unfold the STEP file with it instead.",
        "Bend one test piece first and measure it.",
    ]  # fmt: skip
    for i, n in enumerate(notes):
        fig.text(0.63, 0.87 - 0.022 * i, f"{i + 1}.  {n}", fontsize=8.5, color=INK)
    rows = [("Part", f"{part.ref}  {part.name}, flat pattern"), ("Material", part.material), ("Quantity", str(part.qty))]
    for i, (a, c) in enumerate(rows):
        fig.text(0.63, 0.155 - 0.021 * i, a, fontsize=8.5, color=PALE, weight="bold")
        fig.text(0.70, 0.155 - 0.021 * i, c, fontsize=10 if i == 0 else 9, color=INK, weight="bold" if i == 0 else "normal")
    fig.text(0.63, 0.035, "OpenWeld gantry  ·  CERN-OHL-S-2.0  ·  mm  ·  not to scale  ·  design never built or tested", fontsize=8, color=ACCENT)
    fig.add_artist(plt.Rectangle((0.015, 0.02), 0.97, 0.955, fill=False, ec=INK, lw=1))
    return fig


def write(parts, path):
    with PdfPages(path, metadata={"Title": "OpenWeld gantry drawings", "CreationDate": None}) as pdf:
        for p in parts:
            for fig in (sheet(p), flat_sheet(p)) if p.sheet else (sheet(p),):
                pdf.savefig(fig)
                plt.close(fig)
