"""Thermal estimates: is the PETG wrist safe, and what bead should we expect?

1. Arc plume over the wrist (buoyant point-source plume, Morton-Taylor-
   Turner / Heskestad form):

       dT0(z) = 9.1 * (T_inf / (g cp^2 rho^2))^(1/3) * Qc^(2/3) * z^(-5/3)
       dT(r, z) = dT0(z) * exp(-(r / (0.12 z))^2)

   Qc = convective heat release (W).  We assume 30 % of the arc power
   leaves as rising hot gas (conservative: GTAW puts ~60 % into the work).

2. Radiant flux at distance d (isotropic point source, fraction f_rad of the
   arc power):  q = f_rad * P / (4 pi d^2).

3. Rosenthal thin-plate solution for a moving line source (full-penetration
   weld in a sheet of thickness d):

       T - T0 = q / (2 pi k d) * exp(-v xi / 2a) * K0(v r / 2a)

   xi = coordinate along travel relative to the arc, r = distance from it,
   a = k / (rho c).  The melt isotherm's widest point gives the fusion width.
   It ignores latent heat and the copper backing bar (which removes heat),
   so treat it as an upper estimate that brackets the qualification trials.

These are teaching models with stated assumptions, not substitutes for the
physical tests in docs/build/04-validation.md.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

G = 9.81
CP_AIR = 1005.0
RHO_AIR = 1.2
T_AMB_K = 293.15


def plume_excess_temperature(Qc_w: float, height_m: float, radial_m: float = 0.0) -> float:
    """Excess temperature (K) of the plume at height z above the source and
    horizontal distance r from its axis."""
    if height_m <= 0:
        return float("inf")
    c = 9.1 * (T_AMB_K / (G * CP_AIR**2 * RHO_AIR**2)) ** (1.0 / 3.0)
    dT0 = c * Qc_w ** (2.0 / 3.0) * height_m ** (-5.0 / 3.0)
    b = 0.12 * height_m
    return float(dT0 * np.exp(-((radial_m / b) ** 2)))


def radiant_flux(P_arc_w: float, distance_m: float, f_rad: float = 0.2) -> float:
    """Radiant heat flux (W/m^2) at ``distance_m`` from the arc."""
    return f_rad * P_arc_w / (4.0 * np.pi * distance_m**2)


@dataclass
class Material:
    name: str
    k: float  # W/m K
    rho: float  # kg/m3
    c: float  # J/kg K
    T_melt: float  # degC (solidus, conservative)

    @property
    def alpha(self) -> float:
        return self.k / (self.rho * self.c)


AISI304 = Material("AISI 304", k=16.2, rho=7900.0, c=500.0, T_melt=1400.0)
MILD_STEEL = Material("S235 / DC01", k=45.0, rho=7850.0, c=480.0, T_melt=1480.0)


def rosenthal_thin_plate(q_w: float, v_m_s: float, d_m: float, mat: Material, xi: np.ndarray, y: np.ndarray, T0: float = 20.0) -> np.ndarray:
    """Temperature field (degC) around a moving line source (Rosenthal 2-D)."""
    from scipy.special import k0

    a = mat.alpha
    r = np.sqrt(xi**2 + y**2)
    r = np.maximum(r, 1e-5)
    return T0 + q_w / (2 * np.pi * mat.k * d_m) * np.exp(-v_m_s * xi / (2 * a)) * k0(v_m_s * r / (2 * a))


def fusion_width_thin_plate(q_w: float, v_m_s: float, d_m: float, mat: Material, T0: float = 20.0) -> float:
    """Full width (m) of the melt isotherm from the Rosenthal thin-plate model."""
    xi = np.linspace(-0.006, 0.003, 361)
    best = 0.0
    for x in xi:
        # largest y with T >= T_melt at this xi (bisection on y)
        lo, hi = 0.0, 0.01
        if rosenthal_thin_plate(q_w, v_m_s, d_m, mat, np.array([x]), np.array([1e-5]), T0)[0] < mat.T_melt:
            continue
        for _ in range(50):
            mid = 0.5 * (lo + hi)
            if rosenthal_thin_plate(q_w, v_m_s, d_m, mat, np.array([x]), np.array([mid]), T0)[0] >= mat.T_melt:
                lo = mid
            else:
                hi = mid
        best = max(best, lo)
    return 2.0 * best


@dataclass
class WristThermal:
    height_m: float
    radial_m: float
    distance_m: float
    plume_dT_K: float
    radiant_w_m2: float
    ok: bool


def wrist_exposure(p_arc_base: np.ndarray, p_wrist_base: np.ndarray, P_arc_w: float, f_conv: float = 0.3, f_rad: float = 0.2, max_dT_K: float = 5.0, max_rad_w_m2: float = 500.0) -> WristThermal:
    """Plume temperature rise and radiant flux at the wrist.

    Acceptance: plume adds < 5 K (the J4/J5 motors already run within
    7-8 K of PETG's 80 degC softening point after 2 h, PAROL6 docs) and
    radiant flux < 500 W/m^2 (half of full sunlight; the aluminium heat
    shield then blocks the direct line of sight anyway)."""
    d = p_wrist_base - p_arc_base
    h = float(d[2])
    r = float(np.linalg.norm(d[:2]))
    dist = float(np.linalg.norm(d))
    dT = plume_excess_temperature(f_conv * P_arc_w, h, r)
    q = radiant_flux(P_arc_w, dist, f_rad)
    return WristThermal(h, r, dist, dT, q, dT < max_dT_K and q < max_rad_w_m2)
