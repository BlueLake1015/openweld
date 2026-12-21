"""Weld path geometry: seams, torch orientation, approach/weld/retract poses.

Everything here is pure geometry in the *work-object frame* W (the fixture
frame found by calibration).  The sequencer maps W to the robot base with
``T_base_work`` at run time, so a program never contains robot coordinates.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..robot_model import SerialChain
from ..spatial import axis_angle_to_matrix, make_T
from .wps import WeldProcedure


@dataclass
class Seam:
    """A straight seam on a flat plate surface, in the work-object frame (m)."""

    name: str
    start: np.ndarray
    end: np.ndarray
    normal: np.ndarray  # plate surface normal pointing away from the material

    def __post_init__(self):
        self.start = np.asarray(self.start, dtype=float)
        self.end = np.asarray(self.end, dtype=float)
        n = np.asarray(self.normal, dtype=float)
        self.normal = n / np.linalg.norm(n)
        if abs(np.dot(self.direction, self.normal)) > 1e-6:
            raise ValueError("seam direction must be perpendicular to the surface normal")

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.end - self.start))

    @property
    def direction(self) -> np.ndarray:
        d = self.end - self.start
        return d / np.linalg.norm(d)

    def point(self, s: float) -> np.ndarray:
        """Point at fraction s in [0,1] along the seam."""
        return self.start + s * (self.end - self.start)


def torch_rotation(travel: np.ndarray, normal: np.ndarray, push_deg: float, work_deg: float, spin_deg: float) -> np.ndarray:
    """Orientation of the OpenWeld tool frame (Z along the electrode).

    * start with Z_T = -normal (torch perpendicular to the plate),
      X_T = travel direction;
    * tilt by the *push angle* about the axis (normal x travel) so the
      electrode leans forward, pointing in the travel direction;
    * tilt by the *work angle* about the travel direction;
    * spin by ``spin_deg`` about the electrode axis.  The torch is
      axisymmetric, so spin does not change the weld -- it is the free 6th
      DOF that the planner uses to stay away from joint limits and to keep the
      wrist out of the arc plume.
    """
    t = travel / np.linalg.norm(travel)
    n = normal / np.linalg.norm(normal)
    R0 = np.column_stack([t, np.cross(-n, t), -n])  # X=t, Z=-n, Y=Z x X
    # push: rotate Z towards +t (about Y_T axis expressed in world: -n x t ... )
    # Rotating about Y0 by +a sends Z0 toward +X0 (= t).
    R = R0 @ axis_angle_to_matrix([0, 1, 0], np.radians(push_deg))
    R = axis_angle_to_matrix(t, np.radians(work_deg)) @ R
    R = R @ axis_angle_to_matrix([0, 0, 1], np.radians(spin_deg))
    return R


@dataclass
class SeamPoses:
    clear_start: np.ndarray  # above the start, safe for joint moves
    search_start: np.ndarray  # touch search begins here (above the start)
    search_end: np.ndarray  # touch search begins here (above the end)
    arc_start: np.ndarray  # tip at arc length above the start (nominal surface)
    arc_end: np.ndarray  # tip at arc length above the end (nominal surface)
    clear_end: np.ndarray
    R: np.ndarray


def seam_poses(seam: Seam, wps: WeldProcedure, spin_deg: float, clearance_m: float = 0.030) -> SeamPoses:
    """Nominal key poses for one seam (work frame)."""
    R = torch_rotation(seam.direction, seam.normal, wps.push_angle_deg, wps.work_angle_deg, spin_deg)
    z = R[:, 2]  # electrode direction (towards work)
    run = wps.run_on_mm / 1000.0
    p0 = seam.start - run * seam.direction
    p1 = seam.end + run * seam.direction
    arc = wps.arc_length_mm / 1000.0
    sc = wps.search_clearance_mm / 1000.0

    # back off along the electrode axis so the tip lands on the seam point
    def along(p, h):
        # tip at height h above p measured along the plate normal, moving
        # along the electrode axis (a tilted torch backs off diagonally)
        return p - z * (h / float(np.dot(-z, seam.normal)))

    return SeamPoses(
        clear_start=make_T(R, p0 + clearance_m * seam.normal),
        search_start=make_T(R, along(p0, sc)),
        search_end=make_T(R, along(p1, sc)),
        arc_start=make_T(R, along(p0, arc)),
        arc_end=make_T(R, along(p1, arc)),
        clear_end=make_T(R, p1 + clearance_m * seam.normal),
        R=R,
    )


def corrected_weld_line(
    seam: Seam, wps: WeldProcedure, R: np.ndarray, h_start: float, h_end: float
) -> tuple[np.ndarray, np.ndarray]:
    """Arc start/end poses after touch sensing.

    ``h_start``/``h_end``: measured surface offset along the normal at the
    seam ends (m, + means the surface is higher than nominal).  The weld
    line is shifted so the arc length stays constant along the seam even if
    the fixture is tilted or the arm's absolute accuracy is poor."""
    z = R[:, 2]
    run = wps.run_on_mm / 1000.0
    p0 = seam.start - run * seam.direction + h_start * seam.normal
    p1 = seam.end + run * seam.direction + h_end * seam.normal
    arc = wps.arc_length_mm / 1000.0
    k = 1.0 / float(np.dot(-z, seam.normal))
    return make_T(R, p0 - z * arc * k), make_T(R, p1 - z * arc * k)


