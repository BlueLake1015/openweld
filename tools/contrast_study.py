"""Compare the original and tighter zero-gap review on the same station evidence."""

# SPDX-License-Identifier: Apache-2.0
from dataclasses import replace

import numpy as np

from openweld.tracking.zero_gap import ZeroGapReview
from tools.zero_gap_trial import OUT, X, bursts, read, survey


def challenge(frame, event):
    light = np.asarray(frame.intensities)
    if event == "glare":
        light = np.minimum(1, light + 0.65 * np.exp(-0.5 * (X / 1.1) ** 2))
    elif event == "haze":
        light = 0.60 + 0.22 * (light - 0.60)
    elif event == "reflection":
        light = light - 0.23 * np.exp(-0.5 * ((X + 1.23) / 0.014) ** 2)
    return replace(frame, intensities=tuple(light.clip(0, 1)))


def compare(seed, start, events, *, direction=1):
    # Both reviewers see the same inputs, including the independent local survey.
    models = [ZeroGapReview(survey=survey(seed), strict=strict) for strict in (False, True)]
    for b in bursts(seed, False, {}):
        for m in models:
            m.push(b)
    stop = start + 6
    end = 42 if start < 43 else 90
    for event in events:
        stream = [ZeroGapReview(scan=m, strict=m.strict) for m in models]
        for b in bursts(seed, True, {i: event for i in range(start, stop)}, direction=direction):
            if start <= b.index < stop:
                b = challenge(b, event)
            for run in stream:
                run.push(b)
        for run in stream:
            records = run.finish()
            during = sum(r.point is not None for r in records[start:stop])
            after = next((r.station for r in records[stop : end + 1] if r.point), None)
            yield [
                seed,
                start,
                event,
                int(run.strict),
                records[start - 1].state,
                during,
                after if after is not None else "",
                sum(r.point is not None for r in records),
            ]


def trials():
    cases = ("clean", "small scratch", "close scratch")
    for row in read(OUT / "held_out.csv"):
        if row["event"] == "clean":
            for record in compare(int(row["seed"]), int(row["first"]), cases):
                yield ["previous", *record]
    rng = np.random.default_rng(9076)
    for seed in range(9060, 9084):
        end = 42 if seed % 2 else 90
        start = int(rng.integers(end - 27, end - 12))
        for record in compare(seed, start, (*cases, "glare", "reflection", "haze", "blank")):
            yield ["new", *record]

    # Separate positions and noise after choosing the detector settings.
    for seed in range(12000, 12024):
        end = 42 if seed % 2 else 90
        start = int(rng.integers(end - 27, end - 12))
        for record in compare(
            seed,
            start,
            (*cases, "glare", "reflection", "haze", "blank"),
            direction=1 if seed % 4 < 2 else -1,
        ):
            yield ["held out", *record]
