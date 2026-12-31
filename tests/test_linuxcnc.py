"""The gantry on a real LinuxCNC controller with simulated motors.

Job tests run in real time, about 40 s each, and are skipped unless LinuxCNC was
built with tools/build_linuxcnc.sh. Run them in parallel to save time.
"""

# SPDX-License-Identifier: Apache-2.0
import re
import subprocess
import sys
from dataclasses import replace

import pytest
import yaml

from openweld.io.linuxcnc_config import HAL, ini, write
from openweld.machine import DEFAULT, load_machine
from openweld.sim.linuxcnc import BUILD, available, run
from openweld.sim.native import ROOT

M = load_machine()
DONE = replace(
    M, screw_lead_mm=8, confirmed={k: "2027-01-01 AB" for k in ("axes", "screws", "scanner", "torch", "stops")}
)
JOB = ROOT / "programs/v_groove_100mm.yaml"
DRIVER = BUILD / "src-2.9.9/src/hal/drivers/mesa-hostmot2"
needs_linuxcnc = pytest.mark.skipif(not available(), reason="LinuxCNC is not built")


# ------------------------------------------------------------ configuration
def sections(text):
    out, name = {}, None
    for line in text.splitlines():
        if m := re.match(r"\[(\w+)\]", line):
            name = m[1]
        elif " = " in line and name:
            k, v = line.split(" = ", 1)
            out.setdefault(name, []).append((k, v))
    return out


def test_simulation_and_hardware_share_everything_but_the_driver():
    sim, real = sections(ini(DONE, "x")), sections(ini(DONE, "x", hardware=True))
    assert set(real) - set(sim) == {"HOSTMOT2"}
    for name, rows in sim.items():
        if name == "HAL":
            assert rows[0] == real[name][0] == ("HALFILE", "core.hal") and rows[1] != real[name][1]
        else:
            assert set(rows) <= set(real[name])
    joint = dict(real["JOINT_1"])
    assert float(joint["ENCODER_SCALE"]) == 500  # 4000 counts per turn, 8 mm per turn
    # Home switches: X at the low end, Y and Z at the high end.
    towards = [float(dict(real[f"JOINT_{j}"])["HOME_SEARCH_VEL"]) > 0 for j in range(4)]
    assert towards == [False, True, True, True] and float(joint["HOME"]) == M.axes["Y"].max - 1
    assert float(joint["STEP_SCALE"]) == 400 and float(joint["MAX_LIMIT"]) == pytest.approx(M.axes["Y"].max, abs=0.02)
    assert "OFFSET_AV_RATIO" not in dict(sim["AXIS_X"]) and float(dict(sim["AXIS_Z"])["OFFSET_AV_RATIO"]) == 0.3333


def test_hardware_configuration_needs_measurements(tmp_path):
    with pytest.raises(ValueError, match="screws"):
        write(M, tmp_path, "x", hardware=True)
    assert not list(tmp_path.iterdir())
    assert write(DONE, tmp_path, "x", hardware=True).exists() and (tmp_path / "mesa.hal").exists()


def nets(name):
    lines = [x.split("#")[0].split() for x in (HAL / name).read_text().splitlines()]
    return {x[1] for x in lines if x and x[0] in ("net", "sets")}


def test_both_drivers_connect_the_same_signals():
    shared = {f"{s}-{j}" for s in ("pos-cmd", "pos-fb", "home") for j in range(4)} | {"estop-ok"}
    for name in ("sim.hal", "mesa.hal"):
        assert shared <= nets(name) and shared <= nets("core.hal")
    assert {f"enable-{j}" for j in range(4)} <= nets("mesa.hal")


def card_pins():
    return sorted(set(re.findall(r"hm2_7i95\.0\.([\w.-]+)", (HAL / "mesa.hal").read_text())) - {"read", "write"})


@pytest.mark.skipif(not DRIVER.exists(), reason="LinuxCNC source not present")
def test_card_pin_names_exist_in_the_driver():
    source = "\n".join(p.read_text(errors="replace") for p in DRIVER.glob("*.c"))
    pins = card_pins()
    assert len(pins) > 40
    for pin in pins:
        pattern = "%s." + re.sub(r"\d\d", "%02d", pin)
        assert f'"{pattern}"' in source, pin


