"""Run jobs on a station, one at a time, in a thread of their own.

The operator screen and `openweld run` only look at `snapshot` and call the few
methods here. Every job leaves a record with its settings, events and results.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import hashlib
import json
import subprocess
import threading
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import __version__
from .help import explain
from .io.base import Operator
from .job import load_job
from .station import Station
from .weld import JobResult, Mode, WeldSequence

PHASES = {
    "PREPARE": "Waiting for you", "PREFLIGHT": "Checking", "ARM": "Arming", "SCAN": "Scanning the seam", "TOUCH_CHECK": "Touching the plate",
    "RUN_UP": "Moving to the start", "LOWER": "Lowering the torch", "ARC_START": "Starting the arc", "DWELL": "Starting the arc",
    "TRAVEL": "Welding", "CRATER": "Filling the crater", "ARC_OFF": "Arc off", "WIRE_CHECK": "Checking the wire", "LIFT": "Lifting the torch",
    "INTERPASS": "Pause between passes", "PARK": "Parking", "DISARM": "Finishing", "SAFE_STOP": "Stopping", "DONE": "Finished",
}  # fmt: skip


class ScreenOperator(Operator):
    """Questions wait here until somebody answers them on the screen or keyboard."""

    def __init__(self):
        self.question: str | None = None
        self.number = 0
        self._answer: bool | None = None

    def ask(self, question: str) -> None:
        self._answer, self.number, self.question = None, self.number + 1, question

    def reply(self, number: int, yes: bool) -> bool:
        """Answer question `number`. An answer to an older question does not count."""
        if self.question is None or number != self.number:
            return False
        self._answer = bool(yes)
        return True

    def answer(self) -> bool | None:
        if self._answer is not None:
            self.question = None
        return self._answer


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _revision() -> str:
    root = Path(__file__).resolve().parents[1]
    p = subprocess.run(["git", "-C", root, "describe", "--always", "--dirty"], capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else "unknown"


class Runner:
    def __init__(self, station: Station, records: Path | None = None):
        self.station, self.records = station, records
        self.operator = ScreenOperator()
        self.sequence: WeldSequence | None = None
        self.thread: threading.Thread | None = None
        self.result: JobResult | None = None
        self.record: Path | None = None
        self.message = ""
        self.job_path: Path | None = None
        self.job = None
        self._lock = threading.Lock()
        self._busy = ""
        self._clean: tuple | None = None  # last clean dry run, if no records are kept
        self._dry: tuple[float, bool] = (float("-inf"), False)

    DRY_RUN_VALID_H = 12

    def _fingerprint(self) -> tuple[str, str]:
        import yaml

        text = self.job_path.read_text()
        machine = self.job_path.parent / yaml.safe_load(text)["machine"]
        return _sha(text), _sha(machine.read_text())

    def dry_run_done(self) -> bool:
        """A clean dry run of exactly this job and machine file within the last hours, and no collision since."""
        if self.job is None:
            return False
        wanted, now = self._fingerprint(), time.time()
        if self.records is None:
            return self._clean == wanted
        for path in sorted(self.records.glob("*.json"), reverse=True)[:200]:
            if now - path.stat().st_mtime > self.DRY_RUN_VALID_H * 3600:
                break
            try:
                d = json.loads(path.read_text())
                known = d["simulated"] == self.station.simulated and "fault" in d["result"]
            except (ValueError, KeyError, TypeError, OSError):
                continue  # an acceptance report, or a damaged file
            if not known:
                continue
            if d["result"]["fault"] == "TRIP":  # the torch may have moved
                return False
            if d["result"]["mode"] == "DRY_RUN" and (d["job"]["sha256"], d["machine"]["sha256"]) == wanted:
                return bool(d["result"]["success"])
        return False

    # ------------------------------------------------------------ actions
    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def load(self, path: str | Path) -> None:
        if self.running:
            raise RuntimeError("a job is running")
        job, machine = load_job(path)
        if machine != self.station.machine:
            raise RuntimeError(f"{path}: the job was written for other machine settings")
        self.job, self.job_path, self.result, self.message = job, Path(path), None, ""

    def start(self, mode: Mode | str, name: str = "", qualified: bool = False) -> None:
        """`qualified`: the named operator confirms being qualified for live welding."""
        mode = Mode(mode)
        with self._lock:
            if self.running or self._busy:
                raise RuntimeError("the machine is busy")
            if self.job is None:
                raise RuntimeError("no job loaded")
            if mode != Mode.DRY_RUN and not (name.strip() and qualified):
                raise RuntimeError("welding needs the name of a qualified operator")
            if mode != Mode.DRY_RUN and not self.dry_run_done():
                raise RuntimeError("first do a clean dry run of this job")
            if waiting := self.station.problems():
                raise RuntimeError("; ".join(waiting))
            self.result = self.sequence = None
            self.message = ""
            self.operator = ScreenOperator()
            self.thread = threading.Thread(target=self._work, args=(mode, name.strip(), qualified), daemon=True)
            self.thread.start()

    def _work(self, mode: Mode, name: str, qualified: bool) -> None:
        started = datetime.now().astimezone()
        try:
            job, machine = load_job(self.job_path)  # again, in case the file was edited
            with self.station.devices(job, mode) as d:
                real = Mode.SIM_ARC if mode == Mode.LIVE and self.station.simulated else mode
                seq = WeldSequence(d.gantry, d.io, d.scanner, d.clock, machine, real, qualified, self.operator)
                d.attach(seq)
                self.sequence = seq
                self.result = seq.run(job)
        except Exception as e:  # noqa: BLE001 - shown to the operator
            self.message = f"{type(e).__name__}: {e}"
            self.result = JobResult(self.job.name, mode.value, False, "DEVICE", self.message, [], [], 0.0)
        if self.result.mode == Mode.DRY_RUN.value or self.result.fault == "TRIP":
            self._clean = self._fingerprint() if self.result.success else None
        if self.records:
            self._save(started, name)
        self._dry = (float("-inf"), False)

    def _save(self, started: datetime, name: str) -> None:
        def source(path: Path) -> dict:
            text = path.read_text()
            return {"file": path.name, "sha256": _sha(text), "text": text}

        import yaml

        job_text = source(self.job_path)
        machine_file = self.job_path.parent / yaml.safe_load(job_text["text"])["machine"]
        data = {
            "started": started.isoformat(timespec="seconds"),
            "operator": name,
            "simulated": self.station.simulated,
            "software": {"openweld": __version__, "revision": _revision()},
            "job": job_text,
            "machine": source(machine_file),
            "result": asdict(self.result),
        }
        try:
            self.records.mkdir(parents=True, exist_ok=True)
            path = self.records / f"{started:%Y-%m-%d_%H%M%S}_{self.result.job}.json"
            part = path.with_suffix(".part")
            part.write_text(json.dumps(data, indent=1, default=float))
            part.replace(path)
            self.record = path
        except OSError as e:
            self.message = f"The record could not be saved: {e}"

    def stop(self) -> None:
        """Arc off, stop, lift. Not an emergency stop."""
        if self.sequence and self.running:
            self.sequence.stop_requested = True

    def answer(self, number: int, yes: bool) -> bool:
        return self.operator.reply(number, yes)

    def action(self, name: str) -> None:
        """Switch on, home, reset or lift, while no job runs."""
        calls = {"switch_on": self.station.switch_on, "home": self.station.home, "reset": self.station.reset, "lift": self.station.lift}
        with self._lock:
            if self.running or self._busy:
                raise RuntimeError("the machine is busy")
            self._busy = name
        try:
            self.message = ""
            if calls[name]() is False:
                raise RuntimeError("the supervisor refused the reset")
        finally:
            self._busy = ""

    def wait(self, timeout: float | None = None) -> JobResult | None:
        self.thread.join(timeout)
        return self.result

    # ------------------------------------------------------------ display
    def snapshot(self) -> dict:
        seq = self.sequence if self.running else None
        out: dict = {"time": time.time(), "simulated": self.station.simulated, "running": self.running, "busy": self._busy, "message": self.message}
        st = getattr(seq, "st", None) if seq else None
        g = getattr(seq, "g", None) if seq else None
        problems = []
        if st is None and not self.running and not self._busy:
            try:
                st, problems = self.station.status(), self.station.problems()
            except Exception as e:  # noqa: BLE001
                out["message"] = f"{type(e).__name__}: {e}"
        out["problems"] = problems
        if st is not None:
            out["io"] = {
                "estop": st.estop_ok, "door": st.door_closed, "key": "LIVE" if st.key_live else "DRY", "gas": st.gas_ok, "fume": st.fume_ok,
                "trip": st.trip_ok, "motion": st.motion_ok, "arc": st.arc_ok, "amps": round(st.current_a), "volts": round(st.voltage_v, 1),
                "fault": st.fault, "unlock": st.unlock,
            }  # fmt: skip
        try:
            out["position"] = [round(v, 1) for v in ((g.x, g.y, g.z) if g else self.station.position())] if not self._busy else None
        except Exception:  # noqa: BLE001
            out["position"] = None
        if self.job:
            out["job"] = {
                "file": str(self.job_path), "name": self.job.name, "wps": self.job.wps.name,
                "passes": [{"name": p.name, "feed": p.wire_feed_m_min, "volts": p.voltage_v, "speed": p.travel_speed_mm_s} for p in self.job.wps.passes],
            }  # fmt: skip
            if not self.running:
                if time.monotonic() - self._dry[0] > 2:  # reading the records on every refresh would be slow
                    self._dry = (time.monotonic(), self.dry_run_done())
                out["dry_run_done"] = self._dry[1]
        if seq:
            phase = seq.phase
            out["phase"], out["doing"] = phase, PHASES.get(phase, phase)
            out["mode"], out["pass"] = seq.mode.value, seq.wp.name if seq.wp else None
            out["progress"] = round(seq.progress, 3) if phase == "TRAVEL" else None
            if seq.mode == Mode.DRY_RUN and phase in ("LOWER", "ARC_START", "DWELL", "TRAVEL", "CRATER", "ARC_OFF"):
                out["doing"] = "Dry run along the seam"
            question = self.operator.question
            if question:
                out["question"] = {"number": self.operator.number, "text": question}
        if self.sequence and self.sequence.knots:
            out["seam"] = {"length": round(self.sequence.seam_length, 1), "points": self.sequence.knots}
        if self.result and not self.running:
            r = self.result
            title, what = explain(r.fault) if r.fault else ("Finished", "")
            out["result"] = {
                "success": r.success, "mode": r.mode, "fault": r.fault, "detail": r.detail, "title": title, "do": what, "seconds": r.cycle_time_s,
                "passes": [asdict(p) for s in r.seams for p in s.passes], "record": str(self.record) if self.record else None,
            }  # fmt: skip
        return out
