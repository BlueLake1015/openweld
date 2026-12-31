"""Write a KiCad 7 schematic from Python: symbols from KiCad's library, wires, labels."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

SYMBOLS = Path("/usr/share/kicad/symbols")


def parse(text: str) -> list:
    """S-expression to nested lists. Quoted strings keep their quotes."""
    stack: list[list] = [[]]
    for tok in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()]+', text):
        if tok == "(":
            stack.append([])
        elif tok == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(tok)
    return stack[0][0]


def dump(x) -> str:
    return "(" + " ".join(dump(v) if isinstance(v, list) else v for v in x) + ")"


@lru_cache
def _library(name: str) -> dict[str, list]:
    tree = parse((SYMBOLS / f"{name}.kicad_sym").read_text())
    return {s[1].strip('"'): s for s in tree if isinstance(s, list) and s[0] == "symbol"}


def symbol(lib_id: str) -> list:
    """A symbol ready to embed in a schematic, with `extends` resolved."""
    lib, name = lib_id.split(":")
    s = _library(lib)[name]
    base = next((e[1].strip('"') for e in s if isinstance(e, list) and e[0] == "extends"), None)
    if base:
        props = {p[1]: p for p in s if isinstance(p, list) and p[0] == "property"}
        merged = []
        for e in _library(lib)[base]:
            if isinstance(e, list) and e[0] == "property":
                e = props.pop(e[1], e)
            elif isinstance(e, list) and e[0] == "symbol":
                e = [e[0], e[1].replace(f'"{base}_', f'"{name}_', 1), *e[2:]]
            merged.append(e)
        s = merged
    return [s[0], f'"{lib_id}"', *s[2:]]


def pins(sym: list) -> dict[int, dict[str, tuple[float, float, float]]]:
    """Pins by unit: number -> (x, y, angle) in library coordinates (y up)."""
    out: dict[int, dict] = {}
    for sub in sym:
        if not (isinstance(sub, list) and sub[0] == "symbol"):
            continue
        unit = int(sub[1].strip('"').split("_")[-2])
        for p in sub:
            if isinstance(p, list) and p[0] == "pin":
                at = next(e for e in p if isinstance(e, list) and e[0] == "at")
                number = next(e for e in p if isinstance(e, list) and e[0] == "number")[1].strip('"')
                out.setdefault(unit, {})[number] = tuple(map(float, at[1:4]))
    shared = out.pop(0, {})
    return {u: {**shared, **p} for u, p in (out or {1: {}}).items()}


def _r(v: float) -> float:
    return round(v, 3) + 0.0


class Sheet:
    def __init__(self, name: str, title: str, paper: str, custom: dict[str, list]):
        self.name, self.title, self.paper, self.custom = name, title, paper, custom
        self.root = str(uuid5(NAMESPACE_URL, f"openweld/{name}"))
        self.symbols: dict[str, list] = {}
        self.at: dict[str, tuple] = {}  # "R1.2" -> (x, y, outward dx, dy)
        self.items: list[str] = []
        self.segments: list[tuple] = []
        self.labels: list[tuple] = []
        self.parts: dict[str, dict] = {}
        self.used: set[str] = set()

    def uid(self, key: str) -> str:
        return str(uuid5(NAMESPACE_URL, f"openweld/{self.name}/{key}"))

    def part(self, ref, lib, value, footprint, x, y, rot=0, unit=1, text=None, **fields) -> None:
        if lib not in self.symbols:
            self.symbols[lib] = self.custom[lib] if lib in self.custom else symbol(lib)
        by_unit = pins(self.symbols[lib])
        turn = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}[rot]
        numbers = by_unit[unit]
        for number, (px, py, a) in numbers.items():
            qx, qy = px * turn[0] - py * turn[1], px * turn[1] + py * turn[0]
            ux, uy = {0: (-1, 0), 90: (0, -1), 180: (1, 0), 270: (0, 1)}[int(a) % 360]
            vx, vy = ux * turn[0] - uy * turn[1], ux * turn[1] + uy * turn[0]
            self.at[f"{ref}.{number}"] = (_r(x + qx), _r(y - qy), vx, -vy)
        tx, ty = text or (2.0, -1.0)
        size = "(effects (font (size 1.1 1.1)) (justify left))"
        hide = "(effects (font (size 1 1)) hide)"
        ta = 90 if rot in (90, 270) else 0  # keeps the text level on a turned symbol
        props = [
            f'(property "Reference" "{ref}" (at {_r(x + tx)} {_r(y + ty)} {ta}) {size})',
            f'(property "Value" "{value}" (at {_r(x + tx)} {_r(y + ty + 2)} {ta}) {size})',
            f'(property "Footprint" "{footprint}" (at {x} {y} 0) {hide})',
            *(f'(property "{k}" "{v}" (at {x} {y} 0) {hide})' for k, v in fields.items()),
        ]
        rows = " ".join(f'(pin "{n}" (uuid {self.uid(f"{ref}.{n}")}))' for n in numbers)
        self.items.append(
            f'(symbol (lib_id "{lib}") (at {x} {y} {rot}) (unit {unit}) (in_bom yes) (on_board yes) (dnp no) '
            f'(uuid {self.uid(f"{ref}/{unit}")}) {" ".join(props)} {rows} '
            f'(instances (project "{self.name}" (path "/{self.root}" (reference "{ref}") (unit {unit})))))'
        )
        self.parts.setdefault(ref, {"value": value, "footprint": footprint, **fields})

    def _point(self, p) -> tuple[float, float]:
        if isinstance(p, str):
            self.used.add(p)
            return self.at[p][:2]
        return (_r(p[0]), _r(p[1]))

    def wire(self, *points, first="h") -> None:
        """Connect pins or points with right-angled wires. `first`: leave horizontally or vertically."""
        pts = [self._point(p) for p in points]
        for a, b in zip(pts, pts[1:], strict=False):
            corner = (b[0], a[1]) if first == "h" else (a[0], b[1])
            for u, v in ((a, corner), (corner, b)):
                if u != v:
                    self.segments.append((u, v))

    def label(self, net: str, *where, stub: float = 2.54, side=None) -> None:
        """Name a net at one or more pins (with a short wire) or points."""
        for p in where:
            x, y = self._point(p)
            dx, dy = side or (self.at[p][2:] if isinstance(p, str) else (0, 0))
            if stub and (dx or dy):
                end = (_r(x + dx * stub), _r(y + dy * stub))
                self.segments.append(((x, y), end))
                x, y = end
            angle = {(1, 0): 0, (0, -1): 90, (-1, 0): 180, (0, 1): 270}.get((round(dx), round(dy)), 0)
            self.labels.append((net, x, y, angle))

    def nc(self, *where: str) -> None:
        for p in where:
            x, y = self._point(p)
            self.items.append(f"(no_connect (at {x} {y}) (uuid {self.uid('nc' + p)}))")

    def text(self, x, y, text: str, size=2.0) -> None:
        text = text.replace("\n", "\\n")
        self.items.append(
            f'(text "{text}" (at {x} {y} 0) (effects (font (size {size} {size})) (justify left bottom)) (uuid {self.uid("t" + text + str(x))}))'
        )

    def box(self, x0, y0, x1, y1) -> None:
        pts = " ".join(f"(xy {a} {b})" for a, b in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)))
        self.items.append(f"(polyline (pts {pts}) (stroke (width 0.15) (type dash)) (uuid {self.uid(f'b{x0}{y0}')}))")

    def _split(self) -> tuple[set, set]:
        """Cut wires where another wire ends on them, and find where dots are needed."""
        ends = {p for s in self.segments for p in s} | {(x, y) for _, x, y, _ in self.labels}
        ends |= {self.at[p][:2] for p in self.used}
        cut = set()
        for a, b in self.segments:
            on = [
                p for p in ends
                if min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
            ]  # fmt: skip
            on.sort(key=lambda p: (abs(p[0] - a[0]) + abs(p[1] - a[1])))
            for u, v in zip(on, on[1:], strict=False):
                cut.add((min(u, v), max(u, v)))
        count: dict[tuple, int] = {}
        for s in cut:
            for p in s:
                count[p] = count.get(p, 0) + 1
        for p in self.used:
            q = self.at[p][:2]
            count[q] = count.get(q, 0) + 1
        return cut, {p for p, n in count.items() if n > 2}

    def write(self, path: Path) -> None:
        cut, dots = self._split()
        out = [
            f"(kicad_sch (version 20230121) (generator openweld) (uuid {self.root}) (paper \"{self.paper}\")",
            f'(title_block (title "{self.title}") (company "OpenWeld, CERN-OHL-S-2.0"))',
            "(lib_symbols " + "\n".join(dump(s) for s in self.symbols.values()) + ")",
        ]
        for a, b in sorted(cut):
            out.append(
                f"(wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid {self.uid(f'w{a}{b}')}))"
            )
        for p in sorted(dots):
            out.append(f"(junction (at {p[0]} {p[1]}) (diameter 0) (color 0 0 0 0) (uuid {self.uid(f'j{p}')}))")
        for i, (net, x, y, angle) in enumerate(self.labels):
            just = "right" if angle in (180, 270) else "left"
            out.append(
                f'(label "{net}" (at {x} {y} {angle}) (effects (font (size 1.1 1.1)) (justify {just} bottom)) (uuid {self.uid(f"l{i}{net}")}))'
            )
        out += self.items
        out.append('(sheet_instances (path "/" (page "1"))))')
        path.write_text("\n".join(out) + "\n")
