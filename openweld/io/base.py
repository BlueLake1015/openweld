"""Weld supervisor and clock interfaces. The gantry and scanner are in `gantry.py`."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field


@dataclass
class WeldIOStatus:
    """Snapshot of the weld I/O supervisor (WIS) state."""

    state: str = "IDLE"  # IDLE | ARMED | SENSE | ARC | FAULT
    estop_ok: bool = True
    key_live: bool = False  # key switch: False = DRY (arc impossible in hardware)
    door_closed: bool = True
    gas_ok: bool = True
    touch: bool = False
    arc_ok: bool = False
    current_a: float = 0.0
    voltage_v: float = 0.0
    trigger_on: bool = False
    sense_on: bool = False
    fault: str = "NONE"
    t_ms: int = 0
    fume_ok: bool = True  # airflow switch
    trip_ok: bool = True  # torch coupling seated
    motion_ok: bool = True  # motion controller healthy, seen by the supervisor itself
    unlock: bool = False  # the supervisor lets the door open
    extra: dict = field(default_factory=dict)


class WeldIO(abc.ABC):
    """Interface to the Weld I/O Supervisor (or its simulation).

    Contract (enforced by the firmware too, see firmware/weld_supervisor):
      * ``set_trigger(True)`` only succeeds when ARMED, key LIVE, E-stop OK,
        door closed and the sense relay has been off >= 50 ms.
      * ``set_sense(True)`` only succeeds when the trigger is off and there is
        the current is below 5 A.
      * While ARMED, SENSE or ARC the host must call ``heartbeat()`` at least
        every 100 ms; the supervisor faults (trigger off) after 300 ms.
      * Faults latch until ``reset_faults()``.
    """

    @abc.abstractmethod
    def status(self) -> WeldIOStatus: ...

    @abc.abstractmethod
    def arm(self) -> bool: ...

    @abc.abstractmethod
    def disarm(self) -> None: ...

    @abc.abstractmethod
    def set_sense(self, on: bool) -> bool: ...

    @abc.abstractmethod
    def set_trigger(self, on: bool) -> bool: ...

    @abc.abstractmethod
    def heartbeat(self) -> None: ...

    @abc.abstractmethod
    def reset_faults(self) -> bool: ...

    def set_welder(self, feed_mv: int, volt_mv: int) -> bool:
        """Control voltages for wire feed and welding voltage, 0 to 10000 mV."""
        raise NotImplementedError

    def configure(self, key: str, value: int) -> int:
        """Set a supervisor limit. Only allowed while it is idle."""
        raise NotImplementedError

    def close(self) -> None:  # pragma: no cover - optional
        pass


class Operator:
    """The person at the machine. The program asks, then polls for the answer.

    This one says yes to everything and is for simulations.
    """

    def ask(self, question: str) -> None:
        self.question = question

    def answer(self) -> bool | None:
        """True: done. False: stop the job. None: no answer yet."""
        return True

    def number(self, question: str) -> float:
        """Ask for a measured value. Blocks, so only while nothing is armed."""
        raise NotImplementedError


class ConsoleOperator(Operator):
    """Questions on the keyboard. The program keeps beating while it waits."""

    def __init__(self, yes: bool = False):
        self.yes = yes  # answer everything with yes, simulation only
        self._reply: list[bool] = []

    def ask(self, question: str) -> None:
        import threading

        self._reply = []
        if self.yes:
            print(f"{question} yes")
            self._reply.append(True)
            return
        threading.Thread(target=self._read, args=(question, self._reply), daemon=True).start()

    @staticmethod
    def _read(question: str, reply: list) -> None:
        reply.append(input(f"{question} [y/n] ").strip().lower() in ("y", "yes"))

    def answer(self) -> bool | None:
        return self._reply[0] if self._reply else None

    def number(self, question: str) -> float:
        while True:
            try:
                return float(input(f"{question} "))
            except ValueError:
                print("Please enter a number, for example 99.8")


class Clock(abc.ABC):
    """Time source, so the same sequencer runs in real time or simulated time."""

    @abc.abstractmethod
    def now(self) -> float: ...

    @abc.abstractmethod
    def sleep(self, dt: float) -> None: ...


class RealClock(Clock):
    def now(self) -> float:
        import time

        return time.monotonic()

    def sleep(self, dt: float) -> None:
        import time

        time.sleep(dt)
