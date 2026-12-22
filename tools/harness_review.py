"""Offline comparison of complete connectivity exports for detached signal harness studies."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from tools.pilot_cabinet import HW, read, write

CELL = HW / "cell"
OUT = CELL / "inspection"


def networks():
    groups = {"FB4": {}, "B22": {}, "PD2": {}}

    def add(group, pin, net):
        if not pin or not net or pin in groups[group]:
            raise ValueError("repeated or blank terminal")
        groups[group][pin] = net

    for r in read(CELL / "OW-FB4/pins.csv"):
        terminal = (r["device"] if r["device"].startswith("CNC1") else r["ref"]) + "." + r["pin"]
        add("FB4", terminal, r["net"])
    for r in read(CELL / "OW-SIM/harness.csv"):
        # Each cable is separate from the carrier PCBs, including its return.
        key = r["bundle"] + "/" + r["signal"]
        add("B22", "SIM " + r["source_SIM"], key)
        add("B22", "LAT " + r["destination_LAT"], key)
    for r in read(CELL / "OW-PD2/harness.csv"):
        for terminal in (r["source"], r["destination"]):
            add("PD2", terminal, r["reference"])
    if [len(v) for v in groups.values()] != [128, 42, 120]:
        raise ValueError("incomplete harness schedule")
    return groups


def audit(rows):
    expected = networks()
    actual = {k: {} for k in expected}
    instruments = set()
    for r in rows:
        k, pin = r["group"], r["terminal"]
        if k not in actual or pin not in expected[k] or pin in actual[k]:
            raise ValueError("unrecognized or repeated terminal")
        net = r["observed_cluster"].strip()
        if not net or not r["record"].strip():
            raise ValueError("missing observation or evidence ID")
        instruments.add(r["record"])
        actual[k][pin] = net
    findings = []
    checks = 0
    for k, nets in expected.items():
        if set(nets) != set(actual[k]):
            raise ValueError("missing terminal")
        for a, b in combinations(nets, 2):
            checks += 1
            should_join = nets[a] == nets[b]
            seen_join = actual[k][a] == actual[k][b]
            if should_join != seen_join:
                findings.append([k, a, b, "open" if should_join else "unexpected join"])
    return {
        "machine_release": False,
        "records": sorted(instruments),
        "comparisons": checks,
        "findings": findings,
    }


def templates():
    OUT.mkdir(exist_ok=True)
    bynet = defaultdict(list)
    blank = []
    for group, nets in networks().items():
        for pin, net in nets.items():
            bynet[group, net].append(pin)
            blank.append([group, pin, "", ""])
    rows = []
    for (group, net), pins in bynet.items():
        if net.startswith("unconnected-"):
            rows.append([group, net, pins[0], "ISOLATED", "HOLD"])
        else:
            if len(pins) < 2:
                raise ValueError("unresolved net")
            for end in pins[1:]:
                rows.append([group, net, pins[0], end, "DUMMY ONLY" if group == "PD2" else "HOLD"])
    write(OUT / "reference.csv", ["group", "net", "node", "equivalent_node", "status"], rows)
    write(OUT / "observations.csv", ["group", "terminal", "observed_cluster", "record"], blank)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path)
    opt = p.parse_args()
    if opt.input:
        report = audit(read(opt.input))
        print(json.dumps(report, indent=2))
        raise SystemExit(int(bool(report["findings"])))
    templates()
