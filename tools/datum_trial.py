"""Rehearse shared encoder offsets against a separate simulated carriage measurement."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from functools import partial
from pathlib import Path

import numpy as np

from openweld.tracking.datum import CHANNELS
from openweld.tracking.moving import read_pass
from tools.bias_trial import bias, survey
from tools.coupled import coupled
from tools.digital_trial import truth
from tools.moving_scan import header, sample, save, scan
from tools.pilot_cabinet import read, write
from tools.station_errors import compare
from tools.trace_trial import OUT as PREVIOUS

OUT = PREVIOUS.parent / "datum"


class Metrology:
    """A second synthetic instrument observes carriage poses, never a seam or profile."""

    def __init__(self, seed, follow, dy=0, dz=0, *, witness_shift=0):
        self.rng = np.random.default_rng(seed + (30000 if follow else 20000))
        self.witness_shift = witness_shift
        survey = header(follow, 4)["survey"]
        self.identity = {k: survey[k] for k in ("serial", "run_id", "clock")}
        self.identity["run_id"] += f"-{seed}-{dy}-{dz}-{witness_shift}"
        self.identity.update(
            role="follow" if follow else "scan",
            instrument="SYNTHETIC-METROLOGY",
            fixture="SYNTHETIC-T30",
        )
        # Three fit sites followed by two held-out checks, in the same work frame.
        readings = []
        for y, z in [(287, 98.4), (290, 100), (293, 103), (288, 101.5), (292, 99)]:
            counts = sample(0, (160, y, y, z), survey["run_id"])["counts"]
            counts.pop("X")
            counts["Y1"] += dy
            counts["Y2"] -= dy
            counts["Z"] += dz
            readings.append({"valid": True, "counts": counts, "position_mm": self.measure((y, y, z))})
        self.datum = dict(**self.identity, fit=readings[:3], check=readings[3:])

    def measure(self, pose):
        noise = self.rng.integers(-15, 16, 3) * 0.0001
        shift = self.witness_shift * 0.001
        values = (np.array(pose) + noise + [shift, shift, 0]).round(5).tolist()
        return dict(zip(CHANNELS, values, strict=True))

    def observe(self, exposure, t, pose):
        return dict(
            **self.identity,
            valid=True,
            id=exposure,
            capture_ns=t,
            ready_ns=t + 1000000,
            position_mm=self.measure(pose),
        )


def reference(seed, dy, dz, witness_shift=0):
    model = Metrology(seed, False, dy, dz, witness_shift=witness_shift)
    ref, rows = scan(seed, period_ms=4, metrology=model, observation_model=partial(bias, dy=dy, dz=dz))
    return model, ref, rows


def exercise(seed, dy, dz, *, out=None, witness_shift=0):
    model, ref, raw = reference(seed, dy, dz, witness_shift)
    follow = Metrology(seed, True, dy, dz, witness_shift=witness_shift)
    rows = []

    def inject(row):
        bias(row, dy, dz)
        if out is not None:
            rows.append(row)

    run, _ = coupled(
        seed=seed,
        period_ms=4,
        big=seed % 2 == 0,
        reference=ref,
        metrology=follow,
        observation_model=inject,
        station_report=True,
    )
    if run["fault"] or run["section_sizes"] != [39, 41]:
        raise ValueError("unexpected rejection")
    if out is not None:
        save(out / "scan.jsonl.gz", raw, False, period_ms=4, metrology=model)
        save(out / "follow.jsonl.gz", rows, True, period_ms=4, metrology=follow)
        check = read_pass(out / "follow.jsonl.gz", read_pass(out / "scan.jsonl.gz")).finish()
        if check["datum"] != run["datum"]:
            raise ValueError("witness replay mismatch")
    offline = ref.finish()
    for mode, data, readings in [
        ("offline", offline["datum"], {r["index"]: r["target"] for r in offline["observations"]}),
        ("online", run["datum"], {i: [y, z] for i, y, z in run["stations"]}),
    ]:
        expected = {i: truth(i, mode == "online") for i in range(95) if 4 <= i <= 42 or 50 <= i <= 90}
        result = compare(survey("synthetic", expected), survey("synthetic", readings))
        if result["matched"] != 80 or result["spurious"]:
            raise ValueError("endpoint mismatch")
        stats = result["matched_error"]
        yield [
            seed,
            mode,
            dy,
            dz,
            witness_shift,
            *[round(x, 7) for x in data["subtracted_yz_mm"]],
            *[round(data[k + "_peak_mm"], 7) for k in ("fit", "check", "exposure")],
            result["matched"],
            stats["rms_mm"],
            stats["peak_mm"],
        ]


def faults():
    _, ref, _ = reference(41, 0, 0)
    for name in (
        "early-offset",
        "ramp",
        "shared-y",
        "z",
        "lost",
        "late",
        "wrong-run",
        "wrong-id",
        "stale",
        "skew",
    ):

        def perturb(row, case=name):
            i = row["station"]
            if case == "early-offset":
                bias(row, 100, 0)
            elif case == "ramp":
                bias(row, i // 3, 0)
            elif i == 74:
                f = row["frames"][-1]
                w = f["witness"]
                if case == "shared-y":
                    bias(row, 30, 0)
                elif case == "z":
                    bias(row, 0, -30)
                elif case == "lost":
                    del f["witness"]
                elif case == "late":
                    w["ready_ns"] = row["ready_ns"] + 1
                elif case == "wrong-run":
                    w["run_id"] = "scan"
                elif case == "wrong-id":
                    w["id"] -= 1
                elif case == "stale":
                    w["capture_ns"] -= 1
                elif case == "skew":
                    f["after"]["counts"]["Y2"] += 100

        for big in (False, True):
            run, _ = coupled(
                seed=41,
                reference=ref,
                period_ms=4,
                big=big,
                metrology=Metrology(41, True),
                perturb=perturb,
            )
            if run["fault"] != 3 or not run["rejection"]:
                raise ValueError("missed injected fault")
            yield [
                name,
                int(big),
                run["frames"],
                run["elapsed_ms"],
                run["phases"][-2][1],
                run["fault"],
                run["rejection"],
            ]


def repeated():
    _, ref, _ = reference(41, 0, 0)
    for index, old in enumerate(read(PREVIOUS / "repeated.csv")):
        seed, dy = 1200 + index, index * 5
        model = Metrology(seed, True, dy, 0)
        run, _ = coupled(
            seed=seed,
            reference=ref,
            big=bool(index % 2),
            period_ms=4,
            metrology=model,
            observation_model=partial(bias, dy=dy, dz=0),
        )
        if run["fault"] or int(old["pass"]) != index or int(old["injected_y_um"]) != dy:
            raise ValueError("unexpected pass")
        yield [
            index,
            dy,
            round(run["datum"]["subtracted_yz_mm"][0], 7),
            old["peak_y_mm"],
            *run["peak_station_mm"],
            run["peak_follow_mm"],
        ]


def page(out):
    data = {key: read(out / (key + ".csv")) for key in ("correction", "repeated", "faults")}
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    template = Path(__file__).with_name("datum.html").read_text()
    (out / "review.html").write_text(template.replace("__DATA__", payload))


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    baseline = {
        (int(r["seed"]), r["mode"], int(r["injected_y_um"]), int(r["injected_z_um"])): r["rms_mm"]
        for r in read(PREVIOUS / "bias.csv")
    }
    for seed in (41, 217):
        for dy, dz in ((0, 0), (100, 0), (-100, 0), (0, 100), (0, -100), (150, -100)):
            for row in exercise(seed, dy, dz, out=out if (seed, dy, dz) == (41, 100, 0) else None):
                records.append([*row, baseline[tuple(row[:4])]])
    for seed, dy, dz, shift in [(802, -72, 131, 0), (945, 123, -57, 0), (41, 100, 0, 100)]:
        for row in exercise(seed, dy, dz, witness_shift=shift):
            records.append([*row, baseline[tuple(row[:4])] if shift else ""])
    write(
        out / "correction.csv",
        [
            "seed",
            "mode",
            "injected_y_um",
            "injected_z_um",
            "witness_bias_y_um",
            "applied_y_mm",
            "applied_z_mm",
            "fit_peak_mm",
            "check_peak_mm",
            "witness_peak_mm",
            "stations",
            "rms_mm",
            "peak_mm",
            "previous_rms_mm",
        ],
        records,
    )
    write(
        out / "faults.csv",
        [
            "fault",
            "big_endian",
            "accepted_bursts",
            "elapsed_ms",
            "preceding_phase",
            "plc_fault",
            "rejection",
        ],
        list(faults()),
    )
    write(
        out / "repeated.csv",
        [
            "pass",
            "injected_y_um",
            "applied_y_mm",
            "previous_peak_y_mm",
            "peak_y_mm",
            "peak_z_mm",
            "peak_internal_follow_mm",
        ],
        list(repeated()),
    )
    page(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
