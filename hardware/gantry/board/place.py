"""Where every part of OW-WS1 sits. Millimetres from the top left corner of the board, angle in degrees."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

WIDTH, HEIGHT = 165.0, 118.0
MOAT = (80.05, 83.15)  # copper-free strip between the 24 V side and the two floating circuits
FLOATING = {  # copper areas of the floating circuits: x0, y0, x1, y1
    "S-": (3.0, 83.15, 50.0, 115.5),
    "GND_A": (53.5, 83.15, 108.0, 115.5),
}
# The 3.3 V supply runs as an area on the second inner layer, below everything that uses it.
PLANE_3V3 = [(24, 62), (99, 62), (99, 40), (164.4, 40), (164.4, 100), (111.2, 100), (111.2, 80.05), (24, 80.05)]
HOLES = [(4.5, 4.5), (160.5, 4.5), (4.5, 113.5), (160.5, 113.5)]
TOP, BOTTOM = 9.4, HEIGHT - 9.4  # connector pin rows


def places(group: dict[str, list[str]]) -> dict[str, tuple[float, float, float]]:
    out: dict[str, tuple[float, float, float]] = {}

    def put(block, spots):
        refs = group[block]
        if len(refs) != len(spots):
            raise ValueError(f"{block}: {len(refs)} parts, {len(spots)} places")
        out.update(zip(refs, spots, strict=True))

    for i in range(9):
        x = 103.0 + 6.4 * i
        put(f"IN{i + 1}", [(x, 20.5, 270), (x + 1.45, 26, 270), (x - 1.45, 26, 270), (x, 35, 270), (x - 1.45, 44.8, 270), (x + 1.45, 44.8, 90)])
        x = 38.0 + 7.0 * i
        put(f"OUT{i + 1}", [(x - 1.5, 36.4, 90), (x + 1.5, 36.4, 90), (x, 31.0, 90), (x, 23.4, 270)])
    for i in range(3):
        x = 116.0 + 12.0 * i
        put(f"AN{i + 1}", [(x, 96.5, 90), (x + 2.8, 90.5, 270), (x, 90.5, 270), (x + 6.6, 91, 90)])
    # Connectors on the top edge are turned round, so pin 1 is on the right.
    for ref, x, n in (("X1", 11.5, 4), ("X3", 29.0, 6), ("X4", 53.0, 6), ("X5", 77.0, 4), ("X2", 107.0, 12)):
        put(ref, [(x + 3.5 * (n - 1), TOP, 180)])
    for ref, x in (("X6", 24.0), ("X9", 60.0), ("X7", 114.5), ("X8", 133.0)):
        put(ref, [(x, BOTTOM, 0)])
    put("PICO", [(139.2, 59.5, 270)])
    put("DEBUG", [(103.0, 53.0, 0)])
    put("FUSES", [(6.0, 21.0 + 11.0 * i, 0) for i in (2, 0, 1, 3, 4)])  # F1, F3, F4, F6, F7
    put("POWER", [
        (38, 43, 0), (46, 46, 270), (53, 45.5, 270), (60, 46, 270), (64.5, 46, 270),  # D2, D1, C1, C2, C3
        (71, 48.5, 0), (81.5, 47, 270), (88, 45, 180), (110, 78, 0), (116, 78, 0),  # U, C4, D3, L, C5
        (39, 49, 0), (39, 52.5, 0),  # PE network
        (88, 50, 0), (94, 50, 180), (88, 53.5, 0), (94, 53.5, 180),
    ])  # fmt: skip
    put("TOUCH", [
        (9.5, 75.3, 0), (20.5, 88.5, 270), (21, 97, 0), (28.5, 94.5, 0), (41, 97, 90),  # U, R3, R1, F5, D5
        (39.5, 88.0, 270), (33, 81.6, 90), (33.5, 89.0, 0), (28.0, 74.2, 270), (38, 74.2, 270), (17.0, 74.5, 90),
    ])  # fmt: skip
    put("SETTINGS", [
        (59.5, 75.3, 0), (69.5, 88.5, 270), (74, 88.5, 270), (79, 88.5, 0), (83.5, 88.0, 270), (86.4, 97.0, 180), (92, 74.4, 0),
        (89, 81.6, 270), (84, 74.4, 90), (98.0, 74.4, 90),
        # wire feed: input filter on the right, feedback and output below the amplifier
        (103, 101.4, 180), (104.2, 104.2, 0), (98.7, 101.4, 180), (99.6, 104.2, 0), (90.8, 104.2, 180), (95.0, 104.2, 0), (86.3, 104.2, 180), (80.2, 104.2, 180),
        # voltage: the same above it
        (103, 96.0, 180), (103, 98.6, 0), (98.5, 96.0, 180), (98.5, 98.6, 0), (92, 92.6, 180), (96.2, 92.6, 0), (87.4, 92.6, 180), (81.2, 93.4, 180),
        (92, 98.4, 90),
    ])  # fmt: skip
    put("HOLES", [(*h, 0) for h in HOLES])
    return out
