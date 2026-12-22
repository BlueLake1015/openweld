"""E24 service envelopes, G14 access concept and relieved coupon stops. Review only."""

# SPDX-License-Identifier: Apache-2.0
import math
from itertools import product
from pathlib import Path

import cadquery as cq
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

from tools.pilot_cabinet import write
from tools.travel_review import CENTER, layout, simulator

from .cell import bounds, box, pair_check
from .conversion_sheet import sheet
from .extension import blank, panels, stops
from .station import DECK, save_step, world

OUT = Path(__file__).parent / "service"


def loop(delta, length, radius):
    moving = 60 + delta
    bend = (length - math.pi * radius + moving) / 2
    if bend - moving < 25:
        raise ValueError("short loop")
    arc = cq.Solid.makeCylinder(radius + 8, 30, (bend, radius, 0)).cut(
        cq.Solid.makeCylinder(radius - 8, 30, (bend, radius, 0))
    )
    arc = arc.intersect(box(bend, -8, 0, radius + 8, 2 * radius + 16, 30))
    return (
        arc.fuse(box(0, -8, 0, bend, 16, 30))
        .fuse(box(moving, 2 * radius - 8, 0, bend - moving, 16, 30))
        .clean()
    )


def services(x, y, z):
    parts = {}
    for axis, delta, length, radius, origin, rot in [
        ("Y", y - 290, 420, 50, (-180, 870, -260), (0, 1, 0)),
        ("Z", z - 100, 370, 42, (400 + x - 190, 905, -355 - (y - 290)), (0, 0, 1)),
    ]:
        for tag, obj in (
            ("loop", loop(delta, length, radius)),
            ("tray", box(-10, -13, -5, 230, 5, 40)),
            (
                "fixed",
                blank((40, 40, 5, [(a, b, 5.5) for a, b in product((6, 34), repeat=2)]))
                .rotate((0, 0, 0), (1, 0, 0), 90)
                .translate((0, -13, -5)),
            ),
            (
                "moving",
                blank((40, 40, 5, [(a, b, 5.5) for a, b in product((6, 34), repeat=2)]))
                .rotate((0, 0, 0), (1, 0, 0), 90)
                .translate((60 + delta, 2 * radius + 13, -5)),
            ),
        ):
            parts[axis + "-" + tag] = (
                obj.rotate((0, 0, 0), rot, 90).translate(origin),
                "darkorange" if tag == "loop" else "steelblue",
            )
    return parts


def doors(angle):
    parts = {}
    g = panels()
    for side in (-1, 1):
        cx = 364.48331 + side * 650
        p = (cx, 0, 248.38423)

        def hinge(obj, p=p, side=side):
            return obj.rotate(p, (p[0], 1, p[2]), side * angle)

        for k, (obj, color) in g.items():
            if k == f"G12-{side}" or k.startswith(f"G13-{side}-"):
                parts[k] = (hinge(obj), color)
        # Knuckle centre outside the jamb. Local mirrored tang reaches the two outer leaf holes.
        for j, h in enumerate((92, 472, 1238, 1560)):

            def barrel(y, length, r, cx=cx):
                return cq.Solid.makeCylinder(r, length, (cx, y, 248.38423), (0, 1, 0))

            pin = barrel(h - 45, 90, 3)
            knuckle = barrel(h - 32, 64, 9).cut(barrel(h - 32, 64, 3.2))
            tang = box(-1 if side < 0 else -43, h - 32, 239.38423, 44, 64, 4)
            for dy in (-25, 25):
                tang = tang.cut(cq.Solid.makeCylinder(3.3, 4, (-30 * side, h + dy, 239.38423)))
            tang = tang.translate((cx, 0, 0))
            lug = knuckle.fuse(tang).clean()
            parts[f"pin{side}_{j}"] = (pin, "gray")
            parts[f"lug{side}_{j}"] = (hinge(lug), "teal")
            for k, t in enumerate((h - 44, h + 33)):
                seat = barrel(t, 11, 9).cut(barrel(t, 11, 3.2))
                seat = seat.fuse(box(cx - 6, t, 232.38423, 12, 11, 11)).clean()
                parts[f"seat{side}_{j}_{k}"] = (seat, "steelblue")
        hx = 364.48331 + side * 48
        handle = cq.Solid.makeCylinder(7, 154, (hx, 778, 289.38423), (0, 1, 0))
        for h in (785, 925):
            post = cq.Solid.makeCylinder(7, 50, (hx, h, 239.38423))
            handle = handle.fuse(post).cut(cq.Solid.makeCylinder(2.1, 14, (hx, h, 239.38423)))
        parts[f"handle{side}"] = (hinge(handle.clean()), "darkorange")
    return parts


def fixture():
    parts = stops()
    relieved = blank((21, 15, 4, [(13, 4, 4.5), (13, 11, 4.5)]))
    for j, y in enumerate((-34, 19)):
        parts[f"F17-{j}"] = (world(relieved.translate((51, y, DECK))), "orange")
    return parts, relieved


