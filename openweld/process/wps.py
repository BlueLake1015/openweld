"""MIG/MAG weld procedure for a V-groove, with one entry per weld pass.

The numbers are starting points for a qualified welder to develop on test
pieces. This is not a qualified procedure.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields

THERMAL_EFFICIENCY = 0.8  # EN 1011-1, processes 131/135 (MIG/MAG)


@dataclass(frozen=True)
class Groove:
    """Symmetric single V, plates level, copper or ceramic backing."""

    thickness_mm: float = 6.0
    angle_deg: float = 60.0  # included angle
    gap_mm: float = 2.0  # root opening
    face_mm: float = 1.0  # unbevelled land at the root

    @property
    def depth_mm(self) -> float:
        """Plate surface down to the top of the root face."""
        return self.thickness_mm - self.face_mm

    @property
    def wall(self) -> float:
        """Sideways mm per mm of depth on each wall."""
        return math.tan(math.radians(self.angle_deg / 2))

    @property
    def width_mm(self) -> float:
        return self.gap_mm + 2 * self.depth_mm * self.wall

    @property
    def area_mm2(self) -> float:
        return self.gap_mm * self.thickness_mm + self.depth_mm**2 * self.wall


@dataclass(frozen=True)
class WeldPass:
    name: str
    current_a: float  # expected. MIG current follows wire feed and stick-out.
    voltage_v: float
    wire_feed_m_min: float
    travel_speed_mm_s: float
    offset_y_mm: float = 0.0  # from the tracked groove centre
    offset_z_mm: float = 0.0  # above the root
    weave_mm: float = 0.0  # sideways to each side. 0: straight
    weave_length_mm: float = 12.0  # travel for one left and right swing
    arc_check_a: float | None = None  # stop if left and right current differ by more. None: only record it


def default_passes() -> list[WeldPass]:
    return [
        WeldPass("root", 130, 18.5, 4.8, 5.0),
        WeldPass("cap", 190, 24.0, 8.0, 6.0, offset_z_mm=3.0),
    ]


@dataclass
class WeldProcedure:
    name: str = "OW-WPS-010 MAG V-groove, 6 mm S235, two passes"
    process: str = "135 MAG, solid wire"
    material: str = "S235 / A36 mild steel"
    groove: Groove = field(default_factory=Groove)
    passes: list[WeldPass] = field(default_factory=default_passes)
    wire_mm: float = 1.0
    wire: str = "ISO 14341 G3Si1 (ER70S-6)"
    gas: str = "M21, Ar + 18 % CO2"
    gas_flow_l_min: float = 14.0
    stickout_mm: float = 15.0  # contact tip to work
    preflow_s: float = 0.3
    start_dwell_s: float = 0.3
    crater_dwell_s: float = 0.4
    postflow_hold_s: float = 1.5
    interpass_wait_s: float = 30.0
    # supervision, sent to the weld supervisor
    arc_on_a: float = 30.0
    arc_start_timeout_s: float = 2.0
    arc_lost_timeout_s: float = 0.2

    def heat_input_j_mm(self, p: WeldPass) -> float:
        return THERMAL_EFFICIENCY * p.voltage_v * p.current_a / p.travel_speed_mm_s

    def deposit_mm2(self, p: WeldPass) -> float:
        wire = math.pi / 4 * self.wire_mm**2
        return wire * p.wire_feed_m_min * 1000 / 60 / p.travel_speed_mm_s

    def fill(self) -> float:
        """Deposited area over groove area. About 1.1 leaves a small cap."""
        return sum(map(self.deposit_mm2, self.passes)) / self.groove.area_mm2

    def check(self) -> list[str]:
        """Problems as 'ERROR: ...' or 'WARN: ...'."""
        out = []
        g = self.groove
        if not (3 <= g.thickness_mm <= 20 and 40 <= g.angle_deg <= 90 and 0 <= g.gap_mm <= 4):
            out.append("ERROR: groove outside 3-20 mm, 40-90 deg, 0-4 mm gap")
        if not 0 <= g.face_mm < g.thickness_mm - 2:
            out.append("ERROR: groove too shallow to track")
        if g.width_mm > 16:
            out.append("ERROR: groove wider than the scanner can see with both plate surfaces")
        if not self.passes:
            out.append("ERROR: no weld passes")
        for p in self.passes:
            if not 40 <= p.current_a <= 300:
                out.append(f"ERROR: {p.name}: current outside 40-300 A")
            if not 14 <= p.voltage_v <= 34:
                out.append(f"ERROR: {p.name}: voltage outside 14-34 V")
            if not 2 <= p.travel_speed_mm_s <= 15:
                out.append(f"ERROR: {p.name}: travel speed outside 2-15 mm/s")
            if not 1.5 <= p.wire_feed_m_min <= 20:
                out.append(f"ERROR: {p.name}: wire feed outside 1.5-20 m/min")
            if abs(p.offset_y_mm) > g.width_mm / 2 or not 0 <= p.offset_z_mm <= g.thickness_mm + 2:
                out.append(f"ERROR: {p.name}: offset outside the groove")
            if p.weave_mm:
                room = g.gap_mm / 2 + p.offset_z_mm * g.wall + 0.5  # the wire may just reach the wall
                if not 0 < p.weave_mm <= room:
                    out.append(f"ERROR: {p.name}: weave of {p.weave_mm} mm hits the groove wall, {room:.1f} mm at most")
                if not 4 * p.weave_mm <= p.weave_length_mm <= 40:
                    out.append(f"ERROR: {p.name}: weave length must be between 4 times the weave and 40 mm")
            if p.arc_check_a is not None and not (p.weave_mm and 0 < p.arc_check_a < p.current_a / 2):
                out.append(f"ERROR: {p.name}: arc check needs a weave and a limit below half the current")
            if self.arc_on_a >= 0.5 * p.current_a:
                out.append(f"ERROR: {p.name}: arc-on level must be well below the weld current")
            heat = self.heat_input_j_mm(p)
            if not 200 <= heat <= 2000:
                out.append(f"WARN: {p.name}: heat input {heat:.0f} J/mm is unusual for this plate")
        if self.passes and not 0.95 <= self.fill() <= 1.4:
            out.append(f"WARN: passes fill {self.fill() * 100:.0f} % of the groove (aim for 105-125 %)")
        if not 10 <= self.stickout_mm <= 20:
            out.append("ERROR: stick-out outside 10-20 mm")
        if self.gas_flow_l_min < 10:
            out.append("WARN: gas flow below 10 l/min")
        if not 0.1 <= self.arc_start_timeout_s <= 10 or not 0.01 <= self.arc_lost_timeout_s <= 2:
            out.append("ERROR: arc timeouts outside the supervisor's range")
        return out

    @classmethod
    def from_dict(cls, d: dict) -> WeldProcedure:
        d = dict(d)
        unknown = set(d) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"wps: unknown fields {sorted(unknown)}")
        if "groove" in d:
            d["groove"] = Groove(**d["groove"])
        if "passes" in d:
            d["passes"] = [WeldPass(**p) for p in d["passes"]]
        return cls(**d)
