"""Play the cabinet circuit with switches, relays and single faults.

This runs on the same data as the drawings. For every single fault it asks two things:
does an E-stop or an opened door still remove motor power, set the Z brake and stop the
arc, and is the fault noticed before the machine can run again? It is a wiring check,
not a safety validation: it knows nothing about failure rates or common causes.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from dataclasses import dataclass, field

from .circuit import SHEETS, Net, Two, Wiring, solve

RELAYS = ("KM1", "KM2", "KM3", "KM4", "K1", "K2", "K5")
# The supervisor board seen from outside: fuses and low-side switches (see the board schematic).
BOARD_LINKS = [("A2:X1.1", "A2:X2.1"), ("A2:X1.1", "A2:X2.6"), ("A2:X1.1", "A2:X2.11"), ("A2:X1.1", "A2:X3.3"), ("A2:X1.4", "A2:X3.1")]
BOARD_SWITCHES = {"trigger": "A2:X3.2", "sense": "A2:X3.4", "welder": "A2:X3.5", "fan": "A2:X5.2", "unlock": "A2:X5.3"}
CARD_SWITCHES = {"brake": ("A1:TB5.14", "A1:TB5.13"), "motion-ok": ("A1:TB5.16", "A1:TB5.15"), "door-idle": ("A1:TB5.18", "A1:TB5.17")}


@dataclass
class Faults:
    stuck: set = field(default_factory=set)  # relays whose NO contacts have welded (NC stay open: forcibly guided)
    dead: set = field(default_factory=set)  # coils that no longer pull in
    closed: set = field(default_factory=set)  # single contacts that stay closed, "S1:11"
    open: set = field(default_factory=set)  # elements that never conduct, "S1:11"
    short: list = field(default_factory=list)  # pairs of nets touching each other
    on: set = field(default_factory=set)  # firmware or card outputs that stay on


class Machine:
    """State of every switch and relay. `settle` finds the state the circuit ends up in."""

    def __init__(self, faults: Faults | None = None, wiring: Wiring | None = None):
        self.f = faults or Faults()
        self.w = wiring or solve()
        self.net = {p.id: n for n, pins in self.w.nets.items() for p in pins}
        self.elements = [e for s in SHEETS for c in s.columns for e in c if isinstance(e, Two)]
        self.pressed: set = set()  # E-stops pressed, buttons held
        self.key_live = False
        self.locked = self.closed = True  # door
        self.want = {"trigger": False, "sense": False, "welder": True, "fan": False, "unlock": False,
                     "brake": False, "motion-ok": False, "door-idle": False}  # fmt: skip
        self.pulled: set = set()
        self.k0 = False
        self.k0_ready = True  # both channels have been open since the last stop
        self.start_seen = False
        self.settle()

    # ---------------------------------------------------------- contacts
    def _closed(self, e: Two) -> bool:
        key = f"{e.dev}:{e.a}"
        if key in self.f.open:
            return False
        if key in self.f.closed:
            return True
        if e.kind == "fuse":
            return True
        if e.dev in ("S1", "S2"):
            return e.dev not in self.pressed
        if e.dev == "S3":
            return {"1": self.closed and self.locked, "3": self.closed and self.locked, "5": self.closed}[e.a]
        if e.dev == "S4":
            return self.key_live
        if e.dev in ("S5", "S6"):
            return e.dev in self.pressed
        if e.dev == "K0":
            return self.k0 if e.kind == "no" else not self.k0
        if e.dev in RELAYS:
            up = e.dev in self.pulled or e.dev in self.f.stuck
            return up if e.kind in ("no", "main") else not up
        return True  # field switches are fine unless a fault says otherwise

    def _joined(self):
        parent: dict = {}

        def find(a):
            parent.setdefault(a, a)
            while parent[a] != a:
                a = parent[a]
            return a

        def join(a, b):
            parent[find(a)] = find(b)

        for e in self.elements:
            if e.kind in ("no", "nc", "main", "fuse") and self._closed(e):
                join(self.net[e.top.id], self.net[e.bottom.id])
        for a, b in BOARD_LINKS:
            join(self.net[a], self.net[b])
        for name, pin in BOARD_SWITCHES.items():
            if self.want[name] or name in self.f.on:
                join(self.net[pin], "0V")
        for name, (a, b) in CARD_SWITCHES.items():
            if self.want[name] or name in self.f.on:
                join(self.net[a], self.net[b])
        for a, b in self.f.short:
            join(a, b)
        return find

    def settle(self) -> Machine:
        for _ in range(40):
            find = self._joined()
            plus, minus = find("24V"), find("0V")
            if plus == minus:
                raise RuntimeError("24 V shorted to 0 V: the fuse blows")
            live = lambda net: find(net) == plus  # noqa: E731
            pulled = set()
            for e in self.elements:
                if e.kind == "coil" and e.dev not in self.f.dead and live(self.net[e.top.id]) and find(self.net[e.bottom.id]) == minus:
                    pulled.add(e.dev)
            n = self.net
            one = find(n["K0:S11"]) == find(n["K0:S12"])
            two = find(n["K0:S21"]) == find(n["K0:S22"])
            powered = live(n["K0:A1"])
            crossed = find(n["K0:S11"]) == find(n["K0:S21"])  # short detection
            start = find(n["K0:S12"]) == find(n["K0:S34"])
            k0, ready = self.k0, self.k0_ready
            if not (one and two and powered) or crossed:
                k0 = False
                ready = ready or not (one or two)
                if self.k0:
                    ready = not (one or two)
            elif ready and self.start_seen and not start:  # monitored start: acts when the button is let go
                k0 = True
            self.start_seen = start
            state = (pulled, k0, ready, self.closed and "S3" not in pulled)
            if state == (self.pulled, self.k0, self.k0_ready, self.locked):
                return self
            self.pulled, self.k0, self.k0_ready, self.locked = state
        raise RuntimeError("relays never settle")

    # -------------------------------------------------------- operations
    def set(self, **want) -> Machine:
        self.want.update({k.replace("_", "-"): v for k, v in want.items()})
        return self.settle()

    def press(self, *names) -> Machine:
        self.pressed |= set(names)
        return self.settle()

    def release(self, *names) -> Machine:
        self.pressed -= set(names)
        return self.settle()

    def reset(self) -> bool:
        self.press("S5")
        self.release("S5")
        return self.k0

    def door(self, closed: bool) -> Machine:
        self.closed = closed
        return self.settle()

    # ------------------------------------------------------------ results
    @property
    def motor_power(self) -> bool:
        return self._joined()(self.net["G2:V+"]) == self._joined()("36V")

    @property
    def brake_open(self) -> bool:
        return "Y1" in self.pulled

    @property
    def trigger(self) -> bool:
        find = self._joined()
        return find(self.net["W1:TRIG1"]) == find(self.net["W1:TRIG2"])

    @property
    def welder_mains(self) -> bool:
        return "KM3" in self.pulled or "KM3" in self.f.stuck

    @property
    def arc_possible(self) -> bool:
        return self.trigger and self.welder_mains


    def barriers(self) -> dict[str, list[bool]]:
        """For each danger the independent things that hold it off right now."""
        find = self._joined()
        up = self.pulled | self.f.stuck
        n = self.net
        return {
            "arc": [not self.trigger, not self.welder_mains],
            "motion": ["KM1" not in up, "KM2" not in up],
            "brake": [find("BRAKE+") != find("24V"), find("BRAKE-") != find(n["A2:X1.2"])],
        }

    def complaints(self) -> list[str]:
        """What the supervisor and the motion controller can see for themselves."""
        find = self._joined()
        live = lambda pin: find(self.net[pin]) == find("24V")  # noqa: E731
        out = []
        for name, pin, want in (("K1", "A2:X2.7", "trigger"), ("K2", "A2:X2.8", "sense")):
            commanded = self.want[want] and (name in self.pulled or name in self.f.dead)
            if live(pin) == commanded:
                out.append(f"supervisor sees {name} disagree")
        if live("A1:TB6.7") and live("A1:TB6.11"):
            out.append("controller sees the safe supply on although the relay is off")
        if live("A1:TB6.10") and not live("A1:TB6.7"):
            out.append("controller sees the motor contactors on without the safe supply")
        return out


def welding(faults: Faults | None = None, wiring=None) -> Machine:
    """A machine in the middle of a weld. The fault is there from the start."""
    m = Machine(faults, wiring)
    m.key_live = True
    m.settle()
    m.reset()
    return m.set(brake=True, motion_ok=True, trigger=True, fan=True)


def single_faults() -> dict[str, Faults]:
    out: dict[str, Faults] = {}
    for r in RELAYS:
        out[f"{r} contacts welded"] = Faults(stuck={r})
        out[f"{r} does not pull in"] = Faults(dead={r})
    for e in [e for s in SHEETS for c in s.columns for e in c if isinstance(e, Two)]:
        key = f"{e.dev}:{e.a}"
        if e.kind in ("no", "nc", "main") and e.dev not in RELAYS and e.dev not in ("Q0",):
            out[f"{e.dev} contact {e.a}-{e.b} stays closed"] = Faults(closed={key})
        if e.kind in ("no", "nc", "fuse", "main") and e.dev not in ("Q0",):
            out[f"{e.dev} {e.a}-{e.b} open (contact, fuse or wire)"] = Faults(open={key})
    for name in (*BOARD_SWITCHES, *CARD_SWITCHES):
        out[f"output '{name}' stays on"] = Faults(on={name})
    nets = ["24V_SAFE", "SAFE_KM", "DRIVES_ON", "BRAKE+", "BRAKE-", "S12", "LOCK+", "TRIP"]
    names = {solve().net_of(p): label for p, label in _chain_pins().items()}
    for n in [*nets, *names]:
        out[f"wire {names.get(n, n)} touches +24 V"] = Faults(short=[(n, "24V")])
        if names.get(n) != "K0:S12":
            out[f"wire {names.get(n, n)} touches 0 V"] = Faults(short=[(n, "0V")])
    return out


def _chain_pins():
    from .circuit import Pin

    return {Pin(d, p): f"{d}:{p}" for d, p in (("K1", "A1"), ("K1", "A2"), ("K2", "A1"), ("KM2", "A1"), ("KM3", "A1"), ("KM3", "A2"), ("K5", "A1"), ("K0", "S11"), ("K0", "S21"), ("K0", "S22"), ("K0", "S34"))}  # fmt: skip


DEMANDS = {
    "E-stop cabinet": lambda m: m.press("S1"),
    "E-stop door": lambda m: m.press("S2"),
    "door open": lambda m: m.door(False),
}


def study() -> list[dict]:
    """One row per fault: what still works on demand, and whether the next start is blocked."""
    wiring = solve()
    rows = []
    for name, fault in single_faults().items():
        row = {"fault": name}
        try:
            before = welding(fault, wiring)
        except RuntimeError as e:
            row.update(before="fuse blows", motion="safe", arc="safe", noticed=str(e))
            rows.append(row)
            continue
        row["before"] = "runs" if before.motor_power and before.arc_possible and before.brake_open else "does not run"
        failed = {"motion": [], "arc": [], "brake": []}
        noticed = set(before.complaints())
        if row["before"] != "runs":
            noticed.add("does not run")
        for demand, act in DEMANDS.items():
            m = welding(fault, wiring)
            act(m)
            # Software keeps asking for everything: only the wiring may stop the machine.
            if m.motor_power:
                failed["motion"].append(demand)
            if m.brake_open:
                failed["brake"].append(demand)
            if m.arc_possible:
                failed["arc"].append(demand)
            row["one_left"] = row.get("one_left", False) or any(sum(group) == 1 for group in m.barriers().values())
            noticed |= set(m.complaints())
            m.release("S1", "S2").door(True)
            if not m.reset():
                noticed.add("safety relay refuses the restart")
        row["motion"] = "FAILS: " + ", ".join(failed["motion"]) if failed["motion"] else "stops"
        row["brake"] = "FAILS: " + ", ".join(failed["brake"]) if failed["brake"] else "sets"
        row["arc"] = "FAILS: " + ", ".join(failed["arc"]) if failed["arc"] else "stops"
        # Dry run: with the key in DRY no single fault may allow an arc.
        d = welding(fault, wiring)
        d.key_live = False
        d.settle()
        row["dry"] = "ARC POSSIBLE" if d.arc_possible else "no arc"
        row["noticed"] = "; ".join(sorted(noticed)) or "no"
        rows.append(row)
    return rows
