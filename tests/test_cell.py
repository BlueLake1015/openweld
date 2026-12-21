"""Connect the CAD/board deliverables to the actual pilot pin and calibration tables."""

import csv
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
CELL = ROOT / "hardware/arc_one/cell"


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def netmap(name):
    result = {}
    for r in rows(CELL / name / "pins.csv"):
        p = f"{r['ref']}.{r['pin']}"
        assert p not in result
        result[p] = r["net"]
    return result


@pytest.mark.parametrize("name", ["OW-SUP", "OW-RX4"])
def test_layout_reports(name):
    d = CELL / name
    assert "Errors 0  Warnings 0" in (d / "erc.rpt").read_text()
    report = (d / "drc.rpt").read_text()
    for msg in ("DRC violations", "unconnected pads", "Footprint errors"):
        assert f"Found 0 {msg}" in report
    with ZipFile(d / "review-plots.zip") as archive:
        assert archive.testzip() is None
        assert {".gtl", ".gbl", ".g1", ".g2", ".gto", ".gts", ".gbs", ".gtp", ".gm1", ".drl"} <= {
            Path(n).suffix for n in archive.namelist()
        }


def test_pico_and_wis():
    p = netmap("OW-SUP")
    source = (ROOT / "firmware/weld_supervisor/weld_supervisor.ino").read_text()
    mapping = {int(gp): sig for sig, gp in re.findall(r"constexpr uint8_t (\w+) = (\d+);", source)}
    assert len(mapping) == 19
    pico = {
        2: 4,
        3: 5,
        4: 6,
        5: 7,
        6: 9,
        7: 10,
        8: 11,
        9: 12,
        10: 14,
        11: 15,
        12: 16,
        13: 17,
        14: 19,
        15: 20,
        16: 21,
        17: 22,
        26: 31,
        27: 32,
        28: 34,
    }
    for gp, pin in pico.items():
        assert p[f"J3.{pin}" if pin <= 20 else f"J4.{41 - pin}"] == mapping[gp]
    for pin in (3, 8, 13, 18, 23, 28, 33, 38):
        assert p[f"J3.{pin}" if pin <= 20 else f"J4.{41 - pin}"] == "GND"
    for r in rows(CELL.parent / "pilot/monitor/harness.csv"):
        assert p[r["monitor"]] == {"GND_A": "GND", "GND_B": "GND", "3V3": "V33"}.get(r["net"], r["net"])
    parts = {v["ref"]: v["value"] for v in rows(CELL / "OW-SUP/parts.csv")}
    for k in (1, 2):
        assert parts[f"R{k}"] == "DNP"
        assert p[f"R{k}.2"] == f"K{k}_DRV"
        assert p[f"R{k}.1"] == p[f"J5.{1 + k}"] != p[f"R{k}.2"]
    for i, net in enumerate(("ADC_V", "ADC_HALL_5V", "ADC_I")):
        top, low = f"R{3 + 2 * i}", f"R{4 + 2 * i}"
        assert (parts[top], parts[low], parts[f"C{i + 1}"]) == ("10k", "15k", "100n")
        assert p[f"J{8 + i}.1"] == p[top + ".2"]
        assert p[top + ".1"] == p[low + ".1"] == p[f"C{i + 1}.1"] == net
        assert p[low + ".2"] == p[f"C{i + 1}.2"] == "GND"


def test_rx4():
    p = netmap("OW-RX4")
    assert [p["J9.1"], p["J9.2"], p["J10.1"], p["J10.2"]] == ["L3V3", "LGND", "F5V", "FGND"]
    for ch in range(1, 5):
        nets = [p[f"U{ch}.{i}"] for i in range(1, 17)]
        assert nets[:6] == ["L3V3", "LGND", f"RX{ch}", "LGND", "LGND", "LGND"]
        assert nets[7:9] == ["LGND", "FGND"] and nets[14:] == ["FGND", "F5V"]
        assert all(nets[i - 1].startswith("unconnected-") for i in (7, 10, 11, 14))
        assert nets[11] == p[f"J{ch}.2"] == p[f"R{ch + 4}.2"] == f"F{ch}_A"
        assert nets[12] == p[f"J{ch}.1"] == p[f"R{ch + 4}.1"] == f"F{ch}_B"
        assert p[f"R{ch}.1"] == p[f"J{ch + 4}.1"] == f"OUT{ch}"
        assert p[f"R{ch}.2"] == nets[2]
        assert [p[f"C{ch * 2 - 1}.{i}"] for i in (1, 2)] == ["L3V3", "LGND"]
        assert [p[f"C{ch * 2}.{i}"] for i in (1, 2)] == ["F5V", "FGND"]


def test_bench(tmp_path):
    d = ROOT / "firmware/supervisor_bench"
    core = ROOT / "firmware/weld_supervisor/src"
    tool = tmp_path / "host"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Werror",
            "-Wall",
            "-Wextra",
            "-I",
            core,
            d / "test.cpp",
            core / "wis_core.cpp",
            "-o",
            tool,
        ],
        check=True,
    )
    subprocess.run([tool], check=True)
    assert not re.search(r"gpio_put|GPIO_OUT|gpio_set_mask|pwm_set", (d / "main.cpp").read_text())


def test_cad_reports():
    d = ROOT / "cad/arc_one/cell"
    record = json.loads((d / "fit.json").read_text())
    assert record["roundtrip_solids"] == record["source_solids"] + record["additional_solids"] == 1293
    for key in ("cabinet_conflicts", "additional_conflicts", "original_conflicts"):
        assert not record[key]
    assert set(record["variants"]) == {"30", "60"}
    for study in record["variants"].values():
        assert not study["static_conflicts"] and not study["swept_box_candidates"]
    with ZipFile(d / "OpenWeld-cell.step.zip") as z:
        assert z.namelist() == ["OpenWeld-cell.step"] and z.testzip() is None
