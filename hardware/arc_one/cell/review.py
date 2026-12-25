"""KiCad outputs and net checks for the two reference boards. No machine connection."""

# SPDX-License-Identifier: Apache-2.0
import csv
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).parent.resolve()


def review(name, *, directory=HERE):
    folder = directory / name

    def cli(*args):
        subprocess.run(["kicad-cli", *args], cwd=folder, check=True)

    sch = name + ".kicad_sch"
    pcb = name + ".kicad_pcb"
    cli("sch", "erc", "--exit-code-violations", "-o", "erc.rpt", sch)
    cli(
        "pcb",
        "drc",
        "--schematic-parity",
        "--refill-zones",
        "--save-board",
        "--exit-code-violations",
        "-o",
        "drc.rpt",
        pcb,
    )
    cli("sch", "export", "pdf", "-o", name + ".pdf", sch)
    cli(
        "pcb",
        "export",
        "pdf",
        "--mode-multipage",
        "--scale",
        "1.65",
        "-l",
        "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Silkscreen",
        "--common-layers",
        "Edge.Cuts",
        "-o",
        "layers.pdf",
        pcb,
    )
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "nets.xml"
        cli("sch", "export", "netlist", "--format", "kicadxml", "-o", path, sch)
        tree = ET.parse(path)
        mapping = sorted(
            (n.get("ref"), n.get("pin"), net.get("name").lstrip("/"))
            for net in tree.findall(".//nets/net")
            for n in net.findall("node")
        )
        with (folder / "pins.csv").open("w") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["ref", "pin", "net"])
            w.writerows(mapping)
        plot = Path(d) / "review"
        plot.mkdir()
        cli(
            "pcb",
            "export",
            "gerbers",
            "--check-zones",
            "-l",
            "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Silkscreen,F.Paste,Edge.Cuts",
            "-o",
            str(plot) + "/",
            pcb,
        )
        cli("pcb", "export", "drill", "--excellon-separate-th", "-o", str(plot) + "/", pcb)
        if len(list(plot.glob("*.drl"))) < 2 or not {
            ".gtl",
            ".gbl",
            ".g1",
            ".g2",
            ".gtp",
            ".gto",
            ".gts",
            ".gbs",
            ".gm1",
        } <= {f.suffix for f in plot.iterdir()}:
            raise RuntimeError(f"unexpected review layers for {name}: {list(plot.iterdir())}")
        with zipfile.ZipFile(folder / "review-plots.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted(plot.iterdir()):
                z.write(file, file.name)
            z.writestr(
                "REVIEW-ONLY.txt",
                "Engineering review only. No production authorization. Confirm parts, insulation, stackup, drill and netlist. See the parent README and parts.csv for DNP references.\n",
            )


if __name__ == "__main__":
    for design in ("OW-RX4", "OW-SUP"):
        review(design)
