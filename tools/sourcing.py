"""Supplier and site evidence screens. Outputs are always unverified and on hold."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
from datetime import date
from pathlib import Path

from tools.production import CAD, export, read
from tools.production import OUT as PRODUCTION
from tools.release64 import quotes
from tools.release_review import COLUMNS, estimate
from tools.supplier_review import assess, local, rows, unique

INTAKE = PRODUCTION.parent / "intake"
OUT = PRODUCTION.parent / "sourcing"
CURVE = ["motor", "drive", "setup", "rpm", "torque_Nm", "reference_file"]
OWNERS = (
    "Scanner manufacturer",
    "SDK integrator",
    "Torch manufacturer",
    "Fieldbus integrator",
    "PLC integrator",
    "Motion supplier",
    "Site owner",
    "Independent reviewer",
    "Procurement",
)
OPTIONS = [
    # part, rail width increment, channels, bus current, external current, heat
    ("none", 0, 0, 0, 0, 0),
    ("6ES7231-4HD50-0XB0", 0, 4, 28, 30, 1.4),
    ("6ES7231-4HF50-0XB0", 30, 8, 75, 45, 2.5),
]


def alternatives():
    p = json.loads((INTAKE / "plc.json").read_text())
    for part, extra, inputs, bus, supply, loss in OPTIONS:
        remaining = [
            a - b - c
            for a, b, c in zip(
                p["reserved_WHD_mm"], p["cpu_WHD_mm"], p["cooling_allowance_WHD_mm"], strict=True
            )
        ]
        remaining[0] -= extra
        yield [
            p["review_only"],
            part,
            inputs,
            *remaining,
            bus,
            supply,
            round(24 * supply / 1000, 3),
            loss,
            "HOLD",
        ]


def drive_rows():
    for r in read(INTAKE / "motion.csv"):
        if r["case"] == "high":
            yield [
                r["axis"],
                int(r["lead_mm"]),
                float(r["torque_study_rpm"]),
                float(r["pulse_Hz"]),
                float(r["demand_Nm_each"]),
                "HOLD",
            ]


def screen_curve(folder, leads=None):
    """Match one characterized drive setup. No interpolation or holding torque substitution."""
    points = {}
    setup = None
    for r in rows(local(folder, "curve.csv"), CURVE):
        if (r["motor"], r["drive"]) != ("23HS22-2804S", "EM542S") or not r["setup"].strip():
            raise ValueError("unmatched drive setup")
        if setup is not None and r["setup"] != setup:
            raise ValueError("mixed drive setup")
        setup = r["setup"]
        rpm, torque = float(r["rpm"]), float(r["torque_Nm"])
        if not math.isfinite(rpm + torque) or rpm <= 0 or torque < 0 or rpm in points:
            raise ValueError("invalid or duplicate curve point")
        from tools.vendor_inputs import attachment

        points[rpm] = (torque, attachment(local(folder, r["reference_file"])))
    for axis, lead, rpm, pulse, demand, _ in drive_rows():
        if leads and leads[axis] != lead:
            continue
        torque, sha = points.get(rpm, (None, None))
        yield {
            "axis": axis,
            "lead_mm": lead,
            "setup": setup,
            "rpm": rpm,
            "pulse_Hz": pulse,
            "available_Nm": torque,
            "required_Nm": demand,
            "residual_Nm": None if torque is None else round(torque - demand, 6),
            "source_sha256": sha,
            "release": "HOLD",
        }


def geometry(path):
    import cadquery as cq

    model = cq.importers.importStep(str(path)).val()
    solids = model.Solids()
    if not solids or not model.isValid() or any(not s.isValid() or s.Volume() <= 0 for s in solids):
        raise ValueError("unusable STEP")
    box = model.BoundingBox()
    return {
        "solids": len(solids),
        "extent_mm": [round(v, 5) for v in (box.xlen, box.ylen, box.zlen)],
        "alignment_verified": False,
        "release": "HOLD",
    }


def screen(folder, as_of):
    review = assess(folder, as_of)
    request = json.loads(local(folder, "request.json").read_text(), object_pairs_hook=unique)
    review["geometry"] = {
        key: geometry(local(folder, value))
        for group in request.values()
        for key, value in group.items()
        if key.endswith("_step_file") and value
    }
    review["torque"] = (
        list(screen_curve(folder, review["phases"][147].get("leads")))
        if local(folder, "curve.csv").exists()
        else []
    )
    review["pricing"] = estimate(rows(local(folder, "quotes.csv"), list(COLUMNS)), as_of, quotes())
    review["open_stock_conflicts"] = [
        r["id"] for r in read(CAD / "stock.csv") if r["status"] == "CONFLICT"
    ]
    return review


def requests(status):
    for phase in read(INTAKE / "phases.csv"):
        i = int(phase["phase"])
        for name in status["phases"][i]["missing"]:
            yield [
                i,
                OWNERS[i - 142],
                phase["references"],
                name,
                "attachment" if name.endswith("_file") else "text",
                phase["required_evidence"],
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    status = screen(INTAKE / "blank", date(2026, 12, 24))
    (out / "status.json").write_text(json.dumps(status, indent=2) + "\n")
    export(out, "requests", "phase requested_from refs field kind evidence release", requests(status))
    export(
        out,
        "replacement",
        "cpu analog_option channels spare_width_mm spare_height_mm spare_depth_mm added_5V_bus_mA added_24V_mA added_24V_W module_loss_W release",
        alternatives(),
    )
    export(out, "drives", "axis lead_mm rpm pulse_Hz demand_Nm release", drive_rows())
    export(out, "curve", " ".join(CURVE), [])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, default=OUT)
    mode.add_argument("--folder", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = p.parse_args()
    if args.folder:
        print(json.dumps(screen(args.folder, args.as_of), indent=2))
    else:
        generate(args.out)
