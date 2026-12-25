"""Supplier and site evidence screens. Outputs are always unverified and on hold."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from tools.production import CAD, export, read
from tools.production import OUT as PRODUCTION
from tools.release64 import quotes
from tools.release_review import COLUMNS, estimate
from tools.supplier_review import assess, initialize, local, rows, unique
from tools.vendor_inputs import attachment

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


RAILS = "id axis name_mm geometry_mm measured_mm uncertainty_mm reference_file"


def rail_template():
    """Compare the two digital inventories before requesting physical measurements."""
    source = read(CAD / "source-solids.csv")
    model = read(CAD.parent / "m92/solids.csv")
    for r in read(CAD / "stock.csv"):
        if r["status"] != "CONFLICT":
            continue
        key = r["id"]
        axis = None
        for parts, field in [(source, "id"), (model, "ref")]:
            matches = [p for p in parts if p[field] == key]
            if len(matches) != 1:
                raise ValueError("rail identity")
            part = matches[0]
            spans = {k: round(float(part[k + "max"]) - float(part[k + "min"]), 4) for k in "xyz"}
            direction = max(spans, key=spans.get)
            if (axis and axis != direction) or sorted(spans.values()) != [
                40,
                40,
                float(r["geometry_mm"]),
            ]:
                raise ValueError("inconsistent stock geometry")
            axis = direction
        yield [key, axis, r["name_mm"], r["geometry_mm"], "", "", ""]


def rail_measurements(folder, path):
    expected = list(rail_template())
    supplied = rows(path, RAILS.split())
    if len(expected) != len(supplied):
        raise ValueError("incomplete stock reconciliation")
    for ref, record in zip(expected, supplied, strict=True):
        if list(record.values())[:4] != ref[:4]:
            raise ValueError("rail identity or dimensions")
        try:
            length, uncertainty = (Decimal(record[k]) for k in ("measured_mm", "uncertainty_mm"))
        except InvalidOperation as error:
            raise ValueError("invalid rail dimensions") from error
        if not (length.is_finite() and uncertainty.is_finite() and 0 < uncertainty < length < 10000):
            raise ValueError("invalid rail interval")
        link = local(folder, record["reference_file"])
        if link == path:
            raise ValueError("self-reference")
        matches = [
            name
            for name in ("name_mm", "geometry_mm")
            if abs(Decimal(record[name]) - length) <= uncertainty
        ]
        yield {
            "id": record["id"],
            "consistent_with": matches,
            "source_sha256": attachment(link),
            "release": "HOLD",
        }


def forms(folder):
    initialize(folder)
    export(folder, "curve", " ".join(CURVE), [])
    export(folder, "rails", RAILS, rail_template())


def screen(folder, as_of):
    review = assess(folder, as_of)
    request = json.loads(local(folder, "request.json").read_text(), object_pairs_hook=unique)
    stock = request["150_procurement"]["stock_reconciliation_file"]
    if stock and Path(stock).name == "rails.csv":
        review["stock_intervals"] = list(rail_measurements(folder, local(folder, stock)))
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
    export(out, "rails", RAILS, rail_template())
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
    mode.add_argument("--init", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    args = p.parse_args()
    if args.init:
        forms(args.init)
    elif args.folder:
        print(json.dumps(screen(args.folder, args.as_of), indent=2))
    else:
        generate(args.out)
