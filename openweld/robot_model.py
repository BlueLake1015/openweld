"""Generic serial-chain robot model built from a URDF file.

Nothing in this module is PAROL6-specific: point it at any serial-arm URDF
(UR, Franka, AR4, a gantry with prismatic joints...) and you get forward
kinematics, the geometric Jacobian, a damped-least-squares inverse kinematics
solver and gravity/external-load joint torques.  That is the main piece of
OpenWeld that transfers to other robots.

The math is explained step by step in docs/learn/04-kinematics.md.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .spatial import inv_T, make_T, pose_error, rpy_to_matrix

GRAVITY = np.array([0.0, 0.0, -9.80665])


@dataclass
class Inertial:
    mass: float
    com: np.ndarray  # centre of mass in the link frame (m)
    inertia: np.ndarray  # 3x3 about the COM, in the inertial frame


@dataclass
class Joint:
    name: str
    type: str  # 'revolute', 'continuous', 'prismatic' or 'fixed'
    parent: str
    child: str
    T_origin: np.ndarray  # pose of the joint frame in the parent link frame
    axis: np.ndarray  # unit axis in the joint frame
    lower: float = -np.inf
    upper: float = np.inf
    effort: float = np.inf
    velocity: float = np.inf

    @property
    def movable(self) -> bool:
        return self.type in ("revolute", "continuous", "prismatic")


@dataclass
class IKResult:
    q: np.ndarray
    success: bool
    pos_err: float  # m
    rot_err: float  # rad
    iterations: int


@dataclass
class SerialChain:
    """A serial kinematic chain from ``base`` to ``tip`` link."""

    joints: list[Joint]  # all joints (fixed and movable) base -> tip
    inertials: dict[str, Inertial] = field(default_factory=dict)
    base: str = ""
    tip: str = ""
    T_tip_tool: np.ndarray = field(default_factory=lambda: np.eye(4))
    # links rigidly attached (fixed joints) to a chain link but not on the
    # chain itself, e.g. a flange part: name -> (chain link, T_chainlink_link)
    attached: dict[str, tuple[str, np.ndarray]] = field(default_factory=dict)

    # ------------------------------------------------------------------ build
    @classmethod
    def from_urdf(cls, path: str | Path, base: str, tip: str) -> "SerialChain":
        root = ET.parse(str(path)).getroot()
        joints_by_child: dict[str, Joint] = {}
        for j in root.findall("joint"):
            o = j.find("origin")
            xyz = [float(v) for v in (o.get("xyz", "0 0 0") if o is not None else "0 0 0").split()]
            rpy = [float(v) for v in (o.get("rpy", "0 0 0") if o is not None else "0 0 0").split()]
            a = j.find("axis")
            axis = np.array([float(v) for v in (a.get("xyz") if a is not None else "1 0 0").split()])
            if np.linalg.norm(axis) > 0:
                axis = axis / np.linalg.norm(axis)
            lim = j.find("limit")
            kw = {}
            if lim is not None:
                for k in ("lower", "upper", "effort", "velocity"):
                    if lim.get(k) is not None:
                        kw[k] = float(lim.get(k))
            jt = Joint(
                name=j.get("name"),
                type=j.get("type"),
                parent=j.find("parent").get("link"),
                child=j.find("child").get("link"),
                T_origin=make_T(rpy_to_matrix(*rpy), xyz),
                axis=axis,
                **kw,
            )
            if jt.type == "continuous":
                jt.lower, jt.upper = -np.inf, np.inf
            joints_by_child[jt.child] = jt

        # walk from tip back to base
        chain: list[Joint] = []
        link = tip
        while link != base:
            if link not in joints_by_child:
                raise ValueError(f"link {link!r} is not connected to base {base!r}")
            jt = joints_by_child[link]
            chain.append(jt)
            link = jt.parent
        chain.reverse()

        # fixed-joint descendants of chain links carry mass too
        on_chain = {base} | {j.child for j in chain}
        attached: dict[str, tuple[str, np.ndarray]] = {}
        changed = True
        while changed:
            changed = False
            for jt in joints_by_child.values():
                if jt.type != "fixed" or jt.child in on_chain or jt.child in attached:
                    continue
                if jt.parent in on_chain:
                    attached[jt.child] = (jt.parent, jt.T_origin)
                    changed = True
                elif jt.parent in attached:
                    root_link, T = attached[jt.parent]
                    attached[jt.child] = (root_link, T @ jt.T_origin)
                    changed = True

        inertials: dict[str, Inertial] = {}
        for L in root.findall("link"):
            i = L.find("inertial")
            if i is None:
                continue
            m = float(i.find("mass").get("value"))
            o = i.find("origin")
            com = np.array([float(v) for v in (o.get("xyz", "0 0 0") if o is not None else "0 0 0").split()])
            I = i.find("inertia")
            Iv = {k: float(I.get(k, 0.0)) for k in ("ixx", "ixy", "ixz", "iyy", "iyz", "izz")} if I is not None else {}
            inertia = np.array(
                [
                    [Iv.get("ixx", 0), Iv.get("ixy", 0), Iv.get("ixz", 0)],
                    [Iv.get("ixy", 0), Iv.get("iyy", 0), Iv.get("iyz", 0)],
                    [Iv.get("ixz", 0), Iv.get("iyz", 0), Iv.get("izz", 0)],
                ]
            )
            inertials[L.get("name")] = Inertial(m, com, inertia)
        return cls(joints=chain, inertials=inertials, base=base, tip=tip, attached=attached)

    # -------------------------------------------------------------- queries
    @property
    def movable_joints(self) -> list[Joint]:
        return [j for j in self.joints if j.movable]

    @property
    def dof(self) -> int:
        return len(self.movable_joints)

    @property
    def lower(self) -> np.ndarray:
        return np.array([j.lower for j in self.movable_joints])

    @property
    def upper(self) -> np.ndarray:
        return np.array([j.upper for j in self.movable_joints])

    @property
    def effort(self) -> np.ndarray:
        return np.array([j.effort for j in self.movable_joints])

    @property
    def velocity_limit(self) -> np.ndarray:
        return np.array([j.velocity for j in self.movable_joints])

    def within_limits(self, q: np.ndarray, margin: float = 0.0) -> bool:
        q = np.asarray(q)
        return bool(np.all(q >= self.lower + margin) and np.all(q <= self.upper - margin))

    def set_tool(self, T_tip_tool: np.ndarray) -> None:
        """Attach a tool: the TCP pose in the tip-link frame."""
        self.T_tip_tool = np.array(T_tip_tool, dtype=float)

    # ------------------------------------------------------------ kinematics
    def _joint_motion(self, jt: Joint, qi: float) -> np.ndarray:
        if jt.type in ("revolute", "continuous"):
            from .spatial import axis_angle_to_matrix

            return make_T(axis_angle_to_matrix(jt.axis, qi))
        if jt.type == "prismatic":
            return make_T(None, jt.axis * qi)
        return np.eye(4)

    def joints_before(self, link: str) -> int:
        """Number of movable joints between the base and ``link``."""
        if link in self.attached:
            link = self.attached[link][0]
        n = 0
        if link == self.base:
            return 0
        for jt in self.joints:
            if jt.movable:
                n += 1
            if jt.child == link:
                return n
        raise KeyError(link)

    def link_poses(self, q: np.ndarray) -> dict[str, np.ndarray]:
        """Pose of every link frame in the base frame."""
        q = np.asarray(q, dtype=float)
        if q.shape != (self.dof,):
            raise ValueError(f"expected {self.dof} joint values, got shape {q.shape}")
        T = np.eye(4)
        poses = {self.base: T.copy()}
        k = 0
        for jt in self.joints:
            T = T @ jt.T_origin
            if jt.movable:
                T = T @ self._joint_motion(jt, q[k])
                k += 1
            poses[jt.child] = T.copy()
        for name, (parent, T_pc) in self.attached.items():
            poses[name] = poses[parent] @ T_pc
        return poses

    def joint_frames(self, q: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
        """(origin, axis) of each movable joint, in the base frame."""
        q = np.asarray(q, dtype=float)
        out = []
        T = np.eye(4)
        k = 0
        for jt in self.joints:
            T = T @ jt.T_origin
            if jt.movable:
                out.append((T[:3, 3].copy(), T[:3, :3] @ jt.axis))
                T = T @ self._joint_motion(jt, q[k])
                k += 1
        return out

    def fk(self, q: np.ndarray, tool: bool = True) -> np.ndarray:
        """Pose of the tip link (or of the TCP if ``tool``) in the base frame."""
        T = self.link_poses(q)[self.tip]
        return T @ self.T_tip_tool if tool else T

    def jacobian(self, q: np.ndarray, point_in_base: np.ndarray | None = None, n_joints: int | None = None) -> np.ndarray:
        """6xN geometric Jacobian [v; w] at ``point_in_base`` (default: TCP).

        Column i is the velocity of the point produced by unit velocity of
        joint i.  ``n_joints`` limits the Jacobian to the first n movable
        joints -- needed for a point fixed to an intermediate link, which
        the joints after that link do not move.
        """
        if point_in_base is None:
            point_in_base = self.fk(q)[:3, 3]
        J = np.zeros((6, self.dof))
        for i, ((o, z), jt) in enumerate(zip(self.joint_frames(q), self.movable_joints)):
            if n_joints is not None and i >= n_joints:
                break
            if jt.type == "prismatic":
                J[:3, i] = z
            else:
                J[:3, i] = np.cross(z, point_in_base - o)
                J[3:, i] = z
        return J

    def manipulability(self, q: np.ndarray) -> float:
        """Yoshikawa manipulability sqrt(det(J J^T)); 0 at a singularity."""
        J = self.jacobian(q)
        return float(np.sqrt(max(np.linalg.det(J @ J.T), 0.0)))

    def ik(
        self,
        T_target: np.ndarray,
        q0: np.ndarray,
        *,
        max_iter: int = 300,
        pos_tol: float = 1e-6,
        rot_tol: float = 1e-5,
        damping: float = 1e-3,
        rot_weight: float = 0.2,
        max_step: float = 0.2,
    ) -> IKResult:
        """Damped-least-squares (Levenberg-Marquardt) inverse kinematics.

        ``rot_weight`` (m/rad) scales orientation error against position
        error; 0.2 m/rad means 1 degree of orientation error weighs as much
        as ~3.5 mm of position error.  Joint limits are enforced by
        clamping every iterate.
        """
        q = np.clip(np.asarray(q0, dtype=float).copy(), self.lower, self.upper)
        W = np.diag([1, 1, 1, rot_weight, rot_weight, rot_weight])
        e = pose_error(T_target, self.fk(q))
        for it in range(1, max_iter + 1):
            if np.linalg.norm(e[:3]) < pos_tol and np.linalg.norm(e[3:]) < rot_tol:
                return IKResult(q, True, float(np.linalg.norm(e[:3])), float(np.linalg.norm(e[3:])), it)
            J = W @ self.jacobian(q)
            ew = W @ e
            lam2 = damping**2 + 1e-2 * float(ew @ ew)  # adaptive damping (LM)
            dq = J.T @ np.linalg.solve(J @ J.T + lam2 * np.eye(6), ew)
            n = np.linalg.norm(dq)
            if n > max_step:
                dq *= max_step / n
            q_new = np.clip(q + dq, self.lower, self.upper)
            e_new = pose_error(T_target, self.fk(q_new))
            if np.linalg.norm(W @ e_new) < np.linalg.norm(ew) * 1.0001 or n < 1e-12:
                q, e = q_new, e_new
            else:  # reject step, take a smaller one along the same direction
                q = np.clip(q + 0.3 * dq, self.lower, self.upper)
                e = pose_error(T_target, self.fk(q))
        ok = bool(np.linalg.norm(e[:3]) < pos_tol * 10 and np.linalg.norm(e[3:]) < rot_tol * 10)
        return IKResult(q, ok, float(np.linalg.norm(e[:3])), float(np.linalg.norm(e[3:])), max_iter)

    # ------------------------------------------------------------- statics
    def gravity_torques(
        self,
        q: np.ndarray,
        payload_mass: float = 0.0,
        payload_com_tool: np.ndarray | None = None,
        tool_force_base: np.ndarray | None = None,
        tool_force_point_tool: np.ndarray | None = None,
    ) -> np.ndarray:
        """Joint torques (N m) the motors must supply to hold the arm still.

        * every link's mass from the URDF acts at its centre of mass;
        * ``payload_mass`` acts at ``payload_com_tool`` (TCP frame);
        * ``tool_force_base`` is an external force (N, base frame) applied to
          the tool at ``tool_force_point_tool`` (TCP frame) -- e.g. the pull
          of a torch cable.

        tau = - sum_i J_i(c_i)^T (m_i g)  - J(p)^T F_ext
        """
        poses = self.link_poses(q)
        tau = np.zeros(self.dof)
        for name, inert in self.inertials.items():
            if name not in poses or inert.mass <= 0:
                continue
            c = poses[name] @ np.append(inert.com, 1.0)
            J = self.jacobian(q, c[:3], n_joints=self.joints_before(name))
            tau -= J[:3].T @ (inert.mass * GRAVITY)
        T_tcp = self.fk(q)
        if payload_mass > 0:
            pc = np.zeros(3) if payload_com_tool is None else np.asarray(payload_com_tool)
            c = T_tcp @ np.append(pc, 1.0)
            tau -= self.jacobian(q, c[:3])[:3].T @ (payload_mass * GRAVITY)
        if tool_force_base is not None:
            pp = np.zeros(3) if tool_force_point_tool is None else np.asarray(tool_force_point_tool)
            c = T_tcp @ np.append(pp, 1.0)
            tau -= self.jacobian(q, c[:3])[:3].T @ np.asarray(tool_force_base, dtype=float)
        return tau

    def tcp_in_tip(self) -> np.ndarray:
        return self.T_tip_tool.copy()

    def base_to_tcp_inverse(self, q: np.ndarray) -> np.ndarray:
        return inv_T(self.fk(q))
