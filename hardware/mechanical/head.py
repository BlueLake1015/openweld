"""Torch head: trip coupling, torch clamp, scanner bracket and splash protection.

Head coordinates: the wire tip is the origin, X along the weld, Y towards the Z
column, Z up. The torch is an ABICOR BINZEL AUT 36 KD, straight. The scanner is a
Micro-Epsilon scanCONTROL LLT30x0-25. Both use dimensions from the makers' drawings.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math

from .base import COLUMN, REACH
from .part import ALU, G10, STAINLESS, STEEL, Item, Part, box, cut, join, rod, slab
from .sheet import Sheet

STICKOUT = 15.0  # wire tip below the nozzle
TUBE = 37.0  # torch handle tube
LEAD = 60.0  # laser line in front of the wire
STANDOFF = 83.5  # scanner base above the wire tip. The middle of its range is 85 mm below its base,
# so 1.5 mm below the tip: that covers both the scan position and the root pass.

# Trip coupling: three balls in the moving half rest on three pairs of pins in the fixed half.
CENTRE = 233.0  # height of the coupling centre
BALL_CIRCLE = 40.0
BALL, PIN = 12.0, 6.0
PIN_OFFSET = 5.0  # each pin from the line through its ball
SPRING_CIRCLE = 46.0
BALLS = (90, 210, 330)
SPRINGS = (30, 150, 270)
SPRING_POCKET = 7.0
SPRING = {"wire_mm": 2.0, "coil_mm": 12.5, "turns": 4.5, "free_mm": 28.0, "set_mm": 20.0}
BASE_BOLTS = (60, 120, 240, 300)  # degrees, on the ball circle

# Layers from the torch towards the column, as Y ranges.
CLAMP = (0.5, 34.5)
MOVING = (34.5, 48.5)
FIXED = (54.0, 70.0)
PLATE = (70.0, REACH)
BRACKET = (20.0, 28.0)

SADDLE_Z = 600.0  # torch cable saddle above the wire tip

COLUMN_BOLTS = [(x, z) for x in (-30, -10, 10, 30) for z in (157, 277)]
POSTS = [(x, z) for x in (85, 150) for z in (205, 272)]
CLAMP_BOLTS = [(x, z) for x in (-20, 20) for z in (245, 281)]
CAP_BOLTS = [(x, z) for x in (-25, 25) for z in (250, 276)]
SCANNER_HOLES = [
    (LEAD - 6.5, STANDOFF + 5.5),
    (LEAD + 93.5, STANDOFF + 5.5),
    (LEAD + 93.5, STANDOFF + 77),
]
FRAME_SCREWS = [(60, 62), (135, 62)]
SPLASH_SCREWS = [(60, 112), (60, 172)]
COVER_SCREWS = [(x, y) for x in (46.5, 152) for y in (-19, 14)]


def polar(radius, degrees):
    a = math.radians(degrees)
    return radius * math.cos(a), CENTRE + radius * math.sin(a)


def through(points, d, y0, y1):
    return [rod(d, (x, y0, z), (x, y1, z)) for x, z in points]


def head_plate():
    y0, y1 = PLATE
    outline = [(-57, 145), (60, 145), (60, 190), (165, 190), (165, 288), (-57, 288)]
    p = slab(outline, "y", y0, y1)
    p = cut(p, *through(COLUMN_BOLTS, 5.5, y0, y1), *through(COLUMN_BOLTS, 10, y0, y0 + 6))
    p = cut(p, *through(POSTS, 5.0, y0, y1))
    return cut(p, *through([polar(BALL_CIRCLE, a) for a in BASE_BOLTS], 5.0, y0, y1))


def pin_line(angle, side, r0, r1, y):
    """End points of a line parallel to the ball direction, offset sideways."""
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    dx, dz = -s * side * PIN_OFFSET, c * side * PIN_OFFSET
    return ((r0 * c + dx, y, CENTRE + r0 * s + dz), (r1 * c + dx, y, CENTRE + r1 * s + dz))


def pin_slot(angle, side):
    """6 mm wide, 4 mm deep slot, open to the plate edge for the ring terminal."""
    (x0, _, z0), (x1, _, z1) = pin_line(angle, side, 28, 80, 0)
    a = math.radians(angle)
    nx, nz = -math.sin(a) * PIN / 2, math.cos(a) * PIN / 2
    pts = [(x0 + nx, z0 + nz), (x1 + nx, z1 + nz), (x1 - nx, z1 - nz), (x0 - nx, z0 - nz)]
    return slab(pts, "y", FIXED[0], FIXED[0] + 4)


def coupling_fixed():
    y0, y1 = FIXED
    p = box(-55, y0, CENTRE - 55, 55, y1, CENTRE + 55)
    bolts = [polar(BALL_CIRCLE, a) for a in BASE_BOLTS]
    rods = [polar(SPRING_CIRCLE, a) for a in SPRINGS]
    p = cut(p, *through(bolts, 6.6, y0, y1), *through(bolts, 11, y0, y0 + 7))
    p = cut(p, *through(rods, 5.5, y0, y1), *through(rods, 10, y1 - 8, y1))
    return cut(p, *[pin_slot(a, s) for a in BALLS for s in (-1, 1)])


def pin_centre_y():
    return FIXED[0] + 4 - PIN / 2


def ball_centre_y():
    """Height of a ball resting on its two pins."""
    return pin_centre_y() - math.sqrt(((BALL + PIN) / 2) ** 2 - PIN_OFFSET**2)


def coupling_moving():
    y0, y1 = MOVING
    p = box(-55, y0, CENTRE - 55, 55, y1, CENTRE + 55)
    depth = ball_centre_y() - BALL / 2  # flat bottom of the pocket
    balls = [polar(BALL_CIRCLE, a) for a in BALLS]
    p = cut(p, *through(balls, BALL, depth, y1))
    springs = [polar(SPRING_CIRCLE, a) for a in SPRINGS]
    p = cut(p, *through(springs, 13, y0, y1), *through(springs, 18, y0, y0 + SPRING_POCKET))
    return cut(p, *through(CLAMP_BOLTS, 6.6, y0, y1), *through(CLAMP_BOLTS, 11, y1 - 7, y1))


def clamp_rear():
    p = box(-31, CLAMP[0], 238, 31, CLAMP[1], 288)
    p = cut(p, rod(TUBE, (0, 0, 230), (0, 0, 300)))
    p = cut(p, *through(CLAMP_BOLTS, 5.0, CLAMP[1] - 14, CLAMP[1]))
    return cut(p, *through(CAP_BOLTS, 5.0, CLAMP[0], CLAMP[0] + 18))


def clamp_cap():
    p = box(-31, -30.5, 238, 31, -CLAMP[0], 288)
    p = cut(p, rod(TUBE, (0, 0, 230), (0, 0, 300)))
    p = cut(p, *through(CAP_BOLTS, 6.6, -30.5, -CLAMP[0]))
    return cut(p, *through(CAP_BOLTS, 11, -30.5, -22.5))


def post():
    x, z = POSTS[0]
    return cut(rod(16, (x, BRACKET[1], z), (x, PLATE[0], z)), rod(6.6, (x, 0, z), (x, 80, z)))


def scanner_bracket():
    y0, y1 = BRACKET
    outline = [(46, 56), (164, 56), (164, 285), (68, 285), (68, 190), (46, 190)]
    p = cut(slab(outline, "y", y0, y1), box(66, y0, 106, 142, y1, 152))
    p = cut(p, *through(SCANNER_HOLES, 5.5, y0, y1), *through(SCANNER_HOLES[:2], 8, y0, y0 + 1.9))
    p = cut(p, *through(POSTS, 6.6, y0, y1), *through(FRAME_SCREWS, 4.5, y0, y1))
    return cut(p, *through(SPLASH_SCREWS, 3.3, y0, y1))


APERTURE = (56, -14, 140, 14)


def window_frame():
    x0, y0, x1, y1 = APERTURE
    p = cut(box(42.5, -24, 58, 157, 20, 68), box(x0, y0, 50, x1, y1, 70))
    p = cut(p, box(52, -24, 65.7, 146.4, 17, 68))  # the pane slides in from the front
    p = cut(p, *[rod(3.3, (x, 14.5, z), (x, 20, z)) for x, z in FRAME_SCREWS])
    # Air enters at the front and blows across the lower side of the pane.
    p = cut(p, rod(3, (50, -24, 61.5), (50, 13, 61.5)), rod(4.2, (50, -24, 61.5), (50, -16, 61.5)))
    p = cut(p, *[rod(1, (50, y, 61.5), (57, y, 61.5)) for y in (-12, -7.2, -2.4, 2.4, 7.2, 12)])
    return cut(p, *[rod(2.5, (x, y, 60.5), (x, y, 68)) for x, y in COVER_SCREWS])


def window_cover():
    x0, y0, x1, y1 = APERTURE
    p = cut(box(42.5, -24, 68, 157, 20, 69.5), box(x0, y0, 60, x1, y1, 70))
    return cut(p, *[rod(3.4, (x, y, 60), (x, y, 70)) for x, y in COVER_SCREWS])


def splash_plate():
    """1.5 mm sheet, bent once. Folds around the bracket edge."""
    face = join(box(40, -18, 22, 41.5, 18, 60), box(40, -26, 60, 41.5, 26, 180), box(40, 26, 105, 41.5, 29.5, 180))
    return Sheet(1.5, 1.5, [face, box(40, 28, 105, 72, 29.5, 180)], [(0, 1)], through(SPLASH_SCREWS, 4.5, 27, 30))


def cable_saddle():
    """Carries the torch cable so its weight does not load the trip coupling."""
    z = SADDLE_Z
    base = box(-38, REACH - 4, z - 25, 38, REACH, z + 25)
    base = cut(base, *[box(a, REACH - 5, z + 16, b, REACH + 1, z + 26) for a, b in ((-39, -32), (32, 39))])
    arm = box(-32, -30, z + 21, 32, REACH, z + 25)
    notch = [rod(30, (0, 0, z), (0, 0, z + 30)), box(-15, -31, z, 15, 0, z + 30)]
    bolts = through([(x, y) for x in (-30, 30) for y in (z - 12, z + 8)], 5.5, REACH - 4, REACH)
    return Sheet(4, 4, [base, arm], [(0, 1)], [*notch, *bolts, *[rod(5.5, (x, -12, z), (x, -12, z + 30)) for x in (-24, 24)]])


def parts() -> list[Part]:
    mill, sheet = "CNC mill", "Laser cut and bend"
    return [
        Part("H01", "Head plate", head_plate(), ALU, mill, flat=True,
             notes=("Counterbores 6 deep for M5 cap screws, 8 places", "Flatness 0.1 on both faces")),
        Part("H02", "Trip coupling, fixed half", coupling_fixed(), G10, mill,
             notes=("Must stay an insulator: no metal plating, no graphite lubricant",
                    "Bond six pins 6 m6 x 24 (ISO 8735, M4 thread outwards) into the slots",
                    "Slots 4 deep +0.05/0. All six pins at equal height within 0.05",
                    "Dust from this material is harmful. Machine it wet or with extraction")),
        Part("H03", "Trip coupling, moving half", coupling_moving(), G10, mill, face="+y",
             fits={12.0: "⌀12 H7 for the ball,"},
             notes=("Bond three bearing-steel balls 12 mm into the pockets",
                    "Pocket depth equal within 0.05", "Dust from this material is harmful")),
        Part("H04", "Torch clamp, rear half", clamp_rear(), ALU, mill, face="+y",
             notes=("Bore the 37 mm hole with H04 and H05 bolted together over a 1 mm shim",
                    "Measure the torch tube first and bore to suit", "Keep the two halves as a pair")),
        Part("H05", "Torch clamp, front half", clamp_cap(), ALU, mill, notes=("Machine together with H04",)),
        Part("H06", "Scanner bracket", scanner_bracket(), ALU, mill, flat=True,
             fits={8.0: "⌀8 H7"},
             notes=("Two 8 H7 recesses hold the scanner's centring rings", "Flatness 0.05 on the scanner side")),
        Part("H07", "Bracket post", post(), ALU, "Lathe", qty=4, notes=("All four equal in length within 0.02",)),
        Part("H08", "Window frame", window_frame(), ALU, mill, face="+z",
             notes=("Pocket for the pane 2.3 deep, open at the front",
                    "Air: M5 port, 3 mm channel, six 1 mm jets below the pane")),
        Part("H09", "Window cover", window_cover(), STAINLESS, "Laser cut", face="+z", flat=True,
             notes=("Countersink the four holes for M3",)),
        Part("H10", "Splash plate", splash_plate().solid(), STAINLESS, sheet, face="-x", sheet=splash_plate()),
        Part("H11", "Torch cable saddle", cable_saddle().solid(), STEEL, sheet, face="+z",
             finish="Deburr, zinc plate", sheet=cable_saddle()),
    ]


def torch():
    """Outline of the bought torch. Lengths above the handle tube are estimates."""
    z = STICKOUT
    shapes = [
        rod(28, (0, 0, z), (0, 0, z + 82)),
        rod(18, (0, 0, z + 82), (0, 0, z + 185)),
        rod(38, (0, 0, z + 185), (0, 0, z + 220)),
        rod(TUBE, (0, 0, z + 220), (0, 0, z + 330)),
        rod(32, (0, 0, z + 330), (0, 0, z + 450)),
        rod(26, (0, 0, z + 450), (0, 0, 700)),
    ]
    return join(*shapes)


def scanner():
    """Outline from the maker's drawing: 112 x 40 mm body, connectors on top."""
    x, z = LEAD, STANDOFF
    body = box(x - 12.5, -20, z, x + 99.5, 20, z + 94.5)
    lip = box(x + 84, -20, z - 12, x + 99.5, 20, z)
    plugs = [rod(16, (x + dx, 0, z + 94.5), (x + dx, 0, z + 150)) for dx in (4.5, 33.5)]
    holes = [rod(5, (a, -21, b), (a, 21, b)) for a, b in SCANNER_HOLES]
    return cut(join(body, lip, *plugs), *holes)


