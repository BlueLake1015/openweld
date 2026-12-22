"""CAB2 signal reservations, isolated from bench wiring and unresolved power branches."""

# SPDX-License-Identifier: Apache-2.0
from tools.pilot_cabinet import HW, read, write

CELL = HW / "cell"
DEST = CELL / "CAB2"


def schedule():
    fb = {
        r["equivalent_node"]: r for r in read(CELL / "inspection/reference.csv") if r["group"] == "FB4"
    }
    result = []
    for r in read(CELL / "interfaces.csv"):
        if r["sheet"] not in ("LC-01", "LC-02"):
            continue
        drive = r["sheet"] == "LC-01"
        i = int(r["wire"][-2:]) - 1
        axis = ("X", "Y1", "Y2", "Z")[i // 4]
        group = "XD" if drive else "XE"
        controller = r["from"] if drive else r["to"]
        pin = ("STEP-", "STEP+", "DIR-", "DIR+")[i % 4] if drive else ("A+", "A-", "B+", "B-")[i % 4]
        other = r["to"] if drive else fb[controller]["node"]
        expected = f"CH{i // 4} {pin}" if drive else ("/" if i % 2 else "") + "Q" + pin[0] + str(i // 4)
        if expected != r["function"] or (not drive and fb[controller]["net"] != axis + "_" + pin):
            raise ValueError(r)
        result.append(
            [
                r["wire"],
                controller,
                f"{group}-{i + 1:02}",
                f"{group}-{axis}",
                i % 4 // 2 + 1,
                pin,
                other,
                "HOLD",
            ]
        )
    if len(result) != 32 or any(len({r[j] for r in result}) != 32 for j in (0, 1, 2)):
        raise ValueError("incomplete or duplicated signal schedule")
    return result


def generate():
    DEST.mkdir(exist_ok=True)
    rows = schedule()
    write(
        DEST / "terminals.csv",
        ["wire", "controller", "terminal", "bundle", "pair", "signal", "counterpart", "status"],
        rows,
    )
    write(
        DEST / "bundles.csv",
        ["id", "wires", "study", "qualification"],
        [
            [
                r[3],
                " ".join(a[0] for a in rows if a[3] == r[3]),
                "two differential pairs reserved" if r[3].startswith("XD") else "A/B subset of FB4 only",
                "HOLD - verify signal levels, pair impedance, shield, termination, bend radius, conductor and length",
            ]
            for r in rows[::4]
        ],
    )


if __name__ == "__main__":
    generate()
