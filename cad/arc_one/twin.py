"""Generate self-contained gantry review meshes and embed the E24 traces."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import tempfile
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import numpy as np

from tools.digital_trial import OUT
from tools.pilot_cabinet import ROOT, read
from tools.travel_review import layout

from .conversion import TIP, conversion, shift
from .extension import stops
from .mount import ARC


def export_meshes():
    meshes = []

    def add(s, tag, group, color):
        vv, ff = s.tessellate(0.2, 0.35)
        # Shared vertices. Face normals computed by viewer.
        vertices = {}
        indices = [
            vertices.setdefault(tuple(round(d, 3) for d in v.toTuple()), len(vertices)) for v in vv
        ]
        meshes.append([tag, group, color, list(vertices), [[indices[i] for i in f] for f in ff]])

    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "assembly.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        src = cq.importers.importStep(str(path)).val().Solids()
    if len(src) != 1257:
        raise ValueError("unexpected source")
    colors = {"fixed": "#8ba4b4", "Y": "#286487", "XY": "#008e98", "XYZ": "#267589"}
    for n, g, b in zip(*layout(), strict=True):
        if not n.isdigit() or (int(n) >= 1101 and int(n) not in (1122, 1123, 1124, 1225)):
            continue
        if np.linalg.norm(b[1] - b[0]) < 50:
            continue
        pos = tuple(np.array(shift(g)) - TIP)
        add(src[int(n)].translate(pos), "gantry", str(g), colors[g])
    for s, col in stops().values():
        add(s.translate(tuple(-v for v in TIP)), "fixture", "fixed", col)
    for k, (s, col) in conversion().items():
        add(s, "sensor" if k.startswith("S") else "head", "XYZ", col)
    return meshes


def generate(folder, cache):
    if not cache.is_file():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(export_meshes(), separators=(",", ":")))
    data = json.loads((folder / "path.json").read_text())
    data["trace"] = [
        [
            float(r["tick_ms"]) / 1000,
            float(r["x"]),
            (float(r["y1"]) + float(r["y2"])) / 2,
            float(r["z"]),
            int(r["ack"]),
            int(r["phase"]),
            float(r["speed"]),
        ]
        for r in read(folder / "trace.csv")
    ]
    data["runs"] = json.loads((folder / "controller.json").read_text())
    data.pop("observations")
    html = Path(__file__).with_suffix(".html").read_text()
    (folder / "twin.html").write_text(
        html.replace("__GEOMETRY__", cache.read_text()).replace(
            "__TRIAL__", json.dumps(data, separators=(",", ":"), allow_nan=False)
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--cache", type=Path, default=ROOT / "build/gantry-mesh.json")
    args = p.parse_args()
    generate(args.out, args.cache)
