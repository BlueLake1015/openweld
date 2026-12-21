"""Simulated robot, weld supervisor and world, for dry runs without hardware.

* :class:`SimClock` - simulated time; ``sleep`` advances it and lets the
  robot and the supervisor update.
* :class:`World` - flat conductive surfaces (plates, datum faces) that the
  tungsten can touch; their *true* poses may differ from the program's
  nominal poses, which is how calibration and touch sensing are exercised.
* :class:`SimRobot` - kinematic arm: straight-line TCP moves with a
  trapezoidal speed profile, joint moves via IK, stop with latency.
* :class:`SimWeldIO` - the Weld I/O Supervisor contract (same rules as the
  firmware) plus a lift-arc TIG welder model and fault injection.

The simulation is kinematic: it does not model arm deflection, step loss,
weld-pool physics or EMI.  Those are covered by the MuJoCo load check
(openweld.sim.dynamics), the thermal model (openweld.sim.thermal) and, in the
end, by the physical dry run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np

from ..robot_model import SerialChain
from ..spatial import interp_T, inv_T, make_T, matrix_to_rotvec
from ..trajectory import track_linear, trapezoid_s
from .base import Clock, Motion, RobotBackend, WeldIO, WeldIOStatus


# ------------------------------------------------------------------ clock
class SimClock(Clock):
    def __init__(self, step: float = 0.002):
        self.t = 0.0
        self.step = step
        self._hooks: list[Callable[[float], None]] = []

    def add_hook(self, fn: Callable[[float], None]) -> None:
        self._hooks.append(fn)

    def now(self) -> float:
        return self.t

    def sleep(self, dt: float) -> None:
        end = self.t + dt
        while self.t < end - 1e-12:
            self.t = min(end, self.t + self.step)
            for h in self._hooks:
                h(self.t)


# ------------------------------------------------------------------ world
@dataclass
class Surface:
    """A finite flat conductive face: rectangle centred at the frame origin,
    lying in the frame's XY plane, +Z pointing out of the material."""

    name: str
    T_base_surface: np.ndarray
    size: tuple[float, float]  # (x, y) extents, m

    def height(self, p_base: np.ndarray) -> float | None:
        """Signed height of p above the face, or None if outside its extents."""
        p = inv_T(self.T_base_surface) @ np.append(p_base, 1.0)
        if abs(p[0]) <= self.size[0] / 2 and abs(p[1]) <= self.size[1] / 2 and p[2] > -0.005:
            return float(p[2])
        return None


@dataclass
class World:
    surfaces: list[Surface] = field(default_factory=list)
    electrode_half_angle_deg: float = 15.0  # 30 deg included grind
    electrode_cone_len_m: float = 0.003  # cone length on a 1.6 mm rod
    _cache: dict = field(default_factory=dict, repr=False)

    def tip_height(self, p_base: np.ndarray) -> float:
        """Smallest height of the tip above any surface below it (inf if none)."""
        hs = [h for s in self.surfaces if (h := s.height(p_base)) is not None]
        return min(hs) if hs else float("inf")

    def _cone_points(self) -> np.ndarray:
        """Sample points of the electrode cone in the TCP frame (apex at 0,
        axis along -Z_T = back up the electrode)."""
        if "cone" not in self._cache:
            ta = np.tan(np.radians(self.electrode_half_angle_deg))
            pts = [np.zeros(3)]
            for k in np.linspace(0.0002, self.electrode_cone_len_m, 15):
                for th in np.linspace(0, 2 * np.pi, 36, endpoint=False):
                    pts.append(np.array([ta * k * np.cos(th), ta * k * np.sin(th), -k]))
            self._cache["cone"] = np.array(pts)
            self._cache["inv"] = [inv_T(sf.T_base_surface) for sf in self.surfaces]
        return self._cache["cone"]

    def contact_height(self, T_tcp: np.ndarray) -> float:
        """Smallest signed distance between the electrode cone (not just its
        point) and any surface, within the surface extents.  <= 0 = contact.

        This is what makes the flank of a sharpened tungsten touch a step face
        before the point does (see calibration.frames.electrode_flank_offset)."""
        h_tip = self.tip_height(T_tcp[:3, 3])
        cone = self._cone_points()
        if len(self._cache["inv"]) != len(self.surfaces):  # surfaces changed
            self._cache["inv"] = [inv_T(sf.T_base_surface) for sf in self.surfaces]
        P = (T_tcp[:3, :3] @ cone.T).T + T_tcp[:3, 3]
        best = h_tip
        for sf, Ti in zip(self.surfaces, self._cache["inv"]):
            # quick reject: apex far from this surface
            loc0 = Ti[:3, :3] @ T_tcp[:3, 3] + Ti[:3, 3]
            if abs(loc0[2]) > self.electrode_cone_len_m + 0.002 or abs(loc0[0]) > sf.size[0] / 2 + 0.004 or abs(loc0[1]) > sf.size[1] / 2 + 0.004:
                continue
            L = P @ Ti[:3, :3].T + Ti[:3, 3]
            m = (np.abs(L[:, 0]) <= sf.size[0] / 2) & (np.abs(L[:, 1]) <= sf.size[1] / 2) & (L[:, 2] > -0.005)
            if np.any(m):
                best = min(best, float(L[m, 2].min()))
        return best


