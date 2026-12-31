"""The gantry welding sequence with live tracking, on the simulated cell.

The motion planner, the correction code and the supervisor firmware are the real
sources. The plate, scanner, arc and axis response are models.
"""

# SPDX-License-Identifier: Apache-2.0
import subprocess
from dataclasses import replace

import numpy as np
import pytest
import yaml

from openweld.cli import main
from openweld.job import load_job
from openweld.machine import DEFAULT, load_machine
from openweld.process.wps import Groove, WeldPass, WeldProcedure
from openweld.sim.cell import FAULT_KINDS, SimCell, plate_for
from openweld.sim.native import ROOT
from openweld.weld import Job, Mode, Seam

M = load_machine()
SEAM = Seam("s", (143, 290, 105), (243, 290, 105))
JOB = ROOT / "programs/v_groove_100mm.yaml"
ARC, DRY = Mode.SIM_ARC, Mode.DRY_RUN


def job(passes=1, **options):
    wps = WeldProcedure(interpass_wait_s=0.1)
    wps.passes = wps.passes[:passes]
    return Job("test", wps, [SEAM], **{"touch_check": False, **options})


def run(mode=ARC, fault=None, at=10, machine=M, seed=1, j=None, change=None, **plate):
    j = j or job()
    with SimCell(machine, j, mode, plate_for(j, SEAM, **plate), seed) as c:
        if fault:
            c.fail(fault, at)
        if change:
            change(c)
        r = c.run()
        # In every case: arc off, never both relays, gantry standing still.
        c.clock.sleep(0.5)
        assert not c.welder.trigger and not c.welder.sense and not c.welder.both_on
        assert not c.gantry.state().moving
        if mode == DRY:
            assert not c.welder.arc_log and not any("TRIG 1" in e for e in c.welder.events)
        return r, c, c.torch_error()


def test_two_passes_on_a_displaced_plate():
    j = job(2, touch_check=True)
    r, c, e = run(
        j=j, y=291.4, z=105.7, slope_y=0.012, slope_z=-0.004, wave_mm=0.3, tilt=0.02, shift=(0.6, -0.4), heat=(0.3, 0.2)
    )
    assert r.success, r.detail
    root, cap = r.seams[0].passes
    assert root.tracked and not cap.tracked and root.completed and cap.completed
    assert root.speed_mm_s == pytest.approx(5, rel=0.02) and cap.speed_mm_s == pytest.approx(6, rel=0.02)
    assert 0.5 < root.max_correction_mm[0] < 1.0 and 0.3 < root.max_correction_mm[1] < 0.6
    assert abs(r.seams[0].touch_error_mm) < 0.1
    assert e["root"]["side_max"] < 0.25 and e["root"]["height_max"] < 0.2
    assert e["cap"]["side_max"] < 0.4 and e["cap"]["height_max"] < 0.3


def test_live_tracking_beats_the_scan_alone():
    moved = dict(shift=(0.7, 0.4), heat=(0.3, 0.2))
    _, _, live = run(**moved)
    _, _, scan = run(j=job(live_tracking=False), **moved)
    assert live["root"]["side_rms"] < 0.15 < 0.6 < scan["root"]["side_rms"]
    assert live["root"]["height_rms"] < 0.1 < 0.3 < scan["root"]["height_rms"]


def test_dry_run_and_repeatability():
    a, _, _ = run(DRY, j=job(2, touch_check=True), y=290.5)
    b, _, _ = run(DRY, j=job(2, touch_check=True), y=290.5)
    assert a.success and a.to_json() == b.to_json()


CODES = {
    "estop": "ESTOP", "door": "DOOR", "key_dry": "KEY", "arc_lost": "ARC_LOST", "no_arc": "NO_ARC",
    "scanner_dead": "TRACKING", "seam_hidden": "TRACKING", "seam_jump": "TRACKING", "scanner_late": "TRACKING",
    "y_stall": "MOTION", "skew": "MOTION", "link_lost": "DEVICE", "trip": "TRIP", "motion_lost": "MOTION",
    "fume_lost": "FUME", "gas_lost": "GAS", "stubbed": "STUBBED", "arc_stuck": "ARC_STUCK", "wire_stuck": "WIRE_STUCK",
}  # fmt: skip


