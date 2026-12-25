"""Recorded-profile and synthetic dry runs. No connection to machine drivers."""

from __future__ import annotations

import gzip
import json
import sys
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path

import yaml

from .gantry import Frame, Setup, plan, replay, validate_plan

SCHEMA = "openweld.arc_one.dry_plan.v1"


def add_tracking(sub):
    root = sub.add_parser("track", help="Arc One tracking and read-only scanner observation")
    commands = root.add_subparsers(dest="action", required=True)
    for name in ("mark-joints", "junction"):
        cmd = commands.add_parser(
            name,
            help="mark reference images locally"
            if name == "mark-joints"
            else "compare recorded joint images in pixels",
        )
        cmd.add_argument("--input", type=Path, required=True, help="uint8 NPY reference stack")
        cmd.add_argument("--out", type=Path, required=True)
        if name == "junction":
            cmd.add_argument("--follow", type=Path)
            cmd.add_argument("--marks", type=Path)
        cmd.set_defaults(fn=run)
    texture = commands.add_parser(
        "texture", help="screen registered zero-gap follow bursts against reference texture"
    )
    for key in ("input", "survey", "follow", "out"):
        texture.add_argument("--" + key, type=Path, required=True)
    texture.set_defaults(fn=run)
    latch = commands.add_parser(
        "audit-latch", help="compare OWLAT1 counts to a recorded ROS follow pass"
    )
    for option in ("input", "survey", "follow", "out"):
        latch.add_argument("--" + option, type=Path, required=True)
    latch.set_defaults(fn=run)
    shadow = commands.add_parser("shadow", help="observe a synchronized ROS 2 pass, no machine commands")
    shadow.add_argument("--config", type=Path, required=True)
    shadow.add_argument("--baseline", type=Path, help="first pass JSON for streaming follow mode")
    shadow.add_argument("--run-id", required=True)
    shadow.add_argument("--cloud", default="/openweld/cloud")
    shadow.add_argument("--witness", default="/openweld/witness")
    shadow.add_argument("--out", type=Path, required=True)
    shadow.set_defaults(fn=run)
    metric = commands.add_parser("metric", help="review two registered X/Y/Z passes, offline only")
    metric.add_argument("--input", type=Path, required=True)
    metric.add_argument("--out", type=Path, required=True)
    metric.add_argument("--setup", type=Path, help="scanCONTROL setup for two JSONL recordings")
    metric.add_argument("--follow", type=Path)
    metric.add_argument("--joint", choices=["groove", "lap", "fillet", "corner"])
    metric.set_defaults(fn=run)
    head = commands.add_parser("calibrate-head", help="estimate offsets from OW-G01 recordings")
    for flag in ("input", "setup", "out"):
        head.add_argument("--" + flag, type=Path, required=True)
    for axis in "xy":
        head.add_argument("--datum-" + axis + "-mm", type=float, required=True)
    head.set_defaults(fn=run)
    cap = commands.add_parser("audit-capture", help="review a saved OWCAP1 quadrature and strobe log")
    for flag in ("input", "setup", "gauge", "out"):
        cap.add_argument("--" + flag, type=Path, required=True)
    cap.add_argument("--plan", type=Path, help="optional matching offline reference")
    cap.set_defaults(fn=run)
    audit = commands.add_parser("audit-ri", help="check a steady TIG travel recording, no device access")
    audit.add_argument("--input", type=Path, required=True)
    audit.add_argument("--word-order", choices=["little", "big"], required=True)
    audit.add_argument("--out", type=Path, required=True)
    audit.set_defaults(fn=run)
    for action, help_text in [
        ("scan", "build a lateral path from registered profiles"),
        ("replay", "replay a saved plan, optionally with new measurements"),
        ("demo", "record and compare simulated passes in a new directory"),
    ]:
        p = commands.add_parser(action, help=help_text)
        p.set_defaults(fn=run)
        if action == "demo":
            p.add_argument("--sensor", choices=["groove", "contrast"], default="groove")
            p.add_argument("--seed", type=int, default=0)
            p.add_argument(
                "--burst",
                type=int,
                choices=[1, 3, 5],
                default=1,
                help="registered exposures per correction station",
            )
            p.add_argument(
                "--reflections",
                type=int,
                choices=[0, 1, 2],
                default=0,
                help="weldscan reflection level for the second groove pass",
            )
        else:
            p.add_argument(
                "--input",
                type=Path,
                required=action == "scan",
                help="frames.jsonl, frames.jsonl.gz or - for stdin (omit for uncorrected replay)",
            )
            sensors = p.add_mutually_exclusive_group()
            sensors.add_argument(
                "--scancontrol", action="store_true", help="read registered PointCloud2 JSONL"
            )
            sensors.add_argument(
                "--stripe-stack",
                type=Path,
                help="recorded monochrome .npy stack, with metadata JSON as --input",
            )
            if action == "scan":
                p.add_argument("--setup", type=Path, required=True)
            else:
                p.add_argument("--plan", type=Path, required=True)
        p.add_argument("--out", type=Path, required=True, help="new output file or new demo directory")


def write(path, data):
    text = json.dumps(data, indent=2, allow_nan=False)
    with path.open("x", encoding="utf-8") as f:
        f.write(text + "\n")


def read_frames(path):
    opener = gzip.open if path.suffix == ".gz" else open
    source = nullcontext(sys.stdin) if str(path) == "-" else opener(path, "rt", encoding="utf-8")
    with source as f:
        for i, line in enumerate(f, 1):
            try:
                yield Frame(**json.loads(line))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{path} line {i}: invalid frame") from exc


def plan_record(setup, ys):
    return {"schema": SCHEMA, "setup": asdict(setup), "y_mm": ys}


