"""Non-actuating scanner and private evidence checks. No supplier data required."""

# SPDX-License-Identifier: Apache-2.0
import gzip
import io
import json
from datetime import date

import pytest

from openweld.tracking.edge import compare_fixture, parse
from openweld.tracking.moving import MovingReview, read_pass
from tools.edge_trial import build, trial
from tools.field_trial import OUT, limits
from tools.moving_scan import header
from tools.pilot_cabinet import ROOT, read, write
from tools.supplier_review import CPUS, assess, initialize, template, words
from tools.vendor_inputs import NS

TODAY = date(2026, 12, 23)


def test_scan_rate():
    rates = list(limits())
    assert [r[2] for r in rates[::2]] == [337, 447, 664, 1293, 2457, 4444, 7518]
    assert rates[0][-1] is False and rates[1][-1] is True and rates[2][-1] is False
    assert rates[1][6] == 1034 and rates[1][7] == 32.768
    with pytest.raises(ValueError):
        header(False, 3)


@pytest.mark.parametrize("name", ["scan", "follow"])
def test_full_field(name):
    p = OUT / (name + ".jsonl.gz")
    data = (OUT / (name + ".owlat3f")).read_text()
    assert compare_fixture(io.StringIO(data), p)["pairs"] == 475
    with pytest.raises(ValueError, match="header"):
        parse(io.StringIO(data))
    with pytest.raises(ValueError, match="cadence"):
        parse(io.StringIO(data.replace("OWLAT3F", "OWLAT3")))
    with (
        (OUT.parent / "encoder" / (name + ".owlat3")).open() as f,
        pytest.raises(ValueError, match="header"),
    ):
        parse(f, period_ms=4)


def test_modes_are_distinct():
    ref = read_pass(OUT / "scan.jsonl.gz")
    assert ref.period_ms == 4
    with pytest.raises(ValueError, match="incompatible"):
        MovingReview(header(True), ref)
    with gzip.open(OUT / "follow.jsonl.gz", "rt") as f:
        receiver = MovingReview(json.loads(next(f)), ref)
        row = json.loads(next(f))
    row["frames"][1]["capture_ns"] -= 2000000
    with pytest.raises(ValueError, match="cadence"):
        receiver.push(row)
    with pytest.raises(ValueError, match="closed"):
        receiver.push(row)
    runs = read(OUT / "controller.csv")
    assert len(runs) == 20 and sum(r["fault"] == "0" for r in runs) == 4
    assert all(r["fault"] != "0" for r in runs if r["case"] not in ("normal", "jitter"))
    assert sum(r["result"] == "ambiguous" for r in read(OUT / "drift.csv")) == 104


def test_recorder_cadence(tmp_path):
    exe = tmp_path / "edge"
    build(exe, full_field=True)
    for interval, code in [(10000, 13), (19949, 13), (19950, 12), (20050, 12), (20051, 13)]:
        word = 512 + 1024
        events = [
            (0, 0),
            (20, word),
            (100, word + 256),
            (300, word),
            (500, word + 2048),
            (100 + interval, word + 2048 + 256),
            (300 + interval, word + 2048),
            (400 + interval, 1024),
        ]
        output = trial(exe, "events", "".join(f"{t} {v}\n" for t, v in events))
        assert output.startswith(f"OWLAT3F,FAULT,{code},")


@pytest.fixture
def pack(tmp_path):
    d = tmp_path / "private"
    initialize(d)
    return d


def save(d, request):
    (d / "request.json").write_text(json.dumps(request))
    return assess(d, TODAY)


def test_blank(pack):
    with pytest.raises(FileExistsError):
        initialize(pack)
    r = assess(pack, TODAY)
    assert not r["machine_release"] and not r["purchase_authorized"]
    assert list(r["phases"]) == list(range(142, 151))
    assert sum(len(v["missing"]) for v in r["phases"].values()) == 56
    assert len(r["phases"][149]["unsigned_or_incomplete"]) == 17
    assert r["phases"][150]["missing_quotes"] == 89


@pytest.mark.parametrize(
    "group,key,bad",
    [
        ("65_geometry", "scanner_variant", "LLT3002-25/BL"),
        ("65_geometry", "coupling_order_id", "44,0350,8686"),
        ("67_fieldbus", "module_order_id", "4.044.017"),
        ("142_optics", "profile_points", "1024"),
        ("146_controller", "cpu_order_id", "OTHER"),
        ("145_mapping", "input_bytes", "39"),
        ("145_mapping", "byte_order", "other"),
        ("69_facility", "jurisdiction", " "),
        ("69_facility", "facility_single_line_file", "../outside"),
    ],
)
def test_bad_request(pack, group, key, bad):
    request = template()
    request[group][key] = bad
    with pytest.raises(ValueError):
        save(pack, request)


