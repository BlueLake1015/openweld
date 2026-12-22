"""Cross-check M92 travel, local drill exports, electrical schedules and firmware models."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import re
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from tools.buildup import carrier
from tools.edge_trial import build, trial
from tools.pilot_cabinet import ROOT, read, write
from tools.terminal_review import CELL, schedule
from tools.travel_review import BOUNDS, CAD, CENTER, intervals, layout, simulator

OUT = ROOT / "docs/results/product"


def travel():
    names, groups, boxes = layout()
    n = sum(name.isdecimal() for name in names)
    if n != 1233 or not all(k.isdecimal() for k in names[:n]):
        raise ValueError("donor list")
    names = names[:n]
    groups = list(groups[:n])
    boxes = list(boxes[:n])
    flex = carrier()
    for r in read(CAD.parent / "service/travel.csv"):
        flex[r["part"]] = {"bounds_mm": [float(r[k]) for k in BOUNDS]}
    for r in read(OUT / "assembly.csv"):
        if r["group"] in ("carrier", "service"):
            if r["ref"] not in flex:
                raise ValueError("unmodeled loop")
            continue
        b = np.array([float(r[k]) for k in BOUNDS]).reshape(2, 3)[:, [0, 2, 1]] * [1, -1, 1]
        boxes.append([b.min(0), b.max(0)])
        names.append(r["ref"])
        groups.append("XYZ" if r["group"] == "head" else "fixed")
    low, high, _ = simulator("t30.ini")
    for a, b, *_other, lo_x, lo_y, lo_z, hi_x, hi_y, hi_z in intervals(
        names, np.array(groups), np.array(boxes)
    ):
        if (low <= [hi_x, hi_y, hi_z]).all() and (high >= [lo_x, lo_y, lo_z]).all():
            yield ["donor" if a.isdecimal() and b.isdecimal() else "added", a, b, "candidate"]
    mask = np.array([[c in g for c in "XYZ"] for g in groups])
    swept = np.array(boxes) + mask[:, None, :] * (np.array([low, high]) - CENTER)
    for name, row in flex.items():
        b = np.array(row["bounds_mm"]).reshape(2, 3)
        hits = np.flatnonzero(((swept[:, 0] < b[1] - 0.0001) & (swept[:, 1] > b[0] + 0.0001)).all(1))
        if not len(hits):
            yield ["flex", name, "", "clear against rigid bounds"]
        for i in hits:
            yield ["flex", name, names[i], "candidate"]
        names.append(name)
        swept = np.concatenate([swept, [b]])


def coord(text):
    xy = re.search(r"\(at ([\d.\-]+) ([\d.\-]+)\)", text)
    if not xy:
        raise ValueError("unsupported placement")
    return tuple(map(float, xy.groups()))


def drills(text):
    """KiCad 10, unrotated pads and through vias only. Match metric Excellon -Y."""
    expected = {"PTH": Counter(), "NPTH": Counter()}

    def point(group, x, y, part):
        diameter = float(re.search(r"\(drill ([\d.]+)\)", part)[1])
        expected[group][round(x, 5), round(-y, 5), diameter] += 1

    for via in text.split("\n\t(via\n")[1:]:
        point("PTH", *coord(via), via)
    for fp in re.split(r'(?m)^\t\(footprint "', text)[1:]:
        header, *pads = fp.split('\n\t\t(pad "')
        x, y = coord(header)
        for pad in pads:
            kind = pad.split('"', 1)[1].split()[0]
            if kind == "smd":
                continue
            if kind not in ("thru_hole", "np_thru_hole"):
                raise ValueError(kind)
            u, v = coord(pad)
            point("PTH" if kind == "thru_hole" else "NPTH", x + u, y + v, pad)
    return expected


def exported(text):
    if "METRIC" not in text or "G90" not in text:
        raise ValueError("unsupported drill units")
    tools = {}
    hits = Counter()
    for line in text.splitlines():
        if line.startswith("T"):
            if "C" in line:
                key, dia = line.split("C")
                tools[key] = float(dia)
            else:
                diameter = tools[line]
        if line.startswith("X"):
            x, y = line[1:].split("Y")
            hits[float(x), float(y), diameter] += 1
    return hits


def boards():
    for path in sorted(CELL.glob("OW-*/*.kicad_pcb")):
        text = path.read_text()
        expected = drills(text)
        tracks = re.findall(r"\n\t\(segment\n[^)]*\)[^)]*\)\s*\(width ([\d.]+)\)", text)
        if not tracks or len(tracks) != text.count("\n\t(segment\n"):
            raise ValueError("trace parsing")
        with ZipFile(path.parent / "review-plots.zip") as archive:
            if archive.testzip() or "REVIEW-ONLY.txt" not in archive.namelist():
                raise ValueError(path.stem)
            for ext in (".gtl", ".gbl", ".g1", ".g2", ".gts", ".gbs", ".gm1", ".gto", ".gtp", ".gbrjob"):
                if sum(f.endswith(ext) for f in archive.namelist()) != 1:
                    raise ValueError(ext)
            for kind, holes in expected.items():
                actual = exported(archive.read(f"{path.stem}-{kind}.drl").decode())
                if actual != holes:
                    raise ValueError((path, kind, holes - actual, actual - holes))
        parts = read(path.parent / "parts.csv")
        yield [
            path.stem,
            len(parts),
            sum("DNP" in r["value"] for r in parts),
            len(tracks),
            min(map(float, tracks)),
            expected["PTH"].total(),
            expected["NPTH"].total(),
            "HOLD",
        ]


def channels():
    pins = {r["ref"] + "." + r["pin"]: r["net"] for r in read(CELL / "OW-LAT/pins.csv")}
    signals = [
        "XA",
        "XB",
        "Y1A",
        "Y1B",
        "Y2A",
        "Y2B",
        "ZA",
        "ZB",
        "STROBE",
        "WINDOW",
        "VALID",
        *[f"GRAY{i}" for i in range(5)],
    ]
    rows = {int(r["pico_gpio"]): r for r in read(CELL / "OW-LAT/harness.csv") if r["pico_gpio"]}
    for gpio, signal in enumerate(signals, 2):
        r = rows[gpio]
        gp = f"GP{gpio}"
        (pin,) = [k for k, v in pins.items() if k.startswith(("J1.", "J2.")) and v == gp]
        ref = f"R{gpio - 1}"
        if (
            pins[r["carrier"]] != signal
            or r["logic_signal"] != signal
            or {pins[ref + ".1"], pins[ref + ".2"]} != {gp, signal}
        ):
            raise ValueError(signal)
        yield [gpio - 2, signal, r["carrier"], ref, pin, gp, r["hold"], "HOLD"]


def supervision():
    # Compare one synthetic monitor with two independent reads, then inject common cause.
    for r in read(CELL / "CAB3/faults.csv"):
        actual = bool(int(r["source_ok"]) and int(r["branch_ok"]))
        a = actual or bool(int(r["stuck_high"]))
        for fault in ("healthy", "high", "low", "mirrored"):
            b = {"healthy": actual, "high": True, "low": False, "mirrored": a}[fault]
            status = (
                "disagreement"
                if a != b
                else "missed"
                if a and not actual
                else "normal"
                if a
                else "absent"
            )
            yield [r["boundary"], r["load"], int(actual), int(a), fault, int(b), status]


def power():
    for r in read(CELL / "CAB3/loads.csv"):
        for extra, derate in product((0, 0.1, 0.25, 0.5), (1, 0.8, 0.6)):
            capacity = {"24V": 120, "5V": 15, "24V_IPC": 150}[r["rail"]] * derate
            total = float(r["known_load_W"]) * (1 + extra)
            yield [
                r["rail"],
                extra,
                derate,
                round(total, 4),
                round(capacity - total, 4),
                r["unresolved"],
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    for name, columns, rows in [
        ("travel", "group first second result", travel()),
        (
            "boards",
            "board placements dnp segments min_trace_mm plated_hits nonplated_hits status",
            boards(),
        ),
        ("channels", "bit function connector resistor header input hold status", channels()),
        ("diagnostics", "boundary load energized read_A B_mode read_B result", supervision()),
        ("supply", "rail added_fraction derate scenario_W margin_W unresolved status", power()),
        ("signals", "wire controller terminal bundle pair function endpoint status", schedule()),
    ]:
        write(out / (name + ".csv"), columns.split(), list(rows))
    with TemporaryDirectory() as d:
        exe = Path(d) / "edge"
        build(exe)
        (out / "async.csv").write_text(trial(exe, "asynchronous"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
