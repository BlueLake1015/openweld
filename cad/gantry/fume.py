"""Fume extraction: airflow, pressure loss, filter and how long to wait before opening the door.

Calculated from the enclosure geometry. The values under ASSUMED are book values or
estimates, not measurements. Check the airflow with an anemometer before the first weld.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math

from . import guard, mounts

AIR = 1.2  # kg/m3

ASSUMED = {
    "fume_mg_s": 6.0,  # solid wire 1.0 mm at 190 A in mixed gas, estimate
    "manganese_share": 0.10,  # of the fume from mild steel wire
    "manganese_limit_mg_m3": 0.05,  # respirable, EU indicative limit. Use your local one
    "leak_area_m2": 0.012,  # door gap 1.5 mm all round, cable openings
    "capture_m_s": 0.5,  # inward speed that keeps fume from leaving through an opening
    "mixing": 3.0,  # the air does not mix evenly: takes this many times longer to clear
    "torch_draught_m_s": 0.5,  # stronger draughts blow the shielding gas away
    "duct_length_m": 4.0,
    "duct_bends": 3,
    "duct_friction": 0.06,  # flexible hose, about three times a smooth pipe
}
DUCT_D = 0.150
FLOW_M3_H = 650.0  # chosen duty point
LOSS = {"trap entry": 0.5, "trap turns": 2.6, "trap exit": 1.0, "deflector": 2.0, "roof collar": 0.5, "bend": 0.35, "duct end": 1.0}


def areas() -> dict:
    """Free openings on the way of the air, m2."""
    x0, z0, x1, z1 = guard.INLET
    slot = (x1 - x0 + 78) * (guard.TRAP_DEPTH - 1)  # open bottom of the light trap
    around = 2 * (x1 - x0 + z1 - z0) * mounts.SPACER  # between panel and deflector
    return {"trap": slot * 1e-6, "panel": (x1 - x0) * (z1 - z0) * 1e-6, "deflector": around * 1e-6, "duct": math.pi / 4 * DUCT_D**2}


def volume() -> float:
    return (guard.X1 - guard.X0) * (guard.Y1 - guard.Y0) * (guard.Z1 - guard.Z0) * 1e-9


def dynamic(speed) -> float:
    return AIR * speed**2 / 2


def losses(flow_m3_h=FLOW_M3_H) -> dict:
    """Pressure loss in Pa. Everything is taken as coming through the light trap, which is the worst case."""
    a, q, k = areas(), flow_m3_h / 3600, LOSS
    trap, ring, duct = (dynamic(q / a[n]) for n in ("trap", "deflector", "duct"))
    inlet = trap * (k["trap entry"] + k["trap turns"] + k["trap exit"]) + ring * k["deflector"]
    pipe = ASSUMED["duct_friction"] * ASSUMED["duct_length_m"] / DUCT_D + ASSUMED["duct_bends"] * k["bend"] + k["duct end"]
    return {"inlet": inlet, "roof collar": duct * k["roof collar"], "duct": duct * pipe}


def clearing_time(flow_m3_h=FLOW_M3_H) -> dict:
    """From the end of the arc until the air in the enclosure is below the manganese limit."""
    s, q = ASSUMED, flow_m3_h / 3600
    while_welding = s["fume_mg_s"] / q
    allowed = s["manganese_limit_mg_m3"] / s["manganese_share"]
    seconds = s["mixing"] * volume() / q * math.log(while_welding / allowed)
    return {"fume_while_welding_mg_m3": while_welding, "fume_allowed_mg_m3": allowed, "seconds": seconds}


def summary() -> dict:
    a, s, q = areas(), ASSUMED, FLOW_M3_H / 3600
    lost = losses()
    clear = clearing_time()
    least = s["capture_m_s"] * (a["trap"] + s["leak_area_m2"]) * 3600
    outside = sum(lost.values())
    collar = lost["inlet"] + lost["roof collar"] + dynamic(q / a["duct"])  # static pressure in the collar
    return {
        "assumed": dict(s),
        "enclosure_m3": volume(),
        "areas_m2": a,
        "least_flow_to_hold_the_fume_m3_h": least,
        "chosen_flow_m3_h": FLOW_M3_H,
        "air_changes_per_minute": q * 60 / volume(),
        "speeds_m_s": {"light trap": q / a["trap"], "past the deflector": q / a["deflector"], "duct": q / a["duct"],
                       "average upwards in the enclosure": q / (volume() / (guard.Z1 - guard.Z0) * 1000)},
        "pressure_loss_Pa": {**lost, "total outside the extractor": outside},
        "door_pull_N": lost["inlet"] * (guard.DOOR_X[1] - guard.DOOR_X[0]) * guard.H * 1e-6,
        "extractor": {"flow_m3_h": FLOW_M3_H, "free_pressure_Pa": 50 * math.ceil(1.25 * outside / 50),
                      "filter": "welding fume class W3 to ISO 21904, the highest class (99 % separation or more)"},
        "airflow_switch": {"suction_at_the_collar_Pa": collar, "trips_below_flow_m3_h": 0.7 * FLOW_M3_H, "set_to_Pa": collar * 0.7**2},
        "clearing": clear,
        "run_on_before_the_door_opens_s": 30 * math.ceil(clear["seconds"] / 30),
    }
