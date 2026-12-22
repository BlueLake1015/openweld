"""Offline batch 15 checks. XML fixtures are intentionally synthetic."""

# SPDX-License-Identifier: Apache-2.0
import json

import numpy as np
import pytest
from defusedxml.common import DefusedXmlException

from tools.pilot_cabinet import read
from tools.vendor_inputs import NS, inspect_gsd, intake
from tools.vendor_review import AXES, FIT, OUT


def xml():
    return f"""<ISO15745Profile xmlns="{NS[1:-1]}"><ProfileBody>
    <DeviceIdentity VendorID="0x01B0" DeviceID="800"/>
    <ApplicationProcess><DeviceAccessPointList><DeviceAccessPointItem ID="synthetic" ModuleIdentNumber="0x11" /></DeviceAccessPointList>
    <SubmoduleList><SubmoduleItem ID="example"><IOData>
    <Input><DataItem DataType="OctetString" Length="40"/></Input>
    <Output><DataItem DataType="Unsigned16"/><DataItem DataType="OctetString" Length="38"/></Output>
    </IOData></SubmoduleItem></SubmoduleList></ApplicationProcess></ProfileBody></ISO15745Profile>"""


def test_identity_is_not_approval(tmp_path):
    p = tmp_path / "test.xml"
    p.write_text(xml())
    report = inspect_gsd(p)
    assert report["blocks"] == [
        {"id": "example", "input_bytes": 40, "output_bytes": 40, "same_block_40_each": True}
    ]
    assert not report["configuration_verified"] and not report["machine_release"]
    p.write_text(xml().replace("Unsigned16", "Bit"))
    block = inspect_gsd(p)["blocks"][0]
    assert block["output_bytes"] is None and not block["same_block_40_each"]
    p.write_text(xml().replace('Length="38"', 'Length="39"'))
    assert inspect_gsd(p)["blocks"][0]["output_bytes"] == 41


@pytest.mark.parametrize(
    "old,new",
    [
        ("800", "801"),
        ("0x01B0", "0x01B1"),
        ("800", "-1"),
        ("DeviceProfile", "bad"),
        ("DeviceAccessPointItem", "unknown"),
    ],
)
def test_unrelated_gsd(tmp_path, old, new):
    p = tmp_path / "foreign.xml"
    p.write_text(xml().replace(old, new))
    with pytest.raises(ValueError):
        inspect_gsd(p)


def test_dtd(tmp_path):
    p = tmp_path / "synthetic.xml"
    p.write_text("<!DOCTYPE ISO15745Profile>" + xml())
    with pytest.raises(DefusedXmlException):
        inspect_gsd(p)


def test_attachment(tmp_path):
    data = json.loads((OUT / "request.json").read_text())
    folder = tmp_path / "private"
    folder.mkdir()
    target = folder / "request.json"
    assert len(intake(OUT)["sections"]) == 6
    (folder / "test.xml").write_text(xml())
    data["67_fieldbus"]["gsdml_file"] = "test.xml"
    target.write_text(json.dumps(data))
    report = intake(folder)
    assert report["fieldbus"]["sha256"] == report["sections"]["67_fieldbus"]["files"]["gsdml_file"]
    assert not report["reviewed"] and not report["purchase_authorized"]
    (tmp_path / "no").write_text("outside")
    data["65_geometry"]["torch_step_file"] = "../no"
    target.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="outside"):
        intake(folder)


def test_registration_and_drive_gauge():
    fit = json.loads((FIT / "fit.json").read_text())
    s = fit["scanner"]
    assert s["body_bounds_mm"] == s["former_bounds_mm"]
    assert s["roundtrip"] == 29 and s["physical_solids"] == 9
    assert s["bores_mm"] == [[53.5, 90.5], [153.5, 90.5], [153.5, 162]]
    assert [r[:2] for r in s["positive_intersections"]] == [["field", "S04-sacrificial-pane"]]
    assert fit["drive"]["roundtrip"] == 114
    rows = read(FIT / "D70.csv")
    assert len(rows) == 16
    for axis in AXES:
        d = fit["drive"]["placements"][axis]
        assert min(d["bay_margins_mm"]) >= 4
        points = np.array(
            [[float(r["cabinet_x"]), float(r["cabinet_y"])] for r in rows if r["axis"] == axis]
        )
        assert points.shape == (4, 2) and len(np.unique(points, axis=0)) == 4
        np.testing.assert_allclose(np.ptp(points, axis=0), [22.5, 112])
    assert not fit["machine_release"] and not fit["fabrication_release"]


def test_reject_modified_input(tmp_path):
    from cad.arc_one.vendor_fit import obtain

    (tmp_path / "scanner.zip").write_bytes(b"wrong file")
    with pytest.raises(ValueError, match="unverified"):
        next(obtain(tmp_path, False))


def test_recorder_limits():
    rows = read(OUT / "alias.csv")
    assert len(rows) == 80
    assert all(r["recorded_count"] == "1" for r in rows if r["edges"] == "1")
    assert sum(r["recorded_count"] == "0" for r in rows if r["edges"] == "4") == 18
    assert sum(r["recorded_count"] == "-1" for r in rows if r["edges"] == "3") == 16
    clocks = read(OUT / "clock.csv")
    assert len(clocks) == 10 and all(r["within_latch_sample_rate"] == "False" for r in clocks)
    assert [r["study_code"] for r in clocks if r["within_Mesa_nominal_rate"] == "True"] == [
        "Q4BCX10D01A"
    ]


def test_sites_and_visibility():
    rows = read(OUT / "optics.csv")
    assert [int(r["in_field"]) for r in rows] == [475, 475, 1, 0]
    assert float(rows[-1]["min_range_mm"]) == 116
    assert len(read(OUT / "motion.csv")) == 8
    assert len(read(OUT / "selection.csv")) == 9
    status = read(OUT / "independent.csv")
    assert len(status) == 17 and all(
        r["disposition"] == "UNREVIEWED" and not r["reviewer"] for r in status
    )
