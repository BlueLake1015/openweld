"""Hand calculations for the design: masses, drives, brake, coupling, frame and fixture.

Every number comes from the CAD parts, the machine file or a value stated here.
Nothing has been measured.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy.linalg import eigh

from openweld.machine import load_machine

from . import assembly, base, drives, fixture, head, mounts, routing
from .part import bounds

G = 9.81
E_ALU, G_ALU, E_STEEL, G_STEEL = 69e9, 26e9, 205e9, 79.3e9
M5_PRELOAD = 4.0 / (0.2 * 0.005)  # N at 4 Nm, limited by the T-nut
MU_NUT = 0.15  # acetal nut on a steel screw, typical book value
TORCH_CABLE_KG = 0.7  # share of the torch cable that hangs on the Z column
MOTOR_NM, BRAKE_NM = 1.2, 2.8  # holding torque of the motor, holding torque of the brake
PULL_OUT = 0.6  # usable share of the holding torque at these low speeds


# ---------------------------------------------------------------- masses
@lru_cache(maxsize=None)
def _volume(name):  # instances of one product are identical, so weigh the first
    return next(i.shape.Volume() for i in assembly.original_items() if i.ref.split(" ", 1)[1] == name)


def original_kg(item) -> float:
    name = item.ref.split(" ", 1)[1]
    if name.startswith("T-Slot Table"):
        density = 7.2
    elif any(k in name for k in ("Linear Rail - MGN", "Guide", "Leadscrew - ", "Screw", "Nut -", "Collar", "Bearing", "Washer", "Tee")):
        density = 7.85
    elif any(k in name for k in ("Nut Block", "limitSwitch", "mount", "chain")):
        density = 1.4
    else:
        density = 2.7
    several = any(k in name for k in ("Guide", "limitSwitch", "Table"))  # products made of different solids
    return (item.shape.Volume() if several else _volume(name)) * density * 1e-6


@lru_cache(maxsize=1)
def masses() -> dict:
    """kg carried by each axis."""
    out = dict.fromkeys(("XYZ", "XY", "Y"), 0.0)
    for i in assembly.new_items():
        if i.group in out:
            out[i.group] += i.kg
    for i in assembly.original_items():
        if i.group in out:
            out[i.group] += original_kg(i)
    cables = routing.carried_kg()
    z = out["XYZ"] + TORCH_CABLE_KG + cables["XYZ"]
    x = z + out["XY"] + cables["XY"]
    return {"Z": z, "X": x, "Y": x + out["Y"] + cables["Y"]}


# ---------------------------------------------------------------- screws
def screw_torque(force, lead, up=True):
    """Torque to move `force` with a Tr8 screw. Negative: the load drives the screw."""
    d, half = 0.007, math.radians(15)
    slope = lead / 1000 / (math.pi * d)
    mu = MU_NUT / math.cos(half)
    return force * d / 2 * ((slope + mu) / (1 - slope * mu) if up else (mu - slope) / (1 + slope * mu))


def axis_drives() -> list[dict]:
    m, a = masses(), load_machine().axes
    out = []
    for lead in (4, 8):
        for k in "XYZ":
            mass = m[k] / (2 if k == "Y" else 1)
            weight = mass * G if k == "Z" else 0.0
            drag = 15.0  # rail seals and cable chain
            force = weight + drag + mass * a[k].accel / 1000
            inertia = 480e-7  # motor rotor and screw, kg m2, estimated
            spin = a[k].accel / lead * 2 * math.pi * inertia
            torque = screw_torque(force, lead) + spin
            row = {"axis": k, "lead_mm": lead, "force_N": force, "torque_Nm": torque, "margin": PULL_OUT * MOTOR_NM / torque,
                   "rpm": a[k].speed / lead * 60}
            if k == "Z":
                back = -screw_torque(weight, lead, up=False)
                row["back_drive_Nm"] = max(0.0, back)
                row["brake_margin_no_friction"] = BRAKE_NM / (weight * lead / 1000 / (2 * math.pi))
            out.append(row)
    return out


def screw_limits() -> dict:
    """Longest free screw length: whirling speed and buckling, pinned ends."""
    length, root = 0.90, 0.0062
    speed = math.pi / 2 * math.sqrt(E_STEEL / 7850) * (root / 4) / length**2 * 60  # rev/min
    buckle = math.pi**2 * E_STEEL * math.pi * root**4 / 64 / length**2
    return {"length_m": length, "whirl_rpm": speed, "buckling_N": buckle}


# ---------------------------------------------------------------- trip coupling
@lru_cache(maxsize=1)
def spring():
    s = head.SPRING
    d, coil = s["wire_mm"], s["coil_mm"]
    rate = G_STEEL / 1e6 * d**4 / (8 * coil**3 * s["turns"])
    ratio = coil / d
    wahl = (4 * ratio - 1) / (4 * ratio - 4) + 0.615 / ratio
    force = rate * (s["free_mm"] - s["set_mm"])
    stress = wahl * 8 * force * coil / (math.pi * d**3)
    return {"rate_N_mm": rate, "force_N": force, "stress_MPa": stress}


def coupling_contacts(tip_force, preload):
    """Forces on the six ball-to-pin contacts without friction. Head coordinates, N and mm."""
    y = head.ball_centre_y()
    centre = np.array([0, y, head.CENTRE])
    pin = head.pin_centre_y()
    rows = []
    for a in head.BALLS:
        x, z = head.polar(head.BALL_CIRCLE, a)
        ball = np.array([x, y, z])
        t = np.array([-math.sin(math.radians(a)), 0, math.cos(math.radians(a))])
        for side in (-1, 1):
            n = ball - (ball + side * head.PIN_OFFSET * t + [0, pin - y, 0])
            n = n / np.linalg.norm(n)
            rows.append(np.r_[n, np.cross(ball - centre, n)])
    load = np.zeros(6)
    moving = [i for i in head.items() if i.ref in ("H03", "H04", "H05", "T1 torch")]
    for i in moving:
        w = np.array([0, 0, -i.kg * G])
        load += np.r_[w, np.cross(np.array(i.shape.Center().toTuple()) - centre, w)]
    load += np.r_[0, preload, 0, 0, 0, 0]
    f = np.asarray(tip_force, float)
    load += np.r_[f, np.cross(-centre, f)]
    return np.linalg.solve(np.array(rows).T, -load)


def trip_forces() -> dict:
    """Force at the wire tip that lifts the first ball off a pin, for each direction."""
    preload = 3 * spring()["force_N"]
    base_load = coupling_contacts((0, 0, 0), preload)
    if base_load.min() <= 0:
        raise ValueError("the coupling does not hold the torch")
    out = {}
    for name, u in {"+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0), "+Z": (0, 0, 1), "-Z": (0, 0, -1)}.items():
        change = coupling_contacts(u, preload) - base_load
        out[name] = float(min((-b / c for b, c in zip(base_load, change, strict=True) if c < 0), default=math.inf))
    out["at_rest_min_contact_N"] = float(base_load.min())
    return out


# ---------------------------------------------------------------- frame
# Sections of the original extrusions, taken from the CAD solids: area mm2, and second
# moments in cm4 about the thin and the wide direction. Torsion constants are cautious guesses.
SECTION = {"40x40": (458.5, 8.14, 8.14, 5.0), "20x40": (300.0, 1.23, 4.82, 1.0), "20x80": (557.2, 2.30, 33.6, 2.0),
           "plate": (665.0, 0.22, 60.0, 0.8), "stiff": (5000.0, 400.0, 400.0, 400.0)}


def beam(a, b, section, wide):
    """12 x 12 stiffness in global axes. `wide`: direction of the wide side of the section."""
    area, thin_i, wide_i, torsion = SECTION[section]
    area, thin_i, wide_i, torsion = area * 1e-6, thin_i * 1e-8, wide_i * 1e-8, torsion * 1e-8
    length = np.linalg.norm(b - a)
    x = (b - a) / length
    z = np.asarray(wide, float) - np.dot(wide, x) * x
    z /= np.linalg.norm(z)
    turn = np.kron(np.eye(4), np.array([x, np.cross(z, x), z]))
    k = np.zeros((12, 12))
    for j, v in ((0, E_ALU * area), (3, G_ALU * torsion)):
        k[np.ix_([j, j + 6], [j, j + 6])] = v / length * np.array([[1, -1], [-1, 1]])
    for ids, i2, s in (([1, 5, 7, 11], thin_i, length), ([2, 4, 8, 10], wide_i, -length)):
        k[np.ix_(ids, ids)] = E_ALU * i2 / length**3 * np.array(
            [[12, 6 * s, -12, 6 * s], [6 * s, 4 * s * s, -6 * s, 2 * s * s], [-12, -6 * s, 12, -6 * s], [6 * s, 2 * s * s, -6 * s, 4 * s * s]])
    return turn.T @ k @ turn, area * length * 2700


@lru_cache(maxsize=1)
def head_kg() -> float:
    return sum(i.kg for i in assembly.new_items() if i.group == "XYZ" and " Z" not in i.ref) + TORCH_CABLE_KG + routing.carried_kg()["XYZ"]


def frame(pose, tip_force=(0, 0, 0), gravity=True):
    """Tip movement in mm and first natural frequency for a wire tip position.

    The back plate is left out, so the real frame should be stiffer in X.
    """
    m = masses()
    z0 = base.ZERO[2]
    side = {"L": 20.0 - base.ZERO[0], "R": 704.0 - base.ZERO[0]}
    ends = {"F": 20.0 + base.ZERO[1], "B": 885.0 + base.ZERO[1]}
    levels = [-z0, 80 - z0, 570 - z0, 835 - z0]
    x, y, z = pose
    bridge_y = y + 481.5 - 95 - base.SOURCE_POSE[1]
    column_y = y + head.REACH + 10
    nodes, beams = {}, []
    for s, sx in side.items():
        for e, ey in ends.items():
            for i, h in enumerate(levels):
                nodes[s, e, i] = (sx, ey, h)
                if i:
                    beams.append(((s, e, i - 1), (s, e, i), "40x40", (1, 0, 0)))
        beams.append(((s, "F", 1), (s, "B", 1), "40x40", (0, 0, 1)))
        nodes[s, "rail"] = (sx, bridge_y, levels[2])
        beams += [((s, "F", 2), (s, "rail"), "40x40", (0, 0, 1)), ((s, "rail"), (s, "B", 2), "40x40", (0, 0, 1))]
        nodes[s, "end"] = (sx, bridge_y, 682.5 - z0)
        beams.append(((s, "rail"), (s, "end"), "plate", (0, 1, 0)))
    for e in ends:
        beams.append((("L", e, 3), ("R", e, 3), "20x40", (0, 1, 0)))
    nodes["car"] = (x, bridge_y, 682.5 - z0)
    for s in side:
        beams += [((s, "end"), "car", "20x80", (0, 0, 1)), ((s, "end"), "car", "20x40", (0, 1, 0))]
    # Carriage plates and guides carry the column at two heights.
    for name, h in (("low", 641.5 - z0), ("high", 721.5 - z0)):
        nodes[name] = (x, column_y, h)
        beams.append(("car", name, "stiff", (1, 0, 0)))
    bottom, top = z + base.COLUMN, z + base.COLUMN + 750
    nodes["seat"], nodes["top"], nodes["tip"] = (x, column_y, bottom + 80), (x, column_y, top), (x, y, z)
    nodes["torch"] = (x, y, z + head.CENTRE)
    beams += [("seat", "low", "20x80", (1, 0, 0)), ("low", "high", "20x80", (1, 0, 0)), ("high", "top", "20x80", (1, 0, 0)),
              ("seat", "torch", "stiff", (1, 0, 0)), ("torch", "tip", "stiff", (1, 0, 0))]
    index = {k: np.arange(6) + 6 * i for i, k in enumerate(nodes)}
    n = 6 * len(nodes)
    k, mass = np.zeros((n, n)), np.full(n, 1e-6)
    for a, b, section, wide in beams:
        pa, pb = np.array(nodes[a]) / 1000, np.array(nodes[b]) / 1000
        ke, kg = beam(pa, pb, section, wide)
        ids = np.r_[index[a], index[b]]
        k[np.ix_(ids, ids)] += ke
        for q in (a, b):
            mass[index[q][:3]] += 0 if section == "stiff" else kg / 2
    for node, kg in (("torch", head_kg()), ("top", drives.BRAKE_MOTOR_KG), ("car", m["X"] - m["Z"] + 0.8), ("low", 0.6)):
        mass[index[node][:3]] += kg
    fixed = np.concatenate([index[s, e, 0] for s in side for e in ends])
    free = np.setdiff1d(np.arange(n), fixed)
    load = np.zeros(n)
    if gravity:
        load[2::6] -= G * mass[2::6]
    load[index["tip"][:3]] += tip_force
    u = np.zeros(n)
    u[free] = np.linalg.solve(k[np.ix_(free, free)], load[free])
    first = eigh(k[np.ix_(free, free)], np.diag(mass[free]), eigvals_only=True, subset_by_index=[0, 0])[0]
    return u[index["tip"][:3]] * 1000, math.sqrt(first) / 2 / math.pi


def frame_summary() -> dict:
    a = load_machine().axes
    points = [(x, y, z) for x in (a["X"].min, 210, a["X"].max) for y in (a["Y"].min, 262, a["Y"].max) for z in (a["Z"].min, a["Z"].max)]
    sag, first = zip(*(frame(p) for p in points), strict=True)
    sag = np.array(sag)
    ox, oy, oz = fixture.job_origin()
    seam = np.array([frame((ox + d, oy, oz))[0] for d in (0, 50, 100)])
    push = {k: float(np.linalg.norm(frame((ox + 50, oy, oz), f, gravity=False)[0])) / 10 for k, f in
            {"X": (10, 0, 0), "Y": (0, 10, 0), "Z": (0, 0, 10)}.items()}
    return {
        "first_mode_Hz": [round(min(first), 1), round(max(first), 1)],
        "sag_change_over_travel_mm": np.ptp(sag, axis=0).round(3).tolist(),
        "sag_change_along_seam_mm": np.ptp(seam, axis=0).round(4).tolist(),
        "tip_mm_per_N": {k: round(v, 4) for k, v in push.items()},
    }


# ---------------------------------------------------------------- fixture
def clamp_bar() -> dict:
    bolt = 10.0 / (0.2 * 0.008)  # 10 Nm on M8, usual nut factor 0.2
    arm = (82 - 60) / 1000  # stud to the end of the plate
    width, height = 0.026 - 0.009, 0.020
    stress = bolt * arm / (width * height**2 / 6) / 1e6
    return {"torque_Nm": 10, "bolt_N": bolt, "bar_stress_MPa": stress, "hold_per_plate_N": 2 * bolt}


def cabinet() -> dict:
    """Cabinet on its two bars: screws at the middle rail carry the weight, the top ones the pull."""
    c = mounts.CABINET
    weight = 1.5 * c["kg"] * G  # reserve for a door that swings and a hand that leans on it
    lever = mounts.BAR[1] + c["deep"] / 2
    height = mounts.BAR[3] - mounts.BAR[2] - 25
    pull = weight * lever / height / 2
    grip = 4 * 0.15 * M5_PRELOAD  # four screws near the middle rail, friction only
    w, t = mounts.BAR[:2]
    stress = weight * lever / 2 / ((w - 6.8) * t**2 / 6)  # one bar, all bending in one place
    return {"design_load_N": weight, "pull_on_each_top_screw_N": pull, "screw_grip_N": grip, "grip_margin": grip / weight,
            "bar_stress_MPa": stress}


def summary() -> dict:
    return {
        "moving_kg": masses(),
        "drives": axis_drives(),
        "screws": screw_limits(),
        "coupling_spring": spring(),
        "coupling_trip_N": trip_forces(),
        "frame": frame_summary(),
        "clamp": clamp_bar(),
        "cabinet": cabinet(),
        "torch_cable_mm": routing.torch_cable(),
        "fixture_kg": sum(i.kg for i in fixture.items()),
        "lowest_head_point_mm": min(bounds(i.shape)[2] for i in head.items()),
    }
