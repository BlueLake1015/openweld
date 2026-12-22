"""Generate a standalone WebGL replay of the instrumented LinuxCNC simulation."""

# SPDX-License-Identifier: Apache-2.0
import json
from pathlib import Path

from tools.travel_review import REPORT, read

from .conversion import TIP, conversion
from .station import fixture, world


def viewer():
    parts = conversion()
    count = len(parts)
    parts.update(
        {k: (world(s).translate(tuple(-x for x in TIP)), col) for k, (s, col) in fixture().items()}
    )
    meshes = []
    for i, (name, (obj, col)) in enumerate(parts.items()):
        vertices, triangles = obj.tessellate(0.12, 0.22)
        meshes.append(
            [name, col, i < count, [[round(n, 3) for n in v.toTuple()] for v in vertices], triangles]
        )
    samples = read(REPORT / "positions.csv")
    positions = [
        [float(row[k]) for k in ("elapsed_s", "x", "y1", "z")] + [int(row["index"])] for row in samples
    ]
    buffered = read(REPORT / "buffered.csv")
    start = float(buffered[0]["elapsed_s"])
    continuous = [
        [
            round(float(r["elapsed_s"]) - start, 6),
            float(r["x"]),
            float(r["y1"]),
            float(r["z"]),
            round(float(r["x"])) - 147,
        ]
        for r in buffered
    ]
    data = json.dumps(
        {"meshes": meshes, "discrete": positions, "continuous": continuous},
        separators=(",", ":"),
        allow_nan=False,
    )
    return Path(__file__).with_name("travel_view.html").read_text().replace("__DATA__", data)


if __name__ == "__main__":
    (REPORT / "viewer.html").write_text(viewer())
