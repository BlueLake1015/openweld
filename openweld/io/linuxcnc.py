"""Gantry driver for LinuxCNC. The same code runs the simulated and the real machine.

Straight moves are MDI commands. Longer paths are G-code programs in machine
coordinates. Seam corrections go to the real-time component `ow_seam`, which
applies them through LinuxCNC's external offsets and stops the motion itself if
they stop coming. Needs LinuxCNC's own Python modules `linuxcnc` and `hal`.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from bisect import bisect_left
from collections import deque
from pathlib import Path

import numpy as np

from ..machine import Machine
from .base import Clock
from .gantry import Gantry, GantryState


class LinuxCNCGantry(Gantry):
    simulated = False

    def __init__(self, machine: Machine, clock: Clock, folder: Path):
        import hal
        import linuxcnc

        self.m, self.clock, self.folder = machine, clock, Path(folder)
        self.lc, self.hal = linuxcnc, hal
        self.comp = hal.component("openweld")
        self.comp.ready()
        self.cmd, self.stat, self.err = linuxcnc.command(), linuxcnc.stat(), linuxcnc.error_channel()
        self.messages: list[str] = []
        self.queue: deque = deque()
        self.sent = self.beats = self.programs = 0
        self.mode = None
        self.serial = 0
        self.failed = 0
        self.expect_on = self.tracking = False
        self.times: list[float] = []
        self.poses: list[tuple[float, float, float]] = []
        self._cached: GantryState | None = None
        self.release()

    # ----------------------------------------------------------- helpers
    def _set(self, pin: str, value) -> None:
        self.hal.set_p("ow-seam." + pin, repr(float(value)) if isinstance(value, float) else str(int(value)))

    def _errors(self) -> None:
        while item := self.err.poll():
            kind, text = item
            if kind not in (self.lc.NML_ERROR, self.lc.OPERATOR_ERROR):
                continue
            self.messages.append(text.strip())
            joint = re.search(r"joint (\d) following error", text)
            if joint:
                self.failed = {0: 51, 1: 52, 2: 52, 3: 53}[int(joint[1])]
            elif not self.failed:
                self.failed = 56

    def _send(self, action, *args) -> None:
        """LinuxCNC takes 20 to 40 ms to accept a command, so beat on both sides of it."""
        self.heartbeat()
        action(*args)
        self.heartbeat()
        self.serial = self.cmd.serial
        self._cached = None

    def _until(self, ready, what: str, limit: float = 3.0) -> None:
        """Wait inside a command while keeping the correction heartbeat alive."""
        end = self.clock.now() + limit
        while True:
            self.stat.poll()
            if self.stat.echo_serial_number == self.serial and ready():
                return
            self._errors()
            if self.clock.now() > end or self.failed:
                raise RuntimeError(f"LinuxCNC: {what} failed ({'; '.join(self.messages[-2:]) or 'timeout'})")
            self.heartbeat()
            self.clock.sleep(0.002)

    def _switch(self, mode) -> None:
        if self.mode != mode:
            self._send(self.cmd.mode, mode)
            self._until(lambda: self.stat.task_mode == mode, "mode change")
            self.mode = mode

    def ready(self) -> list[str]:
        """Reasons why the machine cannot be used yet."""
        self.stat.poll()
        out = []
        if self.stat.estop:
            out.append("E-stop is active")
        if not self.stat.enabled:
            out.append("machine is off")
        if not all(self.stat.homed[:4]):
            out.append("machine is not homed")
        self.expect_on = not out
        return out

    def switch_on(self) -> None:
        """Leave E-stop and switch the motors on. Only on the operator's request."""
        self.failed, self.expect_on, self.mode = 0, False, None
        self.messages.clear()
        for target in (self.lc.STATE_ESTOP_RESET, self.lc.STATE_ON):
            self._send(self.cmd.state, target)
            self._until(lambda target=target: self.stat.task_state == target, "switching on")

    def home(self) -> None:
        """Find the home switches: Z up first, then X, then both Y motors."""
        self.expect_on, self.mode = False, None
        self._send(self.cmd.mode, self.lc.MODE_MANUAL)
        self._until(lambda: self.stat.task_mode == self.lc.MODE_MANUAL, "manual mode")
        self._send(self.cmd.teleop_enable, 0)  # a homed machine must go back to single joints first
        self._until(lambda: self.stat.motion_mode == self.lc.TRAJ_MODE_FREE, "joint mode")
        self._send(self.cmd.home, -1)
        self.clock.sleep(0.1)
        self._until(lambda: all(self.stat.homed[:4]) and not any(self.stat.joint[j]["homing"] for j in range(4)), "homing", 90)

    # --------------------------------------------------------- interface
    def state(self) -> GantryState:
        t = self.clock.now()
        if self._cached is not None and t - self._cached.t < 0.001:
            return self._cached
        g = self.hal.get_value
        self.stat.poll()
        self._errors()
        s = self.stat
        x, y1, y2, z = (g(f"joint.{j}.pos-fb") for j in range(4))
        busy = (
            s.echo_serial_number != self.serial
            or s.state != self.lc.RCS_DONE
            or s.interp_state != self.lc.INTERP_IDLE
            or not s.inpos
            or s.queue > 0
        )
        fault = g("ow-seam.fault-code")
        if self.expect_on and not s.enabled:
            fault = self.failed or 55
        elif self.tracking and g("motion.eoffset-limited"):
            fault = fault or 50
        elif abs(y1 - y2) > 0.2:
            fault = fault or 54
        fault = fault or self.failed
        self._cached = GantryState(
            t, x, (y1 + y2) / 2, z, y2,
            tuple(g(f"axis.{a}.pos-cmd") for a in "xyz"),
            busy and bool(s.enabled), int(fault), int(g("ow-seam.accepted")), bool(g("ow-seam.finished")),
            (g("ow-seam.want-y"), g("ow-seam.want-z")), (g("axis.y.eoffset"), g("axis.z.eoffset")),
        )  # fmt: skip
        self.times.append(t)
        self.poses.append((x, (y1 + y2) / 2, z))
        if len(self.times) > 40000:  # keep the last few minutes
            del self.times[:20000], self.poses[:20000]
        return self._cached

    def pose_at(self, t: float):
        i = bisect_left(self.times, t)
        if i >= len(self.times) or (i == 0 and self.times[0] != t):
            return None
        a, b = self.times[max(i - 1, 0)], self.times[i]
        if b - a > 0.1:
            return None  # too long without a reading to interpolate
        u = (t - a) / (b - a) if b > a else 1.0
        return tuple(p + u * (q - p) for p, q in zip(self.poses[max(i - 1, 0)], self.poses[i], strict=True))

    def follow(self, points, speed: float) -> None:
        points = np.asarray(points, dtype=float)
        if not np.isfinite(points).all() or np.max(abs(points[0] - self.state().nominal)) > 0.01:
            raise ValueError("path does not start at the current position")
        # G53 ignores work and tool offsets that someone may have left in the controller.
        moves = [f"G53 G1 X{x:.4f} Y{y:.4f} Z{z:.4f} F{speed * 60:.3f}" for x, y, z in points[1:]]
        setup = "G21 G90 G94 G40 G49 G64 P0.02"
        if len(moves) == 1:
            self._switch(self.lc.MODE_MDI)
            self._send(self.cmd.mdi, setup)
            self._send(self.cmd.mdi, moves[0])
            return
        self.programs += 1
        path = self.folder / f"path{self.programs}.ngc"
        path.write_text("\n".join([setup, *moves, "M2", ""]))
        self._switch(self.lc.MODE_AUTO)
        self._send(self.cmd.program_open, str(path))
        self._until(lambda: self.stat.file == str(path), "program load")
        self._send(self.cmd.auto, self.lc.AUTO_RUN, 0)

    def stop(self) -> None:
        self._send(self.cmd.abort)

    def track(self, first_x: float, end_x: float) -> None:
        self.release()
        self._set("first-x", float(first_x))
        self._set("end-x", float(end_x))
        self._set("heartbeat", self.beats)
        self._set("run", 1)
        self.tracking = True

    def correct(self, seq: int, knot) -> None:
        self.queue.append((seq, knot))
        self._pump()

    def _pump(self) -> None:
        """Hand over one correction at a time. The component confirms each one."""
        if self.queue and self.hal.get_value("ow-seam.accepted") == self.sent:
            seq, k = self.queue.popleft()
            self._set("knot-x", float(k.x))
            self._set("knot-y", float(k.dy))
            self._set("knot-z", float(k.dz))
            self._set("last-knot", k.final)
            self._set("seq", seq)  # last, so the component never sees half a correction
            self.sent = seq

    def release(self) -> None:
        self.queue.clear()
        self.sent = 0
        self.tracking = False
        for pin in ("run", "clear", "seq", "last-knot"):
            self._set(pin, 0)

    def clear_seam_fault(self) -> None:
        self.queue.clear()
        self._set("clear", 1)
        end = self.clock.now() + 0.5
        while self.hal.get_value("ow-seam.fault-code") and self.clock.now() < end:
            self.clock.sleep(0.002)
        self._cached = None

    def heartbeat(self) -> None:
        self.beats = (self.beats + 1) % 2**31
        self._set("heartbeat", self.beats)
        self._pump()

    def estop_ok(self) -> bool:
        return not self.stat.estop

    def hold_brake(self, closed: bool) -> None:
        self.hal.set_p("and2.1.in1", str(int(not closed)))

    def allow_door(self, allowed: bool) -> None:
        if self.hal.component_exists("and2"):  # only in the configuration for the real card
            self.hal.set_p("and2.0.in1", str(int(allowed)))

    def close(self) -> None:
        self.allow_door(False)
        self.release()
        self.comp.exit()
