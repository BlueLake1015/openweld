"""Cross-check cabinet design data, both isolation boundaries and the homing hold."""

import json
import xml.etree.ElementTree as ET

import pytest

from tools.pilot_cabinet import CONFIG, HW, OUT, PILOT, audit, pages, read, render

ISO = PILOT / "outputs"


def test_repeated_y_is_a_hold():
    config = CONFIG.read_text()
    report = audit(config)
    assert report == json.loads((OUT / "configuration-audit.json").read_text())
    assert report["effective"]["Y"] == ["!io7.in"] and len(report["holds"]) == 2
    revised = []
    for line in config.splitlines():
        if line.startswith("M574 Y1"):
            if "io6" in line:
                revised.append('M574 Y1 P"!io6.in+!io7.in" S1')
        else:
            revised.append(line)
    candidate = audit("\n".join(revised))
    assert candidate["effective"]["Y"] == ["!io6.in", "!io7.in"] and not candidate["holds"]
    with pytest.raises(ValueError):
        audit("M584 X0.2")


def test_drawings_and_schedule_agree():
    diagram = pages()
    actual = read(OUT / "schedule.csv")
    expected = []
    for i, (name, subtitle, rows) in enumerate(diagram, 1):
        assert (
            render(i, (name, subtitle, rows), len(diagram)) + "\n"
            == (OUT / f"EC-{i:02}.svg").read_text()
        )
        expected.extend([[f"W{i}{j:02}", name, *entry] for j, entry in enumerate(rows, 1)])
    assert [list(r.values()) for r in actual] == expected
    assert len({r["id"] for r in actual}) == len(actual) == 71
    assert all(r["status"] == "BENCH" for r in actual if "OW-ISO" in str(r))
    assert [r["status"] for r in actual if "IO_1_OUT" in r["signal"]] == ["BLOCKED"]
    duet = {f"C1 {r['ref']}.{r['pin']}": r["net"] for r in read(OUT / "duet-connectors.csv")}
    for r in actual:
        if r["from"].startswith("C1 J"):
            assert duet[r["from"]] == r["signal"]
    fb = read(HW / "electrical/feedback.csv")
    assert all(
        any(
            row["signal"] == ch["signal"] and row["to"] == f"FB-{ch['board']} {ch['field']}"
            for row in actual
        )
        for ch in fb
    )


def test_two_floating_test_loads():
    data = ET.parse(ISO / "nets.xml")
    nets = {
        n.attrib["name"].lstrip("/"): {
            a.attrib["ref"] + "." + a.attrib["pin"] for a in n.findall("node")
        }
        for n in data.findall(".//net")
    }
    for k, ch in enumerate("AB", 1):
        assert nets[ch + "1"] == {f"U{k}.4", f"J{k + 1}.1"}
        assert nets[ch + "2"] == {f"U{k}.3", f"J{k + 1}.2"}
        assert nets[f"SINK_{ch}"] == {f"U{k}.2", f"Q{k}.3"}
        assert nets[f"ANODE_{ch}"] == {f"U{k}.1", f"R{3 * k}.2"}
        assert nets[f"GATE_{ch}"] == {f"Q{k}.1", f"Q{k + 2}.3", f"R{3 * k - 1}.2"}
        assert nets[f"REQ_{ch}"] == {f"J1.{k + 1}", f"R{3 * k - 1}.1", f"R{3 * k - 2}.1", f"Q{5 - k}.1"}
    assert "Found 0 DRC violations" in (ISO / "drc.rpt").read_text()
    assert "Errors 0  Warnings 0" in (ISO / "erc.rpt").read_text()


def test_open_shunt_is_hazardous_in_dc_model():
    d = json.loads((ISO / "dc-study.json").read_text())
    assert len(d) == 28
    assert len({(r["fixture_V"], r["request_A"], r["request_B"]) for r in d if not r["Q3_open"]}) == 27
    for row in d:
        a, b = row["request_A"], row["request_B"]
        if row["Q3_open"]:
            assert a == b == "1" and row["model_LED_A_mA"] > 5
        else:
            assert (row["model_LED_A_mA"] >= 5) == (a == "1" and b != "1")
            assert (row["model_LED_B_mA"] >= 5) == (b == "1" and a != "1")
