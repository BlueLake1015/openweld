"""Portable offline review page. Reads only the public simulated evidence."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from tools.production import OUT, read


def generate(out):
    data = {}
    for folder, names in [
        (
            "production",
            [
                "prisms",
                "components",
                "thermal",
                "signal",
                "post",
                "fasteners",
                "materials",
                "watch",
                "spice",
                "bores",
            ],
        ),
        ("adaptive", ["motion", "exposures", "gain", "layers", "rotary", "external"]),
        ("sourcing", ["requests", "replacement", "drives", "lifecycle"]),
    ]:
        for name in names:
            data[name] = read(OUT.parent / folder / (name + ".csv"))
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    html = Path(__file__).with_name("production.html").read_text()
    out.mkdir(exist_ok=True, parents=True)
    (out / "review.html").write_text(html.replace("__DATA__", payload))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
