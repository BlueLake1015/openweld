"""Cross-reference local equipment, CAD, PCB population and Python package metadata."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from importlib.metadata import distribution
from pathlib import Path

from tools.product_audit import CELL, OUT, ROOT, read, write


def dependencies():
    for line in (ROOT / "tools/review-py312.txt").read_text().splitlines():
        name, pin = line.split("==")
        pkg = distribution(name)
        if pkg.version != pin:
            raise ValueError(f"{name} differs from review environment")
        m = pkg.metadata
        license = (
            m.get("License-Expression")
            or m.get("License")
            or " | ".join(k for k in m.get_all("Classifier", []) if k.startswith("License ::"))
        )
        if not license or len(license) > 180:
            license = "See distribution metadata"
        notices = [
            str(k) for k in pkg.files or [] if "license" in str(k).lower() or "copying" in str(k).lower()
        ]
        yield [name, pin, " ".join(license.split()), " | ".join(sorted(notices)), "REVIEW"]


def placements():
    choices = read(OUT.parent / "digital/sourcing.csv")
    ids = {
        (r["board"].split()[0], ref): r["part_or_supplier_id"]
        for r in read(CELL / "board-bom.csv")
        for ref in r["reference"].split()
    }
    qty = {r["id"]: int(r["qty"]) for r in read(OUT.parent / "review/quotes.csv")}
    for pcb in sorted(CELL.glob("OW-*/*.kicad_pcb")):
        board = pcb.stem
        copies = qty["BUF1-4" if board == "OW-PD2" else board]
        for r in read(pcb.parent / "parts.csv"):
            fp, ref, value = r["footprint"], r["ref"], r["value"]
            options = [
                o
                for o in choices
                if o["design"].split()[0] == board
                and o["footprint"] == fp
                and (value == o["value"] or (fp.startswith("H") and o["value"] == "2.54 mm header"))
            ]
            if len(options) > 1:
                raise ValueError(ref)
            option = options[0] if options else {}
            skip = "DNP" in value
            yield [
                board,
                ref,
                value,
                fp,
                copies,
                0 if skip else copies,
                ids.get((board, ref), ""),
                option.get("candidate", ""),
                option.get("review_before_substitution", ""),
                "DNP" if skip else "HOLD",
            ]


def takeoff():
    parts = read(OUT / "assembly.csv")
    for r in read(OUT.parent / "review/quotes.csv"):
        key = r["id"]
        prefixes = {
            "D1-D4": ("D-",),
            "G14": ("lug", "pin", "seat", "handle"),
            "C12": ("Y-loop", "Z-loop", "Y-tray", "Z-tray"),
            "C13": ("Y-fixed", "Z-fixed", "Y-moving", "Z-moving"),
            "XR": ("Rail-X",),
            "CP1": ("coupon-",),
            "T31": ("T31-",),
            "CAB1": ("Cabinet-", "Backplate"),
            "CNC1": ("CNC1-",),
            "SR1": ("SR1-",),
            "DRVPS": ("PWR-drive",),
            "AUX1": ("PWR-aux",),
        }
        tags = [
            p["ref"]
            for p in parts
            if p["ref"] == key or p["ref"].startswith(prefixes.get(key, (key + "-",)))
        ]
        yield [
            key,
            r["scope"],
            r["qty"],
            r["part"],
            " ".join(tags),
            r["catalog_net_eur"],
            r["constraint"],
            "HOLD",
        ]


def generate(out, licenses=False):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "takeoff.csv",
        ["id", "scope", "qty", "part", "related_M92_refs", "catalog_each_EUR", "constraint", "release"],
        takeoff(),
    )
    write(
        out / "placements.csv",
        [
            "board",
            "ref",
            "value",
            "footprint",
            "copies",
            "fit_total",
            "listed_id",
            "candidate_supplier_id",
            "review",
            "status",
        ],
        placements(),
    )
    if licenses:
        write(
            out / "dependencies.csv",
            ["package", "version", "declared_license", "local_notices", "status"],
            dependencies(),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--licenses", action="store_true")
    a = p.parse_args()
    generate(a.out, a.licenses)
