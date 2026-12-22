"""RP2040 OWLAT3 software regressions. No external pins or USB."""

# SPDX-License-Identifier: Apache-2.0
import io
import json
import subprocess

import pytest

from openweld.tracking.edge import compare_fixture, parse
from tools.edge_trial import OUT, ROOT, SOURCE, build, trial
from tools.pilot_cabinet import read


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    path = tmp_path_factory.mktemp("edge") / "recorder"
    build(path)
    return path


def test_input_map():
    pins = {(r["ref"], r["pin"]): r["net"] for r in read(ROOT / "hardware/arc_one/cell/OW-LAT/pins.csv")}
    names = [
        "XA",
        "XB",
        "Y1A",
        "Y1B",
        "Y2A",
        "Y2B",
        "ZA",
        "ZB",
        "STROBE",
        "WINDOW",
        "VALID",
        "GRAY0",
        "GRAY1",
        "GRAY2",
        "GRAY3",
        "GRAY4",
    ]
    for i, net in enumerate(names):
        assert {pins[f"R{i + 1}", p] for p in ("1", "2")} == {net, f"GP{i + 2}"}


def test_pio_counterexamples(exe):
    result = json.loads((OUT / "summary.json").read_text())
    assert result["legacy"] == {"correct": 22, "phase fault": 24, "wrong": 34}
    assert result["reference_cases"] == 80 and result["sweep_cases"] == 6400
    assert result["machine_release"] is False
    rows = read(OUT / "comparison.csv")
    assert len(rows) == 80 and all(r["new_count"] == r["edges"] for r in rows)
    assert len(trial(exe, "sweep").splitlines()) == 6401
    assert trial(exe, "sustained") == (OUT / "sustained.csv").read_text()
    fast, negative = read(OUT / "sustained.csv")
    assert [int(fast[k]) for k in ("x", "y1", "y2", "z")] == [100000, -100000, 100000, -100000]
    assert negative["spacing_ns"] == "30" and negative["x"] == "0"


def test_pressure(exe):
    assert trial(exe, "backlog") == (OUT / "backlog.csv").read_text()
    rows = read(OUT / "backlog.csv")
    assert len(rows) == 6
    for r in rows:
        if int(r["service_ticks"]) > int(r["sample_ticks_per_event"]):
            assert r["state"] == "overrun"
        else:
            assert r["state"] == "partial" and r["decoded_x"] == "20000"
    for line in trial(exe, "transport").splitlines():
        with pytest.raises(ValueError, match="capture rejected"):
            parse(io.StringIO(line))


def test_cadence_boundaries(exe):
    # A complete 475-exposure transaction, including tag wrap and station limits.
    def raw(interval, spacing, extra=False):
        low = 512 | 1024
        events = [(0, 0), (10, low)]
        for i in range(475 + int(extra)):
            n = i % 32
            word = low | ((n ^ (n >> 1)) << 11)
            t = 500 + i // 5 * spacing + i % 5 * interval
            if i:
                events.append((t - 2, word))
            events.extend([(t, word | 256), (t + 100, word)])
        events.append((t + 101, word & ~512))
        s = "".join(f"{t} {v}\n" for t, v in events)
        # Exercise DMA accounting on the full replay separately. Events-only test
        # input bypasses the ring, so its trailer has no peak measurement.
        return trial(exe, "events", s)

    # A maximum station gap repeated 94 times also violates the 40 second whole-pass cap.
    assert raw(9950, 995000).startswith("OWLAT3,5000000,475\n")
    assert raw(10050, 2000000).startswith("OWLAT3,5000000,475\n")
    for interval, spacing in [(9949, 1200000), (10051, 1200000), (10000, 994999), (10000, 3005001)]:
        assert raw(interval, spacing).startswith("OWLAT3,FAULT,13,")
    assert raw(10000, 3005000).startswith("OWLAT3,FAULT,5,")
    assert raw(10000, 1200000, extra=True).startswith("OWLAT3,FAULT,12,")


@pytest.mark.parametrize("name", ["scan", "follow"])
def test_complete_capture(name):
    path = OUT / (name + ".owlat3")
    with path.open() as stream:
        result = compare_fixture(stream, SOURCE / (name + ".jsonl.gz"))
    assert result == json.loads((OUT / "summary.json").read_text())["passes"][name]
    assert result["pairs"] == 475 and max(result["peak_quantization_mm"]) <= 0.0005
    with path.open() as stream:
        cap = parse(stream)
    assert cap.changes > 20 * 4096 and cap.rows[-1][1] == 30


@pytest.mark.parametrize(
    "bad",
    ["cut", "old", "extra", "tick", "tag", "index", "count", "edited", "fault", "crc", "close", "peak"],
)
def test_invalid_capture(bad):
    lines = (OUT / "follow.owlat3").read_text().splitlines()
    if bad == "cut":
        lines.pop()
    elif bad == "old":
        lines[0] = "OWLAT2,100000,475"
    elif bad == "extra":
        lines.append(lines[-1])
    elif bad == "fault":
        lines[0] = "OWLAT3,FAULT,14,100"
    else:
        n = -1 if bad in ("crc", "close", "peak") else 3
        fields = lines[n].split(",")
        col, value = {
            "tick": (1, "0"),
            "tag": (2, "20"),
            "index": (0, "1"),
            "count": (4, "999999"),
            "edited": (3, "15"),
            "crc": (5, "1"),
            "close": (2, "0"),
            "peak": (4, "8192"),
        }[bad]
        fields[col] = value
        lines[n] = ",".join(fields)
    with pytest.raises(ValueError, match="checksum" if bad == "edited" else None):
        parse(io.StringIO("\n".join(lines) + "\n"))


def test_late_fault_suppresses_output(exe):
    rows = read(OUT / "faults.csv")
    assert len(rows) == 20
    assert {r["reason"] for r in rows} >= {
        "rate",
        "ambiguous",
        "input",
        "cadence",
        "overrun",
        "stall",
        "dma",
        "time",
    }
    assert trial(exe, "events", "0 0\n10 1536\n20 1539\n30 0\n40 1536\n") == "OWLAT3,FAULT,7,20\n"
    with pytest.raises(subprocess.CalledProcessError):
        trial(exe, "replay", "0 123\n")


def test_staggered_load(exe):
    assert trial(exe, "staggered") == (OUT / "staggered.csv").read_text()
    rows = read(OUT / "staggered.csv")
    assert len(rows) == 7
    for row in rows:
        if int(row["service_cycles"]) <= 1250:
            assert row["events"] == "91667" and row["state"] == "partial"
            assert [int(row[k]) for k in ("x", "y1", "y2", "z")] == [25000, 25000, -25000, 16667]
        else:
            assert row["state"] == "overrun" and int(row["events"]) < 91667


def test_wrong_pass_has_valid_crc_but_unmatched_positions():
    with (
        (OUT / "follow.owlat3").open() as stream,
        pytest.raises(ValueError, match="position disagreement"),
    ):
        compare_fixture(stream, SOURCE / "scan.jsonl.gz")
