"""Consolidated review BOM, traceability, failure modes and unexecuted acceptance records."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from datetime import date
from pathlib import Path

from tools.material_review import costs, details, equipment
from tools.pilot_cabinet import ROOT, read, write
from tools.release_review import COLUMNS, estimate

OUT = ROOT / "docs/results/review"
CELL = ROOT / "hardware/arc_one/cell"
# phase, package IDs, validation IDs, file, remaining boundary
WORK = [
    ("08 09", "06", "cad/arc_one/service/C12.step", "Chain selection and attachment interfaces"),
    (
        "03 09",
        "06 08 09",
        "cad/arc_one/service/G14-open.step",
        "Hinge seats retention interlocks and site swing",
    ),
    ("09 24", "06", "cad/arc_one/service/fit.csv", "Measured preload slip and heat field"),
    ("09 20", "06", "cad/arc_one/service/beam.csv", "Assembly stiffness and modal test"),
    (
        "08",
        "06",
        "cad/arc_one/service/projection.csv",
        "Sliding and threaded fits and full machine sweep",
    ),
    (
        "09",
        "06",
        "cad/arc_one/service/service.pdf",
        "Manufacturing tolerances and final assembly approval",
    ),
    (
        "03 04 05",
        "08 10",
        "hardware/arc_one/cell/OW-CAB3/OW-CAB3.kicad_sch",
        "Site service bonding protection and drive circuits",
    ),
    (
        "01 05",
        "02 10",
        "hardware/arc_one/cell/CAB3/branches.csv",
        "Connector selection conductor sizing and routes",
    ),
    (
        "01 02 15",
        "01 14 16",
        "hardware/arc_one/cell/CAB3/pads.csv",
        "Manufacturer tolerance stack and first article",
    ),
    ("04 05 35", "10", "hardware/arc_one/cell/CAB3/thermal.csv", "Losses cooling EMC and thermal test"),
    (
        "02 05 32",
        "02 08 14",
        "hardware/arc_one/cell/CAB3/faults.csv",
        "Independent diagnostics and fault evidence",
    ),
    ("05 10", "10", "docs/results/review/materials.csv", "Board approvals and field drawings"),
    (
        "17 19 33",
        "04 11",
        "docs/results/validation/external.json",
        "Independent metric labels on installed equipment",
    ),
    ("07 17", "09 11", "docs/results/validation/tig.csv", "Severe glare remains unresolved"),
    (
        "18",
        "11",
        "docs/results/validation/visibility.csv",
        "An invisible joint cannot be localized from a flat profile",
    ),
    ("22 23", "11", "docs/results/validation/joint.csv", "Real partial endpoints and tacks"),
    ("19 20 21", "04 11", "tools/joint_study.py", "Rotating views and field calibration"),
    ("24", "06 12", "docs/results/validation/distortion.csv", "Measured buildup and bow"),
    ("12 20", "07 15", "motion/sim/stream.c", "Mesa integration host deadlines and measured stopping"),
    (
        "01 06 11",
        "05 13 16",
        "docs/results/validation/follow.owlat2",
        "Motor currents actual screw lead switch pairing and independent encoders",
    ),
    ("02 15", "01 02 14 16", "firmware/latch/latch.h", "Bench timing and hardware mapping"),
    (
        "14 35",
        "03 07 15",
        "docs/results/validation/coupled.json",
        "Motion re-indexed and active PLC retained only in simulation",
    ),
    ("13 16", "05 07", "tools/coupled.py", "SDK GSDML network transport and clock characterization"),
    ("16 32", "07 15", "docs/results/validation/capture.csv", "Hardware in the loop"),
    ("25", "07", "tools/run_panel.py", "Physical status and assessed controls"),
    ("26 29", "04 17", "tools/desk.py", "Physical teaching and measured extrinsics"),
    ("27", "07", "tools/workflow.py", "Qualified job lifecycle and review system"),
    ("25 27", "07", "tools/workflow.py", "Site identity and independent authorization service"),
    ("28", "07", "tools/desk_copy.py", "Independent archival retention and restore audit"),
    ("30", "07", "tools/review_bundle.py", "Site installation and maintenance release"),
    ("10 31", "06 10", "docs/results/review/materials.csv", "Actual stock and procurement"),
    ("10", "10", "docs/results/review/quotes.csv", "Supplier quotes and stock conflicts"),
    ("03 32", "08 09", "docs/results/review/fmea.csv", "Team review and independent risk determination"),
    ("28 36", "07 15", "docs/results/review/phases.csv", "Acceptance owner and approved requirements"),
    (
        "32 33 34 36",
        "08 11 12",
        "docs/results/review/acceptance.csv",
        "Factory site and process qualification",
    ),
    ("30 36", "07 08 10 11 12", "tools/verify_station.py", "All commissioning records unresolved"),
]

MODES = [
    (
        "Header reversal",
        "Feedback recorded incorrectly",
        "Electrical",
        "Pin and voltage budget comparison",
    ),
    (
        "Lost contact supply",
        "Static indication masks disconnect",
        "Controls",
        "Independent loss of supply evidence",
    ),
    (
        "Wrong process image",
        "Misread power source state",
        "Controls",
        "Confirm ordered variant and word order",
    ),
    ("Calibration drift", "Biased seam location", "Metrology", "Withheld datums across field"),
    (
        "Mixed clocks",
        "Correction applied at wrong station",
        "Controls",
        "Counter and time association test",
    ),
    (
        "Unexpected buildup or loose support",
        "Nozzle interference",
        "Mechanical",
        "Solid sweep and measured fit",
    ),
    ("Queue starvation", "Stale position request", "Motion", "Monitor worst delay across feed changes"),
    (
        "Common failure in final elements",
        "Loss of independent stopping",
        "Safety",
        "Independent review of every required function",
    ),
    ("Inadequate containment", "Personnel exposure", "Site", "Site hazard assessment and verification"),
    (
        "Unknown loads or shared return",
        "Heating or signal corruption",
        "Electrical",
        "Ratings bonding and thermal verification",
    ),
    (
        "Glare or missing root",
        "False tracking or dropout",
        "Vision",
        "Blind test with labeled negatives",
    ),
    (
        "Unqualified procedure",
        "Unacceptable joint",
        "Welding",
        "Separate qualified procedure and inspection",
    ),
    (
        "Y pairing mismatch",
        "Gantry skew",
        "Motion",
        "Resolve duplicate assignment and verify both channels",
    ),
    (
        "Output switch stuck",
        "Unintended request",
        "Electrical",
        "Detached dummy fixture and independent failure tests",
    ),
    (
        "Missed control deadline",
        "Unbounded following error",
        "Motion",
        "Timing and latched stop evidence",
    ),
    (
        "Encoder edges lost",
        "Unreported displacement",
        "Instrumentation",
        "Compare counts to independent instrument",
    ),
    ("Coupon datum error", "Invalid calibration reference", "Metrology", "Independent geometry report"),
]


def quotes():
    rows = equipment()
    edits = {
        "F17": ("F17C", "Relieved stop replaces F17. Check allowance against fixture study"),
        "F10": ("F10 base only", "F10C assembly. Remaining items quoted separately"),
        "G14": (
            "G14 access kit",
            "Eight provisional pivot sets and two handles. Frame interfaces pending",
        ),
        "C12": (
            "C12 service kit",
            "Two trays and two loops. End pads separate. Frame attachments and X supports pending",
        ),
    }
    for r in rows:
        if r["id"] in edits:
            r["part"], r["constraint"] = edits[r["id"]]
    for key, scope, qty, name, note in [
        ("C13", "mechanical", 4, "End pad", "Y and Z service concepts"),
        (
            "XP",
            "cell",
            9,
            "CAB3 branch boundaries",
            "No selected protection or terminals. Exclude from CAB1 quote",
        ),
        (
            "G15",
            "mechanical",
            1,
            "Jamb attachment set",
            "Exclude from G14 quote. Seat retention and door stops unresolved",
        ),
    ]:
        rows.append(
            dict(zip(COLUMNS, [key, scope, str(qty), name, note, "", "", "", "", ""], strict=True))
        )
    return rows


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = read(ROOT / "hardware/arc_one/pilot/validation.csv")
    if len(records) != len(MODES) or {r["status"] for r in records} != {"OPEN", "HOLD"}:
        raise ValueError("review commissioning records")
    fmea = []
    forms = []
    for i, (r, (mode, effect, owner, action)) in enumerate(zip(records, MODES, strict=True), 1):
        if r["id"] != f"V{i:02}":
            raise ValueError("validation order")
        fmea.append([r["id"], r["scope"], mode, effect, owner, action, r["status"]])
        for stage in ("FAT", "SAT"):
            forms.append(
                [
                    stage,
                    r["id"],
                    owner,
                    r["verification"],
                    r["required_evidence"],
                    "",
                    "",
                    "",
                    "",
                    "UNEXECUTED",
                ]
            )
    write(
        out / "fmea.csv",
        ["id", "scope", "failure_mode", "effect", "review_owner", "open_action", "status"],
        fmea,
    )
    write(
        out / "acceptance.csv",
        [
            "stage",
            "id",
            "review_owner",
            "objective",
            "required_evidence",
            "approved_criteria",
            "record",
            "witness",
            "date",
            "status",
        ],
        forms,
    )
    items = quotes()
    write(out / "quotes.csv", COLUMNS, [r.values() for r in items])
    (out / "estimate.json").write_text(json.dumps(costs(items), default=str, indent=2) + "\n")
    rows = [
        ["equipment", r["id"], r["scope"], r["qty"], r["part"], "quote", r["constraint"]] for r in items
    ]
    for r in read(ROOT / "cad/arc_one/conversion/source-bom.csv"):
        rows.append(
            [
                "donor",
                "GAN1",
                "T30 occurrence",
                r["T30_retained"],
                r["product"],
                "reference only",
                r["review"],
            ]
        )
    for r in details():
        rows.append(
            [
                "board",
                r["board"],
                r["reference"],
                r["fit_quantity"],
                r["description"],
                "included in board",
                r["footprint"] + " " + r["status"],
            ]
        )
    write(
        out / "materials.csv",
        ["level", "assembly", "scope_or_ref", "quantity", "description", "cost_basis", "note"],
        rows,
    )
    phases = []
    for n, (priorities, holds, source, remaining) in enumerate(WORK, 29):
        phases.append(
            [
                n,
                9 + (n - 29) // 6,
                " ".join("P" + k for k in priorities.split()),
                " ".join("V" + k for k in holds.split()),
                source,
                remaining,
                "HOLD",
            ]
        )
    write(
        out / "phases.csv",
        ["phase", "batch", "packages", "validation", "evidence", "remaining", "release"],
        phases,
    )
    if {k for row in phases for k in row[2].split()} != {
        r["id"] for r in read(ROOT / "docs/results/priorities.csv")
    } or {k for row in phases for k in row[3].split()} != {r["id"] for r in records}:
        raise ValueError("coverage mismatch")
    for row in phases:
        if not (ROOT / row[4]).is_file():
            raise ValueError(row[4])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--input", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    if a.input:
        print(json.dumps(estimate(read(a.input), a.as_of, quotes()), indent=2))
    else:
        generate(a.out)
