"""CAB3 supply sensitivities and detached wiring evidence. No power connections."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
import re
from itertools import combinations, product
from pathlib import Path

from hardware.arc_one.cell.allocation import BANKS, branches
from tools.terminal_review import CELL, read, schedule, write

OUT = CELL / "CAB3"


def footprints(path):
    # Only the repository's KiCad 10 serialization is supported.
    text = path.read_text()
    parts = {r["ref"]: r for r in read(path.parent / "parts.csv")}
    groups = re.split(r'(?m)^\t\(footprint "OW:', text)[1:]
    if len(groups) != text.count('(footprint "'):
        raise ValueError("unexpected footprint syntax")
    for group in groups:
        fp = group.split('"')[0]
        if fp == "Hole":
            continue
        ref = re.search(r'\(property "Reference" "([^"]+)"', group)[1]
        record = parts.pop(ref)
        x, y = map(float, re.search(r"\(at ([\d.-]+) ([\d.-]+)", group).groups())
        if (
            fp != record["footprint"]
            or abs(float(record["x_mm"]) - x) + abs(float(record["y_mm"]) - y) > 0.001
        ):
            raise ValueError(ref)
        pads = group.split('(pad "')[1:]
        pitch = radial = fit = ""
        sizes = set()
        centres = []
        if not pads:
            raise ValueError("missing pads")
        for p in pads:
            w, h = map(float, re.search(r"\(size ([\d.-]+) ([\d.-]+)", p).groups())
            sizes.add(f"{w}x{h}")
            if re.fullmatch("H[0-9]+", fp):
                centres.append(tuple(map(float, re.search(r"\(at ([\d.-]+) ([\d.-]+)", p).groups())))
                drill = float(re.search(r"\(drill ([\d.]+)", p)[1])
                # Scenario only. Hole undersize 0.05, registration shift 0.08, square post 0.66.
                radial = round((min(w, h) - drill - 0.05) / 2 - 0.08, 4)
                fit = round(drill - 0.05 - math.sqrt(2) * 0.66, 4)
                if radial <= 0 or fit <= 0:
                    raise ValueError("header sensitivity")
        if centres:
            pitch = min(math.dist(a, b) for a, b in combinations(centres, 2))
            if int(fp[1:]) != len(centres) or abs(pitch - 2.54) > 0.0001:
                raise ValueError("pitch mismatch")
            pitch = round(pitch, 3)
        yield [path.stem, ref, fp, len(pads), " ".join(sorted(sizes)), pitch, radial, fit, "HOLD"]
    if parts:
        raise ValueError(parts)


def harness():
    pins = {(r["ref"], r["pin"]): r["net"] for r in read(CELL / "OW-CAB3/pins.csv")}
    for b, i, device, rail, load, terminal in branches():
        for j, suffix in enumerate(("P", "R"), 1):
            port = f"J{b}{i}"
            for src, dst, net in [
                ((f"J{b}", str(j)), (port, str(j)), f"BUS{b}_{suffix}"),
                ((port, str(2 + j)), (port + "0", str(j)), terminal + "_" + suffix),
            ]:
                if not pins[src] == pins[dst] == net:
                    raise ValueError(net)
                yield [rail, device, terminal, load, ".".join(src), ".".join(dst), net, "HOLD"]


def faults():
    # Virtual load monitors. A monitor stuck high can conceal an open circuit.
    for b, (_, rail, loads) in enumerate(BANKS, 1):
        for i, load in enumerate(loads, 1):
            for source, branch, stuck in product((False, True), repeat=3):
                actual = [source and (branch or k != load) for k in loads]
                observed = [v or (stuck and k == load) for k, v in zip(loads, actual, strict=True)]
                status = (
                    "missed"
                    if all(observed) and not all(actual)
                    else "alarm"
                    if not all(observed)
                    else "normal"
                )
                yield [rail, f"XP{b}{i}", load, int(source), int(branch), int(stuck), status]


def generate(out=OUT):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "branches.csv",
        ["rail", "supply", "boundary", "load", "from", "to", "net", "status"],
        list(harness()),
    )
    write(
        out / "faults.csv",
        ["rail", "boundary", "load", "source_ok", "branch_ok", "stuck_high", "model"],
        list(faults()),
    )
    write(
        out / "pads.csv",
        [
            "board",
            "ref",
            "footprint",
            "pads",
            "sizes_mm",
            "header_pitch_mm",
            "ring_scenario_mm",
            "fit_scenario_mm",
            "status",
        ],
        [r for p in sorted(CELL.glob("OW-*/*.kicad_pcb")) for r in footprints(p)],
    )
    # Detached pair trace. A wire swap retains continuity, but changes the endpoint identity.
    matrix = []
    for group in sorted({r[3] for r in schedule()}):
        wires = [r for r in schedule() if r[3] == group]
        for j, k in combinations(range(len(wires)), 2):
            swapped = [r[5] for r in wires]
            swapped[j], swapped[k] = swapped[k], swapped[j]
            diff = [r[0] for r, v in zip(wires, swapped, strict=True) if r[5] != v]
            matrix.append([group, wires[j][2], wires[k][2], " ".join(diff)])
    write(out / "swaps.csv", ["bundle", "a", "b", "changed_signals"], matrix)
    # Lumped thermal resistance is a variable, not an enclosure specification.
    draws = read(CELL / "power.csv")
    budget = []
    for _, rail, _ in BANKS:
        items = [r for r in draws if r["rail"] == rail]
        power = sum(int(r["qty"]) * float(r["volts"]) * float(r["amps_each"] or 0) for r in items)
        budget.append(
            [rail, round(power, 3), " | ".join(r["load"] for r in items if not r["amps_each"]), "HOLD"]
        )
    write(out / "loads.csv", ["rail", "known_load_W", "unresolved", "status"], budget)
    thermal = []
    for eta, inside, resistance in product((0.8, 0.9), (0.25, 0.75), (0.1, 0.3, 0.5)):
        w = sum(r[1] for r in budget)
        loss = w * (1 / eta - 1 + inside)
        thermal.append([eta, inside, resistance, round(loss, 3), round(loss * resistance, 3)])
    write(
        out / "thermal.csv",
        ["efficiency", "fraction_inside", "K_per_W", "model_loss_W", "rise_K"],
        thermal,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
