"""Portable, data-only view of the commissioning rehearsals."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from tools.pilot_cabinet import read
from tools.trace_trial import OUT


def generate(out):
    data = {
        name: read(OUT / (name + ".csv"))
        for name in ("profiles", "bias", "timing", "repeated", "phases", "stops", "clearance")
    }
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    out.mkdir(exist_ok=True, parents=True)
    (out / "review.html").write_text(
        Path(__file__).with_name("commission.html").read_text().replace("__DATA__", payload)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
