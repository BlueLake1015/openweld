"""E24 additions to the T30 study. World STEP axes X, up, -Y. Dimensions in mm."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
from pathlib import Path

import cadquery as cq
import numpy as np

from tools.pilot_cabinet import write
from tools.travel_review import CENTER, layout, simulator

from .cell import bounds, box, cabinet, pair_check
from .station import DECK, drill, fixture, save_step, world

OUT = Path(__file__).parent / "extension"


# Flat blanks with through holes measured from lower left. Mounting positions are provisional.
def blanks():
    return {
        "G11": (1276, 1746, 2, [(x, y, 6.6) for x in (18, 1258) for y in (18, 873, 1728)]),
        "G12": (
            636,
            1746,
            2,
            [(x, y + d, 6.6) for x in (18, 58) for y in (110, 490, 1256, 1636) for d in (-25, 25)]
            + [(590, y, 5.5) for y in (803, 943)],
        ),
        "G13": (70, 80, 5, [(x, y, 6.6) for x in (15, 55) for y in (15, 65)]),
        "F17": (22, 15, 4, [(14, y, 4.5) for y in (4, 11)]),
        "C11": (60, 50, 5, [(x, y, 5.5) for x in (10, 50) for y in (10, 40)]),
    }


def blank(spec):
    w, h, t, bores = spec
    p = box(0, 0, 0, w, h, t)
    for x, y, d in bores:
        p = drill(p, [(x, y)], d / 2, 0, t)
    return p


def panels():
    # Coordinates of outer front and right faces of the pinned enclosure frame.
    right, front = 1004.48331, 232.38423
    leaf = blank(blanks()["G12"])
    bracket = blank(blanks()["G13"])
    parts = {
        "G11-right": (
            blank(blanks()["G11"]).rotate((0, 0, 0), (0, 1, 0), 90).translate((right, -18, front - 2)),
            "slategray",
        )
    }
    for side in (-1, 1):
        x = right - 640 + side * 2

        def mirror(s, side=side):
            return s if side < 0 else s.mirror("YZ")

        parts[f"G12-{side}"] = (
            mirror(leaf.translate((-636, 0, 0))).translate((x, -18, front + 5)),
            "lightsteelblue",
        )
        for i, y in enumerate((110, 490, 1256, 1636)):
            # Both pairs coincide with the leaf. The outer pair lies over the upright.
            parts[f"G13-{side}-{i}"] = (
                mirror(bracket.translate((-633, 0, 0))).translate((x, y - 58, front)),
                "teal",
            )
    return parts


def stops():
    fx = fixture()
    deck, _ = fx["F12-deck"]
    for i, y in enumerate((-26.5, 26.5)):
        stop = blank(blanks()["F17"]).translate((50, y - 7.5, DECK))
        fx[f"F17-{i}"] = (stop, "orange")
        deck = drill(deck, [(64, y - 3.5), (64, y + 3.5)], 1.65, DECK - 12, 12)
    fx["F12-deck"] = (deck, "lightsteelblue")
    return {k: (world(s), col) for k, (s, col) in fx.items()}


def carrier(x=190, r=60, length=590):
    """Constant centreline length over X. Solid channel envelope with mounting plates."""
    fixed, moving = 240, 359.47862 + x - 190
    bend = (length - math.pi * r + fixed + moving) / 2
    if r <= 10 or bend - max(fixed, moving) < 30:
        raise ValueError("carrier run too short")
    z = -760
    y = 866
    arch = cq.Solid.makeCylinder(r + 10, 40, (bend, y + r, z)).cut(
        cq.Solid.makeCylinder(r - 10, 40, (bend, y + r, z))
    )
    arch = arch.intersect(box(bend, y - 10, z, r + 10, 2 * r + 20, 40))
    loop = (
        arch.fuse(box(fixed, y - 10, z, bend - fixed, 20, 40))
        .fuse(box(moving, y + 2 * r - 10, z, bend - moving, 20, 40))
        .clean()
    )
    foot = blank(blanks()["C11"]).rotate((0, 0, 0), (1, 0, 0), 90)
    return {
        "C10-X-loop": (loop, "darkorange"),
        "C11-fixed": (foot.translate((fixed - 30, y - 10, z - 5)), "steelblue"),
        "C11-moving": (foot.translate((moving - 30, y + 2 * r + 15, z - 5)), "steelblue"),
    }


def panelboard():
    parts = cabinet()
    del parts["TB-drive"]
    parts["Rail-X"] = (box(1155, 175, -822, 330, 35, 8), "gray")
    for i in range(32):
        parts[f"X{'D' if i < 16 else 'E'}-{i % 16 + 1:02}"] = (
            box(1165 + 9 * i + (i // 16) * 18, 155, -814, 8, 75, 60),
            "steelblue" if i < 16 else "teal",
        )
    return parts


def screen():
    names, groups, boxes = layout()
    low, high, _ = simulator("t30.ini")
    mask = np.array([[c in g for c in "XYZ"] for g in groups])
    boxes = boxes + mask[:, None, :] * (np.array([low, high]) - CENTER)
    additions = {**panels(), **{k: v for k, v in stops().items() if k.startswith("F17")}}
    rows = []
    for x in (75, 190, 250):
        for k, (s, _) in {**(additions if x == 190 else {}), **carrier(x)}.items():
            b = np.array(bounds(s)).reshape(2, 3)[:, [0, 2, 1]] * [1, -1, 1]
            a, b = b.min(axis=0), b.max(axis=0)
            hits = np.where(((boxes[:, 0] < b - 0.001) & (boxes[:, 1] > a + 0.001)).all(axis=1))[0]
            rows.append([k, x, *np.round(a, 5), *np.round(b, 5), " ".join(names[i] for i in hits)])
    return rows


def generate():
    OUT.mkdir(exist_ok=True)
    records = []
    for name, spec in blanks().items():
        s = blank(spec)
        save_step(s, OUT / (name + ".step"))
        cq.exporters.export(cq.Workplane(obj=s).faces("<Z").wires(), str(OUT / (name + ".dxf")))
        records.extend([name, *spec[:3], *hole] for hole in spec[-1])
    write(OUT / "blanks.csv", ["part", "width", "height", "thickness", "x", "y", "diameter"], records)
    write(
        OUT / "screen.csv",
        ["part", "X_sample", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax", "candidates"],
        screen(),
    )
    for name, parts in [
        ("G10", panels()),
        ("F10B", stops()),
        ("C10", carrier()),
        ("CAB2", panelboard()),
    ]:
        hits = pair_check(parts)
        if hits:
            raise ValueError(hits)
        asm = cq.Assembly(name=name)
        for k, (s, col) in parts.items():
            asm.add(s, name=k, color=cq.Color(col))
        path = OUT / (name + ".step")
        save_step(asm, path)
        check = cq.importers.importStep(str(path)).val()
        if not check.isValid() or len(check.Solids()) != len(parts):
            raise ValueError(name)
        print(name, len(parts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--combined", type=Path)
    opt = parser.parse_args()
    if opt.combined:
        from .conversion import combined, conversion

        combined(conversion(), opt.combined, e24=True)
    else:
        generate()
