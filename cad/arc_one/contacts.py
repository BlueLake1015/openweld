"""Sample actual rigid B-reps at three positions inside each surviving box interval."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import numpy as np
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common

from tools.travel_review import CENTER, REPORT, intervals, layout, simulator, write

from .conversion import shift
from .mount import ARC


def sample():
    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "source.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        source = cq.importers.importStep(str(path)).val().Solids()
    if len(source) != 1257:
        raise ValueError("unexpected source")
    low, high, _ = simulator("t30.ini")
    rows = []
    for a, b, ga, gb, *span in intervals(*layout()):
        lo = np.maximum(low, span[:3])
        hi = np.minimum(high, span[3:])
        if np.any(lo > hi):
            continue
        (axis,) = [j for j, c in enumerate("XYZ") if c in gb and c not in ga]
        s = source[int(a)].translate(shift(ga))
        for t in (0.1, 0.5, 0.9):
            vector = np.zeros(3)
            position = (1 - t) * lo[axis] + t * hi[axis]
            vector[axis] = position - CENTER[axis]
            offset = tuple(np.array(shift(gb)) + vector[[0, 2, 1]] * [1, 1, -1])
            moving = source[int(b)].translate(offset)
            op = BRepAlgoAPI_Common(s.wrapped, moving.wrapped)
            if not op.IsDone():
                raise ValueError((a, b, position))
            intersection = cq.Shape.cast(op.Shape())
            if not intersection.isValid():
                raise ValueError(("invalid result", a, b))
            volume = sum(abs(solid.Volume()) for solid in intersection.Solids())
            rows.append([a, b, "XYZ"[axis], round(float(position), 6), round(volume, 6)])
        if len(rows) % 90 == 0:
            print(len(rows), flush=True)
    write(
        REPORT / "sampled-contacts.csv",
        ["first", "second", "relative_axis", "pilot_mm", "overlap_mm3"],
        rows,
    )
    print(len(rows), sum(r[-1] > 0.0001 for r in rows))


if __name__ == "__main__":
    sample()
