"""Inject acquisition failures upstream of the in-memory LinuxCNC and IEC simulation."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path

from tools.coupled import coupled, scan
from tools.pilot_cabinet import ROOT, write


def inject(row, case):
    f = row["frames"][2]
    if case == "clock":
        f["clock"] = "other"
    elif case == "alarm":
        f["before"]["alarms"] = 1
    elif case == "unwitnessed":
        f["after"]["valid"] = False
    elif case == "serial":
        f["serial"] = "other"
    elif case == "duplicate":
        f["id"] -= 1
    elif case == "strobe":
        f["capture_ns"] += 1000
    elif case == "deadline":
        row["ready_ns"] = row["frames"][0]["capture_ns"] + 100000001
    elif case == "partial":
        row["frames"].pop()
    else:
        raise ValueError(case)


def generate(out):
    ref, _ = scan()
    results = []
    for i, case in enumerate(
        ("clock", "alarm", "unwitnessed", "serial", "duplicate", "strobe", "deadline", "partial")
    ):
        for index in (24, 74, 91):

            def perturb(row, at=index, kind=case):
                if row["station"] == at:
                    inject(row, kind)

            result, trace = coupled("normal", big=bool(i % 2), reference=ref, perturb=perturb)
            if (
                result["fault"] != 3
                or not result["rejection"]
                or result["frames"] != index
                or trace[-1][6] != 90
            ):
                raise ValueError((case, index, result))
            results.append(
                [
                    case,
                    index,
                    int(i % 2),
                    result["rejection"],
                    result["elapsed_ms"],
                    result["fault"],
                    trace[-1][6],
                ]
            )
    out.mkdir(exist_ok=True, parents=True)
    write(
        out / "transport.csv",
        ["case", "burst", "big_endian", "reason", "elapsed_ms", "iec_fault", "final_phase"],
        results,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=ROOT / "docs/results/product")
    generate(p.parse_args().out)
