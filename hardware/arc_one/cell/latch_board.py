"""Generate the USB-powered input-only Pico latch carrier for a conditioned fixture."""

# SPDX-License-Identifier: Apache-2.0
from .boards import ROOT, Board


def build(source=False, *, fast=False):
    if fast and source:
        raise ValueError("input carrier only")
    folder = ROOT.parent / "variants" if fast else ROOT
    folder.mkdir(exist_ok=True)
    label = "OW-LAT330" if fast else "OW-LAT"

    b = Board(
        "OW-SIM" if source else label,
        88,
        68,
        [
            (20, 18, "OW-SIM A   /   Synthetic quadrature and Gray tag source   /   USB powered"),
            (
                20,
                25,
                "J1 pin 1 = Pico pin 1. J2 pin 1 = Pico pin 40. GP2 to GP17 outputs only after local test request.",
            ),
            (20, 161, "J3 to J7 mate one to one with OW-LAT only. Remove all other signal sources."),
            (
                20,
                168,
                "3.3 V logic. No field devices, scanner, motor, actuator, or controller connection.",
            ),
        ]
        if source
        else [
            (20, 18, f"{label} A    /    Pico H exposure recorder    /    Passive fixture"),
            (
                20,
                25,
                "J1 pin 1 = Pico pin 1. J2 pin 1 = Pico pin 40. USB power only. All interface pins are inputs.",
            ),
            (
                20,
                161,
                "J3 and J4 accept conditioned quadrature. J5 to J7 require a separate synchronized source.",
            ),
            (
                20,
                168,
                "3.3 V logic only. Shared logic ground. No direct field, encoder or scanner connection.",
            ),
        ],
        directory=folder,
    )
    if fast:
        for name, pads in b.shapes.items():
            if name.startswith("H") and name[1:].isdigit():
                b.shapes[name] = [(x, y, 1.9, 1.9, 1.1) for x, y, *_ in pads]
    b.holes()
    b.domain(81, 167, "GND", "GND")
    labels = [
        "XA",
        "XB",
        "Y1A",
        "Y1B",
        "Y2A",
        "Y2B",
        "ZA",
        "ZB",
        "STROBE",
        "WINDOW",
        "VALID",
        "GRAY0",
        "GRAY1",
        "GRAY2",
        "GRAY3",
        "GRAY4",
    ]
    pads = [4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20, 21, 22]
    clock = 49
    pins = {i: "GND" for i in [3, 8, 13, 18, 23, 28, 33, 38]}
    for i, pad in enumerate(pads):
        pins[pad] = f"GP{i + 2}"
    for i in range(2):
        nets = [pins.get(40 - j if i else 1 + j) for j in range(20)]
        b.add(
            f"J{1 + i}",
            ("PICO LEFT", "PICO RIGHT")[i],
            "H20",
            115 + 17.78 * i,
            clock,
            43 + i * 23,
            18,
            nets,
        )
    for i, (start, count) in enumerate([(3, 5), (8, 5), (13, 5), (18, 3), (18, 3)]):
        right = i == 4
        indices = [40 - p if right else p + 1 for p in range(start - 1, start + count - 1)]
        names = ["GND"] + [labels[pads.index(p)] for p in indices[1:]]
        head = f"J{3 + i}"
        yy = clock + (start - 1) * 2.54
        b.add(
            head,
            ("TEST A", "TEST B", "SYNC", "ID L", "ID H")[i]
            if source
            else ("RX A", "RX B", "SYNC", "ID L", "ID H")[i],
            "H" + str(count),
            161 if right else 87,
            yy,
            93 if right else 16,
            18 + i * 9 if not right else 18,
            names,
            (3.2 if right else -3.2, 0),
        )
        for j, name in enumerate(names):
            b.silk(155.5 if right else 93, yy + 2.54 * j, name, 0.8)
            if j == 0:
                continue
            index = pads.index(indices[j])
            gpio = pins[indices[j]]
            pair = [gpio, name] if right else [name, gpio]
            ref = f"R{index + 1}"
            b.add(
                ref,
                "330R" if fast else "1k",
                "RC",
                (151 if right else 98) if fast else (145 if right else 103),
                yy + 2.54 * j,
                32 + (index % 4) * 20 if fast else 18 + (index % 5) * 20,
                39 + 7 * (index // 4) if fast else 47 + 7 * (index // 5),
                pair,
                (-4 if fast and right else 4, 0),
            )
            b.connect(f"{head}.{j + 1}", ref + (".2" if right else ".1"))
            b.connect(ref + (".1" if right else ".2"), f"J{2 if right else 1}.{start + j}")
    b.silk(124, 44, "USB")
    b.silk(107, 44, "PIN 1")
    b.silk(145, 53, "OW-SIM A" if source else label + " A", 1.3)
    b.silk(145, 57, "TEST OUTPUT" if source else "INPUTS ONLY")
    b.silk(
        124,
        103,
        "OW-LAT ONLY    /    NO FIELD CONNECTION"
        if source
        else "CONDITIONED 3V3 ONLY    /    NO FIELD INPUTS",
    )
    b.save()


if __name__ == "__main__":
    build()
