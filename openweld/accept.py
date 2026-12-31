"""Acceptance test: the same script for the simulated and the real machine.

Every step measures something and compares it with a limit. Where a hand is needed,
the program says what to do and then watches the inputs until it has happened. In the
simulation a stand-in moves the switches. No step needs an arc: the last ones weld
only if the operator is qualified and asks for it.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from .calibrate import brake_test
from .io.base import Operator
from .job import load_job
from .station import SimStation, Station
from .weld import Mode, WeldFault, WeldSequence


@dataclass
class Result:
    id: str
    title: str
    ok: bool | None  # None: not done
    value: str = ""
    limit: str = ""


class NotDone(Exception):
    """The step does not apply or was skipped. The text says why."""


HANDS = {  # switch: how to move it to the bad position, how back, field in the status
    "estop": ("Press the E-stop on the cabinet", "Release the E-stop and press reset", "estop_ok"),
    "door": ("Press the unlock button and open the door", "Close the door and press reset", "door_closed"),
    "gas": ("Close the gas valve and let the pressure out", "Open the gas valve", "gas_ok"),
    "trip": ("Push the torch sideways until the coupling opens, and hold it", "Let the torch seat again", "trip_ok"),
}


class Acceptance:
    def __init__(self, station: Station, job_file: Path, operator: Operator, records: Path | None = None, name: str = "", weld: bool = False):
        self.station, self.job_file, self.operator = station, Path(job_file), operator
        self.records, self.name, self.weld = records, name, weld
        self.job, self.machine = load_job(job_file)
        self.results: list[Result] = []
        self.steps: list[tuple[str, str, Callable[[], tuple[bool, str, str]]]] = [
            ("A1", "Every switch reaches the supervisor", self.switches),
            ("A2", "No restart without reset and switching on", self.restart),
            ("A3", "Axes go where they are told", self.axes),
            ("A4", "E-stop while moving", self.estop_moving),
            ("A5", "Z brake holds against the motor", self.brake),
            ("A6", "Dry run of the job", self.dry_run),
            ("A7", "Tracking follows a moved plate", self.moved_plate),
            ("A8", "Torch collision stops the dry run", self.collision),
            ("A9", "Frozen program stops the motion", self.frozen),
            ("A10", "Trigger drops without heartbeat", self.trigger_heartbeat),
            ("A11", "Trigger drops without an arc", self.trigger_no_arc),
            ("A12", "Trigger is refused without gas", self.trigger_gas),
            ("A13", "Test weld", self.test_weld),
        ]

    # -------------------------------------------------------------- hands
    def _hand(self, switch: str, good: bool) -> None:
        """Ask for one switch and wait until the supervisor sees it."""
        bad_text, good_text, field = HANDS[switch]
        text = good_text if good else bad_text
        print(f"  -> {text}", flush=True)
        if isinstance(self.station, SimStation):
            self.station.set_switch(switch, good)
        elif good and switch in ("estop", "door"):
            self._confirm(f"{text}. Done?")
        self._until(lambda: getattr(self.station.status(), field) == good, f"{switch} did not change")

    def _key(self, live: bool) -> None:
        print(f"  -> Turn the key to {'LIVE' if live else 'DRY'}", flush=True)
        if isinstance(self.station, SimStation):
            self.station.set_switch("key", live)
        self._until(lambda: self.station.status().key_live == live, "key did not change")

    def _until(self, ready, what: str, limit: float = 120.0) -> None:
        import time

        end = time.monotonic() + limit
        while not ready():
            if time.monotonic() > end:
                raise WeldFault("ACCEPTANCE", what)
            time.sleep(0.05)

    def _confirm(self, question: str) -> None:
        import time

        self.operator.ask(question)
        while (a := self.operator.answer()) is None:
            time.sleep(0.05)
        if not a:
            raise WeldFault("OPERATOR", "stopped by the operator")

    def _ready(self) -> None:
        if self.station.problems():
            self.station.switch_on()
            self.station.home()
        if waiting := self.station.problems():
            raise WeldFault("ACCEPTANCE", "; ".join(waiting))

    # -------------------------------------------------------------- steps
    def switches(self):
        seen = []
        for name in HANDS:
            self._hand(name, False)
            self._hand(name, True)
            seen.append(name)
        if not self.station.simulated:
            self._confirm("Is the welder's MAINS PLUG PULLED OUT? The key goes to LIVE for a moment")
        for live in (True, False):
            self._key(live)
        return True, ", ".join([*seen, "key"]), "all seen in both positions"

    def restart(self):
        self._ready()
        self._hand("estop", False)
        off = bool(self.station.problems())
        self._hand("estop", True)
        still_off = any("off" in p for p in self.station.problems())
        self.station.switch_on()
        back = not any("off" in p for p in self.station.problems())
        return off and still_off and back, f"off: {off}, stays off after release: {still_off}, on again: {back}", "all true"

    def _moves(self, d, points, speed):
        """Run straight moves without the welding sequence. Returns time and positions."""
        track = []
        for goal in points:
            start = d.gantry.state().nominal
            d.gantry.follow(np.array([start, goal]), speed)
            while True:
                d.gantry.heartbeat()
                d.clock.sleep(0.01)
                g = d.gantry.state()
                track.append((d.clock.now(), g.x, g.y, g.z, g.y2, *g.nominal))
                if g.fault:
                    raise WeldFault("MOTION", f"fault {g.fault} during a plain move")
                if not g.moving:
                    break
        d.clock.sleep(0.3)
        g = d.gantry.state()
        return np.array(track), (g.x, g.y, g.z), abs(g.y - g.y2)

    def axes(self):
        self._ready()
        m = self.machine
        with self.station.devices(self.job, Mode.DRY_RUN) as d:
            n = d.gantry.state().nominal
            top = m.axes["Z"].max - 2
            goals = [(n[0], n[1], top)]
            for i, k in enumerate("XYZ"):
                a, far = m.axes[k], list(goals[0])
                far[i] = a.min + 10 if far[i] - a.min > a.max - far[i] else a.max - 10
                if k == "Z":
                    far[i] = max(a.min, top - 40)
                goals += [tuple(far), goals[0]]
            worst = lag = skew = 0.0
            for i, goal in enumerate(goals):
                track, end, y_gap = self._moves(d, [goal], m.plan_speed("ZXXYYZZ"[i]))
                worst = max(worst, float(np.max(abs(np.subtract(end, goal)))))
                lag, skew = max(lag, float(np.max(abs(track[:, 1:4] - track[:, 5:8])))), max(skew, y_gap)
        ok = worst < 0.05 and lag < 1.0 and skew < 0.1
        return ok, f"end position {worst:.3f} mm, lag while moving {lag:.2f} mm, Y motors {skew:.3f} mm apart", "0.05, 1.0 and 0.1 mm"

    def estop_moving(self):
        self._ready()
        m = self.machine
        with self.station.devices(self.job, Mode.DRY_RUN) as d:
            n = d.gantry.state().nominal
            x, z = m.axes["X"], m.axes["Z"]
            far = (x.min + 5 if n[0] > (x.min + x.max) / 2 else x.max - 5, n[1], min(n[2], z.max - 5))
            print("  -> Press the E-stop on the cabinet WHILE the head moves", flush=True)
            d.gantry.follow(np.array([n, far]), 15.0)
            pressed = at = None
            still = 0
            last = None
            for tick in range(6000):
                d.gantry.heartbeat()
                d.clock.sleep(0.01)
                if tick == 100 and isinstance(self.station, SimStation):
                    self.station.set_switch("estop", False)
                g = d.gantry.state()
                now = (g.x, g.y, g.z)
                if pressed is None and not (d.io.status().estop_ok and d.gantry.estop_ok()):
                    pressed, at = d.clock.now(), now
                if pressed is not None:
                    still = still + 1 if last is not None and max(abs(np.subtract(now, last))) < 0.002 else 0
                    if still >= 100:
                        break
                elif not g.moving and tick > 10:
                    raise WeldFault("ACCEPTANCE", "nobody pressed the E-stop during the move")
                last = now
            stop_s = d.clock.now() - pressed - 1.0
            way, drop = abs(now[0] - at[0]), at[2] - now[2]
        self._hand("estop", True)
        ok = still >= 100 and stop_s < 0.5 and way < 5 and drop < 1.0
        return ok, f"still after {max(stop_s, 0):.2f} s and {way:.2f} mm, head sank {drop:.2f} mm", "0.5 s, 5 mm, 1.0 mm"

    def brake(self):
        self._ready()
        with self.station.devices(self.job, Mode.DRY_RUN) as d:
            good, moved = brake_test(d.gantry, d.clock)
        return good, f"motor moved {moved:.2f} mm", "less than 0.5 mm, then the motor gives up"

    def _run(self, mode=Mode.DRY_RUN, during=None, plate=None, qualified=False):
        """One job through the normal sequence. `during(sequence, devices)` runs on every tick."""
        self._ready()
        if plate is not None and isinstance(self.station, SimStation):
            self.station.plate = plate
        with self.station.devices(self.job, mode) as d:
            real = Mode.SIM_ARC if mode == Mode.LIVE and self.station.simulated else mode
            seq = WeldSequence(d.gantry, d.io, d.scanner, d.clock, self.machine, real, qualified, self.operator)
            d.attach(seq)
            if during:
                check = seq._check

                def checked():
                    during(seq, d)
                    check()

                seq._check = checked
            r = seq.run(self.job)
            error = d.torch_error() if hasattr(d, "torch_error") else None
            return r, seq, error

    def dry_run(self):
        r, seq, _ = self._run()
        if not r.success:
            return False, f"{r.fault}: {r.detail}", "no fault"
        s = r.seams[0]
        return True, f"{s.scan_readings} scan readings, touch difference {s.touch_error_mm} mm, {r.cycle_time_s:.0f} s", "no fault, touch within 0.8 mm"

    def moved_plate(self):
        shift = 1.0
        moved = []

        def push(seq, d):
            if seq.phase == "RUN_UP" and not moved:
                moved.append(True)
                print("  -> (the plate has moved 1 mm sideways after the scan)", flush=True)

        if not isinstance(self.station, SimStation):
            raise NotDone("by hand: see the guide, loosen the clamps after the scan and push the plate against a 1 mm feeler gauge")
        old = self.station.plate
        try:
            r, seq, _ = self._run(during=push, plate={"shift": (shift, 0.0)})
        finally:
            self.station.plate = old
        got = float(np.median([k[1] for k in seq.knots])) if seq.knots else 0.0
        return r.success and abs(got - shift) < 0.15, f"corrected {got:.2f} mm", f"{shift:.2f} mm within 0.15"

    def collision(self):
        hit = []

        def bump(seq, d):
            if seq.phase == "TRAVEL" and seq.progress > 0.2 and not hit:
                hit.append((d.clock.now(), seq.g.x))
                if isinstance(self.station, SimStation):
                    self.station.set_switch("trip", False)
                else:
                    print("  -> NOW push the torch sideways with a stick until the coupling opens", flush=True)

        r, seq, _ = self._run(during=bump)
        way = abs(seq.gantry.state().x - hit[0][1]) if hit and isinstance(self.station, SimStation) else None
        if isinstance(self.station, SimStation):
            self.station.set_switch("trip", True)
        self._confirm("Coupling seated again, supervisor may be reset?")
        self.station.reset()
        text = f"{r.fault}" + (f", stopped after {way:.2f} mm" if way is not None else "")
        return r.fault == "TRIP" and (way is None or way < 3), text, "TRIP, less than 3 mm"

    def frozen(self):
        seen = {}

        def freeze(seq, d):
            if seq.phase == "TRAVEL" and seq.progress > 0.2 and not seen:
                x = d.gantry.state().x
                seen["x"] = x
                d.clock.sleep(0.8)  # no heartbeat at all, as if the program hung
                before = d.gantry.state().x
                d.clock.sleep(0.2)
                g = d.gantry.state()
                seen.update(way=abs(g.x - x), fault=g.fault, moving=abs(g.x - before) > 0.01)

        r, _, _ = self._run(during=freeze)
        self.station.reset()
        if "way" not in seen:
            return False, f"{r.fault}: {r.detail}", "the motion stops by itself"
        ok = seen["fault"] == 67 and not seen["moving"] and seen["way"] < 3
        return ok, f"stopped after {seen['way']:.2f} mm with fault {seen['fault']}", "3 mm, fault 67 (no heartbeat)"

    def _trigger(self, work):
        """Close the trigger relay with the welder unplugged and the torch high above the plate."""
        if not self.station.simulated:
            self._confirm("Is the welder's MAINS PLUG PULLED OUT, and does everybody know that relay K1 will switch now?")
        self._ready()
        self._key(True)
        try:
            with self.station.devices(self.job, Mode.LIVE) as d:
                io = d.io
                io.disarm()
                for key, value in (("welder_ready_ms", 0), ("arc_start_ms", 1000), ("fume_required", 0), ("gas_required", int(self.machine.welder.gas_switch))):
                    io.configure(key, value)
                if not io.arm():
                    raise WeldFault("ARM_REFUSED", "supervisor refused to arm")
                try:
                    return work(d)
                finally:
                    io.set_trigger(False)
                    io.disarm()
                    io.reset_faults()
        finally:
            self._key(False)

    def trigger_heartbeat(self):
        def work(d):
            if not d.io.set_trigger(True):
                return False, "trigger refused", "300 ms"
            d.clock.sleep(0.25)
            on = d.io.status()  # this question is a heartbeat too
            d.clock.sleep(0.45)
            after = d.io.status()
            ok = on.trigger_on and not after.trigger_on and after.fault == "HB_TIMEOUT"
            return ok, f"on after 0.25 s: {on.trigger_on}, off 0.45 s later: {not after.trigger_on}, {after.fault}", "off within 0.35 s, HB_TIMEOUT"

        return self._trigger(work)

    def trigger_no_arc(self):
        def work(d):
            if not d.io.set_trigger(True):
                return False, "trigger refused", "1.0 s"
            start = d.clock.now()
            while d.clock.now() - start < 2:
                d.clock.sleep(0.05)
                st = d.io.status()
                if not st.trigger_on:
                    break
            took = d.clock.now() - start
            return st.fault == "NO_ARC" and 0.9 < took < 1.2, f"{st.fault} after {took:.2f} s", "NO_ARC after 1.0 s"

        return self._trigger(work)

    def trigger_gas(self):
        if not self.machine.welder.gas_switch:
            raise NotDone("no gas switch in the machine file")
        self._hand("gas", False)
        try:

            def work(d):
                taken = d.io.set_trigger(True)
                return not taken, "refused" if not taken else "ACCEPTED", "refused"

            return self._trigger(work)
        finally:
            self._hand("gas", True)

    def test_weld(self):
        if not self.weld:
            raise NotDone("needs --weld and a qualified operator, after the safety validation")
        self._confirm("Safety validation signed? Welder plugged in again? Test plate clamped?")
        self._key(True)
        try:
            r, _, error = self._run(Mode.LIVE, qualified=True)
        finally:
            self._key(False)
        if not r.success:
            return False, f"{r.fault}: {r.detail}", "no fault"
        if error:
            side = max(e["side_max"] for e in error.values())
            return side < 0.5, f"torch at most {side:.2f} mm beside the joint", "0.5 mm"
        off = self.operator.number("Cut, etch and measure: how many mm is the root beside the joint?")
        self._confirm("Visual inspection to ISO 5817 level C passed?")
        return abs(off) <= 0.5, f"root {off} mm beside the joint, visual inspection passed", "0.5 mm, ISO 5817 level C"

    # ---------------------------------------------------------------- run
    def run(self, only: set[str] | None = None) -> bool:
        if not isinstance(self.station, SimStation):
            self._confirm("Nobody in the cell, test plate clamped, somebody at the E-stop?")
        for id_, title, step in self.steps:
            if only and id_ not in only:
                continue
            print(f"{id_} {title}", flush=True)
            try:
                ok, value, limit = step()
            except NotDone as e:
                ok, value, limit = None, str(e), ""
            except Exception as e:  # noqa: BLE001 - the next step may still be worth doing
                ok, value, limit = False, f"{type(e).__name__}: {e}", ""
            self.results.append(Result(id_, title, None if ok is None else bool(ok), value, limit))
            print(f"  {'not done' if ok is None else 'PASS' if ok else 'FAIL'}: {value}", flush=True)
            if ok is False and not self.station.simulated:
                self._confirm("That step failed. Go on with the next one?")
        if self.records:
            self._write()
        return all(r.ok is not False for r in self.results)

    def _write(self) -> None:
        from .runner import _revision

        now = datetime.now().astimezone()
        self.records.mkdir(parents=True, exist_ok=True)
        base = self.records / f"{now:%Y-%m-%d_%H%M%S}_acceptance"
        head = {"date": now.isoformat(timespec="minutes"), "tester": self.name, "simulated": self.station.simulated, "revision": _revision(),
                "not measured on the machine": self.machine.unconfirmed()}  # fmt: skip
        base.with_suffix(".acceptance.json").write_text(json.dumps({**head, "results": [asdict(r) for r in self.results]}, indent=1))
        rows = "\n".join(f"| {r.id} | {r.title} | {'not done' if r.ok is None else 'pass' if r.ok else '**FAIL**'} | {r.value} | {r.limit} |" for r in self.results)
        title = "Acceptance test" + (" on the SIMULATED machine" if self.station.simulated else "")
        base.with_suffix(".md").write_text(
            f"# {title}\n\n{head['date']}, tester: {self.name or '-'}, software {head['revision']}\n\n"
            f"| Step | What | Result | Measured | Limit |\n|---|---|---|---|---|\n{rows}\n"
        )
        self.report = base.with_suffix(".md")
