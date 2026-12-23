"""Cross-check synthetic OWTRACE1 diagnostics against independently calculated strobe phases."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from openweld.tracking.trace import AXES, parse, read_trace
from tools.edge_trial import build, trial
from tools.field_trial import OUT as SOURCE
from tools.pilot_cabinet import read, write

OUT = SOURCE.parent / "commissioning"


def first_collision(period, drift, phase):
    # Analytic event sequence in ticks. Each axis uses its own quarter-period offset.
    for i in range(475):
        t = 10000 + (i // 5) * 1250000 + i % 5 * 20000 + drift * i
        for j, axis in enumerate(AXES):
            first = period + phase + j * (period // 4)
            offset = (first - t + period // 2) % period - period // 2
            if abs(offset) <= 1:
                return i, axis, t, offset
    return None


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    with TemporaryDirectory() as d:
        exe = Path(d) / "trace"
        build(exe, full_field=True)
        logs = io.StringIO(trial(exe, "diagnostics"))
        examples = set()
        for case in read(SOURCE / "drift.csv"):
            period, drift, phase = [
                int(case[k]) for k in ("axis_period_ticks", "shot_drift_ticks", "initial_phase")
            ]
            start = logs.tell()
            result = read_trace(logs)
            expected = first_collision(period, drift, phase)
            state = result["state"]
            frame = result["captured_frames"]
            if frame != int(case["frames"]) or state != (
                "done" if case["result"] == "complete" else "ambiguous"
            ):
                raise ValueError("recorder result changed")
            axis = stamp = offset = ""
            if expected:
                index, axis, stamp, offset = expected
                if (
                    state != "ambiguous"
                    or frame != index + int(offset > 0)
                    or result["adjacent_edges"]
                    != [
                        {
                            "axis": axis,
                            "edge_tick": stamp + offset,
                            "strobe_tick": stamp,
                            "offset_ns": offset * 200,
                        }
                    ]
                ):
                    raise ValueError("analytical time disagreement")
            elif state != "done" or result["adjacent_edges"]:
                raise ValueError("unexpected time rejection")
            if state not in examples:
                (out / (state + ".owtrace")).write_text(logs.getvalue()[start : logs.tell()])
                examples.add(state)
            records.append(
                [period, drift, phase, frame, state, axis, stamp, offset, result["events_consumed"]]
            )
        if logs.read() or len(records) != 200:
            raise ValueError("unexpected number of traces")
        # Construct signed near misses around the very first exposure, testing each axis.
        for j, axis in enumerate(AXES):
            for delta in range(-2, 3):
                low = 512 | 1024
                word = 1 << (j * 2)
                ticks = sorted({0, 10, 100, 100 + delta, 300, 310})
                raw = "".join(
                    f"{t} {(low if 10 <= t < 310 else 1024) | (256 if 100 <= t < 300 else 0) | (word if t >= 100 + delta else 0)}\n"
                    for t in ticks
                )
                r = parse(io.StringIO(trial(exe, "trace", raw)))
                near = abs(delta) <= 1
                if r["state"] != ("ambiguous" if near else "count") or r["adjacent_edges"] != (
                    [
                        {
                            "axis": axis,
                            "edge_tick": 100 + delta,
                            "strobe_tick": 100,
                            "offset_ns": delta * 200,
                        }
                    ]
                    if near
                    else []
                ):
                    raise ValueError("wrong guard attribution")
    write(
        out / "timing.csv",
        [
            "period_ticks",
            "drift_ticks",
            "phase_ticks",
            "frames",
            "state",
            "axis",
            "strobe_tick",
            "offset_ticks",
            "events",
        ],
        records,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
