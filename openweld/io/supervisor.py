# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 OpenWeld contributors
"""Serial client for the OpenWeld Weld I/O Supervisor (WIS) firmware.

The WIS (a Raspberry Pi Pico, ``firmware/weld_supervisor``) owns the weld
trigger and touch-sense relays and enforces the interlocks itself. This class
is the PC side of its line protocol (``firmware/weld_supervisor/PROTOCOL.md``)
behind the hardware-independent :class:`~openweld.io.base.WeldIO` interface,
so the weld sequencer runs unchanged on the simulator or the real cell.

Design notes
------------
* One background reader thread turns the byte stream into lines. Lines
  starting with ``EV`` are *events* and go into an event log plus a cached
  status. ``OK``/``ERR`` lines are *replies* and go to a queue that the single
  in-flight command consumes. Anything else (noise, simulator ``@`` lines) is
  kept in :attr:`other_lines` for debugging.
* Commands are serialised by a lock, so one command is in flight and replies
  match in order. ``HB`` has no reply and only takes the write lock, so a
  heartbeat can go out while another thread waits for a reply.
* Refusals are normal answers: ``arm()``, ``set_sense(True)``,
  ``set_trigger(True)`` and ``reset_faults()`` return ``False``, and the
  firmware's reason (``KEY_DRY``, ``SENSE_GAP``, ...) is in :attr:`last_error`.
  Communication failures (timeout, protocol mismatch, write error) raise
  :class:`SupervisorError`. The caller must treat a failed
  ``set_trigger(False)`` as an emergency: stop the robot and open the E-stop.
  The WIS itself drops the trigger after the heartbeat timeout anyway.

Example::

    with SupervisorWeldIO("/dev/ttyACM0") as wis:
        print(wis.status())
        if wis.arm() and wis.set_sense(True):
            ev = wis.wait_event("TOUCH", "0", timeout=0.5)  # circuit proven
"""
from __future__ import annotations

import collections
import queue
import threading
import time
from dataclasses import dataclass, replace
from typing import Any, Deque, Dict, List, Optional, Tuple, Union

from .base import WeldIO, WeldIOStatus

PROTO_VERSION = 2
DEFAULT_BAUD = 115200
MAX_LINE = 80  # host->WIS line limit enforced by the firmware

_STATES = {"IDLE", "ARMED", "SENSE", "ARC", "FAULT"}
_STATUS_KEYS = ("state", "estop", "key", "door", "gas", "touch", "arc", "i", "v", "trig", "sense", "fault", "t",
                "fume", "trip", "motion", "unlock")


class SupervisorError(RuntimeError):
    """Communication or protocol failure while talking to the WIS."""


class SupervisorTimeout(SupervisorError):
    """The WIS did not answer within the timeout."""


@dataclass(frozen=True)
class SupervisorEvent:
    """One asynchronous ``EV <kind> <value>`` line from the WIS."""

    kind: str  # TOUCH, ARC, FAULT, ESTOP, KEY, DOOR, BOOT, ...
    value: str  # "0"/"1", "DRY"/"LIVE", a fault code, ...
    t_host: float  # time.monotonic() when the line was received
    raw: str


def _flag(text: str, field: str) -> bool:
    if text == "1":
        return True
    if text == "0":
        return False
    raise SupervisorError(f"STATUS field {field}={text!r} is not 0/1")


