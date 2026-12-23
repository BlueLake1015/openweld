"""Simulated commissioning fault challenges. No machine transport or release authority."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import configparser
import json
from itertools import combinations, permutations, product
from pathlib import Path

from openweld.tracking.moving import read_pass
from tools.bias_trial import bias
from tools.buildup import STUDIES, screen
from tools.coupled import coupled
from tools.digital_trial import plan
from tools.drive_study import AXES, resolve
from tools.harness_review import CELL, audit, networks
from tools.pilot_cabinet import ROOT, read, write
from tools.stop_review import review
from tools.trace_trial import OUT, SOURCE


def continuity():
    nets = networks()
    baseline = [
        {"group": g, "terminal": pin, "observed_cluster": net, "record": "synthetic"}
        for g, items in nets.items()
        for pin, net in items.items()
    ]
    if audit(baseline)["findings"]:
        raise ValueError("baseline continuity")
    # B22 has 21 separate pairs. Include both returns and all active signals.
    by_name = {r["terminal"]: r for r in baseline if r["group"] == "B22"}
    ends = sorted(p for p in by_name if p.startswith("LAT "))
    for fault in ("open", "short", "swap"):
        cases = ((p, None) for p in ends) if fault == "open" else combinations(ends, 2)
        for a, b in cases:
            first = by_name[a]["observed_cluster"]
            other = by_name[b]["observed_cluster"] if b else ""
            rows = []
            for row in baseline:
                value = row["observed_cluster"]
                if row["group"] == "B22":
                    if fault == "short" and value == first:
                        value = other
                    elif fault == "open" and row["terminal"] == a:
                        value = "isolated"
                    elif fault == "swap" and row["terminal"] in (a, b):
                        value = other if row["terminal"] == a else first
                rows.append({**row, "observed_cluster": value})
            issues = audit(rows)["findings"]
            if not issues:
                raise ValueError("unobserved wiring fault")
            yield [
                fault,
                a,
                b or "",
                sum(r[3] == "open" for r in issues),
                sum(r[3] == "unexpected join" for r in issues),
            ]


def mechanics():
    model = read(OUT.parent / "product/assembly.csv")
    reported = json.loads((OUT.parent / "product/assembly.json").read_text())
    if reported["retained"] + sum(int(r["solids"]) for r in model) != reported["roundtrip"]:
        raise ValueError("assembly mismatch")
    ref = read_pass(SOURCE / "scan.jsonl.gz")
    follow = read_pass(SOURCE / "follow.jsonl.gz", ref)
    for mode, capture in [("offline", ref), ("online", follow)]:
        for rises in [(0, 0.5, 0.5), (0, 1, 2)]:
            planned = plan(capture.finish()["segments"], rises=rises)
            for name, heights in STUDIES.items():
                findings, _ = screen(planned["route"], heights)
                w = findings["minimum"]
                yield [
                    mode,
                    rises[2],
                    name,
                    findings["legs"],
                    w["leg"],
                    w["part"],
                    w["gap_mm"],
                    findings["status"],
                ]


def leads():
    for values in product((4, 8), repeat=4):
        rows = [
            {"axis": a, "plus_10_rev_mm": v * 10, "minus_10_rev_mm": -v * 10, "return_mm": 0}
            for a, v in zip(AXES, values, strict=True)
        ]
        try:
            resolve(rows)
        except ValueError as exc:
            if values[1] == values[2]:
                raise
            yield [*values, str(exc)]
        else:
            if values[1] != values[2]:
                raise ValueError("missed lead mismatch")
            yield [*values, "consistent synthetic readings"]


def switches():
    ini = configparser.ConfigParser()
    ini.read(ROOT / "motion/bench/t30.ini")
    order = [ini.getint(f"JOINT_{i}", "HOME_SEQUENCE") for i in range(4)]
    if order != [1, -2, -2, 0]:
        raise ValueError("unexpected model order")
    stages = [{i for i, n in enumerate(order) if abs(n) == k} for k in range(3)]

    def observe(mapping, inversion, active):
        return {i for i, j in enumerate(mapping) if (j in active) ^ bool(inversion & (1 << i))}

    for mapping in permutations(range(4)):
        for mask in range(16):
            common = all(observe(mapping, mask, g) == g for g in [set(), *stages])
            independent = all(observe(mapping, mask, {i}) == {i} for i in range(4))
            yield [" ".join(AXES[i] for i in mapping), mask, int(common), int(independent)]


def stops():
    base = read(CELL / "example-stop.csv")
    limits = json.loads((CELL / "example-synthetic-only.json").read_text())
    for i, field, value in [
        (None, "baseline", None),
        (1, "demand", "0"),
        (1, "time_ms", "11"),
        (2, "z_held", "0"),
        (2, "x_mm", "100.3"),
        (3, "moving", "1"),
        (4, "z_held", "0"),
        (5, "energized", "1"),
        (6, "laser", "1"),
        (6, "reset", "1"),
        (7, "start", "1"),
        (8, "x_mm", "100.16"),
        (8, "truncate", None),
    ]:
        rows = [r.copy() for r in base]
        if field == "truncate":
            rows.pop()
        elif i is not None:
            rows[i][field] = value
        try:
            review(rows, limits)
        except ValueError:
            alone = "rejected"
        else:
            alone = "consistent"
        try:
            report = review(rows, limits, witness_ms=7.5)
        except ValueError as exc:
            if i is None:
                raise
            yield [i, field, value, alone, str(exc)]
        else:
            if i is not None or report["release_authorized"]:
                raise ValueError("missed synthetic fault " + field)
            yield ["", field, "", alone, "fixture only"]


def repeated():
    # Keep one offline scan. Reinitialize simulated controllers for every pass.
    ref = read_pass(SOURCE / "scan.jsonl.gz")
    for index in range(24):

        def ramp(row, shift=index * 5):
            bias(row, shift, 0)

        result, _ = coupled(
            seed=1200 + index, reference=ref, big=bool(index % 2), period_ms=4, observation_model=ramp
        )
        yield [
            index,
            index * 5,
            result["frames"],
            result["elapsed_ms"],
            result["fault"],
            *result["peak_station_mm"],
            result["peak_follow_mm"],
        ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    for name, columns, trial in [
        ("clearance", "mode final_rise_mm buildup legs worst_leg part gap_mm result", mechanics),
        ("leads", "X Y1 Y2 Z result", leads),
        ("switches", "assignment inversion_mask grouped_match individual_match", switches),
        ("stops", "row field replacement trace_alone with_reference", stops),
        ("continuity", "fault first second open_pairs unexpected_pairs", continuity),
        (
            "repeated",
            "pass injected_y_um bursts simulated_ms faults peak_y_mm peak_z_mm peak_internal_follow_mm",
            repeated,
        ),
    ]:
        write(out / (name + ".csv"), columns.split(), list(trial()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