# ------------------------------------------------------------------ robot
class _SimMotion(Motion):
    def __init__(self, robot: "SimRobot", t0: float, t1: float, T0: np.ndarray, T1: np.ndarray, profile):
        self.robot, self.t0, self.t1, self.T0, self.T1, self.profile = robot, t0, t1, T0, T1, profile
        self.cancelled = False

    def done(self) -> bool:
        return self.cancelled or self.robot.clock.now() >= self.t1 - 1e-9

    def cancel(self) -> None:
        self.robot.stop()


class SimRobot(RobotBackend):
    name = "sim-parol6"

    def __init__(
        self,
        chain: SerialChain,
        clock: SimClock,
        q0: np.ndarray,
        linear_acc: float = 0.25,
        stop_latency_s: float = 0.02,
        joint_speed: float = 0.6,
    ):
        self.chain = chain
        self.clock = clock
        self.q = np.asarray(q0, dtype=float).copy()
        self._T = chain.fk(self.q)
        self.linear_acc = linear_acc
        self.stop_latency_s = stop_latency_s
        self.joint_speed = joint_speed  # rad/s for joint moves (scaled)
        self.motion: _SimMotion | None = None
        self._stop_at: float | None = None
        self.trace: list[tuple[float, np.ndarray]] = []  # (t, T_tcp)
        self.qtrace: list[np.ndarray] = []
        self.estop = False
        clock.add_hook(self._update)

    # -- RobotBackend
    def set_tool(self, T_flange_tcp: np.ndarray) -> None:
        self.chain.set_tool(T_flange_tcp)
        self._T = self.chain.fk(self.q)

    def tcp_pose(self) -> np.ndarray:
        return self._T.copy()

    def flange_pose(self) -> np.ndarray:
        return self._T @ inv_T(self.chain.T_tip_tool)

    def _ik_or_raise(self, T: np.ndarray) -> np.ndarray:
        res = self.chain.ik(T, self.q)
        if not res.success:
            raise RuntimeError(f"target unreachable (pos err {res.pos_err*1e3:.2f} mm)")
        return res.q

    def move_joints(self, q_model: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        q1 = np.asarray(q_model, dtype=float)
        if not self.chain.within_limits(q1):
            raise RuntimeError("joint target outside the joint limits")
        return self._joint_motion_to(q1, speed_fraction)

    def move_joint(self, T_target: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        return self._joint_motion_to(self._ik_or_raise(T_target), speed_fraction)

    def _joint_motion_to(self, q1: np.ndarray, speed_fraction: float) -> Motion:
        T_target = self.chain.fk(q1)
        dq = np.max(np.abs(q1 - self.q))
        T = max(0.2, dq / (self.joint_speed * speed_fraction) + 0.3)
        q0 = self.q.copy()
        t0 = self.clock.now()

        def profile(t):
            s = np.clip((t - t0) / T, 0, 1)
            s = 3 * s**2 - 2 * s**3  # smooth joint interpolation
            return q0 + s * (q1 - q0)

        m = _SimMotion(self, t0, t0 + T, self._T, T_target, ("joint", profile))
        self.motion = m
        return m

    def move_linear(self, T_target: np.ndarray, speed: float) -> Motion:
        T0 = self._T.copy()
        tr = track_linear(self.chain, self.q, T0, T_target)
        if not tr.ok:
            raise RuntimeError(f"linear move not executable: {tr.reason}")
        L = float(np.linalg.norm(T_target[:3, 3] - T0[:3, 3]))
        ang = float(np.linalg.norm(matrix_to_rotvec(T0[:3, :3].T @ T_target[:3, :3])))
        L_eq = max(L, ang * 0.05)  # pure rotations move at ~ speed/0.05 rad/s
        _, dur = trapezoid_s(0.0, L_eq, speed, self.linear_acc)
        t0 = self.clock.now()
        q_path, s_path = tr.q, tr.s

        def profile(t):
            s, _ = trapezoid_s(t - t0, L_eq, speed, self.linear_acc)
            u = s / L_eq if L_eq > 0 else 1.0
            q = np.array([np.interp(u, s_path, q_path[:, j]) for j in range(q_path.shape[1])])
            return interp_T(T0, T_target, u), q

        m = _SimMotion(self, t0, t0 + max(dur, 1e-3), T0, T_target, ("linear", profile))
        self.motion = m
        return m

    def stop(self) -> None:
        if self.motion is not None and self._stop_at is None:
            self._stop_at = self.clock.now() + self.stop_latency_s

    def estop_ok(self) -> bool:
        return not self.estop

    # -- simulation
    def _update(self, t: float) -> None:
        m = self.motion
        if m is not None and not m.cancelled:
            if self._stop_at is not None and t >= self._stop_at:
                m.cancelled = True
                self._stop_at = None
                self.motion = None
                # self.q already tracks the stopped pose (set every update)
            else:
                kind, prof = m.profile
                if kind == "joint":
                    self.q = prof(t)
                    self._T = self.chain.fk(self.q)
                else:
                    self._T, self.q = prof(t)
                if t >= m.t1:
                    self.motion = None
        self.trace.append((t, self._T.copy()))
        self.qtrace.append(self.q.copy())

    def joint_trace(self, every: int = 10) -> tuple[np.ndarray, np.ndarray]:
        """Recorded joint trajectory (every n-th simulation step)."""
        ts = np.array([t for t, _ in self.trace[::every]])
        return ts, np.array(self.qtrace[::every])


# ---------------------------------------------------------- weld supervisor
@dataclass
class FaultInjection:
    t: float
    kind: str  # 'estop', 'door', 'arc_lost', 'key_dry', 'key_live', 'no_arc'


class SimWeldIO(WeldIO):
    """Same rules as firmware/weld_supervisor, plus a lift-arc welder model."""

    def __init__(
        self,
        clock: SimClock,
        tip_height_fn: Callable[[], float],
        key_live: bool = False,
        weld_current_a: float = 45.0,
        arc_voltage_fn: Callable[[float, float], float] | None = None,
        hb_timeout_s: float = 0.3,
        sense_gap_s: float = 0.05,
        arc_on_a: float = 10.0,
        arc_start_timeout_s: float = 3.0,
        arc_lost_s: float = 0.2,
        preflow_s: float = 0.5,
        upslope_s: float = 0.2,
        max_arc_length_m: float = 0.005,
    ):
        from ..process.wps import arc_voltage_estimate

        self.clock = clock
        self.tip_height = tip_height_fn
        self.key_live = key_live
        self.I_set = weld_current_a
        self.arc_v = arc_voltage_fn or arc_voltage_estimate
        self.hb_timeout_s = hb_timeout_s
        self.sense_gap_s = sense_gap_s
        self.arc_on_a = arc_on_a
        self.arc_start_timeout_s = arc_start_timeout_s
        self.arc_lost_s = arc_lost_s
        self.preflow_s = preflow_s
        self.upslope_s = upslope_s
        self.max_arc_length_m = max_arc_length_m
        self.estop_ok = True
        self.door_closed = True
        self.gas_ok = True
        self.armed = False
        self.trig = False
        self.sense = False
        self.fault = "NONE"
        self.t_last_hb = 0.0
        self.t_trig_on = -1.0
        self.t_trig_off = -1e9
        self.t_sense_off = -1e9
        self.t_sense_on = -1e9
        self.sense_settle_s = 0.03  # firmware: TOUCH until K2 has settled
        self.gas_required = False  # firmware CFG gas_required (default 0)
        self._key_prev = key_live
        self.contact_seen = False
        self.arc = False
        self.t_arc = -1.0
        self.t_low = None
        self.established = False
        self.current = 0.0
        self.voltage = 0.0
        self.injections: list[FaultInjection] = []
        self.log: list[tuple[float, str]] = []
        self.samples: list[tuple[float, float, float, bool, bool]] = []  # t, I, U, trig, sense
        clock.add_hook(self._update)

    # -- helpers
    def _ev(self, s: str) -> None:
        self.log.append((self.clock.now(), s))

    def _latch(self, code: str) -> None:
        if self.fault == "NONE":
            self.fault = code
            self._ev(f"FAULT {code}")
        self.trig = False
        self.sense = False
        self.arc = False

    def _active(self) -> bool:
        return self.armed or self.sense or self.trig

    # -- WeldIO
    def status(self) -> WeldIOStatus:
        st = "FAULT" if self.fault != "NONE" else "ARC" if self.trig else "SENSE" if self.sense else "ARMED" if self.armed else "IDLE"
        settling = self.sense and self.clock.now() - self.t_sense_on < self.sense_settle_s
        touch = bool(self.sense and (settling or self.tip_height() <= 0.0))
        return WeldIOStatus(
            state=st,
            estop_ok=self.estop_ok,
            key_live=self.key_live,
            door_closed=self.door_closed,
            gas_ok=self.gas_ok,
            touch=touch,
            arc_ok=self.arc and self.current >= self.arc_on_a,
            current_a=self.current,
            voltage_v=self.voltage,
            trigger_on=self.trig,
            sense_on=self.sense,
            fault=self.fault,
            t_ms=int(self.clock.now() * 1000),
        )

    def arm(self) -> bool:
        self.t_last_hb = self.clock.now()
        if self.fault != "NONE" or not self.estop_ok or not self.door_closed:
            return False
        self.armed = True
        return True

    def disarm(self) -> None:
        self.set_trigger(False)
        self.set_sense(False)
        self.armed = False

    def set_sense(self, on: bool) -> bool:
        now = self.clock.now()
        self.t_last_hb = now
        if not on:
            if self.sense:
                self.t_sense_off = now
            self.sense = False
            return True
        if self.fault != "NONE" or not self.estop_ok:
            return False
        if self.trig or now - self.t_trig_off < self.sense_gap_s or self.current >= 2.0:
            return False
        self.sense = True
        self.t_sense_on = now
        return True

    def set_trigger(self, on: bool) -> bool:
        now = self.clock.now()
        self.t_last_hb = now
        if not on:
            if self.trig:
                self.t_trig_off = now
                self._ev("TRIG 0")
            self.trig = False
            return True
        if self.sense:  # firmware: a request that would put both on latches INTERLOCK
            self._latch("INTERLOCK")
            return False
        ok = (
            self.armed
            and self.key_live
            and self.estop_ok
            and self.door_closed
            and (self.gas_ok or not self.gas_required)
            and self.fault == "NONE"
            and not self.sense
            and now - self.t_sense_off >= self.sense_gap_s
        )
        if not ok:
            return False
        self.trig = True
        self.t_trig_on = now
        self.contact_seen = False
        self._ev("TRIG 1")
        return True

    def heartbeat(self) -> None:
        self.t_last_hb = self.clock.now()

    def configure(self, key: str, value: int) -> int:
        """Same keys as the firmware's ``CFG`` command."""
        if key == "arc_on_da":
            self.arc_on_a = value / 10.0
        elif key == "arc_start_ms":
            self.arc_start_timeout_s = value / 1000.0
        elif key == "arc_lost_ms":
            self.arc_lost_s = value / 1000.0
        elif key == "hb_ms":
            self.hb_timeout_s = value / 1000.0
        elif key == "sense_gap_ms":
            self.sense_gap_s = value / 1000.0
        elif key == "gas_required":
            self.gas_required = bool(value)
        else:
            raise KeyError(key)
        return value

    def reset_faults(self) -> bool:
        if self.trig or not self.estop_ok:
            return False
        self.fault = "NONE"
        self.armed = False
        return True

    # -- welder + supervisor model
    def _update(self, t: float) -> None:
        for inj in [i for i in self.injections if i.t <= t]:
            self.injections.remove(inj)
            if inj.kind == "estop":
                self.estop_ok = False
            elif inj.kind == "door":
                self.door_closed = False
            elif inj.kind == "key_dry":
                self.key_live = False
            elif inj.kind == "key_live":
                self.key_live = True
            elif inj.kind == "arc_lost":
                self.max_arc_length_m = 0.0  # arc blows out
            elif inj.kind == "no_arc":
                self.max_arc_length_m = -1.0  # never ignites
        # supervisor rules
        if self.key_live != self._key_prev:  # firmware: turning the key either way disarms
            self._key_prev = self.key_live
            if self.trig:
                self._latch("KEY")
            self.armed = False
            self.sense = False
        if self._active() and t - self.t_last_hb > self.hb_timeout_s:
            self._latch("HB_TIMEOUT")
        if not self.estop_ok and (self._active() or self.fault == "NONE"):
            self._latch("ESTOP")
        if self.trig and not self.door_closed:
            self._latch("DOOR")
        if self.trig and not self.key_live:
            self._latch("KEY")
        # welder: lift-arc (tip height only needed while the trigger is on)
        h = self.tip_height() if self.trig else float("inf")
        if self.trig and t - self.t_trig_on >= self.preflow_s:
            if not self.arc:
                if h <= 0.0:
                    self.contact_seen = True
                    self.current = 5.0  # low touch current, below arc-on threshold
                    self.voltage = 0.5
                elif self.contact_seen and 0.0 < h <= self.max_arc_length_m:
                    self.arc = True
                    self.t_arc = t
                    self._ev("ARC ignited")
                else:
                    self.current = 0.0
                    self.voltage = 0.0
            if self.arc:
                if h > self.max_arc_length_m or h <= -0.0005:
                    self.arc = False  # arc blown out / tungsten dipped
                    self.current = 0.0
                    self.voltage = 0.0
                    self._ev("ARC extinguished")
                else:
                    ramp = min(1.0, (t - self.t_arc) / self.upslope_s) if self.upslope_s > 0 else 1.0
                    self.current = 5.0 + ramp * (self.I_set - 5.0)
                    self.voltage = self.arc_v(self.current, max(h, 0.0) * 1000.0)
        elif not self.trig:
            self.arc = False
            self.current = 0.0
            self.voltage = 0.0
        # supervision of the arc, same rule as the firmware: the arc counts as
        # established once the current has reached arc_on; before that only
        # NO_ARC (timeout from trigger) can fire, after it only ARC_LOST.
        if self.trig:
            if self.current >= self.arc_on_a:
                self.established = True
                self.t_low = None
            elif self.established:
                if self.t_low is None:
                    self.t_low = t
                if t - self.t_low > self.arc_lost_s:
                    self._latch("ARC_LOST")
            elif t - self.t_trig_on > self.arc_start_timeout_s:
                self._latch("NO_ARC")
        else:
            self.t_low = None
            self.established = False
        self.samples.append((t, self.current, self.voltage, self.trig, self.sense))
