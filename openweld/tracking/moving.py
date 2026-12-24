"""Read-only registration of five moving line profiles per encoder station."""

# SPDX-License-Identifier: Apache-2.0
import gzip
import json

import numpy as np

from .adaptive import Burst, Review
from .datum import Datum, in_volume
from .metric import GRID
from .paired import SCHEMA as PAIRED
from .paired import Pairing
from .recorder import fit_axis
from .registration import AXES, bracket
from .shadow import natural

SCHEMA = "openweld.moving.v1"
FULL_FIELD = "openweld.moving.250hz.v1"
WITNESSED = "openweld.moving.250hz.witnessed.v1"
PERIODS = {SCHEMA: 2, FULL_FIELD: 4, WITNESSED: 4, PAIRED: 4}


class MovingReview:
    """A complete scan or follow stream. Every frame carries its own encoder pair."""

    def __init__(self, header, reference=None):
        if header["schema"] not in PERIODS or header["simulation_only"] is not True:
            raise ValueError("expected simulation log")
        self.period_ms = PERIODS[header["schema"]]
        survey = header["survey"]
        self.run_id = survey["run_id"]
        self.serial = survey["serial"]
        self.clock = survey["clock"]
        if not all(isinstance(s, str) and s.strip() for s in (self.run_id, self.serial, self.clock)):
            raise ValueError("missing acquisition identity")
        self.axes = [fit_axis(**survey["gauges"][a]) for a in AXES]
        if any(abs(abs(a.mm_per_count) - 0.001) > 0.000005 for a in self.axes):
            raise ValueError("unsupported resolution")
        if ("datum" in header) != (header["schema"] in (WITNESSED, PAIRED)):
            raise ValueError("datum schema mismatch")
        self.datum = (
            Datum(header["datum"], survey, self.axes, follow=reference is not None)
            if "datum" in header
            else None
        )
        self.pairing = Pairing(header) if header["schema"] == PAIRED else None
        if reference is not None:
            reference.finish()
            if (
                bool(self.pairing) != bool(reference.pairing)
                or reference.period_ms != self.period_ms
                or reference.run_id == self.run_id
                or self.serial != reference.serial
                or self.axes != reference.axes
                or bool(self.datum) != bool(reference.datum)
                or (
                    self.datum
                    and (
                        reference.datum.identity["role"] != "scan"
                        or self.datum.pair != reference.datum.pair
                    )
                )
            ):
                raise ValueError("incompatible reference")
        joint = header.get("joint")
        if self.pairing:
            if joint not in ("groove", "lap", "fillet", "corner"):
                raise ValueError("invalid paired joint")
        elif "joint" in header:
            raise ValueError("unexpected joint field")
        self.review = Review(reference.review if reference else None, kind=joint or "groove")
        self.counter = natural(survey["first_exposure_id"])
        self.sequence = None
        self.failed = False

    def push(self, row):
        if self.failed:
            raise ValueError("closed stream")
        self.failed = True
        i = len(self.review.records)
        ready = natural(row["ready_ns"])
        frames = row["frames"]
        if natural(row["station"]) != i or not isinstance(frames, list) or len(frames) != 5:
            raise ValueError("incomplete or misplaced burst")
        receipts = row.get("receipts")
        if self.pairing:
            if not isinstance(receipts, list) or len(receipts) != 5:
                raise ValueError("missing exposure receipts")
        elif "receipts" in row:
            raise ValueError("unexpected exposure receipts")
        first = natural(frames[0]["capture_ns"])
        if not 0 <= ready - first <= 100_000_000:
            raise ValueError("burst latency")
        positions, profiles = [], []
        previous = None
        for j, frame in enumerate(frames):
            t = natural(frame["capture_ns"])
            if (
                natural(frame["id"]) != self.counter
                or frame["serial"] != self.serial
                or frame["clock"] != self.clock
                or frame["run_id"] != self.run_id
                or frame["valid"] is not True
                or (not self.pairing and t != first + j * self.period_ms * 1_000_000)
            ):
                raise ValueError("exposure identity or cadence")
            before, after = frame["before"], frame["after"]
            pose = bracket(self.axes, self.clock, self.run_id, self.sequence, t, ready, before, after)
            self.sequence = after["sequence"]
            self.counter += 1
            x, y1, y2, z = pose
            if (
                not in_volume(y1, y2, z)
                or (previous and not 0.001 <= x - previous[0] <= 0.005 * self.period_ms + 0.0011)
                or (previous and np.max(np.abs(np.subtract(pose, previous))) > 0.0521)
            ):
                raise ValueError("implausible exposure motion")
            previous = pose
            if self.datum:
                pose = self.datum.correct(pose, frame, ready)
            elif "witness" in frame:
                raise ValueError("unexpected position witness")
            positions.append(pose)
            raw = frame["height_um"]
            if raw is not None and (
                not isinstance(raw, list)
                or len(raw) != GRID.size
                or any(type(v) != int or abs(v) > 32767 for v in raw)
            ):
                raise ValueError("invalid height payload")
            if self.pairing:
                self.pairing.verify(frame, receipts[j])
            profiles.append(None if raw is None else np.asarray(raw) * 0.001)
        x, y1, y2, z = positions[0]
        y = (y1 + y2) / 2
        offsets = tuple(((a + b) / 2 - y, c - z) for _, a, b, c in positions)
        result = self.review.push(Burst(i, first / 1e9, ready / 1e9, x, y, z, tuple(profiles), offsets))
        result.update(first_id=self.counter - 5, span_mm=positions[-1][0] - x, poses=positions)
        self.failed = False
        return result

    def finish(self):
        if self.failed:
            raise ValueError("rejected stream")
        result = self.review.finish()
        if self.datum:
            result["datum"] = self.datum.report()
        if self.pairing:
            result["timing"] = self.pairing.report()
        return result


def read_pass(path, reference=None):
    """Each gzip JSONL contains one header and 95 bursts. Reject truncated or extra rows."""
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        receiver = MovingReview(json.loads(stream.readline()), reference)
        for line in stream:
            receiver.push(json.loads(line))
        receiver.finish()
        return receiver
