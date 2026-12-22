"""Consume observation events incrementally in a separate, virtual-time LinuxCNC model."""

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from openweld.tracking.metric import baseline_path, scalar
from openweld.tracking.shadow import natural, read_baseline

EXE = Path(__file__).resolve().parents[1] / "build/motion/shadow"
FAULTS = {"none": 0, "loss": 6, "jump": 32, "limit": 8, "skew": 30, "vertical": 31, "stale": 20}


def inputs(reference, events):
    path, start, end = baseline_path(reference)
    lead = reference["lead_mm"]
    yield str(lead)
    offset = [0.0, 0.0]
    seq = None
    it = iter(events)
    for i, base in enumerate(path):
        event = next(it, None)
        if (
            not isinstance(event, dict)
            or event["observation_only"] is not True
            or natural(event["id"]) != i
        ):
            raise ValueError("incomplete or misordered observations")
        if type(event["exposure_id"]) is not int or (
            seq is not None and event["exposure_id"] != seq + 1
        ):
            raise ValueError("exposure sequence")
        seq = event["exposure_id"]
        capture = natural(event["capture_ns"])
        if i == 0:
            start_ns = capture
        if abs((capture - start_ns) / 1e9 - i / 3) > 0.010:
            raise ValueError("capture time out of sequence")
        latency = scalar(event["processed_ms"])
        if not 0 <= scalar(event["latency_ms"]) <= latency <= 100:
            raise ValueError("invalid arrival")
        t = event["target"]
        if start <= i <= end:
            if not t or t["id"] != i or t["x_mm"] != 143 + i:
                raise ValueError("unexpected reference or missing correction")
            # A recomputed least-squares fit can differ by one representable float
            # across BLAS targets. Preserve the recorded reference for replay.
            saved = t["baseline_yz_mm"]
            if (
                not isinstance(saved, list)
                or len(saved) != 2
                or any(
                    abs(scalar(v) - float(b)) > 2 * math.ulp(float(b))
                    for v, b in zip(saved, base, strict=True)
                )
            ):
                raise ValueError("unexpected reference or missing correction")
            if scalar(t["margin_s"]) <= 0 or abs(scalar(t["due_s"]) - (lead + i) / 3) > 1e-8:
                raise ValueError("invalid target timing")
            offset = [scalar(v) - float(b) for v, b in zip(t["target_yz_mm"], saved, strict=True)]
        elif t is not None:
            raise ValueError("unexpected target outside seam")
        # No actuation on the margins. Simulated offsets hold the last value after the seam.
        yield f"{i} {max(1, math.ceil(latency))} {offset[0]} {offset[1]}"
    if any(True for _ in it):
        raise ValueError("extra events")


def simulate(reference, events, fault="none", exe=EXE):
    if fault not in FAULTS:
        raise ValueError("unknown fault")
    lines = inputs(reference, events)
    if fault == "none":
        with subprocess.Popen(
            [exe, fault], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        ) as proc:
            try:
                for line in lines:
                    print(line, file=proc.stdin, flush=True)
                output, _ = proc.communicate(timeout=5)
                if proc.returncode:
                    raise ValueError("simulation input rejected")
            finally:
                if proc.poll() is None:
                    proc.kill()
    else:
        output = subprocess.run(
            [exe, fault],
            input="\n".join(lines) + "\n",
            capture_output=True,
            check=True,
            text=True,
            timeout=5,
        ).stdout
    result = json.loads(output)
    if result["fault"] != FAULTS[fault] or result["finished"] != (fault == "none"):
        raise ValueError(f"unexpected simulator response {result}")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("--fault", choices=FAULTS, default="none")
    a = p.parse_args()
    print(json.dumps(simulate(read_baseline(a.baseline), map(json.loads, sys.stdin), a.fault)))
