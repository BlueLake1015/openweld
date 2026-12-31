"""Machine settings: one YAML file shared by the simulation and the real gantry."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from dataclasses import dataclass, fields
from pathlib import Path

import yaml

DEFAULT = Path(__file__).resolve().parents[1] / "machine/arc_one.yaml"
# Nothing may move on hardware until every one of these has been measured.
MUST_CONFIRM = ("axes", "screws", "scanner", "torch", "stops")


@dataclass(frozen=True)
class Axis:
    min: float
    max: float
    speed: float
    accel: float


@dataclass(frozen=True)
class Scanner:
    lead_mm: float
    offset_y_mm: float
    offset_z_mm: float
    half_width_mm: float
    half_range_mm: float
    rate_hz: float
    clock_offset_s: float
    max_latency_s: float


@dataclass(frozen=True)
class Tracking:
    max_y_mm: float
    max_z_mm: float
    max_slope: float
    jump_mm: float
    window_mm: float
    min_readings: int
    coast_mm: float
    sensor_timeout_s: float
    guard_mm: float
    lag_mm: float
    host_timeout_ms: int


@dataclass(frozen=True)
class Welder:
    settings: str  # "manual" or "analog"
    feed_at_10v: float | None
    voltage_at_10v: float | None
    start_s: float
    burnback_s: float
    sensor_a: float
    voltage_sensor: bool
    gas_switch: bool
    fume_switch: bool
    fan_after_s: float
    door_after_s: float

    def millivolts(self, feed_m_min: float, voltage_v: float) -> tuple[int, int]:
        """Control voltages for the welder. Only for analog settings."""
        out = round(10000 * feed_m_min / self.feed_at_10v), round(10000 * voltage_v / self.voltage_at_10v)
        if not all(0 <= mv <= 10000 for mv in out):
            raise ValueError(f"{feed_m_min} m/min and {voltage_v} V are outside the welder's range")
        return out


def _welder(d) -> Welder:
    names = {f.name for f in fields(Welder)}
    if not isinstance(d, dict) or set(d) != names:
        raise ValueError(f"welder: expected exactly {sorted(names)}")
    w = Welder(**d)
    if w.settings not in ("manual", "analog"):
        raise ValueError("welder.settings: expected manual or analog")
    if w.settings == "analog" and not (w.feed_at_10v and w.voltage_at_10v and min(w.feed_at_10v, w.voltage_at_10v) > 0):
        raise ValueError("welder: analog settings need feed_at_10v and voltage_at_10v")
    limits = {"start_s": (0, 60), "burnback_s": (0.1, 5), "sensor_a": (100, 6000), "fan_after_s": (0, 600), "door_after_s": (0, 600)}
    for name, (lo, hi) in limits.items():
        value = getattr(w, name)
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError(f"welder.{name}: expected {lo} to {hi}")
    if any(type(getattr(w, k)) is not bool for k in ("voltage_sensor", "gas_switch", "fume_switch")):
        raise ValueError("welder: the switches must be true or false")
    return w


@dataclass(frozen=True)
class Machine:
    name: str
    axes: dict[str, Axis]
    park: tuple[float, float, float]
    safe_lift_mm: float
    offset_speed: float
    scanner: Scanner
    tracking: Tracking
    screw_lead_mm: float | None
    confirmed: dict
    drives: dict
    home: dict
    welder: Welder

    def offset_ratio(self, axis: str) -> float:
        """Share of an axis kept free for corrections (LinuxCNC OFFSET_AV_RATIO)."""
        return self.offset_speed / self.axes[axis].speed if axis in "YZ" else 0.0

    def plan_speed(self, axis: str) -> float:
        """Fastest programmed speed once that share is taken off."""
        return self.axes[axis].speed * (1 - self.offset_ratio(axis))

    def unconfirmed(self) -> list[str]:
        missing = [k for k in MUST_CONFIRM if not self.confirmed.get(k)]
        if self.screw_lead_mm is None and "screws" not in missing:
            missing.append("screws")
        return missing

    def inside(self, x: float, y: float, z: float) -> bool:
        return all(self.axes[k].min <= v <= self.axes[k].max for k, v in zip("XYZ", (x, y, z), strict=True))


def _section(cls, data, where):
    names = {f.name for f in fields(cls)}
    if not isinstance(data, dict) or set(data) != names:
        raise ValueError(f"{where}: expected exactly {sorted(names)}")
    for key, value in data.items():
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{where}.{key}: not a number")
    return cls(**data)


def load_machine(path: str | Path = DEFAULT) -> Machine:
    d = yaml.safe_load(Path(path).read_text())
    if set(d.get("axes", {})) != set("XYZ"):
        raise ValueError("axes: expected X, Y and Z")
    axes = {k: _section(Axis, v, f"axes.{k}") for k, v in d["axes"].items()}
    m = Machine(
        name=d["name"],
        axes=axes,
        park=tuple(map(float, d["park"])),
        safe_lift_mm=float(d["safe_lift_mm"]),
        offset_speed=float(d["offset_speed"]),
        drives=dict(d["drives"]),
        scanner=_section(Scanner, d["scanner"], "scanner"),
        tracking=_section(Tracking, d["tracking"], "tracking"),
        screw_lead_mm=d.get("screw_lead_mm"),
        confirmed=d.get("confirmed") or {},
        home=dict(d["home"]),
        welder=_welder(d.get("welder")),
    )
    s, t = m.scanner, m.tracking
    problems = []
    if any(a.min >= a.max or a.speed <= 0 or a.accel <= 0 for a in axes.values()):
        problems.append("axis limits")
    if any(not 0 < m.offset_ratio(k) <= 0.9 for k in "YZ"):
        problems.append("offset_speed must be above 0 and at most 90 % of the Y and Z speed")
    if set(m.home) != set("XYZ") or not set(m.home.values()) <= {"min", "max"}:
        problems.append("home: expected min or max for X, Y and Z")
    if not m.inside(*m.park):
        problems.append("park position outside travel")
    if min(s.lead_mm, s.rate_hz, s.max_latency_s, s.half_width_mm, s.half_range_mm) <= 0:
        problems.append("scanner values must be positive")
    if t.guard_mm + t.window_mm + 1 >= s.lead_mm:
        problems.append("scanner lead too short for the tracking window and guard distance")
    if min(t.max_y_mm, t.max_z_mm, t.max_slope, t.jump_mm, t.window_mm, t.min_readings, t.coast_mm) <= 0:
        problems.append("tracking limits must be positive")
    if problems:
        raise ValueError("; ".join(problems))
    return m
