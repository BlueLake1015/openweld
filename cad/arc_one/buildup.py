"""F10B, T30 and the material already present at the minimum-gap pose."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import cadquery as cq

from tools.buildup import STUDIES, screen
from tools.moving_scan import OUT as LOGS
from tools.travel_review import CENTER

from .conversion import TIP, conversion
from .extension import stops
from .station import save_step

OUT = Path(__file__).parent / "buildup"


def location(point):
    x, y, z = [v - c for v, c in zip(point, CENTER, strict=True)]
    return TIP[0] + x, TIP[1] + z, TIP[2] - y


def slab(rows, lower, upper):
    """Union the rectangular footprints reaching this level. A section must be connected."""
    low, high = [], []
    xs = sorted({x for row in rows for x in (row[3], row[5])})
    for a, b in pairwise(xs):
        intervals = sorted((r[4], r[6]) for r in rows if r[3] <= a and r[5] >= b)
        if not intervals or max(i[0] for i in intervals) >= min(i[1] for i in intervals):
            raise ValueError("disconnected strip union")
        for chain, y in ((low, intervals[0][0]), (high, max(i[1] for i in intervals))):
            if chain and chain[-1][1] == y:
                chain[-1] = (b, y)
            else:
                chain.extend(((a, y), (b, y)))
    poly = [(x - CENTER[0], y - CENTER[1]) for x, y in low + high[::-1]]
    body = cq.Workplane("XY").polyline(poly).close().extrude(upper - lower).val()
    return body.rotate((0, 0, 0), (1, 0, 0), -90).translate(location((190, 290, lower)))


def generate(out):
    cases = json.loads((LOGS / "clearance.json").read_text())
    out.mkdir(exist_ok=True, parents=True)
    records = {}
    for case in ("low", "high", "raised"):
        label = "high" if case == "raised" else case
        levels = STUDIES[label]
        data = cases["raised" if case == "raised" else "updated"]
        report, rows = screen(data["route"], levels)
        minimum = report["minimum"]
        if minimum != data[label]["minimum"] or minimum["part"] != "T1-nozzle-space":
            raise ValueError("unexpected witness")
        plate = report["coupon_top_mm"]
        # Compare all three solids at the same XY and process history.
        leg = cases["updated"]["high"]["minimum"]["leg"]
        position = data["route"][leg][3:]
        if position[:2] != cases["updated"]["high"]["minimum"]["position_mm"][:2]:
            raise ValueError("inconsistent pose")
        tip = location(position)
        assembly = cq.Assembly(name="B28-" + case)
        head = {k: (s.translate(tip), color) for k, (s, color) in conversion().items()}
        nozzle = head["T1-nozzle-space"][0]
        parts = {**stops(), **head}
        deposits = []
        for section in (1, 2):
            last = plate
            for index, height in enumerate(levels, 1):
                subset = [r for r in rows if r[0] < leg and r[2] == section and r[1] >= index]
                if not subset:
                    break
                obj = slab(subset, last, plate + height)
                last = plate + height
                parts[f"section-{section}-slice-{index}"] = (
                    obj,
                    ["red", "darkorange", "gold"][index - 1],
                )
                deposits.append(obj)
        for k, (s, c) in parts.items():
            assembly.add(s, name=k, color=cq.Color(c))
        material = cq.Compound.makeCompound(deposits)
        volume = sum(nozzle.intersect(s).Volume() for s in deposits)
        distance = nozzle.distance(material)
        if (volume > 1e-5) != (minimum["gap_mm"] < 0) or abs(
            distance - max(0, minimum["gap_mm"])
        ) > 1e-5:
            raise ValueError((volume, distance, minimum))
        with TemporaryDirectory() as d:
            path = Path(d) / f"B28-{case}.step"
            save_step(assembly, path)
            restored = cq.importers.importStep(str(path)).val()
            count = len(restored.Solids())
            if not restored.isValid() or count != len(parts):
                raise ValueError("invalid round trip")
            with ZipFile(out / (path.name + ".zip"), "w", ZIP_DEFLATED) as z:
                z.write(path, path.name)
        records[case] = {
            "machine_release": False,
            "solids": count,
            "leg": leg,
            "position_mm": position,
            "nozzle_distance_mm": round(distance, 6),
            "nozzle_overlap_mm3": round(volume, 6),
        }
        print(case, records[case], flush=True)
    (out / "solids.json").write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
