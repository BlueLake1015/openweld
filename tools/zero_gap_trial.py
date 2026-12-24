"""Simulate zero-gap optical evidence and interrupted, section-by-section follow review."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import subprocess
from itertools import product
from pathlib import Path

import numpy as np

from openweld.tracking.adaptive import Burst
from openweld.tracking.metric import GRID
from openweld.tracking.residual import contrast_line, registered_line
from openweld.tracking.zero_gap import ZeroGapReview, optical_line, surveyed_line
from tools.digital_trial import drive
from tools.pilot_cabinet import ROOT, read, write
from tools.residual_trial import contrast_samples

OUT = ROOT / "docs/results/zero_gap"
X = np.linspace(-6, 6, 2048)


def compare():
    for row in read(OUT.parent / "product/contrast.csv"):
        case, noise = row["case"], float(row["noise"])
        extra = np.random.default_rng(427)
        counts = np.zeros(5, dtype=int)
        errors = []
        for y, frames, prior in contrast_samples(case, noise):
            old = contrast_line(frames)
            root = optical_line(frames)
            survey = [prior, *(y + extra.normal(0, 0.025, 4)).tolist()]
            single = surveyed_line(root, [prior])
            repeated = surveyed_line(root, survey)
            counts += [
                old is not None,
                registered_line(old, prior) is not None,
                root is not None,
                single is not None,
                repeated is not None,
            ]
            if repeated is not None:
                errors.append(abs(repeated - y))
        if list(counts[:2]) != [int(row["located"]), int(row["gated"])]:
            raise ValueError("baseline changed")
        yield [case, noise, row["count"], *counts, round(max(errors), 6) if errors else ""]


def dip(y, width=0.015):
    return np.exp(-0.5 * ((X - y) / width) ** 2)


def stress():
    # Fresh seed, both signs, varying backgrounds, widths and survey offsets.
    for case, offset, bias in [
        ("visible", 0, 0),
        ("faint", 0, 0),
        ("broad", 0, 0),
        ("two lines", 90, 0),
        ("blended", 30, 0),
        ("shared bias", 90, 90),
        *(("scratch", d, 0) for d in (0, 20, 40, 50, 60, 75, 90, 120)),
    ]:
        rng = np.random.default_rng(27003)
        counts = np.zeros(3, dtype=int)
        wrong = 0
        for i in range(240):
            sign = 1 if i % 2 else -1
            y = rng.uniform(-1.7, 1.7)
            line = y + sign * offset / 1000
            width = rng.uniform(0.012, 0.018)
            frames = (
                rng.uniform(0.5, 0.8) + rng.uniform(-0.015, 0.015) * X + rng.normal(0, 0.028, (5, 2048))
            )
            frames -= (0.07 if case == "faint" else 0.23) * dip(line, 0.05 if case == "broad" else width)
            if case in ("two lines", "blended"):
                frames -= 0.19 * dip(y)
            priors = (y + sign * bias / 1000 + rng.normal(0, 0.025, 5)).tolist()
            candidate = optical_line(frames.clip(0, 1))
            one = surveyed_line(candidate, priors[:1])
            five = surveyed_line(candidate, priors)
            counts += [candidate is not None, one is not None, five is not None]
            wrong += int(five is not None and abs(five - y) > 0.05)
        yield [case, offset, bias, 240, *counts, wrong]


def visible(i):
    return 4 <= i <= 42 or 50 <= i <= 90


def truth(i, follow):
    # Small changes relative to the offline station frame. No survey of follow truth.
    a = 2 * np.pi * i / 94
    return (
        float(290 + 0.6 * np.sin(a) + follow * 0.015 * np.sin(2 * a)),
        float(100 + 0.18 * np.sin(2 * a) + follow * 0.035 * np.sin(a)),
    )


def survey(seed):
    rng = np.random.default_rng(seed + 30000)
    return [
        (truth(i, False)[0] + rng.normal(0, 0.025, 5)).tolist() if visible(i) else None
        for i in range(95)
    ]


def bursts(seed, follow, events, *, direction=1):
    rng = np.random.default_rng(seed + 10000 * int(follow))
    time, x, _ = drive()
    for i, k in enumerate(np.searchsorted(x, 83 + np.arange(95))):
        event = events.get(i)
        t = float(time[k])
        py, pz = float(290 + 0.22 * np.sin(i * 0.22)), float(100 + 0.12 * np.cos(i * 0.17))
        y, z = truth(i, follow)
        light = 0.65 + 0.01 * X + rng.normal(0, 0.020, (5, len(X)))
        height = z - pz + rng.normal(0, 0.003, (5, len(GRID)))
        if visible(i) and event != "blank":
            shift = {"scratch": 0.09, "close scratch": 0.02, "small scratch": 0.008}.get(event, 0)
            light -= 0.23 * dip(y - py + direction * shift)
            if event == "double":
                light -= 0.22 * dip(y - py - 0.10)
            if event == "tack":
                height[2, abs(GRID) < 0.3] += 0.4
        yield Burst(i, t, t + 0.04, float(x[k]), py, pz, tuple(height), intensities=tuple(light))


CASES = {
    "clean": {},
    "blank": {20: "blank"},
    "scratch": {i: "scratch" for i in range(20, 26)},
    "competing": {20: "double"},
    "tack": {20: "tack"},
    "interruption": {i: "interrupt" for i in range(20, 23)},
    "relapse": {20: "blank", 24: "scratch"},
    "early loss": {5: "blank"},
    "short tail": {87: "interrupt"},
    "lost scan": {},
    "small scratch": {74: "small scratch"},
    "close scratch": {i: "close scratch" for i in range(20, 26)},
}


def replay(seed, events, *, scan_events=None):
    scan = ZeroGapReview(survey=survey(seed))
    for burst in bursts(seed, False, scan_events or {}):
        scan.push(burst)
    review = ZeroGapReview(scan=scan)
    for burst in bursts(seed, True, events):
        if events.get(burst.index) == "interrupt":
            review.interrupt(burst.index, burst.capture_s)
        else:
            review.push(burst)
    return scan.finish(), review.finish()


def trials():
    for seed, case in product((41, 529, 1039), CASES):
        events = CASES[case]
        scan, follow = replay(seed, events, scan_events={20: "scratch"} if case == "lost scan" else None)
        for a, b in zip(scan, follow, strict=True):
            i = b.station
            error = (
                round(float(np.linalg.norm(np.subtract(b.point, truth(i, True)))), 7) if b.point else ""
            )
            yield [
                seed,
                case,
                i,
                events.get(i, ""),
                a.state,
                b.state,
                b.section or "",
                *(np.round(b.point, 7) if b.point else ("", "")),
                error,
            ]


def controller(follow, big):
    """Feed optical loss and later tracking validity into the isolated PLC simulator."""
    _, x, _ = drive()
    start, stop = (int(np.searchsorted(x, 147)) + 9) // 10, int(np.searchsorted(x, 185)) // 10
    # The first simulated process section is active while the sensor sees station 74.
    # Replay every delivered loss. Confirmations during normal lead-ins are expected.
    valid = True
    locked = False
    changes = {}
    for r in follow:
        if r.state == "tracked":
            locked = True
            valid = True
        elif r.state == "gap":
            locked = False
        elif r.state != "confirming" or locked:
            valid = False
        changes[int(np.ceil(r.ready * 100))] = valid
    first = next((k for k, v in changes.items() if not v), None)
    restored = next((k for k, v in changes.items() if first is not None and k > first and v), None)
    lines = [f"427 {big}"]
    valid = True
    for tick in range(stop + 51):
        valid = changes.get(tick, valid)
        # Probe the latch for 100 cycles after the optical reviewer reacquires.
        retry = restored is not None and 0 <= tick - restored < 100
        lines.append(
            f"{tick} {int(valid)} {int(tick == start - 26 or retry)} {int(tick == stop)} {int(retry)} 0"
        )
    log = subprocess.run(
        [ROOT / "build/process/peer", "moving-normal"],
        input="\n".join(lines) + "\n",
        text=True,
        check=True,
        capture_output=True,
        timeout=10,
    ).stdout
    states = [list(map(int, row.split()))[:4] for row in log.splitlines()]
    if len(states) != len(lines) - 1 or states[start][0] != 30:
        raise ValueError("unexpected process history")
    if first is None:
        if states[-1] != [50, 0, 0, 0] or any(row[1] for row in states):
            raise ValueError("nominal process fault")
    elif (
        restored is None
        or restored + 100 > len(states)
        or states[first - 1][0] != 30
        or any(row != [90, 3, 0, 0] for row in states[first:])
    ):
        raise ValueError("lost fault latch")
    return [
        first if first is not None else "",
        restored if restored is not None else "",
        100 if restored is not None else 0,
        *states[-1],
    ]


def process_checks():
    for event in (
        "clean",
        "blank",
        "scratch",
        "double",
        "tack",
        "interrupt",
        "close scratch",
        "small scratch",
    ):
        _, follow = replay(41, {74: event})
        for big in (0, 1):
            yield [event, big, follow[74].state, *controller(follow, big)]


def held_out():
    """Share a fresh station and noise realization across five challenges."""
    rng = np.random.default_rng(27801)
    for seed in range(2700, 2724):
        end = 42 if seed % 2 else 90
        start = int(rng.integers(end - 27, end - 12))
        for event in ("clean", "interrupt", "scratch", "close scratch", "small scratch"):
            stop = start + 6
            _, records = replay(seed, {i: event for i in range(start, stop)})
            before = records[start - 1]
            during = records[start:stop]
            after = records[stop : end + 1]
            first = next((r for r in after if r.point), None)
            yield [
                seed,
                event,
                start,
                stop - 1,
                before.state,
                sum(r.point is not None for r in during),
                first.station if first else "",
                first.station - stop + 1 if first else "",
                sum(r.point is not None for r in records),
            ]


def page(out):
    data = {
        name: read(out / (name + ".csv"))
        for name in ("comparison", "stress", "controller", "tracking", "held_out")
    }
    data["tracking"] = [r for r in data["tracking"] if r["seed"] == "41"]
    html = Path(__file__).with_name("zero_gap.html").read_text()
    (out / "review.html").write_text(html.replace("__DATA__", json.dumps(data, separators=(",", ":"))))


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "comparison.csv",
        [
            "case",
            "noise",
            "count",
            "old_optical",
            "old_single",
            "optical",
            "single",
            "five",
            "max_error_mm",
        ],
        compare(),
    )
    write(
        out / "stress.csv",
        ["case", "offset_um", "survey_bias_um", "count", "optical", "single", "five", "wrong_over_50um"],
        stress(),
    )
    write(
        out / "controller.csv",
        [
            "event",
            "big_endian",
            "station_74",
            "loss_cycle",
            "recovered_cycle",
            "retry_cycles",
            "final_phase",
            "fault",
            "ready",
            "start",
        ],
        process_checks(),
    )
    write(
        out / "tracking.csv",
        ["seed", "case", "station", "event", "scan", "follow", "section", "y_mm", "z_mm", "error_mm"],
        trials(),
    )
    write(
        out / "held_out.csv",
        [
            "seed",
            "event",
            "first",
            "last",
            "prior",
            "tracked_during",
            "next_tracked",
            "observations_until_next",
            "tracked_total",
        ],
        held_out(),
    )
    page(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
