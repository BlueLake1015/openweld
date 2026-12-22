"""Generate load and circuit estimates plus the synthetic GPIO fixture schedule."""

# SPDX-License-Identifier: Apache-2.0
import itertools
import math
import re
import subprocess
import tempfile
from pathlib import Path

from tools.drive_study import AXES, OUT, SPEED, read, write

EA = OUT / "OW-EA4"
SIM = OUT / "OW-SIM"


def torque():
    # Entire moving axis masses, equal load split on Y. SI internally.
    cases = []
    for lead, heavy in itertools.product((4, 8), (False, True)):
        masses = (12, 28, 28, 6) if not heavy else (24, 56, 56, 12)
        inertia, efficiency, friction = (6e-5, 0.25, 45) if heavy else (3e-5, 0.45, 15)
        radius = lead / 1000 / math.tau
        for axis, mass, velocity in zip(AXES, masses, SPEED, strict=True):
            z = axis == "Z"
            accel = 0.3 if z else 0.5
            drives = 2 if axis.startswith("Y") else 1
            force = (mass * (accel + (9.80665 if z else 0)) + friction) / drives
            motor = force * radius / efficiency + inertia * accel / radius
            rpm = velocity * 60 / lead
            cases.append(
                [
                    axis,
                    lead,
                    "high" if heavy else "low",
                    mass,
                    drives,
                    accel,
                    friction,
                    efficiency,
                    inertia,
                    round(rpm, 3),
                    round(motor, 5),
                    round(motor * math.tau * rpm / 60, 4),
                    "HOLD",
                ]
            )
    return cases


def harness():
    rows = []
    for name in ("OW-LAT", "OW-SIM"):
        pins = {(r["ref"], r["pin"]): r["net"] for r in read(OUT / name / "pins.csv")}
        for r in read(OUT / "OW-LAT/harness.csv"):
            pin = r["carrier"]
            if pins[tuple(pin.split("."))] != r["logic_signal"]:
                raise ValueError(f"{name} {pin}")
            if name == "OW-SIM":
                rows.append(["B22-" + pin[1], pin, r["logic_signal"], pin, r["pico_gpio"], "TEST ONLY"])
    return rows


def spice():
    rows = []
    template = (EA / "alarm.cir").read_text()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "model.cir"
        for rail, cap, high, corner, mode in itertools.product(
            (4.75, 5.25), (80, 120), (2.4, 4.5), (-1, 1), ("low", "open")
        ):
            params = f".param vcc={rail} cap={cap}n high={high} a={1 + corner * 0.01} b={1 - corner * 0.01} fault={50 if mode == 'low' else '1e10'}"
            path.write_text(re.sub(r"^\.param .*", params, template, flags=re.MULTILINE))
            proc = subprocess.run(["ngspice", "-b", path], text=True, capture_output=True, check=True)
            data = {
                n: float(v)
                for n, v in re.findall(r"^(\w+)\s+=\s+([-+.0-9eE]+)", proc.stdout, re.MULTILINE)
            }
            if not (
                data["before"] < 0.5
                and data["during"] > 4
                and 0 < data["delay"] < 0.002
                and 0 < data["clear"] < 0.002
            ):
                raise ValueError(data)
            rows.append(
                [
                    rail,
                    cap,
                    high,
                    corner,
                    mode,
                    round(data["delay"] * 1e6, 3),
                    round(data["clear"] * 1e6, 3),
                ]
            )
    write(
        EA / "corners.csv",
        ["V", "nF", "initial_V", "divider_corner", "fault", "trip_us", "clear_us"],
        rows,
    )


if __name__ == "__main__":
    write(
        OUT / "torque.csv",
        [
            "axis",
            "lead_mm",
            "scenario",
            "total_kg",
            "drives",
            "accel_m_s2",
            "drag_N",
            "efficiency",
            "rotating_kg_m2_each",
            "rpm",
            "torque_Nm_each",
            "shaft_W_each",
            "status",
        ],
        torque(),
    )
    write(
        SIM / "harness.csv",
        ["bundle", "source_SIM", "signal", "destination_LAT", "gpio", "status"],
        harness(),
    )
    equipment = read(OUT / "equipment.csv")
    write(
        OUT / "rfq.csv",
        [
            "id",
            "qty",
            "maker",
            "part",
            "description",
            "decision",
            "evidence_or_open_item",
            "supplier",
            "quote_ref",
            "net_eur_each",
            "valid_until",
        ],
        [
            [
                r[k]
                for k in (
                    "id",
                    "qty",
                    "maker",
                    "part",
                    "description",
                    "decision",
                    "evidence_or_open_item",
                )
            ]
            + [""] * 4
            for r in equipment
            if not r["net_eur_each"]
        ],
    )
    spice()
