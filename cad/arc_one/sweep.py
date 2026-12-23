"""Reopen the M92 STEP and examine donor contacts in the restricted travel box."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import tempfile
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import numpy as np
import shapely

from tools.pilot_cabinet import ROOT, read, write
from tools.travel_review import BOUNDS, CENTER, GROUPS, layout, simulator

OUT = ROOT / "cad/arc_one/m92"
PRODUCT = ROOT / "docs/results/product"


def identify(boxes):
    """Match the export order, checking every reference against the independent ledgers."""
    if boxes.shape != (1444, 2, 3) or not np.isfinite(boxes).all() or (boxes[:, 0] >= boxes[:, 1]).any():
        raise ValueError("M92 solid count or dimensions")
    rows = []

    def add(ref, group, count, expected):
        start = len(rows)
        subset = boxes[start : start + count]
        extent = np.r_[subset[:, 0].min(axis=0), subset[:, 1].max(axis=0)]
        if len(subset) != count or not np.allclose(extent, expected, rtol=0, atol=0.00002):
            raise ValueError(f"STEP inventory mismatch at {ref}")
        for j, b in enumerate(subset):
            rows.append([start + j, group, ref, j + 1, *b.ravel().round(6)])

    for r in read(PRODUCT / "assembly.csv"):
        add(r["ref"], r["group"], int(r["solids"]), [float(r[k]) for k in BOUNDS])
    model = layout()
    for name in GROUPS:
        for ref, g, b in zip(*model, strict=True):
            if ref.isdecimal() and g == name:
                world = np.sort(b[:, [0, 2, 1]] * [1, 1, -1], axis=0)
                add(ref, g, 1, world.ravel())
    if len(rows) != len(boxes):
        raise ValueError("unassigned solids")
    return rows


def silhouette(obj, axis):
    # Every triangle projects onto the plane normal to relative motion.
    # This union is translation invariant for the single-axis donor pairs.
    vertices, faces = obj.tessellate(0.005, 0.08)
    xy = np.delete(np.array([v.toTuple() for v in vertices]), axis, axis=1)
    triangles = shapely.polygons(xy[np.array(faces)])
    result = shapely.union_all(triangles[shapely.area(triangles) > 1e-10], grid_size=1e-6)
    if result.is_empty or not result.is_valid:
        raise ValueError("invalid projection")
    return result


def contacts(rows, solid):
    indices = {r[2]: r[0] for r in rows if r[2].isdecimal()}
    low, high, _ = simulator("t30.ini")

    @lru_cache(None)
    def projection(idx, axis):
        return silhouette(solid(idx), axis)

    for r in read(PRODUCT / "travel.csv"):
        if r["group"] != "donor":
            continue
        a, b = r["first"], r["second"]
        ia, ib = indices[a], indices[b]
        sa, sb = rows[ia], rows[ib]
        relative = set(sb[1]) - set(sa[1])
        if len(relative) != 1:
            raise ValueError("expected single-axis pair")
        letter = relative.pop()
        axis = "XZY".index(letter)
        j = "XYZ".index(letter)
        sign = -1 if letter == "Y" else 1
        left, right = projection(ia, axis), projection(ib, axis)
        gap = left.distance(right)
        area = left.intersection(right).area
        volumes = []
        if gap < 0.05:
            # Fresh solids, without triangulations, at three offsets in the
            # overlapping interval. These samples do not certify its interior.
            ends = sorted([sign * (sa[4 + axis] - sb[7 + axis]), sign * (sa[7 + axis] - sb[4 + axis])])
            start = max(ends[0], low[j] - CENTER[j])
            stop = min(ends[1], high[j] - CENTER[j])
            if stop <= start:
                raise ValueError("empty travel interval")
            for delta in np.linspace(start, stop, 3):
                shift = np.eye(3)[axis] * sign * delta
                common = solid(ia).intersect(solid(ib).translate(tuple(shift)))
                if not common.isValid():
                    raise ValueError(f"invalid intersection {a} {b}")
                volumes.append(round(sum(abs(s.Volume()) for s in common.Solids()), 7))
        yield [
            a,
            b,
            letter,
            round(gap, 6),
            round(area, 6),
            *(
                [round(CENTER[j] + start, 6), round(CENTER[j] + stop, 6), *volumes]
                if volumes
                else [""] * 5
            ),
        ]


def generate(archive, out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d, ZipFile(archive) as z:
        path = Path(d) / "master.step"
        path.write_bytes(z.read("OpenWeld-M92-cell.step"))
        solids = cq.importers.importStep(str(path)).val().Solids()
        boxes = []
        for obj in solids:
            b = obj.BoundingBox()
            boxes.append([b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax])
        rows = identify(np.asarray(boxes).reshape(-1, 2, 3))
        write(out / "solids.csv", ["index", "group", "ref", "body", *BOUNDS], rows)
        write(
            out / "donor.csv",
            [
                "first",
                "second",
                "axis",
                "mesh_gap_mm",
                "projected_overlap_mm2",
                "start_mm",
                "end_mm",
                "start_mm3",
                "middle_mm3",
                "end_mm3",
            ],
            contacts(rows, lambda i: solids[i].copy()),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--out", type=Path, default=OUT)
    args = p.parse_args()
    generate(args.archive, args.out)
