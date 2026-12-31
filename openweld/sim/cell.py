"""Simulated welding cell: gantry, plate, laser scanner, MIG power source, supervisor.

The motion planner, the correction code and the weld supervisor are the real
C/C++ sources, run on the PC. The plate, the scanner image, the arc and the axis
response are simple models. They do not predict weld quality, heat distortion
of a real part, or real scanner behaviour near an arc.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import subprocess
from bisect import bisect_left
from dataclasses import dataclass, field

import numpy as np

from ..io.base import Clock, WeldIO, WeldIOStatus
from ..io.gantry import Gantry, GantryState, Profile, ProfileScanner
from ..io.supervisor import parse_status
from ..machine import Machine
from ..process.wps import Groove
from ..weld import Job, Mode, Seam, WeldSequence
from .native import binary


class SimClock(Clock):
    """Simulated time. `sleep` advances every device in fixed steps."""

    STEP_MS = 5

    def __init__(self):
        self.ms = 0
        self.hooks = []

    def now(self) -> float:
        return self.ms / 1000

    def sleep(self, dt: float) -> None:
        for _ in range(max(1, round(dt * 1000 / self.STEP_MS))):
            self.ms += self.STEP_MS
            for hook in self.hooks:
                hook()


class _Process:
    def __init__(self, name: str):
        self.p = subprocess.Popen([binary(name)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def send(self, text: str) -> None:
        self.p.stdin.write(text + "\n")

    def read(self) -> str:
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f"simulator stopped with code {self.p.wait(timeout=5)}")
        return line.rstrip("\n")

    def close(self) -> None:
        if self.p.poll() is None:
            self.p.stdin.close()
            self.p.wait(timeout=5)
        self.p.stdout.close()


class SimGantry(Gantry):
    simulated = True

    def __init__(self, clock: SimClock, machine: Machine):
        self.clock, self.m = clock, machine
        self.proc = _Process("gantry")
        offsets = [v * machine.offset_ratio(k) for k in "YZ" for v in (machine.axes[k].speed, machine.axes[k].accel)]
        limits = [v for k in "XYZ" for v in (machine.axes[k].min, machine.axes[k].max)]
        self.proc.send("INIT " + " ".join(map(str, [*machine.park, *limits, *offsets])))
        self.estop = False
        self.times: list[float] = []
        self.poses: list[tuple[float, float, float]] = []
        self._advance()
        clock.hooks.append(self._advance)

    def _advance(self) -> None:
        self.proc.send(f"STEP {self.clock.STEP_MS}")
        v = self.proc.read().split()
        f = list(map(float, v[1:]))
        t = self.clock.now()
        self._state = GantryState(
            t, f[1], (f[2] + f[3]) / 2, f[4], f[3], tuple(f[5:8]), bool(f[8]), int(f[9]), int(f[10]), bool(f[11]),
            (f[12], f[13]), (f[14], f[15]),
        )
        self.times.append(t)
        self.poses.append((f[1], (f[2] + f[3]) / 2, f[4]))

    def state(self) -> GantryState:
        if self.estop and not self._state.fault:
            return GantryState(**{**self._state.__dict__, "fault": 55})
        return self._state

    def pose_at(self, t: float):
        i = bisect_left(self.times, t)
        if i == 0 or i >= len(self.times):
            return self.poses[i] if i < len(self.times) and self.times[i] == t else None
        a, b = self.times[i - 1], self.times[i]
        u = (t - a) / (b - a)
        return tuple(p + u * (q - p) for p, q in zip(self.poses[i - 1], self.poses[i], strict=True))

    def follow(self, points, speed: float) -> None:
        accel = min(self.m.axes["X"].accel, self.m.axes["Z"].accel)
        rows = "\n".join(f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in points)
        self.proc.send(f"PATH {len(points)} {speed} {accel}\n{rows}")
        self._state = GantryState(**{**self._state.__dict__, "moving": True})

    def stop(self) -> None:
        self.proc.send("STOP")

    def track(self, first_x: float, end_x: float) -> None:
        t = self.m.tracking
        self.proc.send(
            f"SEAM {first_x} {end_x} {t.max_y_mm} {t.max_z_mm} {t.max_slope} 1.5 {t.guard_mm} {t.lag_mm} {t.host_timeout_ms}"
        )

    def correct(self, seq: int, knot) -> None:
        self.proc.send(f"KNOT {seq} {knot.x:.6f} {knot.dy:.6f} {knot.dz:.6f} {int(knot.final)}")

    def release(self) -> None:
        self.proc.send("RELEASE")

    def clear_seam_fault(self) -> None:
        self.proc.send("CLEAR")
        self._advance_state_only()

    def _advance_state_only(self) -> None:
        self._state = GantryState(**{**self._state.__dict__, "fault": self._state.fault if self._state.fault < 60 else 0})

    def heartbeat(self) -> None:
        self.proc.send("BEAT")

    brake_works = True

    def hold_brake(self, closed: bool) -> None:
        if closed and self.brake_works:
            self.proc.send("FAIL z")
        elif not closed:
            self.proc.send("FAIL none")

    def estop_ok(self) -> bool:
        return not self.estop

    def sim_fail(self, kind: str) -> None:
        if kind == "estop":  # the contactors take the motor power away, whatever the program does
            self.estop = True
            self.proc.send("STOP")
        else:
            self.proc.send(f"FAIL {kind}")

    def close(self) -> None:
        self.proc.close()


@dataclass
class Plate:
    """The real joint. It may differ from the program and it can move during welding."""

    joint: Groove
    start_x: float
    end_x: float
    y: float  # groove centre at the seam start
    z: float  # plate surface at the seam start
    slope_y: float = 0.0  # mm per mm along the seam
    slope_z: float = 0.0
    wave_mm: float = 0.0  # sideways waviness of the prepared edge
    tilt: float = 0.0  # across the joint
    shift: tuple[float, float] = (0.0, 0.0)  # moves between scan and welding
    heat: tuple[float, float] = (0.0, 0.0)  # drift while welding, reached slowly
    heat_time_s: float = 15.0
    tacks: list[tuple[float, float]] = field(default_factory=list)  # filled X ranges
    hidden_from: float | None = None  # groove not visible beyond this X
    jump_at: tuple[float, float] | None = None  # X, mm: groove steps sideways
    overhang_mm: float = 10.0  # plate beyond the seam ends
    arc_s: float = 0.0  # accumulated arc time
    shifted: bool = False

    def centre(self, x):
        d = np.asarray(x, dtype=float) - self.start_x
        grown = 1 - np.exp(-self.arc_s / self.heat_time_s)
        on = float(self.shifted)
        y = self.y + self.slope_y * d + self.wave_mm * np.sin(2 * np.pi * d / 80) + on * self.shift[0] + grown * self.heat[0]
        if self.jump_at is not None:
            y = y + np.where(np.asarray(x) >= self.jump_at[0], self.jump_at[1], 0.0)
        return y, self.z + self.slope_z * d + on * self.shift[1] + grown * self.heat[1]

    def surface(self, x: float, y):
        """Top of the material at (x, y), or NaN off the plate."""
        y = np.asarray(y, dtype=float)
        if not self.start_x - self.overhang_mm <= x <= self.end_x + self.overhang_mm:
            return np.full(y.shape, np.nan)
        cy, cz = self.centre(x)
        j = self.joint
        side = abs(y - cy)
        depth = np.clip((j.width_mm / 2 - side) / j.wall, 0, j.depth_mm)
        if any(a <= x <= b for a, b in self.tacks):
            depth = np.minimum(depth, 0.35 * j.depth_mm)
        elif self.hidden_from is not None and x >= self.hidden_from:
            depth = np.zeros_like(depth)
        else:
            depth = np.where(side < j.gap_mm / 2, j.thickness_mm, depth)
        return cz + self.tilt * (y - cy) - depth


class SimScanner(ProfileScanner):
    """Laser line images with noise, missing parts and arc spatter."""

    POINTS = 400

    def __init__(self, clock: SimClock, gantry: SimGantry, plate: Plate, machine: Machine, seed: int):
        self.clock, self.gantry, self.plate, self.s = clock, gantry, plate, machine.scanner
        self.rng = np.random.default_rng(seed)
        self.period = round(1000 / self.s.rate_hz / clock.STEP_MS) * clock.STEP_MS
        self.true_offset = (0.0, 0.0, 0.0)  # mounting error the settings do not know
        self.clock_error_s = 0.0
        self.latency_s = 0.04
        self.arc_on = lambda: False
        self.dead = False
        self.glare = 1.0
        self.queue: list[tuple[float, Profile]] = []
        clock.hooks.append(self._expose)

    def _expose(self) -> None:
        if self.clock.ms % self.period or self.dead:
            return
        g, rng = self.gantry.state(), self.rng
        ex, ey, ez = self.true_offset
        y = np.linspace(-self.s.half_width_mm, self.s.half_width_mm, self.POINTS)
        zero = g.z + self.s.offset_z_mm + ez
        z = self.plate.surface(g.x + self.s.lead_mm + ex, g.y + self.s.offset_y_mm + ey + y) - zero
        z = z + rng.normal(0, 0.03, y.size)
        z[rng.random(y.size) < 0.02] = np.nan
        if self.arc_on():
            if rng.random() < 0.08 * self.glare:  # whole frame washed out
                z[rng.random(y.size) < 0.7] = np.nan
            spatter = rng.random(y.size) < 0.02 * self.glare
            z[spatter] += rng.uniform(0.5, 6, spatter.sum())
        z[abs(z) > self.s.half_range_mm] = np.nan
        delay = self.latency_s + rng.uniform(0, 0.02)
        now = self.clock.now()
        self.queue.append((now + delay, Profile(now + self.clock_error_s, y, z)))

    def poll(self) -> list[Profile]:
        now = self.clock.now()
        ready = [p for t, p in self.queue if t <= now]
        self.queue = [q for q in self.queue if q[0] > now]
        return ready


class SimWelder(WeldIO):
    """The real supervisor firmware, connected to a simple MIG power source model."""

    def __init__(self, clock: SimClock, gantry: SimGantry, plate: Plate, key_live: bool, wire_mm: float = 1.0):
        self.clock, self.gantry, self.plate = clock, gantry, plate
        self.wire_mm = wire_mm
        self.proc = _Process("supervisor")
        self.trigger = self.sense = self.arc = self.stuck_off = self.blown = self.link_down = False
        self.mains = False  # contactor KM3
        self.obeys = True  # False: the arc keeps burning although the trigger is off
        self.wire_stuck = self.stubbed = False
        self.burnt_mm = 0.0  # wire that melted back after the last arc
        self.pin_radius = 0.0  # calibration pin instead of the wire
        self.noise_a = 0.0  # random part of the current
        self.rng = np.random.default_rng(5)
        self.tip_error = (0.0, 0.0, 0.0)  # the real tip against where the machine believes it is
        self.trigger_ms = 0
        self.current = 0.0
        self.pass_current = 130.0
        self.filled_mm = 0.0  # earlier passes have raised the groove floor by this much
        self.events: list[str] = []
        self.arc_log: list[tuple[float, float, float, float]] = []  # t and torch position with arc on
        self.both_on = False
        self._inputs(f"key={'LIVE' if key_live else 'DRY'}")
        clock.hooks.append(self._advance)

    def _exchange(self, text: str) -> str | None:
        """Send one protocol or test line. Returns the reply, if there is one."""
        self.proc.send(text)
        self.proc.send("@OUT")
        reply = None
        while True:
            line = self.proc.read()
            if line.startswith("@OUT"):
                out = dict(kv.split("=") for kv in line.split()[1:])
                self.trigger, self.sense, self.mains = (out[k] == "1" for k in ("trig", "sense", "welder"))
                self.setting_mv = int(out["feed"]), int(out["volt"])
                self.both_on |= self.trigger and self.sense
                return reply
            if line.startswith("EV "):
                self.events.append(f"{self.clock.now():.3f} {line}")
            elif line.startswith("@ERR"):
                raise RuntimeError(line)
            else:
                reply = line

    def _inputs(self, text: str) -> None:
        self._exchange("@IN " + text)

    def _tip_height(self) -> float:
        """Wire tip above the material below it."""
        g = self.gantry.state()
        x, y, z = (a + b for a, b in zip((g.x, g.y, g.z), self.tip_error, strict=True))
        r = self.pin_radius
        top = np.concatenate([self.plate.surface(x + dx, y + np.array([-r, 0.0, r])) for dx in ((-r, 0.0, r) if r else (0.0,))])
        if not np.isfinite(top).any():
            return np.inf
        floor = float(self.plate.centre(x)[1]) - self.plate.joint.depth_mm + self.filled_mm
        return z - max(float(np.nanmax(top)), floor)

    def _advance(self) -> None:
        now = self.clock.ms
        was_on = self.trigger
        h = self._tip_height()
        if not self.mains:
            self.arc, self.current = False, 0.0
        elif not self.obeys and self.arc:
            pass  # a welded contact in the power source
        elif self.trigger:
            fed = now - self.trigger_ms - 250  # gas first, then the wire feeds
            if not self.arc and fed > 0 and not self.stuck_off and not self.blown and h < 0.03 * fed + 1:
                self.arc = True
                self.burnt_mm = 4.0
            if self.arc and (h > 8 or self.blown):
                self.arc = False
            self.current = max(0.0, self.pass_current - 4 * h + self.noise_a * self.rng.normal()) if self.arc else 0.0
        else:
            self.arc, self.current = False, 0.0
        touch = int(not self.sense or h + self.burnt_mm <= 0 or self.wire_stuck)
        volt = (20 if self.stubbed else 200) if self.arc else 0
        self._inputs(f"i={round(self.current * 10)} v={volt} touch={touch}")
        self._exchange(f"@T +{self.clock.STEP_MS}")
        if self.trigger and not was_on:
            self.trigger_ms = now
        if self.arc and self.trigger:
            g = self.gantry.state()
            self.plate.arc_s += self.clock.STEP_MS / 1000
            self.arc_log.append((self.clock.now(), g.x, g.y, g.z))

    def _command(self, text: str) -> str | None:
        if self.link_down:
            raise OSError("supervisor link lost")
        before = self.trigger
        reply = self._exchange(text)
        if self.trigger and not before:
            self.trigger_ms = self.clock.ms
        return reply

    def status(self) -> WeldIOStatus:
        return parse_status(self._command("STATUS"))

    def _ok(self, text: str) -> bool:
        return (self._command(text) or "").startswith("OK")

    def arm(self) -> bool:
        return self._ok("ARM")

    def disarm(self) -> None:
        self._command("DISARM")

    def set_sense(self, on: bool) -> bool:
        return self._ok(f"SENSE {int(on)}")

    def set_trigger(self, on: bool) -> bool:
        return self._ok(f"TRIG {int(on)}")

    def set_welder(self, feed_mv: int, volt_mv: int) -> bool:
        return self._ok(f"SET {feed_mv} {volt_mv}")

    def heartbeat(self) -> None:
        self._command("HB")

    def reset_faults(self) -> bool:
        return self._ok("RESET")

    def configure(self, key: str, value: int) -> int:
        if not self._ok(f"CFG {key} {int(value)}"):
            raise RuntimeError(f"supervisor refused {key}={value}")
        return int(value)

    def close(self) -> None:
        self.proc.close()


FAULT_KINDS = (
    "estop", "door", "key_dry", "arc_lost", "no_arc", "scanner_dead", "seam_hidden", "seam_jump", "scanner_late",
    "y_stall", "skew", "link_lost", "trip", "motion_lost", "fume_lost", "gas_lost", "stubbed", "arc_stuck", "wire_stuck",
)  # fmt: skip


class SimCell:
    """Everything needed to run one job in simulation."""

    def __init__(self, machine: Machine, job: Job, mode: Mode, plate: Plate | None = None, seed=1, gantry=None, clock=None):
        self.machine, self.job, self.mode = machine, job, Mode(mode)
        seam = job.seams[0]
        self.plate = plate or plate_for(job, seam)
        self.clock = clock or SimClock()
        self.gantry = gantry or SimGantry(self.clock, machine)
        self.hang_report: dict | None = None
        self.scanner = SimScanner(self.clock, self.gantry, self.plate, machine, seed)
        self.welder = SimWelder(self.clock, self.gantry, self.plate, mode != Mode.DRY_RUN, job.wps.wire_mm)
        self.scanner.arc_on = lambda: self.welder.arc
        self.pending: list[tuple[str, float]] = []
        self.sequence = WeldSequence(
            self.gantry, self.welder, self.scanner, self.clock, machine, mode, operator_ack=mode != Mode.DRY_RUN
        )
        self.clock.hooks.append(self._supervise)

    def fail(self, kind: str, at_mm: float) -> None:
        """Inject a fault once the torch has travelled `at_mm` along the first pass."""
        if kind not in FAULT_KINDS:
            raise ValueError(f"unknown fault {kind}; use one of {', '.join(FAULT_KINDS)}")
        self.pending.append((kind, at_mm))

    def _supervise(self) -> None:
        phase = self.sequence.phase
        if phase in ("RUN_UP", "LOWER"):
            self.plate.shifted = True
        if phase == "LOWER":
            self.welder.pass_current = self.sequence.wp.current_a
            self.welder.filled_mm = self.sequence.wp.offset_z_mm
        g = self.gantry.state()
        for item in list(self.pending):
            kind, at = item
            early = kind == "no_arc" and phase == "LOWER"
            # A negative distance breaks something during the run-up, before the arc.
            running = phase == "TRAVEL" or (at < 0 and phase == "RUN_UP" and self.sequence.tracker is not None)
            if early or (running and g.x >= self.plate.start_x + at):
                self.pending.remove(item)
                self._break(kind, g)

    def _break(self, kind: str, g: GantryState) -> None:
        w, ahead = self.welder, g.x + self.machine.scanner.lead_mm
        if kind == "estop":
            w._inputs("estop=0")
            self.gantry.sim_fail(kind)
        elif kind == "door":
            w._inputs("door=0")
        elif kind == "key_dry":
            w._inputs("key=DRY")
        elif kind == "arc_lost":
            w.blown = True
        elif kind == "no_arc":
            w.stuck_off = True
        elif kind == "scanner_dead":
            self.scanner.dead = True
        elif kind == "seam_hidden":
            self.plate.hidden_from = ahead
        elif kind == "seam_jump":
            self.plate.jump_at = (ahead, 2.0)
        elif kind == "scanner_late":
            self.scanner.latency_s = 0.4
        elif kind == "y_stall":
            self.gantry.sim_fail("y")
        elif kind == "skew":
            self.gantry.sim_fail("skew")
        elif kind == "link_lost":
            w.link_down = True
        elif kind in ("trip", "motion_lost", "fume_lost", "gas_lost"):
            w._inputs(f"{kind.split('_')[0]}=0")
        elif kind == "stubbed":
            w.stubbed = True
        elif kind == "arc_stuck":
            w.obeys = False
        elif kind == "wire_stuck":
            w.wire_stuck = True

    def hang_at(self, at_mm: float) -> None:
        """Freeze the welding program for one second and record what the machine does."""
        sleep = self.clock.sleep

        def freeze(dt):
            sleep(dt)
            if self.hang_report is None and self.welder.arc and self.gantry.state().x > self.plate.start_x + at_mm:
                start = self.clock.now()
                self.hang_report = {}
                sleep(1.0)
                g = self.gantry.state()
                self.hang_report = {"fault": g.fault, "arc_for_s": self.welder.arc_log[-1][0] - start, "x": g.x}
                self.hang_report["trigger"] = self.welder.trigger

        self.clock.sleep = freeze

    def run(self):
        return self.sequence.run(self.job)

    def torch_error(self) -> dict:
        """True torch position against the true joint while the arc was on, per pass."""
        out = {}
        log = np.array(self.welder.arc_log)
        if not len(log):
            return out
        parts = np.split(log, np.flatnonzero(np.diff(log[:, 0]) > 1.0) + 1)
        for wp, part in zip(self.job.wps.passes, parts, strict=False):
            y, z = self.plate_history(part[:, 0], part[:, 1])
            depth = self.job.wps.groove.depth_mm
            ey = part[:, 2] - y - wp.offset_y_mm
            if wp.weave_mm:  # judge the middle of the weave
                n = max(1, round(wp.weave_length_mm / wp.travel_speed_mm_s / (self.clock.STEP_MS / 1000)))
                ey = np.convolve(ey, np.ones(n) / n, mode="valid") if n < ey.size else ey[:0] + 0
            ez = part[:, 3] - (z - depth + wp.offset_z_mm)
            out[wp.name] = {
                "side_rms": float(np.sqrt(np.mean(ey**2))) if ey.size else 0.0,
                "side_max": float(abs(ey).max(initial=0)),
                "height_rms": float(np.sqrt(np.mean(ez**2))),
                "height_max": float(abs(ez).max()),
            }
        return out

    def plate_history(self, t, x):
        """Joint position at the moment the torch was there."""
        log = np.array(self.welder.arc_log)
        step = self.clock.STEP_MS / 1000
        now = self.plate.arc_s
        y, z = np.empty(len(t)), np.empty(len(t))
        for i, (ti, xi) in enumerate(zip(t, x, strict=True)):
            self.plate.arc_s = (np.searchsorted(log[:, 0], ti) + 1) * step
            y[i], z[i] = self.plate.centre(xi)
        self.plate.arc_s = now
        return y, z

    def close(self) -> None:
        self.gantry.close()
        self.welder.close()

    def __enter__(self) -> SimCell:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def plate_for(job: Job, seam: Seam, **changes) -> Plate:
    """A plate lying exactly where the job expects it, plus any changes."""
    d = np.subtract(seam.end, seam.start)
    base = dict(
        joint=job.wps.groove, start_x=seam.start[0], end_x=seam.end[0], y=seam.start[1], z=seam.start[2],
        slope_y=d[1] / d[0], slope_z=d[2] / d[0],
    )  # fmt: skip
    return Plate(**{**base, **changes})
