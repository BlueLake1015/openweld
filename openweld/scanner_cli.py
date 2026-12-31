"""`openweld scanner`: check the laser scanner, record raw frames and look at recordings."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import sys
import time
from collections import Counter

import numpy as np

from .io.scancontrol import Decoder, ScanControl, ScannerError, ScanSettings, fake_library, load_recording


def _limits(job_path):
    """Joint and scanner window from a job, or the defaults."""
    if not job_path:
        return None, {}
    from .job import load_job

    job, machine = load_job(job_path)
    return job.wps.groove, {"half_width_mm": machine.scanner.half_width_mm, "half_range_mm": machine.scanner.half_range_mm}


class _Summary:
    def __init__(self, joint):
        self.joint, self.fits, self.rejected = joint, [], Counter()
        self.quality, self.times = [], []

    def add(self, profile, stats) -> None:
        self.times.append(profile.capture_s)
        self.quality.append((stats.missing, stats.saturated, stats.glare, stats.late_s))
        if self.joint is None:
            return
        from .tracking.groove import NoGroove, detect

        try:
            f = detect(profile.y_mm, profile.z_mm, self.joint)
            self.fits.append((f.y_mm, f.z_mm, f.tilt, f.width_mm))
        except NoGroove as e:
            self.rejected[str(e)] += 1

    def show(self, stats) -> bool:
        s = stats
        print(f"{s.received} frames, {s.delivered} used, {s.lost} lost, {s.damaged} damaged, {s.out_of_order} out of order")
        if len(self.times) < 2:
            print("PROBLEM: no usable frames")
            return False
        missing, full, glare, late = np.mean(self.quality, axis=0)
        rate = (len(self.times) - 1) / (self.times[-1] - self.times[0])
        print(f"{rate:.1f} frames per second. Delay above the fastest frame: {late * 1000:.1f} ms on average, {s.worst_late_s * 1000:.1f} ms at most")
        print(f"Points without a value: {missing:.0%}. At full brightness: {full:.0%}. Dropped as glare: {glare:.0%}")
        problems = []
        if s.lost + s.damaged > 0.02 * s.received:
            problems.append("more than 2 % of the frames are lost or damaged, check cable and network")
        if full > 0.1:
            problems.append("many points are at full brightness, shorten the exposure")
        elif missing > 0.5:
            problems.append("more than half of the line is missing. Check the distance (85 mm) and lengthen the exposure")
        if self.joint is not None:
            if self.fits:
                y, z, tilt, width = np.array(self.fits).T
                print(f"Groove found in {len(y)} of {len(self.times)} frames: y {np.median(y):.2f} mm (spread {y.std():.3f}), "
                      f"plate z {np.median(z):.2f} mm (spread {z.std():.3f}), tilt {np.median(tilt):.3f}, width {np.median(width):.2f} mm")  # fmt: skip
            if len(self.fits) < 0.9 * len(self.times):
                why = self.rejected.most_common(1)
                problems.append(f"groove missing in {len(self.times) - len(self.fits)} frames ({why[0][0] if why else ''})")
        for p in problems:
            print(f"PROBLEM: {p}")
        return not problems


def _settings(a) -> ScanSettings:
    try:
        return ScanSettings(rate_hz=a.rate, exposure_ms=a.exposure, laser=a.laser)
    except ValueError as e:
        raise SystemExit(f"ERROR: {e}") from None


def _live(a, record=None) -> int:
    joint, limits = _limits(a.job)
    summary = _Summary(joint)
    print("The laser line switches on now." if not a.fake else "Simulated scanner.", flush=True)
    try:
        with ScanControl(_settings(a), serial=a.serial, library=fake_library() if a.fake else None, **limits) as s:
            print(f"{s.model}, serial number {s.serial}")
            if record:
                s.record(record)
            end = time.monotonic() + a.seconds
            while time.monotonic() < end:
                time.sleep(0.02)
                for p in s.poll():
                    summary.add(p, s.stats)
            ok = summary.show(s.stats)
    except (ScannerError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    if record:
        print(f"Stored in {record}")
    return 0 if ok else 2


def cmd_check(a) -> int:
    return _live(a)


def cmd_record(a) -> int:
    return _live(a, a.file)


def cmd_replay(a) -> int:
    joint, limits = _limits(a.job)
    try:
        r = load_recording(a.file)
    except (ScannerError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"{r.model}, serial number {r.serial}, {r.settings.rate_hz:g} Hz, {r.settings.exposure_ms:g} ms exposure")
    if not r.complete:
        print("The file ends in the middle of a frame. Everything before it is used.")
    decoder, summary = Decoder(r.settings, **limits), _Summary(joint)
    for t, raw in r.frames:
        p = decoder.feed(t, raw)
        if p is not None:
            summary.add(p, decoder.stats)
    return 0 if summary.show(decoder.stats) else 2


def add_scanner(sub) -> None:
    top = sub.add_parser("scanner", help="check the laser scanner, record and replay raw frames")
    actions = top.add_subparsers(dest="scanner_cmd", required=True)
    for name, fn, text in (("check", cmd_check, "connect and judge the picture"), ("record", cmd_record, "also store every raw frame")):
        p = actions.add_parser(name, help=text)
        if name == "record":
            p.add_argument("file")
        p.add_argument("--seconds", type=float, default=5.0)
        p.add_argument("--exposure", type=float, default=ScanSettings.exposure_ms, metavar="MS")
        p.add_argument("--rate", type=float, default=ScanSettings.rate_hz, metavar="HZ")
        p.add_argument("--laser", choices=["full", "reduced"], default="full")
        p.add_argument("--serial", default="", help="needed if several scanners are connected")
        p.add_argument("--job", help="also look for the groove of this job")
        p.add_argument("--fake", action="store_true", help="simulated scanner")
        p.set_defaults(fn=fn)
    p = actions.add_parser("replay", help="judge a recording")
    p.add_argument("file")
    p.add_argument("--job", help="also look for the groove of this job")
    p.set_defaults(fn=cmd_replay)
