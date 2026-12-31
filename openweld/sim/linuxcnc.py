"""Run the simulated cell on a real LinuxCNC controller with simulated motors.

LinuxCNC runs in real time as an ordinary user in its own sandbox: no hardware,
no network, no real-time priority. Build it first with tools/build_linuxcnc.sh.

`run` is called from outside and starts LinuxCNC. LinuxCNC then starts `child`
as its user interface, which welds the job and writes the result.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from ..io.linuxcnc import LinuxCNCGantry
from ..io.linuxcnc_config import write
from ..machine import Machine, load_machine
from ..station import SimStation, _SimDevices
from ..weld import Mode
from .cell import SimCell, SimClock, plate_for
from .native import ROOT

BUILD = Path(os.environ.get("OPENWELD_LINUXCNC", ROOT / "build/linuxcnc"))


def available() -> bool:
    return (BUILD / "run.sh").exists()


class LiveClock(SimClock):
    """Wall clock. Simulated devices are stepped to keep up with it."""

    def __init__(self):
        super().__init__()
        self.start = time.monotonic()

    def now(self) -> float:
        return time.monotonic() - self.start

    def sleep(self, dt: float) -> None:
        end = self.now() + dt
        while True:
            while self.ms + self.STEP_MS <= self.now() * 1000:
                self.ms += self.STEP_MS
                for hook in self.hooks:
                    hook()
            left = end - self.now()
            if left <= 0:
                return
            time.sleep(min(left, 0.002))


class SimLinuxCNC(LinuxCNCGantry):
    """The LinuxCNC driver on simulated motors."""

    simulated = True

    def __init__(self, *args):
        super().__init__(*args)
        if not self.hal.component_exists("ow_axis"):
            raise RuntimeError("this is not the simulated machine")

    def prepare(self) -> None:
        self.switch_on()
        self.home()
        if self.ready():
            raise RuntimeError(", ".join(self.ready()))

    brake_works = True

    def hold_brake(self, closed: bool) -> None:
        self.hal.set_p("ow-axis.3.stuck", str(int(closed and self.brake_works)))

    def sim_fail(self, kind: str) -> None:
        if kind in ("y", "skew"):
            for j in (1, 2) if kind == "y" else (2,):
                self.hal.set_p(f"ow-axis.{j}.stuck", "1")
        elif kind == "estop":
            subprocess.run(["halcmd", "sets", "estop-ok", "0"], check=True)


class LinuxCNCStation(SimStation):
    """The simulated station with motion by the real LinuxCNC. Lives inside its sandbox."""

    def __init__(self, machine: Machine, folder: Path, **kw):
        super().__init__(machine, **kw)
        self.clock = LiveClock()
        self.gantry = SimLinuxCNC(machine, self.clock, folder)

    def set_switch(self, name: str, good: bool) -> None:
        super().set_switch(name, good)
        if name in ("estop", "door"):
            level = int(self.switches["estop"] and self.switches["door"])
            subprocess.run(["halcmd", "sets", "estop-ok", str(level)], check=True)
            time.sleep(0.2)

    def problems(self) -> list[str]:
        return self.gantry.ready()

    def position(self):
        g = self.gantry.state()
        return g.x, g.y, g.z

    def switch_on(self) -> None:
        for j in range(4):
            self.gantry.hal.set_p(f"ow-axis.{j}.stuck", "0")
        self.gantry.switch_on()

    def home(self) -> None:
        self.gantry.home()

    @contextmanager
    def devices(self, job, mode):
        hooks = list(self.clock.hooks)
        self.clock.ms = int(self.clock.now()) * 1000  # do not replay idle time. Whole seconds keep the frame pattern
        self.gantry.release()
        mode = Mode.SIM_ARC if Mode(mode) == Mode.LIVE else Mode(mode)
        cell = SimCell(self.machine, job, mode, plate_for(job, job.seams[0], **self.plate), self.seed, self.gantry, self.clock)
        self._connect(cell)
        self.clock.sleep(0.05)  # catch up before anything is armed
        try:
            yield _SimDevices(cell.gantry, cell.welder, cell.scanner, cell.clock, cell)
        finally:
            self._disconnect(cell)
            self.clock.hooks[:] = hooks
            cell.welder.close()


def run(spec: dict, timeout: float = 240) -> dict:
    """Weld one job. `spec`: job, mode, and optionally passes, options, plate, seed, fault."""
    if not available():
        raise RuntimeError("LinuxCNC is not built. Run tools/build_linuxcnc.sh first.")
    (BUILD / "run").mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="job-", dir=BUILD / "run"))
    try:
        start = folder / "start.sh"
        start.write_text(f'#!/bin/bash\ncd "{ROOT}"\nexec "{sys.executable}" -m openweld.sim.linuxcnc "{folder}"\n')
        start.chmod(0o755)
        (folder / "spec.json").write_text(json.dumps({**spec, "job": str(Path(spec["job"]).resolve())}))
        from ..job import load_job

        _, machine = load_job(spec["job"])
        write(machine, folder, str(start))
        with (folder / "log.txt").open("w") as log:
            p = subprocess.Popen([BUILD / "run.sh", folder], stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            try:
                p.wait(timeout)
            except subprocess.TimeoutExpired:
                p.kill()  # ends the whole sandbox
                p.wait()
                raise RuntimeError("LinuxCNC run took too long") from None
        result = folder / "result.json"
        if not result.exists():
            raise RuntimeError("LinuxCNC run failed:\n" + "\n".join((folder / "log.txt").read_text().splitlines()[-25:]))
        return json.loads(result.read_text())
    finally:
        if not os.environ.get("OPENWELD_KEEP_RUNS"):
            shutil.rmtree(folder, ignore_errors=True)


def accept(folder: Path, spec: dict, machine: Machine) -> None:
    from dataclasses import asdict

    from ..accept import Acceptance
    from ..io.base import Operator

    station = LinuxCNCStation(machine, folder)
    station.switch_on()
    station.home()
    test = Acceptance(station, spec["job"], Operator(), None, "", True)
    test.run(set(spec["accept"]) or None)
    part = folder / "result.part"
    part.write_text(json.dumps({"results": [asdict(r) for r in test.results], "messages": station.gantry.messages}))
    part.replace(folder / "result.json")


def child(folder: Path) -> None:
    from ..job import load_job

    spec = json.loads((folder / "spec.json").read_text())
    job, machine = load_job(spec["job"])
    job.wps.passes = job.wps.passes[: spec.get("passes", len(job.wps.passes))]
    job.wps.interpass_wait_s = spec.get("interpass_wait_s", job.wps.interpass_wait_s)
    if "weave" in spec:
        job.wps.passes = [replace(p, **spec["weave"]) if i else p for i, p in enumerate(job.wps.passes)]
    for key, value in spec.get("options", {}).items():
        setattr(job, key, value)
    if "accept" in spec:
        return accept(folder, spec, machine)
    clock = LiveClock()
    gantry = SimLinuxCNC(machine, clock, folder)
    gantry.prepare()
    plate = plate_for(job, job.seams[0], **spec.get("plate", {}))
    with SimCell(machine, job, spec["mode"], plate, spec.get("seed", 1), gantry, clock) as cell:
        for kind, at in spec.get("faults", []):
            cell.fail(kind, at)
        if "hang_at_mm" in spec:
            cell.hang_at(spec["hang_at_mm"])
        r = cell.run()
        clock.sleep(0.5)
        g = gantry.state()
        result = {
            "result": json.loads(r.to_json()),
            "error": cell.torch_error(),
            "arc_log_end": cell.welder.arc_log[-1] if cell.welder.arc_log else None,
            "trigger": cell.welder.trigger,
            "both_relays": cell.welder.both_on,
            "moving": g.moving,
            "position": [g.x, g.y, g.z],
            "hang": cell.hang_report,
            "messages": gantry.messages,
        }
    part = folder / "result.part"
    part.write_text(json.dumps(result))
    part.replace(folder / "result.json")


if __name__ == "__main__":
    load_machine()  # fail early on a broken machine file
    child(Path(sys.argv[1]))
