"""OpenWeld command line.

    openweld plan      JOB.yaml                 static checks: WPS, reach, loads, heat
    openweld simulate  JOB.yaml [--mode ...]    full sequence on the simulated cell
    openweld run       JOB.yaml --mode DRY_RUN  hardware (PAROL6 + Weld I/O Supervisor)
    openweld calibrate {tcp,work,latency} JOB.yaml   hardware calibration routines
    openweld gcode     JOB.yaml --out FILE      export for a Cartesian gantry (RRF)
    openweld track     {demo,scan,replay}       Arc One seam tracking (simulation only)

LIVE welding needs: --mode LIVE, key switch LIVE, --qualified-operator NAME
and typing the job name at the prompt.  Read docs/build/05-live-welding-handover.md.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

import numpy as np

from .job import CellCalibration, load_calibration, load_job
from .models import parol6
from .process.path import choose_spin, evaluate_spin
from .sequencer import Job, Mode, WeldSequencer
from .tool import TorchTool


def _job_from_spec(spec, cal: CellCalibration, chain) -> Job:
    q_first = []
    spin = spec.spin_deg
    for seam in spec.seams:
        if spec.spin_deg is None:
            c = choose_spin(chain, cal.T_base_work, seam, spec.wps, parol6.Q_STANDBY)
        else:
            c = evaluate_spin(chain, cal.T_base_work, seam, spec.wps, spec.spin_deg, parol6.Q_STANDBY)
        if not c.feasible:
            raise SystemExit(f"ERROR: seam {seam.name} not executable ({c.reason}); check the layout/calibration")
        spin = c.spin_deg if spin is None else spin
        q_first.append(c.q_first)
    return Job(
        name=spec.name,
        wps=spec.wps,
        seams=spec.seams,
        T_base_work=cal.T_base_work,
        T_flange_tcp=cal.T_flange_tcp,
        spin_deg=float(spin),
        T_park=chain.fk(parol6.Q_STANDBY),
        q_park=parol6.Q_STANDBY.copy(),
        q_first=q_first,
    )


# ------------------------------------------------------------------ plan
def cmd_plan(a) -> int:
    from .sim.dynamics import joint_loads
    from .sim.thermal import wrist_exposure

    spec = load_job(a.job)
    cal = load_calibration(spec)
    tool = TorchTool()
    chain = parol6.load(cal.tool_in_model_flange())
    print(f"Job {spec.name}: {spec.description}")
    print(f"Calibration: {cal.source}")
    w = spec.wps
    print(f"WPS: {w.current_a:.0f} A, arc {w.arc_length_mm} mm (~{w.arc_voltage_v:.1f} V, {w.arc_power_w:.0f} W), "
          f"travel {w.travel_speed_mm_s} mm/s, heat input ~{w.heat_input_j_per_mm:.0f} J/mm")
    probs = w.check()
    for p in probs:
        print("  " + p)
    ok = not any(p.startswith("ERROR") for p in probs)
    for seam in spec.seams:
        if spec.spin_deg is None:
            c = choose_spin(chain, cal.T_base_work, seam, w, parol6.Q_STANDBY)
        else:
            c = evaluate_spin(chain, cal.T_base_work, seam, w, spec.spin_deg, parol6.Q_STANDBY)
        if not c.feasible:
            print(f"Seam {seam.name}: NOT executable ({c.reason})")
            ok = False
            continue
        print(f"Seam {seam.name}: {seam.length*1000:.0f} mm, spin {c.spin_deg:.0f} deg, worst joint margin "
              f"{np.degrees(c.min_joint_margin_rad):.1f} deg, min manipulability {c.min_manipulability:.4f}, "
              f"wrist {c.wrist_plume_offset_m*1000:.0f} mm off the plume axis")
        qs = c.q_path
        t = np.linspace(0, seam.length / (w.travel_speed_mm_s / 1000), len(qs))
        rep = joint_loads(t, qs, tool)
        for j in range(6):
            print(f"   J{j+1}: peak {rep.peak[j]:6.3f} N m  limit {min(rep.effort_limit[j], rep.motor_limit[j]):6.3f}  use {rep.utilisation[j]*100:5.1f} %")
        if not rep.ok():
            print("   ERROR: joint torque above the derated limit")
            ok = False
        lp = chain.link_poses(qs[0])
        th = wrist_exposure(chain.fk(qs[0])[:3, 3], lp["wrist_2_link"][:3, 3], w.arc_power_w)
        print(f"   wrist thermal: plume +{th.plume_dT_K:.2f} K, radiant {th.radiant_w_m2:.0f} W/m2 -> {'OK' if th.ok else 'TOO HOT'}")
        ok = ok and th.ok
    print("PLAN OK" if ok else "PLAN HAS ERRORS")
    return 0 if ok else 1


# -------------------------------------------------------------- simulate
def cmd_simulate(a) -> int:
    from .io.sim import FaultInjection
    from .sim import scenario as S

    spec = load_job(a.job)
    mode = Mode(a.mode)
    fe = S.FixtureError(dz_mm=a.dz, tilt_y_deg=a.tilt, dx_mm=a.dx, dy_mm=a.dy)
    sc = S.build(mode, fe, wps=spec.wps, spin_deg=spec.spin_deg)
    for f in a.fault or []:
        kind, _, t = f.partition("@")
        sc.io.injections.append(FaultInjection(float(t), kind))
    res = sc.sequencer(mode).run(sc.job)
    print(f"{res.job} [{res.mode}] success={res.success} fault={res.fault} cycle={res.cycle_time_s:.1f} s")
    for s in res.seams:
        print("  " + ", ".join(f"{k}={(round(v, 3) if isinstance(v, float) else v)}" for k, v in s.__dict__.items()))
    if a.log:
        Path(a.log).write_text(res.to_json())
        print(f"event log -> {a.log}")
    return 0 if res.success else 2


# ------------------------------------------------------------- hardware
def _hardware(spec, cal, mode: Mode):
    from .io.base import RealClock
    from .io.parol6_backend import Parol6Backend
    from .io.supervisor import SupervisorWeldIO

    robot = Parol6Backend(host=spec.robot.get("host", "127.0.0.1"), port=int(spec.robot.get("port", 5001)), tcp_in_api_flange=(cal.tcp_frame == "api"))
    io = SupervisorWeldIO(spec.supervisor.get("port", "/dev/ttyACM0"))
    return robot, io, RealClock()


def cmd_run(a) -> int:
    spec = load_job(a.job)
    cal = load_calibration(spec)
    mode = Mode(a.mode)
    if mode == Mode.SIM_ARC:
        raise SystemExit("SIM_ARC is simulator-only; use `openweld simulate`")
    if not cal.calibrated:
        raise SystemExit("ERROR: no cell calibration found; run `openweld calibrate tcp|work` first")
    ack = False
    if mode == Mode.LIVE:
        if not a.qualified_operator:
            raise SystemExit("ERROR: LIVE needs --qualified-operator NAME (see docs/build/05-live-welding-handover.md)")
        typed = input(f"LIVE ARC. Operator {a.qualified_operator}: PPE on, screens closed, extraction on, fire watch ready?\n"
                      f"Type the job name ({spec.name}) to continue: ")
        if typed.strip() != spec.name:
            raise SystemExit("aborted")
        ack = True
    chain = parol6.load(cal.tool_in_model_flange())
    robot, io, clock = _hardware(spec, cal, mode)
    res = None
    try:
        seq = WeldSequencer(robot, io, clock, mode, operator_ack=ack)
        res = seq.run(_job_from_spec(spec, cal, chain))
    finally:
        # log first, then every cleanup step on its own: a dead supervisor link
        # must not stop us closing the robot connection
        out = Path(a.log or f"run_{spec.name}_{_dt.datetime.now():%Y%m%d_%H%M%S}.json")
        if res is not None:
            out.write_text(res.to_json())
        for step in (io.disarm, robot.close, io.close):
            try:
                step()
            except Exception as e:  # noqa: BLE001
                print(f"cleanup: {getattr(step, '__name__', step)} failed: {e}", file=sys.stderr)
    print(f"{res.job} [{res.mode}] success={res.success} fault={res.fault}; log -> {out}")
    return 0 if res.success else 2


def cmd_calibrate(a) -> int:
    from .calibration.error_budget import default_datum_faces, default_touch_points
    from .calibration.procedure import calibrate_work_frame, datum_from_params, guided_pivot, measure_touch_latency
    from .process.path import torch_rotation
    from .spatial import make_T

    spec = load_job(a.job)
    cal = load_calibration(spec)
    robot, io, clock = _hardware(spec, cal, Mode.DRY_RUN)
    seq = WeldSequencer(robot, io, clock, Mode.DRY_RUN)
    seq._t0 = clock.now()
    out = Path(spec.calibration_file or "cell_calibration.json")
    try:
        if a.what == "tcp":
            robot.tcp_in_api_flange = True  # measure in the controller's own flange frame
            robot.set_tool(np.eye(4))
            r = guided_pivot(robot, input, n=a.n)
            print(f"tip in flange (mm): {np.round(r.tip_in_flange*1000, 3)}  rms {r.rms*1000:.3f} mm  max {r.max_err*1000:.3f} mm  cond {r.condition:.1f}  -> {r.quality}")
            if not r.ok:
                print("REJECTED: repeat with more different orientations / reseat the tip")
                return 3
            # the pivot measured the tip in the API's flange frame (set_tool(I)
            # with tcp_in_api_flange); give it the torch orientation expressed in
            # that frame too (API flange = model flange rotated 180 deg about X)
            from .io.parol6_backend import T_MODELFLANGE_APIFLANGE
            from .spatial import make_T
            from .tool import R_FLANGE_TOOL

            R_api_tool = T_MODELFLANGE_APIFLANGE[:3, :3].T @ R_FLANGE_TOOL
            cal.T_flange_tcp = make_T(R_api_tool, r.tip_in_flange)
            cal.tcp_frame = "api"
            cal.residuals["pivot_rms_mm"] = r.rms * 1000
        else:
            if not io.arm():
                raise SystemExit("supervisor refused to arm")
            robot.set_tool(cal.T_flange_tcp)
            planned = _job_from_spec(spec, cal, parol6.load(cal.tool_in_model_flange()))
            spin = planned.spin_deg
            R_weld_b = cal.T_base_work[:3, :3] @ torch_rotation(spec.seams[0].direction, spec.seams[0].normal, spec.wps.push_angle_deg, 0.0, spin)
            fp = datum_from_params() or (default_datum_faces(), default_touch_points())
            if a.what == "latency":
                p0 = fp[1]["top"][0]
                T_above = make_T(R_weld_b, (cal.T_base_work @ np.append(p0 + np.array([0, 0, 0.004]), 1.0))[:3])
                r = parol6.load(cal.tool_in_model_flange()).ik(T_above, planned.q_first[0])
                seq._run_motion(robot.move_joints(r.q, 0.3) if r.success else robot.move_joint(T_above, 0.3))
                cal.touch_latency_s = measure_touch_latency(seq, T_above)
                print(f"touch latency {cal.touch_latency_s*1000:.1f} ms")
            else:
                rep = calibrate_work_frame(seq, cal.T_base_work, R_weld_b, fp[0], fp[1], latency_s=cal.touch_latency_s, q_hint=planned.q_first[0])
                print(f"work frame: rms {rep.result.rms*1000:.3f} mm")
                cal.T_base_work = rep.result.T_base_work
                cal.residuals["frame_rms_mm"] = rep.result.rms * 1000
            io.disarm()
        cal.source = f"openweld calibrate {a.what}"
        cal.date = _dt.datetime.now().isoformat(timespec="seconds")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(cal.to_json())
        print(f"calibration -> {out}")
    finally:
        robot.close()
        io.close()
    return 0


def cmd_gcode(a) -> int:
    from .io.gcode import export_rrf

    spec = load_job(a.job)
    T = np.eye(4)
    if a.work_origin_mm:
        T[:3, 3] = np.array([float(v) for v in a.work_origin_mm.split(",")]) / 1000.0
    txt = "".join(export_rrf(s, spec.wps, T, dry_run=not a.live, job_name=spec.name) for s in spec.seams)
    Path(a.out).write_text(txt)
    print(f"{len(txt.splitlines())} lines -> {a.out} ({'LIVE' if a.live else 'dry run'})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="openweld", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    from .tracking.cli import add_tracking
    add_tracking(sub)
    p = sub.add_parser("plan")
    p.add_argument("job")
    p.set_defaults(fn=cmd_plan)
    p = sub.add_parser("simulate")
    p.add_argument("job")
    p.add_argument("--mode", default="DRY_RUN", choices=["DRY_RUN", "SIM_ARC"])
    p.add_argument("--dz", type=float, default=0.0, help="fixture height error, mm")
    p.add_argument("--dx", type=float, default=0.0)
    p.add_argument("--dy", type=float, default=0.0)
    p.add_argument("--tilt", type=float, default=0.0, help="fixture tilt along the seam, deg")
    p.add_argument("--fault", action="append", help="inject KIND@T (estop, door, arc_lost, key_dry, no_arc)")
    p.add_argument("--log")
    p.set_defaults(fn=cmd_simulate)
    p = sub.add_parser("run")
    p.add_argument("job")
    p.add_argument("--mode", default="DRY_RUN", choices=["DRY_RUN", "LIVE"])
    p.add_argument("--qualified-operator")
    p.add_argument("--log")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("calibrate")
    p.add_argument("what", choices=["tcp", "work", "latency"])
    p.add_argument("job")
    p.add_argument("-n", type=int, default=6, help="pivot poses")
    p.set_defaults(fn=cmd_calibrate)
    p = sub.add_parser("gcode")
    p.add_argument("job")
    p.add_argument("--out", required=True)
    p.add_argument("--live", action="store_true")
    p.add_argument("--work-origin-mm", help="x,y,z of the work origin in machine coordinates")
    p.set_defaults(fn=cmd_gcode)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
