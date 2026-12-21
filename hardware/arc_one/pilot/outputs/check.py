"""Re-run schematic, layout, pin connectivity and low-voltage DC checks."""

# SPDX-License-Identifier: Apache-2.0
import csv
import itertools
import json
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).parent.resolve()


def command(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def read_nets(path):
    tree = ET.parse(path)
    nets = tree.find("nets")
    dest = ET.Element("export")
    dest.append(nets)
    ET.ElementTree(dest).write(ROOT / "nets.xml")
    values = {c.attrib["ref"]: c.findtext("value") for c in tree.findall(".//components/comp")}
    pins = {}
    for n in nets.findall("net"):
        for t in n.findall("node"):
            pins.setdefault(t.attrib["ref"], {})[int(t.attrib["pin"])] = n.get("name").lstrip("/")
    with (ROOT / "parts.csv").open() as f:
        for p in csv.DictReader(f):
            if values[p["ref"]] != p["value"]:
                raise ValueError(f"value change {p['ref']}")
    return {ref: [pin[i + 1] for i in range(len(pin))] for ref, pin in pins.items()}


def deck(pins, a, b, vdd, broken=False):
    # Behavioral input models only. Threshold and LED model are illustrative.
    d = [
        "OpenWeld OW-ISO DC study",
        f"Vs V33 0 {vdd}",
        ".model logic SW(Ron=0.12 Roff=1e10 Vt=1.5 Vh=0)",
        ".model lamp D(Is=3e-13 N=2 Rs=1)",
    ]
    for name, val in zip(("A", "B"), (a, b), strict=True):
        if val != "Z":
            d.append(f"V{name} REQ_{name} 0 {vdd if val == '1' else 0}")
    parts = {r["ref"]: r["value"] for r in csv.DictReader((ROOT / "parts.csv").read_text().splitlines())}
    for ref, net in pins.items():
        p = ["0" if n == "GND" else n for n in net]
        if ref.startswith("R"):
            val = parts[ref].replace("4k7", "4700").replace("270R", "270")
            d.append(f"{ref} {p[0]} {p[1]} {val}")
        elif ref.startswith("Q") and not (broken and ref == "Q3"):
            d.append(f"S{ref} {p[2]} {p[1]} {p[0]} {p[1]} logic")
        elif ref.startswith("U"):
            d.extend([f"Vsense{ref} {p[0]} node{ref} 0", f"D{ref} node{ref} {p[1]} lamp"])
    d.extend([".control", "op", "print i(vsenseu1) i(vsenseu2)", "quit", ".endc", ".end"])
    return "\n".join(d) + "\n"


def study(pins, workspace):
    runs = []
    for broken, vdd, a, b in [
        (False, *case) for case in itertools.product((3.135, 3.3, 3.465), "01Z", "01Z")
    ] + [(True, 3.3, "1", "1")]:
        case = workspace / "trial.cir"
        case.write_text(deck(pins, a, b, vdd, broken))
        res = subprocess.run(
            ["ngspice", "-n", "-b", case], cwd=workspace, capture_output=True, text=True, check=True
        )
        currents = [
            float(ln.split("=")[1]) * 1e3
            for ln in res.stdout.splitlines()
            if ln.lower().startswith("i(vsenseu")
        ]
        expected = [a == "1" and (b != "1" or broken), b == "1" and a != "1"]
        for current, on in zip(currents, expected, strict=True):
            if not (5 <= current <= 30 if on else abs(current) < 0.4):
                raise ValueError(f"Unexpected currents {a} {b} {currents}")
        runs.append(
            {
                "fixture_V": vdd,
                "request_A": a,
                "request_B": b,
                "Q3_open": broken,
                "model_LED_A_mA": round(currents[0], 5),
                "model_LED_B_mA": round(currents[1], 5),
            }
        )
    (ROOT / "dc-study.json").write_text(json.dumps(runs, indent=2) + "\n")
    print("DC model, 27 healthy cases and one open-shunt counterexample reproduced")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "board.xml"
        command(
            "kicad-cli",
            "sch",
            "export",
            "netlist",
            "--format",
            "kicadxml",
            "-o",
            path,
            "OW-ISO.kicad_sch",
        )
        command("kicad-cli", "sch", "export", "pdf", "-o", "OW-ISO.pdf", "OW-ISO.kicad_sch")
        command(
            "kicad-cli",
            "pcb",
            "export",
            "pdf",
            "--mode-multipage",
            "--scale",
            "2.8",
            "-l",
            "F.Cu,B.Cu",
            "--common-layers",
            "Edge.Cuts,F.Silkscreen",
            "-o",
            "layout.pdf",
            "OW-ISO.kicad_pcb",
        )
        command("kicad-cli", "sch", "erc", "--exit-code-violations", "-o", "erc.rpt", "OW-ISO.kicad_sch")
        command(
            "kicad-cli",
            "pcb",
            "drc",
            "--schematic-parity",
            "--exit-code-violations",
            "-o",
            "drc.rpt",
            "OW-ISO.kicad_pcb",
        )
        study(read_nets(path), Path(tmp))


if __name__ == "__main__":
    main()
