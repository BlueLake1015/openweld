"""Accelerated software repetitions. Every pass creates new process and supervisor state."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from tools.station_trial import OUT, baseline, run


def soak(count):
    if not 1 <= count <= 10000:
        raise ValueError("invalid trial count")
    worst = [0.0, 0.0]
    ticks = 0
    peak = 0
    for i in range(count):
        seed = 1200 + i
        result, trace = run(seed=seed, big=bool(i % 2), job=1 + i % 1000, reference=baseline(seed))
        if result["targets"] != 87 or len(trace) != 5134 or trace[-1][-3:] != [50, 0, 0]:
            raise RuntimeError("incomplete trial")
        worst = [max(x, y) for x, y in zip(worst, result["peak_yz_mm"], strict=True)]
        ticks += result["elapsed_ms"] + 1
        peak = max(peak, result["peak_skew_mm"])
    return {
        "machine_release": False,
        "simulation_only": True,
        "passes": count,
        "seed_start": 1200,
        "virtual_ticks": ticks,
        "pairs": 190 * count,
        "targets": 87 * count,
        "worst_peak_yz_mm": worst,
        "peak_skew_mm": peak,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=128)
    p.add_argument("--out", type=Path, default=OUT / "endurance.json")
    a = p.parse_args()
    result = soak(a.count)
    a.out.write_text(json.dumps(result, indent=2) + "\n")
    print(result)
