"""OpenWeld command line.

    openweld plan      JOB.yaml                 check the job without moving anything
    openweld simulate  JOB.yaml [--mode ...]    run the whole sequence on the simulated gantry
    openweld config    --out DIR [--hardware]   write the LinuxCNC configuration
    openweld run       JOB.yaml                 real gantry (not available yet)
    openweld scanner   check|record|replay      laser scanner, real or simulated
    openweld track     ...                      older recordings and calibration tools
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from .machine import DEFAULT


def _load(path):
    from .job import load_job

    try:
        return load_job(path)
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as e:
        raise SystemExit(f"ERROR: {path}: {e}") from None


def cmd_plan(a) -> int:
    job, m = _load(a.job)
    w = job.wps
    print(f"{job.name} on {m.name}\n{w.name}\n{w.process}, {w.wire}, {w.gas}")
    print(f"Groove {w.groove.width_mm:.1f} mm wide, {w.groove.depth_mm:.1f} mm deep. Passes fill {w.fill() * 100:.0f} %.")
    for p in w.passes:
        print(f"  {p.name}: {p.current_a:.0f} A, {p.voltage_v} V, {p.travel_speed_mm_s} mm/s, {w.heat_input_j_mm(p):.0f} J/mm")
    problems = w.check()
    for s in job.seams:
        low = s.start[0] - m.scanner.lead_mm - 3
        print(f"  {s.name}: X {s.start[0]:.0f} to {s.end[0]:.0f} mm, scan starts at X {low:.0f}")
        if low < m.axes["X"].min or s.end[0] > m.axes["X"].max:
            problems.append(f"ERROR: {s.name}: outside the machine travel")
    if m.unconfirmed():
        problems.append(f"WARN: not measured on the real machine: {', '.join(m.unconfirmed())}. Simulation only.")
    for p in problems:
        print(p)
    bad = any(p.startswith("ERROR") for p in problems)
    print("PLAN HAS ERRORS" if bad else "PLAN OK")
    return int(bad)


def _simulate_fast(a, plate: dict, faults: list) -> tuple[dict, dict]:
    from .sim.cell import SimCell, plate_for

    job, machine = _load(a.job)
    job.live_tracking = not a.no_live
    with SimCell(machine, job, a.mode, plate_for(job, job.seams[0], **plate), a.seed) as cell:
        for kind, at in faults:
            cell.fail(kind, at)
        r = cell.run()
        return json.loads(r.to_json()), cell.torch_error()


def _simulate_linuxcnc(a, plate: dict, faults: list) -> tuple[dict, dict]:
    from .sim.linuxcnc import run

    print("Running on LinuxCNC in real time. A 100 mm job takes about three minutes.", flush=True)
    spec = {"job": a.job, "mode": a.mode, "seed": a.seed, "plate": plate, "faults": faults}
    try:
        r = run({**spec, "options": {"live_tracking": not a.no_live}}, timeout=900)
    except RuntimeError as e:
        raise SystemExit(f"ERROR: {e}") from None
    return r["result"], r["error"]


def cmd_simulate(a) -> int:
    from .sim.cell import FAULT_KINDS

    job, _ = _load(a.job)
    s = job.seams[0]
    plate = {
        "y": s.start[1] + a.offset_y, "z": s.start[2] + a.offset_z,
        "shift": (a.shift_y, a.shift_z), "heat": (a.heat_y, a.heat_z),
    }  # fmt: skip
    faults = []
    for f in a.fault or []:
        kind, _, at = f.partition("@")
        try:
            faults.append((kind, float(at or 0)))
        except ValueError:
            raise SystemExit(f"ERROR: --fault {f}: expected KIND@MM") from None
        if kind not in FAULT_KINDS:
            raise SystemExit(f"ERROR: unknown fault {kind}. Use one of {', '.join(FAULT_KINDS)}")
    r, errors = (_simulate_linuxcnc if a.controller == "linuxcnc" else _simulate_fast)(a, plate, faults)
    print(f"{r['job']} [{r['mode']}] {'OK' if r['success'] else 'STOPPED ' + r['fault'] + ' ' + r['detail']}, {r['cycle_time_s']:.0f} s")
    for seam in r["seams"]:
        print(f"  {seam['name']}: {seam['scan_readings']} scan readings, touch difference {seam['touch_error_mm']} mm")
        for p in seam["passes"]:
            line = f"  {p['name']}: {'done' if p['completed'] else 'not finished'}"
            if p["tracked"] and p["completed"]:
                y, z = p["max_correction_mm"]
                line += f", corrections up to {y:.2f} and {z:.2f} mm, {sum(p['rejected'].values())} readings ignored"
            if e := errors.get(p["name"]):
                line += f", torch error {e['side_rms']:.2f} mm sideways and {e['height_rms']:.2f} mm in height (RMS)"
            print(line)
    if a.log:
        Path(a.log).write_text(json.dumps(r, indent=1))
    return 0 if r["success"] else 2


def cmd_config(a) -> int:
    from .io.linuxcnc_config import write
    from .machine import load_machine

    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"ERROR: {out} is not empty")
    try:
        path = write(load_machine(a.machine), out, "axis", a.hardware)
    except ValueError as e:
        raise SystemExit(f"ERROR: {e}") from None
    print(f"{path}" + ("\nPROVISIONAL: the card settings have never run on hardware." if a.hardware else ""))
    return 0


def cmd_run(a) -> int:
    _, machine = _load(a.job)
    print("ERROR: the real scanner has no driver yet, so a job cannot run on the real gantry.", file=sys.stderr)
    if machine.unconfirmed():
        print(f"Also not measured yet: {', '.join(machine.unconfirmed())}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    from .scanner_cli import add_scanner
    from .tracking.cli import add_tracking

    ap = argparse.ArgumentParser(prog="openweld", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    add_tracking(sub)
    add_scanner(sub)
    p = sub.add_parser("plan", help="check the job without moving anything")
    p.add_argument("job")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("simulate", help="run the whole sequence on the simulated gantry")
    p.add_argument("job")
    p.add_argument("--mode", default="DRY_RUN", choices=["DRY_RUN", "SIM_ARC"])
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--controller", choices=["fast", "linuxcnc"], default="fast", help="linuxcnc: full controller, real time")
    p.add_argument("--no-live", action="store_true", help="follow the first scan only, for comparison")
    for axis in "yz":
        p.add_argument(f"--offset-{axis}", type=float, default=0.0, metavar="MM", help="plate position error")
        p.add_argument(f"--shift-{axis}", type=float, default=0.0, metavar="MM", help="plate moves after the scan")
        p.add_argument(f"--heat-{axis}", type=float, default=0.0, metavar="MM", help="drift while welding")
    p.add_argument("--fault", action="append", metavar="KIND@MM", help="break something this far along the first pass")
    p.add_argument("--log", help="write the full event log (JSON)")
    p.set_defaults(fn=cmd_simulate)
    p = sub.add_parser("config", help="write the LinuxCNC configuration")
    p.add_argument("--out", required=True)
    p.add_argument("--hardware", action="store_true", help="for the real gantry instead of the simulation")
    p.add_argument("--machine", default=DEFAULT)
    p.set_defaults(fn=cmd_config)
    p = sub.add_parser("run", help="real gantry (not available yet)")
    p.add_argument("job")
    p.set_defaults(fn=cmd_run)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
