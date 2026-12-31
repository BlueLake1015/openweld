"""Weld fixture for two 6 mm plates with a 120 mm joint.

Fixture coordinates: X along the joint, zero in the middle of it. Y across. Z above
the machine table. The whole fixture is insulated from the table, so the weld current
can only return through the lug on the top plate.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from .part import COPPER, G10, STEEL, Item, Part, box, cut, join, rod

SHEET, BASE, TUBE, TOP, PLATE = 6.0, 15.0, 60.0, 15.0, 6.0  # heights from the table upwards
Z1 = SHEET + BASE
Z2 = Z1 + TUBE
DECK = Z2 + TOP  # underside of the plates
SURFACE = DECK + PLATE
CENTRE = (265.0, 280.0)  # machine X and Y. X is the middle T-slot of the table.
SLOTS = 101.6  # T-slots left and right of the middle one

TABLE_BOLTS = [(x, y) for x in (-SLOTS, SLOTS) for y in (-95, 95)]
TUBE_BOLTS = [(x, y) for x in (-60, 60) for y in (-70, 70)]
STUDS = [(x, y) for x in (-82, 82) for y in (-46, 46)]
PINS = [(-63, y) for y in (-24, 24)]
LUG = (0, -90)  # welding return cable
SENSE = (40, -100)  # touch circuit: its own screw, away from the welding current


def drill(p, points, d, z0, z1):
    return cut(p, *[rod(d, (x, y, z0), (x, y, z1)) for x, y in points])


def insulator():
    return drill(box(-130, -120, 0, 130, 120, SHEET), TABLE_BOLTS, 16.5, 0, SHEET)


def base():
    p = box(-130, -120, SHEET, 130, 120, Z1)
    p = drill(p, TABLE_BOLTS, 16.5, SHEET, Z1)
    return drill(p, TUBE_BOLTS, 6.8, SHEET, Z1)


def riser(side=1):
    lo, hi = sorted((side * 40, side * 100))
    p = cut(box(-90, lo, Z1, 90, hi, Z2), box(-90, lo + 5, Z1 + 5, 90, hi - 5, Z2 - 5))
    points = [q for q in TUBE_BOLTS if q[1] * side > 0]
    p = drill(p, points, 9, Z1, Z1 + 5)
    return drill(p, points, 9, Z2 - 5, Z2)


def deck():
    p = cut(box(-100, -110, Z2, 100, 110, DECK), box(-100, -20.05, DECK - 10, 100, 20.05, DECK))
    p = drill(p, TUBE_BOLTS, 6.8, Z2, DECK)
    p = drill(p, STUDS, 6.8, Z2, DECK)  # M8
    p = drill(p, [LUG], 8.5, Z2, DECK)  # M10
    p = drill(p, [SENSE], 4.2, DECK - 12, DECK)  # M5
    return drill(p, PINS, 6, DECK - 10, DECK)


def backing_bar():
    return cut(box(-100, -20, DECK - 10, 100, 20, DECK), box(-100, -4, DECK - 1.5, 100, 4, DECK))


def clamp_bar():
    p = box(-97, 33, SURFACE, 97, 59, SURFACE + 20)
    return drill(p, [q for q in STUDS if q[1] > 0], 9, SURFACE, SURFACE + 20)


def parts() -> list[Part]:
    mill = "Saw and drill"
    return [
        Part("F01", "Insulating sheet", insulator(), G10, "Laser or router cut", face="+z", flat=True,
             notes=("Buy it cut to size. Dust from this material is harmful",)),
        Part("F02", "Fixture base", base(), STEEL, mill, face="+z", flat=True, finish="Deburr, oil or paint"),
        Part("F03", "Riser, square tube 60 x 60 x 5", riser(), STEEL, mill, qty=2, face="+z",
             notes=("Both risers equal in height within 0.1", "Fasten through the open ends")),
        Part("F04", "Fixture deck", deck(), STEEL, "CNC mill", face="+z",
             fits={6.0: "⌀6 H7"}, notes=("Channel for the copper bar 40.1 x 10", "Flatness 0.1 on top")),
        Part("F05", "Copper backing bar", backing_bar(), COPPER, "CNC mill", face="+z",
             notes=("Groove 8 x 1.5 under the root. Replace the bar when the groove burns",)),
        Part("F06", "Clamp bar", clamp_bar(), STEEL, mill, qty=2, face="+z"),
    ]


def items(plates=True) -> list[Item]:
    out = []
    for p in parts():
        out.append(Item(p.ref, p.solid, "fixed", "slategray", p.mass_kg))
        if p.ref == "F03":
            out.append(Item("F03-2", riser(-1), "fixed", "slategray", p.mass_kg))
        if p.ref == "F06":
            other = p.solid.rotate((0, 0, 0), (0, 0, 1), 180)
            out.append(Item("F06-2", other, "fixed", "slategray", p.mass_kg))
    for it in out:
        it.color = {"F05": "peru", "F01": "khaki"}.get(it.ref, it.color)
    for i, (x, y) in enumerate(STUDS):
        out.append(Item(f"stud {i + 1}", join(rod(6.8, (x, y, Z2), (x, y, DECK)), rod(8, (x, y, DECK), (x, y, SURFACE + 34))), "fixed", "gray", 0.05, False))
        nut = cut(rod(21, (x, y, SURFACE + 20), (x, y, SURFACE + 32.5)), rod(8.5, (x, y, SURFACE), (x, y, SURFACE + 40)))
        out.append(Item(f"nut {i + 1}", nut, "fixed", "gray", 0.02, False))
    for i, (x, y) in enumerate(PINS):
        out.append(Item(f"locating pin {i + 1}", rod(6, (x, y, DECK - 10), (x, y, DECK + 6)), "fixed", "gray", 0.004, False))
    if plates:
        for i, s in enumerate((-1, 1)):
            lo, hi = sorted((s * 1.0, s * 76.0))
            out.append(Item(f"weld plate {i + 1}", box(-60, lo, DECK, 60, hi, SURFACE), "fixed", "lightgray", 0.42, False))
    return out


def job_origin() -> tuple[float, float, float]:
    """Seam start on the plate surface: 10 mm in from the plate end."""
    return CENTRE[0] - 50, CENTRE[1], SURFACE
