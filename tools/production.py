"""Batch 30 design calculations for the review fixture. No fabrication authority."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
import re
import subprocess
import tempfile
from collections import Counter
from decimal import Decimal
from itertools import product
from pathlib import Path

import numpy as np

from tools.pilot_cabinet import ROOT, read, write
from tools.product_audit import CELL, coord

OUT = ROOT / "docs/results/production"
CAD = ROOT / "cad/arc_one/conversion"


def structure():
    # The scanner load is supported on four T33 annular cantilevers.
    # Stiffness factors represent an unknown effective joint compliance.
    r = next(r for r in read(CAD / "head.csv") if r["name"] == "T33-post-1")
    length = (float(r["zmax"]) - float(r["zmin"])) / 1000
    diameter = (float(r["xmax"]) - float(r["xmin"])) / 1000
    hole = float(next(r for r in read(CAD / "bores.csv") if r["part"] == "T33")["diameter_mm"]) / 1000
    inertia = math.pi * (diameter**4 - hole**4) / 64
    for mass, fraction, accel in product((1.0, 2.0, 4.0), (1.0, 0.25, 0.05), (0, 5)):
        force = mass * (9.81 + accel)
        stiffness = fraction * 4 * 3 * 69e9 * inertia / length**3
        mode = math.sqrt(stiffness / mass) / (2 * math.pi)
        stress = force / 4 * length * diameter / 2 / inertia / 1e6
        for hz in (25, 50, 100, 200):
            ratio = hz / mode
            dynamic = 1 / math.hypot(1 - ratio * ratio, 0.06 * ratio)
            yield [
                mass,
                fraction,
                accel,
                hz,
                *[
                    round(x, 6)
                    for x in (mode, stress, 1000 * force / stiffness, 0.01 * ratio**2 * dynamic)
                ],
            ]


def fit():
    # One common bolt axis nominally fixed. Circular radial position zone per bore.
    for ref, stack, d, shaft in [
        ("T35", [10, 20], 5.5, 5),
        ("T36", [10, 12], 6.6, 6),
        ("T37", [10, 110, 6], 6.6, 6),
    ]:
        for location in (0.05, 0.15, 0.25):
            allowed = (d - 0.05 - shaft) / 2 - location
            yield [
                ref,
                4,
                f"M{shaft}",
                d,
                sum(stack),
                round(0.1 * len(stack), 3),
                location,
                round(allowed, 4),
                "interference possible" if allowed <= 0 else "positive model margin",
                "HOLD",
            ]


def headers():
    pins = {}
    for path in CELL.glob("OW-*/*.kicad_pcb"):
        for fp in re.split(r'(?m)^\t\(footprint "', path.read_text())[1:]:
            name = fp.split('"')[0].split(":")[-1]
            if not re.fullmatch("H[0-9]+", name):
                continue
            head, *pads = fp.split('\n\t\t(pad "')
            key = (path.stem, re.search(r'property "Reference" "([^"]+)"', head)[1])
            n = int(name[1:])
            if key in pins or len(pads) != n:
                raise ValueError("header pin count")
            xy = np.asarray([coord(p) for p in pads])
            if not np.allclose(np.diff(xy, axis=0), [0, 2.54], rtol=0, atol=1e-6):
                raise ValueError(f"header pitch {key}")
            drill = {float(re.search(r"\(drill ([\d.]+)\)", p)[1]) for p in pads}
            if len(drill) != 1:
                raise ValueError("mixed drills")
            pins[key] = (n, drill.pop())
    return pins


def components():
    pins = headers()
    for r in read(OUT.parent / "product/placements.csv"):
        key = r["board"], r["ref"]
        ident = r["listed_id"] or r["candidate_supplier_id"]
        source = "listed" if r["listed_id"] else "existing candidate"
        n = hole = ""
        if not int(r["fit_total"]):
            source = "DNP"
        elif r["footprint"].startswith("H"):
            n, hole = pins.pop(key)
            if r["footprint"] != f"H{n}":
                raise ValueError("footprint mismatch")
            if not ident:
                ident = "SSQ-120-03-S-S" if n == 20 else f"TSW-{100 + n}-07-G-S"
                source = "socket study" if n == 20 else "header study"
        elif not ident:
            ident = {"100n": "CL21B104KBCNNNC", "33R": "RC0805FR-0733RL"}[r["value"]]
            source = "passive study"
        yield [*key, r["value"], r["footprint"], n, hole, ident, source, int(r["fit_total"]), "HOLD"]
    if pins:
        raise ValueError("unassigned headers")


def power():
    plc = json.loads((OUT.parent / "intake/plc.json").read_text())
    loads = [float(r["known_load_W"]) for r in read(CELL / "CAB3/loads.csv")]
    for model, demand in [("legacy", loads[0]), ("G2 study", plc["scenario_known_24V_W"])]:
        for ambient, extra, derate, conductance in product(
            (25, 40), (0, 0.25, 0.5), (1, 0.8, 0.6), (3, 8)
        ):
            rails = np.array([demand, *loads[1:]]) * (1 + extra)
            margin = np.array([120, 15, 150]) * derate - rails
            # 90% conversion, enclosed IPC, half of other loads inside, independent drive losses.
            loss = rails.sum() / 9 + rails[2] + sum(rails[:2]) * 0.5 + 4 * 8
            tau = 12000 / conductance
            peak = ambient
            for _ in range(8):
                for seconds, load in [(1200, loss), (600, loss * 0.4)]:
                    ambient_rise = load / conductance
                    peak = (
                        ambient
                        + ambient_rise
                        + (peak - ambient - ambient_rise) * math.exp(-seconds / tau)
                    )
                    if seconds == 1200:
                        hot = peak
            yield [
                model,
                ambient,
                extra,
                derate,
                conductance,
                *np.round([*margin, loss, hot, ambient + loss / conductance], 4),
                "HOLD",
            ]


def signal():
    # First-order single pole and ideal square source, both polarities.
    for r, c, skew in product((680, 1000, 1500), (20, 50, 100, 200, 500), (0, 50, 150)):
        tau = (33 + r) * c / 1000
        delay = -math.log(0.3) * tau
        worst = delay + skew
        yield [
            r,
            c,
            skew,
            round(delay, 3),
            round(worst, 3),
            math.ceil(worst / 200),
            round(200 - worst, 3),
            "HOLD",
        ]


def export(out, name, cols, rows):
    write(out / (name + ".csv"), cols.split(), rows)


def generate(out):
    out.mkdir(parents=True, exist_ok=True)
    export(
        out,
        "post",
        "load_kg stiffness_fraction acceleration_m_s2 forcing_Hz mode_Hz bending_MPa static_mm relative_mm",
        structure(),
    )
    export(
        out,
        "fasteners",
        "set qty study bore_mm grip_mm grip_plus_minus_mm radial_error_mm residual_mm result release",
        fit(),
    )
    export(
        out,
        "thermal",
        "model ambient_C extra_load derating W_per_K margin_24_W margin_5_W margin_IPC_W loss_W peak_C steady_C release",
        power(),
    )
    export(
        out,
        "signal",
        "series_ohm load_pF skew_ns threshold_ns total_ns ticks spare_ns release",
        signal(),
    )
    rows = list(components())
    export(
        out,
        "components",
        "board ref value footprint pins drill_mm study_part basis fitted release",
        rows,
    )
    count = Counter()
    for row in rows:
        if row[-2]:
            count[row[6]] += row[-2]
    items = []
    for r in read(OUT.parent / "product/takeoff.csv"):
        cost = r["catalog_each_EUR"]
        items.append(
            [
                r["scope"],
                r["id"],
                r["part"],
                r["qty"],
                cost,
                Decimal(cost) * int(r["qty"]) if cost else "",
                "HOLD",
            ]
        )
    items.extend(["bench detail only", "", k, v, "", "", "HOLD"] for k, v in sorted(count.items()))
    export(
        out,
        "materials",
        "scope id study_part quantity historical_each_EUR historical_extended_EUR release",
        items,
    )
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "watch"
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-std=c11",
                "-DOW_FULL_FIELD",
                "-DOW_WATCH",
                ROOT / "firmware/latch/watch_trial.c",
                "-o",
                exe,
            ],
            check=True,
        )
        (out / "watch.csv").write_bytes(subprocess.check_output([exe]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
