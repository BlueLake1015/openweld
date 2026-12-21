"""Weld procedure, path planning and the weld sequencer (simulated cell).

These are the simulated acceptance tests of the repeatable task; the
physical counterparts are in docs/build/04-validation.md."""
import numpy as np
import pytest

from openweld.io.sim import FaultInjection
from openweld.models import parol6
from openweld.process.path import Seam, choose_spin, corrected_weld_line, seam_poses, torch_rotation
from openweld.process.wps import WeldProcedure
from openweld.sequencer import Mode
from openweld.sim import scenario as S


# ------------------------------------------------------------------ WPS
def test_heat_input_worked_example():
    w = WeldProcedure()  # 45 A, 1.5 mm arc, 3 mm/s
    assert w.arc_voltage_v == pytest.approx(10.85)
    assert w.heat_input_j_per_mm == pytest.approx(0.6 * 10.85 * 45 / 3.0)  # 97.65 J/mm
    assert not [p for p in w.check() if p.startswith("ERROR")]


def test_wps_check_flags_errors():
    bad = WeldProcedure(arc_length_mm=4.0, search_speed_mm_s=8.0, arc_on_threshold_a=30.0)
    errs = [p for p in bad.check() if p.startswith("ERROR")]
    assert len(errs) == 3


# ------------------------------------------------------------------ path
def test_torch_rotation_push_angle():
    t, n = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
    for push in (0, 10, 20):
        R = torch_rotation(t, n, push, 0, 37)
        z = R[:, 2]
        assert np.dot(z, -n) == pytest.approx(np.cos(np.radians(push)))
        assert np.dot(z, t) == pytest.approx(np.sin(np.radians(push)))  # leans forward = push
        assert np.linalg.det(R) == pytest.approx(1.0)


def test_seam_poses_tip_heights():
    seam = Seam("s", [-0.047, 0, 0], [0.047, 0, 0], [0, 0, 1])
    w = WeldProcedure()
    P = seam_poses(seam, w, 90.0)
    assert P.arc_start[2, 3] == pytest.approx(w.arc_length_mm / 1000)
    assert P.search_start[2, 3] == pytest.approx(w.search_clearance_mm / 1000)
    a, b = corrected_weld_line(seam, w, P.R, 0.0008, -0.0003)
    assert a[2, 3] == pytest.approx(0.0008 + 0.0015)
    assert b[2, 3] == pytest.approx(-0.0003 + 0.0015)


def test_layout_is_reachable_with_margin():
    lay = S.load_layout()
    tool = S.TorchTool()
    ch = parol6.load(tool.T_flange_tcp)
    c = choose_spin(ch, S.work_frame_nominal(lay), S.seam_for(lay["seam_length_m"]), WeldProcedure(), parol6.Q_STANDBY)
    assert c.feasible
    assert np.degrees(c.min_joint_margin_rad) > 30
    assert c.wrist_plume_offset_m > 0.06
    assert c.max_static_util < 0.85


# ------------------------------------------------------------ sequencer
def _run(mode, fe=None, faults=()):
    sc = S.build(mode, fe or S.FixtureError())
    for kind, t in faults:
        sc.io.injections.append(FaultInjection(t, kind))
    res = sc.sequencer(mode).run(sc.job)
    return sc, res


def _invariants(sc, mode):
    trig = np.array([s[3] for s in sc.io.samples])
    sense = np.array([s[4] for s in sc.io.samples])
    assert not np.any(trig & sense), "trigger and sense relay on together"
    if mode == Mode.DRY_RUN:
        assert not np.any(trig), "trigger on during a dry run"
    assert not sc.io.trig, "trigger left on at the end"


def test_dry_run_nominal():
    sc, res = _run(Mode.DRY_RUN)
    assert res.success, res.fault
    s = res.seams[0]
    assert s.travel_length_mm == pytest.approx(94.0, abs=0.05)
    assert s.mean_speed_mm_s == pytest.approx(3.0, abs=0.01)
    # touch overshoot = speed x (stop latency + poll period) ~ 2 mm/s x 25 ms
    assert -0.08 < s.h_start_mm < -0.03
    _invariants(sc, Mode.DRY_RUN)


def test_dry_run_touch_sensing_absorbs_fixture_error():
    fe = S.FixtureError(dz_mm=0.8, tilt_y_deg=0.5)
    sc, res = _run(Mode.DRY_RUN, fe)
    assert res.success
    s = res.seams[0]
    # truth: dz + x*sin(-tilt) at x = -47 / +47 mm
    exp0 = 0.8 + 47 * np.sin(np.radians(0.5))
    exp1 = 0.8 - 47 * np.sin(np.radians(0.5))
    assert s.h_start_mm == pytest.approx(exp0 - 0.05, abs=0.03)
    assert s.h_end_mm == pytest.approx(exp1 - 0.05, abs=0.03)
    _invariants(sc, Mode.DRY_RUN)


