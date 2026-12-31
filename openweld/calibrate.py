"""Measure the machine with itself: scanner position, torch coupling, homing and Z brake.

A steel pin replaces the contact tip. It is as long as contact tip plus wire, so its end
sits where the wire tip should be. The touch circuit tells when it touches the plate.

    scanner   the scanner looks at a groove and a plate end, then the pin touches the same places.
              The difference is the mounting error of the scanner: along, sideways, height, delay.
    torch     trip and seat the coupling by hand a few times. The pin must come back to the same place.
    home      home a few times. The pin must come back to the same place.
    brake     the motor pulls against the closed Z brake. The brake must win.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np
import yaml

from .machine import Machine, load_machine
from .tracking.groove import NoGroove, detect
from .weld import Job, Mode, Seam, WeldFault, WeldSequence

LIMITS = {"offset_y_mm": 0.15, "offset_z_mm": 0.2, "lead_mm": 1.0, "clock_offset_s": 0.01}  # good enough, no new values needed
REPEAT_MM = 0.15  # torch coupling and homing


@dataclass
class ScannerResult:
    old: dict
    new: dict
    spread: dict

    @property
    def change(self) -> dict:
        return {k: self.new[k] - self.old[k] for k in self.old}

    @property
    def good(self) -> bool:
        """The old values were right."""
        return all(abs(v) <= LIMITS[k] for k, v in self.change.items())


@dataclass
class RepeatResult:
    points: list[tuple[float, float]]  # sideways and height

    @property
    def spread(self) -> tuple[float, float]:
        return tuple(float(np.ptp([p[i] for p in self.points])) for i in (0, 1))

    @property
    def good(self) -> bool:
        return max(self.spread) <= REPEAT_MM


class Calibration(WeldSequence):
    """Uses the supervision, the safe stop and the moves of the welding sequence. The arc is impossible: key in DRY."""

    TOUCH_SPEED = 1.5
    DEPTH = 2.5  # of the pin below the plate surface when it touches the groove walls

    def __init__(self, *args, pin_radius: float = 1.0, **kw):
        super().__init__(*args, mode=Mode.DRY_RUN, **kw)
        self.r = pin_radius

    # ------------------------------------------------------------- frame
    def perform(self, job: Job, work):
        """Prepare, run `work(seam)`, and end safely whatever happens."""
        self.job, self.events, self._t0 = job, [], self.clock.now()
        groove = job.wps.groove
        room = groove.gap_mm + 2 * (groove.depth_mm - self.DEPTH) * groove.wall
        if 2 * self.r > room - 1.0:
            raise WeldFault("PREFLIGHT", f"the pin is too thick for this groove, {room - 1:.1f} mm at most")
        self._enter("PREPARE")
        self._ask("Key in DRY? Calibration pin in place of the contact tip, clean and tight? Test plate with groove clamped, clean at the groove?")
        problems = [p for p in self.preflight(job) if "WARN" not in p]
        if problems:
            raise WeldFault("PREFLIGHT", "; ".join(problems))
        try:
            self._enter("ARM")
            self.gantry.allow_door(False)
            self._configure(job.wps)
            if not self.io.arm():
                raise WeldFault("ARM_REFUSED", "supervisor refused to arm")
            result = work(job.seams[0])
            self._to(z=min(self.g.z + self.machine.safe_lift_mm, self.machine.axes["Z"].max))
            self.io.set_sense(False)
            self.io.disarm()
            return result
        except WeldFault as f:
            self._safe_stop(f)
            raise
        except Exception as e:
            self._safe_stop(WeldFault("DEVICE", f"{type(e).__name__}: {e}"))
            raise
        finally:
            self.gantry.allow_door(True)

    # ----------------------------------------------------------- touching
    def _sense(self) -> None:
        if not self.io.set_sense(True):
            raise WeldFault("TOUCH_CIRCUIT", "supervisor refused the touch circuit")
        self._wait(0.1)
        if self.st.touch:
            raise WeldFault("TOUCH_CIRCUIT", "contact although the pin is in the air")

    def _free_to(self, **goal) -> None:
        """A move that must not touch anything."""
        self._watch_contact = True
        try:
            self._to(**goal)
        except WeldFault as f:
            if f.code == "DRAG":
                raise WeldFault("DRAG", "the pin touched something on the way. Is the plate where the job says?") from None
            raise
        finally:
            self._watch_contact = False

    def _seek(self, axis: str, to: float, speed: float | None = None) -> float:
        """Move one axis until the pin touches. Returns the position and backs off a little."""
        start = {"x": self.g.x, "y": self.g.y, "z": self.g.z}[axis]
        contact: list[float] = []

        def hit():
            if self.st.touch and not contact:
                contact.append({"x": self.g.x, "y": self.g.y, "z": self.g.z}[axis])
            return bool(contact)

        if not self._to(**{axis: to}, speed=speed or self.TOUCH_SPEED, each=hit):
            raise WeldFault("NO_CONTACT", f"the pin did not touch anything along {axis.upper()} between {start:.1f} and {to:.1f} mm")
        back = np.sign(start - contact[0]) * min(1.0, abs(start - contact[0]))
        self._to(**{axis: contact[0] + back}, speed=5.0)
        self._wait(0.05)
        return contact[0]

    def pin_groove(self, x: float, y: float, surface: float) -> tuple[float, float]:
        """Groove centre and plate height at x, by touch. `y` and `surface` are where it should be."""
        side = self.job.wps.groove.width_mm / 2 + 4 + self.r
        self.io.set_sense(False)
        self._above(x, y - side, surface)
        self._sense()
        heights = []
        for k, s in enumerate((-side, side)):
            if k:
                self._free_to(z=surface + self.job.clear_mm)
                self._free_to(y=y + s)
            heights.append(self._seek("z", surface - 3))
        top = float(np.mean(heights))
        self._free_to(z=top + 1.5)
        self._free_to(y=y)
        try:
            self._free_to(z=top - self.DEPTH, speed=3.0)
        except WeldFault as f:
            if f.code != "DRAG":
                raise
            raise WeldFault("NO_CONTACT", "the groove is not where the scanner says. Measure the scanner position by hand first") from None
        reach = self.job.wps.groove.width_mm
        low = self._seek("y", y - reach)
        self._free_to(y=y)
        high = self._seek("y", y + reach)
        self._free_to(y=(low + high) / 2)
        self._free_to(z=top + self.job.clear_mm)
        return (low + high) / 2, top

    # ----------------------------------------------------------- scanning
    def _look(self, x: float, y: float, surface: float, frames: int = 40) -> tuple[float, float]:
        """Mean groove position at x from the standing scanner, with the present settings."""
        s = self.machine.scanner
        self._above(x - s.lead_mm, y, surface)
        self._wait(s.max_latency_s)
        self._frames("SCAN")
        found, bad = [], ""
        end = self.clock.now() + 4 * frames / s.rate_hz
        while len(found) < frames:
            self._tick()
            for p in self._frames("SCAN"):
                try:
                    fit = detect(p.y_mm, p.z_mm, self.job.wps.groove)
                    found.append((self.g.y + s.offset_y_mm + fit.y_mm, self.g.z + s.offset_z_mm + fit.z_mm))
                except NoGroove as e:
                    bad = str(e)
            if self.clock.now() > end:
                raise WeldFault("SCAN", f"the scanner does not see the groove at X {x:.0f}: {bad or 'no frames'}")
        return tuple(np.median(found, axis=0))

    def _edge(self, near: float, y: float, surface: float, speed: float) -> float:
        """X of the plate end as the moving scanner sees it. Negative speed: moving in -X."""
        s = self.machine.scanner
        way = np.sign(speed) * 8
        self._above(near - s.lead_mm - way, y, surface)
        self._wait(0.2)
        self._frames("SCAN")
        seen: list[tuple[float, bool]] = []

        def collect():
            for p in self._frames("SCAN"):
                pose = self.gantry.pose_at(p.capture_s - s.clock_offset_s)
                if pose:
                    seen.append((pose[0] + s.lead_mm, np.isfinite(p.z_mm).mean() > 0.4))

        self._to(x=near - s.lead_mm + way, speed=abs(speed), each=collect)
        self._wait(s.max_latency_s)
        collect()
        on = np.array([v for _, v in seen])
        flips = np.flatnonzero(on[1:] != on[:-1])
        if len(flips) != 1:
            raise WeldFault("SCAN", "the scanner does not see one clear plate end. Clean the plate and the window")
        i = int(flips[0])
        return (seen[i][0] + seen[i + 1][0]) / 2

    # ------------------------------------------------------- the measurements
    def scanner_position(self, seam: Seam, edge_x: float) -> ScannerResult:
        """`edge_x`: about where the plate begins."""
        s = self.machine.scanner
        y0, z0 = seam.start[1], seam.start[2]
        self._enter("SCANNER")
        sideways, height = [], []
        for x in (seam.start[0] + 25, seam.end[0] - 25):
            y, z = self._look(x, y0, z0)
            pin_y, pin_z = self.pin_groove(x, y, z)
            sideways.append(pin_y - y)
            height.append(pin_z - z)
            self._log("station", x=x, sideways=round(sideways[-1], 3), height=round(height[-1], 3))
        self.io.set_sense(False)
        beside = y0 + self.job.wps.groove.width_mm / 2 + 6
        # A slow pass shows where the plate ends, fast ones show the delay. Several passes average out
        # the distance the scanner moves between two frames.
        slow, fast = 4.0, min(20.0, self.machine.plan_speed("X"))
        at = {v: np.array([[self._edge(edge_x + k * 0.13, beside, z0, d * v) for d in (1, -1)] for k in range(n)]) for v, n in ((slow, 2), (fast, 4))}
        gap = {v: float(np.mean(e[:, 0] - e[:, 1])) for v, e in at.items()}
        delay = (gap[fast] - gap[slow]) / (2 * (fast - slow))
        edge = float(np.mean(at[slow]))
        self._above(edge - 8, beside, z0)
        self._sense()
        self._free_to(z=z0 + np.mean(height) - 2.0, speed=5.0)
        touch = self._seek("x", edge + 6) + self.r
        self._to(x=edge - 8)
        old = {k: getattr(s, k) for k in LIMITS}
        change = {"offset_y_mm": np.mean(sideways), "offset_z_mm": np.mean(height), "lead_mm": touch - edge, "clock_offset_s": delay}
        new = {k: round(old[k] + float(change[k]), 4 if k.endswith("_s") else 3) for k in old}
        spread = {"offset_y_mm": float(np.ptp(sideways)), "offset_z_mm": float(np.ptp(height)), "lead_mm": float(np.ptp(at[slow][:, 0]))}
        return ScannerResult(old, new, spread)

    def repeat(self, seam: Seam, times: int, between) -> RepeatResult:
        """Touch the same groove again and again. `between(n)` runs before every new try."""
        self._enter("REPEAT")
        x, points = seam.start[0] + 25, []
        for n in range(times):
            if n:  # hands may go into the cell, so nothing stays armed
                self.io.disarm()
                self.gantry.allow_door(True)
                self.phase = "PREPARE"
                between(n)
                self.gantry.allow_door(False)
                self.phase = "REPEAT"
                if not self.io.arm():
                    raise WeldFault("ARM_REFUSED", "supervisor refused to arm. Is the coupling seated, the door closed and the reset pressed?")
                self._check()
            y, z = points[0] if points else (seam.start[1], seam.start[2])
            points.append(self.pin_groove(x, y, z))
            self.io.set_sense(False)
            self._to(z=min(self.g.z + self.machine.safe_lift_mm, self.machine.axes["Z"].max))
            self._log("point", n=n, y=round(points[-1][0], 3), z=round(points[-1][1], 3))
        return RepeatResult([tuple(map(float, p)) for p in points])


def brake_test(gantry, clock, pull_mm: float = 2.0) -> tuple[bool, float]:
    """The motor tries to raise the head against the closed brake. Returns (holds, movement in mm).

    LinuxCNC stops with a following error when the brake holds. That is the good result,
    and the machine has to be switched on again afterwards.
    """
    before = gantry.state()
    gantry.hold_brake(True)
    try:
        clock.sleep(0.3)
        gantry.follow(np.array([before.nominal, (*before.nominal[:2], before.nominal[2] + pull_mm)]), 1.0)
        end = clock.now() + pull_mm + 3
        moved = 0.0
        while clock.now() < end:
            clock.sleep(0.02)
            g = gantry.state()
            moved = max(moved, abs(g.z - before.z))
            if g.fault or not g.moving:
                break
        return bool(g.fault) and moved < 0.5, round(moved, 3)
    finally:
        gantry.hold_brake(False)


# ----------------------------------------------------------------- machine file
def write_values(path: Path, values: dict[str, float], confirm: str = "", name: str = "") -> None:
    """Change single numbers in the machine file and keep all comments. `values`: {"scanner.lead_mm": 60.2}."""
    lines = path.read_text().splitlines()
    for key, value in values.items():
        section, _, item = key.partition(".")
        inside, done = not item, False
        for i, line in enumerate(lines):
            if re.match(r"\S", line) and item:
                inside = line.startswith(section + ":")
            wanted = rf"(\s+{item}:\s*)" if item else rf"({section}:\s*)"
            if inside and (m := re.match(wanted + r"(\S+)(.*)$", line)):
                lines[i] = f"{m[1]}{value}{m[3]}"
                done = True
                break
        if not done:
            raise ValueError(f"{path}: {key} not found")
    if confirm:
        if not name.strip():
            raise ValueError("a confirmation needs a name")
        i = next(i for i, line in enumerate(lines) if line.startswith("confirmed:"))
        comment = m[0] if (m := re.search(r"\s+#.*$", lines[i])) else ""
        have = yaml.safe_load(lines[i])["confirmed"] or {}
        have[confirm] = f"{date.today().isoformat()} {name.strip()}"
        lines[i] = "confirmed: " + yaml.safe_dump(have, default_flow_style=True, width=1000, allow_unicode=True).strip() + comment
    text = "\n".join(lines) + "\n"
    new = path.with_suffix(".new")
    new.write_text(text)
    load_machine(new)  # refuses values that make no sense
    new.replace(path)


def with_scanner(machine: Machine, values: dict) -> Machine:
    return replace(machine, scanner=replace(machine.scanner, **values))