def generate():
    OUT.mkdir(exist_ok=True)
    fx, relief = fixture()
    pad = blank((40, 40, 5, [(a, b, 5.5) for a, b in product((6, 34), repeat=2)]))
    for tag, obj in (("F17C", relief), ("C13", pad)):
        save_step(obj, OUT / (tag + ".step"))
        cq.exporters.export(cq.Workplane(obj=obj).faces(">Z").wires(), str(OUT / (tag + ".dxf")))
    names, groups, boxes = layout()
    low, high, _ = simulator("t30.ini")
    mask = np.array([[c in g for c in "XYZ"] for g in groups])
    boxes += mask[:, None, :] * (np.array([low, high]) - CENTER)
    swept = {}
    for xyz in product(*zip(low, high, strict=True)):
        for name, (s, _) in services(*xyz).items():
            b = np.array(bounds(s)).reshape(2, 3)[:, [0, 2, 1]] * [1, -1, 1]
            swept.setdefault(name, []).extend(b)
    rows = []
    for name, points in swept.items():
        a, b = np.min(points, axis=0), np.max(points, axis=0)
        hits = np.flatnonzero(((boxes[:, 0] < b) & (boxes[:, 1] > a)).all(axis=1))
        rows.append([name, *a.round(4), *b.round(4), " ".join(names[i] for i in hits)])
    write(
        OUT / "travel.csv", ["part", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax", "against_T30"], rows
    )
    with PdfPages(OUT / "service.pdf") as pdf:
        for i, (tag, title, items, notes) in enumerate(
            [
                (
                    "G14",
                    "G14   /   Enclosure leaves",
                    doors(0),
                    [
                        (
                            "G12 and G13",
                            "Two 636 × 1746 leaves and eight backing plates.\nUse the E24 blank schedules for the hole centres.",
                        ),
                        (
                            "Eight pivots",
                            "Ø6 × 90 pin inside Ø6.4 bore. Barrel Ø18 × 64.\nNominal side ears 11 thick. Retention unresolved.",
                        ),
                        (
                            "Handles",
                            "Ø14 posts at 140 centres with Ø4.2 × 14 pilot.\nCheck glove access and grip clearance.",
                        ),
                        (
                            "Hold",
                            "Outer seats need a frame interface. Verify hinges,\nretention, optical containment and middle rail.",
                        ),
                    ],
                ),
                (
                    "G14-open",
                    "Access at 75 degrees",
                    doors(75),
                    [
                        (
                            "Motion",
                            "Each leaf rotates outward about a vertical axis.\nClosed and open positions are separate studies.",
                        ),
                        (
                            "Axes in STEP coordinates",
                            "X −285.51669 and 1014.48331 at Z 248.38423.\nHeights 92, 472, 1238 and 1560.",
                        ),
                        (
                            "Hinge lug",
                            "44 × 64 × 4 tang. Two Ø6.6 bores, pitch 50.\nBore line 30 inboard from the pivot.",
                        ),
                        (
                            "Hold",
                            "Inspect approach space, handles and latch design.\nNo site sweep or guard rating is established.",
                        ),
                    ],
                ),
                (
                    "C12",
                    "Y and Z service reservations",
                    services(190, 290, 100),
                    [
                        (
                            "Y carrier",
                            "420 centreline, radius 50, 16 × 30 section.\nTravel study Y 285 to 295.",
                        ),
                        (
                            "Z carrier",
                            "370 centreline, radius 42, 16 × 30 section.\nTravel study Z 98 to 130.",
                        ),
                        (
                            "C13 end pads",
                            "40 × 40 × 5 with four Ø5.5 at 6 and 34 each way.\nTray blank 230 × 40 × 5. All dimensions nominal.",
                        ),
                        (
                            "Hold",
                            "Size chain, fill and strain relief after hose selection.\nTrays and pads need mating supports and fasteners.",
                        ),
                    ],
                ),
                (
                    "F10C",
                    "Coupon expansion study",
                    fx,
                    [
                        (
                            "F17C",
                            "21 × 15 × 4. Two Ø4.5 centres at (13,4) and (13,11).\nUse two in place of F17. Face at local X 51.",
                        ),
                        (
                            "F12B interface",
                            "Existing bores at X 64 remain unchanged.\nOne millimetre nominal end clearance.",
                        ),
                        (
                            "Sequence for review",
                            "Check the locator and coupon datums first.\nReview clamp access and pilot engagement next.",
                        ),
                        (
                            "Hold",
                            "Expansion, preload, tolerance and slip need review.\nThe stop does not ensure registration.",
                        ),
                    ],
                ),
            ],
            1,
        ):
            asm = cq.Assembly(name=tag)
            for k, (s, color) in items.items():
                asm.add(s, name=k, color=cq.Color(color))
            hits = pair_check(items)
            print(tag, len(items), hits[:6], flush=True)
            if hits:
                raise ValueError(hits)
            path = OUT / (tag + ".step")
            save_step(asm, path)
            restored = cq.importers.importStep(str(path)).val()
            if not restored.isValid() or len(restored.Solids()) != len(items):
                raise ValueError(tag)
            sheet(
                pdf,
                i,
                title,
                "Provisional concept    /    Dimensions in mm    /    Review against E24 before selecting hardware",
                restored,
                notes,
                restored if i in (2, 3, 4) else None,
            )


if __name__ == "__main__":
    generate()
