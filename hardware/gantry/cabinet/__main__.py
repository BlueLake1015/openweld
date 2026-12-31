"""Cabinet: circuit checks, fault study, drawings and lists.

    python -m hardware.gantry.cabinet check     loose ends, doubled pins, plate layout, wire sizes, fault study
    python -m hardware.gantry.cabinet files     drawings and lists in hardware/gantry/cabinet/out
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from . import circuit, plate, safety

OUT = Path(__file__).parent / "out"
ROUTES = Path(__file__).resolve().parents[3] / "cad/gantry/out/cables.csv"
FUSE_A = {"F11": 4, "F12": 10, "F13": 6, "F14": 6, "F20": 10, "F21": 5, "F22": 5, "F23": 5, "F24": 5, "F31": 2, "F32": 2, "F33": 2, "F34": 2, "F35": 1}
TYPES = {  # cables that the machine drawing does not route
    "W48": ("K0, supervisor", "KM3 Welder contactor box", "5 x 0.75 mm2 (one spare)"),
    "W64": ("Cabinet XW", "W1 Welder or feeder control socket", "3 x 2 x 0.5 mm2 shielded pairs, 300 V"),
    "W65": ("A2 Supervisor", "B1 Current sensor", "4 x 0.25 mm2 shielded"),
    "W66": ("Cabinet XW", "Fuses F41, F42 at the feeder", "2 x 0.75 mm2, 600 V"),
    "W80": ("Cabinet XD", "Cabinet door", "Single wires 0.75 mm2 in a hose"),
}


def wire_problems(w: circuit.Wiring) -> list[str]:
    """Every fuse must be small enough for the thinnest wire behind it."""
    out = []
    for i, sheet in enumerate(circuit.SHEETS, 1):
        for column in sheet.columns:
            for e in column:
                if isinstance(e, circuit.Two) and e.dev in FUSE_A and FUSE_A[e.dev] > plate.AMPACITY[sheet.area]:
                    out.append(f"sheet {i}: {e.dev} {FUSE_A[e.dev]} A is too large for {sheet.area} mm2")
    return out


def cable_rows(w: circuit.Wiring) -> list[dict]:
    routed = {r["id"]: r for r in csv.DictReader(ROUTES.open())} if ROUTES.exists() else {}
    cores: dict[str, int] = {}
    for _, _, cable, core in w.terminals.values():
        cores[cable] = max(cores.get(cable, 0), core)
    rows = []
    for cable in sorted(cores):
        r = routed.get(cable, {})
        a, b, kind = TYPES.get(cable, (r.get("from", ""), r.get("to", ""), r.get("type", "")))
        rows.append({"id": cable, "from": a, "to": b, "type": kind, "cores": cores[cable], "length_m": r.get("length_m", "measure")})
    for cable, a, b, kind in circuit.EXTRA_CABLES:
        rows.append({"id": cable, "from": a, "to": b, "type": kind, "cores": "-", "length_m": routed.get(cable, {}).get("length_m", "measure")})
    return rows


def check() -> int:
    w = circuit.solve()
    bad = circuit.problems(w) + plate.layout_problems() + wire_problems(w)
    for line in bad:
        print("PROBLEM", line)
    rows = safety.study()
    failed = [r for r in rows if "FAILS" in str(r) or r.get("dry") == "ARC POSSIBLE"]
    hidden = [r for r in rows if r.get("one_left") and r["noticed"] == "no"]
    for r in failed:
        print("PROBLEM", r)
    print(f"{len(w.nets)} nets, {len(w.wires)} wires, {len(w.terminals)} terminals, {len(bad)} problems")
    print(f"{len(rows)} single faults: {len(failed)} defeat a stop, {len(hidden)} weaken one unnoticed")
    for r in hidden:
        print("  unnoticed:", r["fault"])
    return len(bad) + len(failed)


def _write(name: str, rows: list[dict]) -> None:
    with (OUT / name).open("w", newline="") as f:
        out = csv.DictWriter(f, rows[0].keys())
        out.writeheader()
        out.writerows(rows)


def files() -> int:
    from .draw import draw

    w = circuit.solve()
    OUT.mkdir(exist_ok=True)
    cables = cable_rows(w)
    draw(OUT / "circuit.pdf", w, cables)
    _write("wires.csv", sorted(w.wires, key=lambda r: r["number"]))
    _write("cables.csv", cables)
    order = sorted(w.terminals.items(), key=lambda kv: kv[1][:2])
    _write("terminals.csv", [{"strip": s, "terminal": n, "wire": w.number[net], "net": net, "field side": pin, "cable": c, "core": k} for (net, pin), (s, n, c, k) in order])
    where = {"plate": "Cabinet plate", "door": "Cabinet door", "field": "Machine"}
    _write("devices.csv", [{"tag": t, "qty": d.qty, "name": d.name, "part": d.type, "where": where[d.where], "note": d.note} for t, d in circuit.DEVICES.items()])
    keys = ("fault", "before", "motion", "brake", "arc", "dry", "noticed")
    _write("faults.csv", [{k: r.get(k, "") for k in keys} for r in safety.study()])
    (OUT / "loads.json").write_text(json.dumps(plate.numbers(), indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit({"check": check, "files": files}[sys.argv[1]]())
