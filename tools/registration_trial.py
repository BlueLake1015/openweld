"""Generate two independent-format synthetic bracket files from the recorded virtual poses."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import io
import json
from pathlib import Path

from openweld.tracking.registration import AXES
from tools.register import register
from tools.ros_trial import pair
from tools.station_trial import CONFIG, OUT


def records(follow):
    survey = json.loads((OUT.parent / "bench/survey.json").read_text())
    survey.update(clock="synthetic-timebase", run_id="follow" if follow else "scan")
    survey.pop("gate_ns")
    survey["gauges"]["X"]["origin_mm"] = 160
    yield {"schema": "openweld.brackets.v1", "survey": survey, "config": CONFIG}
    for i in range(95):
        raw, e = pair(i, survey["run_id"], 10**16, shift=0.12 if follow else 0)
        raw["exposure_id"] = 100 + i
        for key in ("x_mm", "y1_mm", "y2_mm", "z_mm"):
            e.pop(key)
        e["clock"] = survey["clock"]

        def bracket(j, i=i, e=e):
            t = round(i * 1e9 / 3)
            tick = t // 1000000 + j
            return {
                "time_ns": 10**16 + 1000000 * tick,
                "clock": survey["clock"],
                "run_id": survey["run_id"],
                "sequence": tick,
                "valid": True,
                "alarms": 0,
                "counts": dict(zip(AXES, [-77000 + 3 * tick, 0, 0, 0], strict=True)),
            }

        yield {
            "cloud": raw,
            "exposure": e,
            "before": bracket(0),
            "after": bracket(1),
            "received_ns": e["capture_ns"] + 5000000,
        }


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    ref = None
    for follow in (False, True):
        raw = "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in records(follow))
        name = "follow" if follow else "scan"
        (out / (name + ".jsonl.gz")).write_bytes(gzip.compress(raw.encode(), mtime=0))
        result = register(io.StringIO(raw), ref)
        if not follow:
            ref = result
        else:
            if len(result["targets"]) != 87:
                raise ValueError("incomplete follow")
            print("Matched", len(result["follow"]), "targets", len(result["targets"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "brackets")
    generate(p.parse_args().out)