@pytest.mark.parametrize("kind", FAULT_KINDS)
def test_faults_turn_the_arc_off(kind):
    r, c, _ = run(fault=kind, wave_mm=0.4)
    assert not r.success and r.fault == CODES[kind], (r.fault, r.detail)
    t = next(e["t"] for e in r.events if e["event"] == "fault")
    log = c.welder.arc_log
    if kind == "no_arc":
        assert not log
    elif kind in ("arc_stuck", "wire_stuck"):  # only visible once the trigger is off
        off = next(e["t"] for e in r.events if e.get("phase") == "ARC_OFF")
        assert t > off and not c.welder.arc
        if kind == "arc_stuck":  # the supervisor has taken the welder's mains away
            assert not c.welder.mains
    else:
        # The supervisor's own watchdog covers a lost link. Everything else is immediate.
        assert log[-1][0] <= t + (0.35 if kind == "link_lost" else 0.02)
        assert log[-1][1] < SEAM.start[0] + 45
    lifted = any(e["event"] == "torch lifted" for e in r.events)
    assert lifted == (r.fault in ("TRACKING", "ARC_LOST", "NO_ARC"))


@pytest.mark.parametrize("kind", ["estop", "seam_hidden", "scanner_dead"])
def test_dry_run_faults(kind):
    r, _, _ = run(DRY, fault=kind)
    assert r.fault == CODES[kind]


def test_operator_questions_and_welder_settings():
    from openweld.io.base import Operator

    class Person(Operator):
        def __init__(self, no=""):
            self.no, self.asked, self.wait = no, [], 0

        def ask(self, question):
            self.asked.append(question)
            self.wait = 40

        def answer(self):
            self.wait -= 1
            return None if self.wait > 0 else not (self.no and self.no in self.asked[-1])

    def go(mode, person, machine=M):
        with SimCell(machine, job(2), mode) as c:
            c.sequence.operator = person
            return c.run(), c

    r, _ = go(ARC, you := Person())
    assert r.success and [q for q in you.asked if "4.8 m/min, 18.5 V" in q] and "24" in you.asked[-1]
    assert len(you.asked) == 5
    r, _ = go(DRY, you := Person())
    assert r.success and len(you.asked) == 2  # nothing about gas or welder settings
    r, c = go(ARC, Person(no="Gas"))
    assert r.fault == "OPERATOR" and not c.welder.arc_log
    r, c = go(ARC, Person(no="cap"))  # between the passes: safe stop, only the root is welded
    assert r.fault == "OPERATOR" and [p.completed for p in r.seams[0].passes] == [True]
    analog = replace(M, welder=replace(M.welder, settings="analog", feed_at_10v=20.0, voltage_at_10v=40.0))
    r, c = go(ARC, you := Person(), analog)
    sent = [(e["feed_mv"], e["volt_mv"]) for e in r.events if e["event"] == "welder settings"]
    assert r.success and sent == [(2400, 4625), (4000, 6000)] and len(you.asked) == 3
    weak = replace(M, welder=replace(analog.welder, voltage_at_10v=20.0))
    r, _ = go(ARC, Person(), weak)
    assert r.fault == "PREFLIGHT" and "outside the welder" in r.detail


def weaving(check=None, **changes):
    j = job(2)
    j.wps.passes[1] = replace(j.wps.passes[1], weave_mm=2.5, weave_length_mm=12, arc_check_a=check, **changes)
    return j


@pytest.mark.parametrize("moved", [0.0, 1.2, -1.2])
def test_weave_and_uneven_arc(moved):
    """The plate moves between the passes. The scanner cannot see that, the current can."""

    def setup(c):
        c.welder.noise_a = 8.0

        def push():
            if c.sequence.phase == "INTERPASS":
                c.plate.y = SEAM.start[1] + moved

        c.clock.hooks.append(push)

    r, c, e = run(j=weaving(), change=setup)
    cap = r.seams[0].passes[1]
    assert r.success and cap.speed_mm_s == pytest.approx(6, rel=0.03)
    assert e["cap"]["side_rms"] == pytest.approx(abs(moved), abs=0.12)
    if moved:
        assert abs(cap.arc_balance_a) > 3 and cap.arc_balance_a * moved < 0
        r, _, _ = run(j=weaving(3.0), change=setup)
        assert r.fault == "ARC_BALANCE" and ("-Y" if moved > 0 else "+Y") in r.detail
    else:
        assert abs(cap.arc_balance_a) < 2
        assert run(j=weaving(3.0), change=setup)[0].success


