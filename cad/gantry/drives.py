"""Motors, travel stops, cable chains and feet for the original Arc One frame.

All shapes are in machine coordinates. Moving ones are given with the wire tip at
machine zero and carried by their group.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math

import cadquery as cq

from openweld.machine import load_machine

from . import base
from .part import ALU, STEEL, Item, Part, bounds, box, cut, join, rod

MOTOR = {"frame": 57.3, "body": 81.0, "shaft": 21.0, "kg": 0.83}
BRAKE_BODY = 122.0  # motor with brake, estimated from the brake versions of the same series
BRAKE_MOTOR_KG = 1.3
OVERTRAVEL = 5.0  # from the software limit to the hard stop
COLLAR = (18.0, 9.0)  # clamp collar outside diameter and width on the 8 mm screws

# Mounting face centre (source file X, up, Z) and direction from the motor to the screw.
FACES = {
    "X": ((-65.35, 682.5, -458.523), (1, 0, 0), "Y"),
    "Y left": ((-25.35, 615.5, -957.35), (0, 0, 1), "fixed"),
    "Y right": ((749.35, 615.5, -957.35), (0, 0, 1), "fixed"),
    "Z": ((203.375, 1248.833, -428.523), (0, -1, 0), "XYZ"),
}
NUTS = {"X": (786, 523), "Y left": (573, 46), "Y right": (574, 53), "Z": (1020, 826)}


def motor(length):
    """Body behind z = 0, shaft in front, turned 45 degrees like the original mounts."""
    f = MOTOR["frame"] / 2
    body = box(-f, -f, -length, f, f, 0).intersect(rod(76, (0, 0, -length), (0, 0, 0)))
    h = 47.14 / 2
    c = f - 10.5  # corner recesses for the nuts, behind a 5 mm flange
    for x0, x1 in ((-f - 1, -c), (c, f + 1)):
        body = cut(body, box(x0, -f - 1, -length - 1, x1, -c, -4.8), box(x0, c, -length - 1, x1, f + 1, -4.8))
    body = cut(body, *[rod(5.2, (x, y, -length - 1), (x, y, 1)) for x in (-h, h) for y in (-h, h)])
    body = body.rotate(cq.Vector(), cq.Vector(0, 0, 1), 45)
    return join(body.Solids()[0], rod(38.1, (0, 0, 0), (0, 0, 1.6)), rod(8, (0, 0, 0), (0, 0, MOTOR["shaft"])))


def at_zero(shape, group):
    """From the source pose to the wire tip at machine zero."""
    return shape.translate(base.shift(group, (0, 0, 0)))


def coupling():
    """Clamp coupling 8 x 8 mm, 25 long, where the original 6.35 x 8 mm one sits."""
    return cut(rod(20, (0, 0, 8.1), (0, 0, 33.1)), rod(8.05, (0, 0, 8), (0, 0, 34)))


def on_face(shape, name):
    """Place a motor-side shape on its mounting face. Machine coordinates at zero."""
    origin, way, group = FACES[name]
    if way[0]:
        shape = shape.rotate(cq.Vector(), cq.Vector(0, 1, 0), 90)
    elif way[1]:
        shape = shape.rotate(cq.Vector(), cq.Vector(1, 0, 0), 90)
    return at_zero(base.to_machine(shape.translate(cq.Vector(*origin))), group)


def motors():
    for name, (_, _, group) in FACES.items():
        z = name == "Z"
        body = on_face(motor(BRAKE_BODY if z else MOTOR["body"]), name)
        color, kg = ("darkorange", BRAKE_MOTOR_KG) if z else ("gray30", MOTOR["kg"])
        yield Item(f"motor {name}" + (" with brake" if z else ""), body, group, color, kg, False)
        yield Item(f"coupling {name}", on_face(coupling(), name), group, "lightgray", 0.02, False)


def stops():
    """Clamp collars on the screws. The nut runs into them just outside the software limits."""
    axes = load_machine().axes
    solids = base.solids()
    for name, (nut_id, screw_id) in NUTS.items():
        axis = name[0]
        k = "XYZ".index(axis)
        nut, nut_group = solids[nut_id]
        screw, screw_group = solids[screw_id]
        n, s = bounds(at_zero(nut, nut_group)), bounds(at_zero(screw, screw_group))
        centre = [(s[i] + s[i + 3]) / 2 for i in range(3)]
        lo, hi = axes[axis].min - OVERTRAVEL, axes[axis].max + OVERTRAVEL
        # On Z the screw moves and the nut stands still, so the order is reversed.
        ends = (n[k] - hi, n[k + 3] - lo) if axis == "Z" else (n[k] + lo, n[k + 3] + hi)
        for end, face, sign in (("low", ends[0], -1), ("high", ends[1], 1)):
            a, b = list(centre), list(centre)
            a[k], b[k] = face, face + sign * COLLAR[1]
            if not s[k] < min(a[k], b[k]) < max(a[k], b[k]) < s[k + 3]:
                raise ValueError(f"{name}: stop collar would be off the end of the screw")
            ring = cut(rod(COLLAR[0], a, b), rod(8.0, a, b))
            yield Item(f"stop {name} {end}", ring, screw_group, "red", 0.012, False)


# Cable chain, inner 30 x 15 mm, bend radius 48. Fits the original Arc One brackets.
CHAIN = {"radius": 48.0, "height": 23.0, "width": 40.0}


def loop(fixed, moving, length, low, side0, side1, axis):
    """Side view of a chain: lower run from `fixed`, bend, upper run back to `moving`."""
    r, h = CHAIN["radius"], CHAIN["height"]
    way = -1 if axis == "Y" else 1
    bend = (fixed + moving + way * (length - math.pi * r)) / 2
    top = low + 2 * r + h
    if way * (bend - fixed) < 5 or way * (bend - moving) < 5:
        raise ValueError("cable chain too short")

    def block(a, b, z0, z1):
        a, b = sorted((a, b))
        return box(a, side0, z0, b, side1, z1) if axis == "X" else box(side0, a, z0, side1, b, z1)

    centre = (low + top) / 2
    ends = [(bend, side0, centre), (bend, side1, centre)] if axis == "X" else [(side0, bend, centre), (side1, bend, centre)]
    arch = rod(2 * r + h, *ends).cut(rod(2 * r - h, *ends))
    arch = arch.intersect(block(bend, bend + way * (r + h), low, top))
    return join(block(fixed, bend, low, low + h), block(moving, bend, top - h, top), arch.Solids()[0])


def chain_lengths():
    axes = load_machine().axes
    # Half the travel, the bend and room for the first links at each end.
    return {k: 5 * round((axes[k].max / 2 + math.pi * 48 + 90) / 5) for k in "XY"}


Y_RAIL_TOP = 590.0 - base.ZERO[2]


def y_chain(y):
    """On top of the right side rail, ahead of the bridge."""
    x0 = 684.0 - base.ZERO[0]

    def moving(at):
        return base.shift("Y", (0, at, 0)).y + BRIDGE_FRONT - 8

    middle = moving(load_machine().axes["Y"].max / 2)
    return loop(middle, moving(y), chain_lengths()["Y"], Y_RAIL_TOP, x0, x0 + 40, "Y")


def x_chain(x):
    """Behind the bridge, on the original stiffener and carriage bracket. Rides on Y."""
    y0 = 491.524 + base.ZERO[1] + base.shift("Y", (0, 0, 0)).y

    def moving(at):
        return 256.87 - base.ZERO[0] + base.shift("X", (at, 0, 0)).x + 20

    middle = moving(load_machine().axes["X"].max / 2)
    return loop(middle, moving(x), chain_lengths()["X"], 682.5 - base.ZERO[2], y0, y0 + 40, "X")


BRIDGE_FRONT = 463.5 + base.ZERO[1]  # front of the X rails, at the source pose
BRIDGE_TOP = 722.5 - base.ZERO[2]


def chain_bracket():
    """Holds the moving end of the Y chain. Machine coordinates at the source pose."""
    x0 = 684.0 - base.ZERO[0]
    y0 = BRIDGE_FRONT
    p = join(
        box(x0 + 2, y0 - 38, BRIDGE_TOP, x0 + 38, y0 + 28, BRIDGE_TOP + 4),
        box(x0 + 2, y0 - 38, Y_RAIL_TOP + 119, x0 + 38, y0 - 34, BRIDGE_TOP + 4),
        box(x0 + 2, y0 - 38, Y_RAIL_TOP + 119, x0 + 38, y0 - 8, Y_RAIL_TOP + 123),
    )
    slot = y0 + 18  # centre line of the bridge extrusion
    p = cut(p, *[rod(5.5, (x0 + dx, slot, BRIDGE_TOP - 1), (x0 + dx, slot, BRIDGE_TOP + 9)) for dx in (10, 30)])
    z = Y_RAIL_TOP + 119
    return cut(p, *[rod(4.5, (x0 + dx, y0 - 21, z - 1), (x0 + dx, y0 - 21, z + 9)) for dx in (12, 28)])


def foot(x=0.0, y=0.0, side=-1, level=-203.2):
    """Angle that bolts a frame beam to the bench. side: which way it points."""
    a, b = sorted((y, y + side * 4)), sorted((y, y + side * 45))
    p = join(box(x - 20, a[0], level, x + 20, a[1], level + 40), box(x - 20, b[0], level, x + 20, b[1], level + 4))
    p = cut(p, *[rod(5.5, (x + dx, y - 9, level + 10), (x + dx, y + 9, level + 10)) for dx in (-11, 11)])
    hole = y + side * 27
    return cut(p, rod(9, (x, hole, level - 1), (x, hole, level + 5)))


def feet():
    front, back = -95.0, 905.0 - 95.0
    for x in (-215.0, 745.0):
        yield foot(x, front, -1)
        yield foot(x, back, 1)


def x_flag():
    """Trips the X home switch at X = 9. Carriage coordinates with the tip at zero."""
    x, y, z = -72.9, 154.41, 552.3  # tip of the flag, back of the chain mount, its left screw
    p = join(box(x, y, z - 9, -44, y + 2, z + 9), box(x, y, z - 9, x + 2, y + 17, z))
    return cut(p, rod(5.5, (-53, y - 1, z), (-53, y + 3, z)))


def y_spacer(x=-100.0):
    y = 178.0
    return cut(rod(20, (x, y, 529.3), (x, y + base.Y_SPACER, 529.3)), rod(5.5, (x, y - 1, 529.3), (x, y + 20, 529.3)))


def parts() -> list[Part]:
    sheet = "Laser cut and bend"
    return [
        Part("D01", "Y chain bracket", chain_bracket(), STEEL, sheet, face="+z", finish="Deburr, zinc plate",
             notes=("Two bends, inside radius 4",)),
        Part("D02", "Frame foot", foot(), STEEL, "Saw and drill, angle 45 x 45 x 4", qty=4, face="+z",
             finish="Deburr, zinc plate"),
        Part("D03", "X home flag", x_flag(), STEEL, sheet, face="+y", finish="Deburr, zinc plate",
             notes=("Inside bend radius 2",)),
        Part("D04", "Y home flag spacer", y_spacer(), ALU, "Lathe", qty=2, face="-y"),
    ]


def items() -> list[Item]:
    out = [*motors(), *stops()]
    b = parts()[0]
    out.append(Item("D01", at_zero(b.solid, "Y"), "Y", "steelblue", b.mass_kg))
    out.append(Item("D03", x_flag(), "XY", "steelblue", 0.01))
    out += [Item(f"D04-{i + 1}", y_spacer(x), "Y", "goldenrod", 0.008) for i, x in enumerate((-100.0, 630.0))]
    out += [Item(f"D02-{i + 1}", f, "fixed", "steelblue", 0.08) for i, f in enumerate(feet())]
    return out