def parse_status(line: str) -> WeldIOStatus:
    """Parse an ``OK STATUS ...`` reply into a :class:`WeldIOStatus`.

    Unknown ``key=value`` fields (from newer firmware) are kept in ``extra``.
    Units: ``i`` is in 0.1 A and ``v`` in 0.1 V on the wire. The dataclass
    holds amperes and volts.
    """
    toks = line.split()
    if toks[:2] != ["OK", "STATUS"]:
        raise SupervisorError(f"not a STATUS reply: {line!r}")
    kv: Dict[str, str] = {}
    for tok in toks[2:]:
        key, sep, value = tok.partition("=")
        if not sep or not key:
            raise SupervisorError(f"malformed STATUS field {tok!r}")
        kv[key] = value
    missing = [k for k in _STATUS_KEYS if k not in kv]
    if missing:
        raise SupervisorError(f"STATUS reply lacks {missing}: {line!r}")
    if kv["state"] not in _STATES:
        raise SupervisorError(f"unknown state {kv['state']!r}")
    if kv["key"] not in ("DRY", "LIVE"):
        raise SupervisorError(f"unknown key position {kv['key']!r}")
    try:
        current_da, voltage_dv, t_ms = int(kv["i"]), int(kv["v"]), int(kv["t"])
    except ValueError as exc:
        raise SupervisorError(f"non-integer number in STATUS: {line!r}") from exc
    extra = {k: v for k, v in kv.items() if k not in _STATUS_KEYS}
    return WeldIOStatus(
        state=kv["state"],
        estop_ok=_flag(kv["estop"], "estop"),
        key_live=kv["key"] == "LIVE",
        door_closed=_flag(kv["door"], "door"),
        gas_ok=_flag(kv["gas"], "gas"),
        touch=_flag(kv["touch"], "touch"),
        arc_ok=_flag(kv["arc"], "arc"),
        current_a=current_da / 10.0,
        voltage_v=voltage_dv / 10.0,
        trigger_on=_flag(kv["trig"], "trig"),
        sense_on=_flag(kv["sense"], "sense"),
        fault=kv["fault"],
        t_ms=t_ms,
        fume_ok=_flag(kv["fume"], "fume"),
        trip_ok=_flag(kv["trip"], "trip"),
        motion_ok=_flag(kv["motion"], "motion"),
        unlock=_flag(kv["unlock"], "unlock"),
        extra=extra,
    )


