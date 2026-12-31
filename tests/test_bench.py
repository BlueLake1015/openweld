"""Integration boundaries for the unpowered development cell."""

import configparser
import io
import json
import threading
import time
from urllib.request import urlopen
from zipfile import ZipFile

import pytest

from openweld.cli import main
from openweld.tracking.shadow import read_baseline
from tools.hal_events import generate
from tools.table import ROOT

OUT = ROOT / "docs/results/bench"
SHADOW = OUT.parent / "shadow"


def test_machine_configuration():
    c = configparser.ConfigParser()
    c.read(ROOT / "motion/bench/gantry.ini")
    assert c["KINS"]["KINEMATICS"] == "trivkins coordinates=xyyz kinstype=BOTH"
    assert [int(c[f"JOINT_{i}"]["HOME_SEQUENCE"]) for i in range(4)] == [1, -2, -2, 0]
    assert [int(c[f"JOINT_{i}"]["MAX_LIMIT"]) for i in range(4)] == [380, 580, 580, 245]
    log = (OUT / "gantry.log").read_text()
    assert "Homed (1, 1, 1, 1)" in log and "STATUS=0" in log
    assert "0x0000005F  ow-shadow.acknowledged" in (OUT / "normal.log").read_text()
    assert "0x0000001E  ow-shadow.fault-code" in (OUT / "skew.log").read_text()
    assert "arrivals[95]" in generate()


def test_scanner_callback_patch(tmp_path):
    import shutil
    import subprocess

    directory = ROOT / "integrations/scancontrol"
    rel = "third_party/scancontrol/micro_epsilon_scancontrol_driver/src/driver.cpp"
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / rel, target)
    subprocess.run(["git", "apply", directory / "registered.patch"], cwd=tmp_path, check=True)
    cpp = target.read_text()
    start = cpp.index("int ScanControlDriver::Profile2PointCloud()")
    end = cpp.index("/* Retrieve the current value", start)
    (tmp_path / "methods.inc").write_text(cpp[start:end])
    subprocess.run(
        ["c++", "-std=c++17", "-I", tmp_path, directory / "fixture.cpp", "-o", tmp_path / "verify"],
        check=True,
    )
    subprocess.run([tmp_path / "verify"], check=True)
