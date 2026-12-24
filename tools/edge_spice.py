"""Cross-check OW-LAT RC sensitivity with an optional ngspice batch run."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.production import CELL, OUT, export, signal


def trial():
    template = (CELL / "OW-LAT/edge-study.cir").read_text()
    with TemporaryDirectory() as d:
        path = Path(d) / "experiment.cir"
        for r, c, skew, delay, *_ in signal():
            if skew:
                continue
            path.write_text(
                template.replace(".param rlat=1000 cload=100p", f".param rlat={r} cload={c}p")
            )
            result = subprocess.run(
                ["ngspice", "-n", "-b", path], check=True, capture_output=True, text=True
            )
            values = []
            for tag in ("rising", "falling"):
                hit = re.search(rf"^{tag}\s+=\s+([0-9.e+-]+)", result.stdout, re.MULTILINE)
                if hit is None:
                    raise ValueError(f"no {tag} threshold")
                values.append(round(float(hit[1]) * 1e9, 4))
            if abs(values[0] - delay) > 0.01:
                raise ValueError("analytical rising delay mismatch")
            yield [r, c, delay, *values, "HOLD"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    out = p.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    export(out, "spice", "series_ohm load_pF step_ns rising_ns falling_ns release", trial())
