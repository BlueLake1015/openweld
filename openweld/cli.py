"""OpenWeld command line.

    openweld plan      JOB.yaml                 check the job without moving anything
    openweld simulate  JOB.yaml [--mode ...]    run the whole sequence on the simulated gantry
    openweld run       JOB.yaml                 real gantry (not available yet)
    openweld track     ...                      scanner recordings and calibration
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml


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


def cmd_simulate(a) -> int:
    from .sim.cell import SimCell, plate_for

    job, machine = _load(a.job)
    if a.no_live:
        job.live_tracking = False
    s = job.seams[0]
    plate = plate_for(
        job, s, y=s.start[1] + a.offset_y, z=s.start[2] + a.offset_z, shift=(a.shift_y, a.shift_z), heat=(a.heat_y, a.heat_z)
    )
    with SimCell(machine, job, a.mode, plate, a.seed) as cell:
        for f in a.fault or []:
            kind, _, at = f.partition("@")
            try:
                cell.fail(kind, float(at or 0))
            except ValueError as e:
                raise SystemExit(f"ERROR: --fault {f}: {e}") from None
        r = cell.run()
        errors = cell.torch_error()
    print(f"{r.job} [{r.mode}] {'OK' if r.success else 'STOPPED ' + r.fault + ' ' + r.detail}, {r.cycle_time_s:.0f} s simulated")
    for seam in r.seams:
        print(f"  {seam.name}: {seam.scan_readings} scan readings, touch difference {seam.touch_error_mm} mm")
        for p in seam.passes:
            line = f"  {p.name}: {'done' if p.completed else 'not finished'}"
            if p.tracked and p.completed:
                line += f", corrections up to {p.max_correction_mm} mm, {sum(p.rejected.values())} readings ignored"
            e = errors.get(p.name)
            if e:
                line += f", torch error {e['side_rms']:.2f} mm sideways and {e['height_rms']:.2f} mm in height (RMS)"
            print(line)
    if a.log:
        Path(a.log).write_text(r.to_json())
    return 0 if r.success else 2


def cmd_run(a) -> int:
    _, machine = _load(a.job)
    print("ERROR: there is no driver for the real gantry yet. It comes with the LinuxCNC step in README.md.", file=sys.stderr)
    if machine.unconfirmed():
        print(f"Also not measured yet: {', '.join(machine.unconfirmed())}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    from .tracking.cli import add_tracking

    ap = argparse.ArgumentParser(prog="openweld", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    add_tracking(sub)
    p = sub.add_parser("plan", help="check the job without moving anything")
    p.add_argument("job")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("simulate", help="run the whole sequence on the simulated gantry")
    p.add_argument("job")
    p.add_argument("--mode", default="DRY_RUN", choices=["DRY_RUN", "SIM_ARC"])
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--no-live", action="store_true", help="follow the first scan only, for comparison")
    for axis in "yz":
        p.add_argument(f"--offset-{axis}", type=float, default=0.0, metavar="MM", help="plate position error")
        p.add_argument(f"--shift-{axis}", type=float, default=0.0, metavar="MM", help="plate moves after the scan")
        p.add_argument(f"--heat-{axis}", type=float, default=0.0, metavar="MM", help="drift while welding")
    p.add_argument("--fault", action="append", metavar="KIND@MM", help="break something this far along the first pass")
    p.add_argument("--log", help="write the full event log (JSON)")
    p.set_defaults(fn=cmd_simulate)
    p = sub.add_parser("run", help="real gantry (not available yet)")
    p.add_argument("job")
    p.set_defaults(fn=cmd_run)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
