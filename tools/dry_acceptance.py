"""Reproduce the simulation acceptance matrix, with automatic failure on any unexpected outcome."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import io
import json
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

from openweld.tracking.latch import compare
from openweld.tracking.shadow import Shadow, read_baseline
from tools.integration import EXPECTED, FAULTS, OUT, ROOT, store
from tools.metric_trials import KINDS, fixture
from tools.pilot_cabinet import HW, read, write


def pattern_check(folder):
    exe = folder / "pattern"
    subprocess.run(
        [
            "cc",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-std=c11",
            "-O2",
            ROOT / "firmware/pattern/trial.c",
            "-o",
            exe,
        ],
        check=True,
    )
    data = subprocess.run([exe], check=True, capture_output=True, text=True, timeout=10).stdout
    logs = data.split("END,95\n")
    if (
        len(logs) != 10
        or logs[-1]
        or logs[4] + "END,95\n" != (ROOT / "docs/results/bench/latch.csv").read_text()
    ):
        raise ValueError("latch output changed")
    survey = json.loads((ROOT / "docs/results/bench/survey.json").read_text())
    follow = read_baseline(ROOT / "docs/results/shadow/follow.json.gz")
    clocks = []
    periods = []
    for ppm, trace in zip(range(-100, 101, 25), logs[:-1], strict=True):
        trace += "END,95\n"

        # Invent independent clock edges from the oscillator model, never fit witness times.
        def edge(tick, ppm=ppm):
            return [tick, survey["gate_ns"] + tick * 10000 + round(tick * ppm / 100)]

        clock = {
            "schema": "openweld.clock.v1",
            "instrument": "synthetic timebase",
            "run_id": survey["run_id"],
            "serial": survey["serial"],
            "closing": edge(3200000),
            "checks": [edge(900000), edge(2200000)],
        }
        anchored = compare(io.StringIO(trace), follow, {**survey, "clock": clock})
        periods.append([ppm, anchored["reference_period_ns"], anchored["peak_us"]])
        try:
            audit = compare(io.StringIO(trace), follow, survey)
        except ValueError as exc:
            if ppm == 0 or "exposure time disagreement" not in str(exc):
                raise
            clocks.append([ppm, 95, str(exc)])
        else:
            if ppm:
                raise ValueError("missed free-running clock offset")
            report = audit
            clocks.append([ppm, 95, "within synthetic screen"])
    report["clock_screen"] = clocks
    report["synthetic_anchored_ppm_period_ns_peak_us"] = periods
    baseline = read_baseline(ROOT / "docs/results/shadow/scan.json.gz")
    if baseline["run_id"] != follow["baseline_run_id"] or baseline["config"] != follow["config"]:
        raise ValueError("inconsistent saved run")
    Shadow(follow["config"], follow["run_id"], baseline)
    return report, {**baseline, "follow": follow["follow"], "follow_run_id": follow["run_id"]}


def cases():
    for lead in (30, 60):
        for kind in KINDS:
            job, _ = fixture(kind, 0, lead)
            job["joint"] = "auto"
            yield f"{kind}-{lead}", kind, job


def generate(db, folder, output):
    output.mkdir(exist_ok=True, parents=True)
    capture, shadow = pattern_check(folder)
    log = []
    bundle = []
    for name, truth, job in [*cases(), ("ros-30", "groove", shadow)]:
        raw = json.dumps(job, allow_nan=False).encode()
        record = {"name": name, "trials": []}
        for big in (False, True):
            for case, code in zip(FAULTS, EXPECTED, strict=True):
                status, result = store(db, raw, name, case, 42, big)
                if (
                    status != ("latched" if code else "simulation")
                    or result["joint"] != truth
                    or result["fault"] != code
                    or result["machine_release"]
                    or bool(result["paths"]) == bool(code)
                ):
                    raise ValueError((name, case, status, result.get("reason")))
                phases = result["phases"]
                if not code and (
                    [p[1] for p in phases] != [0, 10, 20, 30, 40, 50]
                    or max(result["planner"]["peak_yz_mm"]) > 0.002
                ):
                    raise ValueError("unexpected planner or PLC response")
                if code and (phases[-1][1] != 90 or result["accepted_targets"] != 0):
                    raise ValueError("failed to latch")
                log.append(
                    [
                        name,
                        truth,
                        int(big),
                        case,
                        status,
                        code,
                        phases[-1][0],
                        result["accepted_targets"],
                        result["reason"],
                    ]
                )
                if big:
                    continue
                record["trials"].append(
                    {k: result[k] for k in ("scenario", "fault", "reason", "phases", "bad_station")}
                )
                if not code:
                    record.update(
                        {k: result[k] for k in ("joint", "lead_mm", "paths", "planner", "targets")}
                    )
                    record["profiles"] = []
                    for target in result["targets"]:
                        r = job["follow"][target["id"]]
                        v = r.get("intensity", r["height_mm"])
                        stride = 2 if "intensity" in r else 4
                        record["profiles"].append([round(float(q), 4) for q in v[::stride]])
        bundle.append(record)
    gates = read(HW / "pilot/validation.csv")
    report = {
        "scope": "software replay only",
        "machine_release": False,
        "scenarios": len(log),
        "nominal": sum(r[5] == 0 for r in log),
        "latched": sum(r[5] != 0 for r in log),
        "pattern": capture,
        "clock_offsets_ppm": list(range(-100, 101, 25)),
        "pattern_faults": 7,
        "open_or_held": [g["id"] for g in gates if g["status"] in ("HOLD", "OPEN")],
    }
    write(
        output / "matrix.csv",
        [
            "trial",
            "joint",
            "big_endian",
            "case",
            "status",
            "fault",
            "last_tick_10ms",
            "accepted_targets",
            "detail",
        ],
        log,
    )
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    # Keep only the nominal paths. Failed cases never have any accepted coordinates.
    payload = json.dumps(
        {"runs": bundle, "gates": gates, "report": report}, allow_nan=False, separators=(",", ":")
    )
    (output / "replay.html").write_text(
        Path(__file__)
        .with_name("replay.html")
        .read_text()
        .replace("__PAYLOAD__", payload.replace("<", "\\u003c"))
    )
    print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, help="append all synthetic traces to a local SQLite file")
    p.add_argument("--out", type=Path, default=OUT)
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as d, closing(sqlite3.connect(a.db or ":memory:")) as db:
        generate(db, Path(d), a.out)
