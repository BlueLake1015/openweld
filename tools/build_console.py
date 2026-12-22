"""Generate an offline, read-only simulation and commissioning review."""

import csv
import gzip
import json
from pathlib import Path

from openweld.tracking.metric import KINDS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/results/metric"


def build():
    with (ROOT / "hardware/arc_one/pilot/validation.csv").open() as f:
        checks = list(csv.DictReader(f))
    jobs = {k: json.loads((OUT / (k + "-review.json")).read_text()) for k in KINDS}
    faults = json.loads((OUT.parent / "feedback/axis-trials.json").read_text())
    with gzip.open(OUT.parent / "shadow/follow.json.gz", "rt") as f:
        paired = json.load(f)
    paired.pop("follow")
    jobs["paired"] = paired
    results = json.loads((OUT.parent / "shadow/results.json").read_text())
    payload = json.dumps(
        {"jobs": jobs, "checks": checks, "faults": faults, "paired": results["follow"]["diagnostics"]},
        allow_nan=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
    return Path(__file__).with_name("console_template.html").read_text().replace("__DATA__", payload)


if __name__ == "__main__":
    (OUT / "console.html").write_text(build())
