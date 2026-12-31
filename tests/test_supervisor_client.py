# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 OpenWeld contributors
"""Tests for openweld.io.supervisor.SupervisorWeldIO.

Two layers:

* End-to-end: the client talks through a pipe to ``wis_host_sim``, which runs
  the REAL firmware core (firmware/weld_supervisor/src/wis_core.cpp). It is
  built with ``make`` when g++ is available, otherwise these tests are
  skipped. Simulated time only advances on ``@T`` lines, so they are
  deterministic.
* Fakes: a scripted FakeSerial for the failure paths that the firmware never
  produces on purpose (timeouts, garbage, wrong protocol, write errors).
"""
from __future__ import annotations

import queue
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from openweld.io.base import WeldIO, WeldIOStatus
from openweld.io.supervisor import (
    SupervisorError,
    SupervisorTimeout,
    SupervisorWeldIO,
    parse_status,
)

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "firmware" / "weld_supervisor"
SIM = FW / "test" / "wis_host_sim"


# --------------------------------------------------------------- fixtures --
def _build_sim() -> Path | None:
    if shutil.which("make") and shutil.which("g++"):
        subprocess.run(["make", "-s", "-C", str(FW), "sim"], check=True, capture_output=True)
    return SIM if SIM.exists() else None


class PipeStream:
    """File-like adapter: write() to the sim's stdin, readline() from its stdout."""

    def __init__(self, proc: subprocess.Popen):
        self.proc = proc

    def write(self, data: bytes) -> int:
        self.proc.stdin.write(data)
        self.proc.stdin.flush()
        return len(data)

    def readline(self) -> bytes:
        return self.proc.stdout.readline()


@pytest.fixture(scope="module")
def sim_binary() -> Path:
    path = _build_sim()
    if path is None:
        pytest.skip("g++/make not available and wis_host_sim not built")
    return path