def test_sim_arc_full_weld():
    sc, res = _run(Mode.SIM_ARC, S.FixtureError(dz_mm=-0.6, tilt_y_deg=-0.4))
    assert res.success, res.fault
    assert res.seams[0].mean_current_a == pytest.approx(45.0, abs=0.5)
    assert any("ARC ignited" in e for _, e in sc.io.log)
    _invariants(sc, Mode.SIM_ARC)


@pytest.mark.parametrize(
    "mode,kind,t,code",
    [
        (Mode.SIM_ARC, "arc_lost", 30.0, "ARC_LOST"),
        (Mode.SIM_ARC, "no_arc", 1.0, "NO_ARC"),
        (Mode.SIM_ARC, "estop", 30.0, "ESTOP"),
        (Mode.SIM_ARC, "door", 30.0, "DOOR"),
        (Mode.SIM_ARC, "key_dry", 30.0, "KEY"),
        (Mode.DRY_RUN, "estop", 12.0, "ESTOP"),
        (Mode.DRY_RUN, "door", 25.0, "DOOR"),
    ],
)
def test_fault_injection_reaches_safe_state(mode, kind, t, code):
    sc, res = _run(mode, faults=[(kind, t)])
    assert not res.success
    assert res.fault == code
    assert not sc.io.trig and not sc.io.sense
    assert sc.robot.motion is None or sc.robot.motion.done()  # robot stopped
    _invariants(sc, mode)


def test_dry_run_detects_drag():
    # a 2 mm high spot in the middle of the seam (distortion, a tack weld)
    # that the end touches cannot see: the dry-run drag check must catch it
    from openweld.io.sim import Surface
    from openweld.spatial import make_T

    sc = S.build(Mode.DRY_RUN)
    sc.world.surfaces.append(Surface("bump", sc.T_base_work_true @ make_T(None, [0.0, 0.0, 0.002]), (0.010, 0.020)))
    res = sc.sequencer(Mode.DRY_RUN).run(sc.job)
    assert res.fault == "DRAG"
    assert sc.robot.motion is None or sc.robot.motion.done()


def test_preflight_refusals():
    sc = S.build(Mode.DRY_RUN)
    sc.io.key_live = True  # key in LIVE but a dry run requested
    res = sc.sequencer(Mode.DRY_RUN).run(sc.job)
    assert res.fault == "PREFLIGHT"
    sc = S.build(Mode.LIVE)
    from openweld.sequencer import WeldSequencer

    res = WeldSequencer(sc.robot, sc.io, sc.clock, Mode.LIVE, operator_ack=False).run(sc.job)
    assert res.fault == "PREFLIGHT"
    assert any("operator_ack" in e.get("problem", "") for e in res.events)


def test_repeatability_of_ten_simulated_dry_runs():
    """The repeatable task: 10 cycles, same fixture -> identical results."""
    hs, ts = [], []
    for _ in range(10):
        _, res = _run(Mode.DRY_RUN, S.FixtureError(dz_mm=0.3))
        assert res.success
        hs.append(res.seams[0].h_start_mm)
        ts.append(res.cycle_time_s)
    assert np.ptp(hs) < 1e-6 and np.ptp(ts) < 1e-6  # deterministic simulator


def test_safe_stop_survives_supervisor_link_loss():
    """If the supervisor link dies mid-weld, the sequencer must still stop the
    robot (the firmware's heartbeat watchdog then opens K1 on its own)."""
    sc = S.build(Mode.SIM_ARC)
    io = sc.io
    real_status = io.status
    state = {"dead": False}

    def status():
        if sc.clock.now() > 30.0:
            state["dead"] = True
            raise OSError("USB link lost")
        return real_status()

    def dead_call(*a, **k):
        if state["dead"]:
            raise OSError("USB link lost")
        return True

    io.status = status
    real_trig = io.set_trigger
    io.set_trigger = lambda on: dead_call() if state["dead"] else real_trig(on)
    res = sc.sequencer(Mode.SIM_ARC).run(sc.job)
    assert res.fault == "BACKEND"
    assert any(e["event"] == "safe-stop step failed" for e in res.events)
    assert sc.robot.motion is None or sc.robot.motion.done()
    # the (simulated) firmware heartbeat watchdog has opened the trigger
    sc.clock.sleep(0.5)
    assert not sc.io.trig and sc.io.fault == "HB_TIMEOUT"


def test_dry_run_faults_if_key_turned_live():
    sc, res = _run(Mode.DRY_RUN, faults=[("key_live", 25.0)])
    assert res.fault == "KEY"
    assert not sc.io.trig


def test_wps_thresholds_reach_the_supervisor():
    from openweld.process.wps import WeldProcedure

    sc = S.build(Mode.SIM_ARC, wps=WeldProcedure(arc_on_threshold_a=12.0, arc_start_timeout_s=2.5, arc_lost_timeout_s=0.15))
    res = sc.sequencer(Mode.SIM_ARC).run(sc.job)
    assert res.success
    assert (sc.io.arc_on_a, sc.io.arc_start_timeout_s, sc.io.arc_lost_s) == (12.0, 2.5, 0.15)
