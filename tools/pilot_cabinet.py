"""Generate review drawings and wire schedule from the selected board interfaces."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HW = ROOT / "hardware/arc_one"
PILOT = HW / "pilot"
OUT = PILOT / "cabinet"
CONFIG = ROOT / "openweld/tracking/arc_one_config.g.txt"
CONNECTORS = {"J24", "J25", "J26", "J37", "J21", "J18", "J32", "J33", "J20"}


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def write(path, headers, rows):
    with path.open("w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(headers)
        w.writerows(rows)


def extract():
    sch = HW / "sources/Duet3-Mainboard-6HC/Duet3_Mainboard_6HC_v1.02/CAD/Duet3_MB_6HC.kicad_sch"
    with tempfile.TemporaryDirectory() as d:
        xml = Path(d) / "duet.xml"
        subprocess.run(
            ["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch], check=True
        )
        data = ET.parse(xml)
        nodes = sorted(
            (n.get("ref"), n.get("pin"), net.get("name"))
            for net in data.findall(".//nets/net")
            for n in net.findall("node")
            if n.get("ref") in CONNECTORS
        )
    write(OUT / "duet-connectors.csv", ["ref", "pin", "net"], nodes)


def audit(text):
    """Narrow parser for the pinned Arc One file, not a general G-code interpreter."""
    drivers = {}
    definitions = {}
    for line in text.splitlines():
        body = line.partition(";")[0].strip()
        if body.startswith("M584 "):
            drivers = {k: v.split(":") for k, v in re.findall(r"([XYZ])([0-9.:]+)", body)}
        if body.startswith("M574 "):
            m = re.fullmatch(r'M574 ([XYZ])[12] P"([^"]+)" S1', body)
            if not m:
                raise ValueError("unrecognized endstop format")
            definitions.setdefault(m[1], []).append(m[2].split("+"))
    if set(drivers) != set("XYZ") or set(definitions) != set("XYZ"):
        raise ValueError("incomplete axis definitions")
    holds = []
    for axis, group in definitions.items():
        if len(group) > 1:
            holds.append(f"{axis} later endstop assignment replaces earlier one")
        if len(group[-1]) != len(drivers[axis]):
            holds.append(f"{axis} driver count differs from effective switch count")
    return {
        "drivers": drivers,
        "switch_assignments": definitions,
        "effective": {k: v[-1] for k, v in definitions.items()},
        "holds": holds,
    }


def pages():
    pin = {r["net"]: f"C1 {r['ref']}.{r['pin']}" for r in read(OUT / "duet-connectors.csv")}
    config = audit(CONFIG.read_text())
    if config["drivers"] != {"X": ["0.2"], "Y": ["0.0", "0.1"], "Z": ["0.5"]} or config[
        "switch_assignments"
    ] != {"X": [["!io2.in"]], "Y": [["!io6.in"], ["!io7.in"]], "Z": [["!io5.in"]]}:
        raise ValueError("Review drawings against changed reference before reuse")
    motor = []
    for label, driver in [("X", 2), ("Y1", 0), ("Y2", 1), ("Z", 5)]:
        for coil in ("A2", "A1", "B2", "B1"):
            name = f"DRIVER_{driver}_{coil}"
            motor.append((pin[name], name, f"M-{label} / {coil}", "OEM MAP"))
    switches = []
    for axis, io in [("X", 2), ("Y1", 6), ("Y2", 7), ("Z", 5)]:
        switches.append(
            (
                pin[f"IO_{io}_IN"],
                f"IO_{io}_IN",
                f"LS-{axis} / signal",
                "HOLD" if axis.startswith("Y") else "REVIEW",
            )
        )
        switches.append(
            (pin[f"IO_{io}_IN"].split(".")[0] + ".3", "GND", f"LS-{axis} / return", "REVIEW")
        )
    switches.append((pin["IO_1_OUT"], "IO_1_OUT", "No connection", "BLOCKED"))
    aux = []
    for i, r in enumerate(read(HW / "electrical/feedback.csv"), 1):
        aux.append((f"XFB.{i:02} / auxiliary", r["signal"], f"FB-{r['board']} {r['field']}", "REVIEW"))
    aux.extend(
        [
            ("XFB.08 / common A", "DI_COM A", "FB-A J4.5", "REVIEW"),
            ("XFB.09 / common B", "DI_COM B", "FB-B J4.5", "REVIEW"),
            ("FB-B J4.4", "DI4", "Spare", "BLOCKED"),
        ]
    )
    logic = [
        (f"FB-{r['board']} {r['logic']}", r["net"], f"OW-MON {r['monitor']}", "BENCH")
        for r in read(PILOT / "monitor/harness.csv")
    ]
    bench = [
        ("Fixture P1.1", "V33", "OW-ISO J1.1", "BENCH"),
        ("Fixture P1.2", "REQ_A", "OW-ISO J1.2", "BENCH"),
        ("Fixture P1.3", "REQ_B", "OW-ISO J1.3", "BENCH"),
        ("Fixture P1.4", "GND", "OW-ISO J1.4", "BENCH"),
    ]
    for j, ch in enumerate("AB", 2):
        for k in (1, 2):
            bench.append((f"OW-ISO J{j}.{k}", f"{ch}{k}", f"Dummy load {ch} / {k}", "BENCH"))
    comm = [
        ("S1 / profiler", "GigE", "IPC1 / sensor NIC", "REVIEW"),
        ("Position latch", "Exposure ID + pose", "IPC1 / register", "OPEN"),
        ("PS1 / iWave", "OEM interface", "IF1 / RI FB PRO/i", "OPEN"),
        ("IF1 / copper", "PROFINET", "PLC1 / IO controller", "OPEN"),
        ("PLC1 / status export", "40-byte feedback", "IPC1 / file review", "OPEN"),
        ("OW-MON / Pico", "USB CDC", "IPC1 / log input", "BENCH"),
        ("C1 / Duet J46", "Ethernet", "Network design open", "HOLD"),
        ("LinuxCNC simulator", "Offset counts", "Memory pins only", "SIM ONLY"),
    ]
    protection = [
        ("Supply and PE", "Bonding / isolation", "Cabinet power design", "OPEN"),
        ("E-stop and guards", "Protective inputs", "SR1 / independent logic", "OPEN"),
        ("SR1 / stop function", "Motion stop", "Drive final elements", "OPEN"),
        ("ZB1 / retention", "Gravity load", "Load verification", "OPEN"),
        ("SR1 / arc inhibit", "Independent stop", "PS1 / OEM review", "OPEN"),
        ("SR1 / laser inhibit", "Laser emission", "S1 / option review", "OPEN"),
        ("EX1 / extraction", "Flow proof", "Risk assessment", "OPEN"),
        ("Reset station", "Restart prevention", "SR1 / monitored reset", "OPEN"),
        ("Final elements", "Feedback monitoring", "SR1 / diagnostics", "OPEN"),
    ]
    return [
        (
            "Cell interfaces",
            "Functional interfaces only. Duet and LinuxCNC are alternative motion architectures.",
            comm,
        ),
        (
            "Duet motion reference",
            "J numbers are schematic references. Motor-side polarity, terminal order and cable ratings require validation.",
            motor,
        ),
        (
            "Homing and reserved output",
            "HOLD    The second Y assignment supersedes the first. Verify both pairs and polarities. Keep J20.4 disconnected.",
            switches,
        ),
        (
            "Auxiliary inputs",
            "Proposed XFB strip for status copies. No safety function. Source contacts, supply, common and fusing remain open.",
            aux,
        ),
        (
            "Monitor logic harnesses",
            "J8 logic on two TaktFlow boards. Separate returns join on the Pico. Never apply field voltage here.",
            logic,
        ),
        (
            "Isolated output fixture",
            "Independent low-voltage test fixture only. No direct connection to OW-MON, the welder, a PLC or machine outputs.",
            bench,
        ),
        (
            "Protection design register",
            "Functional requirements only. Final circuits, terminal numbers and stopping behavior require qualified engineering.",
            protection,
        ),
    ]


def render(index, page, total):
    title, note, lines = page
    s = ['<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 1400 990">']

    def box(x, y, w, h, fill):
        s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')

    def text(x, y, t, size=17, c="#153346", bold=False, center=False):
        weight = 700 if bold else 400
        align = "middle" if center else "start"
        s.append(
            f'<text font-family="DejaVu Sans" x="{x}" y="{y}" font-size="{size}" fill="{c}" font-weight="{weight}" text-anchor="{align}">{escape(t)}</text>'
        )

    box(0, 0, 1400, 990, "white")
    box(0, 0, 1400, 66, "#123544")
    text(55, 43, "OPENWELD     /     ARC ONE     +     ELECTRICAL REVIEW", 21, "white", True)
    text(1180, 43, f"EC-{index:02}     /     {total:02}", 21, "#8de1c7", True)
    text(55, 125, title, 38, bold=True)
    text(55, 167, note, 18)
    for x, label in [
        (55, "ID"),
        (190, "SOURCE"),
        (604, "SIGNAL / INTERFACE"),
        (885, "DESTINATION"),
        (1200, "STATUS"),
    ]:
        text(x, 220, label, 15, "#527687", True)
    step = min(60, 632 / len(lines))
    for k, (a, b, c, status) in enumerate(lines):
        y = 248 + k * step
        color = "#a43e2d" if status in ("HOLD", "BLOCKED") else "#236658"
        if k % 2 == 0:
            box(42, y - 16, 1316, step, "#f1f6f7")
        text(55, y + 9, f"W{index}{k + 1:02}", 16)
        text(190, y + 9, a, bold=True)
        for start, end in [(462, 575), (812, 858)]:
            box(start, y + 2, end - start, 2, color)
            s.append(
                f'<circle cx="{start}" cy="{y + 3}" r="4" fill="{color}"/><circle cx="{end}" cy="{y + 3}" r="4" fill="{color}"/>'
            )
        text(694, y + 9, b, 16, center=True)
        text(885, y + 9, c)
        text(1200, y + 9, status, 15, color, True)
    box(42, 890, 1316, 2, "#315769")
    text(55, 930, "CONCEPT A     /     NO ENERGIZATION OR FABRICATION RELEASE", 18, "#a43e2d", True)
    text(
        55,
        959,
        "Source reference    Duet 3 6HC v1.02     •     Arc One 6e87e99     •     OW-MON A     •     OW-ISO A",
        15,
    )
    return "\n".join(s + ["</svg>"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extract-duet", action="store_true", help="re-extract connector references with KiCad CLI"
    )
    if parser.parse_args().extract_duet:
        extract()
    import cairosvg

    sheets = pages()
    (OUT / "configuration-audit.json").write_text(json.dumps(audit(CONFIG.read_text()), indent=2) + "\n")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        pdfs = []
        for i, page in enumerate(sheets, 1):
            diagram = render(i, page, len(sheets))
            (OUT / f"EC-{i:02}.svg").write_text(diagram + "\n")
            pdf = Path(tmp) / f"{i}.pdf"
            cairosvg.svg2pdf(bytestring=diagram.encode(), write_to=str(pdf))
            pdfs.append(pdf)
            for k, row in enumerate(page[2], 1):
                rows.append((f"W{i}{k:02}", page[0], *row))
        subprocess.run(["pdfunite", *pdfs, OUT / "cabinet-review.pdf"], check=True)
    write(OUT / "schedule.csv", ["id", "sheet", "from", "signal", "to", "status"], rows)


if __name__ == "__main__":
    main()
