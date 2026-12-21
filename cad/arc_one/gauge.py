"""Create the OW-G01 local-coordinate metrology concept. Units mm."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

import cadquery as cq

from openweld.tracking.head_gauge import DEPTH, HALF_WIDTH, STATIONS, root_y


def section(x):
    return (
        cq.Workplane("YZ", origin=(x, root_y(x), 0))
        .polyline([(0, -DEPTH), (-2 * HALF_WIDTH, DEPTH), (2 * HALF_WIDTH, DEPTH)])
        .close()
        .val()
    )


def build():
    out = Path(__file__).parent / "out"
    out.mkdir(exist_ok=True)
    blank = cq.Workplane("XY").box(120, 48, 12).translate((0, 0, -6))
    holes = (
        cq.Workplane("XY")
        .pushPoints([(x, y) for x in (-50, 50) for y in (-16, 16)])
        .circle(3.3)
        .extrude(-12)
    )
    groove = cq.Solid.makeLoft([section(x) for x in (-61, 0, 61)], ruled=True)
    coupon = blank.cut(holes).cut(groove).val()
    expected = 120 * 48 * 12 - 4 * 3.141592653589793 * 3.3**2 * 12 - 120 * HALF_WIDTH * DEPTH
    if not coupon.isValid() or len(coupon.Solids()) != 1 or abs(coupon.Volume() - expected) > 0.01:
        raise ValueError("bad calibration coupon")
    coupon.exportStep(str(out / "OW-G01.step"))
    saved = cq.importers.importStep(str(out / "OW-G01.step")).val()
    for x in STATIONS:
        for dy in (0, -2.0, 2.0, 5.0):
            hits = saved.facesIntersectedByLine((x, root_y(x) + dy, 1), (0, 0, -1))
            if not hits:
                raise ValueError("empty section")
            z = -DEPTH * max(0, 1 - abs(dy) / HALF_WIDTH)
            error = min(f.distance(cq.Vertex.makeVertex(x, root_y(x) + dy, z)) for f in hits)
            if error > 1e-5:
                raise ValueError(f"section deviation {error}")
    print("Validated STEP volume and 48 section points")


if __name__ == "__main__":
    build()
