"""Bundle the acceptance results into a self-contained offline review page."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from pathlib import Path

from tools.pilot_cabinet import HW, read
from tools.station_trial import OUT, truth


def render():
    def get(file):
        return json.loads((OUT / (file + ".json")).read_text())

    stream = read(OUT / "stream.csv")
    samples = []
    for r in stream[::5] + stream[-1:]:
        samples.append([float(r[k]) for k in ("tick_ms", "x", "y1", "y2", "z", "ack", "phase")])
    data = {
        "cases": get("stream"),
        "curve": get("curve-review"),
        "learning": get("learning"),
        "soak": get("endurance"),
        "trace": samples,
        "truth": [[143 + i, y, z - 1.5] for i in range(4, 91) for y, z in [truth(i, True)]],
        "gates": read(HW / "pilot/validation.csv"),
    }
    return (
        Path(__file__)
        .with_name("station.html")
        .read_text()
        .replace(
            "__DATA__", json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT / "station.html")
    p.parse_args().out.write_text(render())
