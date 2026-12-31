"""Small helpers shared by all part files."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from dataclasses import dataclass, field

import cadquery as cq
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

ALU = "Aluminium EN AW-6082 T6"
ALU_SHEET = "Aluminium EN AW-5754 H22"
STEEL = "Steel S235JR"
STAINLESS = "Stainless steel 1.4301"
G10 = "Glass-epoxy EP GC 202 (G10 / FR-4)"
COPPER = "Copper Cu-ETP"
DENSITY = {ALU: 2.70, ALU_SHEET: 2.67, STEEL: 7.85, STAINLESS: 7.90, G10: 1.85, COPPER: 8.93}  # g/cm3

# Drill sizes that stand for a tapped hole. Clearance holes use other sizes.
TAPPED = {2.5: "M3", 3.3: "M4", 4.2: "M5", 5.0: "M6", 6.8: "M8", 8.5: "M10"}
CLEAR = {3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 11.0}
TAP = {3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5}


@dataclass
class Part:
    """One part to make. `solid` is in the frame of the assembly it belongs to."""

    ref: str
    name: str
    solid: cq.Solid
    material: str
    process: str
    qty: int = 1
    face: str = "-y"  # direction the drawing looks at: the side with most features
    finish: str = "Deburr all edges 0.3 mm"
    notes: tuple[str, ...] = ()
    flat: bool = False  # also export a DXF outline for cutting
    fits: dict = field(default_factory=dict)  # drawing text for special diameters
    sheet: object = None  # sheet.Sheet of a bent part: gives the flat pattern

    @property
    def mass_kg(self) -> float:
        return self.solid.Volume() * DENSITY[self.material] * 1e-6


@dataclass
class Item:
    """Something placed in the machine. Bought parts are simplified envelopes."""

    ref: str
    shape: cq.Shape
    group: str  # "fixed", "Y", "XY" or "XYZ": which axes carry it
    color: str = "steelblue"
    kg: float | None = None
    made: bool = True


def box(x0, y0, z0, x1, y1, z1) -> cq.Solid:
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def rod(d, a, b) -> cq.Solid:
    """Cylinder of diameter d from point a to point b."""
    a, b = cq.Vector(*a), cq.Vector(*b)
    return cq.Solid.makeCylinder(d / 2, (b - a).Length, a, (b - a).normalized())


def slab(points, axis: str, lo: float, hi: float) -> cq.Solid:
    """Plate with the given outline. axis is its thickness direction."""
    if axis == "z":
        pts = [cq.Vector(a, b, lo) for a, b in points]
    elif axis == "y":
        pts = [cq.Vector(a, lo, b) for a, b in points]
    else:
        pts = [cq.Vector(lo, a, b) for a, b in points]
    wire = cq.Wire.makePolygon(pts, close=True)
    direction = {"x": (hi - lo, 0, 0), "y": (0, hi - lo, 0), "z": (0, 0, hi - lo)}[axis]
    return cq.Solid.extrudeLinear(wire, [], cq.Vector(*direction))


def cut(solid, *tools):
    for t in tools:
        solid = solid.cut(t)
    out = solid.clean()
    return out.Solids()[0] if len(out.Solids()) == 1 else out


def join(first, *rest) -> cq.Solid:
    for s in rest:
        first = first.fuse(s)
    return first.clean().Solids()[0]


def bounds(shape) -> tuple:
    b = Bnd_Box()
    BRepBndLib.Add_s(shape.wrapped, b, False)
    b.SetGap(0)
    return b.Get()


def boxes_touch(a, b, gap=0.0) -> bool:
    return all(a[i + 3] + gap > b[i] + 1e-4 and b[i + 3] + gap > a[i] + 1e-4 for i in range(3))
