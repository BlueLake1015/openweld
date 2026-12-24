"""Review extra model evidence on the simulated 250 Hz stream."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from openweld.tracking.forecast import forecast, predict_layer, rotary
from tools.clearance_trial import (
    Blocked,
    fixtures,
    inspect_route,
    minimum,
    propose,
    routes,
)
from tools.paired_trial import OUT as PAIRED
from tools.paired_trial import (
    Metrology,
    Motion,
    build,
    coupled,
    drive,
    historical,
    scan,
    score,
)
from tools.production import export, read

OUT = PAIRED.parent / "adaptive"


class Adaptive(Motion):
    def correct(self, obs, xs):
        if obs["target"] is None:
            return obs
        arrival = np.searchsorted(xs, obs["x_mm"]) / 1000
        target, delta = forecast(obs, arrival, self.history, self.samples[: int(obs["capture_s"])])
        self.goals.append([obs["index"], arrival, *target, *delta])
        return dict(obs, target=target.tolist())


def passes(exe):
    _, xs, _ = drive()
    previous = read(PAIRED / "motion.csv")
    velocity = [0.002, 0.003]
    for seed, ppm in [(41, 100), (888, -100)]:
        m = Motion(seed, -ppm)
        ref, _ = scan(seed, period_ms=4, metrology=Metrology(seed, False), timing=m)
        m.compare(exe)
        for name, accel in [("linear", 0), ("accelerating", 0.00008), ("decelerating", -0.00008)]:
            run = Adaptive(seed + 1, ppm, velocity=velocity, acceleration=accel)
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
            baseline = next(
                (
                    r["radial_rms_mm"]
                    for r in previous
                    if r["seed"] == str(seed) and r["case"] == name and r["corrected"] == "1"
                ),
                "",
            )
            yield [seed, name, baseline, *score(errors), len(errors), result["timing"]["pairs"]]


def layer_cases():
    fixture = fixtures()
    for mode, route in routes():
        for kind, peak in [
            ("level", 0),
            ("growing", 0.18),
            ("falling", -0.15),
            ("unexpected", 0.18),
            ("spike", 0.18),
        ]:
            wave = np.sin(np.linspace(0, np.pi, 78)) ** 2
            heights = np.cumsum([1 + peak * wave, 1 + peak * wave, 1 + peak * wave], axis=0)
            if kind == "unexpected":
                heights[-1] += 0.85 * wave
            if kind == "spike":
                heights[0, 16] += 0.4
            observations = heights[:2] + np.random.default_rng(411).uniform(-0.025, 0.025, (2, 78))
            for method in ("fixed", "survey"):
                forecasts = np.repeat([1.0, 2.0, 3.0], 78).reshape(3, 78)
                try:
                    if method == "survey":
                        for j in (1, 2):
                            forecasts[j] = predict_layer(
                                observations[j - 2] if j == 2 else np.zeros(78), observations[j - 1]
                            )
                    adjusted, _ = propose(route, forecasts.ravel(), fixture)
                    gap = minimum(inspect_route(adjusted, heights.ravel(), fixture))["gap"]
                    yield [
                        mode,
                        kind,
                        method,
                        round(float(np.max(abs(forecasts - heights))), 5),
                        gap,
                        "shortfall" if gap < 0.5 else "model only",
                    ]
                except (Blocked, ValueError) as e:
                    if str(e) not in {
                        "unexpected layer change",
                        "isolated crown",
                        "tracking lift",
                        "independent clearance",
                    }:
                        raise
                    yield [mode, kind, method, "", "", str(e)]


def rotation():
    _, xs, _ = drive()
    prior = None
    for r in read(PAIRED / "orientation.csv"):
        n = [float(r[k]) for k in ("nx", "ny", "nz")]
        time = np.searchsorted(xs, float(r["x"])) / 1000
        angles, shift = rotary(n)
        speed = ""
        if prior and prior[0] == r["section"]:
            speed = round(float(np.max(abs(angles - prior[1])) / (time - prior[2])), 6)
        prior = r["section"], angles, time
        yield [
            r["section"],
            r["station"],
            time,
            *np.round(angles, 6),
            *np.round(shift, 6),
            speed,
            "HOLD",
        ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "trajectory"
        build(exe, full_field=True)
        export(
            out, "motion", "seed case linear_rms_mm adaptive_rms_mm peak_mm stations frames", passes(exe)
        )
    export(
        out, "layers", "mode shape method max_prediction_error_mm checked_gap_mm result", layer_cases()
    )
    export(
        out,
        "rotary",
        "section station arrival_s roll_deg pitch_deg dx_mm dy_mm dz_mm peak_axis_deg_s release",
        rotation(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
