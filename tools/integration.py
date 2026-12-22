"""Dry acceptance replay. No device I/O, network, PLC transport or motion commands."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import gzip
import hashlib
import json
import math
import sqlite3
import subprocess
import zlib
from contextlib import closing
from pathlib import Path

import numpy as np

from openweld.tracking.metric import Follower, scalar
from openweld.tracking.passes import classify, obstruction, passes
from openweld.tracking.shadow import Shadow
from tools.metric_motion import ROOT, simulate
from tools.pilot_cabinet import read

OUT = ROOT / "docs/results/integration"
CAD = ROOT / "cad/arc_one/bench"
FAULTS = ("normal", "gas", "flow", "heartbeat", "link", "missing", "late", "tack", "clipping", "skew")
EXPECTED = (0, 2, 2, 1, 1, 3, 3, 3, 3, 3)


def screen(points, lead, pad=0.25):
    """Conservative boxes over whole segments, including the space between stations."""
    pts = np.asarray(points, dtype=float) - [190, 290, 100]
    if (
        lead not in (30, 60)
        or pts.ndim != 2
        or pts.shape[1] != 3
        or len(pts) < 2
        or not np.isfinite(pts).all()
        or not 0.25 <= pad <= 5
    ):
        raise ValueError("invalid envelope")
    report = json.loads((CAD / "report.json").read_text())["lead"][str(lead)]
    rows = read(CAD / f"exclusions-{lead}.csv")
    if len(rows) != report["box_pairs"] or len(rows) != 260 or report["source_intersections"]:
        raise ValueError("incomplete CAD check")
    boxes = np.array(
        [[float(r[k]) for k in ("xmin", "ymin", "zmin", "xmax", "ymax", "zmax")] for r in rows]
    )
    if not np.isfinite(boxes).all() or not np.all(boxes[:, :3] < boxes[:, 3:]):
        raise ValueError("invalid exclusion box")
    lo = np.minimum(pts[:-1], pts[1:])[:, None, :]
    hi = np.maximum(pts[:-1], pts[1:])[:, None, :]
    gaps = np.maximum(lo - boxes[:, 3:], boxes[:, :3] - hi).max(axis=2)
    segment, k = np.unravel_index(gaps.argmin(), gaps.shape)
    if gaps[segment, k] <= pad:
        raise ValueError(
            f"possible overlap at segment {segment} between {rows[k]['moving']} and {rows[k]['fixed']}"
        )
    return {
        "minimum_box_separation_mm": round(float(gaps.min()), 5),
        "segment": int(segment),
        "moving": rows[k]["moving"],
        "fixed": rows[k]["fixed"],
        "pad_mm": pad,
    }


def plc(start, end, loss, job_id, big, fault):
    if fault not in FAULTS or type(job_id) != int or not 1 <= job_id <= 1000 or type(big) != bool:
        raise ValueError("invalid trial")
    injection = FAULTS.index(fault) if fault in FAULTS[1:5] else 0
    data = f"{start} {end} {loss} {job_id} {int(big)} {injection}\n"
    result = subprocess.run(
        [ROOT / "build/process/replay"],
        input=data,
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    )
    rows = [list(map(int, r)) for r in csv.reader(result.stdout.splitlines())]
    if not rows or rows[-1][1] not in (50, 90) or rows[-1][3:] != [0, 0]:
        raise ValueError("invalid PLC terminal state")
    return rows


def review(job, case="normal", job_id=42, big=False):
    if not isinstance(job, dict):
        raise TypeError("invalid data file")
    if case not in FAULTS:
        raise ValueError("unknown scenario")
    for key in ("scan", "follow"):
        if (
            not isinstance(job[key], list)
            or len(job[key]) != 95
            or not all(isinstance(row, dict) for row in job[key])
        ):
            raise ValueError("two complete passes required")
    kind = classify(job)
    if job.get("joint") not in (None, "auto", kind):
        raise ValueError("declared joint conflicts with measured model")
    follower = Follower({**job, "joint": kind})
    lead = follower.lead
    start = math.ceil(100 * (lead + follower.start) / 3)
    end = math.ceil(100 * (lead + follower.end) / 3)
    loss = 9999
    reason = ""
    bad_station = None
    if any("witness" in r for stage in ("scan", "follow") for r in job[stage]):
        # A combined shadow trace must preserve run identities and both witness sequences.
        if job.get("follow_run_id") == job["run_id"] or not job.get("follow_run_id"):
            raise ValueError("invalid follow identity")
        shadow = Shadow(job["config"], job["follow_run_id"], job)
        shadow._check_reference({**job, "scan": job["follow"], "run_id": job["follow_run_id"]})
    # Use the station clock to flag faults. Never depend on a rejected timestamp.
    at = (follower.start + follower.end) // 2
    for i, source in enumerate(job["follow"]):
        row = source.copy()
        if i == at:
            if case == "missing":
                row["height_mm"] = [0.0] * 601
                if kind == "contrast":
                    row["intensity"] = [0.75] * 2048
            if case == "late":
                row["ready_s"] += 0.15
            if case in ("tack", "clipping"):
                z = list(row["height_mm"])
                if case == "tack":
                    z[255:345] = [0.8] * 90
                else:
                    z[270:300] = [7.5] * 30
                row["height_mm"] = z
        try:
            w = row.get("witness")
            if w is None:
                y1 = y2 = scalar(row["y_mm"])
            else:
                y1, y2 = scalar(w["y1_mm"]), scalar(w["y2_mm"])
                if (
                    w["valid"] is not True
                    or w["id"] != i
                    or scalar(w["x_mm"]) != row["x_mm"]
                    or scalar(w["z_mm"]) != row["z_mm"]
                    or abs((y1 + y2) / 2 + scalar(job["config"]["setup"]["sensor_y_mm"]) - row["y_mm"])
                    > 1e-6
                ):
                    raise ValueError("inconsistent pose witness")
            if i == at and case == "skew":
                y2 += 0.12
            if abs(y2 - y1) > 0.05:
                raise ValueError("Y skew witness")
            follower.step(row)
        except ValueError as exc:
            loss = math.ceil((i / 3 + 0.11) * 100)
            reason = str(exc)
            if case in ("tack", "clipping", "missing"):
                reason += " / " + obstruction(row)
            bad_station = i
            break
    phases = plc(start, end, loss, job_id, big, case)
    fault = phases[-1][2]
    if loss != 9999 and not fault:
        raise ValueError("missed tracking rejection")
    result = {
        "schema": "openweld.dry.v1",
        "machine_release": False,
        "simulation_only": True,
        "joint": kind,
        "scenario": case,
        "lead_mm": lead,
        "job_id": job_id,
        "big_endian": big,
        "fault": fault,
        "phases": phases,
        "reason": reason,
        "bad_station": bad_station,
        "accepted_targets": 0,
        "paths": [],
    }
    if fault:
        return result
    if case != "normal":
        raise ValueError("injection did not trigger a fault")
    record = follower.review()
    # Do not publish any incomplete or rejected paths.
    paths = passes(record)
    positions = [[row["x_mm"], row["y_mm"], row["z_mm"]] for row in job["follow"]]
    result["follow_clearance"] = screen(positions, lead)
    result["scan_clearance"] = screen([[r["x_mm"], r["y_mm"], r["z_mm"]] for r in job["scan"]], lead)
    for layer in paths:
        layer["clearance"] = screen(layer["xyz_mm"], lead)
    result.update(
        paths=paths,
        planner=simulate(record),
        targets=record["targets"],
        accepted_targets=len(record["targets"]),
    )
    return result


def store(db, raw, part, case, job_id, big):
    if not part.strip() or len(part) > 100:
        raise ValueError("workpiece ID required")
    digest = hashlib.sha256(raw).hexdigest()
    db.executescript("""
    CREATE TABLE IF NOT EXISTS trials(
    id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
    part TEXT NOT NULL, sha256 TEXT NOT NULL, job_id INTEGER, scenario TEXT,
    status TEXT NOT NULL, detail TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS transitions(
    trial INTEGER REFERENCES trials(id), tick INTEGER, phase INTEGER,
    fault INTEGER, ready INTEGER, request INTEGER, PRIMARY KEY(trial,tick));
    """)
    try:
        job = json.loads(gzip.decompress(raw) if raw.startswith(b"\x1f\x8b") else raw)
        result = review(job, case, job_id, big)
        status = "latched" if result["fault"] else "simulation"
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        gzip.BadGzipFile,
        EOFError,
        zlib.error,
    ) as error:
        status = "rejected"
        result = {
            "machine_release": False,
            "simulation_only": True,
            "reason": str(error),
            "paths": [],
            "phases": [],
        }
    with db:
        cursor = db.execute(
            "INSERT INTO trials(part,sha256,job_id,scenario,status,detail) VALUES (?,?,?,?,?,?)",
            (part, digest, job_id, case, status, json.dumps(result, allow_nan=False)),
        )
        db.executemany(
            "INSERT INTO transitions VALUES (?,?,?,?,?,?)",
            [(cursor.lastrowid, *row) for row in result["phases"]],
        )
    return status, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--part", required=True)
    parser.add_argument("--case", choices=FAULTS, default="normal")
    parser.add_argument("--job", type=int, default=42)
    parser.add_argument("--big", action="store_true")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db:
        status, r = store(db, args.input.read_bytes(), args.part, args.case, args.job, args.big)
    print(status, r.get("reason") or r.get("fault") or r.get("joint"))
    return 0 if status == "simulation" else 1


if __name__ == "__main__":
    raise SystemExit(main())
