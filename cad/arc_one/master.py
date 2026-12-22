"""Combine the local OEM studies and service revisions at the reference pose, review only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path

from tools.pilot_cabinet import ROOT, write

from .conversion import TIP, combined
from .extension import carrier, panels
from .service import doors, fixture, services
from .vendor_fit import CACHE, drives, limits, obtain, scanner


def generate(output, out, fetch=False):
    out.mkdir(exist_ok=True, parents=True)
    head, cab = {}, {}
    for name, obj in obtain(CACHE, fetch):
        if name.startswith("LLT"):
            scanner(obj, CACHE, parts=head)
        elif name.startswith("EM"):
            drives(obj, CACHE, CACHE, parts=cab)
    if "S1-MB25" not in head or len([r for r in cab if r.startswith("D70-")]) != 4:
        raise ValueError("missing vendor parts")
    parts = {}
    rows = []
    for group, batch in [
        ("head", head),
        ("cabinet", cab),
        ("fixture", fixture()[0]),
        ("guard", {"G11-right": panels()["G11-right"], **doors(0)}),
        ("carrier", carrier()),
        ("service", services(190, 290, 100)),
    ]:
        for tag, (s, color) in batch.items():
            obj = s.translate(TIP) if group == "head" else s
            rows.append([group, tag, len(obj.Solids()), *limits(obj), round(obj.Volume(), 3), "HOLD"])
            if group != "head":
                if tag in parts:
                    raise ValueError(tag)
                parts[tag] = (obj, color)
    write(
        out / "assembly.csv",
        [
            "group",
            "ref",
            "solids",
            "xmin",
            "ymin",
            "zmin",
            "xmax",
            "ymax",
            "zmax",
            "volume_mm3",
            "release",
        ],
        rows,
    )
    combined(head, output, master=(out, parts))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--out", type=Path, default=ROOT / "docs/results/product")
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    generate(a.destination, a.out, a.fetch)
