"""Feed a reviewed Y/Z path into the separate LinuxCNC planner harness."""

import argparse
import json
import subprocess
from pathlib import Path

from openweld.tracking.metric import KINDS, scalar

ROOT = Path(__file__).resolve().parents[1]


def simulate(review, exe=ROOT / "build/motion/metric"):
    rows = review["targets"]
    if (
        review["schema"] != "openweld.metric.review.v1"
        or review["simulation_only"] is not True
        or review["joint"] not in KINDS
        or review["lead_mm"] not in (30, 60)
        or not 5 <= len(rows) <= 91
        or review["first_x_mm"] < 145
        or review["last_x_mm"] > 235
        or review["last_x_mm"] != review["first_x_mm"] + len(rows) - 1
    ):
        raise ValueError("unexpected review header")
    lines = [str(len(rows))]
    for j, r in enumerate(rows):
        if (
            type(r["id"]) is not int
            or r["x_mm"] != 143 + r["id"]
            or r["x_mm"] != review["first_x_mm"] + j
            or abs(scalar(r["due_s"]) - (review["lead_mm"] + r["id"]) / 3) > 1e-8
            or scalar(r["margin_s"]) <= 0
        ):
            raise ValueError("invalid station or queue timing")
        pairs = list(zip(r["baseline_yz_mm"], r["target_yz_mm"], strict=True))
        if len(pairs) != 2:
            raise ValueError("expected Y/Z pairs")
        lines.append(" ".join(str(scalar(value)) for pair in pairs for value in pair))
    proc = subprocess.run(
        [exe], input="\n".join(lines) + "\n", capture_output=True, check=False, text=True, timeout=10
    )
    if proc.returncode:
        raise ValueError(f"controller model rejected trace, code {proc.returncode}")
    return json.loads(proc.stdout)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("review", type=Path, nargs="+")
    files = p.parse_args().review
    print(json.dumps({f.name: simulate(json.loads(f.read_text())) for f in files}, indent=2))
