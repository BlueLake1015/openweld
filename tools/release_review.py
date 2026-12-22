"""Reconcile T30 scope and supplier quotes. An estimate never authorizes procurement."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from tools.pilot_cabinet import HW, ROOT, read, write

OUT = ROOT / "docs/results/station"
COLUMNS = (
    "id",
    "scope",
    "qty",
    "part",
    "constraint",
    "catalog_net_eur",
    "supplier",
    "quote_ref",
    "net_eur_each",
    "valid_until",
)


def template():
    equipment = read(HW / "cell/equipment.csv")
    variants = read(ROOT / "cad/arc_one/conversion/variant.csv")
    groups = {r["id"]: r for r in equipment}
    for v in variants:
        key = v["reference"]
        if not int(v["qty"]):
            del groups[key]
            continue
        r = groups.setdefault(key, {"id": key, "scope": v["scope"], "part": key, "net_eur_each": ""})
        r.update(qty=v["qty"], evidence_or_open_item=v["evidence_or_open_item"])
    rows = []
    for r in groups.values():
        key = r["id"]
        scope = r["scope"]
        note = r["evidence_or_open_item"]
        if key in ("M1-4", "M01", "M02"):
            scope = "alternative drive"
        if key == "GAN1":
            note += ". Exclude replacement motors and separately costed mechanical parts"
        if key == "T1":
            r["part"] = "TTB 450i W R straight study"
        rows.append(
            dict(
                zip(
                    COLUMNS,
                    [key, scope, r["qty"], r["part"], note, r["net_eur_each"], "", "", "", ""],
                    strict=True,
                )
            )
        )
    return rows


def estimate(rows, as_of, baseline=None):
    expected = {r["id"]: r for r in (template() if baseline is None else baseline)}
    missing = []
    expired = []
    totals = {}
    for row in rows:
        key = row["id"]
        if key not in expected:
            raise ValueError("unexpected or repeated quote ID")
        ref = expected.pop(key)
        if any(ref[k] != row[k] for k in COLUMNS[:6]):
            raise ValueError("design definition changed")
        fields = [row[k].strip() for k in COLUMNS[6:]]
        if not any(fields):
            missing.append(key)
            continue
        if not all(fields):
            raise ValueError("partial quote")
        if date.fromisoformat(row["valid_until"]) < as_of:
            expired.append(key)
            continue
        try:
            unit = Decimal(row["net_eur_each"])
        except InvalidOperation as exc:
            raise ValueError("invalid unit price") from exc
        if not unit.is_finite() or not 0 < unit <= Decimal(1_000_000_000):
            raise ValueError("invalid unit price")
        totals[row["scope"]] = totals.get(row["scope"], Decimal(0)) + int(ref["qty"]) * unit
    if expected:
        raise ValueError("missing quote rows")
    return {
        "machine_release": False,
        "purchase_authorized": False,
        "as_of": as_of.isoformat(),
        "missing": sorted(missing),
        "expired": sorted(expired),
        "quoted_net_eur_by_scope": {k: str(v) for k, v in totals.items()},
        "complete_cell_cost": None,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    opt = p.parse_args()
    if opt.input:
        print(json.dumps(estimate(read(opt.input), opt.as_of), indent=2))
    else:
        write(OUT / "quotes-template.csv", COLUMNS, [r.values() for r in template()])
