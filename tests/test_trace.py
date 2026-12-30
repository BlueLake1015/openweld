"""Commissioning rehearsals only. No physical acceptance records."""

# SPDX-License-Identifier: Apache-2.0
import io
import json
from collections import Counter

import pytest

from openweld.tracking.edge import parse as parse_position
from openweld.tracking.trace import parse
from tools.harness_review import CELL
from tools.pilot_cabinet import ROOT, read
from tools.stop_review import review

OUT = ROOT / "docs/results/commissioning"


def test_diagnostics():
    with (OUT / "ambiguous.owtrace").open() as f:
        r = parse(f)
    assert r["diagnostic_only"] and not r["machine_release"]
    assert r["state"] == "ambiguous" and r["events_consumed"] == 39
    assert len(r["tail"]) == 32 and r["tail"][0][0] == 2250
    assert r["adjacent_edges"] == [
        {"axis": "X", "edge_tick": 10000, "strobe_tick": 10000, "offset_ns": 0}
    ]
    with (OUT / "done.owtrace").open() as f:
        r = parse(f)
    assert r["state"] == "done" and not r["adjacent_edges"] and r["captured_frames"] == 475
    with (OUT / "done.owtrace").open() as f, pytest.raises(ValueError):
        parse_position(f, period_ms=4)


@pytest.mark.parametrize(
    "bad", ["truncated", "extra", "checksum", "frequency", "size", "order", "bits", "broken"]
)
def test_bad_log(bad):
    data = (OUT / "ambiguous.owtrace").read_text()
    text = {
        "truncated": data[:-3],
        "extra": data + "x",
        "checksum": data.replace("2250", "2249"),
        "frequency": data.replace("5000000", "6000000"),
        "size": data.replace(",39,32", ",39,31"),
        "order": data.replace("2500,", "2250,"),
        "bits": data.replace("1695", "65536"),
        "broken": "",
    }
    with pytest.raises(ValueError):
        parse(io.StringIO(text[bad]))


def test_stop_witness():
    data = read(CELL / "example-stop.csv")
    limits = json.loads((CELL / "example-synthetic-only.json").read_text())
    assert review(data, limits, witness_ms=10)["sampled_stop_interval_ms"] == 20
    data[1]["demand"] = "0"
    assert review(data, limits)["sampled_stop_interval_ms"] == 10
    for t in (7.5, 10, False, -1, float("nan")):
        with pytest.raises(ValueError):
            review(data, limits, witness_ms=t)


def test_impossible_trace():
    with pytest.raises(ValueError, match="layout"):
        parse(io.StringIO("OWTRACE1,5000000,20000,3,475,0,0\nEND,0\n"))