# --------------------------------------------------------------- planning
def program_motions(seam: Seam, wps: WeldProcedure, spin_deg: float, clearance_m: float = 0.030) -> list[tuple[str, str, np.ndarray]]:
    """The nominal motion list of one seam, in execution order (work frame).

    Mirrors WeldSequencer._weld_seam with touch_end_first=True and zero
    touch correction.  Each item is (name, 'joint'|'linear', T)."""
    P = seam_poses(seam, wps, spin_deg, clearance_m)
    run = wps.run_on_mm / 1000.0
    touch_end = make_T(P.R, seam.end + run * seam.direction)
    touch_start = make_T(P.R, seam.start - run * seam.direction)
    return [
        ("clear_end", "joint", P.clear_end),
        ("search_end", "linear", P.search_end),
        ("touch_end", "linear", touch_end),
        ("search_end_up", "linear", P.search_end),
        ("clear_end_up", "linear", P.clear_end),
        ("clear_start", "linear", P.clear_start),
        ("search_start", "linear", P.search_start),
        ("touch_start", "linear", touch_start),
        ("lift", "linear", P.arc_start),
        ("weld", "linear", P.arc_end),
        ("retract", "linear", P.clear_end),
    ]


@dataclass
class SpinChoice:
    spin_deg: float
    min_joint_margin_rad: float
    min_manipulability: float
    wrist_plume_offset_m: float
    feasible: bool
    q_path: np.ndarray | None = None  # joint path of the weld travel
    reason: str = ""
    max_static_util: float = 0.0  # worst |gravity+tool+cable torque| / derated limit
    q_first: np.ndarray | None = None  # planned joints of the first (joint) move


