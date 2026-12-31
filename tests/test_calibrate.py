"""Calibration on the simulated machine: a wrong mounting must be found, and a bad result must be refused."""

# SPDX-License-Identifier: Apache-2.0
import shutil
from dataclasses import replace

import pytest

from openweld.calibrate import LIMITS, REPEAT_MM, Calibration, brake_test, with_scanner, write_values
from openweld.cli import main
from openweld.job import load_job
from openweld.machine import DEFAULT, load_machine
from openweld.sim.native import ROOT
from openweld.station import SimStation
from openweld.weld import Mode, WeldFault

JOB = ROOT / "programs/v_groove_100mm.yaml"
job, M = load_job(JOB)
WRONG = {"lead_mm": 61.5, "offset_y_mm": 0.7, "offset_z_mm": -1.1, "clock_offset_s": 0.03}


def measure(machine=M, truth=None, radius=1.0, plate=None, switches=None, seed=1, work=None):
    station = SimStation(machine, plate=plate, seed=seed, truth=truth)
    station.pin_radius = radius
    for name, good in (switches or {}).items():
        station.set_switch(name, good)
    with station.devices(job, Mode.DRY_RUN) as d:
        cal = Calibration(d.gantry, d.io, d.scanner, d.clock, machine, pin_radius=radius)
        d.attach(cal)
        try:
            return cal.perform(job, work(cal) if work else lambda s: cal.scanner_position(s, s.start[0] - 10))
        finally:
            d.clock.sleep(0.5)
            assert not d.io.trigger and not d.io.sense and not d.io.arc_log and not d.gantry.state().moving


def test_a_wrong_mounting_is_found_and_then_confirmed():
    r = measure(truth=WRONG, plate=dict(y=280.6, z=102.5, tilt=0.01), radius=1.2)
    assert not r.good
    for key, tolerance in LIMITS.items():
        assert r.new[key] == pytest.approx(WRONG[key], abs=tolerance * 0.9), key
    again = measure(with_scanner(M, r.new), WRONG, seed=4)
    assert again.good


def test_a_good_mounting_is_confirmed():
    r = measure(seed=7)
    assert r.good and max(r.spread.values()) < 0.5


def test_refusals():
    with pytest.raises(WeldFault, match="too thick"):
        measure(radius=2.5)
    with pytest.raises(WeldFault, match="key in DRY"):
        measure(switches={"key": True})
    with pytest.raises(WeldFault, match="by hand first"):  # so far off that the pin would hit the plate
        measure(truth={"offset_y_mm": 2.5})
    with pytest.raises(WeldFault) as e:
        measure(truth={"offset_y_mm": 9})
    assert e.value.code == "SCAN"


def test_repeatability():
    """The coupling seats a little differently every time. The simulated tip moves with it."""
    for shift, good in ((0.03, True), (0.4, False)):

        def work(cal, shift=shift):
            def between(n):
                cal.io.tip_error = (0.0, shift * (-1) ** n, shift / 2)

            return lambda s: cal.repeat(s, 4, between)

        r = measure(work=work)
        assert r.good == good and len(r.points) == 4
        assert r.spread[0] == pytest.approx(2 * shift, abs=0.04) and (r.spread[0] > REPEAT_MM) != good


def test_brake():
    for works in (True, False):
        with SimStation(M).devices(job, Mode.DRY_RUN) as d:
            d.gantry.brake_works = works
            good, moved = brake_test(d.gantry, d.clock)
            assert good == works and (moved < 0.1) == works


@pytest.fixture
def files(tmp_path):
    for sub, src in (("programs", JOB), ("machine", DEFAULT)):
        (tmp_path / sub).mkdir()
        shutil.copy(src, tmp_path / sub)
    return tmp_path / "programs" / JOB.name, tmp_path / "machine" / DEFAULT.name


def test_machine_file_keeps_its_comments(files):
    path = files[1]
    before = path.read_text()
    write_values(path, {"scanner.lead_mm": 60.7, "screw_lead_mm": 8}, "scanner", "A. Tester")
    after, m = path.read_text(), load_machine(path)
    assert m.scanner.lead_mm == 60.7 and m.screw_lead_mm == 8 and "A. Tester" in str(m.confirmed["scanner"])
    assert before.count("#") == after.count("#") and len(before.splitlines()) == len(after.splitlines())
    with pytest.raises(ValueError):
        write_values(path, {"scanner.nothing": 1})
    with pytest.raises(ValueError):
        write_values(path, {"scanner.lead_mm": 5})  # would leave no room for the tracking window
    with pytest.raises(ValueError):
        write_values(path, {}, "scanner", " ")
    assert path.read_text() == after


def test_command(files, capsys):
    base = ["calibrate", "scanner", str(files[0]), "--simulate", "--speed", "0", "--yes", "--write", "--operator", "A. Tester", "--truth", "offset_y_mm=0.7"]
    assert main(base) == 3 and main(base) == 0
    m = load_machine(files[1])
    assert m.scanner.offset_y_mm == pytest.approx(0.7, abs=0.05) and list(m.confirmed) == ["scanner"]
    assert "confirmed" in capsys.readouterr().out
    assert main(["calibrate", "torch", str(files[0]), "--simulate", "--speed", "0", "--yes", "--times", "2"]) == 0
    assert main(["calibrate", "brake", str(files[0]), "--simulate", "--speed", "0", "--yes"]) == 0
    with pytest.raises(SystemExit):
        main(["calibrate", "scanner", str(files[0])])  # real machine, nothing measured
    assert replace(M).unconfirmed()
