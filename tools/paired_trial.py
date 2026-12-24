"""Simulate paired optical and encoder observations on a moving, deforming workpiece."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from openweld.tracking.edge import parse
from openweld.tracking.moving import read_pass
from openweld.tracking.paired import TICKS, counts, decide, latched, signature
from openweld.tracking.preview import drift, orientations, project
from openweld.tracking.synchronization import LEAD
from tools.contrast_study import trials
from tools.coupled import coupled
from tools.datum_trial import Metrology
from tools.digital_trial import drive, truth
from tools.edge_trial import build, trial
from tools.moving_scan import sample, save, scan
from tools.pilot_cabinet import ROOT, read, write
from tools.sync_trial import capture, challenges, schedule

OUT = ROOT / "docs/results/paired"


class Motion:
    """Linear encoder segments with simultaneous source/sampler readings in model time."""

    def __init__(
        self, seed, ppm, *, velocity=(0.0, 0.0), estimate=(0.0, 0.0), acceleration=0.0, joint="groove"
    ):
        self.joint = joint
        self.frequency = 1000000 + ppm
        self.noise = np.random.default_rng(seed + 29500)
        self.previous = 0
        self.i = 0
        self.velocity = np.asarray(velocity)
        self.estimate = np.asarray(estimate)
        self.acceleration = acceleration
        self.goals = []

    def shot(self, k, left, right):
        # The synthetic interpolator exposes the current planned segment.
        # Neither future optical data nor later segments are consulted.
        cutoff = k * TICKS + TICKS // 2 - LEAD
        source = (cutoff * self.frequency + 500000) // 1000000
        a, b = counts(left), counts(right)
        plan = decide(self.i, k, a, b, source, self.previous)
        tick = (plan.request * 1000000 + self.frequency // 2) // self.frequency + int(
            self.noise.integers(-2, 3)
        )
        self.previous = tick - plan.nominal
        self.i += 1
        return {
            "pair_tick": cutoff,
            "source_tick": source,
            "request": plan.request,
            "tick": tick,
            "counts": latched(a, b, tick - k * TICKS),
        }

    def bind(self, item, frame):
        return dict(
            **item,
            joint=self.joint,
            id=frame["id"],
            tag=frame["id"] % 32,
            run_id=frame["run_id"],
            payload=signature(frame),
        )

    def moved(self, s, follow, t):
        yz = np.array(truth(s, follow))
        if follow:
            yz += self.velocity * t + [0.0, self.acceleration * t * t / 2]
        return yz

    def surface(self, s, h, y, visible):
        if visible:
            if self.joint == "lap":
                return 0.8 * (y >= 0)
            if self.joint == "fillet":
                h = 0.8 * abs(y)
            if self.joint == "corner":
                h = -0.8 * abs(y)
        return h + 0.026 * np.sin(s / 16) * y

    def correct(self, obs, xs):
        if obs["target"] is None:
            return obs
        arrival = np.searchsorted(xs, obs["x_mm"]) / 1000
        target, delta = project(obs, arrival, self.estimate)
        self.goals.append([obs["index"], arrival, *target, *delta])
        return dict(obs, target=target.tolist())

    def record(self, poses, rows, receiver):
        self.rows = rows
        self.review = receiver
        n = rows[-1]["frames"][-1]["after"]["sequence"]
        self.positions = np.array([counts(sample(k, poses[k], receiver.run_id)) for k in range(n + 1)])
        self.positions -= self.positions[0].copy()

    def compare(self, exe, *, unshifted=False):
        exposures = {
            r["tick"] // TICKS: (2500 if unshifted else r["tick"] % TICKS, r["tag"])
            for row in self.rows
            for r in row["receipts"]
        }
        raw = [str(len(self.positions) - 1)]
        for k, pos in enumerate(self.positions[1:]):
            raw.append(" ".join(map(str, (*exposures.get(k, (0, 0)), *pos))))
        log = trial(exe, "trajectory", "\n".join(raw) + "\n")
        data = parse(io.StringIO(log), period_ms=4)
        verify_rows(self.review, data)
        return log


def verify_rows(review, data):
    if not review.pairing:
        raise ValueError("expected paired capture")
    review.finish()
    if data.closing_tick != (review.pairing.last // TICKS + 1) * TICKS:
        raise ValueError("closing time mismatch")
    origin = review.pairing.origin
    for i, (expected, actual) in enumerate(zip(review.pairing.rows, data.rows, strict=True)):
        t, tag, *absolute = expected
        relative = [a - b for a, b in zip(absolute, origin, strict=True)]
        if (t, tag, *relative) != actual:
            raise ValueError(f"unmatched latch {i}")


def historical(seed, velocity):
    t = np.array([-6, -4, -2, 0])
    error = np.random.default_rng(seed + 2000).uniform(-0.0004, 0.0004, (4, 2))
    return np.column_stack([t, t[:, None] * velocity + error]).round(7).tolist()


def score(points):
    err = np.asarray(points)
    return [round(float(np.sqrt(np.mean(err**2))), 7), round(float(np.max(err)), 7)]


def compare_motion(exe, out):
    summary = []
    for seed, ppm in [(41, 100), (888, -100)]:
        m = Motion(seed, -ppm)
        met = Metrology(seed, False)
        ref, _rows = scan(seed, period_ms=4, metrology=met, timing=m)
        scan_log = m.compare(exe)
        for name, velocity, accel in [
            ("stationary", (0, 0), 0),
            ("linear", (0.002, 0.003), 0),
            ("accelerating", (0.002, 0.003), 0.00008),
        ]:
            samples = historical(seed, velocity)
            for compensate in (False, True):
                motion = Motion(
                    seed + 1,
                    ppm,
                    velocity=velocity,
                    estimate=drift(samples) if compensate else (0.0, 0.0),
                    acceleration=accel,
                )
                instrument = Metrology(seed, True)
                result, _ = coupled(
                    seed=seed,
                    reference=ref,
                    big=seed % 2 == 0,
                    period_ms=4,
                    metrology=instrument,
                    timing=motion,
                    station_report=True,
                )
                log = motion.compare(exe)
                pairs = result["timing"]
                _, xs, _ = drive()
                errors = [
                    np.linalg.norm(motion.moved(i, True, np.searchsorted(xs, 143 + i) / 1000) - [y, z])
                    for i, y, z in result["stations"]
                ]
                if len(errors) != 80 or result["fault"]:
                    raise ValueError("station coverage")
                summary.append(
                    [
                        seed,
                        ppm,
                        name,
                        int(compensate),
                        pairs["pairs"],
                        pairs["min_gap_ticks"],
                        pairs["peak_repeat_error_ticks"],
                        *score(errors),
                        result["peak_planner_mm"],
                    ]
                )
                if name == "linear" and compensate and seed == 41:
                    for role, obj, witness, raw in [
                        ("scan", m, met, scan_log),
                        ("follow", motion, instrument, log),
                    ]:
                        save(
                            out / (role + ".jsonl.gz"),
                            obj.rows,
                            role == "follow",
                            period_ms=4,
                            metrology=witness,
                            timing=obj,
                        )
                        (out / (role + ".owlat3f")).write_text(raw)
                        try:
                            obj.compare(exe, unshifted=True)
                        except ValueError as exc:
                            if "ambiguous" not in str(exc):
                                raise
                        else:
                            raise ValueError("missing midpoint rejection")
                    write(
                        out / "orientation.csv",
                        [
                            "section",
                            "station",
                            "x",
                            "y",
                            "z",
                            "nx",
                            "ny",
                            "nz",
                            "tilt_deg",
                            "lead_shift_mm",
                            "dy",
                            "dz",
                        ],
                        orientations(motion.goals, motion.rows),
                    )
                    (out / "drift.json").write_text(json.dumps(samples) + "\n")
    write(
        out / "motion.csv",
        [
            "seed",
            "ppm",
            "case",
            "corrected",
            "pairs",
            "min_gap_ticks",
            "peak_repeat_error_ticks",
            "radial_rms_mm",
            "peak_mm",
            "planner_peak_mm",
        ],
        summary,
    )


def check(folder):
    base = None
    reports = {"simulation_only": True, "machine_release": False}
    for role in ("scan", "follow"):
        base = read_pass(folder / (role + ".jsonl.gz"), base)
        with (folder / (role + ".owlat3f")).open() as stream:
            verify_rows(base, parse(stream, period_ms=4))
        reports[role] = base.finish()["timing"]
    with gzip.open(folder / "follow.jsonl.gz", "rt") as stream:
        next(stream)
        rows = [json.loads(line) for line in stream]
    velocity = drift(json.loads((folder / "drift.json").read_text()))
    _, xs, _ = drive()
    goals = []
    for obs in base.review.records:
        if obs["target"] is not None:
            arrival = np.searchsorted(xs, obs["x_mm"]) / 1000
            target, delta = project(obs, arrival, velocity)
            goals.append([obs["index"], arrival, *target, *delta])
    rebuilt = list(orientations(goals, rows))
    recorded = read(folder / "orientation.csv")
    if len(rebuilt) != len(recorded) or not np.allclose(
        rebuilt, [[float(v) for v in r.values()] for r in recorded], rtol=0, atol=1.0e-7
    ):
        raise ValueError("orientation replay mismatch")
    reports["reviewed_stations"] = len(rebuilt)
    return reports


def joints(exe):
    for joint in ("groove", "lap", "fillet", "corner"):
        model = Motion(41, 100, joint=joint)
        ref, _ = scan(period_ms=4, metrology=Metrology(41, False), timing=model)
        model.compare(exe)
        motion = Motion(42, -100, joint=joint)
        result, _ = coupled(
            reference=ref, period_ms=4, metrology=Metrology(41, True), timing=motion, station_report=True
        )
        motion.compare(exe)
        yield [
            joint,
            len(result["stations"]),
            *result["peak_station_mm"],
            result["peak_follow_mm"],
            result["fault"],
        ]


def inject(row, case):
    if row["station"] != 74:
        return
    receipt = row["receipts"][4]
    frame = row["frames"][4]
    if case == "wrong profile":
        frame["height_um"][0] += 1
    elif case == "lost receipt":
        row["receipts"].pop()
    elif case == "encoder":
        receipt["counts"][2] += 1
    elif case == "tag wrap":
        receipt["id"] -= 32
    elif case == "time":
        receipt["tick"] += 1
    elif case == "stale pair":
        receipt["pair_tick"] -= 1
    elif case == "wrong run":
        receipt["run_id"] = "old"
    elif case == "request":
        receipt["request"] += 2
    elif case == "glare":
        # Optical corruption before receipt generation, not a transfer error.
        for data, record in zip(row["frames"], row["receipts"], strict=True):
            data["height_um"] = [8000] * 601
            record["payload"] = signature(data)
    else:
        raise ValueError("unknown fault")


def faults():
    ref, _ = scan(period_ms=4, metrology=Metrology(41, False), timing=Motion(41, 100))
    for case in (
        "wrong profile",
        "lost receipt",
        "encoder",
        "tag wrap",
        "time",
        "stale pair",
        "wrong run",
        "request",
        "glare",
    ):
        for big in (False, True):

            def perturb(row, case=case):
                inject(row, case)

            result, _ = coupled(
                big=big,
                reference=ref,
                period_ms=4,
                metrology=Metrology(41, True),
                timing=Motion(42, -100),
                perturb=perturb,
            )
            if result["fault"] != 3 or result["frames"] != 74:
                raise ValueError("unexpected tracking fault")
            yield [case, int(big), result["frames"], result["rejection"], result["fault"]]


def changes(exe):
    baseline = read(OUT.parent / "synchronization/stress.csv")
    for row, (case, seed, _, axes, delays) in zip(baseline, challenges(), strict=True):
        if (case, seed) != (row["case"], int(row["variant"])):
            raise ValueError("timing case mismatch")
        shots, result = schedule(axes, delays, resample=True)
        status, _, _ = capture(exe, axes, shots)
        accepted = int(result == "complete" and status == "done")
        yield [case, seed, row["accepted"], accepted, len(shots), result, status]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "trajectory"
        build(exe, full_field=True)
        compare_motion(exe, out)
        write(
            out / "joints.csv",
            ["joint", "stations", "peak_y_mm", "peak_z_mm", "following_mm", "fault"],
            joints(exe),
        )
        write(out / "faults.csv", ["case", "big_endian", "bursts", "rejection", "fault"], faults())
        write(
            out / "timing.csv",
            ["case", "seed", "previous", "accepted", "requests", "planner", "recorder"],
            changes(exe),
        )
    write(
        out / "contrast.csv",
        ["set", "seed", "station", "event", "strict", "prior", "during", "first_after", "total"],
        trials(),
    )
    (out / "report.json").write_text(json.dumps(check(out), indent=2) + "\n")
    page(out)


def page(out):
    data = {
        name: read(out / (name + ".csv"))
        for name in ("motion", "joints", "faults", "orientation", "contrast", "timing")
    }
    html = Path(__file__).with_name("paired.html").read_text()
    (out / "review.html").write_text(html.replace("__DATA__", json.dumps(data, separators=(",", ":"))))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    opt = p.add_mutually_exclusive_group()
    opt.add_argument("--out", type=Path, default=OUT)
    opt.add_argument("--check", type=Path)
    args = p.parse_args()
    if args.check:
        print(json.dumps(check(args.check), indent=2))
    else:
        generate(args.out)
