"""Small-displacement 3D beam model of the gantry load path, in CAD axes and SI units."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
from scipy.linalg import eigh, solve

from tools.m92_motion import BOUNDS, CENTER, HIGH, LOW, MODEL
from tools.production import CAD, export, read
from tools.production import OUT as SOURCE


def element(a, b, side, wall):
    """12 DOF, isotropic hollow square section with thin-wall closed torsion approximation."""
    length = np.linalg.norm(b - a)
    if not length > 0 or not 0 < 2 * wall < side:
        raise ValueError("invalid beam")
    x = (b - a) / length
    y = np.cross(np.eye(3)[np.argmin(abs(x))], x)
    y /= np.linalg.norm(y)
    basis = np.array([x, y, np.cross(x, y)])
    transform = np.kron(np.eye(4), basis)
    area = side**2 - (side - 2 * wall) ** 2
    moment = (side**4 - (side - 2 * wall) ** 4) / 12
    torsion = wall * (side - wall) ** 3
    e = 69e9
    k = np.zeros((12, 12))
    for j, value in [(0, e * area), (3, e / 2.66 * torsion)]:
        k[np.ix_([j, j + 6], [j, j + 6])] = value / length * np.array([[1, -1], [-1, 1]])
    for ids, s in [([1, 5, 7, 11], length), ([2, 4, 8, 10], -length)]:
        k[np.ix_(ids, ids)] = (
            e
            * moment
            / length**3
            * np.array(
                [
                    [12, 6 * s, -12, 6 * s],
                    [6 * s, 4 * s * s, -6 * s, 2 * s * s],
                    [-12, -6 * s, 12, -6 * s],
                    [6 * s, 2 * s * s, -6 * s, 4 * s * s],
                ]
            )
        )
    return transform, k, area, moment, area * length * 2700


def geometry(pose, braced):
    """Use M92 centre lines, tying joints to shared ideal nodes."""
    if np.any(pose < LOW) or np.any(pose > HIGH):
        raise ValueError("travel")
    boxes = {
        r["ref"]: np.array([float(r[k]) for k in BOUNDS]).reshape(2, 3)
        for r in read(MODEL / "solids.csv")
    }
    x, y, z = pose - CENTER
    gantry = boxes["520"].mean(0) + [0, 0, -y]
    column = boxes["820"].mean(0) + [x, z, -y]
    tip = boxes["T1-nozzle-space"].mean(0) + [x, z - 25, -y]
    nodes = {}
    beams = []

    def add(ref, a, b, d=40):
        beams.append((ref, a, b, d))

    for j, ref in enumerate(("0", "250", "249", "251")):
        o = boxes[ref].mean(0)
        for k, level in enumerate([0, 80, 570, 825]):
            nodes[j, k] = [o[0], level, o[2]]
            if k:
                add(ref, (j, k - 1), (j, k))
    for j in range(2):
        for k, ref in [(1, str(3 + j)), (2, str(7 + j))]:
            if k == 1:
                add(ref, (j, k), (j + 2, k))
            else:
                nodes["rail", j] = [nodes[j, k][0], 570, gantry[2]]
                add(ref, (j, k), ("rail", j))
                add(ref, ("rail", j), (j + 2, k))
        for k, ref in [(0, str(1 if j == 0 else 6)), (3, str(2 if j == 0 else 5))]:
            add(ref, (2 * j, k), (2 * j + 1, k), 30)
        if braced:
            add("side brace", (j, 1), (j + 2, 2), 30)
            add("end brace", (j * 2, 1), (j * 2 + 1, 3), 30)
        nodes["shoe", j] = [nodes[j, 2][0], gantry[1], gantry[2]]
        add("carriage", ("rail", j), ("shoe", j))
    nodes["bridge"] = [column[0], gantry[1], gantry[2]]
    for j in range(2):
        add("520", ("shoe", j), "bridge", 40)
    nodes["slide"] = [column[0], gantry[1], column[2]]
    add("cross slide", "bridge", "slide")
    nodes["base"] = [column[0], boxes["820"][0, 1] + z, column[2]]
    nodes["top"] = [column[0], boxes["820"][1, 1] + z, column[2]]
    nodes["seat"] = [column[0], tip[1] + 265, column[2]]
    nodes["tool"] = tip
    add("820", "base", "seat", 40)
    add("820", "seat", "slide", 40)
    add("820", "slide", "top", 40)
    add("T30 equivalent", "seat", "tool", 35)
    return {k: np.asarray(p) / 1000 for k, p in nodes.items()}, beams


def analyze(pose, braced, wall, payload, n=2):
    if n not in (1, 2, 4) or not 0 < payload <= 15:
        raise ValueError("load")
    nodes, members = geometry(pose, braced)
    links = []
    for j, (ref, a, b, d) in enumerate(members):
        start = a
        for step in range(1, n + 1):
            end = b if step == n else ("mesh", j, step)
            if step < n:
                nodes[end] = nodes[a] + (nodes[b] - nodes[a]) * step / n
            links.append((ref, start, end, d / 1000))
            start = end
    idx = {key: np.arange(6) + 6 * i for i, key in enumerate(nodes)}
    size = len(nodes) * 6
    k = np.zeros((size, size))
    mass = np.zeros(size)
    data = []
    for ref, a, b, side in links:
        t, local, area, I, m = element(nodes[a], nodes[b], side, wall / 1000)
        ids = np.r_[idx[a], idx[b]]
        k[np.ix_(ids, ids)] += t.T @ local @ t
        # Lump half of each span at each endpoint. Keep finite section inertia.
        for key in (a, b):
            mass[idx[key]] += m / 2 * np.array([1, 1, 1, side**2 / 6, side**2 / 6, side**2 / 6])
        data.append((ref, a, b, ids, local @ t, area, I, side))
    mass[idx["tool"][:3]] += payload
    mass[idx["slide"][:3]] += 2.0
    free = np.setdiff1d(np.arange(size), np.concatenate([idx[j, 0] for j in range(4)]))
    K = k[np.ix_(free, free)]
    values = eigh(K, np.diag(mass[free]), subset_by_index=[0, 2], eigvals_only=True)
    if values[0] <= 0:
        raise ValueError("free mechanism")
    loads = np.zeros((size, 2))
    loads[1::6, 0] = -9.81 * mass[1::6]
    loads[idx["tool"][:3], 1] = payload * np.array([3, -2, 2])
    u = np.zeros_like(loads)
    u[free] = solve(K, loads[free], assume_a="pos")
    residual = k @ u - loads
    if np.max(abs(residual[free])) > 1e-5:
        raise ValueError("equilibrium")
    report = []
    for ref, a, b, ids, op, area, I, side in data:
        forces = (op @ u[ids].sum(1)).reshape(2, 6)
        stress = abs(forces[:, 0]) / area + np.sum(abs(forces[:, 4:]), axis=1) * side / (2 * I)
        report.append(
            [
                ref,
                *np.round(1000 * nodes[a], 4),
                *np.round(1000 * nodes[b], 4),
                *np.round(1000 * u[idx[a][:3]].sum(1), 5),
                *np.round(1000 * u[idx[b][:3]].sum(1), 5),
                round(float(max(stress) / 1e6), 5),
            ]
        )
    tool = u[idx["tool"][:3], :] * 1000
    return [
        *np.round(np.sqrt(values) / (2 * np.pi), 4),
        *np.round(tool[:, 0], 6),
        *np.round(tool[:, 1], 6),
        max(r[-1] for r in report),
    ], report


def fit():
    # Worst-case displacement at four aligned bores. Compare tolerance allocations,
    # including a radial registration error shared by all plates.
    for ref, qty, d in [("T35", 2, 0.5), ("T36", 2, 0.6), ("T37", 3, 0.6)]:
        for location, datum, tilt in product([0.05, 0.15], [0.03, 0.10], [0.01, 0.06]):
            grip = {"T35": 30, "T36": 22, "T37": 126}[ref]
            loss = location + datum + grip * np.tan(np.deg2rad(tilt))
            gap = (d - 0.05) / 2 - loss
            yield [
                ref,
                qty,
                location,
                datum,
                tilt,
                round(float(gap), 5),
                "candidate" if gap > 0 else "conflict",
                "HOLD",
            ]


def rotation():
    # The proposed ring centre coincides with the PAP envelope centre. Evaluate
    # carriage travel required to preserve the torch point during rotation.
    for r in read(SOURCE.parent / "adaptive/rotary.csv"):
        i = int(r["station"])
        target = np.array([float(r[k]) for k in ("dx_mm", "dy_mm", "dz_mm")]) * 385 / 300
        yield [
            i,
            *np.round(target, 5),
            round(float(np.linalg.norm(target)), 5),
            "outside Y" if abs(target[1]) > 5 else "check pose",
            "HOLD",
        ]


OUT = SOURCE.parent / "mechanics"


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    modes = []
    masses = json.loads((CAD / "load-study.json").read_text())["cases"]
    for pose, braced, wall, load in product(
        ("low", "reference", "high"), (False, True), (1.5, 3.0), (0, 2)
    ):
        for n in (1, 2, 4):
            row, details = analyze(
                {"low": LOW, "reference": CENTER, "high": HIGH}[pose],
                braced,
                wall,
                masses[load]["kg"],
                n,
            )
            modes.append([pose, int(braced), wall, masses[load]["kg"], n, *row])
            if pose == "reference" and wall == 1.5 and load == 2 and n == 2 and not braced:
                export(
                    out, "members", "member x0 y0 z0 x1 y1 z1 dx0 dy0 dz0 dx1 dy1 dz1 peak_MPa", details
                )
    export(
        out,
        "modes",
        "pose braces wall_mm payload_kg mesh mode1_Hz mode2_Hz mode3_Hz gravity_x gravity_y gravity_z dynamic_x dynamic_y dynamic_z peak_MPa",
        modes,
    )
    export(
        out,
        "tolerances",
        "set members radial_mm registration_mm tilt_deg spare_mm status release",
        fit(),
    )
    export(out, "rotation", "station dx_mm dy_mm dz_mm shift_mm correction release", rotation())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
