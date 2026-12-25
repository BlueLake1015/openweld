"""Batch 35. Causal tracking studies on the compiled virtual station."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import itertools
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from openweld.tracking.forecast import predict_layer
from openweld.tracking.guarded import (
    Height,
    StripGuard,
    line_witness,
    reserve,
    select_drift,
)
from openweld.tracking.synchronization import LEAD, RESIDUAL, TimingHold, anchor
from openweld.tracking.zero_gap import ZeroGapReview
from tools.adaptive_trial import OUT as OLD
from tools.adaptive_trial import (
    Adaptive,
    Metrology,
    Motion,
    build,
    coupled,
    drive,
    export,
    historical,
    read,
    scan,
    score,
)
from tools.clearance_trial import fixtures, inspect_route, minimum, propose, routes
from tools.edge_trial import trial
from tools.pass_clearance import TARGET, TOP, head, obstacles
from tools.robust_trial import changes
from tools.sync_trial import Shot, stimulus, verify_capture
from tools.zero_gap_trial import bursts, survey, truth

OUT = OLD.parent / "control"


class Selected(Adaptive):
    def correct(self, obs, xs):
        if obs["target"] is None:
            return obs
        arrival = np.searchsorted(xs, obs["x_mm"]) / 1000
        goal, delta, axes = select_drift(
            obs, arrival, self.history, self.samples[: int(obs["capture_s"])]
        )
        self.goals.append([obs["index"], arrival, *goal, *delta, *axes])
        return dict(obs, target=goal.tolist())


def motion(exe):
    _, xs, _ = drive()
    previous = read(OLD / "motion.csv")
    velocity = [0.002, 0.003]
    for seed, ppm in [(41, 100), (888, -100), (461, 75), (946, -75)]:
        m = Motion(seed, -ppm)
        ref, _ = scan(seed, period_ms=4, metrology=Metrology(seed, False), timing=m)
        m.compare(exe)
        for name, accel in [("linear", 0), ("accelerating", 0.00008), ("decelerating", -0.00008)]:
            run = Selected(seed + 1, ppm, velocity=velocity, acceleration=accel)
            run.history = historical(seed, velocity)
            t = np.arange(1, 41)[:, None]
            noise = np.random.default_rng(seed + 1010).uniform(-0.0004, 0.0004, (40, 2))
            run.samples = np.column_stack([t, t * velocity + 0.5 * t * t * [0, accel] + noise])
            result, _ = coupled(
                seed=seed,
                reference=ref,
                big=seed % 2 == 0,
                period_ms=4,
                metrology=Metrology(seed, True),
                timing=run,
                station_report=True,
            )
            run.compare(exe)
            errors = [
                np.linalg.norm(run.moved(i, True, np.searchsorted(xs, 143 + i) / 1000) - [y, z])
                for i, y, z in result["stations"]
            ]
            if result["fault"] or len(errors) != 80:
                raise ValueError("incomplete replay")
            base = next((r for r in previous if r["seed"] == str(seed) and r["case"] == name), {})
            yield [
                seed,
                name,
                base.get("linear_rms_mm", ""),
                base.get("adaptive_rms_mm", ""),
                *score(errors),
                sum(g[-1] for g in run.goals),
                result["timing"]["pairs"],
            ]


def limits(route, plan, *, xy=0.25):
    # For each material strip find the lowest swept underside over all *later*
    # segments, independent of actual height. Conservatively bound XY overlap.
    _, parts = head()
    _, columns, active = obstacles(route, plan, fixtures(), xy, 0)
    boxes = columns[-234:]
    points = np.array([r[3:] for r in route])
    budget = np.full(234, np.inf)
    for k, (a, b) in enumerate(itertools.pairwise(points), 1):
        lo = np.minimum(a[:2], b[:2]) + parts[:, 0, :2]
        hi = np.maximum(a[:2], b[:2]) + parts[:, 1, :2]
        hits = ((lo[:, None, :] <= boxes[:, 2:4]) & (hi[:, None, :] >= boxes[:, :2])).all(2)
        floor = min(a[2], b[2]) + parts[:, 0, 2] - TOP - TARGET
        budget = np.minimum(budget, np.where(hits & (active[-234:] < k), floor[:, None], np.inf).min(0))
    return budget


def clearance_cases():
    for mode, route in routes():
        wave = np.sin(np.linspace(0, np.pi, 78)) ** 2
        heights = np.cumsum([1 + 0.18 * wave] * 3, axis=0)
        obs = heights[:2] + np.random.default_rng(411).uniform(-0.025, 0.025, (2, 78))
        plan = np.r_[
            np.full(78, 1.10), predict_layer(np.zeros(78), obs[0]), predict_layer(obs[0], obs[1])
        ]
        revised, _ = propose(route, plan, fixtures())
        budget = limits(revised, plan)
        ids = [i for i, row in enumerate(revised) if row[0] == "track"]
        for case in ("growing", "unexpected", "step", "missing", "late", "reordered", "shared bias"):
            actual = heights.copy()
            if case in ("unexpected", "shared bias"):
                actual[2] += 0.85 * wave
            if case == "step":
                actual[2, 25:] += 0.9
            evidence = heights if case == "shared bias" else actual
            measurements = evidence.ravel() + np.random.default_rng(1405).uniform(-0.025, 0.025, 234)
            guard = StripGuard(budget, plan)
            for i, h in enumerate(measurements):
                now = 250 * (i + 1)
                item = Height(i, now - 20, float(h))
                if i == 180:
                    if case == "missing":
                        item = None
                    if case == "late":
                        item = replace(item, stamp_ms=now - 41)
                    if case == "reordered":
                        item = replace(item, strip=i - 1)
                try:
                    guard.observe(item, now)
                except ValueError:
                    break
            if not guard.failure:
                guard.finish()
            last = ids[guard.count] if guard.failure else len(revised) - 1
            # The independent check includes the stationary endpoint immediately
            # after deposition, even if the next leg was withheld.
            records = inspect_route(revised, actual.ravel(), fixtures())
            prefix = [r for r in records if r["leg"] <= last]
            gap = minimum(prefix)["gap"]
            at_tip = min(revised[k][5] - TOP - h for k, h in zip(ids, actual.ravel()) if k <= last)
            yield [
                mode,
                case,
                guard.failure or "complete",
                last,
                guard.count,
                round(min(gap, at_tip), 6),
                minimum(records)["gap"],
            ]


def optical():
    for seed in range(33000, 33016):
        model = ZeroGapReview(survey=survey(seed), strict=True)
        for b in bursts(seed, False, {}):
            model.push(b)
        for case in ("clean", "onset scratch", "late scratch", "shared bias"):
            run = ZeroGapReview(scan=model, strict=True)
            start = 22 if case == "late scratch" else 4
            direction = 1 if seed % 2 else -1
            events = {} if case == "clean" else dict.fromkeys(range(start, start + 12), "small scratch")
            rng = np.random.default_rng(seed + 5)
            before = after = 0
            for b in bursts(seed, True, events, direction=direction):
                r = run.push(b)
                if start <= b.index < start + 12:
                    y = truth(b.index, True)[0] + (direction * 0.008 if case == "shared bias" else 0)
                    before += int(r.point is not None)
                    after += int(line_witness(r.point, y + rng.uniform(-0.0015, 0.0015, 3)) is not None)
            run.finish()
            yield [seed, case, before, after]


def book(axes, delays, ppm):
    # Only the planned (noise-free) steps are known to the scheduler here.
    planned = [replace(axis, noise=0) for axis in axes]
    previous = 0
    shots = []
    for i, delay in enumerate(delays):
        t = anchor(i)
        edges = []
        for j, axis in enumerate(planned):
            a = axis.count(t - 50, j) - 1
            b = axis.count(t + 310, j)
            edges.append(tuple(axis.tick(n, j) for n in range(a, b + 1)))
        frequency = 1000000 + ppm
        source = ((t - LEAD) * frequency + 500000) // 1000000
        try:
            item = reserve(i, source, previous, edges)
        except TimingHold as e:
            return shots, str(e)
        actual = (item.request * 1000000 + frequency // 2) // frequency + delay
        previous = actual - t
        shots.append(
            Shot(
                i,
                t,
                item.phase,
                item.delay,
                item.request,
                item.predicted_gap,
                actual,
                min(axis.distance(actual, j) for j, axis in enumerate(axes)),
            )
        )
        if abs(previous - item.phase) > RESIDUAL:
            return shots, "clock"
    return shots, "complete"


def timing(exe):
    baseline = read(OLD / "exposures.csv")
    for old, (seed, i, axes, delays, ppm) in zip(baseline, changes(), strict=True):
        if int(old["seed"]) != seed:
            raise ValueError("schedule identity")
        shots, result = book(axes, delays, ppm)
        gap = min((s.gap for s in shots), default=0)
        checked = False
        if result == "complete":
            if gap < 7:
                raise ValueError("unguarded edge")
            raw = trial(exe, "scheduled", stimulus(axes, shots))
            checked = verify_capture(raw, axes, shots)[0] == "done"
            if not checked:
                raise ValueError("capture disagreement")
        yield [seed, old["result"], result, len(shots), gap, int(checked)]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "watch"
        build(exe, full_field=True, watch=True)
        export(out, "timing", "seed prior planned count min_ticks C_verified", timing(exe))
        export(
            out,
            "motion",
            "seed case linear_mm adaptive_mm selected_mm peak_mm curved_z frames",
            motion(exe),
        )
    export(
        out,
        "clearance",
        "mode case result last_leg confirmed prefix_gap_mm unguarded_gap_mm",
        clearance_cases(),
    )
    export(out, "optical", "seed case original witnessed", optical())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
