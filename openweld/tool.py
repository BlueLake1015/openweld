"""The welding torch as a robot tool (TCP, mass, cable load).

Geometry of the OpenWeld side-mount torch holder (cad/torch_holder):

    flange frame F (PAROL6 model): origin on the J6 axis at the flange face,
    +Z_F out of the flange along J6, +X_F "up" in the standby pose.

    The straight machine torch is clamped with its axis PERPENDICULAR to J6,
    crossing the J6 axis at distance ``axis_offset`` from the flange face, and
    pointing along -X_F.  The tungsten tip is ``tip_distance`` from the J6
    axis, measured along the torch axis.

    OpenWeld tool frame T: +Z_T along the electrode towards the work
    (= -X_F), +X_T = +Z_F (away from the wrist), +Y_T = +Y_F.

Why side-mount?  A torch on the J6 axis would put the wrist (PETG, motors
already at 72-73 degC after 2 h, PETG softens at ~80 degC) straight above
the arc in the hot plume.  Side-mounting moves the wrist ~95 mm sideways out
of the plume, and J6 then directly sets the torch travel angle.  The numbers
are worked out in docs/learn/02-mechanical-design.md.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .spatial import make_T

R_FLANGE_TOOL = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])


@dataclass
class TorchTool:
    axis_offset_m: float = 0.047  # flange face -> torch axis, along J6 (CAD: cad/params.json)
    tip_distance_m: float = 0.128  # J6 axis -> tungsten tip, along torch axis
    mass_kg: float = 0.382  # cad/params.json: everything on the J6 coupler, torch cable excluded
    com_flange_m: np.ndarray = field(default_factory=lambda: np.array([-0.02406, 0.0001, 0.03518]))
    cable_force_n: float = 3.0  # residual cable pull with the balancer fitted (design value)
    cable_attach_flange_m: np.ndarray = field(default_factory=lambda: np.array([0.040, 0.0, 0.047]))
    cup_radius_m: float = 0.0095  # #6 gas lens cup outer radius
    tcp_calibrated: np.ndarray | None = None  # 4x4 from pivot calibration, overrides nominal

    @property
    def T_flange_tcp_nominal(self) -> np.ndarray:
        p = np.array([-self.tip_distance_m, 0.0, self.axis_offset_m])
        return make_T(R_FLANGE_TOOL, p)

    @property
    def T_flange_tcp(self) -> np.ndarray:
        return self.tcp_calibrated if self.tcp_calibrated is not None else self.T_flange_tcp_nominal

    def with_calibrated_tip(self, tip_in_flange_m: np.ndarray) -> "TorchTool":
        """Return a copy whose TCP position comes from a pivot calibration.

        The orientation stays nominal: a pivot calibration measures the tip
        position only; the torch axis direction comes from the holder
        geometry (checked by the 'axis check' in calibration)."""
        T = self.T_flange_tcp_nominal.copy()
        T[:3, 3] = np.asarray(tip_in_flange_m, dtype=float)
        t = TorchTool(**{k: getattr(self, k) for k in self.__dataclass_fields__ if k != "tcp_calibrated"})
        t.tcp_calibrated = T
        return t

    @classmethod
    def from_cad_params(cls, params: dict) -> "TorchTool":
        """Build from cad/params.json (written by the CAD generator)."""
        th = params["torch_holder"]
        kw = dict(
            axis_offset_m=th["axis_offset_mm"] / 1000.0,
            tip_distance_m=th["tip_distance_mm"] / 1000.0,
            mass_kg=th["mass_kg"],
            com_flange_m=np.array(th["com_flange_mm"]) / 1000.0,
        )
        if "cable_attach_flange_mm" in th:
            kw["cable_attach_flange_m"] = np.array(th["cable_attach_flange_mm"]) / 1000.0
        return cls(**kw)

    @classmethod
    def from_cad(cls) -> "TorchTool":
        """From cad/params.json if present, else the (CAD-synced) defaults."""
        import json
        from pathlib import Path

        p = Path(__file__).resolve().parents[1] / "cad" / "params.json"
        return cls.from_cad_params(json.loads(p.read_text())) if p.exists() else cls()
