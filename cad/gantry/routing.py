"""Cables and hoses: which way they go, how long they are, and whether they fit.

A route is a bundle on its way through the machine: a line with rounded corners that is
carried by one motion group. A cable is a list of routes and chains. Routes are drawn
where the bundle lies when the wire tip is at machine zero.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

import cadquery as cq
import numpy as np

from openweld.machine import load_machine

from . import assembly, base, chains, fixture, guard, head, mounts, near
from .guard import X1
from .part import Item, rod

CABINET_INSIDE = 1200.0  # from the cabinet floor to the furthest terminal, and the ends to connect
DEVICE_END = 150.0  # to connect at the machine end
SLACK = 0.03  # of the measured path
FIXED_BEND = 4.0  # smallest bend radius of a cable that lies still, times its diameter
MOVING_BEND = 10.0  # in a chain


@dataclass(frozen=True)
class Cable:
    name: str
    start: str
    end: str
    kind: str
    od: float
    sort: str  # power, signal, air or weld
    way: tuple  # routes, and chains as "chain X"
    extra: float = 0.0  # mm outside the modelled path, e.g. to the welder
    moving_bend: float = MOVING_BEND
    inside: float = CABINET_INSIDE


@dataclass
class Route:
    group: str
    points: tuple
    fixings: str = ""
    touches: tuple = ()  # items it is connected to or guided by
    cables: list = field(default_factory=list)


# Ends of the chains as points for the routes.
E = chains.ends()
yl0, yl1 = E["Y left"][0][0], E["Y left"][1][0]
yr0, yr1 = E["Y right"][0][0], E["Y right"][1][0]
x0, x1 = E["X"][0][0], E["X"][1][0]
z0, z1 = E["Z"][0][0], E["Z"][1][0]

_sig, _pow = mounts.ENTRY_Y["signals"], mounts.ENTRY_Y["power"]
_ez, _cz = mounts.ENTRY_Z, mounts.CABINET_Z
_cx = mounts.CABINET_X + 125  # middle of the cabinet floor
_wall = X1 + 1
(_hl, _hz), (_hr, _) = base.CABLE_HOLES  # in the back plate
_back, _low = 705.0, 638.0  # above and below the middle rail
_lug = (fixture.CENTRE[0] + fixture.LUG[0], fixture.CENTRE[1] + fixture.LUG[1])
_sense = (fixture.CENTRE[0] + fixture.SENSE[0], fixture.CENTRE[1] + fixture.SENSE[1])
_ry, _rz = mounts.RETURN

ROUTES = {
    # ---- signal cables, behind the back plate and along the top of the middle rail
    "S rail": Route("fixed", (yl0, (-78, 440, 419), (-78, 700, 419), (_hl, 735, _hz), (_hl, 850, _hz)), "3 tie mounts on the left side rail", ("Aluminum Back Plate", "D08-1")),
    "S rise": Route("fixed", ((_hl, 850, _hz), (_hl, 850, 690), (_hl, 930, _back)), "2 tie mounts on the back plate"),
    "S back left": Route("fixed", ((_hl, 930, _back), (640, 930, _back)), "tie mount every 250 mm on top of the middle rail"),
    "S back": Route("fixed", ((640, 930, _back), (815, 930, _back), (887, 858, _back), (887, _sig + 60, _back)), "tie mount every 250 mm on top of the middle rail"),
    "S down": Route("fixed", ((887, _sig + 60, _back), (846, _sig + 5, _back), (846, _sig, _ez), (_wall + 25, _sig, _ez)), "2 tie mounts on the inside of the middle rail", ("cable entry signals", "G07")),
    "S cabinet": Route("fixed", ((_wall + 25, _sig, _ez), (_cx, _sig, _ez), (_cx, _sig, _cz)), "", ("cable entry signals", "cabinet", "G07")),
    "YL encoder": Route("fixed", ((-150, 925, 478), (-150, 895, 540), (-150, 895, 712), (-110, 930, _back), (_hl, 930, _back)), "tie mount on the middle rail", ("motor Y left",)),
    "YR encoder": Route("fixed", ((630, 925, 478), (630, 895, 540), (630, 895, 712), (640, 930, _back)), "", ("motor Y right",)),
    "YL home": Route("fixed", ((-106, 790, 535), (-104, 845, 550), (-74, 890, 640), (-74, 892, 712), (_hl, 930, _back)), "tie mount on the rear post", ("limitSwitch",)),
    "YR home": Route("fixed", ((636, 790, 535), (634, 845, 550), (604, 890, 640), (604, 892, 712), (640, 930, _back)), "tie mount on the rear post", ("limitSwitch",)),
    "door lock": Route("fixed", ((847, -306, 512), (847, -300, 590), (855, -240, 672), (855, 180, 672), (848, _sig - 40, 640), (870, _sig, _ez), (_wall + 25, _sig, _ez)), "tie mount every 250 mm on the inside of the middle rail", ("door lock", "cable entry signals", "G07")),
    # ---- power cables, through the right hole and along the underside of the middle rail
    "P rail": Route("fixed", (yr0, (607.5, 440, 417), (607.5, 700, 417), (_hr, 735, _hz), (_hr, 822, _hz), (_hr, 822, 560)), "3 tie mounts on the right side rail", ("Aluminum Back Plate", "D08-2")),
    "P rise": Route("fixed", ((_hr, 822, 560), (_hr, 822, 651), (590, 822, 651)), ""),
    "P link": Route("fixed", ((590, 822, 651), (640, 822, 651)), "tie mount on the rear beam"),
    "P beam": Route("fixed", ((640, 822, 651), (780, 822, 651), (882, 770, _low), (882, _pow + 45, _low)), "tie mounts on the rear beam and every 250 mm under the middle rail"),
    "P down": Route("fixed", ((882, _pow + 45, _low), (850, _pow, _ez + 5), (_wall + 25, _pow, _ez)), "", ("cable entry power", "G07")),
    "P cabinet": Route("fixed", ((_wall + 25, _pow, _ez), (_cx, _pow, _ez), (_cx, _pow, _cz)), "", ("cable entry power", "cabinet", "G07")),
    "YL motor": Route("fixed", ((-122, 920, 476), (-122, 920, 560), (-122, 822, 640), (-60, 822, 651), (590, 822, 651)), "tie mount every 250 mm on the rear beam", ("motor Y left",)),
    "YR motor": Route("fixed", ((652, 920, 476), (652, 920, 560), (652, 830, 620), (640, 822, 651)), "", ("motor Y right",)),
    # ---- on the bridge
    "S bridge": Route("Y", (yl1, (-78, 208, 586.3), (-78, 208, 520), (-20, 208, 516.8), x0), "2 tie mounts on the stiffener", ("D06",)),
    "X encoder": Route("Y", (yl1, (-78, 180, 588), (-160, 205, 575), (-228, 175, 560), (-228, 150, 542)), "tie mount on the motor", ("motor X", "D06")),
    "X home": Route("Y", (yl1, (-100, 166, 582), (-98, 164, 552)), "", ("limitSwitch", "D06", "motor X")),
    "P bridge": Route("Y", (yr1, (607.5, 158, 588), (662, 205, 588), (662, 208, 467), (420, 208, 467)), "tie mount on the end of the stiffener", ("D01",)),
    "P turn": Route("Y", ((420, 208, 467), (300, 226.7, 440), (224, 226.7, 440), (224, 226.7, 516.8), (262, 212, 516.8), x0), "3 tie mounts under the stiffener"),
    "X motor": Route("Y", ((420, 208, 467), (-100, 208, 467), (-180, 208, 467), (-226, 186, 500)), "tie mount every 250 mm under the stiffener", ("motor X",)),
    # ---- on the carriage
    "carriage": Route("XY", (x1, (z0[0], x1[1], x1[2]), z0), "tie mount on D05", ("D05",)),
    "Z home": Route("XY", (x1, (30, 185, 660), (-30, 180, 640), (-52, 135, 590), (-52, 110, 556)), "tie on D05", ("limitSwitch", "D05")),
    # ---- on the Z column
    "Z motor": Route("XYZ", (z1, (170.5, 208, 618), (100, 165, 618), (100, 165, 800), (60, 135, 900), (40, 128, 960)), "2 ties on D07", ("motor Z",)),
    "Z encoder": Route("XYZ", (z1, (170.5, 208, 622), (75, 163, 622), (72, 160, 800), (62, 120, 960), (40, 118, 1040)), "2 ties on D07", ("motor Z",)),
    "column": Route("XYZ", (z1, (170.5, 208, 625), (50.5, 92, 600), (50.5, 92, 325)), "3 tie mounts on the right side of the column"),
    "scanner": Route("XYZ", ((50.5, 92, 325), (60, 45, 306), (80, 0, 306), (80, 0, 250)), "tie mount on H06", ("S1 scanner",)),
    "trip": Route("XYZ", ((50.5, 92, 325), (64, 64, 306), (63, 62, 262), (57, 62, 240)), "", ("H02",)),
    "torch lead": Route("XYZ", ((50.5, 92, 325), (45, 60, 300), (22, 10, 291)), "", ("H04", "H05")),
    "scanner air": Route("XYZ", ((50.5, 92, 325), (54, 40, 304), (50, -36, 304), (50, -36, 78)), "tie on the window frame", ("H08",)),
    # ---- welding return, on the table and the lower frame
    "return": Route("fixed", ((_lug[0], _lug[1] - 12, 104), (_lug[0], 100, 104), (_lug[0] + 40, 60, 10), (540, 60, 10), (607, 140, -73), (607, 660, -73), (720, _ry, 10), (840, _ry, _rz), (_wall + 40, _ry, _rz)), "tie mount every 300 mm on the lower right frame beam", ("F04", "current sensor", "T-Slot Table", "G07")),
    "sense": Route("fixed", ((_sense[0], _sense[1] - 6, 100), (_sense[0], 90, 100), (_sense[0] + 30, 45, 5), (545, 45, 5), (590, 120, -80)), "tied to the welding return cable", ("F04", "T-Slot Table")),
    "sense wall": Route("fixed", ((590, 120, -80), (594, 650, -78), (720, 775, 25), (846, 760, 120), (880, 740, 560), (882, 700, _low)), "tie mounts on the panel screws", ()),
    # ---- outside
    "door stop": Route("fixed", ((862, -364, mounts.STOP_Z - 40), (862, -364, 960), (925, -340, 900), (925, -290, 660), (_cx, 0, 660), (_cx, 0, _cz)), "cable clips on the panel screws", ("stop box", "cabinet")),
    "light": Route("fixed", ((900, mounts.LIGHT_Y, 1562), (925, mounts.LIGHT_Y, 1545), (925, mounts.LIGHT_Y, 660), (_cx, 0, 660), (_cx, 0, _cz)), "cable clips on the panel screws", ("stack light", "cabinet")),
    "roof switches": Route("fixed", ((mounts.SWITCH_X + 40, 895, 1565), (mounts.SWITCH_X + 70, 840, 1563), (905, 840, 1567), (928, 838, 1540), (928, 560, 660), (_cx, 400, 660), (_cx, 400, _cz)), "cable clips on the panel screws", ("gas pressure switch", "airflow switch", "G08", "cabinet")),
}

_S = ("S rail", "S rise", "S back left", "S back", "S down", "S cabinet")
_P = ("P rail", "P rise", "P link", "P beam", "P down", "P cabinet")
_HEAD = ("carriage", "chain Z")
_enc = "4 x 2 x 0.14 mm2, screened pairs"
_mot = "4 x 0.75 mm2, screened"

CABLES = {
    "W11": Cable("X motor", "cabinet", "X motor", _mot, 7.5, "power", (*reversed(_P), "chain Y right", "P bridge", "X motor")),
    "W12": Cable("Y left motor", "cabinet", "Y left motor", _mot, 7.5, "power", ("P cabinet", "P down", "P beam", "P link", "YL motor")),
    "W13": Cable("Y right motor", "cabinet", "Y right motor", _mot, 7.5, "power", ("P cabinet", "P down", "P beam", "YR motor")),
    "W14": Cable("Z motor", "cabinet", "Z motor", _mot, 7.5, "power", (*reversed(_P), "chain Y right", "P bridge", "P turn", "chain X", *_HEAD, "Z motor")),
    "W21": Cable("X encoder", "cabinet", "X motor", _enc, 6.0, "signal", (*reversed(_S), "chain Y left", "X encoder")),
    "W22": Cable("Y left encoder", "cabinet", "Y left motor", _enc, 6.0, "signal", ("S cabinet", "S down", "S back", "S back left", "YL encoder")),
    "W23": Cable("Y right encoder", "cabinet", "Y right motor", _enc, 6.0, "signal", ("S cabinet", "S down", "S back", "YR encoder")),
    "W24": Cable("Z encoder", "cabinet", "Z motor", _enc, 6.0, "signal", (*reversed(_S), "chain Y left", "S bridge", "chain X", *_HEAD, "Z encoder")),
    "W25": Cable("Z brake", "cabinet", "Z motor", "2 x 0.75 mm2", 5.5, "power", (*reversed(_P), "chain Y right", "P bridge", "P turn", "chain X", *_HEAD, "Z motor")),
    "W31": Cable("X home switch", "cabinet", "X switch", "2 x 0.34 mm2", 4.5, "signal", (*reversed(_S), "chain Y left", "X home")),
    "W32": Cable("Y left home switch", "cabinet", "Y left switch", "2 x 0.34 mm2", 4.5, "signal", ("S cabinet", "S down", "S back", "S back left", "YL home")),
    "W33": Cable("Y right home switch", "cabinet", "Y right switch", "2 x 0.34 mm2", 4.5, "signal", ("S cabinet", "S down", "S back", "YR home")),
    "W34": Cable("Z home switch", "cabinet", "Z switch", "2 x 0.34 mm2", 4.5, "signal", (*reversed(_S), "chain Y left", "S bridge", "chain X", "Z home")),
    "W41": Cable("Trip coupling", "cabinet", "coupling pins", "2 x 0.25 mm2, screened", 4.5, "signal", (*reversed(_S), "chain Y left", "S bridge", "chain X", *_HEAD, "column", "trip")),
    "W42": Cable("Door lock", "cabinet", "door lock", "10 x 0.5 mm2", 8.0, "signal", ("S cabinet", "door lock")),
    "W43": Cable("Door emergency stop", "cabinet", "box beside the door", "4 x 0.75 mm2", 6.5, "signal", ("door stop",)),
    "W44": Cable("Stack light", "cabinet", "stack light", "6 x 0.5 mm2", 6.5, "signal", ("light",)),
    "W45": Cable("Fume airflow switch", "cabinet", "switch on the roof", "2 x 0.34 mm2", 4.5, "signal", ("roof switches",)),
    "W46": Cable("Gas pressure switch", "cabinet", "switch on the roof", "2 x 0.34 mm2", 4.5, "signal", ("roof switches",)),
    "W47": Cable("Fume extractor", "cabinet", "extractor on the floor", "3 G 1.0 mm2", 6.5, "power", (), 3500.0),
    "W51": Cable("Scanner power", "cabinet", "scanner", "maker's cable", 7.0, "signal", (*reversed(_S), "chain Y left", "S bridge", "chain X", *_HEAD, "column", "scanner")),
    "W52": Cable("Scanner Ethernet", "operator PC", "scanner", "maker's cable", 6.7, "signal", (*reversed(_S), "chain Y left", "S bridge", "chain X", *_HEAD, "column", "scanner"), 1500.0),
    "W61": Cable("Touch circuit, torch", "cabinet", "torch clamp", "1 x 0.75 mm2, silicone", 3.2, "power", (*reversed(_P), "chain Y right", "P bridge", "P turn", "chain X", *_HEAD, "column", "torch lead")),
    "W62": Cable("Touch circuit, work", "cabinet", "fixture, own M5 screw", "1 x 0.75 mm2, silicone", 3.2, "power", ("P cabinet", "P down", "P beam", "sense wall", "sense")),
    "W63": Cable("Welding return", "welder", "fixture lug M10", "50 mm2 welding cable", 15.5, "weld", ("return",), 2000.0, inside=0.0),
    "W64": Cable("Arc current sensor", "cabinet", "sensor on the right wall", "3 x 0.34 mm2, screened", 5.0, "signal", (), 1900.0),
    "H01": Cable("Scanner air", "air filter below the cabinet", "window frame", "4 mm hose, flame retardant", 4.0, "air", (*reversed(_P), "chain Y right", "P bridge", "P turn", "chain X", *_HEAD, "column", "scanner air"), 500.0, moving_bend=6.0, inside=0.0),
    "H02": Cable("Shielding gas", "gas cylinder", "wire feeder", "gas hose 6 x 12 mm", 12.0, "air", (), 5000.0, inside=0.0),
}  # fmt: skip

for _id, _c in CABLES.items():
    for _w in _c.way:
        if not _w.startswith("chain "):
            ROUTES[_w].cables.append(_id)


# ---------------------------------------------------------------- geometry
def bundle(route) -> float:
    """Outside diameter of a bundle. Seven equal cables come out as three cables wide."""
    ods = [CABLES[c].od for c in route.cables]
    return ods[0] if len(ods) == 1 else 1.15 * math.sqrt(sum(d * d for d in ods))


def needed_radius(route) -> float:
    return max(FIXED_BEND * CABLES[c].od for c in route.cables)


def centre_line(route) -> list[np.ndarray]:
    """The line with its corners rounded to the smallest allowed radius, as short steps."""
    p = [np.array(q, float) for q in route.points]
    r = needed_radius(route)
    out, used = [p[0]], 0.0
    for a, b, c in zip(p, p[1:], p[2:], strict=False):
        u, v = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        turn = math.acos(np.clip(u @ v, -1, 1))
        if turn < math.radians(3):
            out.append(b)
            used = 0.0
            continue
        cut_back = r * math.tan(turn / 2)
        if used + cut_back > np.linalg.norm(b - a) + 0.5 or cut_back > np.linalg.norm(c - b) + 0.5:
            raise ValueError(f"no room for a bend of radius {r:.0f} at {tuple(b.round())}")
        used = cut_back
        start = b - cut_back * u
        side = (v - (u @ v) * u) / math.sin(turn)
        steps = max(2, round(turn / math.radians(15)))
        out += [start + r * (math.sin(t) * u + (1 - math.cos(t)) * side) for t in np.linspace(0, turn, steps + 1)]
    out.append(p[-1])
    return [q for i, q in enumerate(out) if i == 0 or np.linalg.norm(q - out[i - 1]) > 0.01]


def path_length(route) -> float:
    q = centre_line(route)
    return float(sum(np.linalg.norm(b - a) for a, b in zip(q, q[1:], strict=False)))


def tube(route) -> cq.Shape:
    """For pictures and the STEP file."""
    d, q = bundle(route), centre_line(route)
    parts = [rod(d, a, b) for a, b in zip(q, q[1:], strict=False)]
    ball = cq.Solid.makeSphere(d / 2, angleDegrees1=-90, angleDegrees2=90)
    return cq.Compound.makeCompound(parts + [ball.translate(cq.Vector(*p)) for p in q[1:-1]])


def cable_length(cable: Cable) -> float:
    way = sum(chains.length(w[6:]) if w.startswith("chain ") else path_length(ROUTES[w]) for w in cable.way)
    return way * (1 + SLACK) + cable.extra + cable.inside + DEVICE_END


def order_length(cable: Cable) -> float:
    """Metres to order, rounded up to half a metre."""
    return math.ceil(cable_length(cable) / 500) / 2


# ---------------------------------------------------------------- checks
TOUCH = 0.5  # mm a bundle may press into what it lies on
CLOSE = 3.0  # to anything that moves past
APART = 100.0  # wanted between power and signal cables


def _named(ref, names) -> bool:
    return any(n in ref for n in names)


def _others():
    skip = {i.ref for i in fixture.items()} - {"F04"}
    return [i for i in assembly.new_items() if i.ref not in skip] + assembly.original_items()


def _points(route, step=4.0):
    q = centre_line(route)
    out = []
    for a, b in zip(q, q[1:], strict=False):
        n = max(1, math.ceil(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * i / n for i in range(n)]
    return np.array([*out, q[-1]])


def clash_check(span=None) -> list[tuple]:
    """Bundles against everything in the same group, and against all that moves past them."""
    from . import check

    span = check.travel() if span is None else span
    high = span.copy()
    high[2, 0] = check.transit_height()
    everything, found = _others(), []
    for name, route in ROUTES.items():
        pts, r = _points(route), bundle(route) / 2
        for it in everything:
            if _named(it.ref, route.touches):
                continue
            still = it.group == route.group
            limit = r - TOUCH if still else r + CLOSE
            # The welding return lies next to the fixture, which the head only passes at transit height.
            areas = (high, check.corridor()) if name in ("return", "sense") else (span,)
            for area in areas:
                hit = near.closest(pts, route.group, it, area, limit)
                if hit:
                    found.append((name, it.ref, f"{hit[0] - r:.1f} mm", "same group" if still else hit[1]))
    return found


def chain_check() -> list[tuple]:
    """Chains against bundles and against each other. Bundles start inside their own chain, so leave out 45 mm there."""
    a = load_machine().axes
    mouths = [(np.array(at), group) for pair in chains.ends().values() for at, group, _ in pair]
    found = {}
    grid = [np.linspace(a[k].min, a[k].max, n) for k, n in (("X", 9), ("Y", 9), ("Z", 5))]
    points = {}
    for name, r in ROUTES.items():
        pts = _points(r)
        for at, group in mouths:
            if group == r.group:
                pts = pts[np.linalg.norm(pts - at, axis=1) > 45]
        points[name] = pts
    for pose in itertools.product(*grid):
        for name, r in ROUTES.items():
            pts = points[name] + np.array(assembly.offset(r.group, pose).toTuple())
            for chain in chains.LINKS:
                d = float(chains.distance(chain, pose, pts).min()) - bundle(r) / 2
                if d < 1.0 and d < found.get((chain, name), (9.9,))[0]:
                    found[chain, name] = (round(d, 1), tuple(round(float(v)) for v in pose))
    out = [(f"{c} chain", n, f"{d} mm", at) for (c, n), (d, at) in found.items()]
    for pose in itertools.product(*(g[:: len(g) - 1] for g in grid)):
        shapes = chains.posed(pose)
        for (c, p), (d, q) in itertools.combinations(shapes.items(), 2):
            if p.distance(q) < CLOSE:
                out.append((f"{c} chain", f"{d} chain", f"{p.distance(q):.1f} mm", pose))
    return out


def apart() -> list[tuple]:
    """Where signal and power bundles run closer than 100 mm: names, smallest gap, length in mm."""
    out = []
    for a, ra in ROUTES.items():
        for b, rb in ROUTES.items():
            if ra.group != rb.group or not ra.cables or not rb.cables:
                continue
            if CABLES[ra.cables[0]].sort != "signal" or CABLES[rb.cables[0]].sort != "power":
                continue
            p, q = _points(ra, 8.0), _points(rb, 8.0)
            d = np.array([np.linalg.norm(q - v, axis=1).min() for v in p]) - bundle(ra) / 2 - bundle(rb) / 2
            close = d < APART
            if close.any():
                out.append((a, b, round(float(d.min())), round(float(close.sum() * 8.0))))
    return out


def reach_check() -> list[tuple]:
    """Corners that have no room for the bend radius, and routes that do not meet the one before."""
    found = []
    for name, r in ROUTES.items():
        try:
            centre_line(r)
        except ValueError as e:
            found.append((name, str(e)))
    return found


KG_PER_M_MM2 = 1.6e-3  # a 7.5 mm cable weighs about 90 g per metre
def torch_cable() -> dict:
    """Free length of the torch cable between the roof and the saddle H11, mm."""
    a = load_machine().axes
    roof = np.array([*guard.GROMMET, guard.Z1])
    ends = [np.array([x, y, head.SADDLE_Z + z]) for x in (a["X"].min, a["X"].max) for y in (a["Y"].min, a["Y"].max) for z in (a["Z"].min,)]
    far = max(float(np.linalg.norm(roof - e)) for e in ends)
    near_by = guard.Z1 - head.SADDLE_Z - a["Z"].max  # saddle straight below the hole
    return {"furthest": far, "nearest": near_by, "leave_free": 50 * math.ceil(1.08 * far / 50)}


COLORS = {"signal": "mediumseagreen", "power": "tomato", "air": "royalblue", "weld": "saddlebrown"}


def items() -> list[Item]:
    """Bundles for the pictures and the load estimate. Not part of the overlap check: see check()."""
    out = []
    for name, r in ROUTES.items():
        out.append(Item(f"route {name}", tube(r), r.group, COLORS[CABLES[r.cables[0]].sort], bundle_kg(r), False))
    return out


def bundle_kg(route) -> float:
    return sum(KG_PER_M_MM2 * CABLES[c].od ** 2 for c in route.cables) * path_length(route) / 1000


def carried_kg() -> dict:
    """Bundles and chains that ride on each group."""
    out = chains.carried_kg()
    for r in ROUTES.values():
        if r.group in out:
            out[r.group] += bundle_kg(r)
    for name, layers in chains.FILL.items():  # half of the cables in a chain
        kg = sum(KG_PER_M_MM2 * CABLES[c].od ** 2 for layer in layers for c in layer if c != "|") * chains.length(name) / 2000
        out[{"X": "XY", "Z": "XYZ"}.get(name, "Y")] += kg
    return out
