"""Simulated limits for the fixed head, R150 interface, detached receiver and cabinet."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
from itertools import product
from pathlib import Path

import numpy as np

from tools.clearance_trial import minimum, routes, sweep
from tools.pass_clearance import (
    MAX_LIFT,
    TARGET,
    Blocked,
    fixtures,
    floors,
    head,
    inspect_route,
    obstacles,
    propose,
    validate,
)
from tools.reservation_trial import OUT, export, read
from tools.twin_trial import scenario, studies


def reserve_material(route, excursion, reserve):
    """Absolute per-column limit. No survey or measured height can reduce it."""
    if (
        type(excursion) not in (int, float)
        or not 0 <= excursion <= 5
        or type(reserve) not in (int, float)
        or not 0 <= reserve <= 0.2
    ):
        raise Blocked("missing bound")
    upper = np.repeat([1.18, 2.36, 3.54], 78) + excursion
    return propose(route, upper, fixtures(), xy=0.30, z=reserve, during=True)


def capacity(route, reserve):
    """Invert every sweep constraint at the existing maximum work lift."""
    points = validate(route)
    _, parts = head()
    base = np.repeat([1.18, 2.36, 3.54], 78)
    _, columns, active = obstacles(route, base, fixtures(), 0.30, reserve)
    # Isolate material. Fixtures do not grow with excursion.
    floor = floors(points, parts, columns[-234:], active[-234:] - 1)
    z = points[:, 2].copy()
    z[[r[0] in ("track", "approach") for r in route]] += MAX_LIFT
    spare = np.minimum(z[:-1], z[1:]) - floor
    i = int(np.argmin(spare))
    return float(spare[i]), i + 1


def clearance():
    first = next(scenario(studies(), "nominal"))
    if first[-1]:
        raise ValueError("precondition")
    # Round up to the next hundredth, including simulated vertical deflection.
    reserve = math.ceil(100 * first[6]) / 100
    for mode, route in routes():
        limit, leg = capacity(route, reserve)
        for excursion in (None, 0, 0.5, 0.75, 0.8, 0.825, 0.85, 0.9, 1.0, 1.8):
            row = [mode, excursion, reserve, round(limit, 6), leg]
            try:
                revised, records = reserve_material(route, excursion, reserve)
            except Blocked as exc:
                yield [*row, str(exc), 0, "", "", "", "", "HOLD"]
                continue
            if excursion > limit + 1e-10:
                raise ValueError("capacity")
            lift = max(b[5] - a[5] for a, b in zip(route, revised, strict=True))
            pairs = list(sweep(np.array([r[3:] for r in revised])))
            if any(not a.isdecimal() or not b.isdecimal() for a, b, *_ in pairs):
                raise ValueError("added geometry")
            # Independent replay with a hidden rise. The same geometry applies
            # whether the observer reports the increase or misses it completely.
            wave = np.sin(np.linspace(0, np.pi, 78)) ** 2
            actual = np.cumsum([1 + 0.18 * wave] * 3, axis=0).ravel()
            actual[181:] += excursion
            audit = inspect_route(revised, actual, fixtures(), xy=0.30, z=reserve, during=True)
            if minimum(audit)["gap"] < TARGET:
                raise ValueError("challenge")
            yield [
                *row,
                "fits",
                234,
                round(lift, 6),
                minimum(records)["gap"],
                minimum(audit)["gap"],
                len(pairs),
                "HOLD",
            ]


def fit():
    for row in read(OUT.parent / "mechanics/tolerances.csv"):
        key = row["set"]
        grip, bore, shaft = {"T35": (30, 5.8, 5), "T36": (22, 6.8, 6), "T37": (126, 7.0, 6)}[key]
        radial, datum, tilt = (float(row[k]) for k in ("radial_mm", "registration_mm", "tilt_deg"))
        spare = (bore - 0.05 - shaft) / 2 - radial - datum - grip * math.tan(math.radians(tilt))
        yield [key, bore, radial, datum, tilt, row["spare_mm"], round(spare, 5), "HOLD"]


def crossing(driver, upstream, local):
    """Two capacitor RC ladder. Solve the monotone 70% step crossing in ns."""
    if any(type(x) not in (int, float) or not 0 < x <= 1000 for x in (driver, upstream, local)):
        raise ValueError("RC model")
    total = (driver * upstream + (330 + driver) * local) / 1000
    determinant = driver * 330 * upstream * local / 1e6
    slow = (total + math.sqrt(total**2 - 4 * determinant)) / 2
    fast = determinant / slow
    lo, hi = 0, 10 * slow
    for _ in range(60):
        t = (lo + hi) / 2
        residual = (slow * math.exp(-t / slow) - fast * math.exp(-t / fast)) / (slow - fast)
        if residual > 0.3:
            lo = t
        else:
            hi = t
    return hi


def delay():
    for driver, local, upstream in product((33, 66, 100), (10, 20, 50), (20, 50, 100, 200, 500)):
        t = crossing(driver, upstream, local)
        for skew in (0, 50, 150):
            yield [
                driver,
                upstream,
                local,
                skew,
                round(t, 4),
                round(200 - skew - t, 4),
                round(3300 / driver, 4),
                "HOLD",
            ]


def cooling():
    for r in read(OUT.parent / "electronics/budget.csv"):
        if r["design"] != "cooling loss":
            continue
        ambient = float(r["ambient_C"])
        # Both hypothetical cooling paths remain powered even under failure.
        loss = float(r["loss_W"]) + 8 + 8 / 9
        rail = min(float(r["rail24_W"]) - 8, float(r["rail5_W"]), float(r["ipc_W"]))
        for paths in (2, 1, 0):
            k = float(r["passive_W_K"]) + 8 * paths
            steady = ambient + loss / k
            t = ambient
            trip = ""
            for i in range(1, 121):
                t = steady + (t - steady) * math.exp(-30 * k / 12000)
                if t > 50 and not trip:
                    trip = i * 30
            yield [
                r["cpu"],
                ambient,
                r["extra"],
                r["derating"],
                r["passive_W_K"],
                paths,
                round(rail, 4),
                round(t, 4),
                round(steady, 4),
                trip,
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    export(
        out,
        "clearance",
        "mode extra_mm reserve_mm capacity_mm limiting_leg result strips lift_mm envelope_gap_mm challenge_gap_mm donor_pairs release",
        clearance(),
    )
    export(
        out, "fit", "set bore_mm radial_mm registration_mm tilt_deg previous_mm spare_mm release", fit()
    )
    export(
        out,
        "delay",
        "driver_ohm upstream_pF local_pF skew_ns threshold_ns spare_ns peak_mA release",
        delay(),
    )
    export(
        out,
        "cooling",
        "cpu ambient_C extra derating passive_W_K active_paths rail_W hour_C steady_C trip_s release",
        cooling(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
