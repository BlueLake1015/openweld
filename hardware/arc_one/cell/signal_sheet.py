"""CAB2 terminal plan for the signal subset, with KiCad net parity checks."""

# SPDX-License-Identifier: Apache-2.0
from tools.terminal_review import schedule

from .measurement import AXES, Sheet


def build():
    s = Sheet("OW-CAB2")
    s.text(7, 8, "OPENWELD     /     CAB2     +     Command and feedback terminal allocation", 2.7)
    s.text(
        7,
        11,
        "HOLD     Signal reservations only. Driver boundary pins are logical. No power, protective circuits or field approval.",
        1.6,
    )
    for i, axis in enumerate(AXES):
        x = 13 + 38 * i
        s.text(x - 5, 16, axis + "     /     Differential pairs", 2)
        for bank, y in enumerate((22, 64)):
            start = 16 * bank + 4 * i
            rows = schedule()[start : start + 4]
            for j in range(3):
                pins = []
                for k, (wire, port, terminal, _, _, signal, end, _) in enumerate(rows):
                    pin = (port.split(".")[1], terminal[-2:], end.split(".")[1] if bank else str(k + 1))[
                        j
                    ]
                    pins.append((pin, signal, wire + "_" + axis + "_" + signal))
                value = (rows[0][1].split(".")[0], rows[0][2][:2], rows[0][-2].split(".")[0])[j]
                s.port(f"J{1 + 6 * i + 3 * bank + j}", value, x, y + j * 12, pins)
    s.text(
        8,
        99,
        "XD positions 01 to 16 reserve command pairs. Check driver compatibility before selecting any intermediate interface.",
    )
    s.text(
        8,
        102,
        "XE positions 01 to 16 reserve A/B only. See OW-FB4 for index, alarm, return and supply boundaries.",
    )
    s.text(
        8,
        105,
        "J references represent port subsets. Use CAB2/terminals.csv for unique physical tags. No bench interfaces connected.",
    )
    s.save()


if __name__ == "__main__":
    build()
