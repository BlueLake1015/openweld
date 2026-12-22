"""CAB3 logical low voltage branches. No field connection or protection design."""

# SPDX-License-Identifier: Apache-2.0
from .measurement import Sheet

BANKS = [
    ("AUX1", "24V", ["S1", "PLC1", "XT5"]),
    ("AUX2", "5V", ["CNC1", "XT1", "XT2", "XT3", "XT4"]),
    ("IPCPS", "24V_IPC", ["IPC1"]),
]


def branches():
    for bank, (device, rail, loads) in enumerate(BANKS, 1):
        for index, load in enumerate(loads, 1):
            yield bank, index, device, rail, load, f"XP{bank}{index}"


def build():
    s = Sheet("OW-CAB3")
    s.text(7, 8, "OPENWELD     /     CAB3     +     DC distribution study", 2.7)
    s.text(
        7,
        11,
        "HOLD     Logical ports only. Branch protection, returns, bonding, ratings and connector pins are unresolved.",
        1.55,
    )
    for bank, (source, rail, loads) in enumerate(BANKS, 1):
        x = 14 + (bank - 1) * 52
        s.text(x - 6, 17, f"{rail}   /   {source}", 2)

        def pair(net):
            return [(1, "P", net + "_P"), (2, "R", net + "_R")]

        bus = f"BUS{bank}"
        s.port(f"J{bank}", source, x, 23, pair(bus))
        for index, load in enumerate(loads, 1):
            y = 34 + index * 11
            net = f"XP{bank}{index}"
            s.port(
                f"J{bank}{index}",
                net,
                x,
                y,
                pair(bus) + [(3, "OUT", net + "_P"), (4, "RET", net + "_R")],
            )
            s.port(f"J{bank}{index}0", load, x + 25, y, pair(net))
    s.text(
        8,
        101,
        "XP blocks reserve protection and monitoring interfaces. No internal bridge or device rating is implied.",
    )
    s.text(
        8,
        104,
        "Separate IPC supply. Encoder returns require reconciliation with FB4. Bench boards are outside the field circuits.",
    )
    s.text(
        8,
        107,
        "Site service, drive power, safeguards, welding supply and extraction are excluded. Review only.",
    )
    s.save()


if __name__ == "__main__":
    build()