def read_plan(path):
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("expected an Arc One dry-run plan")
    setup = Setup(**data["setup"])
    return setup, validate_plan(setup, data["y_mm"])


def report(rows, feedback):
    return {
        "simulation_only": True,
        "mode": "corrected" if feedback else "offline",
        "stations": len(rows),
        "targets": rows,
    }


def measurements(a, setup, expected=None):
    if a.scancontrol:
        from .pilot import frames

        if not a.input:
            raise ValueError("a scanCONTROL recording is required")
        return frames(a.input, setup, expected)
    if a.stripe_stack is not None:
        from .stripes import read_stripes

        return read_stripes(setup, a.input, a.stripe_stack)
    return read_frames(a.input) if a.input else None


def run(a):
    try:
        if a.action == "texture":
            from .texture import review_stream

            stream = nullcontext(sys.stdin) if str(a.follow) == "-" else a.follow.open("rt")
            with a.input.open("rt") as source, stream as follow:
                rows = []
                for record in review_stream(source, follow, json.loads(a.survey.read_text())):
                    rows.append(record)
                    print(json.dumps(record, allow_nan=False), flush=True)
            write(
                a.out,
                {"schema": "openweld.texture.review.v1", "machine_release": False, "observations": rows},
            )
            return 0
        if a.action == "mark-joints":
            from .junction import reviewer

            page = reviewer(a.input)
            with a.out.open("x", encoding="utf-8") as f:
                f.write(page)
            print("Local review with embedded reference frames. No machine output.")
            return 0
        if a.action == "junction":
            from .junction import recorded

            report_data = recorded(a.input, a.follow, a.marks)
            write(a.out, report_data)
            print(json.dumps({"frames": len(report_data["records"]), "machine_release": False}))
            return 0
        if a.action == "audit-latch":
            from .latch import compare
            from .shadow import read_baseline

            with a.input.open() as stream:
                data = compare(stream, read_baseline(a.follow), json.loads(a.survey.read_text()))
            write(a.out, data)
            print(json.dumps(data, indent=2))
            return 0
        if a.action == "shadow":
            from .shadow import listen

            write(a.out, listen(a))
            print(f"OBSERVATION COMPLETE -> {a.out}", file=sys.stderr)
            return 0
        if a.action == "metric":
            from .metric import analyze, load_scans

            if a.setup and a.follow and a.joint:
                setup = Setup(**yaml.safe_load(a.setup.read_text()))
                record = analyze(load_scans(setup, a.joint, a.input, a.follow))
            elif a.setup or a.follow or a.joint:
                raise ValueError("--setup, --follow and --joint are required together")
            else:
                with (gzip.open if a.input.suffix == ".gz" else open)(
                    a.input, "rt", encoding="utf-8"
                ) as f:
                    record = analyze(json.load(f))
            write(a.out, record)
            result = {k: v for k, v in record.items() if k != "targets"}
        elif a.action == "calibrate-head":
            from .head_gauge import review

            setup = Setup(**yaml.safe_load(a.setup.read_text()))
            record = review(setup, a.input, a.datum_x_mm, a.datum_y_mm)
            write(a.out, record)
            result = {k: v for k, v in record.items() if k != "readings"}
        elif a.action == "audit-capture":
            from .recorder import audit

            setup = Setup(**yaml.safe_load(a.setup.read_text()))
            reference = None
            if a.plan:
                other, reference = read_plan(a.plan)
                if setup != other:
                    raise ValueError("reference setup differs from capture")
            with a.input.open() as stream:
                record = audit(stream, setup, json.loads(a.gauge.read_text()), reference)
            write(a.out, record)
            result = {
                k: v for k, v in record.items() if k not in ("trigger_poses", "x_gauge", "y_gauge")
            }
        elif a.action == "audit-ri":
            from .pilot import audit_status

            with a.input.open() as stream:
                states = audit_status((json.loads(line) for line in stream), a.word_order)
            write(a.out, {"observation_only": True, "samples": states})
            result = {"samples": len(states)}
        elif a.action == "demo":
            from .demo import experiment

            result = experiment(a.out, a.sensor, a.seed, a.reflections, a.burst)
        elif a.action == "scan":
            setup = Setup(**yaml.safe_load(a.setup.read_text()))
            cal = None
            if a.scancontrol:
                from .pilot import calibration

                cal = calibration(a.input)
            ys = plan(setup, measurements(a, setup, cal))
            record = plan_record(setup, ys)
            if cal is not None:
                record["scancontrol"] = asdict(cal)
            write(a.out, record)
            result = {"stations": len(ys)}
        else:
            setup, ys = read_plan(a.plan)
            cal = None
            if a.scancontrol:
                from .pilot import Calibration

                cal = Calibration(**json.loads(a.plan.read_text())["scancontrol"])
            frames = measurements(a, setup, cal)
            if a.scancontrol:
                from .pilot import staged_targets

                rows = list(staged_targets(setup, ys, frames))
            else:
                rows = list(replay(setup, ys, frames))
            write(a.out, report(rows, frames is not None))
            result = {"stations": len(rows), "feedback": frames is not None}
    except ImportError as exc:
        if a.action == "shadow":
            print(f"Shadow requires ROS 2 rclpy, sensor_msgs and std_msgs ({exc})", file=sys.stderr)
            return 2
        print(f"Tracking dependencies missing ({exc}). Install openweld[tracking].", file=sys.stderr)
        return 2
    except (OSError, EOFError, ValueError, TypeError, KeyError, OverflowError, yaml.YAMLError) as exc:
        print(f"TRACKING REJECTED (no hardware output): {exc}", file=sys.stderr)
        return 2
    print(f"SIMULATION ONLY -> {a.out}")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0