def test_weave_limits():
    assert not [p for p in weaving(5).wps.check() if "ERROR" in p]
    for bad in (dict(weave_mm=4), dict(weave_mm=2.5, weave_length_mm=6), dict(weave_mm=0, arc_check_a=5), dict(weave_mm=2, arc_check_a=100)):
        w = WeldProcedure()
        w.passes[1] = replace(w.passes[1], **bad)
        assert any("ERROR" in p for p in w.check()), bad


def test_program_hang_stops_motion_and_arc():
    """If this program freezes, the motion side and the supervisor each stop on their own."""
    with SimCell(M, job(), ARC) as c:
        sleep, frozen = c.clock.sleep, []

        def hang(dt):
            if c.welder.arc and c.gantry.state().x > 160 and not frozen:
                start = c.clock.now()
                frozen.append(start)
                sleep(1.0)
                assert c.gantry.state().fault == 67 and not c.gantry.state().moving
                assert not c.welder.trigger and c.welder.arc_log[-1][0] < start + 0.32
            sleep(dt)

        c.clock.sleep = hang
        r = c.run()
        assert frozen and not r.success


def test_tack_weld_is_crossed_but_a_long_gap_is_not():
    r, _, e = run(tacks=[(180, 186)], shift=(0.4, 0.0))
    assert r.success and 1 <= r.seams[0].passes[0].longest_coast_mm <= 10
    assert r.seams[0].bridged_mm > 0 and e["root"]["side_max"] < 0.1
    r, _, _ = run(tacks=[(180, 196)])
    assert r.fault == "SCAN" and "gap" in r.detail


@pytest.mark.parametrize("plate", [dict(y=297), dict(z=109), dict(hidden_from=100), dict(hidden_from=230)])
def test_scan_refuses_the_wrong_seam(plate):
    r, c, _ = run(**plate)
    assert r.fault == "SCAN" and not c.welder.arc_log


def test_touch_check_finds_a_wrong_scanner_height():
    def tilt_mount(c):
        c.scanner.true_offset = (0, 0, 1.2)

    r, c, _ = run(j=job(touch_check=True), change=tilt_mount)
    assert r.fault == "TOUCH_MISMATCH" and not c.welder.arc_log


def test_known_limit_sideways_scanner_error_goes_unnoticed():
    """A sideways mounting error shifts the weld by the same amount. Only calibration can fix this."""

    def shift_mount(c):
        c.scanner.true_offset = (0, 0.7, 0)

    r, _, e = run(j=job(touch_check=True), change=shift_mount)
    assert r.success and e["root"]["side_rms"] == pytest.approx(0.7, abs=0.05)


def test_drag_is_caught_in_a_dry_run():
    def bump(c):
        surface = c.plate.surface
        c.plate.surface = lambda x, y: surface(x, y) + (9.0 if 190 < x < 195 and c.sequence.phase == "TRAVEL" else 0)

    r, _, _ = run(DRY, change=bump)
    assert r.fault == "DRAG"


def test_preflight():
    for mode, live, wanted in ((DRY, True, "DRY"), (ARC, False, "LIVE")):
        with SimCell(M, job(), mode) as c:
            c.welder._inputs(f"key={'LIVE' if live else 'DRY'}")
            r = c.run()
            assert r.fault == "PREFLIGHT" and wanted in r.detail
    with SimCell(M, job(), Mode.LIVE) as c:
        c.sequence.operator_ack = False
        r = c.run()
        assert "not measured" in r.detail and "operator" in r.detail
    bad = Job("x", WeldProcedure(), [Seam("s", (50, 290, 105), (150, 290, 105))])
    with SimCell(M, bad, DRY) as c:
        assert "outside the machine" in c.run().detail
    deep = Job("x", WeldProcedure(groove=Groove(12, 60, 2, 1)), [SEAM])
    with SimCell(M, deep, DRY) as c:
        assert c.run().fault == "PREFLIGHT"


