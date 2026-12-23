"""Decode the passive recorder's last 32 change events. No position or motion output."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import re
import struct
import zlib
from itertools import pairwise
from pathlib import Path

from .edge import COUNT, FAULTS, RATE

AXES = ("X", "Y1", "Y2", "Z")


def fields(line, n):
    values = line.strip().split(",")
    if len(values) != n or any(
        not re.fullmatch("[0-9]{1,10}", v) or int(v) > 0xFFFFFFFF for v in values
    ):
        raise ValueError("invalid trace record")
    return tuple(map(int, values))


def read_trace(lines):
    header = next(lines, "").strip()
    if not header.startswith("OWTRACE1,"):
        raise ValueError("expected OWTRACE1")
    data = fields(header.split(",", 1)[1], 6)
    rate, period, state, frames, total, n = data
    if (
        (rate, period) != (RATE, 20000)
        or state >= len(FAULTS)
        or frames > COUNT
        or n != min(32, total)
        or total < frames
        or (state == 3 and (frames != COUNT or total < 3 * COUNT))
    ):
        raise ValueError("unsupported trace layout")
    crc = zlib.crc32(struct.pack("<6I", *data))
    events = []
    for i in range(n):
        tick, bits = fields(next(lines, ""), 2)
        if (
            bits > 65535
            or (i and (tick <= events[-1][0] or bits == events[-1][1]))
            or (total == n and i == 0 and tick != 0)
        ):
            raise ValueError("invalid change event")
        crc = zlib.crc32(struct.pack("<II", tick, bits), crc)
        events.append((tick, bits))
    end = next(lines, "").strip()
    if not end.startswith("END,") or fields(end[4:], 1) != (crc,):
        raise ValueError("trace checksum mismatch")
    contacts = []
    if FAULTS[state] == "ambiguous" and events:
        # Only attribute an ambiguity to a strobe if it touches the terminal event.
        last = events[-1][0]
        rises = [t for (_, a), (t, b) in pairwise(events) if (b & 256) and not (a & 256)]
        for (_, a), (t, b) in pairwise(events):
            for rise in rises:
                if max(t, rise) == last and abs(t - rise) <= 1:
                    for j, axis in enumerate(AXES):
                        if ((a ^ b) >> (2 * j)) & 3:
                            contacts.append(
                                {
                                    "axis": axis,
                                    "edge_tick": t,
                                    "strobe_tick": rise,
                                    "offset_ns": (t - rise) * 200,
                                }
                            )
    return {
        "machine_release": False,
        "diagnostic_only": True,
        "state": FAULTS[state],
        "captured_frames": frames,
        "events_consumed": total,
        "tail": events,
        "adjacent_edges": contacts,
    }


def parse(stream):
    it = iter(stream)
    report = read_trace(it)
    if any(line.strip() for line in it):
        raise ValueError("unexpected trailing data")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace", type=Path)
    with p.parse_args().trace.open() as f:
        print(json.dumps(parse(f), indent=2))
