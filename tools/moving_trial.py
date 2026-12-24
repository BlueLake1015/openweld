"""Variable-feed scanner, four virtual axes and one persistent, isolated IEC instance."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
import subprocess
from pathlib import Path

import numpy as np

from openweld.tracking.moving import MovingReview, read_pass
from tools.digital_trial import drive, truth
from tools.moving_scan import OUT, capture, crossings, header, save, scan
from tools.pilot_cabinet import ROOT, write
from tools.station_trial import line

OPTICAL = ("missing", "late", "counter", "skew", "tack", "blind", "seam")
CASES = {
    "normal": 0,
    **{c: 3 for c in OPTICAL},
    "gas": 2,
    "link": 1,
    "job": 4,
    "heartbeat": 1,
    "early-next": 15,
    "held-next": 15,
    "gap-job": 4,
    "gap-link": 1,
    "gap-start": 15,
}


def inject(row, case, start):
    frames = row["frames"]
    if case == "missing":
        frames.pop()
    elif case == "late":
        row["ready_ns"] = (start + 101) * 1_000_000
    elif case == "counter":
        frames[1]["id"] += 1
    elif case == "skew":
        frames[3]["after"]["counts"]["Y2"] += 100
    elif case == "tack":
        frames[2]["height_um"] = [0] * 270 + [600] * 61 + [0] * 270
    elif case in ("blind", "seam"):
        for frame in frames:
            frame["height_um"] = None if case == "blind" else [0] * 601


def interpolate(x, records):
    """No forecast targets. Cross the intentional gap only after both boundaries arrive."""
    if x < 95:
        return 290.0, 100.0
    if x < 147:
        a = b = 4
        u = 0
    elif 185 <= x < 193:
        a, b = 42, 50
        u = (x - 185) / 8
    elif x >= 233:
        a = b = 90
        u = 0
    else:
        a = math.floor(x) - 143
        b = a + 1
        u = x - 143 - a
    if b >= len(records):
        raise ValueError("unavailable target")
    p, q = records[a]["target"], records[b]["target"]
    if p is None or q is None:
        raise ValueError("missing endpoint")
    blend = min(1.0, (x - 95.0) / 30.0)
    lift = math.sin(math.pi * u) ** 2 if a == 42 else 0
    return (
        290 + blend * (p[0] + u * (q[0] - p[0]) - 290),
        100 + blend * (p[1] + u * (q[1] - p[1]) - 100) + lift,
    )


def run(
    case="normal",
    seed=41,
    big=False,
    job=427,
    reference=None,
    *,
    planner=None,
    network=None,
    acquisition_test=False,
    period_ms=2,
    station_report=False,
    metrology=None,
    timing=None,
):
    if (
        case not in CASES
        and not (case == "jitter" and network is not None)
        or type(big) != bool
        or type(job) != int
        or not 1 <= job <= 1000
        or type(seed) != int
        or not 0 <= seed <= 999999
    ):
        raise ValueError("unexpected simulation")
    if timing is not None and reference is None:
        raise ValueError("paired reference required")
    if reference is None:
        reference, _ = scan(seed, period_ms=period_ms)
    baseline = reference.finish()["observations"]
    segments = reference.finish()["segments"]
    edges = [p[0] for s in segments for p in (s[0], s[-1])]
    if edges != [147, 185, 193, 233]:
        raise ValueError("unexpected reference boundaries")
    rng = np.random.default_rng(seed + 10000)
    follower = MovingReview(header(True, period_ms, metrology, timing), reference)
    records = follower.review.records
    planned = records if timing is None else []
    _, xs, _ = drive()
    triggers = crossings(xs).tolist()
    begin, stop, resume, end = [
        (int(np.searchsorted(xs, e)) + (9 if i % 2 == 0 else 0)) // 10 for i, e in enumerate(edges)
    ]
    advance = stop + 50
    poses, rows, trace, phases = [], [], [], []
    last = int(np.searchsorted(xs, 237))
    l = r = 290.0
    z = 100.0
    rejection = ""
    pending = None
    fault = phase = 0
    peak = 0.0
    peer_case = case.removeprefix("gap-")
    with subprocess.Popen(
        [ROOT / "build/process/peer", "moving-" + peer_case],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as peer:
        print(job, int(big), file=peer.stdin, flush=True)

        def cycle(c, valid, request, finish, advance, bad):
            print(
                c,
                int(valid),
                int(request),
                int(finish),
                int(advance),
                int(bad),
                file=peer.stdin,
                flush=True,
            )
            return list(map(int, line(peer)))

        def snapshot():
            return [
                tick,
                round(x, 6),
                left,
                right,
                height,
                len(records),
                phase,
                fault,
                round(yy, 6),
                round(zz, 6),
            ]

        for tick in range(last + 1):
            x = min(237.0, float(xs[tick]))
            poses.append((x, l, r, z))
            i = len(records)
            if not rejection and i < 95 and tick == triggers[i] + 4 * period_ms + 1:
                pending = capture(i, triggers[i], poses, rng, True, period_ms, metrology, timing)
                if network is not None:
                    network(pending)
                if i == 74 and not (case == "late" and network is not None):
                    inject(pending, case, triggers[i])
            if pending is not None and not rejection:
                if tick - triggers[i] > 100:
                    rejection = "no complete burst by deadline"
                elif tick * 1_000_000 >= pending["ready_ns"]:
                    try:
                        observation = follower.push(pending)
                        if timing is not None:
                            planned.append(timing.correct(observation, xs))
                    except ValueError as exc:
                        if not acquisition_test and (case not in OPTICAL or i != 74):
                            raise
                        rejection = str(exc)
                    rows.append(pending)
                    pending = None
            yy, zz = interpolate(x, planned)
            if planner is not None:
                yy, zz = planner(tick, interpolate(x, baseline), (yy, zz))
            left, right, height = round(l, 3), round(r, 3), round(z, 3)

            if tick % 10 == 0:
                c = tick // 10
                bad = c >= (
                    advance + 10 if case.startswith("gap-") else (resume if big else begin) + 100
                )
                request = c in (begin - 26, resume - 26) or (case == "gap-start" and c == advance + 1)
                next_section = (
                    c == advance
                    or (case == "early-next" and c == begin + 20)
                    or (case == "held-next" and c == advance + 1)
                )
                state = cycle(c, not rejection, request, c in (stop, end), next_section, bad)
                phase, fault, ready, start = state[:4]
                if not phases or phase != phases[-1][1]:
                    phases.append([tick, *state])
                if tick % 50 == 0 or fault or phases[-1][0] == tick:
                    trace.append(snapshot())
                if fault:
                    if phase != 90 or ready or start:
                        raise ValueError("fault outputs")
                    for n in range(1, 101):
                        if cycle(c + n, True, True, False, True, False)[:4] != [90, fault, 0, 0]:
                            raise ValueError("fault latch lost")
                    break
                if (phase == 30) != (begin <= c < stop or resume <= c < end):
                    raise ValueError("unexpected active interval")
            if tick == last and trace[-1][0] != tick:
                trace.append(snapshot())
            if phase == 30:
                if not (147 <= x <= 185 or 193 <= x <= 233):
                    raise ValueError("active outside section")
                peak = max(peak, abs(left - yy), abs(right - yy), abs(height - zz))
            l += (yy - l) * 0.1175031
            r += (yy - r) * 0.07403892
            z += (zz - z) * 0.09516258
        peer.stdin.close()
        if peer.wait(timeout=3):
            raise RuntimeError("incomplete peer replay")
    if (
        fault != (3 if acquisition_test else CASES.get(case, 0))
        or bool(rejection) != (acquisition_test or case in OPTICAL)
        or peak > 0.05
        or (not fault and (phase != 50 or tick != last or ready or start))
    ):
        raise ValueError((case, fault, phases, rejection, peak))
    report = {
        "machine_release": False,
        "simulation_only": True,
        "case": case,
        "job": job,
        "seed": seed,
        "big_endian": big,
        "fault": fault,
        "rejection": rejection,
        "phases": phases,
        "frames": len(records),
        "section_sizes": [len(s) for s in segments],
        "elapsed_ms": tick,
        "peak_follow_mm": round(peak, 6),
    }
    if not fault:
        review = follower.finish()
        if "datum" in review:
            report["datum"] = review["datum"]
        if timing is not None:
            timing.record(poses, rows, follower)
            report["timing"] = review["timing"]

        def expected(j):
            if timing is None:
                return truth(j, True)
            return timing.moved(j, True, np.searchsorted(xs, 143 + j) / 1000)

        errors = []
        for rec in planned:
            if rec["target"] is not None:
                j = rec["index"]
                errors.append(np.subtract(rec["target"], expected(j)))
        p = np.array(poses)
        checkpoints = [r["x_mm"] for r in records if r["target"] is not None]
        actual = np.column_stack(
            [np.interp(checkpoints, p[:, 0], v) for v in ((p[:, 1] + p[:, 2]) / 2, p[:, 3])]
        )
        err = actual - np.array([expected(x - 143) for x in checkpoints])
        if station_report:
            report["stations"] = [
                [int(x - 143), *np.round(yz, 7).tolist()]
                for x, yz in zip(checkpoints, actual, strict=True)
            ]
        report.update(
            peak_target_mm=np.abs(errors).max(axis=0).round(6).tolist(),
            peak_station_mm=abs(err).max(axis=0).round(6).tolist(),
            max_burst_span_mm=round(max(r["span_mm"] for r in records), 6),
        )
    return report, trace, rows


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    reference, base = scan()
    save(out / "scan.jsonl.gz", base, False)
    results = []
    for big in (False, True):
        for case in CASES:
            result, trace, rows = run(case, big=big, reference=reference)
            results.append(result)
            print(case, big, result["fault"], result["rejection"], flush=True)
            if not big and case == "normal":
                save(out / "follow.jsonl.gz", rows, True)
                copy = read_pass(out / "follow.jsonl.gz", read_pass(out / "scan.jsonl.gz"))
                if [len(s) for s in copy.finish()["segments"]] != [39, 41]:
                    raise ValueError("replay mismatch")
                write(
                    out / "motion.csv",
                    ["tick_ms", "x", "y1", "y2", "z", "bursts", "phase", "fault", "cmd_y", "cmd_z"],
                    trace,
                )
    (out / "runs.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