STAND_IN = """
import hal, time
c = hal.component("hm2_7i95.0")
for name in open("pins.txt").read().split():
    leaf = name.split(".")[-1]
    if leaf in ("position",) or "input-" in leaf:
        c.newpin(name, hal.HAL_FLOAT if leaf == "position" else hal.HAL_BIT, hal.HAL_OUT)
    elif leaf in ("enable", "control-type") or leaf.startswith("out-"):
        c.newpin(name, hal.HAL_BIT, hal.HAL_IN)
    elif leaf in ("velocity-cmd",):
        c.newpin(name, hal.HAL_FLOAT, hal.HAL_IN)
    else:
        whole = leaf in ("dirsetup", "dirhold", "steplen", "stepspace", "step_type", "timeout_ns", "rate")
        c.newparam(name, hal.HAL_U32 if whole else hal.HAL_FLOAT, hal.HAL_RW)
io = hal.component("iocontrol.0")  # normally provided by LinuxCNC's io program
for name, way in (("emc-enable-in", hal.HAL_IN), ("tool-prepare", hal.HAL_OUT), ("tool-prepared", hal.HAL_IN),
                  ("tool-change", hal.HAL_OUT), ("tool-changed", hal.HAL_IN)):
    io.newpin(name, hal.HAL_BIT, way)
io.ready()
c.ready()
time.sleep(1.5)
# Play the cabinet: which inputs let LinuxCNC out of E-stop, and what the outputs do.
names = {"safe": "04", "trip": "05", "drives": "06"}
good = {"04": 1, "05": 1, "06": 1, "07-not": 1}
log = open("log.txt", "w")
for case in ("ok", "04", "05", "06", "07-not", "ok"):
    for pin, value in good.items():
        c["inmux.00.input-" + pin] = 0 if pin == case else value
    time.sleep(0.2)
    print(case, int(hal.get_value("estop-ok")), int(c["ssr.00.out-00"]), int(c["ssr.00.out-01"]), int(c["ssr.00.out-02"]), file=log, flush=True)
time.sleep(60)
"""


@needs_linuxcnc
def test_card_configuration_loads_with_a_stand_in(tmp_path):
    """Checks syntax, signal types and that nothing is driven twice. It does not check the card."""
    write(DONE, tmp_path, "x", hardware=True)
    (tmp_path / "card.py").write_text(STAND_IN)
    (tmp_path / "pins.txt").write_text("\n".join(card_pins()))
    text = (tmp_path / "mesa.hal").read_text().splitlines()
    kept = [x for x in text if not re.match(r"loadrt (hostmot2|\[HOSTMOT2\])|addf hm2_", x)]
    assert len(text) - len(kept) == 4
    core = (tmp_path / "core.hal").read_text()
    card = f"loadusr -Wn hm2_7i95.0 {sys.executable} card.py\n"
    (tmp_path / "all.hal").write_text("loadrt tpmod\nloadrt homemod\n" + card + core + "\n".join(kept) + "\nshow sig\nshow thread\nstart\nloadusr -w sleep 4\n")
    shell = (BUILD / "run.sh").read_text().replace("linuxcnc gantry.ini", "halrun -i gantry.ini -f all.hal")
    (tmp_path / "run.sh").write_text(shell)
    p = subprocess.run(["bash", tmp_path / "run.sh", tmp_path], capture_output=True, text=True, timeout=60)
    out = p.stdout + p.stderr
    assert p.returncode == 0, out[-2000:]
    order = [x.split()[-1] for x in out.splitlines() if re.match(r"\s+\d+ (motion|ow-seam|pid)", x)]
    assert order[:3] == ["motion-command-handler", "motion-controller", "ow-seam"] and len(order) == 7, out[-1500:]
    # Machine off: brake shut, no "motion healthy", door locked. E-stop clears only if every input agrees.
    seen = [x.split() for x in (tmp_path / "log.txt").read_text().splitlines()]
    assert seen == [["ok", "1", "0", "0", "0"], *([pin, "0", "0", "0", "0"] for pin in ("04", "05", "06", "07-not")), ["ok", "1", "0", "0", "0"]], seen


# --------------------------------------------------------------- real jobs
X0, Y0, _ = yaml.safe_load(JOB.read_text())["work_origin_mm"]


