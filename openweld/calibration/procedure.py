"""Calibration procedures that run on a RobotBackend + WeldIO.

* :func:`measure_touch_latency` - same surface, two speeds -> stop latency.
* :func:`calibrate_work_frame` - automatic 3-2-1 touch program on the datum
  blocks, in the WELD torch orientation (so the arm's kinematic errors are
  common to calibration and weld -- see error_budget.py for the evidence).
* :func:`guided_pivot` - operator jogs the tungsten into the pivot dimple in
  N orientations and presses Enter; the flange poses are recorded.

The procedures reuse the sequencer's supervised motion loop, so every
interlock (E-stop, door, supervisor faults, heartbeat) is live while the
robot moves.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from ..sequencer import WeldFault, WeldSequencer
from ..spatial import make_T
from .frames import DatumFace, FrameResult, calibrate_321, electrode_flank_offset
from .tcp import PivotResult, pivot_calibration

PARAMS_PATH = Path(__file__).resolve().parents[2] / "cad" / "params.json"


def datum_from_params(path: Path = PARAMS_PATH) -> tuple[dict[str, DatumFace], dict[str, list[np.ndarray]]] | None:
    """Datum faces and touch points from the CAD generator's params.json.

    Expected (mm, work frame): fixture.datum.faces.{top,side,end}.{point,normal}
    and fixture.datum.touch_points.{top,side,end} = [[x,y,z], ...]."""
    if not path.exists():
        return None
    d = json.loads(path.read_text())
    try:
        dat = d["fixture"]["datum"]
        scale = 0.001 if dat.get("units", "mm") == "mm" else 1.0
        faces = {
            k: DatumFace(k, np.array(dat["faces"][k]["point"], float) * scale, np.array(dat["faces"][k]["normal"], float))
            for k in ("top", "side", "end")
        }
        pts = {k: [np.array(p, float) * scale for p in dat["touch_points"][k]] for k in ("top", "side", "end")}
        return faces, pts
    except (KeyError, TypeError):
        return None


def _guarded(seq: WeldSequencer, T_start: np.ndarray, direction: np.ndarray, travel: float, speed: float) -> np.ndarray:
    io, robot = seq.io, seq.robot
    if not io.set_sense(True):
        raise WeldFault("SENSE_REFUSED", "supervisor refused the sense relay")
    t_end = seq.clock.now() + 0.5  # K2 settling / circuit proof, see sequencer
    while io.status().touch:
        if seq.clock.now() > t_end:
            raise WeldFault("SENSE_PLAUSIBILITY", "touch reported before the search began")
        seq._tick()
    T_end = T_start.copy()
    T_end[:3, 3] = T_start[:3, 3] + direction / np.linalg.norm(direction) * travel
    hit = seq._run_motion(robot.move_linear(T_end, speed), until=lambda: seq._st.touch)
    if not hit:
        raise WeldFault("NO_CONTACT", f"no datum contact within {travel*1000:.0f} mm")
    p = robot.tcp_pose()[:3, 3].copy()
    seq._run_motion(robot.move_linear(T_start, 0.01))
    io.set_sense(False)
    return p


def measure_touch_latency(seq: WeldSequencer, T_above: np.ndarray, v_slow: float = 0.001, v_fast: float = 0.004, repeats: int = 8, seed: int = 0) -> float:
    """Touch one surface at two speeds; latency = (h_slow - h_fast)/(v_fast - v_slow).

    The supervision loop samples the touch input every POLL (10 ms), so a
    single touch stops anywhere within that window.  A random wait before each
    search decorrelates the poll phase and the mean over ``repeats`` touches
    converges on the true average latency."""
    d = T_above[:3, 2]
    hs = {v_slow: [], v_fast: []}
    rng = np.random.default_rng(seed)
    for _ in range(repeats):
        for v in (v_slow, v_fast):
            seq._wait(float(rng.uniform(0.0, seq.POLL)))
            p = _guarded(seq, T_above, d, 0.012, v)
            hs[v].append(float(np.dot(p - T_above[:3, 3], -d)))  # height above the surface, negative = overshoot
    h_slow, h_fast = np.mean(hs[v_slow]), np.mean(hs[v_fast])
    return float((h_slow - h_fast) / (v_fast - v_slow))


@dataclass
class WorkFrameReport:
    result: FrameResult
    contacts: dict[str, list[np.ndarray]]


def calibrate_work_frame(
    seq: WeldSequencer,
    T_base_work_nom: np.ndarray,
    R_weld_b: np.ndarray,
    faces: dict[str, DatumFace],
    touch_pts: dict[str, list[np.ndarray]],
    *,
    speed: float = 0.002,
    approach: float = 0.006,
    travel: float = 0.016,
    clearance: float = 0.020,
    latency_s: float = 0.0,
    q_hint: np.ndarray | None = None,
    grind_angle_deg: float = 30.0,
    flank_correction: bool = True,
) -> WorkFrameReport:
    """3-2-1 touch program. The robot must be in a safe pose near the fixture
    and the supervisor armed (the caller arms it)."""
    robot = seq.robot
    contacts: dict[str, list[np.ndarray]] = {}
    first = True
    z_w = T_base_work_nom[:3, 2]
    for key in ("top", "side", "end"):
        f = faces[key]
        n_b = T_base_work_nom[:3, :3] @ f.normal_w
        contacts[key] = []
        for p_w in touch_pts[key]:
            p_w = np.array(p_w, float)
            if key != "top":
                # step touches exactly their design depth below the LOCAL measured
                # top (fitted plane), so the electrode flank meets every step edge
                # at the same depth -- a tilted fixture would otherwise change the
                # flank offset from one end of the baseline to the other
                p_w[2] += top_plane(p_w[0], p_w[1]) - faces["top"].point_w[2]
            seq._enter(f"DATUM_{key.upper()}")
            start_b = (T_base_work_nom @ np.append(p_w + approach * f.normal_w, 1.0))[:3]
            above_b = start_b + z_w * (clearance + (0.003 if key != "top" else 0.0))
            T_above = make_T(R_weld_b, above_b)
            T_start = make_T(R_weld_b, start_b)
            if first:
                # IK seeded from the planned weld configuration (q_hint) so the
                # arm approaches on the same branch it will weld on
                chain = getattr(robot, "chain", None)
                q_go = None
                if q_hint is not None and chain is not None:
                    r = chain.ik(T_above, q_hint)
                    q_go = r.q if r.success else None
                if q_go is not None:
                    try:
                        seq._run_motion(robot.move_joints(q_go, 0.3))
                    except NotImplementedError:
                        seq._run_motion(robot.move_joint(T_above, 0.3))
                else:
                    seq._run_motion(robot.move_joint(T_above, 0.3))
                first = False
            else:
                seq._run_motion(robot.move_linear(T_above, 0.03))
            seq._run_motion(robot.move_linear(T_start, 0.02))
            p = _guarded(seq, T_start, -n_b, travel, speed)
            p = p + n_b * speed * latency_s  # undo the overshoot along the search direction
            contacts[key].append(p)
            seq._log("datum touch", face=key, p_mm=np.round(p * 1000, 3).tolist())
            seq._run_motion(robot.move_linear(T_above, 0.02))
        if key == "top":
            from ..spatial import inv_T

            tops_w = np.array([(inv_T(T_base_work_nom) @ np.append(c, 1.0))[:3] for c in contacts["top"]])
            A = np.column_stack([np.ones(len(tops_w)), tops_w[:, 0], tops_w[:, 1]])
            coef, *_ = np.linalg.lstsq(A, tops_w[:, 2], rcond=None)

            def top_plane(x, y, c=coef):
                return float(c[0] + c[1] * x + c[2] * y)
    offsets = {}
    if flank_correction:
        # the electrode flank meets the step's top edge before the point does
        for key in ("side", "end"):
            depth = float(faces["top"].point_w[2] - np.mean([p[2] for p in touch_pts[key]]))
            if depth > 0:
                offsets[key] = electrode_flank_offset(R_weld_b[:, 2], T_base_work_nom[:3, :3] @ faces[key].normal_w, depth, grind_angle_deg / 2)
    fr = calibrate_321(contacts["top"], contacts["side"], contacts["end"], faces, x_hint=T_base_work_nom[:3, 0], face_offsets=offsets)
    seq._log("3-2-1 fit", rms_mm=round(fr.rms * 1000, 4), flank_offsets_mm={k: round(v * 1000, 3) for k, v in offsets.items()})
    return WorkFrameReport(fr, contacts)


def guided_pivot(robot, prompt: Callable[[str], None], n: int = 6) -> PivotResult:
    """Operator-guided pivot calibration on hardware (see docs/build/03-commissioning.md).

    ``prompt`` shows an instruction and blocks until the operator confirms
    (e.g. ``input``).  Suggested orientations: vertical, then +-20 deg about
    two horizontal axes, then a 40 deg spin."""
    hints = [
        "torch vertical",
        "tilt ~20 deg towards the robot",
        "tilt ~20 deg away from the robot",
        "tilt ~20 deg to the left",
        "tilt ~20 deg to the right",
        "vertical again, spun ~40 deg about the electrode",
        "any other clearly different orientation",
        "any other clearly different orientation",
    ]
    poses = []
    for i in range(n):
        prompt(f"[{i+1}/{n}] Jog the tungsten tip into the dimple, {hints[min(i, len(hints)-1)]}; press Enter")
        poses.append(robot.flange_pose())
    return pivot_calibration(poses)
