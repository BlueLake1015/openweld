"""One way to reach the machine, real or simulated.

The operator screen, `openweld run`, the calibration and the acceptance test all
work on a Station, so they behave the same in both cases.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import abc
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .io.base import Clock, RealClock, WeldIO, WeldIOStatus
from .io.gantry import Gantry, ProfileScanner
from .machine import Machine
from .weld import Job, Mode


@dataclass
class Devices:
    gantry: Gantry
    io: WeldIO
    scanner: ProfileScanner
    clock: Clock

    def attach(self, sequence) -> None:
        """The simulated plate and arc follow the sequence that is running."""


class Station(abc.ABC):
    simulated = True
    machine: Machine

    @abc.abstractmethod
    def status(self) -> WeldIOStatus:
        """Supervisor state while no job is running."""

    @abc.abstractmethod
    def problems(self) -> list[str]:
        """Why the motion controller is not ready. Empty when it is on and homed."""

    @abc.abstractmethod
    def position(self) -> tuple[float, float, float]: ...

    @abc.abstractmethod
    def devices(self, job: Job, mode: Mode):
        """Context manager that yields Devices for one job. The scanner laser is on inside it."""

    def switch_on(self) -> None:  # noqa: B027
        """Leave E-stop and switch the motors on."""

    def home(self) -> None:  # noqa: B027
        """Drive to the home switches."""

    def reset(self) -> bool:
        """Clear a supervisor fault."""
        return True

    def lift(self) -> None:  # noqa: B027
        """Raise the torch to the safe height."""

    def close(self) -> None:  # noqa: B027
        pass


class RealStation(Station):
    """LinuxCNC, the supervisor board and the scanner. LinuxCNC must already be running."""

    simulated = False

    def __init__(self, machine: Machine, port: str, folder: Path, scanner_options: dict | None = None):
        from .io.linuxcnc import LinuxCNCGantry
        from .io.supervisor import SupervisorWeldIO

        self.machine, self.clock = machine, RealClock()
        self.options = scanner_options or {}
        self.io = SupervisorWeldIO(port)
        try:
            self.gantry = LinuxCNCGantry(machine, self.clock, folder)
        except Exception:
            self.io.close()
            raise

    def status(self) -> WeldIOStatus:
        return self.io.status()

    def problems(self) -> list[str]:
        return self.gantry.ready()

    def position(self):
        g = self.gantry.state()
        return g.x, g.y, g.z

    def switch_on(self) -> None:
        self.gantry.switch_on()

    def home(self) -> None:
        self.gantry.home()

    def reset(self) -> bool:
        return self.io.reset_faults()

    def lift(self) -> None:
        g = self.gantry.state()
        z = min(g.nominal[2] + self.machine.safe_lift_mm, self.machine.axes["Z"].max)
        self.gantry.follow([g.nominal, (*g.nominal[:2], z)], 5.0)
        while self.gantry.state().moving:
            self.gantry.heartbeat()
            self.clock.sleep(0.02)

    @contextmanager
    def devices(self, job: Job, mode: Mode) -> Iterator[Devices]:
        from .io.scancontrol import ScanControl, ScanSettings

        s = self.machine.scanner
        settings = ScanSettings(rate_hz=s.rate_hz, **self.options)
        scanner = ScanControl(settings, self.clock, half_width_mm=s.half_width_mm, half_range_mm=s.half_range_mm)
        try:
            yield Devices(self.gantry, self.io, scanner, self.clock)
        finally:
            scanner.close()  # laser off

    def close(self) -> None:
        for device in (self.gantry, self.io):
            device.close()


@dataclass
class _SimDevices(Devices):
    cell: object

    def attach(self, sequence) -> None:
        self.cell.sequence = sequence

    def torch_error(self) -> dict:
        return self.cell.torch_error()


class SimStation(Station):
    """The simulated cell. A new plate lies in the fixture for every job.

    `speed` 1 is real time, 0 is as fast as possible. `switches` are the operator's
    controls: estop, door, key, gas, fume and trip, true when in the good position.
    """

    def __init__(self, machine: Machine, speed: float = 0.0, plate: dict | None = None, seed: int = 1, truth: dict | None = None):
        self.machine, self.speed, self.plate, self.seed = machine, speed, plate or {}, seed
        # Where the scanner really is, whatever the machine file says. Keys as in its scanner section.
        s = machine.scanner
        self.truth = {"lead_mm": s.lead_mm, "offset_y_mm": s.offset_y_mm, "offset_z_mm": s.offset_z_mm, "clock_offset_s": s.clock_offset_s, **(truth or {})}
        self.pin_radius = 0.0  # calibration pin instead of a contact tip
        self.tip_error = (0.0, 0.0, 0.0)
        self.switches = {"estop": True, "door": True, "key": False, "gas": True, "fume": True, "trip": True}
        self.cell = None
        self.on = self.homed = False
        self.fault = "NONE"
        self.where = machine.park
        self.faults: list[tuple[str, float]] = []  # to break during the next job
        self.last_arc: float | None = None

    def set_switch(self, name: str, good: bool) -> None:
        if name not in self.switches:
            raise ValueError(f"unknown switch {name}")
        self.switches[name] = bool(good)
        if name in ("estop", "door") and not good:
            self.on = False
            if self.cell:
                self.cell.gantry.sim_fail("estop")
        if self.cell:
            self.cell.welder._inputs(self._inputs())

    def _inputs(self) -> str:
        s = self.switches
        rows = {"estop": s["estop"] and s["door"], "door": s["door"], "gas": s["gas"], "fume": s["fume"], "trip": s["trip"]}
        return f"key={'LIVE' if s['key'] else 'DRY'} " + " ".join(f"{k}={int(v)}" for k, v in rows.items())

    def status(self) -> WeldIOStatus:
        s = self.switches
        return WeldIOStatus(
            state="FAULT" if self.fault != "NONE" else "IDLE", estop_ok=s["estop"] and s["door"], key_live=s["key"], door_closed=s["door"],
            gas_ok=s["gas"], fume_ok=s["fume"], trip_ok=s["trip"], motion_ok=self.on, touch=True, fault=self.fault, unlock=self._cool(),
        )  # fmt: skip

    def _cool(self) -> bool:
        """The door stays locked for a while after the last arc."""
        if self.last_arc is None or not self.speed:
            return True
        return (time.monotonic() - self.last_arc) * self.speed >= self.machine.welder.door_after_s

    def problems(self) -> list[str]:
        out = []
        if not (self.switches["estop"] and self.switches["door"]):
            out.append("E-stop is active")
        if not self.on:
            out.append("machine is off")
        if not self.homed:
            out.append("machine is not homed")
        return out

    def position(self):
        return self.where

    def switch_on(self) -> None:
        if not (self.switches["estop"] and self.switches["door"]):
            raise RuntimeError("E-stop is active")
        self.on = True

    def home(self) -> None:
        if not self.on:
            raise RuntimeError("machine is off")
        self.homed = True

    def reset(self) -> bool:
        self.fault = "NONE"
        return True

    @contextmanager
    def devices(self, job: Job, mode: Mode) -> Iterator[Devices]:
        from .sim.cell import SimCell, SimClock, plate_for

        speed = self.speed

        class Paced(SimClock):
            def sleep(self, dt: float) -> None:
                super().sleep(dt)
                if speed:
                    time.sleep(dt / speed)

        plate = plate_for(job, job.seams[0], **self.plate)
        mode = Mode.SIM_ARC if Mode(mode) == Mode.LIVE else Mode(mode)
        cell = SimCell(self.machine, job, mode, plate, self.seed, clock=Paced())
        self._connect(cell)
        try:
            yield _SimDevices(cell.gantry, cell.welder, cell.scanner, cell.clock, cell)
        finally:
            self._disconnect(cell)
            cell.close()

    def _connect(self, cell) -> None:
        cell.welder._inputs(self._inputs())
        s, real = self.machine.scanner, self.truth
        cell.scanner.true_offset = (real["lead_mm"] - s.lead_mm, real["offset_y_mm"] - s.offset_y_mm, real["offset_z_mm"] - s.offset_z_mm)
        cell.scanner.clock_error_s = real["clock_offset_s"]
        cell.welder.pin_radius, cell.welder.tip_error = self.pin_radius, self.tip_error
        for kind, at in self.faults:
            cell.fail(kind, at)
        self.faults = []
        self.cell = cell

    def _disconnect(self, cell) -> None:
        self.fault = cell.welder.status().fault if not cell.welder.link_down else "NONE"
        g = cell.gantry.state()
        self.where = (g.x, g.y, g.z)
        if cell.welder.arc_log:
            self.last_arc = time.monotonic()
        if g.fault and g.fault < 60:
            self.on = False
        self.cell = None
