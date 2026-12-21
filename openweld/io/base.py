"""Hardware abstraction layer (HAL).

The weld sequencer talks only to these two interfaces, so the same job runs
on the simulator, on a PAROL6, on a G-code gantry or on any other arm for
which someone writes a ~200-line adapter.  See docs/learn/08-software.md.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field

import numpy as np


class Motion(abc.ABC):
    """Handle on a motion that was started without waiting."""

    @abc.abstractmethod
    def done(self) -> bool: ...

    @abc.abstractmethod
    def cancel(self) -> None: ...


class RobotBackend(abc.ABC):
    """Motion interface. Poses are 4x4 TCP poses in the robot base frame (m)."""

    name: str = "robot"

    @abc.abstractmethod
    def set_tool(self, T_flange_tcp: np.ndarray) -> None:
        """Tell the controller where the TCP is (OpenWeld tool frame: +Z out
        of the torch along the electrode)."""

    @abc.abstractmethod
    def tcp_pose(self) -> np.ndarray: ...

    @abc.abstractmethod
    def flange_pose(self) -> np.ndarray:
        """Pose of the controller's flange frame (used for TCP calibration)."""

    @abc.abstractmethod
    def move_joint(self, T_target: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        """Joint-interpolated move (free/air moves only)."""

    def move_joints(self, q_model: np.ndarray, speed_fraction: float = 0.3) -> Motion:
        """Joint move to planned joint angles (model convention, rad).

        Preferred for the first approach of a program: a Cartesian joint move
        lets the controller's IK pick the arm configuration, which may be a
        different branch from the one the planner verified."""
        raise NotImplementedError

    @abc.abstractmethod
    def move_linear(self, T_target: np.ndarray, speed: float) -> Motion:
        """Straight-line TCP move at ``speed`` m/s (constant tool speed)."""

    @abc.abstractmethod
    def stop(self) -> None:
        """Stop motion as fast as the controller allows (not a safety stop)."""

    @abc.abstractmethod
    def estop_ok(self) -> bool:
        """The robot controller's own E-stop input is healthy."""

    def close(self) -> None:  # pragma: no cover - optional
        pass


@dataclass
class WeldIOStatus:
    """Snapshot of the weld I/O supervisor (WIS) state."""

    state: str = "IDLE"  # IDLE | ARMED | SENSE | ARC | FAULT
    estop_ok: bool = True
    key_live: bool = False  # key switch: False = DRY (arc impossible in hardware)
    door_closed: bool = True
    gas_ok: bool = True
    touch: bool = False
    arc_ok: bool = False
    current_a: float = 0.0
    voltage_v: float = 0.0
    trigger_on: bool = False
    sense_on: bool = False
    fault: str = "NONE"
    t_ms: int = 0
    extra: dict = field(default_factory=dict)


class WeldIO(abc.ABC):
    """Interface to the Weld I/O Supervisor (or its simulation).

    Contract (enforced by the firmware too, see firmware/weld_supervisor):
      * ``set_trigger(True)`` only succeeds when ARMED, key LIVE, E-stop OK,
        door closed and the sense relay has been off >= 50 ms.
      * ``set_sense(True)`` only succeeds when the trigger is off and there is
        no arc current.
      * While ARMED, SENSE or ARC the host must call ``heartbeat()`` at least
        every 100 ms; the supervisor faults (trigger off) after 300 ms.
      * Faults latch until ``reset_faults()``.
    """

    @abc.abstractmethod
    def status(self) -> WeldIOStatus: ...

    @abc.abstractmethod
    def arm(self) -> bool: ...

    @abc.abstractmethod
    def disarm(self) -> None: ...

    @abc.abstractmethod
    def set_sense(self, on: bool) -> bool: ...

    @abc.abstractmethod
    def set_trigger(self, on: bool) -> bool: ...

    @abc.abstractmethod
    def heartbeat(self) -> None: ...

    @abc.abstractmethod
    def reset_faults(self) -> bool: ...

    def close(self) -> None:  # pragma: no cover - optional
        pass


class Clock(abc.ABC):
    """Time source, so the same sequencer runs in real time or simulated time."""

    @abc.abstractmethod
    def now(self) -> float: ...

    @abc.abstractmethod
    def sleep(self, dt: float) -> None: ...


class RealClock(Clock):
    def now(self) -> float:
        import time

        return time.monotonic()

    def sleep(self, dt: float) -> None:
        import time

        time.sleep(dt)
