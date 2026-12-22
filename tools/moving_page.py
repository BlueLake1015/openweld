"""Embed the two saved scans, controller record and assembly evidence in a local viewer."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
from pathlib import Path

from openweld.tracking.moving import read_pass
from tools.buildup import CAD
from tools.moving_scan import OUT
from tools.pilot_cabinet import read


def payload(source):
    data = {}
    ref = None
    for name in ("scan", "follow"):
        path = source / (name + ".jsonl.gz")
        ref = read_pass(path, ref)
        records = ref.finish()["observations"]
        with gzip.open(path, "rt") as f:
            next(f)
            data[name] = [
                {
                    "x": r["x_mm"],
                    "point": [round(v, 7) for v in r["target"]] if r["target"] else None,
                    "score": round(r["score"], 4),
                    "id": r["first_id"],
                    "start": round(r["capture_s"] * 1000, 1),
                    "ready": round(r["ready_s"] * 1000),
                    "poses": [[round(v, 6) for v in p] for p in r["poses"]],
                    "raw": [frame["height_um"] for frame in json.loads(line)["frames"]],
                }
                for r, line in zip(records, f, strict=True)
            ]
    data["trace"] = [
        [float(r[k]) for k in ("tick_ms", "x", "y1", "y2", "z", "bursts", "phase")]
        for r in read(source / "motion.csv")
    ]
    data["runs"] = json.loads((source / "runs.json").read_text())
    data["solids"] = json.loads((CAD.parent / "buildup/solids.json").read_text())
    plans = json.loads((source / "clearance.json").read_text())
    data["plans"] = {k: {s: plans[k][s] for s in ("low", "high")} for k in ("updated", "raised")}
    return data


def generate(out, source=OUT):
    out.mkdir(exist_ok=True, parents=True)
    raw = json.dumps(payload(source), separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    html = Path(__file__).with_name("moving.html").read_text().replace("__DATA__", raw)
    (out / "inspect.html").write_text(html)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--source", type=Path, default=OUT)
    args = p.parse_args()
    generate(args.out, args.source)
