"""One step/direction pair for an inert fixture. No enable or power stage."""

# SPDX-License-Identifier: Apache-2.0
from .boards import Board


def build():
    b = Board(
        "OW-PD2",
        72,
        54,
        [
            (20, 18, "OW-PD2 A    /    Two-channel differential pulse interface    /    HOLD"),
            (
                20,
                25,
                "Common ground, dedicated 4.85 V nominal. Short internal pairs only. No machine connection.",
            ),
            (
                20,
                32,
                "Receiver A takes the minus leg. B takes the plus leg. Low receiver output turns the P-channel device on.",
            ),
            (20, 155, "R1 and R4 limit gate current. R2 and R5 bias off. R3 and R6 discharge the load."),
            (
                20,
                162,
                "One unit per axis. No protection or safe state claimed. Use isolated dummy instrumentation.",
            ),
        ],
    )
    b.shapes["SO8"] = [
        (x, i * 1.27, 1.55, 0.60, 0)
        for x, order in [(-2.7, range(4)), (2.7, reversed(range(4)))]
        for i in order
    ]
    b.shapes["PMOS"] = [(1.0, 0.95, 1.3, 0.65, 0), (1.0, -0.95, 1.3, 0.65, 0), (-1.0, 0, 1.3, 0.65, 0)]
    b.holes()
    b.domain(81, 151, "COM", "V485")
    b.add("J5", "SUPPLY", "H2", 115, 44, 19, 53, ["V485", "COM"], (-4, 1))
    b.silk(120, 44, "4V85")
    b.silk(120, 46.54, "COM")
    b.silk(97, 46, "OW-PD2   A", 1.4)
    b.silk(135, 46, "DUMMY LOAD", 1.2)
    for i, name in enumerate(("STEP", "DIR")):
        y = 55 + 19 * i
        row = 20 + 17 * i
        a, m, r, g, out = (name + "_" + k for k in ("P", "N", "RX", "G", "OUT"))
        u, q, c, j, k = [
            f"{ref}{i + n}" for ref, n in (("U", 1), ("Q", 1), ("C", 1), ("J", 1), ("J", 3))
        ]
        gate, bias, load = [f"R{3 * i + n}" for n in (1, 2, 3)]
        b.add(j, name + " IN", "H3", 146, y + 0.635, 19, row, [a, m, "COM"])
        b.add(u, "THVD1450DR", "SO8", 121, y, 40, row, [r, "COM", "COM", "COM", "COM", m, a, "V485"])
        b.add(c, "100n", "CV", 126.7, y - 0.8, 27, row + 7, ["V485", "COM"], (3, -0.4))
        b.add(gate, "680R", "RC", 111, y, 59, row, [g, r])
        b.add(bias, "47k", "RV", 107, y - 0.8, 59, row + 7, ["V485", g], (2.5, -1))
        b.add(q, "AO3401A", "PMOS", 103, y - 0.95, 74, row, [g, "V485", out], (-2, -2.5))
        b.add(load, "1k", "RV", 97, y - 0.15, 86, row + 7, [out, "COM"], (-2, -2.4))
        b.add(k, name + " LOAD", "H2", 86, y - 0.95, 99, row, [out, "COM"])
        b.connect(k + ".1", load + ".1", q + ".3", width=0.45)
        b.via(load + ".2", 97, y + 1.95)
        b.connect(q + ".1", bias + ".2", gate + ".1")
        b.connect(gate + ".2", u + ".1")
        b.via(q + ".2", 104, y - 3.1)
        b.via(bias + ".1", 107, y - 2.95)
        for pin in (2, 3, 4):
            b.via(f"{u}.{pin}", 116.7, y + (pin - 1) * 1.27)
        b.via(u + ".5", 125.35, y + 3.81)
        b.connect(u + ".8", (125, y), (125, y - 1.6), c + ".1", width=0.4)
        b.via(c + ".1", 126.7, y - 3.0)
        b.via(c + ".2", 128, y)
        for pin, n, dy in [(7, 1, -0.635), (6, 2, 0.635)]:
            v = y + 1.27 * (8 - pin)
            b.connect(f"{u}.{pin}", (133, v), (133.635, v + dy), f"{j}.{n}")
        b.silk(92, y - 0.95, name)
        b.silk(92, y + 1.59, "COM")
        for p, t in enumerate((name + "+", name + "-", "COM")):
            b.silk(140, y + 0.635 + 2.54 * p, t)
    b.silk(116, 88, "REVIEW ONLY    /    NO ENABLE    /    COMMON GROUND")
    b.save()


if __name__ == "__main__":
    build()