def items() -> list[Item]:
    """Everything on the head, in head coordinates."""
    out = [Item(p.ref, p.solid, "XYZ", "steelblue", p.mass_kg) for p in parts() if p.ref != "H07"]
    first = POSTS[0]
    solid = post()
    for i, (x, z) in enumerate(POSTS):
        moved = solid.translate((x - first[0], 0, z - first[1]))
        out.append(Item(f"H07-{i + 1}", moved, "XYZ", "goldenrod", solid.Volume() * 2.7e-6))
    colors = {"H02": "darkkhaki", "H03": "khaki", "H10": "lightgray", "H09": "lightgray"}
    for it in out:
        it.color = colors.get(it.ref, it.color)
    y = pin_centre_y()
    for a in BALLS:
        for s in (-1, 1):
            out.append(Item(f"pin {a}{'+' if s > 0 else '-'}", rod(PIN, *pin_line(a, s, 29, 53, y)), "XYZ", "gray", 0.005, False))
        x, z = polar(BALL_CIRCLE, a)
        ball = rod(1, (0, 0, 0), (0, 0, 1)).makeSphere(BALL / 2, angleDegrees1=-90, angleDegrees2=90)
        out.append(Item(f"ball {a}", ball.translate((x, ball_centre_y(), z)), "XYZ", "black", 0.007, False))
    for a in SPRINGS:
        x, z = polar(SPRING_CIRCLE, a)
        seat = MOVING[0] + SPRING_POCKET
        top = FIXED[1] - 8  # under the screw head
        end = seat - 1.5 - SPRING["set_mm"]  # washer and lock nut press here
        screw = join(rod(5, (x, top - 50, z), (x, top, z)), rod(8.5, (x, top, z), (x, top + 5, z)))
        spring = cut(rod(14.5, (x, seat - 1.5 - SPRING["set_mm"], z), (x, seat - 1.5, z)), rod(10.5, (x, 0, z), (x, 60, z)))
        washer = cut(rod(16, (x, seat - 1.5, z), (x, seat, z)), rod(5.3, (x, 0, z), (x, 60, z)))
        out += [
            Item(f"spring screw {a}", screw, "XYZ", "gray", 0.012, False),
            Item(f"spring {a}", spring, "XYZ", "darkorange", 0.015, False),
            Item(f"washer {a}", washer, "XYZ", "gray", 0.003, False),
            Item(f"lock nut {a}", cut(join(rod(9, (x, end - 6, z), (x, end - 1, z)), rod(15, (x, end - 1, z), (x, end, z))), rod(5.3, (x, 0, z), (x, 60, z))), "XYZ", "gray", 0.003, False),
        ]
    out += [
        Item("T1 torch", torch(), "XYZ", "saddlebrown", 1.2, False),
        Item("S1 scanner", scanner(), "XYZ", "firebrick", 0.415, False),
        Item("S2 pane", box(52.2, -26, 65.8, 146.2, 16.8, 67.8), "XYZ", "lightcyan", 0.018, False),
    ]
    return out


assert COLUMN < 145, "the head plate must reach past the end of the column"
