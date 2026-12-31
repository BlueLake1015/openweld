"""Where the electrical items sit: cabinet, emergency stop, stack light, switches, cable entries.

The strips and bars use screws that already hold the panels to the frame, so the frame
and the other panels need no new holes. Machine coordinates. The floor is at guard.Z0.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import cadquery as cq

from . import guard
from .guard import HALF, INLET, SKIN, TRAP_HOLES, UPPER, W, X0, X1, Y0, Z1
from .part import STEEL, Item, Part, box, cut, join, rod, slab

SPACER = 60.0  # inlet deflector to panel

# Cabinet: bought wall box on two bars, under the eaves of the right wall.
CABINET = {"wide": 600.0, "high": 800.0, "deep": 250.0, "kg": 60.0}
BAR_Y = [Y0 + 1 + x for x in (261, 765)]  # panel screws the bars replace
BAR = (60.0, 8.0, HALF[0] + 852, UPPER[0] + 877)  # width, thickness, z from, z to
CABINET_Y = sum(BAR_Y) / 2
CABINET_Z = UPPER[0] + 18
CABINET_X = X1 + SKIN + BAR[1]

# Cable entries in the right lower panel, below the cabinet, and the welding return behind them.
ENTRY_Z = 600.0
ENTRY_Y = {"signals": CABINET_Y + 100, "power": CABINET_Y - 100}
ENTRY = (112.0, 36.0)  # cut-out of a split frame in the usual 24-pole size
RETURN = (790.0, 100.0)  # y and z of the hole for the welding return cable

# Strip: a row of slots near one edge fits panel screws 245 to 320 mm apart.
STRIP = (90.0, 345.0, 3.0)
STOP_Z = UPPER[0] + (294.5 + 579.5) / 2  # clear of the door, 1.3 m above the floor
LIGHT_Y = Y0 + (10 + 325) / 2
SWITCH_X = X0 + (955 + 1270) / 2


def slot(axis, at, width, length, lo, hi):
    """Slot along the second in-plane direction."""
    a, b = at
    h = (length - width) / 2
    pts = [(a - width / 2, b - h), (a + width / 2, b - h), (a + width / 2, b + h), (a - width / 2, b + h)]
    ends = [rod(width, *[{"y": (a, v, b + s * h), "x": (v, a, b + s * h), "z": (a, b + s * h, v)}[axis] for v in (lo, hi)]) for s in (-1, 1)]
    return join(slab(pts, axis, lo, hi), *ends)


def strip():
    """Lying in X-Z like the front wall. The row of slots is 10 mm from the right edge."""
    w, h, t = STRIP
    p = box(0, 0, 0, w, t, h)
    tools = [slot("y", (w - 10, h / 2 + s * 141.5), 5.5, 38, -1, t + 1) for s in (-1, 1)]
    tools += [slot("y", (x, h / 2), 5.5, 75, -1, t + 1) for x in (28, 62)]
    return cut(p, *tools, rod(22, (45, -1, h / 2), (45, t + 1, h / 2)))


def cabinet_bar():
    w, t, z0, z1 = BAR
    p = box(0, -w / 2, z0, t, w / 2, z1)
    own = [HALF[0] + 864.5, UPPER[0] + 9.5, UPPER[0] + 864.5]
    p = cut(p, *[rod(5.5, (-1, 0, z), (t + 1, 0, z)) for z in own])
    return cut(p, *[rod(6.8, (-1, 0, z), (t + 1, 0, z)) for z in cabinet_holes()])


def cabinet_holes():
    return [CABINET_Z + 40, CABINET_Z + CABINET["high"] - 40]


def entry_wall():
    """Right lower panel, in the frame of guard.wall()."""
    p = guard.wall()
    tools = []
    for y in ENTRY_Y.values():
        x, z = y - Y0 - 1, ENTRY_Z - HALF[0]
        tools.append(box(x - ENTRY[0] / 2, -1, z - ENTRY[1] / 2, x + ENTRY[0] / 2, 3, z + ENTRY[1] / 2))
        tools += [rod(5.5, (x + dx, -1, z + dz), (x + dx, 3, z + dz)) for dx in (-65, 65) for dz in (-16, 16)]
    x, z = RETURN[0] - Y0 - 1, RETURN[1] - HALF[0]
    tools.append(rod(30, (x, -1, z), (x, 3, z)))
    tools += [rod(4.5, (x + dx, -1, z), (x + dx, 3, z)) for dx in (-24, 24)]
    return cut(p, *tools)


def deflector():
    """Stands 60 mm inside the air inlet and turns the air along the wall, away from the arc."""
    x0, z0, x1, z1 = INLET
    p = box(x0 - 40, 0, z0 - 30, x1 + 40, SKIN, z1 + 30)
    return cut(p, *[rod(5.5, (x, -1, z), (x, 2, z)) for x, z in TRAP_HOLES])


def parts() -> list[Part]:
    laser = "Laser cut"
    coat = "Deburr, powder coat matt dark grey on both sides"
    return [
        Part("G07", "Wall panel with cable entries", entry_wall(), STEEL, laser, flat=True, finish=coat,
             notes=("Two cut-outs 112 x 36 for split cable entry frames in the 24-pole size",
                    "Hole 30 mm for the welding return cable. Its two screw holes: to suit the current sensor")),
        Part("G08", "Mounting strip", strip(), STEEL, laser, qty=3, flat=True, finish=coat,
             notes=("Two slots 5.5 x 38, 10 mm from the edge, 283 apart. They fit panel screws 245 to 320 apart",
                    "Slots 5.5 x 75 in the middle, 34 apart, for the item",
                    "For the emergency stop, the stack light and the two switches on the roof",
                    "Drill further holes to suit the item")),
        Part("G09", "Cabinet bar", cabinet_bar(), STEEL, "Saw and drill flat bar 60 x 8", qty=2, face="-x", finish="Deburr, paint",
             notes=("Use it as the template for the four holes in the back of the cabinet",)),
        Part("G10", "Inlet deflector", deflector(), STEEL, laser, flat=True, finish=coat,
             notes=("On five M5 spacers, 60 mm long, inside the air inlet",)),
    ]


def items() -> list[Item]:
    mass = {p.ref: p.mass_kg for p in parts()}
    dark, blue = "slategray", "steelblue"
    side = entry_wall().rotate(cq.Vector(), cq.Vector(0, 0, 1), 90)
    out = [Item("G07", side.translate((X1 + SKIN, Y0 + 1, HALF[0])), "fixed", "lightsteelblue", mass["G07"])]
    out += [Item(f"G09-{i + 1}", cabinet_bar().translate((X1 + SKIN, y, 0)), "fixed", dark, mass["G09"]) for i, y in enumerate(BAR_Y)]

    def on_left(s):
        return s.rotate(cq.Vector(), cq.Vector(0, 0, 1), -90).translate((X0 - SKIN, Y0 + 1 + W, HALF[0]))

    out.append(Item("G10", on_left(deflector().translate((0, SKIN + SPACER, 0))), "fixed", blue, mass["G10"]))
    for i, (x, z) in enumerate(TRAP_HOLES):
        out.append(Item(f"inlet spacer {i + 1}", on_left(rod(8, (x, SKIN, z), (x, SKIN + SPACER, z))), "fixed", "gray", 0.02, False))

    w, h, t = STRIP
    front, roof = Y0 - SKIN, Z1 + 1.5
    x = X1 - w + 0.5  # slots over the panel screws, 10 mm from the corner
    lying = strip().rotate(cq.Vector(), cq.Vector(1, 0, 0), 90)  # now spans X and -Y, thickness upwards
    out.append(Item("G08-1", strip().translate((x, front - t, STOP_Z - h / 2)), "fixed", blue, mass["G08"]))
    out.append(Item("G08-2", lying.translate((x, LIGHT_Y + h / 2, roof)), "fixed", blue, mass["G08"]))
    rear = lying.rotate(cq.Vector(), cq.Vector(0, 0, 1), 90)
    b = rear.BoundingBox()
    out.append(Item("G08-3", rear.translate((SWITCH_X - (b.xmin + b.xmax) / 2, Y0 + 1280 - w - b.ymin, roof - b.zmin)), "fixed", blue, mass["G08"]))

    # Bought items as simple envelopes.
    c = CABINET
    y0, z0 = CABINET_Y - c["wide"] / 2, CABINET_Z
    face = CABINET_X + c["deep"]
    out.append(Item("cabinet", box(CABINET_X, y0, z0, face, y0 + c["wide"], z0 + c["high"]), "fixed", "gainsboro", c["kg"], False))
    # Operator panel in the cabinet door, about 1.4 m above the floor.
    for name, dy, dz, d, color in (("main switch", 130, 700, 65, "black"), ("emergency stop", 300, 600, 40, "red"), ("reset button", 180, 600, 30, "royalblue"),
                                   ("key switch", 420, 600, 30, "gray"), ("unlock button", 420, 700, 30, "gold")):  # fmt: skip
        a = (face, y0 + dy, z0 + dz)
        out.append(Item(f"cabinet {name}", rod(d, a, (a[0] + 30, *a[1:])), "fixed", color, 0.05, False))
    x_mid = x + 45
    y = front - t
    out.append(Item("stop box", box(x_mid - 37.5, y - 60, STOP_Z - 37.5, x_mid + 37.5, y, STOP_Z + 37.5), "fixed", "gold", 0.3, False))
    out.append(Item("stop button", rod(40, (x_mid, y - 60, STOP_Z), (x_mid, y - 85, STOP_Z)), "fixed", "red", 0.05, False))
    z = roof + t
    out.append(Item("stack light base", rod(70, (x_mid, LIGHT_Y, z), (x_mid, LIGHT_Y, z + 90)), "fixed", "gray30", 0.3, False))
    for i, color in enumerate(("blue", "limegreen", "orange", "red")):
        a = z + 90 + 52.5 * i
        out.append(Item(f"stack light {color}", rod(68, (x_mid, LIGHT_Y, a), (x_mid, LIGHT_Y, a + 52)), "fixed", color, 0.1, False))
    ys = Y0 + 1280 - 50
    out.append(Item("airflow switch", box(SWITCH_X - 75, ys - 28, z, SWITCH_X - 15, ys + 32, z + 45), "fixed", "teal", 0.15, False))
    out.append(Item("gas pressure switch", box(SWITCH_X + 25, ys - 15, z, SWITCH_X + 55, ys + 15, z + 60), "fixed", "teal", 0.1, False))
    for name, y in ENTRY_Y.items():
        frame = cut(box(X1 + SKIN, y - 73.5, ENTRY_Z - 29, X1 + SKIN + 17, y + 73.5, ENTRY_Z + 29), box(X1, y - 50, ENTRY_Z - 14, X1 + 30, y + 50, ENTRY_Z + 14))
        out.append(Item(f"cable entry {name}", frame, "fixed", "black", 0.1, False))
    y, z = RETURN
    block = cut(box(X1 + SKIN, y - 30, z - 20, X1 + SKIN + 30, y + 30, z + 20), rod(20, (X1, y, z), (X1 + 40, y, z)))
    out.append(Item("current sensor", block, "fixed", "teal", 0.1, False))
    # Feeder size is a guess: the model is not chosen yet.
    top = Z1 + 41.5
    out.append(Item("wire feeder", box(-40, -300, top, 560, -50, top + 400), "fixed", "darkgoldenrod", 18.0, False))
    return out
