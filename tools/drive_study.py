"""Generate signal cross-references, timing and measured travel checks. No machine writes."""

import argparse
import itertools
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path

from tools.cell_package import OUT, read, write

AXES = ("X", "Y1", "Y2", "Z")
PD = OUT / "OW-PD2"
SPEED = (25, 25, 25, 1000 / 60)
TRAVEL = (380, 580, 580, 245)


def resolve(rows):
    """Two signed independent readings at ten screw revolutions, with return to datum."""
    results = {}
    for row in rows:
        axis = row["axis"]
        if axis not in AXES or axis in results:
            raise ValueError("unexpected axis")
        distances = [float(row[k]) for k in ("plus_10_rev_mm", "minus_10_rev_mm", "return_mm")]
        if not all(map(math.isfinite, distances)):
            raise ValueError("nonfinite reading")
        forward, reverse, back = distances
        if abs(back) > 0.05 or abs(forward + reverse) > 0.1:
            raise ValueError("inconsistent reversal or return")
        options = [
            pitch for pitch in (4, 8) if max(abs(forward - 10 * pitch), abs(reverse + 10 * pitch)) <= 0.1
        ]
        if len(options) != 1:
            raise ValueError("unsupported lead or direction")
        results[axis] = options[0]
    if set(results) != set(AXES) or results["Y1"] != results["Y2"]:
        raise ValueError("missing or unmatched tandem leads")
    return {
        "machine_release": False,
        "nominal_mm_per_turn": results,
        "study_pulses_per_mm": {k: 3200 // v for k, v in results.items()},
    }


def schedule():
    assignments = read(OUT / "interfaces.csv")
    mapping = {r["from"]: r for r in assignments if r["sheet"] == "LC-01"}
    pins = {(r["ref"], r["pin"]): r["net"] for r in read(PD / "pins.csv")}
    rows = []
    for i, axis in enumerate(AXES):
        buf = f"BUF{i + 1}"
        for j, key in enumerate(("STEP", "DIR")):
            for k, sign in enumerate("+-"):
                start = f"CNC1 TB3.{6 * i + 3 + 2 * j - k}"
                record = mapping[start]
                pin = f"J{j + 1}"
                if (
                    record["function"] != f"CH{i} {key}{sign}"
                    or pins[pin, str(k + 1)] != key + "_" + "PN"[k]
                ):
                    raise ValueError(start)
                rows.append([axis, record["wire"], start, f"{buf} {pin}.{k + 1}", key + sign, "HOLD"])
            for k, sign in enumerate("+-"):
                dest = ("PUL", "DIR")[j] + sign
                rows.append(
                    [
                        axis,
                        f"F{i + 1}{j}{k}",
                        f"{buf} J{3 + j}.{1 + k}",
                        f"D{i + 1} P1 {dest}",
                        dest,
                        "DUMMY ONLY",
                    ]
                )
        rows.extend(
            [
                [axis, f"C{i + 1}", f"CNC1 TB3.{6 * i + 1}", f"{buf} J1.3", "Common", "HOLD"],
                [axis, f"V{i + 1}", "AUX3 branch " + axis, f"{buf} J5.1", "4.85 V", "HOLD"],
                [axis, f"R{i + 1}", "AUX3 return " + axis, f"{buf} J5.2", "Common", "HOLD"],
            ]
        )
        for k, (phase, color) in enumerate(
            zip(("A+", "A-", "B+", "B-"), ("black", "green", "red", "blue"), strict=True)
        ):
            rows.append(
                [axis, f"M{i + 1}{k}", f"D{i + 1} P4 {phase}", f"M{i + 1} {color}", phase, "HOLD"]
            )
    write(PD / "harness.csv", ["axis", "reference", "source", "destination", "signal", "status"], rows)
    timing = []
    for lead in (4, 8):
        scale = 3200 // lead
        for axis, v, t in zip(AXES, SPEED, TRAVEL, strict=True):
            timing.append(
                [
                    axis,
                    lead,
                    scale,
                    t * scale,
                    round(v * 60 / lead, 2),
                    round(v * scale, 2),
                    round(v * 1000, 2),
                ]
            )
    write(
        PD / "scaling.csv",
        [
            "axis",
            "assumed_lead_mm",
            "pulses_per_mm",
            "full_travel_pulses",
            "rpm",
            "step_Hz",
            "encoder_counts_s",
        ],
        timing,
    )


def sweep():
    deck = (PD / "pulse.cir").read_text()
    results = []
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "case.cir"
        for rail, load, cable, trip, cap in itertools.product(
            (4.75, 4.95), (280, 650), (100, 1000), (0.5, 1.3), (1.6, 3.2)
        ):
            param = f".param rail={rail} load={load} cable={cable}p vtrip={trip} gatecap={cap}n"
            path.write_text(re.sub(r"^\.param .*", param, deck, flags=re.MULTILINE))
            p = subprocess.run(["ngspice", "-b", path], capture_output=True, check=True, text=True)
            data = {
                k: float(v) for k, v in re.findall(r"^(\w+)\s+=\s+([-+.0-9eE]+)", p.stdout, re.MULTILINE)
            }
            high, top, low, rise, fall, width = [
                data[k] for k in ("high_min", "high_max", "low_max", "rise_s", "fall_s", "width_s")
            ]
            delay = max(rise * 1e6 - 5, fall * 1e6 - 25)
            passed = high >= 4.5 and top <= 5 and low <= 0.5 and width * 1e6 >= 2.5 and 20 - delay >= 5
            results.append(
                [
                    rail,
                    load,
                    cable,
                    trip,
                    cap,
                    high,
                    top,
                    low,
                    round(delay, 5),
                    round(width * 1e6, 5),
                    passed,
                ]
            )
    write(
        PD / "transient.csv",
        [
            "V",
            "ohm",
            "pF",
            "switch_V",
            "gate_nF",
            "min_on_V",
            "max_V",
            "off_V",
            "max_edge_us",
            "high_us",
            "screen",
        ],
        results,
    )
    print("Behavioral cases", len(results), "outside screen", sum(not r[-1] for r in results))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--survey", type=Path)
    p.add_argument("--spice", action="store_true")
    args = p.parse_args()
    if args.survey:
        print(json.dumps(resolve(read(args.survey)), indent=2))
    else:
        schedule()
        if args.spice:
            sweep()
