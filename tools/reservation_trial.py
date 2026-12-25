"""Whole-burst timing checks and delayed line identity screening. Simulation only."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from openweld.tracking.burst_plan import CLOCK, confirm_section, plan_burst
from openweld.tracking.synchronization import COUNT, LEAD, TimingHold, anchor
from tools.control_trial import OUT as CONTROL
from tools.control_trial import (
    Shot,
    ZeroGapReview,
    build,
    bursts,
    changes,
    drive,
    export,
    read,
    stimulus,
    survey,
    trial,
    truth,
    verify_capture,
)

OUT = CONTROL.parent / "reservations"


def window(axes, i):
    t = anchor(i)
    return [
        tuple(axis.tick(n, j) for n in range(axis.count(t - 50, j) - 1, axis.count(t + 310, j) + 1))
        for j, axis in enumerate(axes)
    ]


def schedule(axes, delays, ppm):
    if len(delays) != COUNT or type(ppm) != int or abs(ppm) > 100:
        raise TimingHold("invalid experiment")
    planned = [replace(axis, noise=0) for axis in axes]
    frequency = 1000000 + ppm
    shots = []
    for start in range(0, COUNT, 5):
        try:
            phases = plan_burst(start, [window(planned, i) for i in range(start, start + 5)])
        except TimingHold as e:
            return shots, str(e)
        for i, phase in enumerate(phases, start):
            t = anchor(i)
            source = ((t - LEAD) * frequency + 500000) // 1000000
            offset = t - LEAD - source
            request = t + phase - offset
            actual = (request * 1000000 + frequency // 2) // frequency + delays[i]
            gap = min(axis.distance(actual, j) for j, axis in enumerate(axes))
            prediction = min(axis.distance(t + phase, j) for j, axis in enumerate(planned))
            shots.append(Shot(i, t, phase, offset, request, prediction, actual, gap))
            if abs(actual - t - phase) > CLOCK:
                return shots, "clock"
    return shots, "complete"


def timing(exe):
    for old, (seed, _, axes, delays, ppm) in zip(read(CONTROL / "timing.csv"), changes(), strict=True):
        if int(old["seed"]) != seed:
            raise ValueError("trial order")
        shots, result = schedule(axes, delays, ppm)
        gap = min((s.gap for s in shots), default=0)
        checked = False
        if result == "complete":
            raw = trial(exe, "scheduled", stimulus(axes, shots))
            checked = verify_capture(raw, axes, shots)[0] == "done"
            if gap < 7 or not checked:
                raise ValueError("recorder mismatch")
        yield [seed, old["planned"], result, len(shots), gap, int(checked), "HOLD"]


def optical():
    time, x, _ = drive()
    for seed in range(33000, 33016):
        model = ZeroGapReview(survey=survey(seed), strict=True)
        for b in bursts(seed, False, {}):
            model.push(b)
        for case, length in [
            ("clean", 0),
            ("early scratch", 12),
            ("short scratch", 6),
            ("persistent scratch", 95),
            ("late scratch", 8),
            ("interruption", 1),
        ]:
            run = ZeroGapReview(scan=model, strict=True)
            events = {}
            for start in [4, 50]:
                first = start + (18 if case == "late scratch" else 0)
                events.update(
                    dict.fromkeys(
                        range(first, first + length),
                        "blank" if case == "interruption" else "small scratch",
                    )
                )
            for b in bursts(seed, True, events, direction=1 if seed % 2 else -1):
                run.push(b)
            records = run.finish()
            for first, last in [(4, 42), (50, 90)]:
                section = records[first : last + 1]
                arrival = float(time[np.searchsorted(x, 143 + first)])
                reviewed = confirm_section(section, first, last, arrival)

                # Synthetic truth is used only after deciding which observations to retain.
                def wrong(rows):
                    return sum(
                        1
                        for r in rows
                        if r.point and abs(r.point[0] - truth(r.station, True)[0]) > 0.004
                    )

                yield [
                    seed,
                    case,
                    first,
                    reviewed.outcome,
                    round(arrival - reviewed.ready, 5),
                    sum(r.point is not None for r in section),
                    wrong(section),
                    len(reviewed.positions),
                    wrong(reviewed.positions),
                    "HOLD",
                ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "watch"
        build(exe, full_field=True, watch=True)
        export(out, "burst", "seed previous result shots gap_ticks C_verified release", timing(exe))
    export(
        out,
        "sections",
        "seed case start result spare_s original wrong retained wrong_retained release",
        optical(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
