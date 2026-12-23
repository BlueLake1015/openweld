"""Simulate two strictly separated LLT30x0 timing candidates with the passive recorder."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from openweld.tracking.edge import compare_fixture
from openweld.tracking.moving import read_pass
from tools.burst_recorder import points
from tools.coupled import coupled
from tools.edge_trial import build, trial
from tools.moving_scan import save, scan
from tools.moving_trial import CASES, run
from tools.pilot_cabinet import ROOT, write

OUT = ROOT / "docs/results/intake"


def limits():
    # LLT30x0 manual pp. 63-64, rows evaluated, not vertical field in mm.
    for rows in (1088, 816, 544, 272, 136, 68, 34):
        minimum_us = (532 + 43 * (rows + 3) + 15) // 16
        for period in (2, 4):
            rate = 1000 // period
            # 2048 points with eight bytes per point, including timestamp overwrite.
            yield [
                rows,
                minimum_us,
                1_000_000 // minimum_us,
                4800,
                period,
                rate,
                period * 1000 - minimum_us,
                round(rate * 2048 * 8 * 8 / 1e6, 3),
                period * 1000 >= minimum_us and rate <= 4800,
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "matrix.csv",
        [
            "evaluated_rows",
            "min_us",
            "matrix_Hz",
            "points_cap_Hz",
            "repeat_ms",
            "requested_Hz",
            "row_margin_us",
            "payload_Mbps",
            "within_nominal_bounds",
        ],
        limits(),
    )
    ref, base = scan(period_ms=4)
    simulated, _, follow = run(reference=ref, period_ms=4)
    report = {
        "simulation_only": True,
        "machine_release": False,
        "vendor_mode_verified": False,
        "repeat_ms": 4,
        "fixture": simulated,
        "recorder": {},
    }
    with TemporaryDirectory() as d:
        exe = Path(d) / "recorder"
        build(exe, full_field=True)
        for group, rows in [("scan", base), ("follow", follow)]:
            p = out / (group + ".jsonl.gz")
            save(p, rows, group == "follow", period_ms=4)
            compare = read_pass(p, ref if group == "follow" else None)
            if [len(s) for s in compare.finish()["segments"]] != [39, 41]:
                raise ValueError("endpoints")
            target = points(group, out)
            raw = "".join(
                " ".join(map(str, [tag, tick * 50, *pos])) + "\n" for tag, *pos, tick in target
            )
            capture = trial(exe, "replay", raw)
            report["recorder"][group] = compare_fixture(io.StringIO(capture), p)
            (out / (group + ".owlat3f")).write_text(capture)
        (out / "drift.csv").write_text(trial(exe, "asynchronous"))
    results = []
    for case in (
        "normal",
        "jitter",
        "late",
        "missing",
        "skew",
        "counter",
        "tack",
        "blind",
        "gap-link",
        "heartbeat",
    ):
        for big in (False, True):
            result, _ = coupled(case, big=big, reference=ref, period_ms=4)
            if result["fault"] != CASES.get(case, 0):
                raise ValueError("unexpected fault")
            results.append(
                [
                    case,
                    int(big),
                    result["frames"],
                    result["fault"],
                    result["rejection"],
                    result["max_transport_ms"],
                    result["peak_planner_mm"],
                    *result.get("peak_station_mm", ["", ""]),
                ]
            )
    write(
        out / "controller.csv",
        [
            "case",
            "big_endian",
            "bursts",
            "fault",
            "reason",
            "peak_delay_ms",
            "peak_planner_mm",
            "peak_y_mm",
            "peak_z_mm",
        ],
        results,
    )
    (out / "field.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
