"""Driver for the Micro-Epsilon scanCONTROL LLT30x0-25 laser line scanner.

It uses the maker's C library `libmescan`. A callback stores each frame with its
arrival time. `poll` turns the stored frames into profiles and never waits.

Profile coordinates: y runs along the laser line, z is up, and z = 0 lies 85 mm
below the scanner window. Points without a usable reflection are NaN.

Byte layout and registers: linLLT interface documentation 1.0.0, chapter 3.2, and
operation manual part B for scanCONTROL 30xx.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ctypes as ct
import ctypes.util
import fcntl
import json
import os
import queue
import struct
import subprocess
import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .base import Clock, RealClock
from .gantry import Profile, ProfileScanner

POINT_BYTES = 8  # reflection width, intensity and threshold, then position and distance
STAMP_BYTES = 16  # the timestamp replaces the last two points
SCALE, OFFSET = 0.001, 85.0  # mm per count and mm at mid range, for the 25 mm models
FULL_SCALE = 1023  # brightest value a point can have
WRAP_S = 128.0  # the scanner clock starts again after this time
RANGE_25 = 4000  # scanCONTROL30xx_25 in the maker's list of types


class ScannerError(RuntimeError):
    """The scanner is missing, is the wrong model, or was disconnected."""


@dataclass(frozen=True)
class ScanSettings:
    """Written to the scanner at every start. The filter limits are guesses until tested on steel."""

    rate_hz: float = 25.0
    exposure_ms: float = 0.5
    auto_exposure: bool = False  # arc light would steer it, so it is off
    auto_limits_ms: tuple[float, float] = (0.05, 2.0)
    points: int = 512  # about 0.05 mm apart
    laser: str = "full"  # or "reduced"
    sensitivity: int = 2  # 0 lowest to 4 highest, factory setting 2
    peak_threshold: int = 128  # 0 to 1023. Higher ignores more background light
    region: tuple[float, float, float, float] | None = None  # x start, z start, x size, z size in % of the sensor
    mirror_y: bool = False  # true if the scanner is mounted turned round
    min_intensity: int = 30
    max_width_px: int = 60  # a wider reflection is glare
    saturated_width_px: int = 20  # limit for points at full brightness

    def __post_init__(self):
        period = 1000 / self.rate_hz if self.rate_hz > 0 else 0
        checks = {
            "rate_hz and exposure_ms: both exposure and pause must be 0.04 to 40.9 ms": (
                0.04 <= self.exposure_ms <= 40.9 and 0.04 <= period - self.exposure_ms <= 40.9
            ),
            "auto_limits_ms: expected 0.01 <= low < high <= 40.9": 0.01 <= self.auto_limits_ms[0] < self.auto_limits_ms[1] <= 40.9,
            "points: use 256, 512, 1024 or 2048": self.points in (256, 512, 1024, 2048),
            "laser: use full or reduced": self.laser in ("full", "reduced"),
            "sensitivity: use 0 to 4": self.sensitivity in range(5),
            "peak_threshold: use 0 to 1023": 0 <= self.peak_threshold <= FULL_SCALE,
            "region: must lie inside 0 to 100 %": self.region is None
            or (min(self.region) >= 0 and min(self.region[2:]) > 0 and all(self.region[i] + self.region[i + 2] <= 100 for i in (0, 1))),
        }
        for text, ok in checks.items():
            if not ok:
                raise ValueError(f"scanner settings, {text}")

    def registers(self) -> list[tuple[str, int, int, int]]:
        """Name, address, value, and the bits that must read back the same."""
        exposure = round(self.exposure_ms * 1000)
        idle = round(1e6 / self.rate_hz) - exposure
        low, high = (round(v * 100) for v in self.auto_limits_ms)
        time_bits = 0xFFFF
        out = [
            ("trigger", 0xF0F00830, 0, 0x02000000),  # free running
            # Calibrated mm, strongest of several reflections, no flipping.
            ("processing", 0xF0F00804, 0x20F, 0xFFF),
            ("filter", 0xF0F00818, 0, 0x7F),  # raw points, no resampling
            ("exposure limits", 0xF0F00834, high << 12 | low, 0xFFFFFF),
            ("exposure", 0xF0F0081C, self.auto_exposure << 24 | _time(exposure), 1 << 24 | time_bits),
            ("pause", 0xF0F00800, _time(idle), time_bits),
            ("threshold", 0xF0F00810, 0xC00 | self.peak_threshold, 0x1000FFF),
            ("sensor", 0xF0B02100, self.sensitivity << 3, 0xC000003F),  # no second region, no HDR
        ]
        if self.region:
            x0, z0, w, h = (int(v / 100 * 65535) for v in self.region)
            out += [("region z", 0xF0B02008, z0 << 16 | h, 0), ("region x", 0xF0B0200C, x0 << 16 | w, 0)]
        out.append(("region", 0xF0F00880, 0x800 if self.region else 0, 0xFFF))
        out.append(("laser", 0xF0F00824, {"full": 2, "reduced": 1}[self.laser], 0x803))
        return out


def _time(us: int) -> int:
    return us % 10 << 12 | us // 10


class ExposureClock:
    """Converts exposure times of the scanner to this computer's clock.

    Transport can only add delay, so the fastest frames show the true difference
    between the clocks. That difference may grow by 0.6 ms per second, more than any
    crystal or time server causes, so one fast frame does not count for ever.

    The shortest transport delay itself cannot be seen here. It belongs in the
    machine file as `clock_offset_s`.
    """

    GROWTH = 600e-6
    SETTLE = 10  # frames before the result is used

    def __init__(self):
        self.offset = None
        self.last = 0.0
        self.frames = 0

    def lateness(self, closed: float, arrival: float) -> float:
        """Seconds this frame took longer than the fastest ones."""
        if self.offset is None:
            self.offset, self.last = arrival - closed, arrival
        self.offset += self.GROWTH * max(arrival - self.last, 0.0)
        self.last = max(self.last, arrival)
        self.frames += 1
        late = (arrival - closed - self.offset + WRAP_S / 2) % WRAP_S - WRAP_S / 2
        self.offset += min(late, 0.0)
        return max(late, 0.0)

    @property
    def settled(self) -> bool:
        return self.frames >= self.SETTLE


@dataclass
class Stats:
    received: int = 0
    delivered: int = 0
    damaged: int = 0  # wrong size or not profile data
    lost: int = 0  # missing numbers in the scanner's frame counter, overflow included
    out_of_order: int = 0
    overflow: int = 0  # dropped while nobody polled, normal during untracked passes
    late_s: float = 0.0  # last frame against the fastest one
    worst_late_s: float = 0.0
    missing: float = 0.0  # share of points in the last frame
    saturated: float = 0.0
    glare: float = 0.0


def _stamp(v: int) -> float:
    return (v >> 25) + (v >> 12 & 0x1FFF) / 8000 + (v & 0xFFF) / 24576000


class Decoder:
    """Raw frames to profiles. Used by the live scanner and for recordings."""

    def __init__(self, settings: ScanSettings, half_width_mm: float = 12.0, half_range_mm: float = 7.5):
        self.s, self.half_width, self.half_range = settings, half_width_mm, half_range_mm
        self.clock, self.stats = ExposureClock(), Stats()
        self.count: int | None = None

    def feed(self, arrival: float, data: bytes) -> Profile | None:
        st = self.stats
        st.received += 1
        if len(data) != self.s.points * POINT_BYTES:
            st.damaged += 1
            return None
        words = np.frombuffer(data, ">u4").astype(np.uint32)
        count, opened, _, closed = (int(v) for v in words[-4:])
        light, place = words[:-4:2], words[1:-4:2]
        exposure = (_stamp(closed) - _stamp(opened)) % WRAP_S
        if np.any(light >> 30) or exposure > 0.1:
            st.damaged += 1
            return None
        if self.count is not None:
            step = (count & 0xFFFFFF) - self.count & 0xFFFFFF
            if step == 0 or step > 0x800000:
                st.out_of_order += 1
                return None
            st.lost += step - 1
        self.count = count & 0xFFFFFF
        late = self.clock.lateness(_stamp(closed), arrival)
        if not self.clock.settled:
            return None
        st.late_s, st.worst_late_s = late, max(st.worst_late_s, late)
        st.delivered += 1
        return Profile(arrival - late - exposure / 2, *self._points(light, place))

    def _points(self, light, place):
        s, st = self.s, self.stats
        width, bright = (light >> 20 & 1023).astype(int), (light >> 10 & 1023).astype(int)
        distance = (place & 0xFFFF).astype(float)
        seen = distance > 0
        y = ((place >> 16).astype(float) - 32768) * SCALE
        z = -(distance - 32768) * SCALE  # up is towards the scanner
        full = bright >= FULL_SCALE
        glare = seen & ((width > s.max_width_px) | (full & (width > s.saturated_width_px)))
        z[~seen | glare | (bright < s.min_intensity) | (abs(z) > self.half_range)] = np.nan
        st.missing, st.saturated, st.glare = (float(np.mean(v)) for v in (np.isnan(z), seen & full, glare))

        # Missing points still need a place on the line, so that the gap is visible.
        i = np.arange(y.size)
        have = i[seen]
        if have.size < 2:
            return np.linspace(-self.half_width, self.half_width, y.size), np.full(y.size, np.nan)
        a, b = have[0], have[-1]
        pitch = (y[b] - y[a]) / (b - a)
        y = np.where(i < a, y[a] + (i - a) * pitch, np.where(i > b, y[b] + (i - b) * pitch, np.interp(i, have, y[have])))
        if s.mirror_y:
            y = -y
        order = np.argsort(y, kind="stable")
        order = order[abs(y[order]) <= self.half_width]
        return y[order], z[order]


# --------------------------------------------------------------- maker's library
class _Partial(ct.Structure):
    _fields_ = [(n, ct.c_uint) for n in ("start_point", "start_data", "points", "width")]


_FRAME = ct.CFUNCTYPE(None, ct.c_void_p, ct.c_size_t, ct.c_void_p)
_LOST = ct.CFUNCTYPE(None, ct.c_void_p)
_P, _I, _U = ct.c_void_p, ct.c_int, ct.c_uint
_FUNCTIONS = {
    "get_device_interfaces": [_P, _U],
    "set_device_interface": [_P, ct.c_char_p],
    "connect_llt": [_P],
    "disconnect_llt": [_P],
    "del_device": [_P],
    "get_llt_type": [_P, ct.POINTER(_I)],
    "get_device_name": [_P, ct.c_char_p, _U, ct.c_char_p, _U],
    "set_resolution": [_P, _U],
    "get_feature": [_P, _U, ct.POINTER(_U)],
    "set_feature": [_P, _U, _U],
    "reset_custom_calibration": [_P],
    "set_profile_config": [_P, _I],
    "set_partial_profile": [_P, ct.POINTER(_Partial)],
    "register_buffer_callback": [_P, _P, _P],
    "register_control_lost_callback": [_P, _P, _P],
    "transfer_profiles": [_P, _I, _I],
    "translate_error_value": [_I, ct.c_char_p, _U],
}
_KEEP: list = []  # objects that the library may still use after a lost connection


def load_library(path: str | Path | None = None) -> ct.CDLL:
    path = path or os.environ.get("OPENWELD_LIBMESCAN") or ctypes.util.find_library("mescan") or "/usr/local/lib/libmescan.so.1"
    try:
        lib = ct.CDLL(str(path))
        for name, args in _FUNCTIONS.items():
            getattr(lib, name).argtypes, getattr(lib, name).restype = args, _I
        lib.create_llt_device.argtypes, lib.create_llt_device.restype = [], _P
    except (OSError, AttributeError) as e:
        raise ScannerError(f"scanner library not usable ({e}). See docs/build/05-scanner.md") from None
    return lib


def fake_library() -> Path:
    """Build the stand-in for the maker's library. Needs a source checkout and `cc`."""
    root = Path(__file__).resolve().parents[2]
    source, folder = root / "integrations/scancontrol/fake_mescan.c", root / "build/scancontrol"
    if not source.exists():
        raise ScannerError("the simulated scanner needs a source checkout of OpenWeld")
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "libmescan_fake.so"
    with (folder / ".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # tests may run in parallel
        if not out.exists() or out.stat().st_mtime < source.stat().st_mtime:
            part = folder / f".{os.getpid()}.so"
            command = ["cc", "-shared", "-fPIC", "-O2", "-std=gnu11", "-o", str(part), str(source), "-lm", "-lpthread"]
            subprocess.run(command, check=True)
            part.replace(out)
    return out


class ScanControl(ProfileScanner):
    """A connected scanner. The laser is on from creation until `close`."""

    QUEUE = 100  # frames, 4 s at 25 Hz

    def __init__(
        self,
        settings: ScanSettings | None = None,
        clock: Clock | None = None,
        serial: str = "",
        library: str | Path | None = None,
        half_width_mm: float = 12.0,
        half_range_mm: float = 7.5,
    ):
        self.settings, self.clock = settings or ScanSettings(), clock or RealClock()
        self.decoder = Decoder(self.settings, half_width_mm, half_range_mm)
        self.lib = load_library(library)
        self.model = self.serial = ""
        self.log: FrameLog | None = None
        self._size = self.settings.points * POINT_BYTES
        self._frames: deque = deque(maxlen=self.QUEUE)
        self._lost = threading.Event()
        self._sending = self._connected = False
        self._callbacks = (_FRAME(self._on_frame), _LOST(self._on_lost))
        self.dev = self.lib.create_llt_device()
        try:
            self._connect(serial)
            self._start()
        except BaseException:
            self.close()
            raise

    @property
    def stats(self) -> Stats:
        return self.decoder.stats

    # -------------------------------------------- called from the library's thread
    def _on_frame(self, data, size, _user) -> None:
        t = self.clock.now()
        if len(self._frames) == self.QUEUE:
            self.stats.overflow += 1
        # A wrong size is passed on empty, so that `poll` counts it as damaged.
        raw = ct.string_at(data, size) if size == self._size else b""
        self._frames.append((t, raw))
        if self.log:
            self.log.put(t, raw)

    def _on_lost(self, _user) -> None:
        self._lost.set()

    # -------------------------------------------------------------------- setup
    def _call(self, name: str, *args, what: str = "") -> int:
        code = getattr(self.lib, name)(*args)
        # 4 means "unknown model". It is above zero, but nothing works after it.
        if code < 1 or code == 4 and name == "get_llt_type":
            text = ct.create_string_buffer(200)
            self.lib.translate_error_value(code, text, 200)
            raise ScannerError(f"{what or name} failed: {text.value.decode(errors='replace')} ({code})")
        return code

    def _connect(self, serial: str) -> None:
        names = (ct.c_char_p * 16)()
        found = self.lib.get_device_interfaces(names, 16)
        if found < 0:
            raise ScannerError(f"scanner search failed ({found})")
        ids = [n.decode(errors="replace") for n in names[:found]]
        match = [n for n in ids if (n.endswith(serial) if serial else "EPSILON" in n.upper())]
        if not match:
            raise ScannerError(f"no {'scanner ' + serial if serial else 'scanCONTROL scanner'} found. Devices: {', '.join(ids) or 'none'}")
        if len(match) > 1:
            raise ScannerError(f"more than one scanner, choose a serial number: {', '.join(match)}")
        self._id = match[0].encode()  # the library keeps this pointer
        self._call("set_device_interface", self.dev, self._id)
        # The library calls this without checking, so it must be set before the connection exists.
        self._call("register_control_lost_callback", self.dev, ct.cast(self._callbacks[1], _P), None)
        self._call("connect_llt", self.dev, what=f"connecting to {match[0]}")
        self._connected = True
        self.serial = match[0].rpartition("-")[2]
        name, vendor, kind = ct.create_string_buffer(150), ct.create_string_buffer(150), _I()
        self._call("get_device_name", self.dev, name, 150, vendor, 150)
        self.model = " ".join(name.value.decode(errors="replace").split())
        self._call("get_llt_type", self.dev, ct.byref(kind), what=f"reading the type of {self.model}")
        if kind.value != RANGE_25:
            raise ScannerError(f"{self.model}: this driver supports the 25 mm models of the 30xx series only")

    def _start(self) -> None:
        s, dev = self.settings, self.dev
        self._call("reset_custom_calibration", dev)  # stored settings may shift the coordinates
        self._call("set_resolution", dev, s.points)
        for name, address, value, check in s.registers():
            self._call("set_feature", dev, address, value, what=f"setting {name}")
            self._verify(name, address, value, check)
        self._call("set_profile_config", dev, 5)  # partial profile: only the bytes we need
        self._call("set_partial_profile", dev, ct.byref(_Partial(0, 0, s.points, POINT_BYTES)))
        self._call("register_buffer_callback", dev, ct.cast(self._callbacks[0], _P), None)
        size = self._call("transfer_profiles", dev, 0, 1, what="starting the measurement")
        self._sending = True
        if size != self._size:
            raise ScannerError(f"scanner sends {size} bytes per profile, expected {self._size}")

    def _verify(self, name: str, address: int, value: int, check: int) -> None:
        back = _U()
        self._call("get_feature", self.dev, address, ct.byref(back), what=f"reading {name}")
        if (back.value ^ value) & check:
            raise ScannerError(f"scanner did not accept the {name} setting: sent {value:#x}, reads {back.value:#x}")

    # ---------------------------------------------------------------- interface
    def poll(self) -> list[Profile]:
        if self._lost.is_set():
            raise ScannerError("connection to the scanner lost")
        out = []
        while self._frames:
            p = self.decoder.feed(*self._frames.popleft())
            if p is not None:
                out.append(p)
        return out

    def record(self, path: str | Path) -> None:
        """Store every raw frame from now on until `close`."""
        self.log = FrameLog(path, self.settings, self.model, self.serial)

    def close(self) -> None:
        dev, self.dev = self.dev, None
        if dev is None:
            return
        if self._lost.is_set():
            # The library may still use the handle in its own thread. Freeing it could crash.
            _KEEP.append((self.lib, self._callbacks, getattr(self, "_id", None)))
        else:
            if self._sending:
                self.lib.transfer_profiles(dev, 0, 0)
            if self._connected:
                self.lib.set_feature(dev, 0xF0F00824, 0)  # laser off
                self.lib.disconnect_llt(dev)
            self.lib.del_device(dev)
        if self.log:
            self.log.close()

    def __enter__(self) -> ScanControl:
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# ------------------------------------------------------------------ recordings
FORMAT = "openweld.scan.1"
_RECORD = struct.Struct("<dI")  # arrival time and number of bytes


class FrameLog:
    """Raw frames in one file: a JSON line, then time, size and bytes of each frame."""

    def __init__(self, path: str | Path, settings: ScanSettings, model: str, serial: str):
        self.file = Path(path).open("xb")  # never overwrite a recording
        head = {"format": FORMAT, "model": model, "serial": serial, "settings": asdict(settings)}
        self.file.write(json.dumps(head).encode() + b"\n")
        self.queue: queue.SimpleQueue = queue.SimpleQueue()
        self.thread = threading.Thread(target=self._write, daemon=True)
        self.thread.start()

    def put(self, t: float, raw: bytes) -> None:
        self.queue.put((t, raw))

    def _write(self) -> None:
        while (item := self.queue.get()) is not None:
            t, raw = item
            self.file.write(_RECORD.pack(t, len(raw)) + raw)
        self.file.close()

    def close(self) -> None:
        self.queue.put(None)
        self.thread.join()


@dataclass
class Recording:
    model: str
    serial: str
    settings: ScanSettings
    frames: list[tuple[float, bytes]] = field(repr=False)
    complete: bool = True  # false if the file ends in the middle of a frame


def load_recording(path: str | Path) -> Recording:
    with Path(path).open("rb") as f:
        try:
            head = json.loads(f.readline(65536))
            if head["format"] != FORMAT:
                raise ValueError
            s = {k: tuple(v) if isinstance(v, list) else v for k, v in head["settings"].items()}
            out = Recording(head["model"], head["serial"], ScanSettings(**s), [])
        except (ValueError, KeyError, TypeError):
            raise ScannerError(f"{path} is not a scanner recording") from None
        while start := f.read(_RECORD.size):
            size = _RECORD.unpack(start)[1] if len(start) == _RECORD.size else None
            raw = f.read(size) if size is not None and size <= 2048 * 64 else None
            if raw is None or len(raw) != size:
                out.complete = False
                break
            out.frames.append((_RECORD.unpack(start)[0], raw))
    return out


class ReplayScanner(ProfileScanner):
    """Plays a recording at its original speed through the same decoder."""

    def __init__(self, path: str | Path, clock: Clock | None = None, half_width_mm: float = 12.0, half_range_mm: float = 7.5):
        self.recording, self.clock = load_recording(path), clock or RealClock()
        self.decoder = Decoder(self.recording.settings, half_width_mm, half_range_mm)
        self.frames = deque(self.recording.frames)
        self.shift = self.clock.now() - self.frames[0][0] if self.frames else 0.0

    @property
    def stats(self) -> Stats:
        return self.decoder.stats

    def poll(self) -> list[Profile]:
        out, now = [], self.clock.now()
        while self.frames and self.frames[0][0] + self.shift <= now:
            t, raw = self.frames.popleft()
            p = self.decoder.feed(t + self.shift, raw)
            if p is not None:
                out.append(p)
        return out
