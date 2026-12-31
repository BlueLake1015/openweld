"""Panels, door, lock, roof and fume connection for the original enclosure frame.

Machine coordinates. The frame is a 1280 x 1280 x 1750 mm box of 40 x 40 extrusion.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import cadquery as cq

from . import base
from .part import ALU, STEEL, Item, Part, box, cut, join, rod
from .sheet import Sheet

X0, X1 = -275.5167 - base.ZERO[0], 1004.4833 - base.ZERO[0]
Y0, Y1 = -232.385 + base.ZERO[1], 1047.617 + base.ZERO[1]
Z0, Z1 = -20.0 - base.ZERO[2], 1730.0 - base.ZERO[2]
MID = (835.0 - base.ZERO[2], 875.0 - base.ZERO[2])  # middle rail
SKIN = 1.0
W, H = 1278.0, 874.0  # wall panel
HALF = (Z0 + 0.5, Z0 + 0.5 + H)  # lower panels
UPPER = (Z0 + H + 1.5, Z0 + 2 * H + 1.5)

WALL_HOLES = [(x, z) for x in (9, 261, 513, 765, 1017, 1269) for z in (9.5, 864.5)]
WALL_HOLES += [(x, z) for x in (9, 1269) for z in (294.5, 579.5)]

DOOR_X = (X0 + 41.5, X1 - 2.5)
WINDOW = (0.0, 150.0, 520.0, 500.0)  # x0, z0, x1, z1
HINGES = [-110.0, 235.0, 580.0]
LOCK_Z = (330.0, 510.0)  # switch body on the inside of the right upright

GROMMET = (265.0, 280.0)  # torch cable comes in above the work
FUME = (265.0, 780.0)
INLET = (339.0, 60.0, 939.0, 260.0)  # opening in the left lower panel, panel coordinates
TRAP_HOLES = [(319, 45), (959, 45), (319, 275), (639, 275), (959, 275)]  # light trap to panel
TRAP_DEPTH = 60.0


def wall():
    p = box(0, 0, 0, W, SKIN, H)
    return cut(p, *[rod(5.5, (x, -1, z), (x, 3, z)) for x, z in WALL_HOLES])


def inlet_wall():
    x0, z0, x1, z1 = INLET
    p = cut(wall(), box(x0, -1, z0, x1, 3, z1))
    return cut(p, *[rod(5.5, (x, -1, z), (x, 3, z)) for x, z in TRAP_HOLES])


def baffle():
    """Light trap over the air inlet: air turns twice, arc light does not get through.

    A front, two sides and a top, each with an edge turned inwards for the screws.
    """
    x0, z0, x1, z1 = INLET
    x0, z0, x1, d = x0 - 40, z0 - 30, x1 + 40, TRAP_DEPTH
    front = cut(box(x0, -d, z0, x1, -d + 1, z1 + 30), *[box(a, -d - 1, z1 + 28, a + 2, 0, z1 + 31) for a in (x0, x1 - 2)])
    plates, bends = [front], []
    for a, b, edge in ((x0, x0 + 1, x0 + 35), (x1 - 1, x1, x1 - 35)):
        side = cut(box(a, -d, z0, b, 0, z1 + 28), box(a - 1, -2, z1 + 4, b + 1, 1, z1 + 40))
        lip = box(min(a, edge), -1, z0, max(b, edge), 0, z1 + 4)
        plates += [side, lip]
        bends += [(0, len(plates) - 2), (len(plates) - 2, len(plates) - 1)]
    plates += [box(x0 + 2, -d, z1 + 29, x1 - 2, 0, z1 + 30), box(x0 + 2, -1, z1 + 5, x1 - 2, 0, z1 + 30)]
    bends += [(0, 5), (5, 6)]
    screws = [rod(5.5, (x, -3, z), (x, 3, z)) for x, z in TRAP_HOLES]
    access = [rod(16, (x, -d - 2, z), (x, -d + 3, z)) for x, z in TRAP_HOLES if z > z1]
    return Sheet(1, 1, plates, bends, screws + access)


def door_skin():
    x0, x1 = DOOR_X
    p = box(x0, Y0 - SKIN, HALF[0], x1, Y0, HALF[1])
    a, b, c, d = WINDOW
    p = cut(p, box(a, Y0 - 5, b, c, Y0 + 5, d))
    holes = [(x, z) for x in (FRAME[0] + 20, 80, 440, FRAME[2] - 20) for z in (FRAME[1] + 10, FRAME[3] - 10)]
    holes += [(x, 0.0) for x in (FRAME[0] + 10, FRAME[2] - 10)] + [(x, 400.0) for x in (FRAME[0] + 10, FRAME[2] - 10)]
    p = cut(p, *[rod(5.5, (x, Y0 - 5, z), (x, Y0 + 5, z)) for x, z in holes])
    rim = [(x, z) for x in (a - 12, (a + c) / 2, c + 12) for z in (b - 12, d + 12)]
    p = cut(p, *[rod(4.5, (x, Y0 - 5, z), (x, Y0 + 5, z)) for x, z in rim])
    hinge = [(x0 + 15, z + dz) for z in HINGES for dz in (-20, 20)]
    p = cut(p, *[rod(5.5, (x, Y0 - 5, z), (x, Y0 + 5, z)) for x, z in hinge])
    key = [(KEY_X, z) for z in (KEY_Z - 7.5, KEY_Z + 7.5)]
    return cut(p, *[rod(4.5, (x, Y0 - 5, z), (x, Y0 + 5, z)) for x, z in key])


FRAME = (DOOR_X[0] + 32.0, -140.0, 800.0, 640.0)  # door stiffener outside, x0 z0 x1 z1
KEY_X = X1 - 40 - 19.5
KEY_Z = LOCK_Z[1] - 22.0


def door_frame():
    """20 x 40 extrusion behind the skin."""
    x0, z0, x1, z1 = FRAME
    y0, y1 = Y0, Y0 + 40
    return [
        box(x0, y0, z0, x1, y1, z0 + 20), box(x0, y0, z1 - 20, x1, y1, z1),
        box(x0, y0, z0 + 20, x0 + 20, y1, z1 - 20), box(x1 - 20, y0, z0 + 20, x1, y1, z1 - 20),
    ]


def window_rim():
    a, b, c, d = WINDOW
    y = Y0 + 3.0
    p = cut(box(a - 24, y, b - 24, c + 24, y + 2, d + 24), box(a, y - 1, b, c, y + 3, d))
    rim = [(x, z) for x in (a - 12, (a + c) / 2, c + 12) for z in (b - 12, d + 12)]
    return cut(p, *[rod(4.5, (x, y - 1, z), (x, y + 3, z)) for x, z in rim])


def roof():
    p = box(X0 + 1, Y0 + 1, Z1, X1 - 1, Y1 - 1, Z1 + 1.5)
    p = cut(p, rod(60, (*GROMMET, Z1 - 1), (*GROMMET, Z1 + 3)), rod(152, (*FUME, Z1 - 1), (*FUME, Z1 + 3)))
    edge = [(X0 + x, Y0 + y) for x in (10, 325, 640, 955, 1270) for y in (10, 1270)]
    edge += [(X0 + x, Y0 + y) for x in (10, 1270) for y in (325, 640, 955)]
    return cut(p, *[rod(5.5, (x, y, Z1 - 1), (x, y, Z1 + 3)) for x, y in edge])


def feeder_rails():
    """Two 40 x 40 extrusions across the roof carry the wire feeder."""
    return [box(x - 20, Y0, Z1 + 1.5, x + 20, Y1, Z1 + 41.5) for x in (GROMMET[0] - 170, GROMMET[0] + 170)]


def wall_items():
    lower, upper = HALF[0], UPPER[0]
    flat = wall()
    back = [flat.translate((X0 + 1, Y1, z)) for z in (lower, upper)]
    front = flat.translate((X0 + 1, Y0 - SKIN, upper))
    side = flat.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90)  # now spans Y, thickness towards -X
    right = side.translate((X1 + SKIN, Y0 + 1, upper))  # the lower one has the cable entries, see mounts.py
    left = side.translate((X0, Y0 + 1, upper))
    shapes = [*back, front, right, left]
    for i, s in enumerate(shapes):
        yield Item(f"G01-{i + 1}", s, "fixed", "lightsteelblue")

    def on_left(s):
        return s.rotate(cq.Vector(), cq.Vector(0, 0, 1), -90).translate((X0 - SKIN, Y0 + 1 + W, lower))

    yield Item("G02", on_left(inlet_wall()), "fixed", "lightsteelblue")
    yield Item("G03", on_left(baffle().solid()), "fixed", "steelblue")


def parts() -> list[Part]:
    laser = "Laser cut"
    coat = "Deburr, powder coat matt dark grey on both sides"
    return [
        Part("G01", "Wall panel", wall(), STEEL, laser, qty=5, flat=True, finish=coat),
        Part("G02", "Wall panel with air inlet", inlet_wall(), STEEL, laser, flat=True, finish=coat),
        Part("G03", "Inlet light trap", baffle().solid(), STEEL, "Laser cut and bend", finish=coat, sheet=baffle(),
             notes=("Open at the bottom. Mount outside, over the opening in G02",
                    "Close the four corner gaps with weld or black sealant: no light may pass",
                    "The three 16 mm holes are for the screwdriver. Plug them afterwards")),
        Part("G04", "Door skin", door_skin(), STEEL, laser, flat=True, finish=coat),
        Part("G05", "Window rim", window_rim(), ALU, laser, face="+y", flat=True,
             notes=("Clamps the welding filter pane 556 x 386 x 3 against the door skin",)),
        Part("G06", "Roof", roof(), STEEL, laser, face="+z", flat=True, finish=coat,
             notes=("Can be split in two along X if the sheet is hard to get",)),
    ]


def items() -> list[Item]:
    mass = {p.ref: p.mass_kg for p in parts()}
    out = list(wall_items())
    for it in out:
        it.kg = mass[it.ref.split("-")[0]]
    out += [
        Item("G04", door_skin(), "fixed", "cornflowerblue", mass["G04"]),
        Item("G05", window_rim(), "fixed", "lightgray", mass["G05"]),
        Item("G06", roof(), "fixed", "lightsteelblue", mass["G06"]),
    ]
    out += [Item(f"door rail {i + 1}", s, "fixed", "gray", 0.6, False) for i, s in enumerate(door_frame())]
    out += [Item(f"feeder rail {i + 1}", s, "fixed", "gray", 1.6, False) for i, s in enumerate(feeder_rails())]
    a, b, c, d = WINDOW
    pane = cut(box(a - 18, Y0, b - 18, c + 18, Y0 + 3, d + 18),
               *[rod(4.5, (x, Y0 - 1, z), (x, Y0 + 4, z)) for x in (a - 12, (a + c) / 2, c + 12) for z in (b - 12, d + 12)])
    out.append(Item("filter pane", pane, "fixed", "olivedrab", 0.7, False))
    x = X1 - 40
    out.append(Item("door lock", box(x - 39, Y0 + 1, LOCK_Z[0], x, Y0 + 40, LOCK_Z[1]), "fixed", "firebrick", 0.6, False))
    for i, z in enumerate(HINGES):
        # Shim the frame side by the thickness of the door skin.
        hinge = join(box(X0 + 10, Y0 - 5, z - 30, X0 + 72, Y0 - 1.05, z + 30), rod(8, (X0 + 41, Y0 - 7, z - 30), (X0 + 41, Y0 - 7, z + 30)))
        out.append(Item(f"hinge {i + 1}", hinge, "fixed", "gray", 0.1, False))
    return out
