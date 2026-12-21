"""Synthetic sensor with spatial lead and an ideal carriage. No machine commands."""

import gzip
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

import numpy as np

from ._weldscan.synthetic import make_profile
from .cli import plan_record, read_frames, read_plan, report, write
from .gantry import Frame, Setup, plan, replay


def simulated_frame(setup, rng, i, carriage_y, seam_y, severity):
    index = setup.center_index + (seam_y - carriage_y - setup.sensor_y_mm) / setup.mm_per_index
    if setup.sensor == "groove":
        values, _ = make_profile(
            rng,
            severity,
            geometry={
                "left": index - 425,
                "width": 850,
                "root": index,
                "depth": 150,
            },
        )
    else:
        # Illustrative contrast only. A truly invisible joint has no usable signal.
        values = 0.75 - 0.5 * np.exp(-0.5 * ((np.arange(2048) - index) / 2) ** 2)
        values += rng.normal(0, 0.01, values.size)
    data = [round(v, 6) if np.isfinite(v) else None for v in values.tolist()]
    t = i * setup.period
    return Frame(t, t + 0.04, setup.x(i) - setup.lead_mm, carriage_y, data)


def record(path, frames):
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for frame in frames:
            f.write(json.dumps(asdict(frame), allow_nan=False, separators=(",", ":")) + "\n")
            yield frame


def errors(rows, truth):
    delta = np.asarray([row["y_mm"] for row in rows]) - truth
    return {"rms_mm": float(np.sqrt(np.mean(delta**2))), "peak_mm": float(np.max(np.abs(delta)))}


def experiment(out, sensor, seed, severity, burst=1):
    if out.exists():
        raise FileExistsError(f"{out} already exists. Choose a new directory.")
    if sensor == "contrast" and severity:
        raise ValueError("--reflections requires groove mode")
    cfg = Setup(
        sensor=sensor,
        x_start_mm=143,
        y_nominal_mm=290,
        z_mm=100,
        stations=95,
        spacing_mm=1,
        speed_mm_s=3,
        lead_mm=4,
        center_index=1024,
        mm_per_index=0.025,
        sensor_y_mm=0,
    )
    rng = np.random.default_rng(seed)
    phase = np.linspace(0, 2 * np.pi, cfg.stations)
    original = cfg.y_nominal_mm + 1.5 * np.sin(phase)
    shifted = original + 0.8 * np.sin(phase / 2) ** 2
    out.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a complete experiment. A failed scan never leaves a usable plan.
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        write(folder / "setup.json", asdict(cfg))
        scan = (simulated_frame(cfg, rng, i, cfg.y_nominal_mm, y, 0) for i, y in enumerate(original))
        ys = plan(cfg, record(folder / "scan.jsonl.gz", scan))
        write(folder / "plan.json", plan_record(cfg, ys))
        setup, ys = read_plan(folder / "plan.json")
        baseline = list(replay(setup, ys))
        corrected = []

        def exposures():
            lead = int(setup.lead_mm / setup.spacing_mm)
            for i, y in enumerate(shifted):
                # Before the first target the carriage is on the nominal centreline.
                # Afterwards only the already executed station can affect a capture.
                actual = corrected[i - lead]["y_mm"] if i >= lead else setup.y_nominal_mm
                frame = simulated_frame(setup, rng, i, actual, y, severity)
                if burst > 1:
                    frame = Frame(
                        frame.capture_s,
                        frame.received_s,
                        frame.x_mm,
                        actual,
                        [frame.profile]
                        + [
                            simulated_frame(setup, rng, i, actual, y, severity).profile
                            for _ in range(burst - 1)
                        ],
                    )
                yield frame

        live = folder / "online.jsonl.gz"
        for row in replay(setup, ys, record(live, exposures())):
            corrected.append(row)  # noqa: PERF402 - exposures reads this history as we advance
        if corrected != list(replay(setup, ys, read_frames(live))):
            raise RuntimeError("recorded correction replay diverged")
        write(folder / "offline.json", report(baseline, False))
        write(folder / "corrected.json", report(corrected, True))
        result = {
            "simulation_only": True,
            "sensor": sensor,
            "seed": seed,
            "reflections": severity,
            "burst": burst,
            "stations": setup.stations,
            "prescan": errors(baseline, original),
            "offline": errors(baseline, shifted),
            "corrected": errors(corrected, shifted),
        }
        write(folder / "results.json", result)
        folder.rename(out)
    return result
