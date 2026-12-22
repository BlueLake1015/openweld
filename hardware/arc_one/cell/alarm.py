"""OW-EA4. Single-ended alarm simulator inputs, scope outputs only."""

# SPDX-License-Identifier: Apache-2.0
from .boards import Board


def build():
    b = Board(
        "OW-EA4",
        82,
        78,
        [
            (
                20,
                17,
                "OW-EA4 A    /    Encoder alarm termination    /    Isolated bench supply, shared return",
            ),
            (
                20,
                24,
                "J1-J4 accept simulated E- only. J5-J8 high = alarm. 5 V scope points only. Pin 2 = common on all headers.",
            ),
            (
                20,
                167,
                "Renishaw M-9417-9248-05-A p35. R1/R2 and corresponding dividers set the nominal 1.385 V trip level.",
            ),
            (
                20,
                174,
                "No isolation, surge protection or fault coverage. Never connect to a controller, Pico or protective function.",
            ),
        ],
    )
    b.holes()
    b.domain(81, 161, "COM", "V5")
    b.shapes["DBV5"] = [
        (x, y, 1.1, 0.6, 0)
        for x, y in [(-1.35, -0.95), (-1.35, 0), (-1.35, 0.95), (1.35, 0.95), (1.35, -0.95)]
    ]
    b.add("J9", "5V", "H2", 94, 46, 16, 58, ["V5", "COM"], (-3.4, 0))
    b.silk(101, 46, "5V / COM")
    b.silk(124, 46, "OW-EA4 A    /    BENCH ONLY", 1.3)
    b.silk(122, 114, "SIMULATED E-      /      HIGH = ALARM      /      SCOPE ONLY")
    for i, axis in enumerate(("X", "Y1", "Y2", "Z")):
        y = 58 + i * 15
        sy = 15 + i * 11
        j, k, u = f"J{i + 1}", f"J{i + 5}", f"U{i + 1}"
        a, d, g, r, p = [f"R{5 * i + n}" for n in range(1, 6)]
        c, h = f"C{2 * i + 1}", f"C{2 * i + 2}"
        raw, filtered, alarm, ref = [axis + s for s in ("_E", "_LP", "_TRIP", "_REF")]
        b.add(j, axis + " IN", "H2", 87, y + 0.95, 15, sy, [raw, "COM"])
        b.add(k, axis + " OUT", "H2", 155, y + 0.95, 102, sy, [alarm, "COM"])
        b.add(u, "TLV1701AIDBVR", "DBV5", 125, y, 73, sy, [ref, "COM", filtered, alarm, "V5"], (0, -3.3))
        b.add(a, "4k7", "RV", 111, y - 1.75, 28, sy, ["V5", ref], (-3, -0.6))
        b.add(d, "1k8", "RV", 116, y - 1.75, 42, sy, ["COM", ref], (3, -0.6))
        b.add(g, "4k7", "RV", 99, y + 1.75, 28, sy + 5, [raw, "COM"], (-3, 0.5))
        b.add(r, "100R", "RC", 106, y + 0.95, 42, sy + 5, [raw, filtered], (0, 2.4))
        b.add(c, "100n", "CV", 113, y + 1.75, 55, sy + 5, [filtered, "COM"], (3, 0.5))
        b.add(h, "100n", "CV", 130, y - 1.75, 55, sy, ["COM", "V5"], (3, -0.6))
        b.add(p, "4k7", "RV", 142, y + 1.75, 89, sy, [alarm, "V5"], (3, 0.5))
        for part, pin, x, dy in [
            (a, 1, 111, -4),
            (d, 1, 116, -4),
            (g, 2, 99, 4),
            (c, 2, 113, 4),
            (p, 2, 142, 4),
            (h, 1, 130, -4),
            (h, 2, 131.5, -0.95),
            (u, 2, 122.25, 0),
        ]:
            b.via(f"{part}.{pin}", x, y + dy)
        b.connect(a + ".2", d + ".2", u + ".1")
        b.connect(j + ".1", g + ".1", r + ".1")
        b.connect(r + ".2", c + ".1", u + ".3")
        b.connect(u + ".4", p + ".1", k + ".1")
        b.connect(u + ".5", h + ".2")
        b.silk(92, y + 0.95, axis)
        b.silk(150, y + 0.95, axis)
    b.save()


if __name__ == "__main__":
    build()
