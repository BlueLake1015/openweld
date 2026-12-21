"""Calibration, thermal model, PAROL6 adapter conversions, G-code, jobs, CLI."""
import numpy as np
import pytest

from openweld import spatial as S
from openweld.calibration.frames import calibrate_321
from openweld.calibration.tcp import pivot_calibration, touch_latency
from openweld.models import parol6

RNG = np.random.default_rng(7)


# --------------------------------------------------------------- pivot
def _pivot_poses(t, b, n=6, noise=0.0):
    poses = []
    for i in range(n):
        R = S.axis_angle_to_matrix(RNG.normal(size=3), np.radians(25)) if i else np.eye(3)
        p = b - R @ t + RNG.normal(scale=noise, size=3)
        poses.append(S.make_T(R, p))
    return poses


def test_pivot_exact():
    t, b = np.array([-0.128, 0.0, 0.047]), np.array([0.3, 0.1, 0.12])
    r = pivot_calibration(_pivot_poses(t, b))
    assert np.allclose(r.tip_in_flange, t, atol=1e-9) and np.allclose(r.pivot_in_base, b, atol=1e-9)
    assert r.rms < 1e-9


def test_pivot_with_noise_meets_acceptance():
    t, b = np.array([-0.128, 0.0, 0.047]), np.array([0.3, 0.1, 0.12])
    r = pivot_calibration(_pivot_poses(t, b, n=8, noise=20e-6))
    assert np.linalg.norm(r.tip_in_flange - t) < 0.2e-3
    assert r.ok


def test_pivot_needs_four_poses():
    with pytest.raises(ValueError):
        pivot_calibration(_pivot_poses(np.zeros(3), np.zeros(3), n=3))


def test_touch_latency_formula():
    # h = -v * latency  ->  latency recovered from two speeds
    lat = 0.025
    assert touch_latency(-0.001 * lat, 0.001, -0.004 * lat, 0.004) == pytest.approx(lat)


# ---------------------------------------------------------------- 3-2-1
def test_321_recovers_frame_exactly():
    from openweld.calibration.error_budget import default_datum_faces, default_touch_points

    faces, pts = default_datum_faces(), default_touch_points()
    T = S.make_T(S.rpy_to_matrix(0.004, -0.003, np.pi / 2 + 0.01), [0.36, 0.002, 0.121])
    meas = {k: [(T @ np.append(p, 1))[:3] for p in pts[k]] for k in pts}
    r = calibrate_321(meas["top"], meas["side"], meas["end"], faces, x_hint=T[:3, 0])
    assert np.allclose(r.T_base_work, T, atol=1e-9)


def test_calibration_procedure_in_simulation():
    from openweld.calibration.error_budget import default_datum_faces, default_touch_points
    from openweld.calibration.procedure import calibrate_work_frame
    from openweld.process.path import torch_rotation
    from openweld.sequencer import Mode
    from openweld.sim import scenario as SC

    sc = SC.build(Mode.DRY_RUN, SC.FixtureError(dz_mm=0.7, dx_mm=0.6, dy_mm=-0.8, tilt_x_deg=0.2, tilt_y_deg=-0.3))
    seq = sc.sequencer(Mode.DRY_RUN)
    seq._t0 = 0.0
    assert seq.io.arm()
    seq.robot.set_tool(sc.job.T_flange_tcp)
    R = sc.job.T_base_work[:3, :3] @ torch_rotation(np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 10.0, 0, sc.job.spin_deg)
    from openweld.calibration.procedure import datum_from_params

    faces, pts = datum_from_params() or (default_datum_faces(), default_touch_points())
    rep = calibrate_work_frame(seq, sc.job.T_base_work, R, faces, pts, latency_s=0.0287, q_hint=sc.job.q_first[0])
    E = S.inv_T(sc.T_base_work_true) @ rep.result.T_base_work
    for x in (-0.047, 0.047):  # error at the seam ends, across the joint and in height
        e = (E @ np.array([x, 0, 0, 1]))[:3] - [x, 0, 0]
        assert abs(e[1]) < 0.05e-3 and abs(e[2]) < 0.05e-3
    assert S.rotation_angle(E[:3, :3]) < np.radians(0.05)


