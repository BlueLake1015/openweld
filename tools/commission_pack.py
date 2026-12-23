"""Private FAT/SAT evidence review. No automatic release, equipment access or sign-off."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from datetime import date
from pathlib import Path

from tools.pilot_cabinet import ROOT, read, write
from tools.station_errors import FIELDS
from tools.supplier_review import local, rows
from tools.trace_trial import OUT
from tools.vendor_inputs import attachment

SOURCE = OUT.parent / "review/acceptance.csv"
PHASES = [
    (
        "Mechanical assembly",
        "V06 V17",
        "Clearance and added assembly inventory",
        "As-built geometry, load, fasteners, fixture, cooling and cable routes",
    ),
    (
        "PCB inspection",
        "V01 V02 V14 V16",
        "Review drill files and seven designs",
        "First articles, board revisions, inspection and isolated bench results",
    ),
    (
        "Cabinet assembly",
        "V02 V10 V14",
        "Detached harness fault injection",
        "Approved electrical design and cabinet test records",
    ),
    (
        "Firmware deployment",
        "V01 V02 V16",
        "Instrumented recorder cross-build",
        "Board identity, image digest and measured execution timing",
    ),
    (
        "Axis commissioning",
        "V07 V13 V15",
        "Lead combinations and simulated switch identity",
        "Independent travel, switch pairing, polarity, squaring and stopping",
    ),
    (
        "Calibration and timing",
        "V04 V05 V16 V17",
        "Analytical strobe and common-bias trials",
        "Independent fiducials, hardware timing, exposure identity and loss counts",
    ),
    (
        "Independent protection",
        "V08 V09 V15",
        "Stop trace parser negative controls",
        "Qualified independent assessment and signed function checks",
    ),
    (
        "Dry motion",
        "V06 V07 V15",
        "250 Hz route and clearance sweeps",
        "Actual travel, handling, clearance, stopping and restart records",
    ),
    (
        "Offline seam survey",
        "V04 V06 V11 V17",
        "Compare 95-station reference and scan surveys",
        "Traceable fixture and independent seam survey with uncertainties",
    ),
    (
        "Online tracking",
        "V03 V05 V07 V11 V15 V16",
        "Virtual follower against independent model coordinates",
        "Measured trajectory, latency and dropout by joint. Arc-on evidence remains separate",
    ),
    (
        "Endurance and EMC",
        "V07 V09 V10 V15",
        "Repeated timing and disturbance scenarios",
        "Thermal, duty cycle, interference and long-duration records",
    ),
    (
        "Factory and site acceptance",
        "V01 V02 V03 V04 V05 V06 V07 V08 V09 V10 V11 V12 V13 V14 V15 V16 V17",
        "Review record identity and attachment integrity",
        "Independent factory and site witnesses. V12 remains outside the dry scope",
    ),
]
RECORD = [
    "configuration",
    "machine_serial",
    "instrument",
    "criteria_file",
    "criteria_sha256",
    "record_sha256",
]


def initialize(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    base = read(SOURCE)
    write(
        folder / "acceptance.csv",
        [*base[0], *RECORD],
        [[*r.values(), *[""] * len(RECORD)] for r in base],
    )
    for name in ("reference", "observed"):
        write(folder / (name + ".csv"), FIELDS, [["", i, 143 + i, "", "", ""] for i in range(95)])
    (folder / "continuity.csv").write_bytes(
        (ROOT / "hardware/arc_one/cell/inspection/observations.csv").read_bytes()
    )


def assess(folder, as_of):
    base = read(SOURCE)
    content = local(folder, "acceptance.csv")
    fields = [*base[0], *RECORD]
    expected = {(r["stage"], r["id"]): r for r in base}
    records = {}
    identities = set()
    for r in rows(content, fields):
        key = (r["stage"], r["id"])
        if key not in expected or key in records or any(r[k] != expected[key][k] for k in fields[:5]):
            raise ValueError("unknown, repeated or altered acceptance row")
        status = r["status"]
        evidence = [r[k].strip() for k in fields[5:] if k != "status"]
        if status == "UNEXECUTED":
            if any(evidence):
                raise ValueError("unexecuted row contains evidence")
            records[key] = {"status": "missing"}
            continue
        if status not in ("OBSERVED", "DEVIATION") or not all(evidence):
            raise ValueError("incomplete evidence or unsupported disposition")
        if any(v != v.strip() for v in r.values()):
            raise ValueError("whitespace around acceptance fields")
        when = date.fromisoformat(r["date"])
        if when > as_of:
            raise ValueError("future evidence")
        identities.add((r["configuration"], r["machine_serial"]))
        for file_key, digest_key in [("record", "record_sha256"), ("criteria_file", "criteria_sha256")]:
            if attachment(local(folder, r[file_key])) != r[digest_key]:
                raise ValueError("changed evidence file")
        if r["criteria_sha256"] == r["record_sha256"]:
            raise ValueError("criteria reused as result")
        records[key] = {
            "status": "deviation" if status == "DEVIATION" else "unverified",
            "date": r["date"],
            "record": r["record_sha256"],
            "criteria": r["criteria_sha256"],
        }
    if set(expected) != set(records) or len(identities) > 1:
        raise ValueError("missing rows or mixed machine configuration")
    issues = []
    for number in range(1, 18):
        item = f"V{number:02}"
        fat, sat = (records[k, item] for k in ("FAT", "SAT"))
        for stage, r in (("FAT", fat), ("SAT", sat)):
            if r["status"] == "deviation":
                issues.append([item, stage + " deviation"])
        if sat["status"] == "missing":
            continue
        if fat["status"] == "missing":
            issues.append([item, "site evidence without factory evidence"])
        elif sat["record"] == fat["record"]:
            issues.append([item, "same attachment across stages"])
        elif date.fromisoformat(sat["date"]) < date.fromisoformat(fat["date"]):
            issues.append([item, "site evidence predates factory evidence"])
    result = {stage: {k: v for (s, k), v in records.items() if s == stage} for stage in ("FAT", "SAT")}
    return {
        "machine_release": False,
        "review_only": True,
        "witnesses_authenticated": False,
        "register_sha256": attachment(content),
        "missing": sum(v["status"] == "missing" for v in records.values()),
        "issues": issues,
        "records": result,
    }


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    pack = out / "blank"
    initialize(pack)
    record = assess(pack, date(2026, 12, 23))
    (out / "acceptance.json").write_text(json.dumps(record, indent=2) + "\n")
    write(
        out / "phases.csv",
        ["phase", "topic", "validation", "rehearsal", "physical_evidence", "physical_status"],
        [[i, *r, "UNEXECUTED"] for i, r in enumerate(PHASES, 151)],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--init", type=Path)
    mode.add_argument("--folder", type=Path)
    mode.add_argument("--out", type=Path)
    p.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    a = p.parse_args()
    if a.init:
        initialize(a.init)
    elif a.folder:
        print(json.dumps(assess(a.folder, a.as_of), indent=2))
    else:
        generate(a.out)
