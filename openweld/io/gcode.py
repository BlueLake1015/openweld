"""Export an OpenWeld seam program as G-code for a Cartesian gantry.

This is the "transfer" demonstration: the *same* Seam + WeldProcedure that
the PAROL6 runs becomes a program for a 3-axis gantry such as the Arc One
WAAM platform (vishnu-ramasamy/arcResearch: Duet 3 6HC, RepRapFirmware 3.5,
welder relay on ``M42 P1``).  On a gantry the torch orientation is fixed by
its mount, so only positions are exported, and touch sensing becomes a
probing move (``G38.2``) on the touch-sense input.

Dialect: RepRapFirmware 3.x meta-G-code (variables + object model).  Check
the syntax against your firmware version before use; this exporter is
unit-tested for structure and ordering only (tests/test_gcode.py).

Safety: ``dry_run=True`` omits every arc command.  On real hardware the
welder relay output must go through the Weld I/O Supervisor's hardware
interlocks (key switch, E-stop chain) exactly as on the PAROL6 cell.
"""
from __future__ import annotations

import numpy as np

from ..process.path import Seam
from ..process.wps import WeldProcedure


def _f(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") if abs(v) >= 1e-9 else "0"


def export_rrf(
    seam: Seam,
    wps: WeldProcedure,
    T_machine_work: np.ndarray,
    dry_run: bool = True,
    clearance_mm: float = 20.0,
    weld_pin: int = 1,
    job_name: str = "openweld",
) -> str:
    """G-code (mm) for one straight seam on a flat plate, torch vertical.

    ``T_machine_work``: work-object frame in machine coordinates (from the
    gantry's own 3-point calibration).  The seam must lie in a horizontal
    plane of the machine (gantry torches cannot tilt)."""
    R = T_machine_work[:3, :3]
    n = R @ seam.normal
    if abs(n[2]) < 0.999:
        raise ValueError("a 3-axis gantry can only weld seams on horizontal surfaces")

    def mach(p_w):
        return (T_machine_work @ np.append(p_w, 1.0))[:3] * 1000.0

    run = wps.run_on_mm / 1000.0
    p0 = mach(seam.start - run * seam.direction)
    p1 = mach(seam.end + run * seam.direction)
    zc = max(p0[2], p1[2]) + clearance_mm
    zs0 = p0[2] + wps.search_clearance_mm
    zs1 = p1[2] + wps.search_clearance_mm
    search = wps.search_distance_mm
    fs = wps.search_speed_mm_s * 60
    fl = wps.lift_speed_mm_s * 60
    ft = wps.travel_speed_mm_s * 60
    arc = wps.arc_length_mm
    L = []
    a = L.append
    a(f"; OpenWeld export: {job_name} - {'DRY RUN (no arc commands)' if dry_run else 'LIVE - qualified operator only'}")
    a(f"; WPS: {wps.name}")
    a(f"; {wps.current_a:.0f} A (set on welder), arc {arc} mm, travel {wps.travel_speed_mm_s} mm/s, heat input ~{wps.heat_input_j_per_mm:.0f} J/mm")
    a("; Touch-sense output of the Weld I/O Supervisor must be configured as the Z probe (M558 K0 P8 ...)")
    a("G21 ; mm")
    a("G90 ; absolute")
    a(f"M42 P{weld_pin} S0 ; arc off")
    a(f"G0 Z{_f(zc)}")
    # --- pre-scan: touch the end, then the start ---------------------------
    a(f"G0 X{_f(p1[0])} Y{_f(p1[1])}")
    a(f"G1 Z{_f(zs1)} F600")
    a(f"G38.2 Z{_f(zs1 - search)} F{_f(fs)} ; touch the seam end")
    a("var h_end = move.axes[2].userPosition")
    a(f"G1 Z{_f(zs1)} F600")
    a(f"G0 Z{_f(zc)}")
    a(f"G0 X{_f(p0[0])} Y{_f(p0[1])}")
    a(f"G1 Z{_f(zs0)} F600")
    a(f"G38.2 Z{_f(zs0 - search)} F{_f(fs)} ; touch the seam start (stay in contact: lift arc)")
    a("var h_start = move.axes[2].userPosition")
    # --- lift-arc start --------------------------------------------------------
    if dry_run:
        a("; DRY RUN: the arc would be triggered here")
    else:
        a("G4 P60 ; touch-sense relay drop-out (break-before-make)")
        a(f"M42 P{weld_pin} S1 ; weld trigger (through WIS interlocks)")
        a(f"G4 P{int(wps.preflow_s * 1000)} ; pre-flow, tungsten on the work")
    a(f"G1 Z{{var.h_start + {_f(arc)}}} F{_f(fl)} ; lift to arc length")
    a(f"G4 P{int(wps.start_dwell_s * 1000)} ; start dwell")
    # --- travel, arc length held by interpolating the two touched heights --
    a(f"G1 X{_f(p1[0])} Y{_f(p1[1])} Z{{var.h_end + {_f(arc)}}} F{_f(ft)} ; weld travel")
    a(f"G4 P{int(wps.crater_dwell_s * 1000)} ; crater fill")
    if not dry_run:
        a(f"M42 P{weld_pin} S0 ; arc off")
    else:
        a("; DRY RUN: the arc would stop here")
    a(f"G4 P{int(wps.postflow_hold_s * 1000)} ; hold for post-flow gas cover")
    a(f"G0 Z{_f(zc)}")
    a(f"M42 P{weld_pin} S0 ; arc off (redundant, safe end state)")
    return "\n".join(L) + "\n"
