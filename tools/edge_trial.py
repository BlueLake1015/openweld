"""Replay passive OWLAT3 captures and compare the earlier alias counterexamples."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import hashlib
import io
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from openweld.tracking.edge import FAULTS, compare_fixture, parse
from tools.burst_recorder import ROOT, SOURCE, points, write
from tools.pilot_cabinet import read

OUT = ROOT / "docs/results/encoder"
FIRMWARE = ROOT / "firmware/latch"


def build(exe, *, full_field=False, watch=False):
    source_hash = hashlib.sha256((FIRMWARE / "changes.pio").read_bytes()).hexdigest()
    if f"// SHA256 {source_hash}\n" not in (FIRMWARE / "changes_program.h").read_text():
        raise ValueError("stale PIO program")
    subprocess.run(
        [
            "cc",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O2",
            "-std=c11",
            *(["-DOW_FULL_FIELD"] if full_field else []),
            *(["-DOW_WATCH"] if watch else []),
            FIRMWARE / "edge_trial.c",
            "-o",
            exe,
        ],
        check=True,
    )


def trial(exe, mode, raw=""):
    return subprocess.run(
        [exe, mode], input=raw, capture_output=True, text=True, timeout=30, check=True
    ).stdout


def compare(exe):
    rows = []
    old = read(OUT.parent / "encoder/alias.csv")
    new = csv.DictReader(io.StringIO(trial(exe, "compare")))
    for a, b in zip(old, new, strict=True):
        if (
            a["edges"] != b["edges"]
            or a["phase_offset_ns"] != b["phase_offset_ns"]
            or a["spacing_ns"] != "1038"
            or b["count"] != a["expected_count"]
        ):
            raise ValueError("alias comparison")
        result = (
            "phase fault"
            if a["state"] == "phase fault"
            else "correct"
            if a["recorded_count"] == b["count"]
            else "wrong"
        )
        rows.append([a["edges"], a["phase_offset_ns"], a["recorded_count"], result, b["count"]])
    return rows


def faults(exe):
    gate = 512
    strobe = 256
    valid = 1024
    low = gate | valid
    first = [(0, 0), (20, low)]
    shot = [*first, (100, low | strobe)]
    fall = [*shot, (300, low)]
    cases = {
        "held gate": ([(0, low)], "sync"),
        "stale timestamp": (first + [(20, low | 1)], "time"),
        "lost valid": (first + [(100, gate)], "input"),
        "two bit jump": (first + [(100, low | 3)], "phase"),
        "fast adjacent edges": (first + [(55, low | 1), (59, low | 3)], "rate"),
        "coincident": (first + [(100, low | 1 | strobe)], "ambiguous"),
        "one tick before": (first + [(99, low | 1), (100, low | 1 | strobe)], "ambiguous"),
        "one tick after": (shot + [(101, low | 1 | strobe)], "ambiguous"),
        "bad code": (fall + [(10100, low | strobe)], "code"),
        "tag changes high": (shot + [(140, low | strobe | 2048)], "code"),
        "short pulse": (shot + [(199, low)], "width"),
        "long pulse": (shot + [(50101, low)], "width"),
        "missing exposures": (fall + [(310, valid)], "count"),
        "early repeat": (fall + [(500, low | 2048), (10049, low | strobe | 2048)], "cadence"),
        "late repeat": (fall + [(500, low | 2048), (10151, low | strobe | 2048)], "cadence"),
        "open gate timeout": (first + [(20 + 40 * 5000000, valid)], "time"),
    }
    results = []

    def record(label, expected, raw):
        cols = raw.strip().split(",")
        if len(cols) != 4 or cols[:2] != ["OWLAT3", "FAULT"] or int(cols[2]) != FAULTS.index(expected):
            raise ValueError((label, raw[:100]))
        results.append([label, expected, cols[2], cols[3]])

    for label, (events, expected) in cases.items():
        # A new window after a bad event must never reopen the same log.
        raw = "".join(f"{t} {word}\n" for t, word in events + [(202000000, 0), (202000010, low)])
        record(label, expected, trial(exe, "events", raw))
    for fault, line in zip(
        ("overrun", "stall", "dma", "time"), trial(exe, "transport").splitlines(), strict=True
    ):
        record("transport " + fault, fault, line)
    return results


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as d:
        exe = Path(d) / "trial"
        build(exe)
        rows = compare(exe)
        write(
            out / "comparison.csv", ["edges", "offset_ns", "old_count", "old_result", "new_count"], rows
        )
        grid = list(csv.DictReader(io.StringIO(trial(exe, "sweep"))))
        if len(grid) != 6400 or any(r["x"] != r["expected_x"] for r in grid):
            raise ValueError("sampling sweep")
        (out / "sustained.csv").write_text(trial(exe, "sustained"))
        (out / "staggered.csv").write_text(trial(exe, "staggered"))
        backlog = trial(exe, "backlog")
        (out / "backlog.csv").write_text(backlog)
        failures = faults(exe)
        write(out / "faults.csv", ["case", "reason", "code", "sampler_tick"], failures)
        report = {
            "machine_release": False,
            "simulation_only": True,
            "sample_ns": 200,
            "edge_spacing_ns": 1038,
            "reference_cases": len(rows),
            "legacy": {k: sum(r[3] == k for r in rows) for k in ("correct", "phase fault", "wrong")},
            "sweep_cases": len(grid),
            "faults": len(failures),
            "passes": {},
        }
        for name in ("scan", "follow"):
            target = points(name)
            raw = "".join(
                " ".join(map(str, [tag, tick * 50, *pos])) + "\n" for tag, *pos, tick in target
            )
            capture = trial(exe, "replay", raw)
            expected = tuple((tick * 50, tag, *pos) for tag, *pos, tick in target)
            if parse(io.StringIO(capture)).rows != expected:
                raise ValueError("replay discrepancy")
            report["passes"][name] = compare_fixture(io.StringIO(capture), SOURCE / (name + ".jsonl.gz"))
            (out / (name + ".owlat3")).write_text(capture)
        (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
        data = {
            "summary": report,
            "cases": read(out / "comparison.csv"),
            "pressure": read(out / "staggered.csv"),
        }
        html = Path(__file__).with_name("edge.html").read_text()
        payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
        (out / "inspect.html").write_text(html.replace("__DATA__", payload))
        print(report)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument(
        "--log", type=Path, help="check one recorded OWLAT3 file instead of generating fixtures"
    )
    p.add_argument("--full-field", action="store_true", help="require an OWLAT3F 4 ms log")
    opt = p.parse_args()
    if opt.full_field and not opt.log:
        p.error("--full-field requires --log. Generate the 250 Hz study with tools.field_trial.")
    if opt.log:
        with opt.log.open() as f:
            data = parse(f, period_ms=4 if opt.full_field else 2)
        print(
            json.dumps(
                {
                    "machine_release": False,
                    "structural_check_only": True,
                    "exposures": len(data.rows),
                    "closing_tick": data.closing_tick,
                    "peak_pending_words": data.peak_pending_words,
                }
            )
        )
    else:
        generate(opt.out)
