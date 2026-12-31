"""Cabinet plate and door: sizes, positions, heat and loads. Millimetres from the top left of the plate."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

PLATE = (545.0, 745.0)  # for a wall box 600 x 800 x 250. Confirm with the box you buy
DUCT = 30.0

# name: width, height, source of the size
SIZE = {
    "Q0": (54, 90), "F11": (18, 90), "F12": (18, 90), "F13": (18, 90), "F14": (18, 90), "XS1": (54, 90),
    "G1": (40, 126), "G2": (215, 115), "G3": (18, 91), "K0": (18, 100), "KM1": (45, 77), "KM2": (45, 77), "KM4": (45, 77),
    "K1": (23, 90), "K2": (23, 90), "K5": (7, 80), "B2": (23, 100), "FUSES": (82, 60), "XV": (140, 40),
    "A1": (102, 216), "A2": (165, 118), "A11": (34, 118), "A12": (34, 118), "A13": (34, 118), "A14": (34, 118),
    "XM": (19, 60), "XP": (118, 60), "XF": (172, 60), "XD": (47, 60), "XW": (87, 60), "EA1": (120, 12),
}  # fmt: skip

DUCTS = [  # x, y, width, height
    (0, 0, 545, DUCT), (0, 160, 545, DUCT), (0, 292, 545, DUCT), (0, 566, 545, DUCT), (0, 690, 545, DUCT),
    (0, 30, DUCT, 660), (515, 30, DUCT, 660),
]  # fmt: skip

PLACE = {  # top left corner
    "Q0": (40, 48), "F11": (100, 48), "F12": (118, 48), "F13": (136, 48), "F14": (154, 48), "XS1": (180, 48), "KM4": (242, 55),
    "G1": (300, 32), "G3": (350, 48), "XV": (372, 60),
    "KM1": (36, 200), "KM2": (91, 200), "K0": (142, 191), "FUSES": (166, 210), "K5": (254, 200), "B2": (268, 191),
    "K1": (420, 196), "K2": (450, 196),
    "A1": (36, 336), "A11": (146, 325), "A12": (198, 325), "A13": (250, 325), "A14": (302, 325), "A2": (349, 325), "G2": (142, 448),
    "XM": (36, 608), "XP": (62, 608), "XF": (190, 608), "XD": (370, 608), "XW": (425, 608), "EA1": (36, 676),
}  # fmt: skip
GAPS = {"A11": 18, "A12": 18, "A13": 18, "A14": 18}  # free width around the drives for cooling
WELDING_SIDE = {"K1", "K2", "XW"}  # carry the welding circuit: keep 50 mm away from other parts' wiring

# heat inside the box in W, and load on the 24 V supply in W
HEAT = {"G1": 8, "G2": 14, "G3": 2, "A11": 6, "A12": 6, "A13": 6, "A14": 6, "A1": 3, "A2": 4, "KM1": 2.4, "KM2": 2.4, "KM4": 2.4, "K0": 2.5, "K1": 1, "K2": 1, "K5": 0.5, "B2": 1, "fuses, terminals, wires": 6}  # fmt: skip
LOAD_24V = {"K0 relay": 2.5, "KM1 to KM4": 9.6, "K1 or K2": 1.0, "K5": 0.5, "Z brake (guess)": 10.0, "door lock, starting": 6.4, "scanner": 12.0, "supervisor board": 3.0, "stack light": 2.9, "inputs": 2.0, "voltage sensor": 1.0}  # fmt: skip
LOAD_36V = {"motor copper, 4 x 2 phases at half to full current": 95.0, "drive losses": 24.0, "mechanical": 8.0}
AMPACITY = {0.25: 3.0, 0.5: 5.5, 0.75: 8.6, 1.0: 10.3, 1.5: 13.5, 2.5: 18.3}  # A, IEC 60204-1 table for PVC in ducts at 40 C


def boxes() -> dict[str, tuple[float, float, float, float]]:
    return {n: (*PLACE[n], *SIZE[n]) for n in PLACE}


def layout_problems() -> list[str]:
    out = []
    items = list(boxes().items()) + [(f"duct {i + 1}", d) for i, d in enumerate(DUCTS)]
    for i, (a, (ax, ay, aw, ah)) in enumerate(items):
        if ax < 0 or ay < 0 or ax + aw > PLATE[0] or ay + ah > PLATE[1]:
            out.append(f"{a} hangs over the plate")
        for b, (bx, by, bw, bh) in items[i + 1 :]:
            if a.startswith("duct") and b.startswith("duct"):
                continue
            gx, gy = max(bx - ax - aw, ax - bx - bw), max(by - ay - ah, ay - by - bh)
            need = max(GAPS.get(a, 0), GAPS.get(b, 0)) if a in GAPS and b in GAPS else 0
            if gx < max(need, 0) - 1e-6 and gy < 0:
                out.append(f"{a} and {b}: {gx:.0f} mm apart, needs {need}")
    return out


def numbers() -> dict:
    """Loads, heat and temperature rise. Estimates, not measurements."""
    w, h, d = 0.6, 0.8, 0.25
    area = 1.4 * w * (h + d) + 1.8 * d * h  # IEC 60890, box on a wall
    heat = sum(HEAT.values())
    p24, p36 = sum(LOAD_24V.values()), sum(LOAD_36V.values())
    return {
        "heat_w": round(heat, 1),
        "rise_k": round(heat / (5.5 * area), 1),
        "load_24v_w": round(p24, 1),
        "load_24v_a": round(p24 / 24, 2),
        "supply_24v_a": 5.0,
        "load_36v_w": round(p36, 1),
        "load_36v_a": round(p36 / 36, 2),
        "supply_36v_a": 9.7,
        "mains_a": round((p24 / 0.88 + p36 / 0.88 + 15 + 250 + 200) / 230, 2),
    }
