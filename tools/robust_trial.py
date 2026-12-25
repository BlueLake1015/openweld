"""Simulated paired gain review and repeat acquisition with unpredictable speed changes."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import random
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from openweld.tracking.synchronization import COUNT, anchor
from openweld.tracking.zero_gap import DualGainReview, ZeroGapReview
from tools.adaptive_trial import OUT, build, export
from tools.sync_trial import Axis, capture, schedule
from tools.zero_gap_trial import X, bursts, survey


def optical():
    for seed in range(32100, 32124):
        rng = np.random.default_rng(seed)
        start = int(rng.integers(16, 28)) + (48 if seed % 2 else 0)
        models = [ZeroGapReview(survey=survey(seed), strict=True), DualGainReview(survey=survey(seed))]
        for b in bursts(seed, False, {}):
            models[0].push(b)
            models[1].paired(b, np.asarray(b.intensities) / 2)
        for event in (
            "clean",
            "glare",
            "small scratch",
            "scratch in glare",
            "reflection",
            "blank",
            "both clipped",
        ):
            base = "small scratch" if event == "scratch in glare" else event
            streams = [ZeroGapReview(scan=models[0], strict=True), DualGainReview(scan=models[1])]
            stop = start + 6
            for b in bursts(
                seed, True, dict.fromkeys(range(start, stop), base), direction=1 if seed % 4 < 2 else -1
            ):
                signal = np.array(b.intensities)
                if start <= b.index < stop:
                    if event in ("glare", "scratch in glare", "both clipped"):
                        amplitude = 1.9 if event == "both clipped" else 0.65
                        signal += amplitude * np.exp(-0.5 * (X / 1.1) ** 2)
                    elif event == "reflection":
                        signal -= 0.23 * np.exp(-0.5 * ((X + 1.23) / 0.014) ** 2)
                packet = replace(b, intensities=tuple(signal.clip(0, 1)))
                low = (signal / 2 + rng.uniform(-0.002, 0.002, signal.shape)).clip(0, 1)
                streams[0].push(packet)
                streams[1].paired(packet, low)
            for method, stream in zip(("single", "dual"), streams, strict=True):
                records = stream.finish()
                after = next(
                    (r.station for r in records[stop : 43 if start < 43 else 91] if r.point), None
                )
                yield [
                    seed,
                    start,
                    event,
                    method,
                    sum(r.point is not None for r in records[start:stop]),
                    "" if after is None else after - stop,
                    sum(r.point is not None for r in records),
                ]


def changes():
    # A speed change inside the last 600 ticks can be invisible to the estimator.
    for seed in range(384):
        rng = random.Random(310000 + seed)
        i = rng.randrange(12, 474)
        first = anchor(i) - rng.randrange(80, 595)
        periods = [rng.randrange(215, 425) for _ in range(4)]
        axes = []
        for j, p in enumerate(periods):
            change = first // p - 1
            q = rng.randrange(180, 420) if j == seed % 4 else p
            axes.append(Axis(first - change * p, p, change, q, 1))
        delays = [rng.randrange(-2, 3) for _ in range(COUNT)]
        if seed % 12 == 0:
            delays[i] = 9
        yield seed, i, axes, delays, rng.randrange(-100, 101)


def repeated(exe, watch):
    for seed, i, axes, delays, ppm in changes():
        shots, planner = schedule(axes, delays, ppm=ppm, paired=True, resample=True)
        status, peak, _ = capture(exe, axes, shots)
        minimum = min(s.gap for s in shots)
        # Re-evaluate the measured exposure gap over the complete pass before
        # accepting a log. The host simulator supplies both surrounding edges.
        result = "withheld"
        if planner == "complete" and status == "done":
            result = "review" if minimum >= 7 else "close edge"
        # Exercise the optional firmware guard on every marginal log and
        # on a spread of controls. It must veto before the pass can be read.
        if result == "close edge" or (result == "review" and seed % 7 == 0):
            from tools.edge_trial import trial
            from tools.sync_trial import stimulus, verify_capture

            raw = trial(watch, "scheduled", stimulus(axes, shots))
            if result == "close edge":
                if not raw.startswith("OWLAT3F,FAULT,9,"):
                    raise ValueError("firmware accepted a close edge")
            elif verify_capture(raw, axes, shots)[0] != "done":
                raise ValueError("firmware rejected control")
        yield [seed, i, delays[i], len(shots), shots[-1].actual, planner, status, peak, minimum, result]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "repeat"
        build(exe, full_field=True)
        watch = Path(d) / "watch"
        build(watch, full_field=True, watch=True)
        export(
            out,
            "exposures",
            "seed change_at jitter_ticks shots last_tick planner recorder peak_words minimum_ticks result",
            repeated(exe, watch),
        )
    export(out, "gain", "seed start event method during recovery_delay tracked", optical())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
