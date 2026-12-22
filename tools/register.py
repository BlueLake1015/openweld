"""Review a complete local JSONL file of paired cloud, exposure and encoder bracket records."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
from pathlib import Path

from openweld.tracking.registration import Registration
from openweld.tracking.shadow import Shadow, read_baseline


def register(records, reference=None):
    header = json.loads(next(records))
    if header["schema"] != "openweld.brackets.v1":
        raise ValueError("unsupported format")
    reg = Registration(header["survey"])
    receiver = Shadow(header["config"], reg.run_id, reference)
    for line in records:
        r = json.loads(line)
        cloud = r["cloud"]
        witness = reg.witness(cloud, r["exposure"], r["before"], r["after"])
        receiver.feed("cloud", cloud, r["received_ns"])
        receiver.feed("witness", witness, r["received_ns"])
    reg.finish()
    result = receiver.finish()
    if reference:
        result["baseline_run_id"] = reference["run_id"]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--out", required=True, type=Path)
    opt = p.parse_args()
    with (gzip.open if opt.input.suffix == ".gz" else open)(opt.input, "rt") as f:
        result = register(f, read_baseline(opt.baseline) if opt.baseline else None)
    with opt.out.open("x") as f:
        json.dump(result, f, allow_nan=False)