def test_electrode_flank_offset_geometry():
    from openweld.calibration.frames import electrode_flank_offset
    from openweld.process.path import torch_rotation

    assert electrode_flank_offset(np.array([0, 0, -1.0]), np.array([0, 1.0, 0]), 0.0015) == pytest.approx(0.0015 * np.tan(np.radians(15)), rel=1e-3)
    R = torch_rotation(np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 10, 0, 90)
    side = electrode_flank_offset(R[:, 2], np.array([0, 1.0, 0]), 0.0015)
    end_away = electrode_flank_offset(R[:, 2], np.array([1.0, 0, 0]), 0.0015)
    # tilting the electrode 10 deg towards +X pushes its flank further out on a +X-facing face
    assert end_away > side > 0.0004


def test_error_budget_zero_error_trial_is_exact():
    from openweld.calibration import error_budget as EB
    from openweld.process.path import evaluate_spin
    from openweld.process.wps import WeldProcedure
    from openweld.sim.scenario import load_layout, seam_for, work_frame_nominal
    from openweld.tool import TorchTool

    lay, tool, wps = load_layout(), TorchTool(), WeldProcedure()
    Tbw = work_frame_nominal(lay)
    ch = parol6.load(tool.T_flange_tcp)
    q_work = evaluate_spin(ch, Tbw, seam_for(0.1), wps, lay["torch_spin_deg"], parol6.Q_STANDBY).q_path[0]
    zero = EB.ErrorModel(0, 0, np.zeros(6), np.zeros(6), 0, 0, 0, 0, 0)
    r = EB.run_trial(
        parol6.load(), T_flange_tcp_nom=tool.T_flange_tcp, T_base_work_nom=Tbw, seam=seam_for(0.1), spin_deg=lay["torch_spin_deg"],
        push_deg=wps.push_angle_deg, arc_len_m=wps.arc_length_mm / 1000, pivot_b=(Tbw @ np.array([-0.12, 0.01, 0, 1]))[:3],
        q_work=q_work, rng=np.random.default_rng(0), em=zero,
    )
    assert r.lateral_max_mm < 0.001 and r.arc_len_err_max_mm < 0.001


# -------------------------------------------------------------- thermal
def test_thermal_numbers():
    from openweld.sim import thermal as TH

    assert TH.plume_excess_temperature(100, 0.15) == pytest.approx(126.8, abs=0.5)
    assert TH.plume_excess_temperature(150, 0.126, 0.100) < 0.01  # side-mount wrist
    w1 = TH.fusion_width_thin_plate(250, 0.003, 0.001, TH.AISI304)
    w2 = TH.fusion_width_thin_plate(300, 0.003, 0.001, TH.AISI304)
    w3 = TH.fusion_width_thin_plate(300, 0.004, 0.001, TH.AISI304)
    assert w1 < w2 and w3 < w2  # more power -> wider, faster -> narrower


# ------------------------------------------------------- PAROL6 adapter
def test_api_pose_roundtrip():
    from openweld.io.parol6_backend import api_to_pose, pose_to_api

    for _ in range(50):
        T = S.make_T(S.axis_angle_to_matrix(RNG.normal(size=3), RNG.uniform(0, 3)), RNG.normal(size=3) * 0.3)
        assert np.allclose(api_to_pose(pose_to_api(T)), T, atol=1e-9)


def test_api_tool_frame_conversion_matches_docs():
    from openweld.io.parol6_backend import model_tool_to_api_tool

    # docs: a tip 120 mm out of the flange is set_tcp_offset(0, 0, -120) in
    # the API, whose bare-flange point is 13.5 mm behind the model's flange
    T = model_tool_to_api_tool(S.make_T(None, [0, 0, 0.120]))
    assert T[:3, 3] * 1000 == pytest.approx([0, 0, -133.5])


class FakeClient:
    """Records calls with the PAROL6-python-API signatures used by the adapter."""

    def __init__(self):
        self.calls = []
        self._pose = [300.0, 0.0, 150.0, 0.0, 0.0, 0.0]

    def select_tool(self, name, variant_key=""):
        self.calls.append(("select_tool", name))
        return 1

    def set_tcp_transform(self, x=0, y=0, z=0, roll=0, pitch=0, yaw=0):
        self.calls.append(("set_tcp_transform", (x, y, z, roll, pitch, yaw)))
        return 2

    def wait_command(self, index, timeout=10.0):
        self.calls.append(("wait_command", index))
        return True

    def pose(self, frame="WRF"):
        return list(self._pose)

    def move_l(self, pose, *, frame="WRF", duration=0.0, speed=0.5, accel=0.5, r=0.0, rel=False, wait=True, timeout=10.0):
        self.calls.append(("move_l", pose, duration, wait))
        return 3

    def move_p(self, waypoints, *, frame="WRF", duration=0.0, speed=0.5, accel=0.5, wait=True, timeout=10.0):
        self.calls.append(("move_p", waypoints, duration, wait))
        return 4

    def move_j(self, angles=None, *, pose=None, duration=0.0, speed=0.5, accel=0.5, r=0.0, rel=False, wait=True, timeout=10.0):
        self.calls.append(("move_j", pose, wait))
        return 5

    def stop(self):
        self.calls.append(("stop",))
        return 6

    def is_estop_pressed(self):
        return False


