"""One-way virtual cell review with latched alarms. No actuator or field transport."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
from pathlib import Path

import numpy as np

from openweld.tracking.guarded import RiseReview
from tools.control_trial import TOP, export, fixtures, limits, propose, read, routes
from tools.production import OUT as SOURCE

OUT = SOURCE.parent / "twin"
SCENARIOS = (
    "nominal",
    "unbounded rise",
    "missing survey",
    "overload",
    "cooling loss",
    "flexure",
    "slow signal",
    "clock fault",
    "unexpected rise",
    "common bias",
)


def one(name, rows, **filters):
    result = [r for r in rows[name] if all(r[k] == str(v) for k, v in filters.items())]
    if len(result) != 1:
        raise ValueError(name)
    return result[0]


def studies():
    return {
        name: read(OUT.parent / f"{folder}/{name}.csv")
        for folder, name in [
            ("mechanics", "modes"),
            ("electronics", "budget"),
            ("electronics", "response"),
            ("control", "motion"),
            ("control", "timing"),
        ]
    }


def scenario(rows, case):
    if case not in SCENARIOS:
        raise ValueError("case")
    power = one(
        "budget",
        rows,
        cpu="legacy",
        design={"overload": "original", "cooling loss": "cooling loss"}.get(case, "separate IPC"),
        ambient_C="40.0",
        extra="0.5",
        derating="0.6",
        passive_W_K="3",
    )
    signal = one(
        "response", rows, series_ohm=1000 if case == "slow signal" else 330, load_pF=200, skew_ns=50
    )
    flex = one(
        "modes",
        rows,
        pose="reference",
        braces=1,
        wall_mm="1.5" if case == "flexure" else "3.0",
        payload_kg="7.444",
        mesh=4,
    )
    track = one("motion", rows, seed=41, case="accelerating")
    clock = one("timing", rows, seed=0 if case == "clock fault" else 1)
    rails = [float(power[k]) for k in ("rail24_W", "rail5_W", "ipc_W")]
    if (
        not np.isfinite(
            rails
            + [float(flex[k]) for k in ("dynamic_x", "dynamic_y", "dynamic_z")]
            + [
                float(track["peak_mm"]),
                float(power["loss_W"]),
                float(power["total_W_K"]),
                float(signal["spare_ns"]),
            ]
        ).all()
        or float(power["total_W_K"]) <= 0
    ):
        raise ValueError("invalid simulation input")
    margin = min(rails)
    flex_x = abs(float(flex["dynamic_x"])) + float(track["peak_mm"])
    flex_y = abs(float(flex["dynamic_z"])) + float(track["peak_mm"])
    flex_z = abs(float(flex["dynamic_y"])) + float(track["peak_mm"])
    temp = 40.0
    capacity = float(power["total_W_K"])
    loss = float(power["loss_W"])
    faults = []
    if margin < 0:
        faults.append("rail capacity")
    if float(signal["spare_ns"]) < 0:
        faults.append("signal delay")
    if clock["planned"] != "complete" or int(clock["min_ticks"]) < 7:
        faults.append("exposure timing")
    if max(flex_y, flex_z) > 0.20 or flex_x > 0.30:
        faults.append("deflection")
    for step in range(1, 121):
        # 30 s time increments. The latch records the first modeled failure.
        steady = 40 + loss / capacity
        temp = steady + (temp - steady) * math.exp(-30 * capacity / 12000)
        if temp > 50 and not faults:
            faults.append("temperature")
        yield [
            case,
            step * 30,
            round(temp, 4),
            round(margin, 4),
            signal["spare_ns"],
            round(flex_y, 6),
            round(flex_z, 6),
            clock["min_ticks"],
            faults[0] if faults else "",
        ]


def deposition(route):
    # A proposed upper bound for EACH strip, supplied before a section starts.
    # No completed-layer observation is available for layer 1.
    wave = np.sin(np.linspace(0, np.pi, 78)) ** 2
    normal = np.cumsum([1 + 0.18 * wave] * 3, axis=0)
    rng = np.random.default_rng(815)
    surveys = normal[:2] + rng.uniform(-0.025, 0.025, (2, 78))
    expected = np.r_[np.full(78, 1.10), surveys[0] + 1.10, surveys[1] + 1.10]
    revised, _ = propose(route, expected, fixtures(), xy=0.30)
    budget = limits(revised, expected, xy=0.30)
    legs = [i for i, r in enumerate(revised) if r[0] == "track"]
    endpoint = np.array([revised[i][5] - TOP - 0.5 for i in legs])
    return np.minimum(budget, endpoint), normal.ravel(), np.r_[np.zeros(78), surveys.ravel()]


def cases(rows):
    for mode, route in routes():
        limit, true, observed = deposition(route)
        for case in SCENARIOS:
            history = list(scenario(rows, case))
            trip = next((r for r in history if r[-1]), None)
            status = trip[-1] if trip else ""
            reserve = float(history[0][6])
            worst = math.inf
            count = 0
            gate = RiseReview(limit, reserve) if not status else None
            for i, base in enumerate(observed):
                if status:
                    break
                bound = 2.1 if case == "unbounded rise" and i >= 156 else 1.18
                try:
                    gate.before(i, None if case == "missing survey" and i == 156 else base, bound)
                except ValueError:
                    status = gate.failure
                    break
                # Only after the decision does the hidden process produce a height.
                extra = 0.9 if i >= 181 and case in ("unexpected rise", "common bias") else 0
                height = true[i] + extra
                worst = min(worst, limit[i] + 0.5 - height - reserve)
                count += 1
                try:
                    gate.after(i, height - (extra if case == "common bias" else 0))
                except ValueError:
                    status = gate.failure
                    break
            yield [
                mode,
                case,
                count,
                trip[1] if trip else "",
                status or "complete",
                round(worst, 6) if count else "",
                int(worst < 0.5),
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    inputs = studies()
    export(
        out,
        "trace",
        "case seconds temperature_C rail_W spare_ns lateral_mm vertical_mm ticks alarm",
        (r for c in SCENARIOS for r in scenario(inputs, c)),
    )
    export(
        out, "cases", "mode case strips trip_s result checked_gap_mm violation release", cases(inputs)
    )
    data = {name: read(out / (name + ".csv")) for name in ("cases", "trace")}
    data["motion"] = inputs["motion"]
    # Show new alternatives alongside the earlier replay. They never alter its alarms.
    for name in ("clearance", "sections", "burst", "cooling", "delay", "fit"):
        data[name] = read(OUT.parent / "reservations" / (name + ".csv"))
    data["travel"] = read(OUT.parents[2] / "cad/arc_one/r150/travel.csv")
    # Regenerate the four reference assemblies so each visual trace uses the
    # actual finite element displacements for that specific section and brace.
    from tools.frame_trial import CENTER, analyze

    data["frames"] = {}
    for braced in (0, 1):
        for wall in (1.5, 3.0):
            solution, links = analyze(CENTER, bool(braced), wall, 7.444, 4)
            data["frames"][f"{braced}-{wall}"] = {"solution": solution, "links": links}
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    html = Path(__file__).with_name("twin.html").read_text()
    (out / "review.html").write_text(html.replace("__DATA__", payload))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
