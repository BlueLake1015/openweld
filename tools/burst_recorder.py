"""Feed quantized moving scans through the OWLAT2 passive recorder state machine."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from openweld.tracking.moving import read_pass
from tools.coupled import OUT, ROOT
from tools.moving_scan import OUT as SOURCE
from tools.pilot_cabinet import write


def points(name, source=SOURCE):
    receiver = read_pass(source / (name + ".jsonl.gz"))
    records = receiver.finish()["observations"]
    start = np.array(records[0]["poses"][0])
    rows = []
    for r in records:
        for j, p in enumerate(r["poses"]):
            pos = np.rint((np.array(p) - start) * [1000, 1000, -1000, 1000]).astype(int)
            rows.append(
                [
                    (r["first_id"] + j) % 32,
                    *pos,
                    200 + round(1e5 * r["capture_s"]) + 100 * receiver.period_ms * j,
                ]
            )
    return rows


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    results = []
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d) / "capture"
        subprocess.run(
            [
                "cc",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-O2",
                "-DOW_MOVING_CAPTURE",
                ROOT / "firmware/latch/trial.c",
                "-o",
                exe,
            ],
            check=True,
        )
        for name in ("scan", "follow"):
            for case in ("normal", "tag", "cadence", "gap"):
                rows = points(name)
                if case == "tag":
                    rows[370][0] ^= 1
                if case == "cadence":
                    rows[372][-1] += 5
                if case == "gap":
                    rows[370][-1] += 60000
                rc = subprocess.run(
                    [exe],
                    check=False,
                    input="".join(" ".join(map(str, row)) + "\n" for row in rows),
                    text=True,
                    capture_output=True,
                    timeout=10,
                )
                lines = rc.stdout.splitlines()
                if case == "normal":
                    if rc.returncode or lines[0] != "OWLAT2,100000,475" or lines[-1] != "END,475":
                        raise ValueError(("incomplete recorder", rc.returncode, rc.stderr, lines[:1]))
                    for i, (text, row) in enumerate(zip(lines[1:-1], rows, strict=True)):
                        if list(map(int, text.split(","))) != [i, row[-1], *row[:-1]]:
                            raise ValueError("count mismatch")
                    (out / (name + ".owlat2")).write_text(rc.stdout)
                elif (
                    rc.returncode != 3
                    or len(lines) != 1
                    or not lines[0].startswith("OWLAT2,FAULT," + ("6" if case == "tag" else "8") + ",")
                ):
                    raise ValueError((case, rc))
                results.append([name, case, lines[0]])
    write(out / "capture.csv", ["stream", "case", "record"], results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
