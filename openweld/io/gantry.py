"""Interfaces between the welding sequence and the gantry, scanner and joint path.

The simulation and the LinuxCNC driver both implement these, so the welding
sequence is the same for both. All positions are the torch
tip in machine millimetres.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import abc
from dataclasses import dataclass

import numpy as np

# Fault codes from motion/components/ow_seam.h and the motion side.
FAULTS = {
    50: "AXIS_LIMIT",
    51: "X_FOLLOWING",
    52: "Y_FOLLOWING",
    53: "Z_FOLLOWING",
    54: "Y_SKEW",
    55: "MACHINE_OFF",
    56: "CONTROLLER",
    60: "SEAM_STATE",
    61: "SEAM_SEQUENCE",
    62: "SEAM_RANGE",
    63: "SEAM_SLOPE",
    64: "SEAM_SPACING",
    65: "SEAM_LATE",
    66: "SEAM_UNDERRUN",
    67: "SEAM_HOST",
    68: "SEAM_LAG",
    69: "SEAM_REVERSE",
    70: "SEAM_FULL",
}


@dataclass(frozen=True)
class GantryState:
    t: float
    x: float  # measured
    y: float
    z: float
    y2: float  # second Y motor
    nominal: tuple[float, float, float]  # programmed position without corrections
    moving: bool
    fault: int
    knots: int  # corrections received
    done: bool
    want: tuple[float, float]  # requested Y and Z correction
    offset: tuple[float, float]  # applied Y and Z correction


@dataclass(frozen=True)
class Profile:
    """One exposure of the laser scanner, in its own coordinates."""

    capture_s: float
    y_mm: np.ndarray
    z_mm: np.ndarray  # NaN where the line is missing


class Gantry(abc.ABC):
    @abc.abstractmethod
    def state(self) -> GantryState: ...

    @abc.abstractmethod
    def pose_at(self, t: float) -> tuple[float, float, float] | None:
        """Measured torch position at a past time, or None if not recorded."""

    @abc.abstractmethod
    def follow(self, points: np.ndarray, speed: float) -> None:
        """Start a constant-speed move along points. The first is the current nominal position."""

    @abc.abstractmethod
    def stop(self) -> None:
        """Decelerate to a stop. Not a safety stop."""

    @abc.abstractmethod
    def track(self, first_x: float, end_x: float) -> None:
        """Start applying corrections between two X positions."""

    @abc.abstractmethod
    def correct(self, seq: int, knot) -> None: ...

    @abc.abstractmethod
    def release(self) -> None:
        """Stop tracking and return the correction to zero."""

    @abc.abstractmethod
    def clear_seam_fault(self) -> None:
        """After a tracking fault: hold the correction and allow a lift."""

    @abc.abstractmethod
    def heartbeat(self) -> None: ...

    @abc.abstractmethod
    def estop_ok(self) -> bool: ...

    def hold_brake(self, closed: bool) -> None:
        """Keep the Z brake closed although the motor is on. Only for the brake test."""
        raise NotImplementedError

    def allow_door(self, allowed: bool) -> None:  # noqa: B027 - the simulation has no lock
        """Tell the machine that nothing will move, so the door may be unlocked."""

    def close(self) -> None:  # pragma: no cover - optional
        pass


class ProfileScanner(abc.ABC):
    @abc.abstractmethod
    def poll(self) -> list[Profile]:
        """Exposures that have arrived since the last call, oldest first."""

    def close(self) -> None:  # pragma: no cover - optional
        pass
