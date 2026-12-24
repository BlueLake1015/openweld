"""Variable-feed, pipe-coupled LinuxCNC offset planners and synthetic link scheduling."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

from tools.digital_trial import OUT as DIGITAL
from tools.moving_trial import run, scan
from tools.station_trial import ROOT, line
from tools.variable_trial import simulate

OUT = ROOT / "docs/results/validation"


def coupled(
    case="normal",
    seed=41,
    big=False,
    job=427,
    reference=None,
    *,
    perturb=None,
    period_ms=2,
    station_report=False,
    observation_model=None,
    metrology=None,
    timing=None,
):
    rng = np.random.default_rng(seed + 301)
    peak = 0.0
    delays = []
    with subprocess.Popen(
        [ROOT / "build/motion/stream"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as motion:

        def planner(tick, base, goal):
            nonlocal peak
            print(tick, *base, *goal, file=motion.stdin, flush=True)
            stamp, y, z = line(motion)
            if int(stamp) != tick:
                raise ValueError("unexpected planner time")
            pos = float(y), float(z)
            error = max(abs(pos[j] - goal[j]) for j in range(2))
            if not 0 <= error <= 0.025:
                raise ValueError("planner discrepancy")
            peak = max(peak, error)
            return pos

        def network(row):
            # Jitter changes delivery only. The first optical timestamp remains independent.
            t = row["frames"][0]["capture_ns"]
            if case == "jitter":
                row["ready_ns"] += int(rng.integers(0, 5)) * 1000000
            elif case == "late" and row["station"] == 74:
                row["ready_ns"] = t + 132000000
            if observation_model is not None:
                observation_model(row)
            if perturb is not None:
                perturb(row)
            delays.append((row["ready_ns"] - t) / 1e6)

        result, trace, _ = run(
            case,
            seed,
            big,
            job,
            reference,
            planner=planner,
            network=network,
            acquisition_test=perturb is not None,
            period_ms=period_ms,
            station_report=station_report,
            metrology=metrology,
            timing=timing,
        )
        motion.stdin.close()
        if motion.wait(timeout=3) != 0:
            raise ValueError("planner failed")
    result.update(
        peak_planner_mm=round(peak, 6), max_transport_ms=max(delays), planner="LinuxCNC axis.c"
    )
    return result, trace


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    ref, _ = scan()
    results = []
    for case in (
        "normal",
        "jitter",
        "late",
        "missing",
        "gap-link",
        "skew",
        "heartbeat",
        "counter",
        "held-next",
    ):
        for big in (False, True):
            result, _ = coupled(case, big=big, reference=ref)
            results.append(result)
            print(case, big, result["fault"], result["peak_planner_mm"], flush=True)
    data = json.loads((DIGITAL / "path.json").read_text())
    endurance, _ = simulate(data, loops=2000, continuous=True)
    (out / "coupled.json").write_text(
        json.dumps({"runs": results, "endurance": endurance}, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
