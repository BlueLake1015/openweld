"""Supervisor board OW-WS1: schematic, layout, checks and production files.

    python -m hardware.gantry.board make     schematic, placement, routing, checks, production files
    python -m hardware.gantry.board check    rule checks only
    python -m hardware.gantry.board files    copy the project here and write the production files

`make` needs KiCad 7 or later with its Python, a Java 17 or later that can open windows, and freerouting.jar.
The checks need kicad-cli 8 or later. Paths: OPENWELD_KICAD_CLI, OPENWELD_FREEROUTING, OPENWELD_JAVA.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from . import place, schematic
from .tools import ROOT, run

HERE = Path(__file__).parent
WORK = ROOT / "build/board"
NAME = schematic.NAME

POWER = ["+24V_IN", "24V_F", "+24V", "24V_OUT", "LAMP_COM", "GND", "24V_SAFE", "+5V", "5V_HALL", "VSYS"]
COIL = ["K1_CHAIN", "K2_CHAIN", *(f for _, f in schematic.OUTPUTS)]
TOUCH = ["S+", "S-", "12V_T"]
SETTING = ["GND_A", "15V_A", "5V_A", "PF_A", "PV_A", "FEED_OUT", "VOLT_OUT"]


def sch(folder: Path) -> schematic.Design:
    d = schematic.write(folder)
    r = run("sch", "export", "netlist", "--format", "kicadsexpr", "-o", folder / "netlist.net", folder / f"{NAME}.kicad_sch")
    if r.returncode:
        raise SystemExit(r.stderr)
    return d


def netlist(path: Path) -> dict[str, set[str]]:
    from .kicad import parse

    tree = parse(path.read_text())
    out = {}
    for net in next(e for e in tree if isinstance(e, list) and e[0] == "nets")[1:]:
        get = lambda x, k: next(e[1].strip('"') for e in x if isinstance(e, list) and e[0] == k)  # noqa: E731
        out[get(net, "name").lstrip("/")] = {f"{get(n, 'ref')}.{get(n, 'pin')}" for n in net if isinstance(n, list) and n[0] == "node"}
    return out


def classes(nets: dict[str, set[str]]) -> dict[str, str]:
    """Nets without a name of their own take the class of the floating circuit they belong to."""
    table = {n: "Power" for n in POWER} | {n: "Coil" for n in COIL} | {n: "Touch" for n in TOUCH} | {n: "Setting" for n in SETTING}
    side: dict[str, str] = {}
    for n, pins in nets.items():
        if table.get(n) in ("Touch", "Setting"):
            side.update({p.split(".")[0]: table[n] for p in pins})
    bridge = {r for n, pins in nets.items() if table.get(n) not in ("Touch", "Setting") and n in {*POWER, "+3V3"} for r in (p.split(".")[0] for p in pins)}
    changed = True
    while changed:
        changed = False
        for n, pins in nets.items():
            refs = {p.split(".")[0] for p in pins}
            hit = {side[r] for r in refs if r in side and r not in bridge}
            if n.startswith("Net-") and n not in table and hit:
                table[n] = hit.pop()
                side.update({r: table[n] for r in refs})
                changed = True
    return table


def make() -> None:
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    d = sch(WORK)
    nets = netlist(WORK / "netlist.net")
    spec = {
        "places": place.places(d.group), "size": [place.WIDTH, place.HEIGHT], "moat": place.MOAT, "floating": place.FLOATING,
        "holes": place.HOLES, "plane_3v3": place.PLANE_3V3, "connectors": schematic.CONNECTORS, "classes": classes(nets),
    }  # fmt: skip
    (WORK / "place.json").write_text(json.dumps(spec, indent=1))
    python = os.environ.get("OPENWELD_KICAD_PYTHON", "/usr/bin/python3")
    for step in ("place", "export"):
        subprocess.run([python, HERE / "layout.py", step, WORK], check=True)
    jar = os.environ.get("OPENWELD_FREEROUTING", ROOT / "build/vendor/freerouting/fr.jar")
    log = subprocess.run(
        ["timeout", "900", "xvfb-run", "-a", os.environ.get("OPENWELD_JAVA", "java"), "-jar", str(jar), "-de", "route.dsn", "-do", "route.ses", "-mp", "30", "-mt", "1", "-da", "-dl"],
        cwd=WORK, capture_output=True, text=True,
    )  # fmt: skip
    (WORK / "route.log").write_text(log.stdout + log.stderr)
    if not (WORK / "route.ses").exists():
        raise SystemExit("ERROR: the router gave no result, see build/board/route.log")
    subprocess.run([python, HERE / "layout.py", "finish", WORK], check=True)


def drc(folder: Path) -> list[str]:
    """Rule check of the layout and comparison with the schematic. Empty lists mean clean."""
    out = folder / "drc.json"
    r = run("pcb", "drc", "--severity-all", "--schematic-parity", "--format", "json", "-o", out, folder / f"{NAME}.kicad_pcb", checks=True)
    if not out.exists():
        raise SystemExit(f"ERROR: kicad-cli 8 or later is needed for the checks: {r.stderr[-200:]}")
    d = json.loads(out.read_text())
    found = [v for k in ("violations", "unconnected_items", "schematic_parity") for v in d[k]]
    return [f"{v['severity']}: {v['description']}: " + " / ".join(i["description"] for i in v["items"]) for v in found]


def erc(folder: Path) -> list[str]:
    out = folder / "erc.json"
    run("sch", "erc", "--severity-all", "--format", "json", "-o", out, folder / f"{NAME}.kicad_sch", checks=True)
    return [f"{v['severity']}: {v['description']}" for s in json.loads(out.read_text())["sheets"] for v in s["violations"]]


def check(folder: Path = WORK) -> int:
    bad = 0
    for name, found in (("schematic", erc(folder)), ("layout", drc(folder))):
        print(f"{name}: {len(found)} problems")
        for line in found[:40]:
            print("  " + line[:230])
        bad += len(found)
    return bad


KEEP = ("kicad_sch", "kicad_pcb", "kicad_pro", "kicad_dru")


def files() -> None:
    """Copy the project and write what a board maker needs. Refuses a board with open problems."""
    if check(WORK):
        raise SystemExit("ERROR: fix the problems first")
    HERE.joinpath(NAME).mkdir(exist_ok=True)
    out = HERE / NAME
    for ext in KEEP:
        shutil.copyfile(WORK / f"{NAME}.{ext}", out / f"{NAME}.{ext}")
    fab = WORK / "fab"
    shutil.rmtree(fab, ignore_errors=True)
    fab.mkdir()
    pcb = out / f"{NAME}.kicad_pcb"
    layers = "F.Cu,GND1.Cu,GND2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.SilkS,B.SilkS,Edge.Cuts"
    for args in (
        ("pcb", "export", "gerbers", "--layers", layers.replace("GND1.Cu", "In1.Cu").replace("GND2.Cu", "In2.Cu"), "-o", f"{fab}/", pcb),
        ("pcb", "export", "drill", "-o", f"{fab}/", pcb),
        ("pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "front", "-o", out / "positions.csv", pcb),
        ("sch", "export", "pdf", "-o", out / "schematic.pdf", out / f"{NAME}.kicad_sch"),
        ("pcb", "export", "pdf", "--layers", "F.Cu,F.Mask,F.SilkS,Edge.Cuts", "-o", out / "layout.pdf", pcb),
    ):
        r = run(*args)
        if r.returncode:
            raise SystemExit(f"ERROR: {args[2]}: {r.stderr or r.stdout}")
    with zipfile.ZipFile(out / "gerbers.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(fab.iterdir()):
            z.write(f, f.name)
    rows: dict[tuple, list[str]] = {}
    for ref, part in schematic.Design().build().parts.items():
        if ref[0] not in "#H":
            rows.setdefault((part["MPN"], part["value"], part["footprint"].split(":")[-1]), []).append(ref)
    with (out / "parts.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qty", "references", "part", "value", "footprint"])
        for (mpn, val, fp), refs in sorted(rows.items(), key=lambda r: r[1][0]):
            w.writerow([len(refs), " ".join(refs), mpn, val, fp])
        w.writerow([4, "", "Screw M3 x 6 with spacer 10 mm", "M3", "mounting"])


if __name__ == "__main__":
    sys.exit({"make": make, "check": check, "files": files}[sys.argv[1]]())
