"""Scanner driver against the stand-in for the maker's library. No scanner needed."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import ctypes as ct
import math
import struct
import time
from pathlib import Path

import numpy as np
import pytest

from openweld.io.scancontrol import (
    Decoder,
    ExposureClock,
    ReplayScanner,
    ScanControl,
    ScannerError,
    ScanSettings,
    fake_library,
    load_library,
    load_recording,
)
from openweld.job import load_job
from openweld.scanner_cli import add_scanner
from openweld.sim.cell import Mode, SimCell, SimClock, plate_for

JOB = Path(__file__).parents[1] / "programs/v_groove_100mm.yaml"
START = {"manual": 0, "devices": 1, "clock_start": 100, "drift_ppm": 0, "latency": 0.004, "jitter": 0, "loss": 0,
         "swap": 0, "counter_start": 0, "freeze": 0, "cut": 0, "garbage": 0, "seed": 1}  # fmt: skip


class Fake:
    """Controls the stand-in library."""

    def __init__(self):
        self.lib = load_library(fake_library())
        array = np.ctypeslib.ndpointer
        self.lib.ow_fake_set.argtypes = [ct.c_char_p, ct.c_double]
        self.lib.ow_fake_expose.argtypes = [ct.c_double, ct.c_double, *[array(float)] * 2, *[array(np.uint16)] * 2]
        self.lib.ow_fake_deliver.argtypes = [ct.c_double]
        self.lib.ow_fake_next.restype = ct.c_double
        self.lib.ow_fake_truth.argtypes, self.lib.ow_fake_truth.restype = [ct.c_uint], ct.c_double
        self.set(**START)
        self.lib.ow_fake_model(b"scanCONTROL 3000-25   ")

    def set(self, **values):
        for k, v in values.items():
            assert self.lib.ow_fake_set(k.encode(), v)

    def expose(self, middle, x, z, exposure=0.0005, bright=600, width=12):
        """x and z in profile coordinates, z up."""
        n = len(x)
        full = [np.broadcast_to(np.asarray(v, dtype=np.uint16), n).copy() for v in (bright, width)]
        z = np.array(85.0 - np.asarray(z, dtype=float))
        self.lib.ow_fake_expose(middle - exposure / 2, middle + exposure / 2, np.array(x, dtype=float), z, *full)


@pytest.fixture
def fake():
    f = Fake()
    yield f
    f.set(**START)


def scanner(clock=None, points=256, **settings):
    return ScanControl(ScanSettings(points=points, **settings), clock, library=fake_library())


def stream(fake, sc, clock, seconds, period=0.04):
    """Flat plate, exposed and delivered in simulated time."""
    x, out = np.linspace(-12, 12, sc.settings.points), []
    next_exposure = clock.now() + period

    def step():
        nonlocal next_exposure
        now = clock.now()
        if now >= next_exposure - 1e-9:
            fake.expose(now, x, np.zeros_like(x))
            next_exposure += period
        fake.lib.ow_fake_deliver(now)

    clock.hooks.append(step)
    end = clock.now() + seconds
    while clock.now() < end:
        clock.sleep(0.01)
        out += [(p, clock.now()) for p in sc.poll()]
    clock.hooks.remove(step)
    return out


# ------------------------------------------------------------------- byte format
def test_bytes_from_the_documentation():
    # Width 12, intensity 700, threshold 128, x +1.234 mm, distance 84.000 mm.
    point = bytes.fromhex("00CAF080 84D2 7C18")
    other = bytes.fromhex("00CAF080 8000 8000")  # x 0, distance 85
    none = bytes.fromhex("00000080 0000 0000")
    # Frame number 7, opened at 1.5 s, encoder 0, closed at 1 s + 4001/8000 s + 1536/24576000 s.
    stamp = bytes.fromhex("00000007 02FA0000 00000000 02FA1600")
    frame = other * 100 + none * 53 + other * 100 + point + stamp
    d = Decoder(ScanSettings(points=256))
    for k in range(9):
        assert d.feed(10.0, frame[:-16] + struct.pack(">I", k) + stamp[4:]) is None  # settling
    raw = frame[:-16] + struct.pack(">I", 9) + stamp[4:]
    p = d.feed(10.0, raw)
    opened, closed = 1.5, 1 + 4001 / 8000 + 1536 / 24576000
    assert p.capture_s == pytest.approx(10.0 - (closed - opened) / 2, abs=1e-9)
    assert p.y_mm[-1] == pytest.approx(1.234) and p.z_mm[-1] == pytest.approx(1.0)
    assert np.isnan(p.z_mm).sum() == 53 and np.all(np.diff(p.y_mm) >= 0)


def test_settings_give_the_documented_registers():
    r = {name: value for name, _, value, _ in ScanSettings(rate_hz=100, exposure_ms=1.005).registers()}
    assert r["exposure"] == 5 << 12 | 100 and r["pause"] == 5 << 12 | 899  # example 6.2 in the documentation
    assert r["processing"] == 0x20F and r["laser"] == 2
    for bad in (dict(exposure_ms=0), dict(rate_hz=5), dict(rate_hz=0), dict(points=400), dict(region=(50, 0, 60, 100))):
        with pytest.raises(ValueError, match="scanner settings"):
            ScanSettings(**bad)


def test_driver_configures_the_scanner_and_switches_the_laser_off(fake):
    sc = scanner(points=512, region=(10, 20, 80, 50))
    value = ct.c_uint()
    for name, address, wanted, check in sc.settings.registers():
        sc.lib.get_feature(sc.dev, address, ct.byref(value))
        assert (value.value ^ wanted) & check == 0, name
    assert sc.model == "scanCONTROL 3000-25 v53-C3-0" and sc.serial == "220240018"
    written = []
    real = sc.lib.set_feature
    sc.lib.set_feature = lambda dev, a, v: written.append((a, v)) or real(dev, a, v)
    sc.close()
    sc.close()  # harmless
    assert written == [(0xF0F00824, 0)]


# ------------------------------------------------------------------------- time
class ExactClock:
    t = 0.0

    def now(self):
        return self.t


@pytest.mark.parametrize("drift", [-200, 200])
def test_exposure_time_is_recovered(fake, drift):
    """Two clock wraps, jitter, losses and swapped frames in 140 s."""
    fake.set(manual=1, clock_start=127.5, drift_ppm=drift, latency=0.006, jitter=0.005, loss=0.03, swap=0.01, seed=5)
    clock, x, errors = ExactClock(), np.linspace(-12, 12, 256), []
    with scanner(clock) as sc:
        for k in range(3500):
            t = 0.04 * (k + 1)
            while (due := fake.lib.ow_fake_next()) < t + 0.0005:
                clock.t = due
                fake.lib.ow_fake_deliver(due)
                errors += [p.capture_s - fake.lib.ow_fake_truth(sc.decoder.count) for p in sc.poll()]
            fake.expose(t, x, x * 0)
        s = sc.stats
    # The fastest frame takes 6 ms. The driver cannot see this constant. It belongs in clock_offset_s.
    error = np.array(errors)[25:] - 0.006
    print(f"drift {drift} ppm: rms {np.sqrt(np.mean(error**2)) * 1000:.2f} ms, max {abs(error).max() * 1000:.2f} ms")
    assert abs(error).max() < 0.003 and np.sqrt(np.mean(error**2)) < 0.001
    assert s.lost > 80 and s.out_of_order > 10 and s.damaged == 0 and s.delivered > 3200


def test_error_in_real_time(fake):
    fake.set(clock_start=127.8, drift_ppm=80, jitter=0.002, latency=0.003)
    slowest, errors = 0.0, []
    with scanner() as sc:
        end = time.monotonic() + 1.5
        while time.monotonic() < end:
            t = time.perf_counter()
            for p in sc.poll():
                errors.append(p.capture_s - fake.lib.ow_fake_truth(sc.decoder.count))
            slowest = max(slowest, time.perf_counter() - t)
            time.sleep(0.01)
    assert len(errors) > 20
    assert 0.002 < np.median(errors) < 0.006  # transport delay, about 3 ms
    assert slowest < 0.1  # generous: a busy test computer


def test_one_slow_start_does_not_shift_the_clock():
    c = ExposureClock()
    assert c.lateness(5.0, 100.3) == 0.0  # first frame came 0.3 s late, nobody can know
    assert c.lateness(5.04, 100.04) == 0.0  # the second one shows it
    assert c.lateness(5.08, 100.10) == pytest.approx(0.02, abs=1e-4)


# ----------------------------------------------------------------------- picture
def one(fake, sc, clock, x, z, **light):
    for _ in range(12):
        clock.sleep(0.04)
        fake.expose(clock.now(), x, z, **light)
        fake.lib.ow_fake_deliver(clock.now() + 0.1)
    return sc.poll()[-1]


def test_glare_dim_and_missing_points_are_dropped(fake):
    fake.set(manual=1)
    clock, n = SimClock(), 256
    x, z = np.linspace(-12.5, 12.5, n), np.full(n, 1.0)
    bright, width = np.full(n, 600), np.full(n, 12)
    z[20:30] = np.nan
    width[40:50] = 100  # washed out
    bright[60:70], width[60:70] = 1023, 30  # full brightness and wide
    bright[80:90] = 1023  # full brightness but sharp: kept
    bright[100:110] = 10  # too dim
    z[120:130] = 9.0  # outside the range
    with scanner(clock) as sc:
        p = one(fake, sc, clock, x, z, bright=bright, width=width)
        s = sc.stats
    gone = np.isnan(p.z_mm)
    for a in (20, 40, 60, 100, 120):
        assert gone[(p.y_mm >= x[a] - 1e-3) & (p.y_mm <= x[a + 9] + 1e-3)].all(), a
    assert gone.sum() == 50
    assert p.y_mm.min() >= -12 and p.y_mm.max() <= 12
    assert s.saturated == pytest.approx(20 / 254) and s.glare == pytest.approx(20 / 254)


def test_mirror_and_empty_line(fake):
    fake.set(manual=1)
    clock, x = SimClock(), np.linspace(-10, 11, 256)
    with scanner(clock, mirror_y=True) as sc:
        p = one(fake, sc, clock, x, x / 10)
        assert p.y_mm[0] < -10.5 and p.z_mm[0] == pytest.approx(1.09, abs=0.02)
        p = one(fake, sc, clock, x, np.full(256, np.nan))
        assert np.isnan(p.z_mm).all() and np.isfinite(p.y_mm).all()


# ------------------------------------------------------------------------ faults
def test_scanner_missing_or_wrong(fake):
    fake.set(devices=0)
    with pytest.raises(ScannerError, match="no scanCONTROL scanner found"):
        scanner()
    fake.set(devices=2)
    with pytest.raises(ScannerError, match="more than one"):
        scanner()
    with ScanControl(ScanSettings(), serial="220240019", library=fake_library()) as sc:
        assert sc.serial == "220240019"
    fake.set(devices=1)
    for model in (b"scanCONTROL 3000-50   ", b"scanCONTROL 2900-25   ", b"scanCONTROL 3000-25/BL"):
        fake.lib.ow_fake_model(model)
        with pytest.raises(ScannerError):
            scanner()
    with pytest.raises(ScannerError, match="05-scanner.md"):
        ScanControl(library="/nowhere/libmescan.so")


def test_setting_that_the_scanner_ignores_is_reported(fake, monkeypatch):
    # The stand-in keeps the top bits, like a register that ignores part of a value.
    monkeypatch.setattr(ScanSettings, "registers", lambda self: [("exposure", 0xF0F0081C, 0x40000032, 0x40000000)])
    with pytest.raises(ScannerError, match="did not accept the exposure"):
        ScanControl(library=fake_library())


def test_unplugged_cable(fake):
    fake.set(manual=1)
    clock = SimClock()
    sc = scanner(clock)
    assert stream(fake, sc, clock, 1)
    fake.lib.ow_fake_unplug()
    with pytest.raises(ScannerError, match="connection to the scanner lost"):
        sc.poll()
    sc.close()  # must not touch the handle any more


def test_silent_and_damaged_streams_give_no_profiles(fake):
    clock = SimClock()
    for kind in ("freeze", "cut", "garbage"):
        fake.set(**{**START, "manual": 1})
        with scanner(clock) as sc:
            assert len(stream(fake, sc, clock, 1)) > 10
            fake.set(**{kind: 1})
            fake.lib.ow_fake_deliver(clock.now() + 1)
            sc.poll()
            assert stream(fake, sc, clock, 1) == []
            assert (sc.stats.damaged > 20) == (kind != "freeze")


def test_program_that_does_not_poll_loses_old_frames_only(fake):
    fake.set(manual=1)
    clock = SimClock()
    with scanner(clock) as sc:
        x = np.linspace(-12, 12, 256)
        for _ in range(150):
            clock.sleep(0.04)
            fake.expose(clock.now() - 0.01, x, x * 0)
            fake.lib.ow_fake_deliver(clock.now())
        out = sc.poll()
        assert sc.stats.overflow == 50 and len(out) == 91
        assert clock.now() - out[-1].capture_s < 0.05


# -------------------------------------------------------------------- recordings
def test_recording_plays_back_the_same_profiles(fake, tmp_path):
    fake.set(manual=1, jitter=0.004, loss=0.05)
    clock, path = SimClock(), tmp_path / "scan.ow"
    with scanner(clock) as sc:
        sc.record(path)
        with pytest.raises(FileExistsError):
            sc.record(path)
        live = [p for p, _ in stream(fake, sc, clock, 3)]
    again = SimClock()
    player, out = ReplayScanner(path, again), []
    assert not player.poll()
    for _ in range(400):
        again.sleep(0.01)
        out += player.poll()
    assert len(out) == len(live) and player.stats.lost == sc.stats.lost
    for a, b in zip(live, out, strict=True):
        assert np.array_equal(a.y_mm, b.y_mm) and np.array_equal(a.z_mm, b.z_mm, equal_nan=True)
    gaps = [np.diff([p.capture_s for p in ps]) for ps in (live, out)]
    assert np.allclose(*gaps, atol=1e-9)

    cut = tmp_path / "cut.ow"  # power failure while writing
    cut.write_bytes(path.read_bytes()[:-100])
    r = load_recording(cut)
    assert not r.complete and len(r.frames) == len(load_recording(path).frames) - 1
    (tmp_path / "x").write_text("hello")
    with pytest.raises(ScannerError, match="not a scanner recording"):
        load_recording(tmp_path / "x")


def test_commands(fake, tmp_path, capsys):
    ap = argparse.ArgumentParser()
    add_scanner(ap.add_subparsers(required=True))

    def run(*args):
        a = ap.parse_args(["scanner", *map(str, args)])
        return a.fn(a), capsys.readouterr()

    code, text = run("record", tmp_path / "a.ow", "--fake", "--seconds", 1, "--job", JOB)
    assert code == 0 and "Groove found" in text.out
    code, text = run("replay", tmp_path / "a.ow", "--job", JOB)
    assert code == 0 and "PROBLEM" not in text.out
    code, text = run("check", "--fake", "--seconds", 0.8, "--exposure", 3)
    assert code == 2 and "shorten the exposure" in text.out
    code, text = run("replay", JOB)
    assert code == 1 and "not a scanner recording" in text.err


# ------------------------------------------------------------------ complete weld
def weld(fake, fault=None):
    job, machine = load_job(JOB)
    plate = plate_for(job, job.seams[0], y=job.seams[0].start[1] + 1, shift=(0.6, -0.3), heat=(0.4, 0.0))
    with SimCell(machine, job, Mode.SIM_ARC, plate, seed=4) as cell:
        fake.set(manual=1, clock_start=60, drift_ppm=120, latency=0.03, jitter=0.004, loss=0.02, seed=9)
        sim = cell.scanner
        sim.POINTS = 512
        sc = cell.sequence.scanner = ScanControl(ScanSettings(), cell.clock, library=fake_library())

        def pipe():
            for _, p in sim.queue:
                fake.expose(p.capture_s, p.y_mm, p.z_mm)
            sim.queue.clear()
            fake.lib.ow_fake_deliver(cell.clock.now())

        cell.clock.hooks.append(pipe)
        if fault:
            if fault == "unplug":
                sleep = cell.clock.sleep

                def cut(dt):
                    sleep(dt)
                    if cell.sequence.phase == "TRAVEL" and cell.gantry.state().x > 240 and not sc._lost.is_set():
                        fake.lib.ow_fake_unplug()

                cell.clock.sleep = cut
            else:
                cell.fail(fault, 25)
        result = cell.run()
        sc.close()
        return result, cell.torch_error(), sc


def test_weld_through_the_driver(fake):
    r, error, sc = weld(fake)
    assert r.success, r.detail
    assert sc.stats.lost > 10 and sc.stats.damaged == 0
    assert r.seams[0].passes[0].readings > 350
    # Without the driver: 0.15 mm sideways and 0.00 mm in height.
    assert error["root"]["side_rms"] < 0.2 and error["root"]["height_rms"] < 0.05


@pytest.mark.parametrize("fault, code", [("scanner_dead", "TRACKING"), ("seam_hidden", "TRACKING"), ("unplug", "TRACKING")])
def test_weld_stops_when_the_scanner_fails(fake, fault, code):
    r, _, _ = weld(fake, fault)
    assert not r.success and r.fault == code, r.detail
    assert math.isfinite(r.cycle_time_s)
    if fault == "unplug":
        assert "connection to the scanner lost" in r.detail
