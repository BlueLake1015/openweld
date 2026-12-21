"""Weld Procedure Specification (WPS) for robotic lift-arc GTAW (TIG).

A WPS fixes every variable that changes the weld.  The default below is a
*starting point* for the procedure qualification that a qualified welding
operator performs on coupons (docs/build/05-live-welding-handover.md); it is
not a qualified procedure.

Heat input follows EN 1011-1 / ISO/TR 17671-1:
    Q [J/mm] = k * U [V] * I [A] / v [mm/s]
with thermal efficiency k = 0.6 for GTAW.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

GTAW_THERMAL_EFFICIENCY = 0.6  # EN 1011-1 Table 1, process 141 (TIG)


def arc_voltage_estimate(current_a: float, arc_length_mm: float) -> float:
    """Rough argon GTAW arc-voltage model, U = 8.0 + 1.6 L + 0.01 I.

    Fitted to typical published values (about 10-12 V for 1-2 mm arcs at
    30-100 A in argon).  It is a teaching approximation: the real voltage
    depends on tungsten tip angle, gas and contamination, and should be
    measured with the optional isolated voltage channel."""
    return 8.0 + 1.6 * arc_length_mm + 0.01 * current_a


@dataclass
class WeldProcedure:
    name: str = "OW-WPS-001 autogenous square butt, 1.0 mm AISI 304"
    process: str = "141 GTAW (TIG), lift-arc start, DCEN, autogenous (no filler)"
    material: str = "AISI 304 / 1.4301 austenitic stainless sheet"
    thickness_mm: float = 1.0
    joint: str = "square butt, zero gap, clamped on grooved copper backing bar"
    # electrical
    current_a: float = 45.0
    arc_length_mm: float = 1.5
    # motion
    travel_speed_mm_s: float = 3.0
    push_angle_deg: float = 10.0  # torch leans forward in travel direction
    work_angle_deg: float = 0.0  # sideways tilt from the plate normal (butt: 0)
    start_dwell_s: float = 0.8  # hold after arc OK to form the puddle
    crater_dwell_s: float = 0.6  # hold at the end before arc off (crater fill)
    run_on_mm: float = 0.0  # extra travel past seam ends (tabs) if used
    # gas
    shielding_gas: str = "argon 99.996 % (ISO 14175 I1)"
    gas_flow_l_min: float = 8.0
    preflow_s: float = 0.5  # welder-controlled; robot waits this long after trigger
    postflow_s: float = 6.0  # welder-controlled; robot holds still at least postflow_hold_s
    postflow_hold_s: float = 3.0
    # electrode
    tungsten: str = "EWLa-2 (2 % lanthanated), 1.6 mm, 30 deg included grind, 0.2 mm flat"
    tungsten_stickout_mm: float = 4.0
    cup: str = "#6 (9.5 mm) gas lens"
    # touch sensing / lift arc
    search_clearance_mm: float = 5.0  # start the touch search this far above nominal
    search_distance_mm: float = 10.0  # give up after this travel
    search_speed_mm_s: float = 2.0
    lift_speed_mm_s: float = 3.0
    # supervision thresholds
    arc_on_threshold_a: float = 10.0
    arc_start_timeout_s: float = 3.0
    arc_lost_timeout_s: float = 0.2
    notes: list[str] = field(default_factory=list)

    # ------------------------------------------------------------- derived
    @property
    def arc_voltage_v(self) -> float:
        return arc_voltage_estimate(self.current_a, self.arc_length_mm)

    @property
    def arc_power_w(self) -> float:
        return self.arc_voltage_v * self.current_a

    @property
    def heat_input_j_per_mm(self) -> float:
        return GTAW_THERMAL_EFFICIENCY * self.arc_voltage_v * self.current_a / self.travel_speed_mm_s

    def weld_time_s(self, seam_length_mm: float) -> float:
        return (seam_length_mm + 2 * self.run_on_mm) / self.travel_speed_mm_s + self.start_dwell_s + self.crater_dwell_s

    def to_dict(self) -> dict:
        d = asdict(self)
        d["derived"] = {
            "arc_voltage_v_est": round(self.arc_voltage_v, 2),
            "arc_power_w_est": round(self.arc_power_w, 1),
            "heat_input_j_per_mm_est": round(self.heat_input_j_per_mm, 1),
        }
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "WeldProcedure":
        d = {k: v for k, v in d.items() if k in cls.__dataclass_fields__}
        return cls(**d)

    # ----------------------------------------------------------- validation
    def check(self, robot_max_tcp_speed_mm_s: float = 200.0) -> list[str]:
        """Return a list of problems ('ERROR: ...' or 'WARN: ...')."""
        p: list[str] = []
        if not 5 <= self.current_a <= 200:
            p.append(f"ERROR: current {self.current_a} A outside 5-200 A design range of the torch/supervisor")
        if not 0.5 <= self.arc_length_mm <= 3.0:
            p.append("ERROR: arc length must be 0.5-3.0 mm for lift-arc GTAW on thin sheet")
        if self.arc_length_mm > 1.5 * 1.6 + 0.1:
            p.append("WARN: arc length > 1.5x electrode diameter widens the arc and lowers penetration")
        if not 0.5 <= self.travel_speed_mm_s <= 15:
            p.append("ERROR: travel speed outside 0.5-15 mm/s")
        if self.travel_speed_mm_s > 0.2 * robot_max_tcp_speed_mm_s:
            p.append("WARN: travel speed above 20 % of robot TCP limit; path accuracy degrades")
        if not 0 <= self.push_angle_deg <= 20:
            p.append("WARN: push angle outside 0-20 deg is unusual for autogenous TIG")
        if self.gas_flow_l_min < 5 or self.gas_flow_l_min > 15:
            p.append("WARN: argon flow outside 5-15 l/min for a #6 gas-lens cup")
        if self.postflow_s < 0.5 * self.current_a / 10:
            p.append("WARN: post-flow shorter than ~1 s per 20 A; tungsten may oxidise")
        if self.postflow_hold_s > self.postflow_s:
            p.append("ERROR: postflow_hold_s cannot exceed the welder's postflow_s")
        if self.search_speed_mm_s > 5:
            p.append("ERROR: touch search faster than 5 mm/s overshoots (stepper stop latency)")
        if self.arc_on_threshold_a >= 0.5 * self.current_a:
            p.append("ERROR: arc-on threshold must be well below the weld current")
        hi = self.heat_input_j_per_mm
        lo_t, hi_t = 30.0 * self.thickness_mm, 200.0 * self.thickness_mm
        if not lo_t <= hi <= hi_t:
            p.append(f"WARN: heat input {hi:.0f} J/mm outside the {lo_t:.0f}-{hi_t:.0f} J/mm band typical for {self.thickness_mm} mm")
        return p
