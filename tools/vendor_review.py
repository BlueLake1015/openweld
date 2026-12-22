"""Cross-check candidate parts against the recorded geometry and digital T30 assumptions."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import configparser
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from openweld.tracking.moving import read_pass
from tools.pilot_cabinet import ROOT, read, write
from tools.vendor_inputs import intake

OUT = ROOT / "docs/results/vendor"
FIT = ROOT / "cad/arc_one/vendor"
MOTION = ROOT / "docs/results/moving"
CELL = ROOT / "hardware/arc_one/cell"
AXES = ("X", "Y1", "Y2", "Z")
# QUANTiC L-9517-9778-09-A pp. 8, 15. X resolution at 1 m readhead cable.
CLOCKS = [
    ("50", 25.1, 24),
    ("40", 31.6, 24),
    ("25", 51, 18.13),
    ("20", 57.5, 16.11),
    ("12", 90, 10.36),
    ("10", 109, 8.53),
    ("08", 135, 6.91),
    ("06", 174, 5.37),
    ("04", 259, 3.63),
    ("01", 1038, 0.91),
]


def clocks():
    for code, ns, speed in CLOCKS:
        edge = 1000 / ns
        yield [f"Q4BCX10D{code}A", ns, speed, round(edge, 5), edge <= 3, edge <= 0.1, "HOLD"]


def motion():
    cfg = configparser.ConfigParser()
    cfg.read(ROOT / "motion/bench/t30.ini")
    for j, axis in enumerate(AXES):
        v = cfg.getfloat(f"JOINT_{j}", "MAX_VELOCITY")
        for lead in (4, 8):
            hz = 3200 * v / lead
            yield [
                axis,
                v,
                lead,
                3200 // lead,
                round(v * 60 / lead, 4),
                round(hz, 4),
                round(5e5 / hz, 4),
                round(v * 1000),
                hz <= 200000 and 5e5 / hz >= 2.5,
                "HOLD",
            ]


def visibility():
    # Pilot Z=100 puts the optical datum 85 mm above the tip. The flat stock is 3 mm below it.
    pose = json.loads((FIT.parent / "conversion/pose.json").read_text())
    tip = pose["nominal_tip_mm"]
    coupons = [r for r in read(FIT.parent / "conversion/static.csv") if r["name"].startswith("coupon-")]
    spans = {
        (
            round(190 + float(r["xmin"]) - tip[0], 4),
            round(190 + float(r["xmax"]) - tip[0], 4),
            round(100 + float(r["ymax"]) - tip[1], 4),
        )
        for r in coupons
    }
    if len(coupons) != 2 or len(spans) != 1:
        raise ValueError("unexpected stock")
    ((lo, hi, top),) = spans
    reference = None
    for name in ("scan", "follow"):
        reference = read_pass(MOTION / (name + ".jsonl.gz"), reference)
        observations = reference.finish()["observations"]
        xz = [(p[0] + pose["lead_mm"], 85 + p[3] - top) for r in observations for p in r["poses"]]
        yield [
            name,
            len(xz),
            round(min(x for x, _ in xz), 5),
            round(max(x for x, _ in xz), 5),
            round(min(z for _, z in xz), 5),
            round(max(z for _, z in xz), 5),
            sum(lo <= x <= hi and 77.5 <= z <= 92.5 for x, z in xz),
            "flat plate only",
        ]
    for z in (100, 128):
        distance = 85 + z - top
        yield [
            f"centre at Z {z}",
            1,
            190,
            190,
            distance,
            distance,
            int(77.5 <= distance <= 92.5),
            "flat plate only",
        ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "alias_trial"
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-std=c11",
                ROOT / "firmware/latch/alias_trial.c",
                "-o",
                exe,
            ],
            check=True,
        )
        (out / "alias.csv").write_bytes(subprocess.check_output([exe], timeout=5))
    write(
        out / "clock.csv",
        [
            "study_code",
            "min_edge_ns",
            "max_m_s",
            "max_edge_MHz",
            "within_Mesa_nominal_rate",
            "within_latch_sample_rate",
            "status",
        ],
        list(clocks()),
    )
    write(
        out / "motion.csv",
        [
            "axis",
            "speed_mm_s",
            "lead_mm",
            "pulses_per_mm",
            "shaft_rpm",
            "pulse_Hz",
            "half_period_us",
            "nominal_counts_s",
            "frequency_width_only",
            "status",
        ],
        list(motion()),
    )
    write(
        out / "optics.csv",
        ["case", "samples", "min_x", "max_x", "min_range_mm", "max_range_mm", "in_field", "assumption"],
        list(visibility()),
    )
    fb = read(CELL / "OW-FB4/pins.csv")
    if (
        len([r for r in fb if r["ref"].startswith("ENC") and r["pin"] == "3" and r["function"] == "E-"])
        != 4
    ):
        raise ValueError("unexpected alarm interface")
    items = {r["id"]: r for r in read(ROOT / "docs/results/review/quotes.csv")}
    choices = [
        (
            "S1",
            "LLT30xx MB25 family",
            "Compare exact BL configuration and connectors. SDK 1.0.1 link test outstanding",
        ),
        (
            "T1",
            "TTB 450i W R straight",
            "Exclude pneumatic clamping unit 44,0350,8686 for the zero degree version. Require TCP and STEP",
        ),
        ("CB1", "Unselected", "PAP suitability for this gantry not established. T31 remains a blank"),
        (
            "IF1",
            "Copper study 4.044.016",
            "Vendor 0x01B0 device 0x0320. Require exact GSDML DAP firmware and ordered mapping",
        ),
        ("PLC1", "1214C study", "Require actual project and selected PROFINET configuration"),
        (
            "CNC1",
            "7I95T",
            "Verify hardware and firmware revision with count rate and differential signal measurements",
        ),
        (
            "D1-D4",
            "EM542S V3.0",
            "Geometric fit only. Direct interface not established at specified load",
        ),
        (
            "M1-4",
            "23HS22-2804S",
            "Confirm motor curve at speed real inertia screw lead and current convention",
        ),
        (
            "ENC1-4",
            "Q4BCX10D01A",
            "One metre screening code only. Confirm cable route selector magnet alarm interface and vendor configuration",
        ),
    ]
    write(
        out / "selection.csv",
        ["tag", "quantity", "prior_candidate", "review_option", "remaining", "status"],
        [[k, items[k]["qty"], items[k]["part"], option, note, "HOLD"] for k, option, note in choices],
    )
    validation = read(ROOT / "hardware/arc_one/pilot/validation.csv")
    checks = read(ROOT / "docs/results/review/fmea.csv")
    if [r["id"] for r in validation] != [r["id"] for r in checks]:
        raise ValueError("review register mismatch")
    rows = []
    for r, action in zip(validation, checks, strict=True):
        if r["status"] not in ("OPEN", "HOLD"):
            raise ValueError("commissioning register changed")
        rows.append(
            [
                r["id"],
                r["status"],
                action["review_owner"],
                action["open_action"],
                r["required_evidence"],
                "",
                "",
                "",
                "UNREVIEWED",
            ]
        )
    write(
        out / "independent.csv",
        [
            "id",
            "prior_status",
            "discipline",
            "action",
            "evidence_needed",
            "reviewer",
            "record_reference",
            "date",
            "disposition",
        ],
        rows,
    )
    (out / "intake.json").write_text(json.dumps(intake(OUT), indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