def test_timing_intake(pack):
    req = template()
    opt = req["142_optics"]
    opt.update(evaluated_rows="1088", repeat_ms="2")
    with pytest.raises(ValueError, match="rate"):
        save(pack, req)
    opt.update(repeat_ms="4")
    assert save(pack, req)["phases"][142]["row_margin_us"] == 1034


def gsd():
    return f"""<ISO15745Profile xmlns="{NS[1:-1]}"><ProfileBody>
    <DeviceIdentity VendorID="0x1B0" DeviceID="800"/><ApplicationProcess>
    <DeviceAccessPointList><DeviceAccessPointItem ID="dap"><UseableModules>
    <ModuleItemRef ModuleItemTarget="m"/></UseableModules></DeviceAccessPointItem></DeviceAccessPointList>
    <ModuleList><ModuleItem ID="m"><VirtualSubmoduleList><VirtualSubmoduleItem ID="block">
    <IOData><Input><DataItem DataType="OctetString" Length="40"/></Input>
    <Output><DataItem DataType="OctetString" Length="40"/></Output></IOData></VirtualSubmoduleItem>
    </VirtualSubmoduleList></ModuleItem></ModuleList></ApplicationProcess></ProfileBody></ISO15745Profile>"""


def test_controller_package(pack):
    req = template()
    req["67_fieldbus"].update(
        module_order_id="4.044.016",
        module_firmware="example",
        gsdml_file="test.xml",
        access_point="dap",
        image_and_word_order="standard-40-little",
        known_states_file="states.csv",
        controller_export_file="cpu.xml",
    )
    req["145_mapping"].update(
        module_id="m", io_block_id="block", input_bytes="40", output_bytes="40", byte_order="little"
    )
    req["146_controller"].update(cpu_order_id=CPUS[1])
    (pack / "cpu.xml").write_text(f'<item order="{CPUS[1]}"/>')
    (pack / "test.xml").write_text(gsd())
    with (pack / "states.csv").open("a") as f:
        f.write("a," + "00" * 40 + ",0,0\nb," + "00" * 8 + "d204c801" + "00" * 28 + ",1234,456\n")
    result = save(pack, req)
    assert result["phases"][145]["matched_states"] == 2
    assert result["phases"][145]["release"] == "HOLD" and not result["independent_review_verified"]
    assert result["phases"][146]["project"] == "CPU identifier only"
    with pytest.raises(ValueError, match="known states"):
        words(read(pack / "states.csv"), "big")
    with pytest.raises(ValueError, match="known states"):
        words(read(pack / "states.csv")[:1], "little")
    (pack / "cpu.xml").write_text(f'<item order="{CPUS[0]}"/>')
    with pytest.raises(ValueError, match="controller order"):
        save(pack, req)
    (pack / "cpu.xml").write_text(f'<item order="{CPUS[1]}"/>')
    for wrong in [
        gsd().replace('Target="m"', 'Target="other"'),
        gsd().replace('Length="40"', 'Length="36"'),
        gsd().replace('ID="dap"', 'ID="wrong"'),
    ]:
        (pack / "test.xml").write_text(wrong)
        with pytest.raises(ValueError):
            save(pack, req)


def test_motion(pack):
    req = template()
    req["68_motion"]["lead_survey_file"] = "lead.csv"
    with (pack / "lead.csv").open("a") as f:
        f.write("X,40,-40,0\nY1,80,-80,0\nY2,80,-80,0\nZ,40,-40,0\n")
    assert save(pack, req)["phases"][147]["leads"] == {"X": 4, "Y1": 8, "Y2": 8, "Z": 4}
    p = pack / "lead.csv"
    p.write_text(p.read_text().replace("Y2,80,-80", "Y2,40,-40"))
    with pytest.raises(ValueError, match="tandem"):
        assess(pack, TODAY)


def test_quote_scope(pack):
    p = pack / "quotes.csv"
    q = read(p)
    q[0].update(supplier="demo", quote_ref="demo", net_eur_each="100", valid_until="2026-01-02")
    write(p, q[0].keys(), [r.values() for r in q])
    assert assess(pack, TODAY)["phases"][150]["expired_quotes"] == 1
    q[0]["part"] = "changed"
    write(p, q[0].keys(), [r.values() for r in q])
    with pytest.raises(ValueError, match="definition changed"):
        assess(pack, TODAY)


def test_coupling_and_controller():
    data = read(ROOT / "cad/arc_one/coupling/envelopes.csv")
    assert [int(r["gap_flange_mm"]) + int(r["gap_torch_mm"]) for r in data] == [0, 30, 30]
    assert all(r["release"] == "HOLD" for r in data)
    assert json.loads((OUT / "plc.json").read_text())["remaining_WHD_mm"] == [140, 10, 65]