def evaluate_spin(
    chain: SerialChain,
    T_base_work: np.ndarray,
    seam: Seam,
    wps: WeldProcedure,
    spin_deg: float,
    q_seed: np.ndarray,
    wrist_link: str = "wrist_2_link",
    clearance_m: float = 0.030,
    tool_mass_kg: float = 0.40,
    tool_com_tcp: np.ndarray | None = None,
    cable_force_n: float = 3.0,
) -> SpinChoice:
    """Replay the whole seam program with controller-like warm-started IK.

    Joint moves are seeded from the current joints (as PAROL6's numerical IK
    does), linear moves are tracked sample by sample; any IK failure or
    branch flip makes the spin infeasible."""
    from ..trajectory import track_linear

    q = np.asarray(q_seed, dtype=float)
    T_cur = chain.fk(q)
    from ..models import parol6

    margins, manip, plume, util = [], [], [], []
    q_weld = None
    q_first = None
    limit = np.minimum(chain.effort, parol6.rated_joint_torque() * 0.70)
    com = np.zeros(3) if tool_com_tcp is None else tool_com_tcp
    for name, kind, T_w in program_motions(seam, wps, spin_deg, clearance_m):
        T_b = T_base_work @ T_w
        if kind == "joint":
            r = chain.ik(T_b, q)
            if not r.success:
                return SpinChoice(spin_deg, -np.inf, 0.0, 0.0, False, reason=f"{name}: IK failed")
            qs = r.q[None, :]
            if q_first is None:
                q_first = r.q.copy()
        else:
            tr = track_linear(chain, q, T_cur, T_b, max_step_m=0.004, max_step_rad=0.04)
            if not tr.ok:
                return SpinChoice(spin_deg, -np.inf, 0.0, 0.0, False, reason=f"{name}: {tr.reason}")
            qs = tr.q
        margins.append(float(np.min(np.minimum(qs - chain.lower, chain.upper - qs))))
        for qq in (qs[0], qs[-1]):
            tau = chain.gravity_torques(qq, tool_mass_kg, com, np.array([0.0, 0.0, -cable_force_n]))
            util.append(float(np.max(np.abs(tau) / limit)))
        if name == "weld":
            q_weld = qs
            for qq in qs[:: max(1, len(qs) // 10)]:
                manip.append(chain.manipulability(qq))
                wrist = chain.link_poses(qq)[wrist_link][:3, 3]
                arc = chain.fk(qq)[:3, 3]
                plume.append(float(np.linalg.norm((wrist - arc)[:2])))
        q = qs[-1]
        T_cur = T_b
    return SpinChoice(spin_deg, min(margins), min(manip), min(plume), True, q_weld, max_static_util=max(util), q_first=q_first)


def choose_spin(
    chain: SerialChain,
    T_base_work: np.ndarray,
    seam: Seam,
    wps: WeldProcedure,
    q_seed: np.ndarray,
    candidates: np.ndarray | None = None,
    min_plume_offset_m: float = 0.06,
    min_margin_rad: float = np.radians(5.0),
    max_util: float = 0.85,
) -> SpinChoice:
    """Pick the torch spin with the largest worst-case joint-limit margin over
    the whole program, keeping the wrist >= ``min_plume_offset_m`` from the
    plume axis during the weld.  Ties are broken by manipulability."""
    if candidates is None:
        candidates = np.arange(-180, 180, 15.0)
    best: SpinChoice | None = None
    for sp in candidates:
        c = evaluate_spin(chain, T_base_work, seam, wps, float(sp), q_seed)
        if not c.feasible or c.wrist_plume_offset_m < min_plume_offset_m or c.min_joint_margin_rad < min_margin_rad or c.max_static_util > max_util:
            continue
        key = (round(np.degrees(c.min_joint_margin_rad), 0), c.min_manipulability)
        if best is None or key > (round(np.degrees(best.min_joint_margin_rad), 0), best.min_manipulability):
            best = c
    if best is None:
        return SpinChoice(float("nan"), -np.inf, 0.0, 0.0, False, reason="no feasible spin")
    return best


def reachable_torch_pose(
    chain: SerialChain,
    p_base: np.ndarray,
    down_base: np.ndarray,
    q_seed: np.ndarray,
    x_ref_base: np.ndarray = np.array([0.0, 1.0, 0.0]),
    spins: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Torch pose at ``p_base`` with the electrode along ``down_base``,
    choosing the spin that is reachable with the largest joint margin.

    Touch probing does not care about the torch spin, so calibration
    programs use this instead of the weld spin.  Returns (T, q)."""
    spins = np.arange(-180, 180, 15.0) if spins is None else spins
    z = down_base / np.linalg.norm(down_base)
    best = None
    for sp in spins:
        x0 = x_ref_base - np.dot(x_ref_base, z) * z
        x0 /= np.linalg.norm(x0)
        R0 = np.column_stack([x0, np.cross(z, x0), z])
        R = R0 @ axis_angle_to_matrix([0, 0, 1], np.radians(sp))
        T = make_T(R, p_base)
        r = chain.ik(T, q_seed)
        if not r.success:
            continue
        m = float(np.min(np.minimum(r.q - chain.lower, chain.upper - r.q)))
        if best is None or m > best[0]:
            best = (m, T, r.q)
    if best is None:
        raise RuntimeError(f"no reachable torch pose at {np.round(p_base*1000,1)} mm")
    return best[1], best[2]
