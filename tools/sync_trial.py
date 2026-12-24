"""Simulate bounded exposure scheduling and cross-check the compiled passive recorder."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import io
import json
import random
from dataclasses import astuple, dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from openweld.tracking.edge import COUNT, FAULTS, parse
from openweld.tracking.synchronization import (
    CLOSE,
    HISTORY,
    LEAD,
    Scheduler,
    TimingHold,
    anchor,
    recent_period,
)
from tools.edge_trial import build, trial
from tools.pilot_cabinet import ROOT, read, write

OUT = ROOT / "docs/results/synchronization"


@dataclass(frozen=True)
class Axis:
    first: int
    period: int
    change: int
    second: int
    noise: int

    def tick(self, n, j):
        return (
            self.first
            + min(n, self.change) * self.period
            + max(0, n - self.change) * self.second
            + self.noise * ((n + j + n // 11) % 3 - 1)
        )

    def count(self, t, j):
        # Invert the two linear sections, then account for sub-period jitter.
        elapsed = t - self.first
        rest = elapsed - self.change * self.period
        n = max(0, 1 + (elapsed // self.period if rest < 0 else self.change + rest // self.second))
        if n and self.tick(n - 1, j) > t:
            return n - 1
        return n + int(self.tick(n, j) <= t)

    def history(self, cutoff, j):
        n = self.count(cutoff, j)
        return tuple(self.tick(k, j) for k in range(max(n - HISTORY, 0), n))

    def distance(self, t, j):
        n = self.count(t, j)
        return min(abs(t - self.tick(k, j)) for k in (n - 1, n) if k >= 0)


def stagger(period, phase, noise=0):
    return tuple(Axis(period + phase + j * (period // 4), period, 0, period, noise) for j in range(4))


@dataclass(frozen=True)
class Shot:
    index: int
    nominal: int
    phase: int
    delay: int
    request: int
    predicted_gap: int
    actual: int
    gap: int


def schedule(axes, delays, *, feedback=True, ppm=0, paired=False, resample=False):
    planner = Scheduler()
    shots = []
    for i in range(COUNT):
        t = anchor(i)
        if feedback:
            try:
                histories = [axis.history(t - LEAD, j) for j, axis in enumerate(axes)]
                lead = LEAD
                if resample:
                    # One later decision BEFORE issuing any request. A timing
                    # fault after plan() remains terminal.
                    try:
                        for h in histories:
                            recent_period(h, t - LEAD)
                    except TimingHold as error:
                        if str(error) != "unstable":
                            raise
                        lead = 600
                        histories = [axis.history(t - lead, j) for j, axis in enumerate(axes)]
                pair = None
                if paired:
                    now = t - lead
                    source = (now * (1000000 + ppm) + 500000) // 1000000
                    pair = (now, source)
                plan = planner.plan(histories, clock_pair=pair, lead=lead)
            except TimingHold as error:
                return shots, str(error)
            phase, delay, request, gap = plan.phase, plan.delay, plan.request, plan.predicted_gap
        else:
            phase, delay, request, gap = 0, 0, t, 0
        # Apply the hidden source drift and jitter only after the decision.
        frequency = 1000000 + ppm
        actual = (request * 1000000 + frequency // 2) // frequency + delays[i]
        shots.append(
            Shot(
                i,
                t,
                phase,
                delay,
                request,
                gap,
                actual,
                min(a.distance(actual, j) for j, a in enumerate(axes)),
            )
        )
        if feedback:
            try:
                planner.observe(i, actual)
            except TimingHold as error:
                return shots, str(error)
    return shots, "complete"


def stimulus(axes, shots, cost=0, pause=0):
    lines = [f"{len(shots)} {cost} {pause}"]
    lines.extend(" ".join(map(str, astuple(a))) for a in axes)
    lines.extend(str(s.actual) for s in shots)
    return "\n".join(lines) + "\n"


def verify_capture(raw, axes, shots):
    """Independent count, time, identity and nearest-edge checks against the C model."""
    collision = next((s for s in shots if s.gap <= 1), None)
    close = shots[-1].actual + CLOSE
    closing_edge = any(a.distance(close, j) == 0 for j, a in enumerate(axes))
    expected_state = (
        "ambiguous" if collision or closing_edge else ("count" if len(shots) < COUNT else "done")
    )
    if raw.startswith("OWLAT3F,FAULT,"):
        _, _, code, tick = raw.strip().split(",")
        state = FAULTS[int(code)]
        if state not in (expected_state, "overrun"):
            raise ValueError(f"unexpected fault {state}")
        if state == "ambiguous":
            if collision:
                expected = collision.actual + int(
                    all(
                        a.distance(collision.actual - 1, j) > 0 and a.distance(collision.actual, j) > 0
                        for j, a in enumerate(axes)
                    )
                )
            else:
                expected = close
            if int(tick) != expected:
                raise ValueError("unexpected ambiguity tick")
        return state, 0
    data = parse(io.StringIO(raw), period_ms=4)
    if expected_state != "done" or data.closing_tick != close - 10:
        raise ValueError("accepted collision or wrong gate time")
    for s, row in zip(shots, data.rows, strict=True):
        counts = [a.count(s.actual, j) * (-1 if j % 2 else 1) for j, a in enumerate(axes)]
        if row != (s.actual - 10, s.index % 32, *counts):
            raise ValueError(f"capture mismatch at {s.index}")
    return "done", data.peak_pending_words


def capture(exe, axes, shots, **kwargs):
    if not shots:
        return "withheld", 0, ""
    raw = trial(exe, "scheduled", stimulus(axes, shots, **kwargs))
    state, peak = verify_capture(raw, axes, shots)
    return state, peak, raw


def metrics(shots):
    return [
        len(shots),
        sum(bool(s.phase) for s in shots),
        min((s.gap for s in shots), default=""),
        max((abs(s.actual - s.nominal) for s in shots), default=""),
        max(
            (abs(s.actual - shots[s.index - 1].actual - 20000) for s in shots if s.index % 5), default=""
        ),
    ]


METRICS = ["requests", "shifted", "min_gap_ticks", "peak_error_ticks", "peak_repeat_error_ticks"]


def baseline(exe, out):
    results = []
    for row in read(OUT.parent / "commissioning/timing.csv"):
        period, drift, phase = [int(row[k]) for k in ("period_ticks", "drift_ticks", "phase_ticks")]
        axes = stagger(period, phase)
        delays = [i * drift for i in range(COUNT)]
        shots, status = schedule(axes, delays)
        state, peak, raw = capture(exe, axes, shots)
        if status != "complete" or state != "done":
            raise ValueError((period, drift, phase, status, state))
        results.append([period, drift, phase, row["state"], state, *metrics(shots), peak])
        if (period, drift, phase) == (200, 2, 0):
            (out / "example.owlat3f").write_text(raw)
            write(out / "example.csv", Shot.__annotations__.keys(), [astuple(s) for s in shots])
    write(
        out / "comparison.csv",
        ["period_ticks", "drift_ticks", "phase_ticks", "original", "scheduled", *METRICS, "peak_words"],
        results,
    )
    return results


def challenges():
    # Held out from the fixed-period grid. Noise uses a different deterministic
    # sequence for the clock and each encoder. Change speed during the pass.
    for seed in range(96):
        rng = random.Random(81300 + seed)
        drift = (-3, -1, 1, 3)[seed % 4]
        periods = [rng.randint(180, 420) for _ in range(4)]
        if seed < 16:
            axes = stagger(200, 2 + seed * 11, 1)
            label = "jitter"
        else:
            axes = tuple(
                Axis(p + rng.randrange(p), p, rng.randrange(50000, 150000), rng.randint(180, 420), 1)
                for p in periods
            )
            label = "mixed speeds" if seed < 64 else "held out"
        delays = [i * drift + rng.randint(-2, 2) for i in range(COUNT)]
        yield label, seed, drift, axes, delays
    axes = stagger(200, 40)
    zero = [0] * COUNT
    for delta in (-1, 0, 1):
        # X changes period after the scheduling cutoff. Its next step
        # lands beside or on the first strobe even though the forecast fits.
        yield "late speed step", delta, 0, (Axis(240, 200, 48, 161 + delta, 0), *axes[1:]), zero
    yield "dense", 0, 0, stagger(40, 0), zero
    yield "insufficient history", 0, 0, stagger(2000, 0), zero
    yield "clock jump", 0, 0, axes, [0] * 19 + [8] * (COUNT - 19)
    yield "last clock jump", 0, 0, axes, [0] * (COUNT - 1) + [8]
    yield "lead exhausted", 0, 4, axes, [i * 4 for i in range(COUNT)]


def stress(exe, out):
    results = []
    for label, seed, drift, axes, delays in challenges():
        shots, status = schedule(axes, delays)
        original, _ = schedule(axes, delays, feedback=False)
        before, _, _ = capture(exe, axes, original)
        state, peak, _ = capture(exe, axes, shots)
        accepted = state == "done" and status == "complete"
        if state == "overrun" or before == "overrun":
            raise ValueError("unexpected ideal drain overrun")
        results.append(
            [label, seed, drift, before, status, state, int(accepted), *metrics(shots), peak or ""]
        )
    write(
        out / "stress.csv",
        [
            "case",
            "variant",
            "drift_ticks",
            "original",
            "planner",
            "recorder",
            "accepted",
            *METRICS,
            "peak_words",
        ],
        results,
    )
    return results


def pressure(exe, out):
    axes = stagger(200, 0)
    shots, status = schedule(axes, [2 * i for i in range(COUNT)])
    if status != "complete":
        raise ValueError("pressure schedule")
    rows = []
    for cost, pause in [(0, 0), (25, 0), (49, 0), (50, 0), (51, 0), (60, 0), (25, 200000), (25, 210000)]:
        state, peak, raw = capture(exe, axes, shots, cost=cost, pause=pause)
        if state not in ("overrun", "done"):
            raise ValueError("transport")
        rows.append(
            [
                cost,
                cost * 25,
                pause,
                state,
                peak if peak else "",
                int(raw.strip().split(",")[-1]) if not peak else "",
            ]
        )
    write(
        out / "service.csv",
        [
            "service_ticks",
            "cycles",
            "initial_pause_ticks",
            "recorder",
            "peak_words",
            "last_consumed_tick",
        ],
        rows,
    )
    return rows


def clock_trial(exe, out):
    rows = []
    for ppm in (-100, -50, -10, -2, 0, 2, 10, 50, 100):
        rng = random.Random(26107)
        jitter = [rng.randint(-2, 2) for _ in range(COUNT)]
        axes = stagger(200, 0, 1)
        for paired in (False, True):
            shots, status = schedule(axes, jitter, ppm=ppm, paired=paired)
            state, _, _ = capture(exe, axes, shots)
            rows.append(
                [
                    ppm,
                    "paired" if paired else "previous",
                    status,
                    state,
                    int(status == "complete" and state == "done"),
                    *metrics(shots),
                ]
            )
    write(
        out / "clock.csv", ["source_ppm", "feedback", "planner", "recorder", "accepted", *METRICS], rows
    )


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "recorder"
        build(exe, full_field=True)
        baseline(exe, out)
        stress(exe, out)
        pressure(exe, out)
        clock_trial(exe, out)
    page(out)


def page(out):
    data = {
        name: read(out / (name + ".csv"))
        for name in ("comparison", "stress", "example", "service", "clock")
    }
    html = Path(__file__).with_name("sync.html").read_text()
    (out / "review.html").write_text(html.replace("__DATA__", json.dumps(data, separators=(",", ":"))))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