def test_procedure():
    w = WeldProcedure()
    assert not w.check() and w.fill() == pytest.approx(1.136, abs=0.001)
    assert w.heat_input_j_mm(w.passes[0]) == pytest.approx(0.8 * 18.5 * 130 / 5)
    w.passes = [WeldPass("p", 500, 50, 4, 1)]
    assert sum(p.startswith("ERROR") for p in w.check()) == 3
    with pytest.raises(ValueError):
        WeldProcedure.from_dict({"curent": 1})


def test_machine_file(tmp_path):
    data = yaml.safe_load(DEFAULT.read_text())
    assert M.unconfirmed() == ["axes", "screws", "scanner", "torch", "stops"]
    everything = {k: "2027-01-01 AB" for k in ("axes", "screws", "scanner", "torch", "stops")}
    assert replace(M, confirmed=everything).unconfirmed() == ["screws"]  # still no screw lead
    assert not replace(M, confirmed=everything, screw_lead_mm=8).unconfirmed()
    for section, key, value in [
        ("scanner", "lead_mm", 7), ("scanner", "rate_hz", float("nan")), ("tracking", "max_y_mm", 0),
        ("tracking", "extra", 1), ("welder", "settings", "analog"), ("welder", "start_s", 100), ("welder", "gas_switch", 1), ("axes", "X", {"min": 5, "max": 1, "speed": 1, "accel": 1}),
    ]:  # fmt: skip
        bad = yaml.safe_load(yaml.safe_dump(data))
        bad[section][key] = value
        path = tmp_path / "m.yaml"
        path.write_text(yaml.safe_dump(bad))
        with pytest.raises(ValueError):
            load_machine(path)


def test_command_line(tmp_path, capsys):
    assert load_job(JOB)[0].seams[0].start == (215, 280, 102)
    assert main(["plan", str(JOB)]) == 0
    with pytest.raises(SystemExit, match="not measured"):  # the real machine, before anything is measured
        main(["run", str(JOB)])
    with pytest.raises(SystemExit):  # answering every question with yes is for the simulation only
        main(["run", str(JOB), "--yes"])
    fast = ["--simulate", "--speed", "0", "--yes", "--records", str(tmp_path / "records")]
    assert main(["run", str(JOB), *fast]) == 0 and len(list((tmp_path / "records").glob("*.json"))) == 1
    log = tmp_path / "log.json"
    assert main(["simulate", str(JOB), "--mode", "SIM_ARC", "--fault", "estop@5", "--log", str(log)]) == 2
    assert "STOPPED ESTOP" in capsys.readouterr().out and '"fault": "ESTOP"' in log.read_text()
    broken = tmp_path / "job.yaml"
    broken.write_text(JOB.read_text().replace("../machine", str(ROOT / "machine")).replace("seams:", "seam:"))
    with pytest.raises(SystemExit):
        main(["plan", str(broken)])


def test_seam_component(tmp_path):
    exe = tmp_path / "seam"
    subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-g", "-I", "motion/linuxcnc",
         "motion/sim/test_seam.c", "-lm", "-o", exe],
        cwd=ROOT, check=True,
    )  # fmt: skip
    subprocess.run([exe], check=True)


@pytest.mark.parametrize("seed", range(20))
def test_accuracy_on_random_plates(seed):
    rng = np.random.default_rng(seed)

    def u(k):
        return float(rng.uniform(-k, k))

    r, _, e = run(
        seed=seed, y=290 + u(2), z=105 + u(1), slope_y=u(0.015), slope_z=u(0.006), wave_mm=u(0.4), tilt=u(0.03),
        shift=(u(0.8), u(0.4)), heat=(u(0.6), u(0.4)),
    )  # fmt: skip
    assert r.success, r.detail
    assert e["root"]["side_max"] < 0.4 and e["root"]["height_max"] < 0.35
