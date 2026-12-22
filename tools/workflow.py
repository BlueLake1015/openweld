"""Revisioned local simulation jobs. No field-device transport or machine approval."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import pwd
import re
import sqlite3
import subprocess
from pathlib import Path

import numpy as np

from openweld.tracking.metric import KINDS
from openweld.tracking.spatial import calibrate
from tools.coupled import coupled
from tools.digital_trial import run as variable_path
from tools.integration import FAULTS, review
from tools.metric_trials import fixture
from tools.moving_trial import CASES as MOVING_CASES
from tools.moving_trial import run as moving_trial
from tools.station_trial import EXPECTED, run
from tools.travel_review import check, intervals, layout, rail_limits, simulator
from tools.variable_trial import CASES, simulate

ROLES = ("designer", "reviewer", "operator", "observer", "administrator")
STREAM = "streamed groove"
VARIABLE = "variable feed"
MOVING = "moving bursts"
COUPLED = "LinuxCNC bursts"
MODES = (STREAM, VARIABLE, MOVING, COUPLED, *KINDS)


def scenarios(mode):
    if mode == COUPLED:
        return {**MOVING_CASES, "jitter": 0}
    if mode == MOVING:
        return MOVING_CASES
    if mode == VARIABLE:
        return CASES
    if mode == STREAM:
        return EXPECTED
    if mode not in KINDS:
        raise ValueError("invalid mode")
    return FAULTS


HOME = (77.0, 290.0, 128.0)


def actor(roles):
    login = pwd.getpwuid(os.getuid()).pw_name
    role = roles.get(login, "observer")
    if role not in ROLES:
        raise ValueError("unrecognized role")
    return login, role


def label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", value):
        raise ValueError("Use 1–64 letters, digits, dots, underscores or dashes")
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def teaching(points):
    if not isinstance(points, list) or len(points) > 100:
        raise ValueError("invalid point list")
    lo, hi, _ = simulator("t30.ini")
    for p in points:
        if len(p) != 3 or not all(
            type(v) in (int, float) and a <= v <= b for v, a, b in zip(p, lo, hi, strict=True)
        ):
            raise ValueError("outside simulated T30 volume")
    if points:
        model = layout()
        findings = check([HOME, *points], intervals(*model), rail_limits(*model))
        if findings["added_box_candidates"] or min(findings["rail_end_margins_mm"].values()) <= 0:
            raise ValueError("possible modeled interference")


def project_sensor(pose, point, fiducials):
    """Fixed tool orientation, translated by the current virtual carriage pose."""
    if len(point) != 3 or any(type(v) not in (int, float) or not np.isfinite(v) for v in point):
        raise ValueError("enter three finite sensor coordinates")
    teaching([pose])
    fit = calibrate(fiducials)
    local = np.array(fit["sensor_to_tool"]) @ [*point, 1]
    result = (local[:3] + pose).round(6).tolist()
    teaching([pose, result])
    return result


def policy_identity(policy):
    data = json.loads(Path(policy).read_text())
    if not isinstance(data, dict) or not all(isinstance(k, str) and v in ROLES for k, v in data.items()):
        raise ValueError("invalid review roles")
    return actor(data)


class Desk:
    def __init__(self, path, user, role, *, policy=None):
        self.policy = policy
        if role not in ROLES or not user:
            raise ValueError("invalid identity")
        self.user, self.role = user, role
        self.db = sqlite3.connect(path)
        if self.db.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
            self.db.close()
            raise ValueError("unrecognized desk version")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS recipes(
            id INTEGER PRIMARY KEY, name TEXT, rev INTEGER, author TEXT, content TEXT,
            digest TEXT, reviewer TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(name, rev));
        CREATE TABLE IF NOT EXISTS runs(
            id INTEGER PRIMARY KEY, recipe INTEGER REFERENCES recipes(id), part TEXT,
            operator TEXT, scenario TEXT, status TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS history(
            id INTEGER PRIMARY KEY, who TEXT, action TEXT, detail TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
        """)

    def require(self, role):
        if self.policy and policy_identity(self.policy) != (self.user, self.role):
            raise PermissionError("Role changed. Reopen this station.")
        if self.role != role:
            raise PermissionError(f"Requires {role} role")

    def log(self, action, detail):
        self.db.execute(
            "INSERT INTO history(who,action,detail) VALUES (?,?,?)", (self.user, action, detail)
        )

    def recipes(self):
        return [dict(row) for row in self.db.execute("SELECT * FROM recipes ORDER BY id DESC")]

    def current(self, rid):
        row = self.db.execute("SELECT * FROM recipes WHERE id=?", (rid,)).fetchone()
        if row is None:
            raise ValueError("select a job revision")
        if self.db.execute(
            "SELECT 1 FROM recipes WHERE name=? AND rev>?", (row["name"], row["rev"])
        ).fetchone():
            raise ValueError("superseded revision")
        if hashlib.sha256(row["content"].encode()).hexdigest() != row["digest"]:
            raise ValueError("changed recipe")
        return row

    def save(self, name, mode, job, seed, big, points, fiducials=None):
        self.require("designer")
        label(name)
        if (
            mode not in MODES
            or type(job) != int
            or not 1 <= job <= 1000
            or type(seed) != int
            or not 0 <= seed <= 999999
            or type(big) != bool
        ):
            raise ValueError("invalid recipe")
        teaching(points)
        fit = calibrate(fiducials) if fiducials is not None else None
        content = encode(
            {
                "mode": mode,
                "job": job,
                "seed": seed,
                "big": big,
                "points": points,
                "fit": fit,
                "fiducials": fiducials,
                "machine_release": False,
            }
        )
        digest = hashlib.sha256(content.encode()).hexdigest()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            rev = self.db.execute(
                "SELECT coalesce(max(rev),0)+1 FROM recipes WHERE name=?", (name,)
            ).fetchone()[0]
            key = self.db.execute(
                "INSERT INTO recipes(name,rev,author,content,digest) VALUES (?,?,?,?,?)",
                (name, rev, self.user, content, digest),
            ).lastrowid
            self.log("draft", f"{name} r{rev} {digest}")
        return key

    def approve(self, rid):
        self.require("reviewer")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.current(rid)
            if row["author"] == self.user or row["reviewer"]:
                raise ValueError("independent review required once")
            self.db.execute("UPDATE recipes SET reviewer=? WHERE id=?", (self.user, rid))
            self.log("review", f"Simulation only · revision {rid} · {row['digest']}")

    def withdraw(self, rid):
        self.require("reviewer")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.current(rid)
            if row["reviewer"] != self.user:
                raise PermissionError("Only the reviewer can withdraw this approval")
            self.db.execute("UPDATE recipes SET reviewer=NULL WHERE id=?", (rid,))
            self.log("withdraw", f"Revision {rid} · {row['digest']}")

    def execute(self, rid, part, case):
        self.require("operator")
        label(part)
        row = self.current(rid)
        if not row["reviewer"]:
            raise ValueError("unreviewed job")
        if self.user in (row["author"], row["reviewer"]):
            raise PermissionError("A separate operator is required")
        job = json.loads(row["content"])
        online = job["mode"] == STREAM
        if case not in scenarios(job["mode"]):
            raise ValueError("unknown scenario")
        # No recipe edits or point lists are forwarded to a physical device.
        try:
            if job["mode"] in (MOVING, COUPLED):
                runner = coupled if job["mode"] == COUPLED else moving_trial
                result, trace, *_ = runner(case, job["seed"], job["big"], job["job"])
                result["trace"] = trace
                fault = result["fault"]
            elif job["mode"] == VARIABLE:
                data = variable_path(job["seed"], inject=False)
                result, _ = simulate(data, case, job["job"], job["big"])
                result["section_sizes"] = data["summary"]["segments"]
                fault = result["fault"]
            elif online:
                result, _ = run(case, job["seed"], job["big"], job["job"])
                fault = result["plc_fault"]
            else:
                data, _ = fixture(job["mode"], job["seed"], 60)
                result = review(data, case, job["job"], job["big"])
                fault = result["fault"]
            status = "latched" if fault else "completed"
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
            status = "rejected"
            result = {"reason": str(exc), "machine_release": False}
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.require("operator")
            current = self.current(rid)
            if current["digest"] != row["digest"] or current["reviewer"] != row["reviewer"]:
                raise ValueError("job changed during run")
            result["revision_digest"] = row["digest"]
            result["reviewed_by"] = row["reviewer"]
            key = self.db.execute(
                "INSERT INTO runs(recipe,part,operator,scenario,status,detail) VALUES (?,?,?,?,?,?)",
                (rid, part, self.user, case, status, encode(result)),
            ).lastrowid
            self.log(
                "simulation" if status == "completed" else "alarm",
                f"Run {key} · {part} · {case} · {status}",
            )
        return key, status, result

    def service(self, note):
        self.require("operator")
        if not note.strip() or len(note) > 250:
            raise ValueError("service note required")
        with self.db:
            self.log("service", note.strip())

    def snapshot(self):
        runs = [dict(row) for row in self.db.execute("SELECT * FROM runs ORDER BY id DESC")]
        history = [dict(row) for row in self.db.execute("SELECT * FROM history ORDER BY id DESC")]
        last = next((r["id"] for r in history if r["action"] == "service"), 0)
        return {
            "simulation_only": True,
            "machine_release": False,
            "recipes": self.recipes(),
            "runs": runs,
            "history": history,
            "alarms": sum(r["status"] != "completed" for r in runs),
            "since_service": sum(
                h["action"] in ("alarm", "simulation") for h in history if h["id"] > last
            ),
        }
