"""Signal, drill and enclosure sensitivities for detached review fixtures."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
import re
from itertools import product
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from tools.product_audit import drills, exported
from tools.production import CELL, export, read
from tools.production import OUT as BASE

OUT = BASE.parent / "electronics"
VARIANT = CELL.parent / "variants/OW-LAT330"


def response():
    for series, c, skew in product((1000, 330), (20, 50, 100, 200, 500), (0, 50, 150)):
        tau = (33 + series) * c / 1000
        delay = -math.log(0.3) * tau
        worst = delay + skew
        yield [
            series,
            c,
            skew,
            round(delay, 3),
            round(worst, 3),
            round(200 - worst, 3),
            round(3300 / (series + 33), 4),
            "HOLD",
        ]


def assembly():
    if read(VARIANT / "pins.csv") != read(CELL / "OW-LAT/pins.csv"):
        raise ValueError("variant mapping")
    for folder in [*sorted(CELL.glob("OW-*")), VARIANT]:
        board = folder / (folder.name + ".kicad_pcb")
        if not board.exists():
            continue
        text = board.read_text()
        expected = drills(text)
        with ZipFile(folder / "review-plots.zip") as z:
            if z.testzip() or "REVIEW-ONLY.txt" not in z.namelist():
                raise ValueError("plots")
            for kind, hits in expected.items():
                actual = exported(z.read(f"{folder.name}-{kind}.drl").decode())
                if actual != hits:
                    raise ValueError("drill mismatch")
        if "Found 0 DRC violations" not in (folder / "drc.rpt").read_text():
            raise ValueError("DRC")
        for fp in re.split(r'(?m)^\t\(footprint "', text)[1:]:
            name = fp.split('"')[0].split(":")[-1]
            if not re.fullmatch("H[0-9]+", name):
                continue
            head, *pads = fp.split('\n\t\t(pad "')
            key = re.search(r'property "Reference" "([^"]+)"', head)[1]
            if int(name[1:]) != len(pads):
                raise ValueError("pin count")
            holes = [float(re.search(r"\(drill ([\d.]+)\)", p)[1]) for p in pads]
            sizes = [min(map(float, re.search(r"\(size ([\d.]+) ([\d.]+)\)", p).groups())) for p in pads]
            # Assumptions only. 0.635 square tail plus 0.025, and 0.08 hole loss.
            spare = min(holes) - 0.08 - math.sqrt(2) * 0.66
            ring = min((s - d) / 2 for s, d in zip(sizes, holes, strict=True))
            yield [
                folder.name,
                key,
                len(pads),
                min(holes),
                min(sizes),
                round(ring, 4),
                round(spare, 4),
                "HOLD",
            ]


def budget():
    for r in read(BASE / "thermal.csv"):
        for design in ("original", "separate IPC", "cooling loss"):
            extra = float(r["extra_load"])
            rails = np.array([48.48 if r["model"] == "legacy" else 36.48, 6.5, 95.2]) * (1 + extra)
            if design == "original":
                capacity = [120, 15, 150]
                loss = float(r["loss_W"])
                k = float(r["W_per_K"])
            else:
                capacity = [150, 20, 250]
                # Thermal boundary excludes IPC and its supply. Add assumed
                # fan demand inside, and a separate forced heat transfer path.
                rails[0] += 8
                loss = rails[:2].sum() / 9 + 0.5 * (rails[:2].sum() - 8) + 8 + 4 * 8
                k = float(r["W_per_K"]) + (8 if design == "separate IPC" else 0)
            margins = np.asarray(capacity) * float(r["derating"]) - rails
            ambient = float(r["ambient_C"])
            temp = ambient
            for _ in range(8):
                for seconds, fraction in [(1200, 1), (600, 0.4)]:
                    steady = ambient + loss * fraction / k
                    temp = steady + (temp - steady) * math.exp(-seconds * k / 12000)
                    if seconds == 1200:
                        peak = temp
            yield [
                r["model"],
                design,
                ambient,
                extra,
                r["derating"],
                r["W_per_K"],
                *np.round([*margins, loss, k, peak], 4),
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    export(
        out,
        "response",
        "series_ohm load_pF skew_ns threshold_ns total_ns spare_ns initial_mA release",
        response(),
    )
    export(out, "assembly", "board header pins drill_mm pad_mm ring_mm spare_mm release", assembly())
    export(
        out,
        "budget",
        "cpu design ambient_C extra derating passive_W_K rail24_W rail5_W ipc_W loss_W total_W_K peak_C release",
        budget(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
