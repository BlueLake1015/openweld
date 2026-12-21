"""RobotBackend adapter for a real PAROL6 via its official Python API.

Install the API separately (GPL-3.0):
    pip install git+https://github.com/PCrnjak/PAROL6-python-API
and start its controller (``parol6-server``) as its docs describe.

Written against PAROL6-python-API @ 6f17f41 (Oct 2026).  Facts this adapter
relies on (all from that source and the PAROL docs @ 63481d3):

* poses are [x, y, z, rx, ry, rz] in mm and degrees, orientation as
  intrinsic XYZ, R = Rx @ Ry @ Rz (parol6/commands/cartesian_commands.py
  uses pinokin.se3_from_rpy; docs/theory/reference-frames.md);
* the API's flange frame has Y and Z the other way round from the model's
  (its +Z points back into the wrist; known issue KI-11), and its bare
  flange point sits 37 mm from the wrist centre where the v3.1 model puts
  the flange face at 50.5 mm (docs/theory/reference-frames.md);
* ``set_tcp_transform(x, y, z, roll, pitch, yaw)`` takes mm and intrinsic
  XYZ degrees relative to the API flange frame;
* ``move_l(pose, duration=...)`` times a straight move; ``move_p`` runs a
  process move at constant tool speed; ``wait=False`` returns a command
  index for ``wait_command(index, timeout)``;
* ``write_io`` is immediate (not queued with motion) -- so OpenWeld never
  uses PAROL6 outputs for the arc; the Weld I/O Supervisor owns the arc.

Everything that depends on these facts is isolated in the small conversion
functions below and checked during commissioning (docs/build/03-commissioning.md,
step C4 "orientation check").
"""
from __future__ import annotations

import numpy as np

from ..spatial import inv_T, make_T, matrix_to_xyz_intrinsic, rot_x, xyz_intrinsic_to_matrix
from .base import Motion, RobotBackend

# API flange frame expressed in the model flange frame: rotated 180 deg about
# X (Y and Z flipped) and moved 13.5 mm back along the J6 axis towards the
# wrist (50.5 mm - 37 mm).
API_FLANGE_OFFSET_M = 0.0135
T_MODELFLANGE_APIFLANGE = make_T(rot_x(np.pi), [0.0, 0.0, -API_FLANGE_OFFSET_M])


def pose_to_api(T: np.ndarray) -> list[float]:
    """4x4 pose (m) -> PAROL6 API pose list [mm, mm, mm, deg, deg, deg]."""
    a, b, c = np.degrees(matrix_to_xyz_intrinsic(T[:3, :3]))
    x, y, z = T[:3, 3] * 1000.0
    return [float(x), float(y), float(z), float(a), float(b), float(c)]


def api_to_pose(p: list[float]) -> np.ndarray:
    """PAROL6 API pose list -> 4x4 pose (m)."""
    R = xyz_intrinsic_to_matrix(*np.radians(p[3:6]))
    return make_T(R, np.asarray(p[:3], dtype=float) / 1000.0)


def model_tool_to_api_tool(T_modelflange_tcp: np.ndarray) -> np.ndarray:
    """A TCP given in the model flange frame -> the same TCP in the API flange frame."""
    return inv_T(T_MODELFLANGE_APIFLANGE) @ T_modelflange_tcp


def api_tcp_transform_args(T_apiflange_tcp: np.ndarray) -> tuple[float, float, float, float, float, float]:
    """Arguments for ``set_tcp_transform`` (mm, intrinsic XYZ deg)."""
    x, y, z = T_apiflange_tcp[:3, 3] * 1000.0
    a, b, c = np.degrees(matrix_to_xyz_intrinsic(T_apiflange_tcp[:3, :3]))
    return float(x), float(y), float(z), float(a), float(b), float(c)


class _Parol6Motion(Motion):
    def __init__(self, client, index: int):
        self.client = client
        self.index = index
        self._done = index < 0

    def done(self) -> bool:
        if not self._done:
            self._done = bool(self.client.wait_command(self.index, timeout=0.005))
        return self._done

    def cancel(self) -> None:
        self.client.stop()
        self._done = True


class Parol6Backend(RobotBackend):
    """OpenWeld RobotBackend on top of ``parol6.RobotClient``.

    ``tcp_in_api_flange``: set ``True`` when the tool transform passed to
    :meth:`set_tool` was measured by pivot calibration in the API's own
    flange frame (recommended); ``False`` converts a nominal model-frame TCP.
    """

    name = "parol6"

    def __init__(self, client=None, host: str = "127.0.0.1", port: int = 5001, tcp_in_api_flange: bool = False, linear_accel_fraction: float = 0.3):
        if client is None:
            from parol6 import RobotClient  # GPL-3.0, installed separately

            client = RobotClient(host=host, port=port)
        self.c = client
        self.tcp_in_api_flange = tcp_in_api_flange
        self.accel = linear_accel_fraction
        self._T_apiflange_tcp = np.eye(4)

    # -- tool ---------------------------------------------------------------
    def set_tool(self, T_flange_tcp: np.ndarray) -> None:
        T = T_flange_tcp if self.tcp_in_api_flange else model_tool_to_api_tool(T_flange_tcp)
        self._T_apiflange_tcp = T
        self.c.select_tool("NONE")
        idx = self.c.set_tcp_transform(*api_tcp_transform_args(T))
        self.c.wait_command(idx, timeout=5.0)

    # -- state ----------------------------------------------------------------
    def tcp_pose(self) -> np.ndarray:
        p = self.c.pose("WRF")
        if p is None:
            raise TimeoutError("PAROL6 did not report its pose")
        return api_to_pose(p)

    def flange_pose(self) -> np.ndarray:
        """API flange pose (the frame pivot calibration should be done in)."""
        return self.tcp_pose() @ inv_T(self._T_apiflange_tcp)

    def estop_ok(self) -> bool:
        return not bool(self.c.is_estop_pressed())

    # -- motion -------------------------------------------------------------
    def move_joint(self, T_target: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        idx = self.c.move_j(pose=pose_to_api(T_target), speed=speed_fraction, accel=0.3, wait=False)
        return _Parol6Motion(self.c, idx)

    def move_joints(self, q_model: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        """Joint move to planned model joint angles, sent as robot angles
        (robot = model + [0, -90, 180, 0, 0, 180] deg, robot_descriptions
        docs/LIMITS_AND_POSES.md)."""
        from ..models.parol6 import model_to_robot_deg

        idx = self.c.move_j([float(v) for v in model_to_robot_deg(q_model)], speed=speed_fraction, accel=0.3, wait=False)
        return _Parol6Motion(self.c, idx)

    def move_linear(self, T_target: np.ndarray, speed: float) -> Motion:
        """Straight TCP move at ``speed`` (m/s), timed with ``duration``.

        For welding travel the duration is the path length over the speed,
        so the API's own planner holds the tool speed; ``move_p`` with one
        waypoint is the API's constant-tool-speed 'process move'."""
        cur = self.tcp_pose()
        L = float(np.linalg.norm(T_target[:3, 3] - cur[:3, 3]))
        duration = max(L / max(speed, 1e-6), 0.05)
        if speed <= 0.01:  # process speeds: constant tool speed
            idx = self.c.move_p([pose_to_api(T_target)], duration=duration, wait=False)
        else:
            idx = self.c.move_l(pose_to_api(T_target), duration=duration, wait=False)
        return _Parol6Motion(self.c, idx)

    def stop(self) -> None:
        self.c.stop()

    def close(self) -> None:
        close = getattr(self.c, "close", None)
        if close:
            close()
