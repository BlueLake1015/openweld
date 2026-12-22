"""Portable diagnostic dashboard with embedded synthetic data and component bounds."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
from pathlib import Path

from tools.product_audit import BOUNDS, OUT, layout, read


def payload():
    names, groups, boxes = layout()
    parts = []
    for name, g, b in zip(names, groups, boxes, strict=True):
        if name.isdecimal():
            lo, hi = b[:, [0, 2, 1]] * [1, 1, -1]
            parts.append([g, name, *[round(float(x), 3) for x in (*lo[:2], hi[2], *hi[:2], lo[2])]])
    for r in read(OUT / "assembly.csv"):
        parts.append([r["group"], r["ref"], *[float(r[k]) for k in BOUNDS]])
    with gzip.open(OUT.parent / "moving/follow.jsonl.gz", "rt") as f:
        next(f)
        profiles = {row["station"]: row["frames"][2]["height_um"] for row in map(json.loads, f)}
    rows = []
    for row in read(OUT / "residual.csv"):
        i = int(row["station"])
        rows.append({**{k: float(v) for k, v in row.items()}, "profile": profiles[i]})
    return {
        "parts": parts,
        "stations": rows,
        "alarms": read(OUT / "transport.csv"),
        "boards": read(OUT / "boards.csv"),
        "phases": read(OUT / "phases.csv"),
        "assembly": json.loads((OUT / "assembly.json").read_text()),
    }


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    data = json.dumps(payload(), allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    (out / "dashboard.html").write_text(
        Path(__file__).with_name("product.html").read_text().replace("__DATA__", data)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
