"""Run the isolated, fixed-geometry LinuxCNC offset simulator on a pilot replay."""

import argparse
import json
import math
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def number(n):
    if type(n) not in (float, int) or not math.isfinite(n):
        raise ValueError("expected finite numeric telemetry")
    return n


def run(report, exe=ROOT / "build/motion/replay"):
    if (
        report["simulation_only"] is not True
        or report["mode"] != "corrected"
        or report["stations"] != 95
    ):
        raise ValueError("expected corrected 95-station simulation")
    rows = report["targets"]
    if len(rows) != 95:
        raise ValueError("incomplete replay")
    lead = number(rows[0]["due_s"]) * 3
    if lead not in (30, 60):
        raise ValueError("expected 30 or 60 mm lead")
    lines = [str(lead)]
    for i, r in enumerate(rows):
        if (
            number(r["x_mm"]) != 143 + i
            or number(r["z_mm"]) != 100
            or abs(number(r["due_s"]) - (lead + i) / 3) > 1e-8
        ):
            raise ValueError(f"station {i} does not match pilot geometry")
        y = number(r["baseline_mm"])
        delta = number(r["correction_mm"])
        ts = number(r["received_s"])
        if (
            not 0 <= ts - i / 3 <= 0.10000001
            or not 285 <= y <= 295
            or not 285 <= number(r["y_mm"]) <= 295
        ):
            raise ValueError(f"station {i} timing or travel outside pilot envelope")
        if abs(y + delta - r["y_mm"]) > 1e-8 or (
            i and max(abs(y - rows[i - 1]["baseline_mm"]), abs(r["y_mm"] - rows[i - 1]["y_mm"])) > 0.5
        ):
            raise ValueError(f"station {i} inconsistent target")
        lines.append(f"{ts} {y} {delta}")
    proc = subprocess.run(
        [exe], input="\n".join(lines) + "\n", capture_output=True, check=False, text=True, timeout=10
    )
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or "controller simulation rejected the trace")
    return json.loads(proc.stdout)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    try:
        print(json.dumps(run(json.loads(parser.parse_args().review.read_text())), indent=2))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.error(str(exc))