def test_parol6_adapter_call_sequence():
    from openweld.io.parol6_backend import Parol6Backend
    from openweld.tool import TorchTool

    c = FakeClient()
    b = Parol6Backend(client=c)
    b.set_tool(TorchTool().T_flange_tcp)
    assert c.calls[0] == ("select_tool", "NONE") and c.calls[1][0] == "set_tcp_transform"
    T = b.tcp_pose()
    T2 = T.copy()
    T2[1, 3] += 0.094
    m = b.move_linear(T2, 0.003)  # weld speed -> constant-speed process move
    assert c.calls[-1][0] == "move_p" and c.calls[-1][2] == pytest.approx(0.094 / 0.003) and c.calls[-1][3] is False
    assert m.done()
    b.move_linear(T, 0.03)
    assert c.calls[-1][0] == "move_l"
    assert b.estop_ok()


# ---------------------------------------------------------------- gcode
def test_gcode_dry_and_live_structure():
    from openweld.io.gcode import export_rrf
    from openweld.process.path import Seam
    from openweld.process.wps import WeldProcedure

    seam = Seam("s", [-0.047, 0, 0], [0.047, 0, 0], [0, 0, 1])
    T = S.make_T(None, [0.2, 0.3, 0.01])
    dry = export_rrf(seam, WeldProcedure(), T, dry_run=True)
    assert "M42 P1 S1" not in dry and dry.count("G38.2") == 2
    live = export_rrf(seam, WeldProcedure(), T, dry_run=False).splitlines()
    i_touch = max(i for i, l in enumerate(live) if l.startswith("G38.2"))
    i_on = next(i for i, l in enumerate(live) if l.startswith("M42 P1 S1"))
    i_lift = next(i for i, l in enumerate(live) if "lift to arc length" in l)
    i_off = max(i for i, l in enumerate(live) if l.startswith("M42 P1 S0"))
    assert i_touch < i_on < i_lift < i_off
    with pytest.raises(ValueError):
        export_rrf(seam, WeldProcedure(), S.make_T(S.rot_x(0.5), [0, 0, 0]))


# ----------------------------------------------------------- job + CLI
def test_job_file_and_cli(tmp_path):
    from pathlib import Path

    from openweld.cli import main
    from openweld.job import load_job

    job = Path(__file__).resolve().parents[1] / "programs" / "butt_joint_100mm.yaml"
    spec = load_job(job)
    assert spec.seams[0].length == pytest.approx(0.094)
    assert main(["simulate", str(job), "--dz", "0.5", "--log", str(tmp_path / "log.json")]) == 0
    assert (tmp_path / "log.json").exists()
    assert main(["simulate", str(job), "--mode", "SIM_ARC", "--fault", "arc_lost@30"]) == 2
    assert main(["gcode", str(job), "--out", str(tmp_path / "a.g")]) == 0


def test_api_frame_calibration_maps_back_to_model_frame():
    """A pivot result in the API flange frame, stored as cmd_calibrate does,
    must give the planner the same tool as the nominal model-frame tool."""
    from openweld.io.parol6_backend import T_MODELFLANGE_APIFLANGE, model_tool_to_api_tool
    from openweld.job import CellCalibration
    from openweld.tool import R_FLANGE_TOOL, TorchTool

    nominal = TorchTool().T_flange_tcp
    tip_api = model_tool_to_api_tool(nominal)[:3, 3]  # what the pivot would measure
    stored = S.make_T(T_MODELFLANGE_APIFLANGE[:3, :3].T @ R_FLANGE_TOOL, tip_api)
    cal = CellCalibration(stored, np.eye(4), tcp_frame="api", source="test")
    assert np.allclose(cal.tool_in_model_flange(), nominal, atol=1e-12)
