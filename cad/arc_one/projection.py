"""One-axis translational sweep by projection of triangulated STEP boundaries."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from functools import cache
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import numpy as np
import shapely

from tools.travel_review import intervals, layout, write

from .conversion import shift
from .mount import ARC

OUT = Path(__file__).parent / "service"


def project():
    OUT.mkdir(exist_ok=True)
    route = json.loads((OUT.parents[2] / "docs/results/moving/clearance.json").read_text())["raised"][
        "route"
    ]
    xyz = np.array([r[3:] for r in route])
    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "arc.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        source = cq.importers.importStep(str(path)).val().Solids()
    if len(source) != 1257:
        raise ValueError("unexpected source")

    @cache
    def silhouette(i, g, axis):
        vertices, faces = source[int(i)].tessellate(0.001, 0.08)
        v = np.array([p.toTuple() for p in vertices]) + shift(g)
        tri = np.delete(v, "XZY".index(axis), axis=1)[faces]
        patches = shapely.polygons(tri)
        union = shapely.union_all(patches[shapely.area(patches) > 1e-12], grid_size=0.000001)
        if union.is_empty or not union.is_valid:
            raise ValueError(i)
        return union

    rows = []
    for a, b, ga, gb, *span in intervals(*layout()):
        lo = np.maximum(xyz.min(axis=0), span[:3])
        hi = np.minimum(xyz.max(axis=0), span[3:])
        if np.any(lo > hi):
            continue
        (axis,) = [j for j in "XYZ" if j in gb and j not in ga]
        s, t = silhouette(a, ga, axis), silhouette(b, gb, axis)
        gap = s.distance(t)
        overlap = s.intersection(t).area
        rows.append(
            [a, b, axis, round(gap, 6), round(overlap, 6), "separated mesh" if gap > 0.02 else "review"]
        )
        if len(rows) % 20 == 0:
            print(len(rows), flush=True)
    write(
        OUT / "projection.csv",
        ["first", "second", "axis", "gap_mm", "projected_overlap_mm2", "classification"],
        rows,
    )


if __name__ == "__main__":
    project()
