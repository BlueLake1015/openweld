"""Offline audit of the electrical reference bundle. Never connects to devices."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "hardware/arc_one/electrical"
REVIEW = BASE / "review"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def table(file):
    with file.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def verify_sources():
    projects = json.loads((BASE / "sources.json").read_text())
    total = 0
    for project in projects:
        for name, digest in project["sha256"].items():
            file = BASE / project["directory"] / name
            require(hashlib.sha256(file.read_bytes()).hexdigest() == digest, f"source changed: {file}")
            if file.suffix == ".zip":
                with zipfile.ZipFile(file) as archive:
                    require(archive.testzip() is None, f"bad archive: {file}")
            total += 1
    print(f"Verified {total} source files from {len(projects)} projects")


def check_feedback():
    """Compare the proposal to the WIS table, firmware and KiCad schematic export."""
    signals = {
        r["signal"]: r
        for r in table(ROOT / "electrical/netlist.csv")
        if r["circuit_cell"].startswith("24V opto")
    }
    firmware = (ROOT / "firmware/weld_supervisor/weld_supervisor.ino").read_text()
    pins = dict(re.findall(r"^constexpr uint8_t (\w+) = (\d+);", firmware, re.MULTILINE))
    rows = table(BASE / "feedback.csv")
    require(
        len(rows) == len(signals) == 7 and {r["signal"] for r in rows} == signals.keys(),
        "feedback coverage",
    )
    nets = {(r["ref"], r["pin"]): r["net"] for r in table(REVIEW / "taktflow-io-breakout.nets.csv")}
    used = set()
    for r in rows:
        name = r["signal"]
        require(r["gpio"] == signals[name]["gpio"] == "GP" + pins[name], f"{name} GPIO")
        require(
            r["level"] == signals[name]["active_level"] == "LOW" and signals[name]["direction"] == "in",
            name,
        )
        field = signals[name]["firmware_field"].removeprefix("Inputs.")
        require(f"in.{field} = low(pin::{name});" in firmware, f"{name} firmware polarity")
        i = int(r["field"].split(".")[1])
        require(r["board"] in ("A", "B") and 1 <= i <= 4, name)
        require(r["field"] == f"J4.{i}" and r["logic"] == f"J8.{i + 2}", name)
        for key in [(r["board"], i), r["gpio"]]:
            require(key not in used, f"duplicate {key}")
            used.add(key)
        for net, pairs in {
            f"/DI{i}": [("J4", i), (f"R{22 + i}", 1)],
            f"/DI{i}_R": [(f"R{22 + i}", 2), ("U8", 2 * i - 1)],
            "/DI_COM": [("U8", 2 * i), ("J4", 5)],
            f"/DI{i}_IN": [("U8", 18 - 2 * i), ("J8", i + 2), (f"R{26 + i}", 1)],
            "/+3V3": [(f"R{26 + i}", 2), ("J8", 2)],
            "/GND": [("U8", 17 - 2 * i), ("J8", 1)],
        }.items():
            for ref, pin in pairs:
                require(nets[ref, str(pin)] == net, f"{name} {ref}.{pin} expected {net}")
    print(
        "Seven auxiliary feedback channels match the saved schematic, WIS pin declarations and netlist"
    )


def groups(nodes):
    by_net = defaultdict(set)
    for ref, pin, net in nodes:
        if pin and net:
            by_net[net].add((ref, pin))
    return {frozenset(s) for s in by_net.values() if len(s) > 1}


def compare_cad(board):
    """Compare groups of assigned pins independent of KiCad net auto-naming."""
    from sexpdata import loads

    def children(node, key):
        return [v for v in node if isinstance(v, list) and str(v[0]) == key]

    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "source.xml"
        subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                str(xml),
                str(board.with_suffix(".kicad_sch")),
            ],
            check=True,
        )
        schematic = {
            (n.attrib["ref"], n.attrib["pin"], net.attrib["name"])
            for net in ET.parse(xml).findall(".//nets/net")
            for n in net.findall("node")
        }
    saved = {(r["ref"], r["pin"], r["net"]) for r in table(REVIEW / f"{board.stem}.nets.csv")}
    require(saved == schematic, f"{board.stem} schematic export differs")
    pads = []
    for fp in children(loads(board.read_text()), "footprint"):
        refs = [x[2] for x in children(fp, "property") if x[1] == "Reference"] or [
            x[2] for x in children(fp, "fp_text") if str(x[1]) == "reference"
        ]
        for pad in children(fp, "pad"):
            for net in children(pad, "net"):
                pads.append((refs[0], pad[1], net[1]))
    actual = groups(pads)
    require(actual and actual == groups(schematic), f"{board.stem} pad grouping mismatch")
    print(f"{board.stem}: {len(actual)} multi-pin nets match by membership")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", action="store_true", help="also requires KiCad CLI 10.0.9 and sexpdata")
    args = parser.parse_args()
    verify_sources()
    check_feedback()
    if args.cad:
        for board in sorted((BASE / "upstream").rglob("*.kicad_pcb")):
            compare_cad(board)
