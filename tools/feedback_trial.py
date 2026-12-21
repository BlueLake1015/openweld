"""Two-way simulated scanner, LinuxCNC offset planner, and independent Y plant."""

import argparse
import csv
import json
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np

from openweld.tracking.gantry import Frame, plan
from openweld.tracking.pilot import profile, staged_targets
from tools.pilot_trial import CAL, SETUP, cloud

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "build/motion/feedback"
FAULTS = {
    "x-stall": 2,
    "y-stall": 24,
    "no-encoder": 20,
    "stale": 20,
    "external-stop": 23,
    "limit": 8,
    "profile-loss": 1,
}


def groove(x):
    return 290 + 0.55 * np.sin(2 * np.pi * (x - 143) / 94)


def moved(x):
    return groove(x) + 0.8 * np.sin(np.pi * (x - 143) / 94) ** 2


def prescan(setup):
    def records():
        for i in range(setup.stations):
            t = i * setup.period
            z = profile(cloud(i, groove(setup.x(i)) - 290), setup, CAL)
            yield Frame(t, t + 0.04, setup.x(i) - setup.lead_mm, 290, z)

    return plan(setup, records())


class Stopped(Exception):
    """Simulation stopped on injected fault."""


def trial(lead, baseline, mode="normal", exe=EXE):
    if mode not in ("normal", "open", *FAULTS) or lead not in (30, 60):
        raise ValueError("unsupported experiment")
    setup = replace(SETUP, lead_mm=lead)
    path = []
    captures = []

    def consume(channel):
        for line in channel:
            tag, *items = line.split()
            if tag == "trace":
                path.append(list(map(float, items)))
            elif tag == "stop":
                raise Stopped(*map(int, items))
            elif tag in ("done", "capture"):
                return tag, items
            else:
                raise ValueError("invalid plant event")
        raise ValueError("plant ended before completion")

    with subprocess.Popen([exe, mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:

        def send(s):
            print(s, file=proc.stdin, flush=True)

        def records():
            for i in range(setup.stations):
                tag, fields = consume(proc.stdout)
                if tag != "capture" or int(fields[0]) != i:
                    raise ValueError("missing exposure")
                tick, ex, ey, true_x, true_y = map(float, fields[1:])
                t = tick / 1000
                # Generate what the sensor would see from its current carriage position.
                sample = cloud(i, moved(true_x + lead) - true_y)
                captures.append((ex, ey))
                yield Frame(t, t + 0.04, ex, ey, profile(sample, setup, CAL))

        try:
            send(" ".join(map(str, [lead, *baseline])))
            for i, row in enumerate(staged_targets(setup, baseline, records())):
                delta = 0.0 if mode == "open" else row["correction_mm"]
                send(f"{i} 40 {delta}")
            tag, items = consume(proc.stdout)
            if tag != "done" or int(items[1]) != 95 or mode in FAULTS:
                raise ValueError("unexpected pass result")
            result = {
                "case": mode,
                "lead_mm": lead,
                "simulation_only": True,
                "captures": len(captures),
                "peak_encoder_following_mm": float(items[2]),
            }
        except Stopped as exc:
            tick, inject, code, ack, counts = exc.args
            if FAULTS.get(mode) != code:
                raise ValueError(f"{mode} stopped on unexpected fault {code} at {tick}") from exc
            result = {
                "case": mode,
                "lead_mm": lead,
                "simulation_only": True,
                "stop_request": True,
                "tick": tick,
                "injection_tick": inject,
                "detection_ms": tick - inject,
                "fault": code,
                "acknowledged": ack,
                "held_counts": counts,
            }
        finally:
            proc.stdin.close()
        if proc.wait(timeout=5):
            raise ValueError("plant process failed")
    if mode not in FAULTS:
        trace = np.array(path)
        x = trace[:, 1]
        error = trace[:, 4] - moved(x)
        result.update(
            samples=len(path),
            rms_seam_error_mm=float(np.sqrt(np.mean(error**2))),
            peak_seam_error_mm=float(np.max(np.abs(error))),
            last_exposure_y_mm=captures[-1][1],
            peak_encoder_displacement_from_nominal_path_mm=float(
                max(abs(ey - np.interp(ex, np.arange(143, 238), baseline)) for ex, ey in captures)
            ),
        )
    return result, path


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for lead in (30, 60):
        baseline = prescan(replace(SETUP, lead_mm=lead))
        for mode in ("open", "normal", *FAULTS):
            result, rows = trial(lead, baseline, mode)
            print(result, flush=True)
            results.append(result)
            if mode == "normal":
                with (out / f"trace-{lead}.csv").open("w") as f:
                    writer = csv.writer(f, lineterminator="\n")
                    writer.writerow(
                        [
                            "tick_ms",
                            "command_x_mm",
                            "encoder_x_mm",
                            "command_y_mm",
                            "plant_y_mm",
                            "encoder_y_mm",
                            "accepted",
                        ]
                    )
                    writer.writerows(rows)
    (out / "results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    run(parser.parse_args().out)
