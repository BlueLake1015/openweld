"""Job runner, operator screen and acceptance test on the simulated machine."""

# SPDX-License-Identifier: Apache-2.0
import json
import re
import threading
import time
import urllib.error
import urllib.request

import pytest

from openweld import runner as runner_module
from openweld.accept import Acceptance
from openweld.help import FAULTS as HELP
from openweld.io.base import Operator
from openweld.machine import load_machine
from openweld.runner import PHASES, Runner
from openweld.screen import PAGE, Screen
from openweld.sim.linuxcnc import available
from openweld.sim.linuxcnc import run as run_linuxcnc
from openweld.sim.native import ROOT
from openweld.station import SimStation

M = load_machine()
JOB = ROOT / "programs/v_groove_100mm.yaml"


def finish(r: Runner, yes=True, watch=None) -> dict:
    end = time.monotonic() + 60
    while r.running:
        s = r.snapshot()
        if q := s.get("question"):
            r.answer(q["number"], yes)
        if watch:
            watch(s)
        assert time.monotonic() < end
        time.sleep(0.005)
    return r.snapshot()


@pytest.fixture
def ready(tmp_path):
    r = Runner(SimStation(M), tmp_path / "records")
    r.load(JOB)
    r.action("switch_on")
    r.action("home")
    return r


def test_welding_needs_a_clean_dry_run_and_a_name(ready):
    r = ready
    with pytest.raises(RuntimeError, match="dry run"):
        r.start("LIVE", "A. Tester", True)
    r.start("DRY_RUN")
    s = finish(r)
    assert s["result"]["success"] and r.dry_run_done()
    with pytest.raises(RuntimeError, match="qualified"):
        r.start("LIVE", "", True)
    with pytest.raises(RuntimeError, match="qualified"):
        r.start("LIVE", "A. Tester", False)
    r.station.set_switch("key", True)
    r.start("LIVE", "A. Tester", True)
    with pytest.raises(RuntimeError, match="busy"):
        r.start("DRY_RUN")
    s = finish(r)
    assert s["result"]["success"] and s["result"]["title"] == "Finished"
    record = json.loads(r.record.read_text())
    assert record["operator"] == "A. Tester" and record["simulated"] and record["job"]["text"] == JOB.read_text()
    root = record["result"]["seams"][0]["passes"][0]
    assert root["mean_current_a"] == pytest.approx(130, abs=3) and root["mean_voltage_v"] == pytest.approx(20) and root["heat_input_j_mm"] > 300
    # A collision may have moved the torch: the old dry run no longer counts.
    r.station.faults = [("trip", 20)]
    r.start("LIVE", "A. Tester", True)
    s = finish(r)
    assert s["result"]["fault"] == "TRIP" and 10 < s["result"]["passes"][0]["travel_mm"] < 40
    assert not r.dry_run_done()
    with pytest.raises(RuntimeError, match="dry run"):
        r.start("LIVE", "A. Tester", True)


def test_dry_run_counts_only_for_the_same_files(ready, tmp_path):
    copy = tmp_path / "job.yaml"
    copy.write_text(JOB.read_text().replace("../machine", str(ROOT / "machine")))
    ready.load(copy)
    ready.start("DRY_RUN")
    finish(ready)
    assert ready.dry_run_done()
    for name, text in (("9999-a.acceptance.json", '{"simulated": true, "results": []}'), ("9999-b.json", "{broken"), ("9999-c.json", "[1]")):
        (ready.records / name).write_text(text)  # other files in the same folder
    assert ready.dry_run_done()
    copy.write_text(copy.read_text().replace("current_a: 130", "current_a: 140"))
    assert not ready.dry_run_done()


def test_stop_button_and_refused_question(ready):
    ready.start("DRY_RUN")
    s = finish(ready, watch=lambda s: s.get("phase") == "TRAVEL" and ready.stop())
    assert s["result"]["fault"] == "STOPPED" and not s["result"]["success"]
    ready.start("DRY_RUN")
    s = finish(ready, yes=False)
    assert s["result"]["fault"] == "OPERATOR" and not s["running"]
    assert not ready.answer(1, True)  # nothing is being asked any more


def test_machine_must_be_on_and_homed(tmp_path):
    r = Runner(SimStation(M), tmp_path)
    with pytest.raises(RuntimeError, match="no job"):
        r.start("DRY_RUN")
    r.load(JOB)
    with pytest.raises(RuntimeError, match="off"):
        r.start("DRY_RUN")
    with pytest.raises(RuntimeError):
        r.action("home")
    r.station.set_switch("estop", False)
    with pytest.raises(RuntimeError, match="E-stop"):
        r.action("switch_on")


