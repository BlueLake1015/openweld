"""Rotary envelope study in the local T30 coordinate frame. No retention design."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from itertools import combinations
from pathlib import Path

import cadquery as cq
import numpy as np

from tools.frame_trial import OUT, export, read

from .conversion import conversion
from .station import save_step

PIVOT = (0, 385, 0)


def ring(outer, inner, axes):
    def disc(r):
        return cq.Solid.makeCylinder(r, 16, (0, 377, 0), (0, 1, 0))

    shell = disc(outer).cut(disc(inner))
    for axis in axes:
        origin = np.array(PIVOT) - np.eye(3)[axis] * 100
        shell = shell.cut(cq.Solid.makeCylinder(3.15, 200, tuple(origin), tuple(np.eye(3)[axis])))
    if not shell.isValid() or len(shell.Solids()) != 1:
        raise ValueError("invalid ring")
    return shell


def carrier(outer):
    """Replace shelf blank with a plate and two integral webs on the outer ring."""
    from .conversion import SHELF, box, drill

    plate = drill(box(-68, 350, -90, 136, 92, 12), SHELF, 3.3, -90, 12)
    plate = plate.cut(cq.Solid.makeCylinder(85, 96, (0, 348, 0), (0, 1, 0)))
    for x in (-37, 25):
        plate = plate.fuse(box(x, 377, -89, 12, 16, 16))
    result = plate.fuse(outer).clean()
    if not result.isValid() or len(result.Solids()) != 1:
        raise ValueError("unjoined support")
    return result


def assembly(roll, pitch, *, relieved=False):
    if not np.isfinite([roll, pitch]).all() or max(abs(roll), abs(pitch)) > 5:
        raise ValueError("tilt")

    def turn(obj, both=False):
        if both:
            obj = obj.rotate(PIVOT, (0, 385, -1), pitch)
        return obj.rotate(PIVOT, (1, 385, 0), roll)

    parts = {
        "outer": ring(83, 77, [0]),
        "roll": turn(ring(73, 67, [0, 2])),
        "pitch": turn(ring(63, 59, [2]), True),
    }
    for axis, r0, length in [(0, 68, 14), (2, 59.5, 12.5)]:
        for sign in (-1, 1):
            direction = np.eye(3)[axis] * sign
            pin = cq.Solid.makeCylinder(
                3, length, tuple(np.array(PIVOT) + r0 * direction), tuple(direction)
            )
            parts[f"pin{axis}_{sign}"] = turn(pin) if axis == 2 else pin
    for name, (s, _) in conversion().items():
        if name.startswith(("T1-", "CB1-")):
            parts[name] = turn(s, True)
        if name.startswith(("T30-", "T31-")):
            parts[name] = s
    if relieved:
        del parts["T31-flange-blank"]
        parts["R31-carrier"] = carrier(parts.pop("outer"))
    return parts


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    station = read(OUT.parent / "adaptive/rotary.csv")
    worst = max(station, key=lambda r: sum(float(r[k]) ** 2 for k in ("dx_mm", "dy_mm", "dz_mm")))
    rows = []
    for name, roll, pitch in [
        ("neutral", 0, 0),
        ("tilted", float(worst["roll_deg"]), float(worst["pitch_deg"])),
        ("revised", 0, 0),
        ("revised-tilted", float(worst["roll_deg"]), float(worst["pitch_deg"])),
    ]:
        model = assembly(roll, pitch, relieved=name.startswith("revised"))
        group = cq.Assembly(name="concept")
        for key, obj in model.items():
            color = (
                "orange"
                if key.startswith("pin")
                else "steelblue"
                if key in ("pitch", "roll", "outer")
                else "lightgray"
            )
            group.add(obj, name=key, color=cq.Color(color))
        path = out / f"{name}.step"
        save_step(group, path)
        check = cq.importers.importStep(str(path)).val()
        if not check.isValid() or len(check.Solids()) != len(model):
            raise ValueError("STEP round trip")
        for a, b in combinations(model, 2):
            left, right = model[a], model[b]
            common = left.intersect(right)
            if not common.isValid():
                raise ValueError("boolean")
            volume = sum(abs(s.Volume()) for s in common.Solids())
            rows.append(
                [name, roll, pitch, a, b, round(left.distance(right), 6), round(volume, 6), "HOLD"]
            )
    from tools.m92_motion import HIGH, LOW

    axes = []
    geometry = read(OUT.parent / "paired/orientation.csv")
    for r, g in zip(station, geometry, strict=True):
        if r["station"] != g["station"]:
            raise ValueError("axis pairing")
        tilt = np.array([float(r[k]) for k in ("dx_mm", "dy_mm", "dz_mm")]) * 385 / 300
        xyz = np.array([float(g[k]) for k in ("x", "y", "z")]) + tilt
        axes.append([r["station"], *np.round(xyz, 6), int(np.all((LOW <= xyz) & (xyz <= HIGH))), "HOLD"])
    export(out, "travel", "station required_x required_y required_z in_range release", axes)
    export(
        out, "rotary_pairs", "pose roll_deg pitch_deg first second distance_mm overlap_mm3 release", rows
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path(__file__).parent / "gimbal")
    generate(p.parse_args().out)
