"""OpenWeld command line.

    openweld plan      JOB.yaml                 check the job without moving anything
    openweld simulate  JOB.yaml [--mode ...]    run the whole sequence on the simulated gantry
    openweld config    --out DIR [--hardware]   write the LinuxCNC configuration
    openweld run       JOB.yaml                 run a job on the machine, or with --simulate
    openweld screen                             operator screen in the browser
    openweld calibrate scanner|torch|home|brake JOB.yaml
    openweld accept    JOB.yaml                 acceptance test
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


def _station(a, machine, without=()):
    """The simulated machine, or the real one if everything has been measured except `without`."""
    from .station import RealStation, SimStation

    if a.simulate:
        shift = {"shift": (0.6, -0.3), "heat": (0.4, 0.0)} if a.cmd in ("run", "screen") else {}  # gives the tracking something to do
        return SimStation(machine, speed=a.speed, plate=shift)
    if missing := [k for k in machine.unconfirmed() if k not in without]:
        raise SystemExit(f"ERROR: not measured on the real machine yet: {', '.join(missing)}. See docs/build/26-startup.md")
    if not a.supervisor:
        raise SystemExit("ERROR: name the supervisor's port, for example --supervisor /dev/ttyACM0")
    folder = Path(a.records) / "paths"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        return RealStation(machine, a.supervisor, folder.resolve())
    except ImportError as e:
        raise SystemExit(f"ERROR: {e}. Start LinuxCNC first and use its Python environment.") from None


def cmd_run(a) -> int:
    """One job from the keyboard. The operator screen does the same with more to look at."""
    import time

    from .help import explain
    from .runner import Runner

    _, machine = _load(a.job)
    station = _station(a, machine)
    runner = Runner(station, Path(a.records))
    try:
        runner.load(a.job)
        if a.simulate:
            station.set_switch("key", a.mode == "LIVE")
            runner.action("switch_on")
            runner.action("home")
        runner.start(a.mode, a.operator or "", a.qualified)
        shown = None
        while runner.running:
            s = runner.snapshot()
            if q := s.get("question"):
                yes = a.yes or input(f"{q['text']} [y/n] ").strip().lower() in ("y", "yes")
                runner.answer(q["number"], yes)
            elif s.get("doing") != shown:
                shown = s.get("doing")
                print(shown or "", flush=True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        runner.stop()
        runner.wait(30)
    except RuntimeError as e:
        raise SystemExit(f"ERROR: {e}") from None
    finally:
        station.close()
    r = runner.result
    if r.fault:
        title, what = explain(r.fault)
        print(f"{title}. {what}\n{r.fault}: {r.detail}")
    print(f"{r.job} [{r.mode}] {'OK' if r.success else 'STOPPED'}. Record: {runner.record}")
    return 0 if r.success else 2


def cmd_calibrate(a) -> int:
    from .calibrate import Calibration, brake_test, write_values
    from .io.base import ConsoleOperator
    from .weld import Mode, WeldFault

    job, machine = _load(a.job)
    machine_file = Path(a.job).parent / yaml.safe_load(Path(a.job).read_text())["machine"]
    needed_later = {"scanner": ("scanner", "torch"), "torch": ("scanner", "torch"), "home": ("scanner", "torch"), "brake": ("scanner", "torch")}
    station = _station(a, machine, needed_later[a.what])
    operator = ConsoleOperator(a.yes)
    seam = job.seams[0]
    if a.write and not (a.operator or "").strip():
        raise SystemExit("ERROR: --write needs --operator NAME, it signs the machine file")
    try:
        if a.simulate:
            station.switch_on()
            station.home()
            station.pin_radius = a.pin_radius
            station.truth.update({k: float(v) for k, v in (kv.split("=") for kv in a.truth or [])})
        if waiting := station.problems():
            raise SystemExit(f"ERROR: {'; '.join(waiting)}")
        with station.devices(job, Mode.DRY_RUN) as d:
            if a.what == "brake":
                good, moved = brake_test(d.gantry, d.clock)
                print(f"Z brake {'holds' if good else 'DOES NOT HOLD'}, moved {moved} mm on the motor encoder")
                return 0 if good else 2
            cal = Calibration(d.gantry, d.io, d.scanner, d.clock, machine, pin_radius=a.pin_radius, operator=operator)
            d.attach(cal)
            if a.what == "scanner":
                r = cal.perform(job, lambda s: cal.scanner_position(s, s.start[0] - a.run_off))
                print(f"{'':16}{'in file':>10}{'measured':>10}{'change':>10}")
                for k in r.old:
                    print(f"{k:16}{r.old[k]:10.3f}{r.new[k]:10.3f}{r.change[k]:+10.3f}")
                print("The values in the machine file are right." if r.good else "The scanner is not where the machine file says.")
                if a.write:
                    write_values(machine_file, {} if r.good else {f"scanner.{k}": v for k, v in r.new.items()}, "scanner" if r.good else "", a.operator or "")
                    print(f"{machine_file}: {'confirmed' if r.good else 'new values written. Run this again to confirm them'}")
                return 0 if r.good else 3
            def between(n):
                if a.what == "torch":
                    cal._ask(f"Try {n + 1} of {a.times}: open the door, push the torch sideways until it trips, let it seat again. Hands out, door closed, reset pressed?")
                    station.switch_on()
                else:
                    station.home()

            r = cal.perform(job, lambda s: cal.repeat(s, a.times, between))
            print(f"{len(r.points)} tries, spread {r.spread[0]:.3f} mm sideways and {r.spread[1]:.3f} mm in height: {'good' if r.good else 'TOO MUCH'}")
            if a.write and r.good:
                key = {"torch": "torch", "home": "stops"}[a.what]
                write_values(machine_file, {}, key, a.operator)
                print(f"{machine_file}: {key} confirmed")
            return 0 if r.good else 2
    except WeldFault as f:
        from .help import explain

        print(f"STOPPED {f.code}: {f.detail}\n{explain(f.code)[1]}")
        return 2
    finally:
        station.close()


def cmd_accept(a) -> int:
    from .accept import Acceptance
    from .io.base import ConsoleOperator

    _, machine = _load(a.job)
    if a.weld and not (a.operator or "").strip():
        raise SystemExit("ERROR: --weld needs --operator NAME, a qualified operator")
    station = _station(a, machine)
    try:
        test = Acceptance(station, Path(a.job), ConsoleOperator(a.yes or a.simulate), Path(a.records), a.operator or "", a.weld)
        good = test.run(set(a.only or ()) or None)
    finally:
        station.close()
    done = [r for r in test.results if r.ok is not None]
    print(f"{sum(r.ok for r in done)} of {len(done)} steps passed, {len(test.results) - len(done)} not done. Report: {test.report}")
    return 0 if good else 2


def cmd_screen(a) -> int:
    from .machine import load_machine
    from .runner import Runner
    from .screen import Screen

    station = _station(a, load_machine(a.machine))
    screen = Screen(Runner(station, Path(a.records)), Path(a.jobs), a.port)
    print(f"Operator screen: {screen.url}  (stop with Ctrl+C)", flush=True)
    try:
        screen.serve_forever()
    except KeyboardInterrupt:
        screen.runner.stop()
        if screen.runner.thread:
            screen.runner.wait(30)
    finally:
        station.close()
    return 0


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

    def machine_options(p):
        p.add_argument("--simulate", action="store_true", help="simulated machine")
        p.add_argument("--speed", type=float, default=1.0, help="simulation speed, 1 is real time, 0 as fast as possible")
        p.add_argument("--supervisor", metavar="PORT", help="serial port of the supervisor board")
        p.add_argument("--records", default="records", help="folder for weld records")

    p = sub.add_parser("run", help="run one job from the keyboard")
    p.add_argument("job")
    p.add_argument("--mode", choices=["DRY_RUN", "LIVE"], default="DRY_RUN")
    p.add_argument("--operator", metavar="NAME")
    p.add_argument("--qualified", action="store_true", help="I am qualified to weld on this machine")
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)  # for tests with the simulation
    machine_options(p)
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("calibrate", help="measure scanner position, torch coupling, homing or Z brake")
    p.add_argument("what", choices=["scanner", "torch", "home", "brake"])
    p.add_argument("job", help="job for the test plate, e.g. programs/v_groove_100mm.yaml")
    p.add_argument("--pin-radius", type=float, default=1.0, metavar="MM", help="radius of the calibration pin at its end")
    p.add_argument("--run-off", type=float, default=10.0, metavar="MM", help="plate before the start of the seam")
    p.add_argument("--times", type=int, default=5)
    p.add_argument("--write", action="store_true", help="write the result into the machine file")
    p.add_argument("--operator", metavar="NAME")
    p.add_argument("--truth", action="append", metavar="KEY=VALUE", help="simulation: where the scanner really is, e.g. offset_y_mm=0.7")
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)
    machine_options(p)
    p.set_defaults(fn=cmd_calibrate)
    p = sub.add_parser("accept", help="acceptance test, the same steps on the simulated and the real machine")
    p.add_argument("job")
    p.add_argument("--only", action="append", metavar="STEP", help="single steps, e.g. --only A4")
    p.add_argument("--weld", action="store_true", help="include the test weld")
    p.add_argument("--operator", metavar="NAME")
    p.add_argument("--yes", action="store_true", help=argparse.SUPPRESS)
    machine_options(p)
    p.set_defaults(fn=cmd_accept)
    p = sub.add_parser("screen", help="operator screen in the browser of this computer")
    p.add_argument("--jobs", default="programs", help="folder with job files")
    p.add_argument("--machine", default=DEFAULT)
    p.add_argument("--port", type=int, default=8080)
    machine_options(p)
    p.set_defaults(fn=cmd_screen)
    a = ap.parse_args(argv)
    if getattr(a, "yes", False) and not a.simulate:
        ap.error("--yes is for the simulation only")
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
