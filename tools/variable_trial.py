"""Feed delayed profile decisions to an in-process 1 ms motion and 10 ms PLC replay."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from tools.digital_trial import OUT, drive, run
from tools.pilot_cabinet import ROOT, write

CASES = {"normal": 0, "link": 1, "gas": 2, "drop": 3, "skew": 3}


def simulate(data, case="normal", job=427, big=False, loops=1, *, continuous=False):
    if case not in CASES or data.get("simulation_only") is not True:
        raise ValueError("unexpected test")
    if continuous and case != "normal":
        raise ValueError("endurance requires nominal input")
    t, x, _ = drive()
    # Gate the simulated active phase inside both visible sections, rounded inwards to PLC ticks.
    edges = [int(np.searchsorted(x, p[0])) for seg in data["segments"] for p in (seg[0], seg[-1])]
    limits = [(k + 9) // 10 if i % 2 == 0 else k // 10 for i, k in enumerate(edges)]
    lines = [" ".join(map(str, [job, int(big), loops, *limits]))]
    for r in data["observations"]:
        target = r["target"]
        lines.append(
            " ".join(
                map(
                    str,
                    [
                        round(r["capture_s"] * 1000),
                        int(np.ceil(r["ready_s"] * 1000)),
                        int(target is not None),
                        *(target or [290, 100]),
                    ],
                )
            )
        )
    out = subprocess.run(
        [ROOT / "build/process/variable", "continuous" if continuous else case],
        input="\n".join(lines) + "\n",
        stdout=subprocess.PIPE,
        text=True,
        check=True,
        timeout=60,
    )
    *trace, last = out.stdout.splitlines()
    tag, *values = last.split()
    detail = {
        "machine_release": False,
        "simulation_only": True,
        "case": case,
        "job": job,
        "big_endian": big,
        "loops": loops,
    }
    if tag == "FAULT":
        t, code, ack = map(int, values)
        detail.update(fault=code, elapsed_ms=t, frames=ack)
    elif tag == "END":
        ticks, cycles, count = map(int, values[:3])
        detail.update(
            fault=0,
            elapsed_ms=ticks,
            plc_cycles=cycles,
            standby_cycles=(ticks + 9) // 10,
            standby_final_fault=1,
            sections=count,
            peak_follow_mm=float(values[3]),
            peak_skew_mm=float(values[4]),
            frames=95 * loops,
        )
    else:
        raise ValueError("missing final state")
    if detail["fault"] != CASES[case]:
        raise ValueError(detail)
    if continuous:
        detail.update(active_instances=1, final_fault=1, held_start_checks=100)
    return detail, [s.split()[1:] for s in trace]


def generate(folder, loops=2000):
    data = json.loads((folder / "path.json").read_text()) if (folder / "path.json").exists() else run()
    folder.mkdir(exist_ok=True, parents=True)
    records = []
    for big in (False, True):
        for case in CASES:
            result, trace = simulate(data, case, 427, big, loops if case == "normal" and not big else 1)
            records.append(result)
            if case == "normal" and not big:
                write(
                    folder / "trace.csv",
                    ["tick_ms", "x", "y1", "y2", "z", "ack", "phase", "speed"],
                    trace,
                )
            print(result)
    (folder / "controller.json").write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--loops", type=int, default=2000)
    args = p.parse_args()
    generate(args.out, args.loops)
