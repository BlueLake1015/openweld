"""Reconstruct local review assemblies from revision-checked manufacturer files."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Surface

from tools.pilot_cabinet import ROOT, write

from .cell import overlap
from .conversion import conversion, sensor_bores
from .extension import blank, panelboard
from .station import save_step

OUT = Path(__file__).parent / "vendor"
CACHE = ROOT / "build/vendor"
FILES = {
    "scanner": (
        "https://www.micro-epsilon.com/fileadmin/download/cad/scanCONTROL-LLT-30xx--STEP.zip",
        "6f2f981d0140392dbc9c4fbfeec1312fefff0e69dcd05712151b802eaee91760",
        {"LLT30xx MB25.STEP": "28b14e9006a5a0292402ec1b696722e70a8f488f16d6ee7e5f6f61afbb6d6aa6"},
    ),
    "drive": (
        "https://www.leadshine.com/upfiles/downloads/ac375dbb388f803e4552e5cd526aa8f8_1650880147162.zip",
        "d116e7f4911d44c2efd9ba9949d3617d2ef3a8adc0e9a32adf8429ca21f0786a",
        {"EM542S_V3.0_3D.STEP": "9cd37b17f959fa887413c049188565f8a778042fb50018cc7047968986fefa8f"},
    ),
    "housing": (
        "https://www.micro-epsilon.com/fileadmin/download/cad/scanCONTROL-LLT-Housing-30xx--STEP.zip",
        "eb1d525457262c857ba0f2467f4393f3d8ba7ba3da8d64e49c84ba30a7a17d1d",
        {
            "ProtectingHousing_Air_only.stp": "7408b128f630f80c39accc7588a90cd66fb91ae39e2275a505919893c2d14312",
            "Protecting_and_CoolingHousing_Water_and_Air.stp": "b9680c27acd751359c689faea5244a18ff3de457fe45d4848b650967a793f91f",
        },
    ),
}


def obtain(cache, fetch):
    cache.mkdir(exist_ok=True, parents=True)
    for name, (url, expected, members) in FILES.items():
        path = cache / (name + ".zip")
        if not path.exists() and fetch:
            data = subprocess.run(
                [
                    "curl",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--location",
                    "--proto",
                    "=https",
                    "--retry",
                    "2",
                    "--max-time",
                    "60",
                    "--max-filesize",
                    "20000000",
                    url,
                ],
                stdout=subprocess.PIPE,
                check=True,
                timeout=210,
            ).stdout
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("archive revision changed: " + name)
            with path.open("xb") as f:
                f.write(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("unverified archive: " + name)
        with ZipFile(path) as archive, TemporaryDirectory() as d:
            for part, digest in members.items():
                data = archive.read(part)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("unexpected STEP revision")
                local = Path(d) / part
                local.write_bytes(data)
                shape = cq.importers.importStep(str(local)).val()
                if not shape.isValid():
                    raise ValueError(part)
                yield part, shape


def limits(s):
    b = s.BoundingBox()
    return [round(float(x), 5) for x in (b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax)]


def holes(shape, radii):
    centres = set()
    for f in shape.Faces():
        if f.geomType() != "CYLINDER":
            continue
        cyl = BRepAdaptor_Surface(f.wrapped).Cylinder()
        if abs(cyl.Axis().Direction().Z()) > 0.9999 and round(cyl.Radius(), 4) in radii:
            centres.add(tuple(round(v, 5) for v in cyl.Location().Coord()[:2]))
    return sorted(centres)


def verify_assembly(parts, name, folder):
    asm = cq.Assembly(name=name)
    for ref, (part, color) in parts.items():
        asm.add(part, name=ref, color=cq.Color(color))
    path = folder / (name + ".step")
    save_step(asm, path)
    check = cq.importers.importStep(str(path)).val()
    count = len(check.Solids())
    if not check.isValid() or count != sum(len(s.Solids()) for s, _ in parts.values()):
        raise ValueError("STEP round trip")
    return count


def scanner(shape, folder, *, parts=None):
    solids = shape.Solids()
    if len(solids) != 23:
        raise ValueError("unexpected scanner topology")
    # The pinned MB25 export contains nine physical solids, then thin field markers and text.
    delta = (103.5, 96, 0)
    body = cq.Compound.makeCompound([s.translate(delta) for s in solids[:9]])
    field = cq.Compound.makeCompound([s.translate(delta) for s in solids[9:14]])
    bores = holes(solids[8].translate(delta), {2.1, 2.5})
    if bores != sorted(sensor_bores(60)):
        raise ValueError("T32 bore centre mismatch")
    head = conversion()
    envelope = head.pop("S1-clearance")[0]
    matches = []
    for tag, obj in (("body", body), ("field", field)):
        for ref, (part, _) in head.items():
            if overlap(limits(obj), limits(part)):
                vol = sum(abs(s.Volume()) for s in obj.intersect(part).Solids())
                if vol > 1e-6:
                    matches.append([tag, ref, round(vol, 6)])
    # Keep only physical geometry in the local assembly. A transparent pane intersects the view by design.
    head["S1-MB25"] = (body, "orange")
    if parts is not None:
        parts.update(head)
    return {
        "translation_mm": delta,
        "physical_solids": len(body.Solids()),
        "bores_mm": bores,
        "body_bounds_mm": limits(body),
        "former_bounds_mm": limits(envelope),
        "field_bounds_mm": limits(field),
        "positive_intersections": matches,
        "roundtrip": verify_assembly(head, "V70-head", folder),
    }


def drives(shape, folder, out, *, parts=None):
    pattern = holes(shape.Solids()[0], {1.75})
    if pattern != [(x, y) for x in (-56.0, 56.0) for y in (25.3, 47.8)]:
        raise ValueError("drive side pattern")
    # Gauge centre on the midpoint of the four side fixing axes. Side mounting, +Z out of backplate.
    local = [(round(45 + 36.55 - y, 4), 80 + x, 3.5) for x, y in pattern]
    gauge = blank((90, 160, 4, local))
    save_step(gauge, out / "D70.step")
    cq.exporters.export(cq.Workplane(obj=gauge).faces(">Z").wires(), str(out / "D70.dxf"))
    slots = panelboard()
    rows = []
    study = {}
    for axis in ("X", "Y1", "Y2", "Z"):
        name = "D-" + axis
        lo, hi = np.array(limits(slots.pop(name)[0])).reshape(2, 3)
        cx, cy, _ = (lo + hi) / 2
        offset = (float(cx + 36.55), float(cy), float(lo[2] + 7.5))
        d = shape.rotate((0, 0, 0), (0, 0, 1), 90).translate(offset)
        pad = gauge.translate((float(cx - 45), float(cy - 80), float(lo[2])))
        b = np.array(limits(d)).reshape(2, 3)
        margins = np.concatenate((b[0] - lo, hi - b[1]))
        if min(margins) < -1e-5:
            raise ValueError("drive outside reservation")
        slots[name] = (d, "steelblue")
        slots["D70-" + axis] = (pad, "orange")
        for i, (x, y, diameter) in enumerate(local, 1):
            rows.append([axis, i, x, y, diameter, round(cx + x - 45, 4), round(cy + y - 80, 4)])
        study[axis] = {
            "translation_mm": offset,
            "bounds_mm": limits(d),
            "bay_margins_mm": margins.round(4).tolist(),
        }
    if parts is not None:
        parts.update(slots)
    write(
        out / "D70.csv",
        ["axis", "feature", "local_x", "local_y", "gauge_diameter", "cabinet_x", "cabinet_y"],
        rows,
    )
    return {
        "source_bounds_mm": limits(shape),
        "rotation_about_z_deg": 90,
        "placements": study,
        "roundtrip": verify_assembly(slots, "V70-cabinet", folder),
    }


def generate(cache, fetch, out):
    out.mkdir(exist_ok=True, parents=True)
    report = {"machine_release": False, "fabrication_release": False, "inputs": {}}
    for name, s in obtain(cache, fetch):
        report["inputs"][name] = {
            "bounds_mm": limits(s),
            "solids": len(s.Solids()),
            "faces": len(s.Faces()),
        }
        if name.startswith("LLT"):
            report["scanner"] = scanner(s, cache)
        elif name.startswith("EM"):
            report["drive"] = drives(s, cache, out)
    (out / "fit.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(report["scanner"], report["drive"]["roundtrip"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--cache", type=Path, default=CACHE)
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    generate(a.cache, a.fetch, a.out)
