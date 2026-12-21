"""Weld cell sequencer: runs a weld job safely on any RobotBackend + WeldIO.

Modes
-----
DRY_RUN   key switch must be in DRY (arc physically impossible).  Real motion,
          real touch sensing; the sense circuit stays ON during the weld
          travel so any tungsten contact ("drag") is detected.  This is the
          default and the only mode allowed before safety validation.
LIVE      key switch must be LIVE and the operator must pass
          ``operator_ack=True``.  Real arc.  For qualified operators only,
          after the safety validation in docs/build/04-validation.md.
SIM_ARC   simulation only (SimWeldIO with key_live=True): exercises the arc
          path of the code without hardware.

Sequence per seam (see docs/learn/08-software.md for the state diagram)
    CHECK -> ARM -> APPROACH_END -> TOUCH_END -> RETRACT -> APPROACH_START
    -> TOUCH_START -> [LIVE: SENSE_OFF -> TRIGGER -> PREFLOW] -> LIFT
    -> ARC_WAIT -> START_DWELL -> TRAVEL -> CRATER -> ARC_OFF -> POSTFLOW_HOLD
    -> RETRACT -> next seam ... -> PARK -> DISARM
Any interlock or process fault -> SAFE_STOP (trigger off, sense off, robot
stop, then a short retract if the fault was a process fault).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum

import numpy as np

from .io.base import Clock, Motion, RobotBackend, WeldIO
from .process.path import Seam, corrected_weld_line, seam_poses
from .process.wps import WeldProcedure
from .spatial import inv_T, make_T


class Mode(str, Enum):
    DRY_RUN = "DRY_RUN"
    LIVE = "LIVE"
    SIM_ARC = "SIM_ARC"


class WeldFault(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass
class Job:
    name: str
    wps: WeldProcedure
    seams: list[Seam]  # in the work-object frame
    T_base_work: np.ndarray  # calibrated work-object frame
    T_flange_tcp: np.ndarray  # calibrated tool
    spin_deg: float = 0.0  # torch spin about the electrode (planner output)
    T_park: np.ndarray | None = None  # TCP park pose (base frame)
    touch_end_first: bool = True  # touch the seam end, then the start
    clearance_m: float = 0.030
    q_first: list | None = None  # planned joints for each seam's first approach (model rad)
    q_park: np.ndarray | None = None  # planned park joints (model rad); preferred over T_park


@dataclass
class SeamResult:
    name: str
    h_start_mm: float | None = None
    h_end_mm: float | None = None
    arc_time_s: float = 0.0
    travel_time_s: float = 0.0
    travel_length_mm: float = 0.0
    mean_speed_mm_s: float = 0.0
    max_line_dev_mm: float = 0.0
    mean_current_a: float | None = None
    completed: bool = False


@dataclass
class JobResult:
    job: str
    mode: str
    success: bool
    fault: str | None
    seams: list[SeamResult] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    cycle_time_s: float = 0.0

    def to_json(self) -> str:
        def conv(o):
            if isinstance(o, (np.floating, np.integer)):
                return o.item()
            if isinstance(o, np.ndarray):
                return o.tolist()
            return o.__dict__ if hasattr(o, "__dict__") else str(o)

        return json.dumps(self, default=conv, indent=1)


class WeldSequencer:
    POLL = 0.01  # s, supervision loop period (100 Hz, like the PAROL6 cycle)

    def __init__(self, robot: RobotBackend, io: WeldIO, clock: Clock, mode: Mode = Mode.DRY_RUN, operator_ack: bool = False):
        self.robot = robot
        self.io = io
        self.clock = clock
        self.mode = Mode(mode)
        self.operator_ack = operator_ack
        self.events: list[dict] = []
        self.phase = "IDLE"
        self._arc_expected = False
        self._contact_forbidden = False
        self._t0 = 0.0
        self._samples: list[tuple[float, np.ndarray, float]] = []
        self._recording = False
        self._t_arc_low: float | None = None

    # ------------------------------------------------------------- logging
    def _log(self, event: str, **data) -> None:
        self.events.append({"t": round(self.clock.now() - self._t0, 4), "phase": self.phase, "event": event, **data})

    def _enter(self, phase: str) -> None:
        self.phase = phase
        self._log("enter")

    # ----------------------------------------------------------- supervision
    def _check(self) -> None:
        """Interlocks evaluated every poll tick, in every phase."""
        st = self.io.status()
        self._st = st  # one STATUS round-trip per tick; predicates reuse it
        if not st.estop_ok or not self.robot.estop_ok():
            raise WeldFault("ESTOP", "E-stop chain open")
        if not st.door_closed:
            raise WeldFault("DOOR", "cell door open")
        if st.fault != "NONE":
            raise WeldFault(st.fault, "reported by weld supervisor")
        if self.mode == Mode.LIVE and not st.key_live:
            raise WeldFault("KEY", "key switch turned to DRY during a live job")
        if self.mode == Mode.DRY_RUN and st.trigger_on:
            raise WeldFault("INTERLOCK", "trigger on during a dry run")
        if self.mode == Mode.DRY_RUN and st.key_live:
            raise WeldFault("KEY", "key switch turned to LIVE during a dry run")
        if self._arc_expected and self.mode != Mode.DRY_RUN and not st.arc_ok:
            # same grace as the firmware (arc_lost_ms): short current dips are
            # normal; only a sustained loss is a fault
            if self._t_arc_low is None:
                self._t_arc_low = self.clock.now()
            elif self.clock.now() - self._t_arc_low > self.job.wps.arc_lost_timeout_s:
                raise WeldFault("ARC_LOST", f"arc current {st.current_a:.1f} A for > {self.job.wps.arc_lost_timeout_s*1000:.0f} ms")
        else:
            self._t_arc_low = None
        if self._contact_forbidden and st.sense_on and st.touch:
            raise WeldFault("DRAG", "tungsten touched the work during travel (dry-run drag check)")
        if self._recording:
            self._samples.append((self.clock.now(), self.robot.tcp_pose()[:3, 3].copy(), st.current_a))

    def _tick(self) -> None:
        self.io.heartbeat()
        self.clock.sleep(self.POLL)
        self._check()

    def _wait(self, seconds: float) -> None:
        end = self.clock.now() + seconds
        while self.clock.now() < end - 1e-9:
            self._tick()

    def _run_motion(self, m: Motion, timeout: float = 120.0, until=None) -> bool:
        """Poll a motion; returns True if ``until()`` fired (motion stopped)."""
        end = self.clock.now() + timeout
        while not m.done():
            self._tick()
            if until is not None and until():
                self.robot.stop()
                t_stop = self.clock.now() + 5.0
                while not m.done():
                    if self.clock.now() > t_stop:
                        raise WeldFault("STOP_TIMEOUT", f"robot did not stop in {self.phase}")
                    self.io.heartbeat()
                    self.clock.sleep(self.POLL)
                return True
            if self.clock.now() > end:
                self.robot.stop()
                raise WeldFault("MOTION_TIMEOUT", self.phase)
        return False

    # ------------------------------------------------------------ primitives
    def _touch_search(self, T_from: np.ndarray, seam: Seam, T_base_work: np.ndarray, p_nominal_w: np.ndarray) -> float:
        """Guarded move along the electrode until contact. Returns the surface
        offset along the seam normal (m, + = higher than nominal)."""
        wps = self.job.wps
        if not self.io.set_sense(True):
            raise WeldFault("SENSE_REFUSED", "supervisor refused the sense relay")
        # The real supervisor reports TOUCH until K2 has settled (~30 ms) and the
        # circuit has proven itself; an open sense wire or a short keeps
        # reading TOUCH -> refuse to search after 0.5 s.
        t_end = self.clock.now() + 0.5
        while self.io.status().touch:
            if self.clock.now() > t_end:
                raise WeldFault("SENSE_PLAUSIBILITY", "touch reported before the search began (open sense lead or short?)")
            self._tick()
        z = T_from[:3, 2]
        T_to = T_from.copy()
        T_to[:3, 3] = T_from[:3, 3] + z * (wps.search_distance_mm / 1000.0)
        hit = self._run_motion(self.robot.move_linear(T_to, wps.search_speed_mm_s / 1000.0), until=lambda: self._st.touch)
        if not hit:
            raise WeldFault("NO_CONTACT", f"no contact within {wps.search_distance_mm} mm")
        p_contact_b = self.robot.tcp_pose()[:3, 3]
        p_contact_w = (inv_T(T_base_work) @ np.append(p_contact_b, 1.0))[:3]
        h = float(np.dot(p_contact_w - p_nominal_w, seam.normal))
        self._log("touch", h_mm=round(h * 1000, 3))
        return h

    def _safe_stop(self, fault: WeldFault) -> None:
        """Arc off, sense off, robot stopped -- each step attempted even if an
        earlier one raises (e.g. the supervisor's USB link died; then the
        supervisor's own heartbeat watchdog opens K1 within 300 ms)."""
        self.phase = "SAFE_STOP"
        self._log("fault", code=fault.code, detail=fault.detail)
        self._arc_expected = False
        self._contact_forbidden = False
        self._recording = False
        for name, action in (("trigger off", lambda: self.io.set_trigger(False)), ("sense off", lambda: self.io.set_sense(False)), ("robot stop", self.robot.stop)):
            try:
                action()
            except Exception as e:  # noqa: BLE001
                self._log("safe-stop step failed", step=name, error=f"{type(e).__name__}: {e}")
        try:
            self.clock.sleep(0.05)
            process_faults = {"ARC_LOST", "NO_ARC", "DRAG", "NO_CONTACT", "SENSE_PLAUSIBILITY"}
            if fault.code in process_faults and self.robot.estop_ok() and self.io.status().estop_ok:
                # lift the tungsten out of the puddle / off the work, slowly
                T = self.robot.tcp_pose()
                T_up = T.copy()
                T_up[:3, 3] = T[:3, 3] - T[:3, 2] * 0.010
                m = self.robot.move_linear(T_up, 0.005)
                t_end = self.clock.now() + 10.0
                while not m.done():
                    if self.clock.now() > t_end:
                        self.robot.stop()
                        raise TimeoutError("retract did not finish in 10 s")
                    self.io.heartbeat()
                    self.clock.sleep(self.POLL)
                self._log("retracted 10 mm")
        except Exception as e:  # noqa: BLE001
            self._log("retract skipped/failed", error=f"{type(e).__name__}: {e}")
        try:
            self.io.disarm()
        except Exception as e:  # noqa: BLE001
            self._log("disarm failed", error=f"{type(e).__name__}: {e}")

    # ------------------------------------------------------------------ run
    def preflight(self, job: Job) -> list[str]:
        """Static checks before anything moves. Returns problems (empty = ok)."""
        p = [s for s in job.wps.check() if s.startswith("ERROR")]
        st = self.io.status()
        if self.mode == Mode.DRY_RUN and st.key_live:
            p.append("ERROR: dry run requested but key switch is LIVE; turn it to DRY")
        if self.mode == Mode.LIVE:
            if not st.key_live:
                p.append("ERROR: live run requested but key switch is DRY")
            if not self.operator_ack:
                p.append("ERROR: live run needs operator_ack=True from a qualified welding operator")
        if self.mode == Mode.SIM_ARC and not getattr(self.io, "clock", None):
            p.append("ERROR: SIM_ARC is for the simulator only")
        if st.fault != "NONE":
            p.append(f"ERROR: supervisor fault {st.fault} latched; reset first")
        return p

    def run(self, job: Job) -> JobResult:
        self.job = job
        self._t0 = self.clock.now()
        self.events = []
        results: list[SeamResult] = []
        self._enter("PREFLIGHT")
        problems = self.preflight(job)
        if problems:
            for s in problems:
                self._log("preflight", problem=s)
            return JobResult(job.name, self.mode.value, False, "PREFLIGHT", results, self.events, 0.0)
        try:
            self.robot.set_tool(job.T_flange_tcp)
            self._enter("ARM")
            self._configure_supervisor(job.wps)
            if not self.io.arm():
                raise WeldFault("ARM_REFUSED", "supervisor refused to arm")
            for i, seam in enumerate(job.seams):
                q_first = job.q_first[i] if job.q_first and i < len(job.q_first) else None
                results.append(self._weld_seam(job, seam, q_first))
            if job.T_park is not None or job.q_park is not None:
                self._enter("PARK")
                self._approach(job.T_park, job.q_park)
            self._enter("DISARM")
            self.io.disarm()
            ok, fault = True, None
        except WeldFault as f:
            self._safe_stop(f)
            ok, fault = False, f.code
        except Exception as e:  # noqa: BLE001 - any backend error must end in a safe state
            f = WeldFault("BACKEND", f"{type(e).__name__}: {e}")
            self._safe_stop(f)
            ok, fault = False, f.code
        self._enter("DONE")
        return JobResult(job.name, self.mode.value, ok, fault, results, self.events, round(self.clock.now() - self._t0, 3))

    def _configure_supervisor(self, wps: WeldProcedure) -> None:
        """Send the job's arc-supervision thresholds to the supervisor so the
        firmware and the sequencer judge the arc by the same numbers."""
        configure = getattr(self.io, "configure", None)
        if configure is None:
            return
        self.io.disarm()  # the firmware accepts CFG only while IDLE/FAULT
        for key, val in (
            ("arc_on_da", int(round(wps.arc_on_threshold_a * 10))),
            ("arc_start_ms", int(round(wps.arc_start_timeout_s * 1000))),
            ("arc_lost_ms", int(round(wps.arc_lost_timeout_s * 1000))),
        ):
            configure(key, val)
        self._log("supervisor configured", arc_on_a=wps.arc_on_threshold_a, arc_start_s=wps.arc_start_timeout_s, arc_lost_s=wps.arc_lost_timeout_s)

    def _approach(self, T_target: np.ndarray, q_planned) -> None:
        """First move of a seam: to the planned joints if we have them (the
        arm configuration the planner verified), else a Cartesian joint move."""
        if q_planned is not None:
            try:
                self._run_motion(self.robot.move_joints(np.asarray(q_planned), 0.3))
                return
            except NotImplementedError:
                pass
        self._run_motion(self.robot.move_joint(T_target, 0.3))

    def _weld_seam(self, job: Job, seam: Seam, q_first=None) -> SeamResult:
        wps = job.wps
        res = SeamResult(seam.name)
        Tw = job.T_base_work
        P = seam_poses(seam, wps, job.spin_deg, job.clearance_m)
        B = lambda T: Tw @ T  # noqa: E731  work -> base
        run = wps.run_on_mm / 1000.0
        p_start_w = seam.start - run * seam.direction
        p_end_w = seam.end + run * seam.direction

        # ---- touch the END first (pre-scan), then the START, where we stay
        h_end = 0.0
        if job.touch_end_first:
            self._enter("APPROACH_END")
            self._approach(B(P.clear_end), q_first)
            self._run_motion(self.robot.move_linear(B(P.search_end), 0.02))
            self._enter("TOUCH_END")
            h_end = self._touch_search(B(P.search_end), seam, Tw, p_end_w)
            self._run_motion(self.robot.move_linear(B(P.search_end), 0.01))
            self.io.set_sense(False)
            self._run_motion(self.robot.move_linear(B(P.clear_end), 0.02))
            res.h_end_mm = h_end * 1000
        self._enter("APPROACH_START")
        if job.touch_end_first:
            self._run_motion(self.robot.move_linear(B(P.clear_start), 0.04))
        else:
            self._approach(B(P.clear_start), None)
        self._run_motion(self.robot.move_linear(B(P.search_start), 0.02))
        self._enter("TOUCH_START")
        h_start = self._touch_search(B(P.search_start), seam, Tw, p_start_w)
        if not job.touch_end_first:
            h_end = h_start
        res.h_start_mm = h_start * 1000
        T_arc0_w, T_arc1_w = corrected_weld_line(seam, wps, P.R, h_start, h_end)

        # ---- arc start (lift arc) ------------------------------------------
        if self.mode == Mode.DRY_RUN:
            self._enter("LIFT")  # sense stays on: we watch the touch release
            self._run_motion(self.robot.move_linear(B(T_arc0_w), wps.lift_speed_mm_s / 1000.0))
            if self.io.status().touch:
                raise WeldFault("LIFT_CHECK", "still touching after lift: tungsten stuck or sense short")
            self._log("dry: arc would ignite here", arc_length_mm=wps.arc_length_mm)
        else:
            self._enter("TRIGGER")
            self.io.set_sense(False)
            self._wait(0.06)  # break-before-make (supervisor enforces >= 50 ms)
            if not self.io.set_trigger(True):
                raise WeldFault("TRIGGER_REFUSED", "supervisor refused the trigger")
            self._enter("PREFLOW")
            self._wait(wps.preflow_s)
            self._enter("LIFT")
            self._run_motion(self.robot.move_linear(B(T_arc0_w), wps.lift_speed_mm_s / 1000.0))
            self._enter("ARC_WAIT")
            t_end = self.clock.now() + wps.arc_start_timeout_s
            while not self.io.status().arc_ok:
                self._tick()
                if self.clock.now() > t_end:
                    raise WeldFault("NO_ARC", "arc not established after lift")
            self._log("arc ok", current_a=round(self.io.status().current_a, 1))
            self._arc_expected = True
        t_arc_on = self.clock.now()

        self._enter("START_DWELL")
        self._contact_forbidden = self.mode == Mode.DRY_RUN
        self._wait(wps.start_dwell_s)

        # ---- travel ----------------------------------------------------------
        self._enter("TRAVEL")
        self._samples = []
        self._recording = True
        t0 = self.clock.now()
        self._run_motion(self.robot.move_linear(B(T_arc1_w), wps.travel_speed_mm_s / 1000.0), timeout=600)
        self._recording = False
        res.travel_time_s = self.clock.now() - t0
        self._enter("CRATER")
        self._wait(wps.crater_dwell_s)
        self._arc_expected = False
        self._contact_forbidden = False
        self._enter("ARC_OFF")
        if self.mode == Mode.DRY_RUN:
            self._log("dry: arc would stop here")
        self.io.set_trigger(False)
        res.arc_time_s = self.clock.now() - t_arc_on
        self._enter("POSTFLOW_HOLD")
        self._wait(wps.postflow_hold_s)
        self.io.set_sense(False)

        # ---- retract ---------------------------------------------------------
        self._enter("RETRACT")
        self._run_motion(self.robot.move_linear(B(P.clear_end), 0.02))

        # ---- path metrics (base frame) ------------------------------------------
        if len(self._samples) > 2:
            p0 = B(T_arc0_w)[:3, 3]
            p1 = B(T_arc1_w)[:3, 3]
            d = (p1 - p0) / np.linalg.norm(p1 - p0)
            pts = np.array([s[1] for s in self._samples])
            rel = pts - p0
            dev = np.linalg.norm(rel - np.outer(rel @ d, d), axis=1)
            res.max_line_dev_mm = float(dev.max() * 1000)
            res.travel_length_mm = float(np.linalg.norm(pts[-1] - pts[0]) * 1000)
            res.mean_speed_mm_s = res.travel_length_mm / max(res.travel_time_s, 1e-9)
            cur = [s[2] for s in self._samples]
            res.mean_current_a = float(np.mean(cur)) if self.mode != Mode.DRY_RUN else None
        res.completed = True
        self._log("seam done", **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in res.__dict__.items()})
        return res


def make_park_pose(chain, q_park) -> np.ndarray:
    return chain.fk(np.asarray(q_park))


__all__ = ["Job", "JobResult", "Mode", "SeamResult", "WeldFault", "WeldSequencer", "make_T", "make_park_pose"]