@pytest.fixture
def wis(sim_binary):
    proc = subprocess.Popen([str(sim_binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    client = SupervisorWeldIO(PipeStream(proc), timeout=2.0)
    yield client
    try:
        proc.stdin.close()  # sim exits on EOF -> reader sees EOF
    except OSError:
        pass
    proc.wait(timeout=5)
    client.close()


def sim(client: SupervisorWeldIO, *lines: str) -> None:
    """Send simulator control lines, then a STATUS round trip as a barrier:
    when it returns, the sim has processed everything and all events it
    printed have reached the client."""
    for line in lines:
        client.send_raw(line)
    client.status()


def go_live_and_arm(c: SupervisorWeldIO) -> None:
    c.configure("welder_ready_ms", 0)
    sim(c, "@IN key=LIVE")
    assert c.arm()


def touch_cycle(c: SupervisorWeldIO) -> None:
    """SENSE on, prove the circuit (TOUCH 0), touch (TOUCH 1), SENSE off."""
    assert c.set_sense(True)
    sim(c, "@IN touch=0", "@T +40")
    assert c.wait_event("TOUCH", "0", timeout=2.0) is not None
    assert c.status().touch is False  # proven clear: safe to start the search
    sim(c, "@IN touch=1", "@T +3")
    assert c.wait_event("TOUCH", "1", timeout=2.0) is not None
    assert c.set_sense(False)


# ------------------------------------------------------- end-to-end tests --
def test_is_a_weldio_and_says_hello(wis):
    assert isinstance(wis, WeldIO)
    assert wis.firmware == "0.2.0"
    assert wis.hello() == "0.2.0"


def test_status_maps_onto_weldiostatus(wis):
    st = wis.status()
    assert isinstance(st, WeldIOStatus)
    assert st.state == "IDLE"
    assert st.estop_ok and st.door_closed and st.gas_ok
    assert st.key_live is False  # the sim starts in DRY
    assert st.touch is True  # sense off: "not proven clear"
    assert (st.trigger_on, st.sense_on, st.arc_ok) == (False, False, False)
    assert st.fault == "NONE"
    assert st.t_ms == 1000
    sim(wis, "@IN i=-1234 v=112")
    st = wis.status()
    assert st.current_a == pytest.approx(-123.4)
    assert st.voltage_v == pytest.approx(11.2)


def test_welder_settings_and_new_inputs(wis):
    assert wis.set_welder(4800, 6200) is False and wis.last_error == "NOT_ARMED"
    go_live_and_arm(wis)
    assert wis.set_welder(4800, 6200)
    assert wis.status().extra["feed"] == "4800"
    sim(wis, "@IN motion=0 fume=0")
    st = wis.status()
    assert not st.motion_ok and not st.fume_ok and st.trip_ok
    assert wis.set_trigger(True) is False and wis.last_error == "MOTION"
    sim(wis, "@IN trip=0")
    assert wis.status().fault == "TRIP"


def test_dry_run_cycle_never_triggers(wis):
    assert wis.arm()  # DRY may arm
    touch_cycle(wis)
    sim(wis, "@T +60")
    assert wis.set_trigger(True) is False
    assert wis.last_error == "KEY_DRY"
    st = wis.status()
    assert st.state == "ARMED" and not st.trigger_on
    wis.disarm()
    assert wis.status().state == "IDLE"


def test_live_weld_cycle(wis):
    go_live_and_arm(wis)
    touch_cycle(wis)
    sim(wis, "@T +50")
    assert wis.set_trigger(True), wis.last_error
    sim(wis, "@IN i=1234", "@T +2")
    assert wis.wait_event("ARC", "1", timeout=2.0) is not None
    for _ in range(10):  # 1 s of welding with a heartbeat every 100 ms
        wis.heartbeat()
        sim(wis, "@T +100")
    st = wis.status()
    assert st.state == "ARC" and st.trigger_on and st.arc_ok
    assert st.current_a == pytest.approx(123.4)
    assert st.fault == "NONE"
    assert wis.set_trigger(False)
    sim(wis, "@IN i=0", "@T +1")
    assert wis.wait_event("ARC", "0", timeout=2.0) is not None
    assert wis.status().state == "ARMED"


def test_break_before_make_refusals(wis):
    go_live_and_arm(wis)
    assert wis.set_sense(True)
    assert wis.set_sense(False)
    assert wis.set_trigger(True) is False
    assert wis.last_error == "SENSE_GAP"
    sim(wis, "@T +50")
    assert wis.set_trigger(True)
    assert wis.set_trigger(False)
    assert wis.set_sense(True) is False
    assert wis.last_error == "TRIG_GAP"


def test_trigger_during_sense_latches_interlock(wis):
    go_live_and_arm(wis)
    assert wis.set_sense(True)
    assert wis.set_trigger(True) is False
    assert wis.last_error == "INTERLOCK"
    assert wis.wait_event("FAULT", "INTERLOCK", timeout=2.0) is not None
    st = wis.status()
    assert st.state == "FAULT" and not st.sense_on and not st.trigger_on


def test_heartbeat_timeout_then_reset(wis):
    assert wis.arm()
    sim(wis, "@T +301")
    assert wis.wait_event("FAULT", "HB_TIMEOUT", timeout=2.0) is not None
    assert wis.status().fault == "HB_TIMEOUT"
    assert wis.arm() is False and wis.last_error == "FAULT"
    assert wis.set_trigger(False)  # off is always accepted
    assert wis.reset_faults()
    st = wis.status()
    assert st.state == "IDLE" and st.fault == "NONE"


def test_heartbeat_keeps_supervisor_armed(wis):
    assert wis.arm()
    for _ in range(20):
        wis.heartbeat()
        sim(wis, "@T +100")
    assert wis.status().state == "ARMED"


def test_estop_during_arc(wis):
    go_live_and_arm(wis)
    assert wis.set_trigger(True)
    sim(wis, "@IN i=900", "@T +2", "@IN estop=0")
    assert wis.wait_event("FAULT", "ESTOP", timeout=2.0) is not None
    st = wis.status()
    assert not st.trigger_on and not st.estop_ok and st.fault == "ESTOP"
    assert wis.reset_faults() is False and wis.last_error == "ESTOP"
    sim(wis, "@IN estop=1")
    assert wis.reset_faults()
    assert wis.set_trigger(True) is False and wis.last_error == "NOT_ARMED"


def test_key_events_update_cached_status_and_disarm(wis):
    assert wis.arm()
    wis.status()
    sim(wis, "@IN key=LIVE")
    ev = wis.wait_event("KEY", "LIVE", timeout=2.0)
    assert ev is not None and ev.raw == "EV KEY LIVE"
    cached = wis.cached_status()
    assert cached.key_live is True and cached.state == "IDLE"
    assert wis.status().state == "IDLE"  # firmware agrees: turning the key disarms


def test_relay_feedback_fault(wis):
    sim(wis, "@RELAYS manual", "@IN k1fb=0", "@T +50")  # K1 contact "welded"
    assert wis.wait_event("FAULT", "INTERLOCK", timeout=2.0) is not None


def test_configure_get_config_and_diag(wis):
    assert wis.configure("hb_ms", 500) == 500
    assert wis.get_config("hb_ms") == 500
    with pytest.raises(SupervisorError):
        wis.configure("no_such_key", 1)
    with pytest.raises(SupervisorError):
        wis.configure("hb_ms", 5)  # out of range
    d = wis.diag()
    assert d["iok"] == "1" and d["armed"] == "0" and "evdrop" in d


def test_events_drain(wis):
    sim(wis, "@IN door=0", "@IN door=1")
    kinds = [(e.kind, e.value) for e in wis.events()]
    assert ("DOOR", "0") in kinds and ("DOOR", "1") in kinds
    assert wis.events() == []


def test_thread_safety_concurrent_status_and_heartbeat(wis):
    assert wis.arm()
    errors: list[BaseException] = []
    stop = threading.Event()

    def poller():
        try:
            for _ in range(25):
                assert wis.status().state in ("ARMED", "IDLE")
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    def beater():
        try:
            while not stop.is_set():
                wis.heartbeat()
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=poller) for _ in range(4)]
    hb = threading.Thread(target=beater)
    hb.start()
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    stop.set()
    hb.join(timeout=5)
    assert not errors
    assert wis.status().fault == "NONE"


# ------------------------------------------------------------ fake serial --
class FakeSerial:
    """Scripted serial port. ``responder(line) -> list[bytes]`` produces the
    bytes the 'device' sends back for each line the client writes."""

    def __init__(self, responder):
        self.responder = responder
        self.rx: "queue.Queue[bytes]" = queue.Queue()
        self.written: list[str] = []
        self.fail_writes = False

    def write(self, data: bytes) -> int:
        if self.fail_writes:
            raise OSError("device unplugged")
        for line in data.decode().splitlines():
            self.written.append(line)
            for chunk in self.responder(line):
                self.rx.put(chunk)
        return len(data)

    def readline(self) -> bytes:
        try:
            return self.rx.get(timeout=0.01)
        except queue.Empty:
            return b""


GOOD_STATUS = (
    b"OK STATUS state=ARMED estop=1 key=LIVE door=1 gas=0 touch=0 arc=0 i=15 v=-3 "
    b"trig=0 sense=1 fault=NONE fume=1 trip=1 motion=0 unlock=0 t=42 extra=7\n"
)


def basic_responder(line: str) -> list[bytes]:
    if line == "HELLO":
        return [b"OK HELLO openweld-wis 9.9.9 proto=2\n"]
    if line == "STATUS":
        return [GOOD_STATUS]
    return []


def test_fake_hello_and_status_with_unknown_field():
    c = SupervisorWeldIO(FakeSerial(basic_responder), timeout=0.5)
    assert c.firmware == "9.9.9"
    st = c.status()
    assert st.state == "ARMED" and st.key_live and not st.gas_ok and st.sense_on
    assert st.current_a == pytest.approx(1.5) and st.voltage_v == pytest.approx(-0.3)
    assert st.extra == {"extra": "7"}
    c.close()


def test_fake_timeout_raises():
    c = SupervisorWeldIO(FakeSerial(basic_responder), timeout=0.2)
    with pytest.raises(SupervisorTimeout):
        c.arm()  # the fake never answers ARM
    c.close()


def test_fake_protocol_mismatch_raises():
    def resp(line):
        return [b"OK HELLO openweld-wis 2.0.0 proto=3\n"] if line == "HELLO" else []

    with pytest.raises(SupervisorError, match="protocol mismatch"):
        SupervisorWeldIO(FakeSerial(resp), timeout=0.3)


def test_fake_wrong_device_raises():
    def resp(line):
        return [b"OK HELLO marlin 2.1\n"]

    with pytest.raises(SupervisorError, match="not an OpenWeld WIS"):
        SupervisorWeldIO(FakeSerial(resp), timeout=0.3)


def test_fake_garbage_events_and_split_chunks():
    def resp(line):
        if line == "STATUS":  # noise, an event and the reply split in pieces
            return [b"\x00\xffnoise\r\n", b"EV ARC 1\r\n", GOOD_STATUS[:20], GOOD_STATUS[20:]]
        return basic_responder(line)

    c = SupervisorWeldIO(FakeSerial(resp), timeout=0.5)
    assert c.status().state == "ARMED"
    assert c.wait_event("ARC", "1", timeout=0.5) is not None
    assert any("noise" in s for s in c.other_lines)
    c.close()


def test_fake_stale_and_unmatched_replies_are_skipped():
    def resp(line):
        if line == "STATUS":
            return [b"OK ARM\n", GOOD_STATUS]  # a late reply to something else first
        return basic_responder(line)

    c = SupervisorWeldIO(FakeSerial(resp), timeout=0.5)
    assert c.status().state == "ARMED"
    assert any("unmatched reply: OK ARM" in s for s in c.other_lines)
    c.close()


def test_fake_refusal_sets_last_error_and_err_unknown_raises():
    def resp(line):
        if line == "TRIG 1":
            return [b"ERR TRIG KEY_DRY\n"]
        if line == "RESET":
            return [b"ERR UNKNOWN\n"]
        if line == "TRIG 0":
            return [b"ERR TRIG 0 WEIRD\n"]
        return basic_responder(line)

    c = SupervisorWeldIO(FakeSerial(resp), timeout=0.5)
    assert c.set_trigger(True) is False and c.last_error == "KEY_DRY"
    with pytest.raises(SupervisorError):
        c.reset_faults()
    with pytest.raises(SupervisorError):  # TRIG 0 must never be refused
        c.set_trigger(False)
    c.close()


def test_fake_write_failure_and_long_line():
    fake = FakeSerial(basic_responder)
    c = SupervisorWeldIO(fake, timeout=0.5)
    with pytest.raises(ValueError):
        c.send_raw("X" * 81)
    fake.fail_writes = True
    with pytest.raises(SupervisorError, match="write to WIS failed"):
        c.heartbeat()
    c.close()
    with pytest.raises(SupervisorError, match="closed"):
        c.heartbeat()


def test_fake_heartbeat_sequence_numbers():
    fake = FakeSerial(basic_responder)
    c = SupervisorWeldIO(fake, timeout=0.5)
    c.heartbeat()
    c.heartbeat()
    assert fake.written[-2:] == ["HB 1", "HB 2"]
    c.close()


@pytest.mark.parametrize(
    "line",
    [
        "OK STATUS state=IDLE",  # missing fields
        "OK STATUS state=NAP estop=1 key=DRY door=1 gas=1 touch=1 arc=0 i=0 v=0 trig=0 sense=0 fault=NONE fume=1 trip=1 motion=1 unlock=1 t=0",
        "OK STATUS state=IDLE estop=2 key=DRY door=1 gas=1 touch=1 arc=0 i=0 v=0 trig=0 sense=0 fault=NONE fume=1 trip=1 motion=1 unlock=1 t=0",
        "OK STATUS state=IDLE estop=1 key=DRY door=1 gas=1 touch=1 arc=0 i=x v=0 trig=0 sense=0 fault=NONE fume=1 trip=1 motion=1 unlock=1 t=0",
        "OK STATUS state=IDLE estop=1 key=WET door=1 gas=1 touch=1 arc=0 i=0 v=0 trig=0 sense=0 fault=NONE fume=1 trip=1 motion=1 unlock=1 t=0",
        "OK STATUS junk estop=1",
        "OK HELLO",
    ],
)
def test_parse_status_rejects_malformed(line):
    with pytest.raises(SupervisorError):
        parse_status(line)
