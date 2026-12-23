"""Alternative conventional coupling envelopes, preserving unresolved interface space."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path

import cadquery as cq

from tools.pilot_cabinet import ROOT, write

from .cell import pair_check
from .conversion import conversion
from .station import save_step
from .vendor_fit import limits

OUT = ROOT / "cad/arc_one/coupling"


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    for name, base, diameter, length, mass in (
        ("PAP_reference", 340, 115, 90, 1000),
        ("CONV_flange", 370, 110, 60, 1200),
        ("CONV_torch", 340, 110, 60, 1200),
    ):
        parts = conversion()
        old, _ = parts.pop("CB1-space")
        if limits(old) != [-57.5, 340.0, -57.5, 57.5, 430.0, 57.5]:
            raise ValueError("revisit interface datums")
        envelope = cq.Solid.makeCylinder(diameter / 2, length, (0, base, 0), (0, 1, 0))
        parts["CB1-" + name] = (envelope, "darkorange")
        if pair_check(parts):
            raise ValueError("static interference")
        assembly = cq.Assembly(name=name)
        for tag, (obj, color) in parts.items():
            assembly.add(obj, name=tag, color=cq.Color(color))
        target = out / (name + ".step")
        save_step(assembly, target)
        check = cq.importers.importStep(str(target)).val()
        if not check.isValid() or len(check.Solids()) != len(parts):
            raise ValueError("invalid STEP round trip")
        records.append(
            [name, diameter, length, mass, base - 340, 430 - base - length, len(check.Solids()), "HOLD"]
        )
    write(
        out / "envelopes.csv",
        ["study", "OD_mm", "length_mm", "body_g", "gap_torch_mm", "gap_flange_mm", "solids", "release"],
        records,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
