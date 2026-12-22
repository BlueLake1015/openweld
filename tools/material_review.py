"""Consolidate design scope and keep unpriced options distinct from quoted costs."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from tools.digital_trial import OUT
from tools.pilot_cabinet import read, write
from tools.release_review import COLUMNS, estimate, template
from tools.terminal_review import CELL


def equipment():
    rows = template()
    for r in rows:
        if r["id"] == "F10":
            r.update(
                part="F10 base only",
                constraint="F10B assembly. Price F11 to F18 and coupon pair separately",
            )
        if r["id"] == "F12":
            r.update(part="F12B modified deck", constraint="Replaces F12. Includes four F17 pilot bores")
        if r["id"] == "CAB1":
            r.update(
                part="CAB2 layout in CAB1 shell",
                constraint="Excludes separately listed XD and XE terminals and rail",
            )
    for key, scope, qty, part, note in [
        ("F17", "mechanical", 2, "end stop", "Coupon tolerance and thermal expansion"),
        ("F18", "mechanical", 4, "stop fastener set", "Provisional M4 pattern. Confirm engagement"),
        ("G11", "mechanical", 1, "right cover", "Material, access and frame confirmation"),
        (
            "G12",
            "mechanical",
            2,
            "front leaf",
            "Mirrored. Resolve hinge, middle rail and light containment",
        ),
        ("G13", "mechanical", 8, "leaf backing plate", "Fastening and retention design pending"),
        ("G14", "mechanical", 1, "access kit", "Hinges, hardware, handles and retention unselected"),
        ("C10", "mechanical", 1, "X carrier", "Envelope only. Verify hose bend and fill"),
        ("C11", "mechanical", 2, "carrier plates", "Check end link and support geometry"),
        ("C12", "mechanical", 1, "service supports", "X attachment and remaining Y and Z paths pending"),
        ("XD", "cell", 16, "command positions", "Signal qualification required"),
        ("XE", "cell", 16, "feedback positions", "Signal qualification required"),
        ("XR", "cell", 1, "330 mm rail space", "Profile and fasteners unresolved"),
        (
            "OW-B22",
            "bench",
            2,
            "Rev A detached inspection card",
            "Quote as assembled pair priced per card",
        ),
    ]:
        rows.append(
            dict(zip(COLUMNS, [key, scope, str(qty), part, note, "", "", "", "", ""], strict=True))
        )
    if len(rows) != len({r["id"] for r in rows}):
        raise ValueError("duplicate equipment")
    return rows


def details():
    rows = read(CELL / "board-bom.csv")
    for length in (3, 5):
        refs = [r["ref"] for r in read(CELL / "OW-B22/parts.csv") if r["footprint"] == f"H{length}"]
        qty = str(len(refs) * 2)
        rows.append(
            dict(
                zip(
                    rows[0],
                    [
                        "OW-B22 x2",
                        " ".join(refs),
                        "2.54 mm header",
                        f"H{length}",
                        "",
                        qty,
                        qty,
                        "REVIEW",
                    ],
                    strict=True,
                )
            )
        )
    return rows


def costs(rows):
    by_scope = {}
    for r in rows:
        slot = by_scope.setdefault(
            r["scope"], {"lines": 0, "unpriced": 0, "catalog_subtotal": Decimal(0)}
        )
        slot["lines"] += 1
        if r["catalog_net_eur"]:
            slot["catalog_subtotal"] += int(r["qty"]) * Decimal(r["catalog_net_eur"])
        else:
            slot["unpriced"] += 1
    return {
        "machine_release": False,
        "purchase_authorized": False,
        "complete_cell_cost": None,
        "catalog_net_eur_by_scope": by_scope,
        "basis": "Inherited catalog examples only. Do not sum alternative scopes or add board details to assembled cards.",
    }


def generate(folder):
    folder.mkdir(exist_ok=True, parents=True)
    items, parts = equipment(), details()
    write(folder / "equipment.csv", COLUMNS, [r.values() for r in items])
    write(folder / "components.csv", parts[0].keys(), [r.values() for r in parts])
    (folder / "cost.json").write_text(json.dumps(costs(items), default=str, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--input", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    opt = p.parse_args()
    if opt.input:
        print(json.dumps(estimate(read(opt.input), opt.as_of, equipment()), indent=2))
    else:
        generate(opt.out)
