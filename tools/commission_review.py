"""Offline commissioning evidence register and restart-policy tests. No machine authority."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from itertools import product
from pathlib import Path

from tools.pilot_cabinet import HW, read, write
from tools.station_trial import OUT


def restart(state, clear, reset, start):
    """Pure review model. Require both controls low after a fault and between actions."""
    if state not in ("hold", "reset", "release", "armed", "simulating"):
        raise ValueError("unknown state")
    if type(clear) != int or not 0 <= clear < 1024 or type(reset) != bool or type(start) != bool:
        raise ValueError("invalid abstract inputs")
    if clear != 1023 or (reset and start):
        return "hold"
    if state == "hold":
        return "hold" if reset or start else "reset"
    if state == "reset":
        if start:
            return "hold"
        return "release" if reset else "reset"
    if state == "release":
        if start:
            return "hold"
        return "release" if reset else "armed"
    if reset:
        return "hold"
    if state == "armed":
        return "simulating" if start else "armed"
    return state


def policy():
    transitions = 0
    for state, clear, reset, start in product(
        ("hold", "reset", "release", "armed", "simulating"), range(1024), (False, True), (False, True)
    ):
        following = restart(state, clear, reset, start)
        if clear != 1023 and following != "hold":
            raise RuntimeError("missed inhibit")
        if (
            state != "simulating"
            and following == "simulating"
            and (state != "armed" or not start or reset)
        ):
            raise RuntimeError("unintended transition")
        transitions += 1
    for i in range(10):
        state = restart("simulating", 1023 ^ (1 << i), False, True)
        for _ in range(20):
            state = restart(state, 1023, False, True)
            if state != "hold":
                raise RuntimeError("held start")
        for r, s, expected in [
            (False, False, "reset"),
            (True, False, "release"),
            (False, False, "armed"),
            (False, True, "simulating"),
        ]:
            state = restart(state, 1023, r, s)
            if state != expected:
                raise RuntimeError("restart sequence")
    return transitions


def evidence(rows):
    required = {r["id"]: r["status"] for r in read(HW / "pilot/validation.csv")}
    status = {}
    for row in rows:
        key = row["id"]
        if key not in required or key in status:
            raise ValueError("unknown or duplicate evidence record")
        fields = [
            row[k].strip()
            for k in ("equipment_revision", "method", "record_reference", "reviewer", "date_utc")
        ]
        if not any(fields) and not row["result"].strip():
            status[key] = "missing"
        elif not all(fields) or row["result"] not in ("observed", "deviation"):
            raise ValueError("incomplete or invalid evidence record")
        else:
            status[key] = "requires independent review" if row["result"] == "observed" else "deviation"
    if required.keys() != status.keys():
        raise ValueError("missing evidence IDs")
    return {"machine_release": False, "original_states": required, "review": status}


def generate(dest):
    dest.mkdir(exist_ok=True, parents=True)
    gates = read(HW / "pilot/validation.csv")
    functions = read(HW / "cell/functions.csv")
    if len(functions) != 10 or any(r["status"] != "HOLD" for r in functions):
        raise ValueError("review function mapping")
    write(
        dest / "evidence-template.csv",
        [
            "id",
            "scope",
            "required_evidence",
            "equipment_revision",
            "method",
            "record_reference",
            "reviewer",
            "date_utc",
            "result",
        ],
        [[r["id"], r["scope"], r["required_evidence"], *([""] * 6)] for r in gates],
    )
    data = evidence(read(dest / "evidence-template.csv"))
    data["abstract_transitions"] = policy()
    data["abstract_input_bits"] = {str(i): row["id"] for i, row in enumerate(functions)}
    (dest / "commission.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--input", type=Path)
    opt = p.parse_args()
    if opt.input:
        print(json.dumps(evidence(read(opt.input)), indent=2))
    else:
        generate(opt.out)
