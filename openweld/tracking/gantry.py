"""Arc One lateral tracking in machine millimetres. Pure dry-run calculations."""

from __future__ import annotations

from dataclasses import dataclass, fields
from hashlib import sha256
from importlib.resources import files
from math import isfinite

from .detectors import locate


def _configuration():
    data = files(__package__).joinpath("arc_one_config.g.txt").read_bytes()
    if sha256(data).hexdigest() != "e5b0fd62c2c71f4587bb40184c4e34f0b309b05ffece318174b57bc3e6c866f8":
        raise ValueError("unrecognized Arc One reference configuration")
    values = {}
    for line in data.decode().splitlines():
        words = line.partition(";")[0].split()
        if words and words[0] in ("M92", "M208", "M203", "M201"):
            values[words[0]] = {v[0]: v[1:] for v in words[1:]}
    return values


_CFG = _configuration()
_BOUNDS = {k: tuple(map(float, v.split(":"))) for k, v in _CFG["M208"].items()}
_STEPS = {k: float(v) for k, v in _CFG["M92"].items()}
_SPEED = {k: float(v) / 60 for k, v in _CFG["M203"].items()}


def _number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("expected a finite number")
    return value


def _check(axis, value):
    low, high = _BOUNDS[axis]
    if not low <= _number(value) <= high:
        raise ValueError(f"{axis} outside Arc One travel")
    return round(value * _STEPS[axis]) / _STEPS[axis]


@dataclass(frozen=True)
class Setup:
    sensor: str
    x_start_mm: float
    y_nominal_mm: float
    z_mm: float
    stations: int
    spacing_mm: float
    speed_mm_s: float
    lead_mm: float
    center_index: float
    mm_per_index: float
    sensor_y_mm: float

    def __post_init__(self):
        if self.sensor not in ("groove", "contrast"):
            raise ValueError("expect groove or contrast")
        for f in fields(self):
            if f.name != "sensor":
                _number(getattr(self, f.name))
        if type(self.stations) is not int or not 2 <= self.stations <= 10000:
            raise ValueError("invalid station count")
        if not (
            0 < self.speed_mm_s <= _SPEED["X"]
            and self.spacing_mm >= 1 / _STEPS["X"]
            and self.lead_mm >= self.spacing_mm
            and 0 <= self.center_index < 2048
            and self.mm_per_index != 0
        ):
            raise ValueError("invalid speed, grid or calibration")
        _check("X", self.x_start_mm - self.lead_mm)
        _check("X", self.x(self.stations - 1))
        _check("Y", self.y_nominal_mm)
        _check("Z", self.z_mm)
        _number((self.lead_mm + self.spacing_mm * (self.stations - 1)) / self.speed_mm_s)
        for value in (self.x_start_mm, self.spacing_mm, self.lead_mm):
            if abs(value - _check("X", value)) > 1e-8:
                raise ValueError("X geometry must align with gantry steps")

    @property
    def period(self):
        return self.spacing_mm / self.speed_mm_s

    def x(self, i):
        return self.x_start_mm + i * self.spacing_mm


@dataclass(frozen=True)
class Frame:
    capture_s: float
    received_s: float
    x_mm: float  # carriage pose at exposure, not at delivery
    y_mm: float
    profile: list


def observations(setup, frames):
    """Process in arrival order. Only yield a measurement for its own station."""
    stream = iter(frames)
    last_received = -1.0
    for i in range(setup.stations):
        f = next(stream, None)
        if f is None:
            raise ValueError(f"station {i}: incomplete stream")
        try:
            t, ready = _number(f.capture_s), _number(f.received_s)
            _check("X", f.x_mm)
            _check("Y", f.y_mm)
            if abs(f.x_mm + setup.lead_mm - setup.x(i)) > 0.5 / _STEPS["X"]:
                raise ValueError("unexpected capture position")
            if abs(t - i * setup.period) > min(0.01, setup.period / 4) or t < 0:
                raise ValueError("capture clock mismatch")
            if ready <= last_received or not 0 <= ready - t <= 0.1:
                raise ValueError("stale or reordered measurement")
            if ready >= (setup.lead_mm + i * setup.spacing_mm) / setup.speed_mm_s:
                raise ValueError("measurement arrived after its target station")
            last_received = ready
            index = locate(f.profile, setup.sensor)
            y = f.y_mm + setup.sensor_y_mm + (index - setup.center_index) * setup.mm_per_index
            _check("Y", y)
            if abs(y - setup.y_nominal_mm) > 5:
                raise ValueError("outside lateral search band")
            yield y
        except ValueError as exc:
            raise ValueError(f"station {i}: {exc}") from exc
    if next(stream, None) is not None:
        raise ValueError("unexpected extra frame")


def _validate_target(setup, i, y, history):
    target = _check("Y", y)
    if abs(target - setup.y_nominal_mm) > 5:
        raise ValueError(f"station {i}: outside lateral search band")
    if history:
        dy = target - history[-1]
        if abs(dy) > min(0.5, _SPEED["Y"] * setup.period):
            raise ValueError(f"station {i}: lateral jump or excessive speed")
        if len(history) >= 2:
            dv = dy - (history[-1] - history[-2])
            if abs(dv) > float(_CFG["M201"]["Y"]) * setup.period**2:
                raise ValueError(f"station {i}: excessive lateral acceleration")
    history.append(target)
    return target


def plan(setup, frames):
    return validate_plan(setup, list(observations(setup, frames)))


def validate_plan(setup, ys):
    if not isinstance(ys, list) or len(ys) != setup.stations:
        raise ValueError("plan must cover every station")
    path = []
    for i, y in enumerate(ys):
        _validate_target(setup, i, y, path)
    return path


def replay(setup, ys, frames=None):
    """Yield dry-run targets. A frame at x measures the seam at x + lead."""
    baseline = validate_plan(setup, ys)
    online = observations(setup, frames) if frames is not None else None
    history = []
    correction = 0.0
    for i, nominal in enumerate(baseline):
        measured = None
        if online is not None:
            measured = next(online)
            residual = measured - nominal
            if abs(residual) > 1.25:
                raise ValueError(f"station {i}: excessive correction")
            delta = 0.8 * (residual - correction)
            correction += max(-0.25, min(0.25, delta))
        target = _validate_target(setup, i, nominal + correction, history)
        yield {
            "x_mm": setup.x(i),
            "y_mm": target,
            "z_mm": setup.z_mm,
            "due_s": setup.lead_mm / setup.speed_mm_s + i * setup.period,
            "baseline_mm": nominal,
            "measured_mm": measured,
            "correction_mm": target - nominal,
        }
    if online is not None:
        next(online, None)  # validate stream length on completion
