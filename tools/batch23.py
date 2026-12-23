"""Generate a private intake template, hold register and engineering comparisons."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from datetime import date
from pathlib import Path

from tools.pilot_cabinet import ROOT, read, write
from tools.supplier_review import CPUS, OUT, assess, initialize

WORK = [
    (
        "Scanner geometry",
        "S1",
        "LLT3000-25/BL family and two timing studies",
        "Exact scanner order code and drawing with mounting and optical datums. Include cable exits and measured profile mode.",
    ),
    (
        "Scanner SDK",
        "S1",
        "Aravis and GLib link only",
        "Provide licensed Linux SDK manifest and local conversion build log. Confirm firmware and exposure clock with sample records.",
    ),
    (
        "Torch interfaces",
        "T1 CB1 T31",
        "Conventional versus PAP envelope comparison",
        "Confirm straight torch body and compatible holder flange crash unit and hosepack. Provide STEP assembly and TCP with tolerances.",
    ),
    (
        "Fronius PROFINET",
        "IF1",
        "Offline DAP and image comparison",
        "Supply matching copper GSDML with exact module and firmware identifiers. Include selected slot and subslot report and independent raw reference states.",
    ),
    (
        "Siemens PLC",
        "PLC1",
        "Original CPU and G2 cabinet comparison",
        "Confirm CPU order firmware and TIA version. Provide native project and a single CPU XML export. Reconcile analog channels and address map.",
    ),
    (
        "Motion",
        "CNC1 D1-D4 M1-4 ENC1-4",
        "Sixteen demand scenarios keyed to lead",
        "Confirm controller and drive revisions plus loaded waveforms and motor torque at speed. Supply lead survey and encoder cable alarm and scale review.",
    ),
    (
        "Facility",
        "Site",
        "Seven private intake fields",
        "Record jurisdiction service frequency single line fault level protective devices bonding environment ventilation and containment.",
    ),
    (
        "Independent review",
        "V01–V17",
        "Unsigned review register",
        "Provide revision-specific mechanical electrical and safety dispositions. Identify reviewers and references for every validation record.",
    ),
    (
        "Procurement",
        "89 equipment lines",
        "Catalog references kept separate",
        "Obtain dated supplier quotes by scope. Resolve donor stock lengths screw leads and legacy parts. Review exceptions before comparing totals.",
    ),
]


def plc():
    # Siemens G2 manual A.5 table A-25 and table A-30. CPU alone plus cooling space.
    (bay,) = [r for r in read(OUT.parent / "product/assembly.csv") if r["ref"] == "PLC1"]
    envelope = [round(float(bay[a + "max"]) - float(bay[a + "min"]), 4) for a in "xyz"]
    body = [80, 125, 100]
    cooling = [50, 50, 25]
    remaining = [a - b - c for a, b, c in zip(envelope, body, cooling, strict=True)]
    (budget,) = [r for r in read(ROOT / "hardware/arc_one/cell/CAB3/loads.csv") if r["rail"] == "24V"]
    (prior,) = [
        r for r in read(ROOT / "hardware/arc_one/cell/power.csv") if r["load"] == "PLC1 with expansions"
    ]
    others = float(budget["known_load_W"]) - float(prior["volts"]) * float(prior["amps_each"])
    return {
        "machine_release": False,
        "original": CPUS[0],
        "review_only": CPUS[1],
        "reserved_WHD_mm": envelope,
        "cpu_WHD_mm": body,
        "cooling_allowance_WHD_mm": cooling,
        "remaining_WHD_mm": remaining,
        "extensions_and_wiring_verified": False,
        "legacy_known_24V_W": float(budget["known_load_W"]),
        "g2_cpu_only_W": 3.48,
        "g2_with_accessories_W": 24.0,
        "scenario_known_24V_W": round(others + 24, 2),
        "project_verified": False,
    }


def motion():
    torques = read(ROOT / "hardware/arc_one/cell/torque.csv")
    for r in read(OUT.parent / "vendor/motion.csv"):
        matches = {
            t["scenario"]: t for t in torques if r["axis"] == t["axis"] and r["lead_mm"] == t["lead_mm"]
        }
        for case in ("low", "high"):
            t = matches[case]
            # The torque study uses 1000/60 mm/s on Z. The T30 INI uses 16.666.
            delta = round(float(t["rpm"]) - float(r["shaft_rpm"]), 6)
            if delta != (0.04 / int(r["lead_mm"]) if r["axis"] == "Z" else 0):
                raise ValueError("unexpected speed delta")
            yield [
                r["axis"],
                r["lead_mm"],
                case,
                r["shaft_rpm"],
                t["rpm"],
                delta,
                r["pulse_Hz"],
                t["torque_Nm_each"],
                t["shaft_W_each"],
                "",
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    pack = out / "blank"
    initialize(pack)
    report = assess(pack, date(2026, 12, 23))
    (out / "intake.json").write_text(json.dumps(report, indent=2) + "\n")
    write(
        out / "phases.csv",
        ["phase", "topic", "references", "result", "required_evidence", "empty_fields", "release"],
        [[i, *row, len(report["phases"][i]["missing"]), "HOLD"] for i, row in enumerate(WORK, 142)],
    )
    write(
        out / "motion.csv",
        [
            "axis",
            "lead_mm",
            "case",
            "t30_rpm",
            "torque_study_rpm",
            "delta_rpm",
            "pulse_Hz",
            "demand_Nm_each",
            "shaft_W_each",
            "measured_Nm_each",
            "release",
        ],
        motion(),
    )
    (out / "plc.json").write_text(json.dumps(plc(), indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--out", type=Path, required=True, help="output folder with no existing blank subdirectory"
    )
    generate(p.parse_args().out)
