"""Read-only OWLAT3 log validation and synthetic moving-pass comparison."""

# SPDX-License-Identifier: Apache-2.0
import re
import struct
import zlib
from dataclasses import dataclass

import numpy as np

RATE = 5_000_000
COUNT = 475
FAULTS = (
    "boot",
    "ready",
    "run",
    "done",
    "sync",
    "time",
    "input",
    "phase",
    "rate",
    "ambiguous",
    "code",
    "width",
    "count",
    "cadence",
    "stall",
    "dma",
    "overrun",
)


@dataclass(frozen=True)
class Capture:
    rows: tuple
    closing_tick: int
    changes: int
    peak_pending_words: int


def numbers(line, count):
    fields = line.strip().split(",")
    if len(fields) != count or not all(re.fullmatch(r"-?[0-9]{1,10}", k) for k in fields):
        raise ValueError("invalid OWLAT3 row")
    return tuple(map(int, fields))


def parse(stream, *, period_ms=2):
    if type(period_ms) != int or period_ms not in (2, 4):
        raise ValueError("unsupported repeat cadence")
    label = "OWLAT3" if period_ms == 2 else "OWLAT3F"
    header = next(stream, "").strip()
    if header.startswith(label + ",FAULT,"):
        code, tick = numbers(header.split(",", 2)[2], 2)
        reason = FAULTS[code] if 0 <= code < len(FAULTS) else "unknown"
        raise ValueError(f"capture rejected ({reason} at sampler tick {tick})")
    if header != f"{label},{RATE},{COUNT}":
        raise ValueError(f"expected {label} header")
    crc = 0
    rows = []
    for i in range(COUNT):
        index, t, tag, *counts = numbers(next(stream, ""), 7)
        if index != i or not 2 <= t < 40 * RATE or not 0 <= tag < 32:
            raise ValueError("invalid index, time or exposure tag")
        previous = rows[-1] if rows else (0, 0, 0, 0, 0, 0)
        dt = t - previous[0]
        if i and tag != (previous[1] + 1) % 32:
            raise ValueError("tag sequence")
        if i % 5 and abs(dt - period_ms * 5000) > 50:
            raise ValueError("burst cadence")
        if i and not i % 5 and not 995000 <= t - rows[i - 5][0] <= 3005000:
            raise ValueError("station cadence")
        if any(abs(a - b) > (dt + 4) // 5 for a, b in zip(counts, previous[2:], strict=True)):
            raise ValueError("impossible displacement")
        crc = zlib.crc32(struct.pack("<IIIiiii", index, t, tag, *counts), crc)
        rows.append((t, tag, *counts))
    trailer = next(stream, "").strip()
    if not trailer.startswith("END,"):
        raise ValueError("missing trailer")
    size, closing, changes, peak, checksum = numbers(trailer[4:], 5)
    if (
        size != COUNT
        or not rows[-1][0] + 100 < closing < 40 * RATE
        or not 3 * COUNT <= changes <= closing
        or not 2 <= peak < 8192
        or any(line.strip() for line in stream)
    ):
        raise ValueError("invalid capture trailer")
    if zlib.crc32(struct.pack("<IIII", size, closing, changes, peak), crc) != checksum:
        raise ValueError("OWLAT3 checksum mismatch")
    return Capture(tuple(rows), closing, changes, peak)


def compare_fixture(stream, path):
    """Fixed synthetic gate 2 ms before the moving fixture. Never infer a physical datum."""
    from .moving import read_pass

    source = read_pass(path)
    data = parse(stream, period_ms=source.period_ms)
    records = source.finish()["observations"]
    start = np.array(records[0]["poses"][0])
    errors = []
    for i, (time, tag, *counts) in enumerate(data.rows):
        row, j = records[i // 5], i % 5
        expected = round((0.002 + row["capture_s"] + source.period_ms * 0.001 * j) * RATE)
        if time != expected or tag != (row["first_id"] + j) % 32:
            raise ValueError(f"unmatched fixture exposure {i}")
        position = start + np.multiply(counts, [0.001, 0.001, -0.001, 0.001])
        residual = abs(position - row["poses"][j])
        if max(residual) > 0.000500001:
            raise ValueError(f"fixture position disagreement {i}")
        errors.append(residual)
    return {
        "machine_release": False,
        "simulation_only": True,
        "pairs": len(errors),
        "peak_quantization_mm": np.max(errors, axis=0).round(7).tolist(),
        "ticks": data.closing_tick,
        "changes": data.changes,
        "model_peak_pending_words": data.peak_pending_words,
    }
