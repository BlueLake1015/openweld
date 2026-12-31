"""Cable chains, their brackets, and what runs in them.

Three axes need four chains, all from one series (igus 2500: 25 mm clear height, 35 mm
outside, 46 mm pitch, bend radius 75):

    Y left   signal cables and the scanner     on the left side rail
    Y right  motor and brake cables, air       on the right side rail
    X        everything for the carriage       behind the bridge
    Z        everything for the head           behind the column, above the X chain

Machine coordinates with the wire tip at machine zero. Moving parts are carried by
their group, like everywhere else in this folder.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from functools import lru_cache

import cadquery as cq
import numpy as np

from openweld.machine import load_machine

from . import base
from .part import ALU, ALU_SHEET, STEEL, Item, Part, box, cut, join, rod
from .sheet import Sheet

R, H, PITCH, CLEAR_H = 75.0, 35.0, 46.0, 25.0
WIDTH = {"Y left": (41.0, 25.0), "Y right": (41.0, 25.0), "X": (54.0, 38.0), "Z": (54.0, 38.0)}  # outside, inside
LINKS = {"Y left": 13, "Y right": 13, "X": 11, "Z": 11}
KG_M = {41.0: 0.90, 54.0: 1.00}  # catalogue order of magnitude, for the load estimate only

# Cables in each chain, in two layers with a shelf between them: (outer layer, inner layer).
# "|" is an upright divider between cables of very different kind.
FILL = {
    "Y left": (("W51", "W52", "W21"), ("W24", "W31", "W34", "W41")),
    "Y right": (("W11", "W14", "W25"), ("H01", "W61")),
    "X": (("W14", "W25", "|", "W51", "W52"), ("W24", "W34", "W41", "|", "W61", "H01")),
    "Z": (("W14", "W25", "|", "W51", "W52"), ("W24", "W41", "|", "W61", "H01")),
}
DIVIDER, SHELF = 3.0, 3.0

RAIL_TOP = 590.0 - base.ZERO[2]
BAR = 12.0  # flat bar under the Y chains: lifts them over the X switch and its flag
Y_LOW = RAIL_TOP + BAR
Y_HIGH = Y_LOW + 2 * R  # underside of the upper run
Y_SIDE = {"Y left": -98.5, "Y right": 587.0}
Y_END = 142.0  # moving end of the Y chains with the tip at Y = 0

BRIDGE_TOP = 722.5 - base.ZERO[2]
STIFFENER_TOP = 499.3
X_SIDE = 181.0  # 3 mm behind the bridge
X_END = 73.5  # moving end of the X chain with the tip at X = 0
X_HIGH = STIFFENER_TOP + 2 * R

Z_FOOT = 730.0  # lower end of the fixed leg, on the carriage
Z_LEG = 3.0  # its outer face
Z_END = 665.0  # lower end of the moving leg with the tip at Z = 0


@lru_cache(maxsize=1)
def axes_() -> dict:
    return load_machine().axes


def length(name) -> float:
    return LINKS[name] * PITCH


def u_loop(fixed, moving, total, way):
    """Where the bend of a chain is. fixed, moving: positions of its two ends."""
    bend = (fixed + moving + way * (total - math.pi * R)) / 2
    if way * (bend - fixed) < 20 or way * (bend - moving) < 20:
        raise ValueError("cable chain too short")
    return bend


def _loop(fixed, moving, total, way, place):
    """Chain as a solid. place(a0, a1, b0, b1) makes a block: a along the runs, b across the loop from the fixed run."""
    bend = u_loop(fixed, moving, total, way)
    outer, inner = place.ring(bend, R + H / 2), place.ring(bend, R - H / 2)
    arch = outer.cut(inner).intersect(place(*sorted((bend, bend + way * 2 * R)), 0, 2 * R + H))
    low, high = place(*sorted((fixed, bend)), 0, H), place(*sorted((moving, bend)), 2 * R, 2 * R + H)
    return join(low, high, arch.Solids()[0])


class Along:
    """Maps loop coordinates to the machine for a chain along Y, X or Z."""

    def __init__(self, axis, start, side, width):
        self.axis, self.start, self.side, self.width = axis, start, side, width

    def point(self, a, b, s):
        b += self.start
        return {"Y": (s, a, b), "X": (a, s, b), "Z": (b, s, a)}[self.axis]

    def __call__(self, a0, a1, b0, b1):
        p, q = self.point(a0, b0, self.side), self.point(a1, b1, self.side + self.width)
        return box(*map(min, p, q), *map(max, p, q))

    def ring(self, bend, radius):
        centre = R + H / 2
        return rod(2 * radius, self.point(bend, centre, self.side), self.point(bend, centre, self.side + self.width))


def y_chain(name, y):
    """Fixed coordinates. Lies on a side rail, ahead of the bridge."""
    middle = axes_()["Y"].max / 2 + Y_END
    return _loop(middle, y + Y_END, length(name), -1, Along("Y", Y_LOW, Y_SIDE[name], WIDTH[name][0]))


def x_chain(x):
    """Bridge coordinates. Behind the bridge, on top of its stiffener."""
    a = axes_()["X"]
    return _loop((a.min + a.max) / 2 + X_END, x + X_END, length("X"), 1, Along("X", STIFFENER_TOP, X_SIDE, WIDTH["X"][0]))


def z_chain(z):
    """Carriage coordinates. Stands behind the column, above the X chain."""
    return _loop(Z_FOOT, z + Z_END, length("Z"), 1, Along("Z", Z_LEG, X_SIDE, WIDTH["Z"][0]))


def posed(pose):
    """All chains in fixed coordinates for one wire tip position."""
    x, y, z = pose
    return {
        "Y left": y_chain("Y left", y), "Y right": y_chain("Y right", y),
        "X": x_chain(x).translate(cq.Vector(0, y, 0)), "Z": z_chain(z).translate(cq.Vector(x, y, 0)),
    }  # fmt: skip


def envelope(name, pose):
    """Box around a chain in fixed coordinates."""
    x, y, z = pose
    axis, wide = name[0], WIDTH[name][0]
    ends = {"Y": (axes_()["Y"].max / 2 + Y_END, y + Y_END), "X": ((axes_()["X"].min + axes_()["X"].max) / 2 + X_END, x + X_END), "Z": (Z_FOOT, z + Z_END)}[axis]
    way = -1 if axis == "Y" else 1
    tip = u_loop(*ends, length(name), way) + way * (R + H / 2)
    lo, hi = min(*ends, tip), max(*ends, tip)
    if axis == "Y":
        return (Y_SIDE[name], lo, Y_LOW, Y_SIDE[name] + wide, hi, Y_HIGH + H)
    if axis == "X":
        return (lo, X_SIDE + y, STIFFENER_TOP, hi, X_SIDE + y + wide, X_HIGH + H)
    return (Z_LEG + x, X_SIDE + y, lo, Z_LEG + x + 2 * R + H, X_SIDE + y + wide, hi)


def distance(name, pose, points, shrink=0.0) -> np.ndarray:
    """From points in fixed coordinates to a chain, with the wire tip at `pose`. shrink: taken off every side."""
    x, y, z = pose
    axes = axes_()
    if name[0] == "Y":
        fixed, moving, way = axes["Y"].max / 2 + Y_END, y + Y_END, -1
        a, b, s, start, side = points[:, 1], points[:, 2], points[:, 0], Y_LOW, Y_SIDE[name]
    elif name == "X":
        fixed, moving, way = (axes["X"].min + axes["X"].max) / 2 + X_END, x + X_END, 1
        a, b, s, start, side = points[:, 0], points[:, 2], points[:, 1] - y, STIFFENER_TOP, X_SIDE
    else:
        fixed, moving, way = Z_FOOT, z + Z_END, 1
        a, b, s, start, side = points[:, 2], points[:, 0] - x, points[:, 1] - y, Z_LEG, X_SIDE
    bend = u_loop(fixed, moving, length(name), way)
    across = np.maximum(0, np.maximum(side + shrink - s, s - side - WIDTH[name][0] + shrink))
    b = b - start

    def run(end, low):
        lo, hi = sorted((end, bend))
        return np.hypot(np.maximum(0, np.maximum(lo - a, a - hi)), np.maximum(0, np.maximum(low + shrink - b, b - low - H + shrink)))

    arch = np.maximum(0, abs(np.hypot(a - bend, b - R - H / 2) - R) - H / 2 + shrink)
    arch = np.where(way * (a - bend) >= 0, arch, np.inf)
    return np.hypot(np.minimum(np.minimum(run(fixed, 0), run(moving, 2 * R)), arch), across)


def ends() -> dict:
    """Middle of the opening at both ends of every chain, group of that end, and the way out."""
    axes = axes_()
    mid_y, mid_x = axes["Y"].max / 2 + Y_END, (axes["X"].min + axes["X"].max) / 2 + X_END
    out = {}
    for name in ("Y left", "Y right"):
        x = Y_SIDE[name] + WIDTH[name][0] / 2
        out[name] = (((x, mid_y, Y_LOW + H / 2), "fixed", (0, 1, 0)), ((x, Y_END, Y_HIGH + H / 2), "Y", (0, 1, 0)))
    y = X_SIDE + WIDTH["X"][0] / 2
    out["X"] = (((mid_x, y, STIFFENER_TOP + H / 2), "Y", (-1, 0, 0)), ((X_END, y, X_HIGH + H / 2), "XY", (-1, 0, 0)))
    out["Z"] = (((Z_LEG + H / 2, y, Z_FOOT), "XY", (0, 0, -1)), ((Z_LEG + 2 * R + H / 2, y, Z_END), "XYZ", (0, 0, -1)))
    return out


# ---------------------------------------------------------------- brackets
def right_bracket():
    """Moving end of the right Y chain, on the bridge top."""
    x0, x1, z = 590.0, 625.0, BRIDGE_TOP
    foot, riser, top = box(x0, 154, z, x1, 178, z + 4), box(x0, 154, z, x1, 158, Y_HIGH), box(x0, 96, Y_HIGH - 4, x1, 158, Y_HIGH)
    screws = [rod(5.5, (x, 169, z - 1), (x, 169, z + 5)) for x in (598.0, 617.0)]
    chain = [rod(6.6, (x, 118, Y_HIGH - 5), (x, 118, Y_HIGH + 1)) for x in (598.0, 617.0)]
    return Sheet(4, 4, [foot, riser, top], [(0, 1), (1, 2)], screws + chain)


def left_bracket():
    """Moving end of the left Y chain, on the stiffener behind the bridge. Reaches over the X switch."""
    x0, x1, z = -88.0, -61.0, STIFFENER_TOP
    foot, riser, top = box(x0, 180, z, x1, 216, z + 4), box(x0, 180, z, x1, 184, Y_HIGH), box(x0, 96, Y_HIGH - 4, x1, 184, Y_HIGH)
    screws = [rod(5.5, (x, 208, z - 1), (x, 208, z + 5)) for x in (-81.5, -67.5)]
    chain = [rod(6.6, (x, 118, Y_HIGH - 5), (x, 118, Y_HIGH + 1)) for x in (-81.5, -67.5)]
    return Sheet(4, 4, [foot, riser, top], [(0, 1), (1, 2)], screws + chain)


def carriage_bracket():
    """Holds the moving end of the X chain and the foot of the Z chain. Replaces the original chain mount."""
    y0, y1, back, top = 151.2, 154.2, X_SIDE + WIDTH["X"][0], X_HIGH
    face = cut(
        box(-62, y0, 543.3, 110, y1, Z_FOOT + 56),
        box(-63, y0 - 1, 561.5, 0, y1 + 1, 900), box(-1, y0 - 1, 561.5, 7, y1 + 1, 565),
        box(62, y0 - 1, 540, 111, y1 + 1, 600), box(45, y0 - 1, top, 111, y1 + 1, 900), box(40, y0 - 1, top - 8, 45, y1 + 1, 900),
    )  # fmt: skip
    shelf = box(45, y0, top - 3, 110, back, top)
    side = cut(box(0, y0, 565, 3, back, Z_FOOT + 56), box(-1, 172, 564, 4, back + 1, Z_FOOT - 4))
    y = (X_SIDE + back) / 2
    holes = [rod(5.5, (x, y0 - 1, 552.3), (x, y1 + 1, 552.3)) for x in (-53, 53)]
    holes += [rod(6.6, (92, y + d, top - 4), (92, y + d, top + 1)) for d in (-11, 11)]
    holes += [rod(6.6, (-1, y + d, Z_FOOT + 25), (4, y + d, Z_FOOT + 25)) for d in (-11, 11)]
    return Sheet(3, 3, [face, shelf, side], [(0, 1), (0, 2)], holes)


def column_arm():
    """Carries the moving end of the Z chain. On the right side of the column."""
    z0, z1, x1, back = Z_END, Z_END + 56, Z_LEG + 2 * R, X_SIDE + WIDTH["Z"][0]
    side, across, end = box(40, 83, z0, 44, 144, z1), box(40, 140, z0, x1, 144, z1), box(x1 - 4, 140, z0, x1, back, z1)
    y = (X_SIDE + back) / 2
    holes = [rod(5.5, (39, 92, z), (45, 92, z)) for z in (z0 + 10, z1 - 10)]
    holes += [rod(6.6, (x1 - 5, y + d, z0 + 25), (x1 + 1, y + d, z0 + 25)) for d in (-11, 11)]
    return Sheet(4, 4, [side, across, end], [(0, 1), (1, 2)], holes)


def bar(name="Y left"):
    """Lifts the lower run off the side rail."""
    x0 = {"Y left": -97.0, "Y right": 587.0}[name]
    p = box(x0, 5, RAIL_TOP, x0 + 35, 415, Y_LOW)
    points = [(x0 + 10, y) for y in (25.0, 210.0, 395.0)]
    chain = [(x0 + 20 + d, 360.0) for d in (-8, 8)]
    p = cut(p, *[rod(5.5, (x, y, RAIL_TOP - 1), (x, y, Y_LOW + 1)) for x, y in points])
    p = cut(p, *[rod(10, (x, y, RAIL_TOP + 6), (x, y, Y_LOW + 1)) for x, y in points])
    return cut(p, *[rod(5.0, (x, y, RAIL_TOP - 1), (x, y, Y_LOW + 1)) for x, y in chain])


SUIT = "Drill the 6.6 mm chain holes to suit the end bracket that comes with the chain"


def parts() -> list[Part]:
    how, zinc = "Laser cut and bend", "Deburr, zinc plate"

    def bent(ref, name, sheet, material=STEEL, face="+z", finish=zinc, notes=(SUIT,)):
        return Part(ref, name, sheet.solid(), material, how, face=face, finish=finish, notes=notes, sheet=sheet)

    return [
        bent("D01", "Y chain bracket, right", right_bracket()),
        bent("D05", "Carriage chain bracket", carriage_bracket(), face="+y", notes=(SUIT, "Fits the two screws of the original chain mount")),
        bent("D06", "Y chain bracket, left", left_bracket()),
        bent("D07", "Z chain arm", column_arm(), ALU_SHEET, finish="Deburr"),
        Part("D08", "Y chain bar", bar(), ALU, "Saw and drill flat bar 35 x 12", qty=2, face="+z",
             notes=("Tapped holes: to suit the end bracket of the chain",)),
    ]


def items() -> list[Item]:
    mass = {p.ref: p.mass_kg for p in parts()}
    blue = "steelblue"
    return [
        Item("D01", right_bracket().solid(), "Y", blue, mass["D01"]),
        Item("D05", carriage_bracket().solid(), "XY", blue, mass["D05"]),
        Item("D06", left_bracket().solid(), "Y", blue, mass["D06"]),
        Item("D07", column_arm().solid(), "XYZ", blue, mass["D07"]),
        Item("D08-1", bar("Y left"), "fixed", blue, mass["D08"]),
        Item("D08-2", bar("Y right"), "fixed", blue, mass["D08"]),
    ]


def carried_kg() -> dict:
    """Half of a chain rides on the part it is tied to."""
    half = {k: KG_M[WIDTH[k][0]] * length(k) / 2000 for k in LINKS}
    return {"XYZ": half["Z"], "XY": half["Z"] + half["X"], "Y": half["X"] + half["Y left"] + half["Y right"]}


# ---------------------------------------------------------------- fill
def fill_report(cables) -> list[dict]:
    """Room and bend radius of every cable. cables: {id: object with od, radius_factor}."""
    out = []
    for name, layers in FILL.items():
        inside = WIDTH[name][1]
        heights = [1.1 * max(cables[c].od for c in layer if c != "|") for layer in layers]
        row = {"chain": name, "links": LINKS[name], "length_mm": length(name), "inside_mm": [inside, CLEAR_H],
               "height_used_mm": sum(heights) + SHELF, "layers": [], "bend_factor": {}}
        for layer, height, side in zip(layers, heights, (1, -1), strict=True):
            row["layers"].append({"cables": [c for c in layer if c != "|"],
                                  "width_used_mm": sum(DIVIDER if c == "|" else 1.1 * cables[c].od for c in layer)})
            radius = R + side * (CLEAR_H / 2 - height / 2)  # outer layer lies on the outside of the bend
            for c in layer:
                if c != "|":
                    row["bend_factor"][c] = radius / cables[c].od
        area = sum(math.pi / 4 * cables[c].od ** 2 for layer in layers for c in layer if c != "|")
        row["filled"] = area / (inside * CLEAR_H)
        out.append(row)
    return out


def fill_check(cables) -> list[tuple]:
    bad = []
    for row in fill_report(cables):
        inside, high = row["inside_mm"]
        if row["height_used_mm"] > high:
            bad.append((row["chain"], "layers too high", row["height_used_mm"]))
        bad += [(row["chain"], "layer too wide", x["width_used_mm"]) for x in row["layers"] if x["width_used_mm"] > inside]
        bad += [(row["chain"], c, "bent too tightly", round(f, 1)) for c, f in row["bend_factor"].items() if f < cables[c].moving_bend]
    return bad
