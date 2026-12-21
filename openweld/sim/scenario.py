"""Standard simulated cell: PAROL6 + side-mount torch + butt-joint fixture.

The *true* fixture pose differs from the *nominal* one by a configurable
error (offset + tilt), the way a real fixture never sits exactly where the
CAD says.  Touch sensing has to absorb that error; the scenario reports how
well it did.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..io.sim import SimClock, SimRobot, SimWeldIO, Surface, World
from ..models import parol6
from ..process.path import Seam, choose_spin
from ..process.wps import WeldProcedure
from ..sequencer import Job, Mode, WeldSequencer
from ..spatial import make_T, rot_x, rot_y, rot_z
from ..tool import TorchTool

LAYOUT_PATH = Path(__file__).resolve().parents[2] / "cad" / "cell_layout.json"
DEFAULT_LAYOUT = {"seam_centre_m": [0.30, 0.0, 0.06], "seam_yaw_deg": 90.0, "seam_length_m": 0.100, "torch_spin_deg": None}
COUPON_W = 0.050  # each coupon is (seam_length x 50 mm x 1 mm)
EDGE_INSET = 0.003  # arc starts/stops 3 mm inside the coupon ends


def load_layout(path: Path = LAYOUT_PATH) -> dict:
    if path.exists():
        d = json.loads(path.read_text())
        return {k: d.get(k, DEFAULT_LAYOUT.get(k)) for k in ("seam_centre_m", "seam_yaw_deg", "seam_length_m", "torch_spin_deg")}
    return dict(DEFAULT_LAYOUT)


def seam_for(coupon_length_m: float) -> Seam:
    """The butt seam along work X, inset EDGE_INSET from both coupon ends."""
    h = coupon_length_m / 2 - EDGE_INSET
    return Seam("butt_100", [-h, 0, 0], [h, 0, 0], [0, 0, 1])


def datum_patches(T_base_work_true: np.ndarray, faces=None, touch_pts=None) -> list[Surface]:
    """Small conductive patches on the datum faces around every touch point
    (10 x 10 mm on top faces, 10 x 3 mm on the 3 mm step faces)."""
    from ..calibration.error_budget import default_datum_faces, default_touch_points
    from ..calibration.procedure import datum_from_params
    from ..spatial import frame_from_z_x

    if faces is None or touch_pts is None:
        fp = datum_from_params()
        faces, touch_pts = fp if fp else (default_datum_faces(), default_touch_points())
    out = []
    for key in ("top", "side", "end"):
        f = faces[key]
        for i, p in enumerate(touch_pts[key]):
            # project the touch point onto the face plane
            p_on = p - np.dot(p - f.point_w, f.normal_w) * f.normal_w
            x_hint = np.array([1.0, 0, 0]) if abs(f.normal_w[0]) < 0.9 else np.array([0, 1.0, 0])
            T_wf = frame_from_z_x(f.normal_w, x_hint, p_on)
            size = (0.010, 0.010) if key == "top" else (0.010, 0.003)
            if key != "top":  # the vertical extent of a step face is along world Z
                T_wf = frame_from_z_x(f.normal_w, np.array([0, 0, 1.0]), p_on)
                size = (0.003, 0.010)
            out.append(Surface(f"datum_{key}_{i}", T_base_work_true @ T_wf, size))
    return out


def work_frame_nominal(layout: dict) -> np.ndarray:
    return make_T(rot_z(np.radians(layout["seam_yaw_deg"])), layout["seam_centre_m"])


@dataclass
class FixtureError:
    """How far the real fixture is from nominal (what calibration must find)."""

    dz_mm: float = 0.0
    tilt_x_deg: float = 0.0  # about the seam direction
    tilt_y_deg: float = 0.0  # along the seam -> height changes along the weld
    dx_mm: float = 0.0
    dy_mm: float = 0.0

    def T(self) -> np.ndarray:
        return make_T(rot_x(np.radians(self.tilt_x_deg)) @ rot_y(np.radians(self.tilt_y_deg)), [self.dx_mm / 1000, self.dy_mm / 1000, self.dz_mm / 1000])


@dataclass
class Scenario:
    clock: SimClock
    robot: SimRobot
    io: SimWeldIO
    world: World
    job: Job
    T_base_work_true: np.ndarray
    tool: TorchTool
    notes: dict = field(default_factory=dict)

    def sequencer(self, mode: Mode) -> WeldSequencer:
        return WeldSequencer(self.robot, self.io, self.clock, mode, operator_ack=(mode != Mode.DRY_RUN))


def build(
    mode: Mode = Mode.DRY_RUN,
    fixture_error: FixtureError | None = None,
    wps: WeldProcedure | None = None,
    layout: dict | None = None,
    tool: TorchTool | None = None,
    spin_deg: float | None = None,
) -> Scenario:
    layout = layout or load_layout()
    tool = tool or TorchTool()
    wps = wps or WeldProcedure()
    fixture_error = fixture_error or FixtureError()
    L = layout["seam_length_m"]

    chain = parol6.load(tool.T_flange_tcp)
    clock = SimClock()
    T_bw_nom = work_frame_nominal(layout)
    T_bw_true = T_bw_nom @ fixture_error.T()

    # two 1 mm coupons 100 x 50 mm, butted along the work X axis; their top
    # faces form one plane through the work origin
    # (the two faces overlap by 0.1 mm at the joint line: a zero-gap butt)
    world = World(
        [
            Surface("coupon_A", T_bw_true @ make_T(None, [0, COUPON_W / 2 - 0.00005, 0]), (L, COUPON_W)),
            Surface("coupon_B", T_bw_true @ make_T(None, [0, -COUPON_W / 2 + 0.00005, 0]), (L, COUPON_W)),
        ]
    )
    seam = seam_for(L)
    world.surfaces += datum_patches(T_bw_true)

    from ..process.path import evaluate_spin

    if spin_deg is None:
        spin_deg = layout.get("torch_spin_deg")
    if spin_deg is None or (isinstance(spin_deg, float) and np.isnan(spin_deg)):
        c = choose_spin(chain, T_bw_nom, seam, wps, parol6.Q_STANDBY)
    else:
        c = evaluate_spin(chain, T_bw_nom, seam, wps, float(spin_deg), parol6.Q_STANDBY)
    if not c.feasible:
        raise RuntimeError(f"seam not executable at this layout: {c.reason}")
    spin_deg = c.spin_deg

    robot = SimRobot(chain, clock, parol6.Q_STANDBY)

    def tip_height() -> float:
        # the whole electrode cone counts, so step faces are touched by the
        # tungsten flank first, as on the real cell
        return world.contact_height(robot.tcp_pose())

    io = SimWeldIO(clock, tip_height, key_live=(mode != Mode.DRY_RUN), weld_current_a=wps.current_a, preflow_s=wps.preflow_s)
    job = Job(
        name="OW-JOB-001 butt joint 100 mm",
        wps=wps,
        seams=[seam],
        T_base_work=T_bw_nom,  # the program only knows the nominal fixture
        T_flange_tcp=tool.T_flange_tcp,
        spin_deg=float(spin_deg),
        T_park=chain.fk(parol6.Q_STANDBY),
        q_park=parol6.Q_STANDBY.copy(),
        q_first=[c.q_first],
    )
    return Scenario(clock, robot, io, world, job, T_bw_true, tool, {"spin_deg": spin_deg})
