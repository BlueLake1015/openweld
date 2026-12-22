"""B20 paired fixture and S07 removable hood studies. Dimensions in millimetres."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import tempfile
from pathlib import Path
from zipfile import ZipFile

import cadquery as cq
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

from tools.pilot_cabinet import HW, read, write

from .cell import bounds, box, head, pair_check
from .mount import ARC, ORIGIN, sensor_bores
from .station import BED, drill, fixture, save_step, world

OUT = Path(__file__).parent / "bench"


def export(parts, name):
    hits = pair_check(parts)
    if hits:
        raise ValueError(hits)
    assembly = cq.Assembly(name=name)
    for k, (s, c) in parts.items():
        assembly.add(s, name=k, color=cq.Color(c))
    path = OUT / (name + ".step")
    save_step(assembly, path)
    model = cq.importers.importStep(str(path)).val()
    if not model.isValid() or len(model.Solids()) != len(parts):
        raise ValueError(name)
    return len(parts)


def blank(shape, name):
    save_step(shape, OUT / (name + ".step"))
    cq.exporters.export(cq.Workplane(obj=shape).faces(">Z").wires(), str(OUT / (name + ".dxf")))


def plate():
    parts = {}
    holes = []
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.set_aspect("equal")
    ax.set_xlim(-4, 224)
    ax.set_ylim(-4, 94)
    ax.set_xticks([14, 94, 126, 206])
    ax.set_yticks([15, 75])
    ax.tick_params(length=0)
    ax.add_patch(Rectangle((0, 0), 220, 90, fc="#e6edf2", ec="#153448", lw=2))
    for k, x, col in [("OW-SIM", 10, "steelblue"), ("OW-LAT", 122, "teal")]:
        coords = [(x + i, j) for i in (4, 84) for j in (15, 75)]
        holes.extend(coords)
        parts[k] = (drill(box(x, 11, 15, 88, 68, 1.6), coords, 1.7, 15, 1.6), col)
        ax.add_patch(Rectangle((x, 11), 88, 68, fc=col, alpha=0.18))
        ax.text(x + 23, 46, k, ha="center", weight="bold", color="#14354d", size=10)
        ax.text(x + 23, 39, "Test source" if k == "OW-SIM" else "Recorder", ha="center", size=8)
        ax.text(x + 44, 83, "USB ↑", ha="center", color="#153448")
        for r in read(HW / "cell" / k / "parts.csv"):
            if not r["ref"].startswith("J"):
                continue
            u = x + float(r["x_mm"]) - 80
            v = 79 - (float(r["y_mm"]) - 40)
            length = int(r["footprint"][1:]) * 2.54
            parts[k + r["ref"]] = (box(u - 1.27, v + 1.27 - length, 16.6, 2.54, length, 8), "slategray")
            ax.add_patch(Rectangle((u - 1.27, v + 1.27 - length), 2.54, length, fc="#244058"))
            ax.add_patch(Circle((u, v), 0.75, fc="white"))
            if length < 50:
                ax.text(u + (6 if u < x + 44 else -6), v - 2, r["ref"], size=9, ha="center")
        for n, (a, b) in enumerate(coords):
            spacer = cq.Workplane("XY").circle(3).circle(1.7).extrude(10).val().translate((a, b, 5))
            parts[k + "-B21-" + str(n)] = (spacer, "gold")
            ax.add_patch(Circle((a, b), 1.7, fc="white", ec="#153448"))
    plate = drill(box(0, 0, 0, 220, 90, 5), holes, 1.7, 0, 5)
    parts["B20"] = (plate, "lightgray")
    blank(plate, "B20")
    write(
        OUT / "B20-holes.csv",
        ["id", "x_mm", "y_mm", "diameter_mm"],
        [[i + 1, x, y, 3.4] for i, (x, y) in enumerate(holes)],
    )
    fig.suptitle(
        "B20    /    Recorder test fixture",
        x=0.105,
        y=0.97,
        ha="left",
        weight="bold",
        size=20,
        color="#153448",
    )
    fig.text(
        0.105,
        0.88,
        "Top view    •    220 × 90 × 5 mm    •    8 × Ø3.4 through    •    Origin at lower left    •    Dimensions in mm",
    )
    fig.text(
        0.105,
        0.072,
        "B21 spacers    8 × Ø6 × 10 with Ø3.4 bore      /      B22 cables    J3–J7 pin for pin, white dots mark pin 1",
    )
    fig.text(
        0.105,
        0.03,
        "REVIEW ONLY    /    Verify insulating materials, fasteners, USB access, cable routing and connector orientation.",
        color="#9f410d",
    )
    ax.spines[:].set_visible(False)
    fig.savefig(OUT / "B20.pdf")
    plt.close(fig)
    return export(parts, "B20-assembly")


def hood(lead):
    # Three walls with a service opening above. Three integral bosses share the sensor holes.
    parts = head(lead)
    l = lead - 14
    r = l + 119
    front = box(l - 2, 70, -24, 123, 118, 2)
    for x in (l - 2, r):
        front = front.fuse(box(x, 70, -22, 2, 118, 41))
    for x, y in sensor_bores(lead):
        boss = cq.Solid.makeCylinder(4, 2, (x, y, -22))
        bore = cq.Solid.makeCylinder(2.75, 4, (x, y, -24))
        front = front.fuse(boss).cut(bore)
    parts["S07-hood"] = (front.clean(), "teal")
    return parts


def forbidden(parts, source):
    # Swept boxes for every translated head vs static F10 part. Uniform translations only.
    moving = {k: s for k, (s, _) in parts.items()}
    moving.update({str(i): source[i].translate(tuple(-v for v in ORIGIN)) for i in range(1238, 1255)})

    # X, lateral Y and vertical Z in the test coordinate system. Sign of Y follows fixture().
    def local(s, origin):
        a, b, c, d, e, f = bounds(s.translate(origin))
        return [a, -f, b, d, -c, e]

    fixed = {k: local(world(s), (-BED[0], -ORIGIN[1], -BED[2])) for k, (s, _) in fixture().items()}
    rows = []
    for name, obj in moving.items():
        m = local(obj, (0, 0, 0))
        for ref, b in fixed.items():
            low = [b[j] - m[j + 3] for j in range(3)]
            high = [b[j + 3] - m[j] for j in range(3)]
            rows.append([name, ref, *[round(x, 5) for x in low + high]])
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--combined", type=Path, help="new zip for the integrated 30 mm variant")
    destination = cli.parse_args().combined
    OUT.mkdir(exist_ok=True)
    report = {"review_only": True, "B20_solids": plate(), "lead": {}}
    with tempfile.TemporaryDirectory() as d, ZipFile(ARC) as z:
        path = Path(d) / "arc.step"
        path.write_bytes(z.read("ArcOne Full Assembly.STEP"))
        source = cq.importers.importStep(str(path)).val().Solids()
    if len(source) != 1257:
        raise ValueError("unexpected solid count")
    for lead in (30, 60):
        parts = hood(lead)
        name = f"S07-{lead}"
        count = export(parts, name)
        save_step(parts["S07-hood"][0], OUT / f"S07-hood-{lead}.step")
        model = parts["S07-hood"][0].translate(ORIGIN)
        from .cell import overlap

        hits = [
            i
            for i, s in enumerate(source)
            if overlap(bounds(s), bounds(model)) and model.intersect(s).Volume() > 1e-4
        ]
        rows = forbidden(parts, source)
        write(
            OUT / f"exclusions-{lead}.csv",
            ["moving", "fixed", "xmin", "ymin", "zmin", "xmax", "ymax", "zmax"],
            rows,
        )
        report["lead"][lead] = {"source_intersections": hits, "solids": count, "box_pairs": len(rows)}
    (OUT / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if destination:
        from .station import combined

        parts = hood(30)
        fx = cq.Compound.makeCompound([world(obj) for obj, _ in fixture().values()])
        print(
            "Combined solids", combined(source, fx, destination, parts["S07-hood"][0].translate(ORIGIN))
        )
