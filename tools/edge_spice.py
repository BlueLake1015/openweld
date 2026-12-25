"""Cross-check OW-LAT RC sensitivity with an optional ngspice batch run."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import math
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from tools.production import CELL, OUT, export, signal


def measure(path, delay, fall_offset=0):
    result = subprocess.run(["ngspice", "-n", "-b", path], check=True, capture_output=True, text=True)
    values = []
    for tag in ("rising", "falling"):
        hit = re.search(rf"^{tag}\s+=\s+([0-9.e+-]+)", result.stdout, re.MULTILINE)
        if hit is None:
            raise ValueError(f"no {tag} threshold")
        values.append(round(float(hit[1]) * 1e9, 4))
    if max(abs(values[0] - delay), abs(values[1] - delay - fall_offset)) > 0.01:
        raise ValueError("analytical delay mismatch")
    return values


def split():
    from tools.envelope_trial import delay

    template = (CELL / "OW-LAT/edge-study.cir").read_text()
    with TemporaryDirectory() as d:
        path = Path(d) / "split.cir"
        for driver, up, local, skew, step, *_ in delay():
            if skew:
                continue
            path.write_text(
                template.replace(".param rlat=1000 cload=100p", f".param rlat=330 cload={local}p")
                .replace("Rrx source cable 33", f"Rrx source cable {driver}\nCcable cable 0 {up}p")
                .replace(".tran 0.5n 9u", ".tran 0.05n 9u")
            )
            yield [driver, up, local, step, *measure(path, step), "HOLD"]


def trial(*, alternate=False):
    template = (CELL / "OW-LAT/edge-study.cir").read_text()
    sweep = signal()
    if alternate:
        from tools.electronics_trial import response

        sweep = response()
    with TemporaryDirectory() as d:
        path = Path(d) / "experiment.cir"
        for r, c, skew, delay, *_ in sweep:
            if skew:
                continue
            path.write_text(
                template.replace(".param rlat=1000 cload=100p", f".param rlat={r} cload={c}p")
            )
            # At the highest legacy RC load the 4 us high pulse ends before full charge.
            tau = (33 + r) * c / 1000
            values = measure(path, delay, tau * math.log1p(-math.exp(-4000 / tau)))
            yield [r, c, delay, *values, "HOLD"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--alternate", action="store_true")
    group.add_argument("--split", action="store_true")
    args = p.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    if args.split:
        export(
            out, "split", "driver_ohm upstream_pF local_pF step_ns rising_ns falling_ns release", split()
        )
        raise SystemExit
    export(
        out,
        "spice330" if args.alternate else "spice",
        "series_ohm load_pF step_ns rising_ns falling_ns release",
        trial(alternate=args.alternate),
    )