@pytest.fixture
def web(ready):
    s = Screen(ready, JOB.parent, 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def ask(web, path, body=None, **headers):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(web.url.rstrip("/") + path, data, {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=10) as a:
            return a.status, a.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_screen_serves_state_and_guards_its_buttons(web):
    code, page = ask(web, "/")
    assert code == 200 and web.token in page and "%TOKEN%" not in page
    state = json.loads(ask(web, "/state")[1])
    assert state["simulated"] and state["jobs"] == ["v_groove_100mm.yaml"] and state["dry_run_done"] is False
    start = {"action": "start", "mode": "DRY_RUN"}
    assert ask(web, "/do", start)[0] == 403  # another page does not know the token
    assert ask(web, "/do", start, **{"X-Token": "x" * 32})[0] == 403
    assert ask(web, "/state", Host="evil.example")[0] == 403  # a foreign name pointing at this computer
    good = {"X-Token": web.token}
    assert ask(web, "/do", {"action": "load", "file": "../machine/arc_one.yaml"}, **good)[0] == 409
    assert ask(web, "/do", {"action": "nonsense"}, **good)[0] == 409
    assert ask(web, "/do", start, **good)[0] == 200
    end = time.monotonic() + 60
    asked = set()
    while time.monotonic() < end:
        s = json.loads(ask(web, "/state")[1])
        if q := s.get("question"):
            asked.add(q["text"])
            ask(web, "/do", {"action": "answer", "number": q["number"], "yes": True}, **good)
        if s.get("result"):
            break
    assert s["result"]["success"] and len(asked) == 2 and len(s["seam"]["points"]) > 90


def test_every_fault_and_phase_has_words():
    """A new fault code must come with an explanation for the operator."""
    source = (ROOT / "openweld/weld.py").read_text()
    codes = set(re.findall(r'WeldFault\("([A-Z_]+)"', source)) | {"DEVICE", "PREFLIGHT"}
    firmware = (ROOT / "firmware/weld_supervisor/src/wis_core.cpp").read_text()
    codes |= set(re.findall(r'case Fault::\w+: return "(\w+)"', firmware)) - {"NONE"}
    assert codes <= set(HELP), codes - set(HELP)
    phases = set(re.findall(r'_enter\("([A-Z_]+)"\)', source))
    assert phases <= set(PHASES), phases - set(PHASES)
    page = PAGE.read_text()
    assert "http://" not in page.replace("http://www.w3.org", "") and "https://" not in page  # works without internet
    assert runner_module._revision()


def test_acceptance_on_the_simulated_machine(tmp_path):
    t = Acceptance(SimStation(M), JOB, Operator(), tmp_path, "A. Tester", weld=True)
    assert t.run(), [r for r in t.results if not r.ok]
    assert len(t.results) == 13 and all(r.ok for r in t.results)
    text = t.report.read_text()
    assert "SIMULATED" in text and "A. Tester" in text and text.count("| pass |") == 13


def test_acceptance_finds_a_broken_machine(monkeypatch):
    from openweld.sim.cell import SimGantry, SimWelder

    with monkeypatch.context() as m:
        m.setattr(SimGantry, "brake_works", False)
        assert not Acceptance(SimStation(M), JOB, Operator()).run({"A5"})
    station = SimStation(M, truth={"offset_z_mm": 0.0})  # scanner 1.5 mm higher than the machine file says
    assert not Acceptance(station, JOB, Operator()).run({"A6"})
    station = SimStation(M, truth={"offset_y_mm": 0.8})  # beside the joint: only the test weld sees it
    t = Acceptance(station, JOB, Operator(), weld=True)
    assert t.run({"A6"}) and not t.run({"A13"})
    with monkeypatch.context() as m:
        advance = SimWelder._advance
        m.setattr(SimWelder, "_advance", lambda self: (self._exchange("HB"), advance(self))[1])  # something keeps it alive
        assert not Acceptance(SimStation(M), JOB, Operator()).run({"A10"})


@pytest.mark.skipif(not available(), reason="LinuxCNC is not built")
@pytest.mark.parametrize("steps", [["A1", "A2", "A4", "A5", "A10", "A11", "A12"], ["A9"], ["A8"], ["A13"]])
def test_acceptance_on_linuxcnc(steps):
    r = run_linuxcnc({"job": str(JOB), "accept": steps}, timeout=400)
    assert [x["id"] for x in r["results"]] == steps and all(x["ok"] for x in r["results"]), r
