"""M92 access swing and moving service envelope review, coordinates in CAD millimetres."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import combinations, product
from pathlib import Path

import numpy as np

from tools.product_audit import BOUNDS, OUT, ROOT, read, write
from tools.product_page import payload


def swept(box, side, degree):
    # Rotate all XZ corners at either end of a one-degree interval. Every arc
    # stays within r*(1-cos(half-angle)) of its chord, including between samples.
    lo, hi = np.asarray(box).reshape(2, 3)
    x0, z0 = 364.48331 + 650 * side, 248.38423
    corners = np.array(list(product([lo[0] - x0, hi[0] - x0], [lo[2] - z0, hi[2] - z0])))
    margin = np.max(np.linalg.norm(corners, axis=1)) * (1 - np.cos(np.pi / 360))
    points = []
    for a in np.deg2rad([degree, degree + 1]) * side:
        c, s = np.cos(a), np.sin(a)
        points.extend(corners @ np.array([[c, -s], [s, c]]) + [x0, z0])
    x, z = np.min(points, 0) - margin
    u, w = np.max(points, 0) + margin
    return np.array([[x, lo[1], z], [u, hi[1], w]])


def doors():
    fixed = {}
    movable = {}
    for group, name, *b in payload()["parts"]:
        for side in (-1, 1):
            if name.startswith((f"G12-{side}", f"G13-{side}-", f"lug{side}_", f"handle{side}")):
                movable[name] = (side, b)
                break
        else:
            fixed[name] = b
    if len(movable) != 20:
        raise ValueError("leaf components")
    bounds = np.array(list(fixed.values())).reshape(-1, 2, 3)
    ids = list(fixed)
    for name, (side, b) in movable.items():
        sweeps = np.array([swept(b, side, k) for k in range(75)])
        hit = (
            (sweeps[:, None, 0] < bounds[:, 1] - 1e-4) & (sweeps[:, None, 1] > bounds[:, 0] + 1e-4)
        ).all(2)
        for k in np.flatnonzero(hit.any(0)):
            angles = np.flatnonzero(hit[:, k])
            yield [name, ids[k], int(angles.min()), int(angles.max() + 1), len(angles), "candidate"]
        if not hit.any():
            yield [name, "", 0, 75, 0, "no fixed candidate"]


def services():
    # Remove common X and Y carriage translation. The Z loop's X envelope is
    # independent of its bend position. X faces of the tray and pads are fixed.
    pieces = {
        r["ref"]: np.array([float(r[k]) for k in BOUNDS]).reshape(2, 3)
        for r in read(OUT / "assembly.csv")
        if r["ref"].startswith("Z-")
    }
    if len(pieces) != 4:
        raise ValueError("Z envelope count")
    for a, b in combinations(pieces, 2):
        s, t = pieces[a], pieces[b]
        gap = max(s[0, 0] - t[1, 0], t[0, 0] - s[1, 0])
        yield [
            a,
            b,
            round(gap, 5),
            "nominal contact plane" if gap == 0 else "separated" if gap > 0 else "review",
        ]


def dynamics():
    # Single-mode base excitation sensitivity. Parameters are hypotheses only.
    for r in read(ROOT / "cad/arc_one/service/beam.csv"):
        f = float(r["mode_Hz"])
        for damping, hz in product((0.02, 0.08), (5, 20, 50, 100, f)):
            ratio = hz / f
            gain = ratio**2 / np.hypot(1 - ratio**2, 2 * damping * ratio)
            yield [
                r["payload_kg"],
                r["thickness_mm"],
                f,
                damping,
                hz,
                round(gain, 6),
                round(gain * 0.01, 6),
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "doors.csv",
        ["component", "fixed_at_reference", "first_degree", "last_degree", "bins", "result"],
        doors(),
    )
    write(out / "service.csv", ["a", "b", "common_frame_x_gap_mm", "result"], services())
    write(
        out / "vibration.csv",
        [
            "payload_kg",
            "thickness_mm",
            "mode_Hz",
            "damping",
            "excitation_Hz",
            "relative_gain",
            "peak_mm_at_10um",
        ],
        dynamics(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