@pytest.fixture
def quick(tmp_path):
    """A 40 mm seam on a machine with fast air moves, to keep the real-time runs short."""
    machine = yaml.safe_load(DEFAULT.read_text())
    for k, v in (("X", 80), ("Y", 80), ("Z", 40)):
        machine["axes"][k].update(speed=v, accel=300)
    machine["park"] = [X0 - 65, Y0 - 5, 125]
    job = yaml.safe_load(JOB.read_text())
    job["seams"][0]["end_mm"] = [40, 0, 0]
    job["machine"] = "m.yaml"
    job["options"] = {"air_speed": 60, "scan_speed": 15, "touch_check": False}
    (tmp_path / "m.yaml").write_text(yaml.safe_dump(machine))
    (tmp_path / "job.yaml").write_text(yaml.safe_dump(job))

    def weld(mode="SIM_ARC", **spec):
        spec = {"passes": 1, "plate": {"y": Y0 + 0.8, "wave_mm": 0.3}, **spec}
        r = run({"job": tmp_path / "job.yaml", "mode": mode, **spec}, 100)
        assert not r["trigger"] and not r["both_relays"] and not r["moving"]
        return r

    return weld


@needs_linuxcnc
def test_two_pass_weld(quick):
    r = quick(passes=2, interpass_wait_s=0.5, options={"touch_check": True}, plate={"y": Y0 + 0.8, "shift": [0.5, -0.3]})
    result = r["result"]
    assert result["success"], result["detail"]
    root, cap = result["seams"][0]["passes"]
    assert root["tracked"] and cap["completed"] and root["speed_mm_s"] == pytest.approx(5, rel=0.05)
    assert root["max_correction_mm"] == pytest.approx([0.5, 0.3], abs=0.06)
    for p in ("root", "cap"):
        assert r["error"][p]["side_max"] < 0.1 and r["error"][p]["height_max"] < 0.1
    assert not r["messages"]


@needs_linuxcnc
def test_weave_keeps_the_travel_speed(quick):
    r = quick(passes=2, interpass_wait_s=0.5, options={"touch_check": False}, weave={"weave_mm": 2.5, "weave_length_mm": 12})
    assert r["result"]["success"], r["result"]["detail"]
    cap = r["result"]["seams"][0]["passes"][1]
    assert cap["speed_mm_s"] == pytest.approx(6, rel=0.05) and abs(cap["arc_balance_a"]) < 1.5
    assert r["error"]["cap"]["side_rms"] < 0.2 and not r["messages"]


@needs_linuxcnc
def test_dry_run(quick):
    r = quick("DRY_RUN")
    assert r["result"]["success"], r["result"]["detail"]
    assert r["arc_log_end"] is None


@needs_linuxcnc
@pytest.mark.parametrize(
    "kind,code,detail",
    [("estop", "ESTOP", ""), ("arc_lost", "ARC_LOST", ""), ("y_stall", "MOTION", "Y_FOLLOWING"),
     ("skew", "MOTION", "Y_"), ("link_lost", "DEVICE", "link"), ("no_arc", "NO_ARC", "")],
)  # fmt: skip
def test_faults(quick, kind, code, detail):
    r = quick(faults=[[kind, 3]])
    result = r["result"]
    assert result["fault"] == code and detail in result["detail"]
    lifted = any(e["event"] == "torch lifted" for e in result["events"])
    assert lifted == (code in ("ARC_LOST", "NO_ARC"))
    if r["arc_log_end"]:
        assert r["arc_log_end"][1] < X0 + 25


@needs_linuxcnc
def test_lost_seam(quick):
    r = quick(plate={"y": Y0 + 0.8, "tacks": []}, faults=[["scanner_dead", -60]])
    assert r["result"]["fault"] == "TRACKING"


@needs_linuxcnc
def test_frozen_program(quick):
    """LinuxCNC stops the motion and the supervisor cuts the arc, each without the program."""
    r = quick(hang_at_mm=8)
    hang = r["hang"]
    assert hang["fault"] == 67 and not hang["trigger"] and hang["arc_for_s"] < 0.36
    assert hang["x"] < X0 + 8 + 2 and not r["result"]["success"]