class SupervisorWeldIO(WeldIO):
    """:class:`WeldIO` over the WIS serial protocol.

    Args:
        port: a serial port name (``"/dev/ttyACM0"``, ``"COM5"``), opened with
            pyserial; or an already-open object with ``write(bytes)`` and
            ``readline() -> bytes``, such as a ``serial.Serial``, a pipe
            adapter or a test fake. Objects passed in are not closed by
            :meth:`close`.
        baudrate: nominal baud rate (USB CDC ignores it).
        timeout: seconds to wait for each command's reply.
        check_hello: send ``HELLO`` on connect and verify ``proto=2``.
        read_timeout: pyserial read timeout. It only sets how quickly the
            reader thread notices :meth:`close`.
    """

    def __init__(
        self,
        port: Union[str, Any],
        baudrate: int = DEFAULT_BAUD,
        timeout: float = 0.5,
        check_hello: bool = True,
        read_timeout: float = 0.05,
    ):
        if isinstance(port, str):
            try:
                import serial  # pyserial
            except ImportError as exc:  # pragma: no cover - depends on env
                raise SupervisorError("pyserial is required: pip install pyserial") from exc
            try:
                self._stream = serial.Serial(port, baudrate=baudrate, timeout=read_timeout, write_timeout=timeout)
            except Exception as exc:  # serial.SerialException and OSError
                raise SupervisorError(f"cannot open {port}: {exc}") from exc
            self._owns_stream = True
        else:
            self._stream = port
            self._owns_stream = False

        self.timeout = timeout
        self.firmware: Optional[str] = None
        self.last_error: Optional[str] = None
        self.other_lines: Deque[str] = collections.deque(maxlen=500)

        self._write_lock = threading.Lock()
        self._cmd_lock = threading.Lock()
        self._replies: "queue.Queue[str]" = queue.Queue()
        self._closed = threading.Event()
        self._reader_error: Optional[BaseException] = None
        self._hb_seq = 0

        # Event log with a read cursor; the condition also guards _cached.
        self._ev_cond = threading.Condition()
        self._ev_log: Deque[Tuple[int, SupervisorEvent]] = collections.deque(maxlen=1000)
        self._ev_seq = 0
        self._ev_cursor = 0
        self._cached = WeldIOStatus()

        self._reader = threading.Thread(target=self._read_loop, name="wis-reader", daemon=True)
        self._reader.start()
        if check_hello:
            try:
                self.firmware = self.hello()
            except BaseException:
                self.close()
                raise

    # ------------------------------------------------------------ lifecycle
    def __enter__(self) -> "SupervisorWeldIO":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        """Stop the reader thread, and close the port if we opened it.

        This does not switch anything off. Call :meth:`disarm` first: if the
        host just goes silent, the WIS heartbeat watchdog does it after
        ``hb_ms``.
        """
        if self._closed.is_set():
            return
        self._closed.set()
        if self._owns_stream:
            try:
                self._stream.close()
            except Exception:  # pragma: no cover - best effort
                pass
        # A borrowed stream may block in readline() until its owner closes it;
        # the reader is a daemon thread, so do not wait long for it.
        self._reader.join(timeout=1.0 if self._owns_stream else 0.1)

    # --------------------------------------------------------- reader thread
    def _read_loop(self) -> None:
        buf = b""
        while not self._closed.is_set():
            try:
                chunk = self._stream.readline()
            except Exception as exc:  # port unplugged, pipe broken, ...
                if not self._closed.is_set():
                    self._reader_error = exc
                return
            if not chunk:  # pyserial timeout, or EOF on a pipe
                time.sleep(0.002)
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                self._dispatch(raw.decode("ascii", "replace").strip())
            if len(buf) > 4096:  # endless garbage without newline
                self.other_lines.append("discarded 4 KiB without newline")
                buf = b""

    def _dispatch(self, line: str) -> None:
        if not line:
            return
        if line.startswith("EV "):
            parts = line.split()
            ev = SupervisorEvent(
                kind=parts[1] if len(parts) > 1 else "",
                value=" ".join(parts[2:]),
                t_host=time.monotonic(),
                raw=line,
            )
            with self._ev_cond:
                self._ev_seq += 1
                self._ev_log.append((self._ev_seq, ev))
                self._cached = self._apply_event(self._cached, ev)
                self._ev_cond.notify_all()
        elif line.startswith("OK ") or line.startswith("ERR "):
            self._replies.put(line)
        else:
            self.other_lines.append(line)

    @staticmethod
    def _apply_event(st: WeldIOStatus, ev: SupervisorEvent) -> WeldIOStatus:
        """Update the cached status from an event (no round trip needed)."""
        v = ev.value
        if ev.kind == "TOUCH":
            return replace(st, touch=v == "1")
        if ev.kind == "ARC":
            return replace(st, arc_ok=v == "1")
        if ev.kind == "ESTOP":
            return replace(st, estop_ok=v == "1")
        if ev.kind == "KEY":
            # The firmware disarms on any key change.
            state = st.state if st.state in ("FAULT", "SENSE", "ARC") else "IDLE"
            return replace(st, key_live=v == "LIVE", state=state)
        if ev.kind == "DOOR":
            return replace(st, door_closed=v == "1")
        if ev.kind == "FAULT":
            return replace(st, fault=v, state="FAULT", trigger_on=False, sense_on=False)
        return st

    # ------------------------------------------------------------- plumbing
    def _write(self, line: str) -> None:
        if len(line) > MAX_LINE or "\n" in line:
            raise ValueError(f"WIS command must be one line of <= {MAX_LINE} chars: {line!r}")
        if self._closed.is_set():
            raise SupervisorError("supervisor connection is closed")
        data = (line + "\n").encode("ascii")
        with self._write_lock:
            try:
                self._stream.write(data)
                flush = getattr(self._stream, "flush", None)
                if flush is not None:
                    flush()
            except Exception as exc:
                raise SupervisorError(f"write to WIS failed: {exc}") from exc

    def _transact(self, line: str, timeout: Optional[float] = None) -> str:
        """Send one command and return its reply line (``OK ...``/``ERR ...``)."""
        cmd = line.split()[0].upper()
        limit = self.timeout if timeout is None else timeout
        with self._cmd_lock:
            # Replies that arrived after an earlier command timed out are stale.
            while True:
                try:
                    self.other_lines.append("stale reply: " + self._replies.get_nowait())
                except queue.Empty:
                    break
            self._write(line)
            deadline = time.monotonic() + limit
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    detail = f" (reader stopped: {self._reader_error})" if self._reader_error else ""
                    raise SupervisorTimeout(f"no reply to {line!r} within {limit:.2f} s{detail}")
                try:
                    reply = self._replies.get(timeout=remaining)
                except queue.Empty:
                    continue
                toks = reply.split()
                if len(toks) >= 2 and toks[1].upper() == cmd:
                    return reply
                if reply in ("ERR UNKNOWN", "ERR TOOLONG"):
                    raise SupervisorError(f"WIS rejected {line!r}: {reply}")
                self.other_lines.append("unmatched reply: " + reply)

    def _ok_or_refused(self, line: str) -> bool:
        reply = self._transact(line)
        if reply.startswith("OK "):
            self.last_error = None
            return True
        toks = reply.split()
        self.last_error = " ".join(toks[2:]) or "ERR"
        if self.last_error == "ARGS":
            raise SupervisorError(f"WIS says bad arguments for {line!r}")
        return False

    def _require_ok(self, line: str) -> str:
        reply = self._transact(line)
        if not reply.startswith("OK "):
            raise SupervisorError(f"WIS refused {line!r}: {reply}")
        self.last_error = None
        return reply

    # --------------------------------------------------------- WeldIO API
    def hello(self) -> str:
        """Check the firmware identity and protocol version. Returns the version."""
        reply = self._transact("HELLO")
        toks = reply.split()
        fields = dict(t.partition("=")[::2] for t in toks if "=" in t)
        if toks[:3] != ["OK", "HELLO", "openweld-wis"] or len(toks) < 4:
            raise SupervisorError(f"not an OpenWeld WIS: {reply!r}")
        if fields.get("proto") != str(PROTO_VERSION):
            raise SupervisorError(f"protocol mismatch: WIS speaks proto={fields.get('proto')}, client {PROTO_VERSION}")
        return toks[3]

    def status(self) -> WeldIOStatus:
        st = parse_status(self._transact("STATUS"))
        with self._ev_cond:
            self._cached = st
        return st

    def arm(self) -> bool:
        return self._ok_or_refused("ARM")

    def disarm(self) -> None:
        self._require_ok("DISARM")

    def set_sense(self, on: bool) -> bool:
        if not on:
            self._require_ok("SENSE 0")
            return True
        return self._ok_or_refused("SENSE 1")

    def set_trigger(self, on: bool) -> bool:
        if not on:
            # Always accepted by the firmware; anything else is a comms failure.
            self._require_ok("TRIG 0")
            return True
        return self._ok_or_refused("TRIG 1")

    def set_welder(self, feed_mv: int, volt_mv: int) -> bool:
        return self._ok_or_refused(f"SET {int(feed_mv)} {int(volt_mv)}")

    def heartbeat(self) -> None:
        self._hb_seq = (self._hb_seq + 1) % 1_000_000_000  # <= 9 digits
        self._write(f"HB {self._hb_seq}")

    def reset_faults(self) -> bool:
        return self._ok_or_refused("RESET")

    # ------------------------------------------------------------- extras
    def configure(self, key: str, value: int) -> int:
        """Set a CFG value (only allowed while IDLE/FAULT). Returns the value."""
        reply = self._require_ok(f"CFG {key} {int(value)}")
        return int(reply.split()[-1])

    def get_config(self, key: str) -> int:
        reply = self._require_ok(f"CFG {key}")
        return int(reply.split()[-1])

    def diag(self) -> Dict[str, str]:
        """Commissioning view: raw touch, relay feedback, sensor validity, ..."""
        reply = self._require_ok("DIAG")
        return dict(t.partition("=")[::2] for t in reply.split()[2:])

    def cached_status(self) -> WeldIOStatus:
        """Last STATUS, updated by the events received since (no round trip)."""
        with self._ev_cond:
            return replace(self._cached, extra=dict(self._cached.extra))

    def events(self) -> List[SupervisorEvent]:
        """Return the events received since the last call (and consume them)."""
        with self._ev_cond:
            out = [ev for seq, ev in self._ev_log if seq > self._ev_cursor]
            self._ev_cursor = self._ev_seq
        return out

    def wait_event(self, kind: str, value: Optional[str] = None, timeout: float = 1.0) -> Optional[SupervisorEvent]:
        """Wait for the next unconsumed event of ``kind`` (and ``value``).

        Events before the match are consumed too. Returns ``None`` on timeout.
        Typical use: ``wait_event("TOUCH", "0", 0.5)`` after ``set_sense(True)``.
        """
        deadline = time.monotonic() + timeout
        with self._ev_cond:
            while True:
                for seq, ev in self._ev_log:
                    if seq > self._ev_cursor and ev.kind == kind and (value is None or ev.value == value):
                        self._ev_cursor = seq
                        return ev
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._ev_cond.wait(remaining)

    def send_raw(self, line: str) -> None:
        """Write one line without waiting for a reply (debugging, simulator control)."""
        self._write(line)
