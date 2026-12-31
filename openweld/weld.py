"""Welding sequence for the gantry: scan, check, then weld each pass.

    PREPARE  PREFLIGHT  ARM  SCAN  TOUCH_CHECK
    first pass:   RUN_UP  LOWER  ARC_START  DWELL  TRAVEL (live tracking)  CRATER  ARC_OFF  WIRE_CHECK  LIFT
    later passes: INTERPASS  LOWER  ARC_START  DWELL  TRAVEL (path of the first pass)  CRATER  ARC_OFF  WIRE_CHECK  LIFT
    PARK  DISARM

Modes
    DRY_RUN  key in DRY, arc impossible. The torch travels above the plate with the
             touch circuit on, so any contact is caught. Always run this first.
    LIVE     key in LIVE, real arc. Qualified operator and safety validation only.
    SIM_ARC  simulation only: runs the arc steps without hardware.

Any fault turns the arc off first, then stops the motion.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from enum import Enum

import numpy as np

from .io.base import Clock, Operator, WeldIO
from .io.gantry import FAULTS, Gantry, ProfileScanner
from .machine import Machine
from .process.wps import THERMAL_EFFICIENCY, WeldPass, WeldProcedure
from .tracking.arc import ArcBalance, length, weave
from .tracking.groove import NoGroove
from .tracking.live import LiveTracker, SeamPath, TrackingLost, build_path, locate


class Mode(str, Enum):
    DRY_RUN = "DRY_RUN"
    LIVE = "LIVE"
    SIM_ARC = "SIM_ARC"


class WeldFault(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code, self.detail = code, detail


@dataclass(frozen=True)
class Seam:
    """Expected weld start and end at the plate surface, machine mm. +X is travel."""

    name: str
    start: tuple[float, float, float]
    end: tuple[float, float, float]


@dataclass
class Job:
    name: str
    wps: WeldProcedure
    seams: list[Seam]
    scan_speed: float = 10.0
    air_speed: float = 20.0
    clear_mm: float = 3.0  # torch tip above the plate while scanning and in dry runs
    live_tracking: bool = True  # off: the first pass follows the scan only, for comparison
    touch_check: bool = True
    touch_beside_mm: float = 5.0  # from the groove edge
    touch_tolerance_mm: float = 0.8


@dataclass
class PassResult:
    name: str
    tracked: bool
    completed: bool = False
    arc_time_s: float = 0.0
    travel_mm: float = 0.0
    speed_mm_s: float = 0.0
    mean_current_a: float | None = None
    mean_voltage_v: float | None = None
    heat_input_j_mm: float | None = None
    arc_balance_a: float | None = None  # largest difference between left and right while weaving
    max_correction_mm: tuple[float, float] = (0.0, 0.0)
    readings: int = 0
    rejected: dict = field(default_factory=dict)
    longest_coast_mm: float = 0.0


@dataclass
class SeamResult:
    name: str
    scan_readings: int = 0
    scan_rejected: dict = field(default_factory=dict)
    bridged_mm: float = 0.0
    touch_error_mm: float | None = None
    passes: list[PassResult] = field(default_factory=list)


@dataclass
class JobResult:
    job: str
    mode: str
    success: bool
    fault: str | None
    detail: str
    seams: list[SeamResult]
    events: list[dict]
    cycle_time_s: float

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=1, default=float)


# Faults after which the gantry is healthy and the torch should leave the weld.
LIFT_AFTER = {"ARC_LOST", "NO_ARC", "DRAG", "TRACKING", "NO_CONTACT", "TOUCH_MISMATCH", "TOUCH_CIRCUIT", "SCAN", "STOPPED", "OPERATOR", "ARC_BALANCE"}


class WeldSequence:
    POLL = 0.01  # s

    def __init__(
        self,
        gantry: Gantry,
        io: WeldIO,
        scanner: ProfileScanner,
        clock: Clock,
        machine: Machine,
        mode: Mode = Mode.DRY_RUN,
        operator_ack: bool = False,
        operator: Operator | None = None,
    ):
        self.gantry, self.io, self.scanner, self.clock, self.machine = gantry, io, scanner, clock, machine
        self.mode = Mode(mode)
        self.operator_ack = operator_ack
        self.operator = operator or Operator()
        self.phase = "IDLE"
        self.events: list[dict] = []
        self.tracker: LiveTracker | None = None
        self.path: SeamPath | None = None
        self.wp: WeldPass | None = None  # pass being welded
        self._t0 = 0.0
        self._arc_expected = False
        self._watch_contact = False
        self._arc_low: float | None = None
        self._currents: list[tuple[float, float]] | None = None
        self.stop_requested = False  # set from another thread, e.g. the operator screen
        self.progress = 0.0  # share of the current pass
        self.knots: list[list[float]] = []  # corrections of the tracked pass for the screen: x, sideways, height
        self.seam_length = 0.0
        self._welded = False  # an arc has burnt in this job, so the wire length is unknown

    # ------------------------------------------------------------ logging
    def _log(self, event: str, **data) -> None:
        self.events.append({"t": round(self.clock.now() - self._t0, 3), "phase": self.phase, "event": event, **data})

    def _enter(self, phase: str) -> None:
        self.phase = phase
        self._log("enter")

    # -------------------------------------------------------- supervision
    def _check(self) -> None:
        st = self.st = self.io.status()
        g = self.g = self.gantry.state()
        if self.stop_requested:
            raise WeldFault("STOPPED", "stopped on the screen")
        if not st.estop_ok or not self.gantry.estop_ok():
            raise WeldFault("ESTOP", "E-stop chain open")
        if not st.door_closed:
            raise WeldFault("DOOR", "cell door open")
        if st.fault != "NONE":
            raise WeldFault(st.fault, "reported by the weld supervisor")
        if g.fault:
            name = FAULTS.get(g.fault, str(g.fault))
            raise WeldFault("TRACKING" if g.fault >= 60 else "MOTION", name)
        if self.mode == Mode.LIVE and not st.key_live:
            raise WeldFault("KEY", "key turned to DRY during a live job")
        if self.mode == Mode.DRY_RUN and (st.key_live or st.trigger_on):
            raise WeldFault("KEY", "arc enabled during a dry run")
        if self._arc_expected and not st.arc_ok:
            # Short dips are normal. The supervisor uses the same time limit.
            if self._arc_low is None:
                self._arc_low = self.clock.now()
            elif self.clock.now() - self._arc_low > self.job.wps.arc_lost_timeout_s:
                raise WeldFault("ARC_LOST", f"{st.current_a:.0f} A")
        else:
            self._arc_low = None
        if self._watch_contact and st.sense_on and st.touch:
            raise WeldFault("DRAG", "torch touched the work during the dry run")
        if self._currents is not None:
            self._currents.append((st.current_a, st.voltage_v))

    def _frames(self, code: str) -> list:
        """A lost scanner is no reason to leave the torch in the weld: it ends like lost tracking."""
        try:
            return self.scanner.poll()
        except Exception as e:  # noqa: BLE001
            raise WeldFault(code, f"scanner: {e}") from None

    def _track(self) -> None:
        now = self.clock.now()
        offset = self.machine.scanner.clock_offset_s
        for p in self._frames("TRACKING"):
            pose = self.gantry.pose_at(p.capture_s - offset)
            if pose is not None:
                self.tracker.frame(p, pose, now + offset)
        try:
            knots = self.tracker.advance(self.g.x + self.machine.scanner.lead_mm, now + offset)
        except TrackingLost as e:
            raise WeldFault("TRACKING", str(e)) from None
        for seq, k in enumerate(knots, len(self.tracker.knots) - len(knots) + 1):
            self.gantry.correct(seq, k)
            self.knots.append([round(float(k.x - self.path.x[0]), 1), round(float(k.dy), 3), round(float(k.dz), 3)])

    def _tick(self) -> None:
        self.io.heartbeat()
        self.gantry.heartbeat()
        self.clock.sleep(self.POLL)
        self._check()
        if self.tracker is not None and not self.tracker.complete:
            self._track()

    def _wait(self, seconds: float) -> None:
        end = self.clock.now() + seconds
        while self.clock.now() < end - 1e-9:
            self._tick()

    def _settle(self) -> None:
        """Wait until motion has stopped and the machine is where it should be."""
        end = self.clock.now() + 3.0
        while True:
            self._tick()
            g = self.g
            error = max(
                abs(g.x - g.nominal[0]),
                abs(g.y - g.nominal[1] - g.offset[0]),
                abs(g.z - g.nominal[2] - g.offset[1]),
                abs(g.offset[0] - g.want[0]),
                abs(g.offset[1] - g.want[1]),
            )
            if not g.moving and error < 0.02:
                return
            if self.clock.now() > end:
                raise WeldFault("MOTION", "position did not settle")

    # ----------------------------------------------------------- operator
    def _ask(self, question: str) -> None:
        """Wait for the operator. Before arming nothing is supervised, so the door may be open."""
        armed = self.phase != "PREPARE"
        self._log("question", text=question)
        self.operator.ask(question)
        while (answer := self.operator.answer()) is None:
            if armed:
                self._tick()
            else:
                if self.stop_requested:
                    raise WeldFault("STOPPED", "stopped on the screen")
                self.gantry.heartbeat()
                self.clock.sleep(0.05)
        self._log("answer", yes=answer)
        if not answer:
            raise WeldFault("OPERATOR", "stopped by the operator")

    def _settings(self, wp: WeldPass) -> str:
        return f"Set the welder for pass '{wp.name}': wire feed {wp.wire_feed_m_min} m/min, {wp.voltage_v} V."

    def _prepare(self) -> None:
        self._enter("PREPARE")
        wps, dry = self.job.wps, self.mode == Mode.DRY_RUN
        self._ask(f"Plates clamped and return cable connected? Wire cut to {wps.stickout_mm:.0f} mm from the contact tip?")
        if not dry:
            self._ask("Gas open? Nothing flammable near the cell?")
            if self.machine.welder.settings == "manual":
                self._ask(self._settings(wps.passes[0]))
        self._ask("Nobody in the cell, door closed, reset pressed?")

    # ------------------------------------------------------------- motion
    def _run(self, points, speed: float, each=None) -> bool:
        """Follow points. `each()` runs every poll and may return True to stop early."""
        points = np.asarray(points, dtype=float)
        if not all(self.machine.inside(*p) for p in points):
            raise WeldFault("MOTION", "path leaves the machine travel")
        length = float(np.linalg.norm(np.diff(points, axis=0), axis=1).sum())
        if length < 1e-6:
            return False
        self.gantry.follow(points, speed)
        end = self.clock.now() + length / speed * 1.2 + 5
        while True:
            self._tick()
            if each is not None and each():
                self.gantry.stop()
                while self.gantry.state().moving:
                    self._tick()
                return True
            if not self.g.moving:
                self._settle()
                return False
            if self.clock.now() > end:
                raise WeldFault("MOTION", f"timeout in {self.phase}")

    def _to(self, x=None, y=None, z=None, speed=None, each=None) -> bool:
        n = self.gantry.state().nominal
        goal = [n[i] if v is None else v for i, v in enumerate((x, y, z))]
        m = self.machine
        limit = m.plan_speed("Z") if x is None and y is None else min(self.job.air_speed, m.plan_speed("Y"))
        return self._run([n, goal], min(speed or limit, limit), each)

    def _above(self, x: float, y: float, surface: float) -> None:
        """Lift, cross over at a safe height, then come down to the clearance height."""
        high = surface + self.machine.safe_lift_mm
        self._to(z=max(high, self.gantry.state().nominal[2]))
        self._to(x=x, y=y)
        self._to(z=surface + self.job.clear_mm)

    # -------------------------------------------------------------- steps
    def _scan(self, seam: Seam, result: SeamResult) -> SeamPath:
        self._enter("SCAN")
        lead, joint = self.machine.scanner.lead_mm, self.job.wps.groove
        a, b = np.array(seam.start), np.array(seam.end)
        a_scan, b_scan = a - [lead + 3, 0, 0], b - [lead - 3, 0, 0]
        self._above(a_scan[0], a_scan[1], seam.start[2])
        self._frames("SCAN")  # drop frames from before the scan
        readings, rejected = [], Counter()

        def collect():
            for p in self._frames("SCAN"):
                pose = self.gantry.pose_at(p.capture_s - self.machine.scanner.clock_offset_s)
                if pose is None:
                    continue
                try:
                    readings.append(locate(p, pose, self.machine, joint))
                except NoGroove as e:
                    rejected[str(e)] += 1

        lift = np.array([0, 0, self.job.clear_mm])
        self._run([a_scan + lift, b_scan + lift], self.job.scan_speed, collect)
        self._wait(self.machine.scanner.max_latency_s)
        collect()
        result.scan_readings, result.scan_rejected = len(readings), dict(rejected)
        try:
            path = build_path(readings, seam.start[0], seam.end[0], self.machine.tracking.coast_mm, rejected)
        except TrackingLost as e:
            raise WeldFault("SCAN", str(e)) from None
        # The scanned seam must be the one in the job, not something next to it.
        nominal = np.interp(path.x, [a[0], b[0]], [a[1], b[1]])
        height = np.interp(path.x, [a[0], b[0]], [a[2], b[2]])
        if np.max(abs(path.y - nominal)) > 6 or np.max(abs(path.z - height)) > 3:
            raise WeldFault("SCAN", "seam is too far from the programmed position")
        result.bridged_mm = path.bridged_mm
        self._log("seam found", readings=len(readings), bridged_mm=path.bridged_mm)
        return path

    def _touch(self, seam: Seam, path: SeamPath, result: SeamResult) -> None:
        """Compare the scanned plate height with a wire touch. Catches a wrong scanner offset."""
        self._enter("TOUCH_CHECK")
        y, surface = path.at(path.x[0])
        side = y + self.job.wps.groove.width_mm / 2 + self.job.touch_beside_mm
        surface += path.tilt * (side - y)
        self._above(path.x[0], side, surface)
        if not self.io.set_sense(True):
            raise WeldFault("TOUCH_CIRCUIT", "supervisor refused the touch circuit")
        end = self.clock.now() + 0.5
        while self.io.status().touch:
            if self.clock.now() > end:
                raise WeldFault("TOUCH_CIRCUIT", "contact reported before the search (open lead or short)")
            self._tick()
        contact = []

        def hit():
            if self.st.touch and not contact:
                contact.append(self.g.z)
            return bool(contact)

        if not self._to(z=surface - 3, speed=2.0, each=hit):
            raise WeldFault("NO_CONTACT", "plate not found by touch")
        result.touch_error_mm = round(contact[0] - surface, 3)
        self._to(z=surface + self.job.clear_mm)
        self.io.set_sense(False)
        self._log("touch", error_mm=result.touch_error_mm)
        if abs(result.touch_error_mm) > self.job.touch_tolerance_mm:
            raise WeldFault("TOUCH_MISMATCH", f"scanner and touch differ by {result.touch_error_mm:.2f} mm")

    def _arc_start(self) -> None:
        wps, welder = self.job.wps, self.machine.welder
        self._enter("ARC_START")
        if self.mode == Mode.DRY_RUN:
            self._log("dry: arc would start here")
            return
        if welder.settings == "analog":
            mv = welder.millivolts(self.wp.wire_feed_m_min, self.wp.voltage_v)
            if not self.io.set_welder(*mv):
                raise WeldFault("WELDER", "supervisor refused the welder settings")
            self._log("welder settings", feed_mv=mv[0], volt_mv=mv[1])
            self._wait(0.2)  # the outputs are filtered
        if not self.io.set_trigger(True):
            why = getattr(self.io, "last_error", None) or "no reason given"
            raise WeldFault("TRIGGER_REFUSED", f"supervisor refused the trigger: {why}")
        self._welded = True
        end = self.clock.now() + wps.preflow_s + wps.arc_start_timeout_s
        while not self.io.status().arc_ok:
            self._tick()
            if self.clock.now() > end:
                raise WeldFault("NO_ARC", "arc did not start")
        self._arc_expected = True

    def _wire_check(self) -> None:
        """A wire frozen into the crater would bend the torch when it lifts."""
        self._enter("WIRE_CHECK")
        if not self.io.set_sense(True):
            raise WeldFault("TOUCH_CIRCUIT", "supervisor refused the touch circuit after the weld")
        end = self.clock.now() + 0.5
        while self.io.status().touch:
            if self.clock.now() > end:
                raise WeldFault("WIRE_STUCK", "the wire touches the plate after the weld. Cut it before moving the torch")
            self._tick()
        self.io.set_sense(False)
        self._wait(0.1)

    def _weld_pass(self, seam: Seam, number: int, wp: WeldPass, result: SeamResult) -> None:
        tracked = number == 0 and self.job.live_tracking
        self.wp = wp
        res = PassResult(wp.name, tracked)
        result.passes.append(res)
        path, wps, dry = self.path, self.job.wps, self.mode == Mode.DRY_RUN
        self._log("pass", name=wp.name, tracked=tracked)
        points = np.column_stack([path.x, path.y + wp.offset_y_mm, path.z - wps.groove.depth_mm + wp.offset_z_mm])
        if dry:
            points[:, 2] = path.z + self.job.clear_mm
        first = points[0]
        if tracked:
            self._enter("RUN_UP")  # the scanner sees the start again before the arc
            lead = self.machine.scanner.lead_mm
            y, surface = path.at(path.x[0])
            self._above(first[0] - lead - 3, y, surface)
            self._frames("SCAN")
            self.gantry.track(path.x[0], path.x[-1])
            self.knots, self.seam_length = [], float(path.x[-1] - path.x[0])
            offset = self.machine.scanner.clock_offset_s
            self.tracker = LiveTracker(path, self.machine, wps.groove, self.clock.now() + offset)
            self._to(x=first[0], y=first[1], speed=self.job.scan_speed)
        else:
            self._above(first[0], first[1], path.z[0])
        self._enter("LOWER")
        self._to(z=first[2], speed=5.0)
        if dry:
            if not self.io.set_sense(True):
                raise WeldFault("TOUCH_CIRCUIT", "supervisor refused the touch circuit")
            self._wait(0.1)
            self._watch_contact = True
        self._arc_start()
        t_arc = self.clock.now()
        self._enter("DWELL")
        self._wait(wps.start_dwell_s)
        self._enter("TRAVEL")
        self._currents, t0 = [], self.clock.now()
        travel, middle, balance = length(points), points, None
        speed = wp.travel_speed_mm_s
        if wp.weave_mm:
            points = weave(points, wp.weave_mm, wp.weave_length_mm)
            speed *= length(points) / travel  # the longer way in the same time
            balance = ArcBalance(wp.weave_mm, wp.weave_length_mm)
        self.progress = 0.0

        def advance():
            g = self.g
            self.progress = float(np.clip((g.x - points[0, 0]) / (points[-1, 0] - points[0, 0]), 0, 1))
            if balance and not dry:
                side = g.y - g.offset[0] - float(np.interp(g.x, middle[:, 0], middle[:, 1]))
                uneven = balance.add(g.x, side, self.st.current_a)
                res.arc_balance_a = round(balance.worst, 1) if uneven is not None else res.arc_balance_a
                if uneven is not None and wp.arc_check_a is not None and abs(uneven) > wp.arc_check_a:
                    where = "+Y" if uneven > 0 else "-Y"
                    raise WeldFault("ARC_BALANCE", f"the weld runs to the {where} side, {abs(uneven):.0f} A difference")

        try:
            self._run(points, speed, advance)
        finally:  # an unfinished pass is part of the weld record too
            res.travel_mm = round(travel * self.progress, 1)
            res.speed_mm_s = res.travel_mm / max(self.clock.now() - t0, 1e-3)
            if not dry and self._currents and res.speed_mm_s > 0:
                amps, volts = np.mean(self._currents, axis=0)
                res.mean_current_a = float(amps)
                if self.machine.welder.voltage_sensor:
                    res.mean_voltage_v = float(volts)
                    res.heat_input_j_mm = THERMAL_EFFICIENCY * float(amps * volts) / res.speed_mm_s
        self._currents = None
        self._enter("CRATER")
        self._wait(wps.crater_dwell_s)
        self._enter("ARC_OFF")
        self._arc_expected = False
        self.io.set_trigger(False)
        res.arc_time_s = 0.0 if dry else self.clock.now() - t_arc
        self._wait(wps.postflow_hold_s)
        self._watch_contact = False
        self.io.set_sense(False)
        if not dry:
            self._wire_check()
        self._enter("LIFT")
        self._to(z=self.gantry.state().nominal[2] + self.machine.safe_lift_mm)
        if tracked:
            t = self.tracker
            if not t.complete:
                raise WeldFault("TRACKING", "pass ended before tracking was complete")
            self.tracker = None
            self.gantry.release()
            self._settle()
            res.readings, res.rejected = t.accepted, dict(t.rejected)
            res.longest_coast_mm = t.longest_coast
            res.max_correction_mm = tuple(
                round(float(max(abs(getattr(k, a)) for k in t.knots)), 3) for a in ("dy", "dz")
            )
            self.path = path.corrected(t.knots)  # later passes follow what was welded
        res.completed = True
        self._log("pass done", name=wp.name)

    # ---------------------------------------------------------------- run
    def preflight(self, job: Job) -> list[str]:
        out = [p for p in job.wps.check() if p.startswith("ERROR")]
        m, lead = self.machine, self.machine.scanner.lead_mm
        if m.welder.settings == "analog":
            for wp in job.wps.passes:
                try:
                    m.welder.millivolts(wp.wire_feed_m_min, wp.voltage_v)
                except ValueError as e:
                    out.append(f"ERROR: {wp.name}: {e}")
        for s in job.seams:
            dx, dy, dz = np.subtract(s.end, s.start)
            if dx < 20 or abs(dy) > 0.1 * dx or abs(dz) > 0.05 * dx:
                out.append(f"ERROR: {s.name}: seam must run along +X, at least 20 mm, nearly level")
            low = s.start[0] - lead - 3
            corners = [(low, s.start[1] - 6, s.start[2] - job.wps.groove.thickness_mm), (s.end[0], s.end[1] + 12, s.end[2] + m.safe_lift_mm + 3)]
            if not all(m.inside(*c) for c in corners):
                out.append(f"ERROR: {s.name}: needs X from {low:.0f} to {s.end[0]:.0f} mm, outside the machine travel")
        reach = m.scanner.half_range_mm
        depth = job.wps.groove.depth_mm
        if job.clear_mm + depth + m.scanner.offset_z_mm > reach or depth - m.scanner.offset_z_mm > reach:
            out.append("ERROR: groove is outside the scanner's height range")
        st = self.io.status()
        if self.mode == Mode.DRY_RUN and st.key_live:
            out.append("ERROR: dry run needs the key in DRY")
        if self.mode != Mode.DRY_RUN and not st.key_live:
            out.append("ERROR: welding needs the key in LIVE")
        if self.mode == Mode.LIVE and not self.operator_ack:
            out.append("ERROR: live welding needs a qualified operator's confirmation")
        if self.mode == Mode.LIVE and m.unconfirmed():
            out.append(f"ERROR: not measured on the real machine yet: {', '.join(m.unconfirmed())}")
        if self.mode == Mode.SIM_ARC and not getattr(self.gantry, "simulated", False):
            out.append("ERROR: SIM_ARC is for the simulation only")
        if st.fault != "NONE":
            out.append(f"ERROR: supervisor fault {st.fault} must be reset first")
        return out

    def run(self, job: Job) -> JobResult:
        self.job, self.events, self._t0 = job, [], self.clock.now()
        self._welded = self.stop_requested = False
        self.knots = []
        seams: list[SeamResult] = []
        self.gantry.allow_door(True)
        try:
            self._prepare()
        except Exception as e:  # noqa: BLE001 - nothing is armed yet
            code, detail = (e.code, e.detail) if isinstance(e, WeldFault) else ("DEVICE", f"{type(e).__name__}: {e}")
            return JobResult(job.name, self.mode.value, False, code, detail, seams, self.events, 0.0)
        self._enter("PREFLIGHT")
        problems = self.preflight(job)
        if problems:
            self._log("preflight", problems=problems)
            return JobResult(job.name, self.mode.value, False, "PREFLIGHT", "; ".join(problems), seams, self.events, 0.0)
        fault = None
        try:
            self._enter("ARM")
            self.gantry.allow_door(False)
            self._configure(job.wps)
            if not self.io.arm():
                raise WeldFault("ARM_REFUSED", "supervisor refused to arm")
            if self.mode != Mode.DRY_RUN and self.machine.welder.fume_switch:
                self._wait_for_air()
            for seam in job.seams:
                result = SeamResult(seam.name)
                seams.append(result)
                self.path = self._scan(seam, result)
                if job.touch_check and not self._welded:  # later seams: same scanner, but unknown wire length
                    self._touch(seam, self.path, result)
                for i, wp in enumerate(job.wps.passes):
                    if i:
                        self._enter("INTERPASS")
                        if self.mode != Mode.DRY_RUN and self.machine.welder.settings == "manual":
                            self._ask(self._settings(wp))
                        self._wait(job.wps.interpass_wait_s)
                    self._weld_pass(seam, i, wp, result)
            self._enter("PARK")
            px, py, pz = self.machine.park
            self._to(z=max(pz, self.gantry.state().nominal[2]))
            self._to(x=px, y=py)
            self._enter("DISARM")
            self.io.disarm()
            self.gantry.allow_door(True)
        except WeldFault as f:
            fault = f
        except Exception as e:  # noqa: BLE001 - every device error must end safely
            fault = WeldFault("DEVICE", f"{type(e).__name__}: {e}")
        if fault:
            self._safe_stop(fault)
        self._enter("DONE")
        cycle = round(self.clock.now() - self._t0, 2)
        code, detail = (fault.code, fault.detail) if fault else (None, "")
        return JobResult(job.name, self.mode.value, fault is None, code, detail, seams, self.events, cycle)

    def _wait_for_air(self) -> None:
        end = self.clock.now() + 10
        self._tick()
        while not self.st.fume_ok:
            self._tick()
            if self.clock.now() > end:
                raise WeldFault("FUME", "the fan is on, but the airflow switch does not close")

    def _configure(self, wps: WeldProcedure) -> None:
        """The supervisor and this sequence judge the arc by the same numbers."""
        self.io.disarm()
        w = self.machine.welder
        for key, value in (
            ("hall_da", round(w.sensor_a * 10)),
            ("welder_ready_ms", round(w.start_s * 1000)),
            ("burnback_ms", round(w.burnback_s * 1000)),
            ("stub_dv", 100 if w.voltage_sensor else 0),
            ("gas_required", int(w.gas_switch)),
            ("fume_required", int(w.fume_switch)),
            ("fan_run_ms", round(w.fan_after_s * 1000)),
            ("unlock_ms", round(w.door_after_s * 1000)),
            ("arc_on_da", round(wps.arc_on_a * 10)),
            ("arc_start_ms", round((wps.preflow_s + wps.arc_start_timeout_s) * 1000)),
            ("arc_lost_ms", round(wps.arc_lost_timeout_s * 1000)),
        ):
            self.io.configure(key, value)

    def _safe_stop(self, fault: WeldFault) -> None:
        """Arc off, touch circuit off, motion stopped. Each step runs even if another fails."""
        self.phase = "SAFE_STOP"
        self._log("fault", code=fault.code, detail=fault.detail)
        self._arc_expected = self._watch_contact = False
        self._currents = self.tracker = None
        ok = True
        steps = [
            ("trigger off", lambda: self.io.set_trigger(False)),
            ("touch circuit off", lambda: self.io.set_sense(False)),
            ("motion stop", self.gantry.stop),
        ]
        for name, action in steps:
            try:
                action()
            except Exception as e:  # noqa: BLE001
                ok = False
                self._log("step failed", step=name, error=str(e))
        try:
            self._quiet(lambda: self.gantry.state().moving, 3.0)
            if ok and fault.code in LIFT_AFTER and self.io.status().estop_ok and self.gantry.estop_ok():
                self._quiet(lambda: True, 0.3)  # let the wire burn back before lifting
                self.gantry.clear_seam_fault()
                n = np.array(self.gantry.state().nominal)
                top = n + [0, 0, self.machine.safe_lift_mm]
                top[2] = min(top[2], self.machine.axes["Z"].max)
                self.gantry.follow(np.array([n, top]), 10.0)
                self._quiet(lambda: self.gantry.state().moving, 10.0)
                self._log("torch lifted")
        except Exception as e:  # noqa: BLE001
            self._log("lift skipped", error=str(e))
        try:
            self.io.disarm()
        except Exception as e:  # noqa: BLE001
            self._log("disarm failed", error=str(e))
        try:
            self.gantry.allow_door(True)  # the supervisor still waits for the arc and the fume
        except Exception as e:  # noqa: BLE001
            self._log("door stays locked", error=str(e))

    def _quiet(self, busy, limit: float) -> None:
        """Wait without raising new faults, while keeping both heartbeats alive."""
        end = self.clock.now() + limit
        while busy() and self.clock.now() < end:
            for beat in (self.io.heartbeat, self.gantry.heartbeat):
                try:
                    beat()
                except Exception:  # noqa: BLE001, S110 - that device times out on its own
                    pass
            self.clock.sleep(self.POLL)
