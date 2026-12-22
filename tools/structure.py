"""Cantilever finite elements and fixture sensitivity for geometry review only."""

# SPDX-License-Identifier: Apache-2.0
from itertools import product

import numpy as np
from scipy.linalg import eigh

from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "cad/arc_one/service"


def beam(load, thickness, n):
    """SI units. Euler-Bernoulli transverse displacement and rotation, consistent mass."""
    length, width, E, rho = 0.12, 0.06, 69e9, 2700
    h = length / n
    inertia = width * thickness**3 / 12
    k = (
        E
        * inertia
        / h**3
        * np.array(
            [
                [12, 6 * h, -12, 6 * h],
                [6 * h, 4 * h * h, -6 * h, 2 * h * h],
                [-12, -6 * h, 12, -6 * h],
                [6 * h, 2 * h * h, -6 * h, 4 * h * h],
            ]
        )
    )
    m = (
        rho
        * width
        * thickness
        * h
        / 420
        * np.array(
            [
                [156, 22 * h, 54, -13 * h],
                [22 * h, 4 * h * h, 13 * h, -3 * h * h],
                [54, 13 * h, 156, -22 * h],
                [-13 * h, -3 * h * h, -22 * h, 4 * h * h],
            ]
        )
    )
    K = np.zeros((2 * n + 2, 2 * n + 2))
    M = np.zeros_like(K)
    for i in range(0, n * 2, 2):
        K[i : i + 4, i : i + 4] += k
        M[i : i + 4, i : i + 4] += m
    M[-2, -2] += load
    F = np.zeros(2 * n)
    F[-2] = load * 9.81
    y = np.linalg.solve(K[2:, 2:], F)[-2]
    analytic = F[-2] * length**3 / (3 * E * inertia)
    if abs(y / analytic - 1) > 1e-7:
        raise ValueError("beam verification failed")
    mode = eigh(K[2:, 2:], M[2:, 2:], eigvals_only=True, subset_by_index=[0, 0])[0]
    return y * 1000, np.sqrt(mode) / (2 * np.pi), F[-2] * length * thickness / (2 * inertia * 1e6)


def generate():
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for mass, mm in product([2, 4, 8], [6, 8, 10]):
        a, b = [beam(mass, mm / 1000, n) for n in (8, 16)]
        rows.append([mass, mm, *np.round(b, 6), round(abs(a[1] - b[1]), 7)])
    write(
        OUT / "beam.csv",
        ["payload_kg", "thickness_mm", "tip_mm", "mode_Hz", "root_MPa", "mesh_change_Hz"],
        rows,
    )
    rows = []
    for allowance, dt, extra, clamp in product([0, 1], [0, 100, 250, 450], [-0.2, 0.2], [100, 300]):
        # Free longitudinal expansion of a 100 mm coupon and a simple heel/toe lever.
        change = (100 + extra) * 17e-6 * dt
        gap = allowance - extra - change
        toe = clamp * (65 - 56) / (65 - 40)
        rows.append(
            [
                allowance,
                dt,
                extra,
                clamp,
                round(change, 5),
                round(gap, 5),
                round(toe, 3),
                "interference" if gap <= 0 else "gap",
            ]
        )
    write(
        OUT / "fit.csv",
        [
            "allowance_mm",
            "delta_K",
            "length_error_mm",
            "bolt_force_N",
            "free_growth_mm",
            "remaining_mm",
            "toe_force_N",
            "state",
        ],
        rows,
    )


if __name__ == "__main__":
    generate()
