"""The original Arc One machine in OpenWeld coordinates, without the parts we replace.

Machine coordinates, in mm: X along the weld, Y away from the operator, Z up.
Z is the height above the machine table. A pose is the position of the wire tip.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import csv
import hashlib
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "hardware/arc_one/sources/arcResearch/arcOne/arcOneFullAssembly.STEP.zip"
STEP_SHA = "a7cd50fea1dafe2a1871a94cfe2ec9e362c8c983a9a57f0e4911d5c73a4b87c7"
CACHE = ROOT / "build/cad/arc_one.brep"
INVENTORY = Path(__file__).with_name("arc_one_solids.csv")  # names and motion group of every solid

ZERO = (97.0, -95.0, 183.2)  # machine zero in the source file's X, Z and Y
REACH = 82.0  # torch centre line in front of the Z column
COLUMN = 135.0  # lower end of the Z column above the wire tip
SCREW_SLIDE = 2.5  # screws move this far away from the motors to clear a 21 mm shaft

FLAG, FLAG_DROP = 1231, 110.0  # Z home flag: slide it down the column so it trips just above Z max

Y_FLAGS, Y_SPACER = (1223, 1224), 10.0  # Y home flags, moved back by a spacer each

BACK_PLATE = 1121
CABLE_HOLES = [(-27.0, 425.0), (555.0, 425.0)]  # x and z of the two holes to drill in it, 45 mm

MOTORS = {44: "Y left", 55: "Y right", 529: "X", 824: "Z"}
SCREWS = {46: (0, -1, 0), 53: (0, -1, 0), 523: (1, 0, 0), 826: (0, 0, -1)}  # away from the motor
REPLACED = (
    set(MOTORS)
    | {45, 54, 531, 825}  # couplings with a 6.35 mm bore
    | {1068, 1071}  # electronics panel, build platform
    | {1124}  # chain mount on the carriage, now D05
    | set(range(1072, 1082))  # hold-down clamps of the old platform
    | set(range(1117, 1122)) - {1121}  # roof, screens and vacuum port
    | set(range(1125, 1222))  # printer controller and power box
    | set(range(1232, 1255))  # original torch
)


def _load() -> list[cq.Solid]:
    if not CACHE.exists():
        if not SOURCE.exists():
            raise SystemExit("Arc One source files missing. Run: python tools/fetch_arc_one.py")
        with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(SOURCE) as z:
            data = z.read("ArcOne Full Assembly.STEP")
            if hashlib.sha256(data).hexdigest() != STEP_SHA:
                raise ValueError("Arc One model changed. Check the part numbers in base.py first.")
            path = Path(d) / "arc.step"
            path.write_bytes(data)
            solids = cq.importers.importStep(str(path)).val().Solids()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        partial = CACHE.with_suffix(".partial")
        cq.Compound.makeCompound(solids).exportBrep(str(partial))
        partial.rename(CACHE)
    solids = cq.Shape.importBrep(str(CACHE)).Solids()
    if len(solids) != 1257:
        raise ValueError(f"expected 1257 solids in {CACHE}, found {len(solids)}")
    return solids


@lru_cache(maxsize=1)
def inventory() -> list[dict]:
    with INVENTORY.open() as f:
        return list(csv.DictReader(f))


def to_machine(shape: cq.Shape) -> cq.Shape:
    """Source file axes (X, up, towards operator) to machine axes."""
    return shape.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 90).translate(
        cq.Vector(-ZERO[0], ZERO[1], -ZERO[2])
    )


# Where the wire tip would sit if our head were bolted to the column as drawn in the source file.
SOURCE_POSE = (203.37475 - ZERO[0], 395.52323 - REACH + ZERO[1], 449.83 - COLUMN - ZERO[2])


def shift(group: str, pose) -> cq.Vector:
    """Move of a group when the wire tip is at `pose`."""
    d = [p - s for p, s in zip(pose, SOURCE_POSE, strict=True)]
    return cq.Vector(*(v if axis in group else 0.0 for v, axis in zip(d, "XYZ", strict=True)))


@lru_cache(maxsize=1)
def solids() -> dict[int, tuple[cq.Solid, str]]:
    """Retained Arc One solids in machine axes at SOURCE_POSE, with their motion group."""
    out = {}
    for i, (s, row) in enumerate(zip(_load(), inventory(), strict=True)):
        if i in REPLACED:
            continue
        s = to_machine(s)
        if i in SCREWS:
            s = s.translate(cq.Vector(*(SCREW_SLIDE * v for v in SCREWS[i])))
        if i == FLAG:
            s = s.translate(cq.Vector(0, 0, -FLAG_DROP))
        if i in Y_FLAGS:
            s = s.translate(cq.Vector(0, Y_SPACER, 0))
        if i == BACK_PLATE:
            holes = [cq.Solid.makeCylinder(22.5, 40, cq.Vector(x, 750, z), cq.Vector(0, 1, 0)) for x, z in CABLE_HOLES]
            s = s.cut(*holes).Solids()[0]
        out[i] = (s, row["motion"])
    return out
