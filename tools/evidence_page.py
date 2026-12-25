"""Publish a self-contained results page using the saved public score tables."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from tools.production import OUT, read

SOURCE = OUT.parent / "evidence"


def page():
    data = {k: read(SOURCE / (k + ".csv")) for k in ("junction", "texture", "bounds")}
    text = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    return Path(__file__).with_name("evidence.html").read_text().replace("__DATA__", text)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=SOURCE)
    out = p.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    (out / "review.html").write_text(page())
