"""Bent sheet parts: the bent solid and its flat pattern come from the same plates.

A part is a list of flat plates that meet at 90 degrees, plus holes that go through all
of them. Every plate reaches to the outside of the corners it belongs to.
"""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import math
from dataclasses import dataclass, field

import cadquery as cq

from .part import bounds, cut, join


@dataclass
class Sheet:
    t: float  # thickness
    r: float  # inside bend radius
    plates: list
    bends: list  # (parent, child) plate numbers. Plate 0 stays where it is
    cuts: list = field(default_factory=list)
    seams: int = 0  # corners that touch without a bend: weld or seal them

    @property
    def k(self) -> float:
        """Position of the neutral line in the sheet, from DIN 6935. 0.325 for r = t."""
        return min(1.0, 0.65 + 0.5 * math.log10(self.r / self.t)) / 2

    @property
    def deduction(self) -> float:
        """Taken off the sum of the two outside lengths at every bend."""
        return 2 * (self.r + self.t) - self.allowance

    @property
    def allowance(self) -> float:
        return math.pi / 2 * (self.r + self.k * self.t)

    def solid(self) -> cq.Solid:
        return cut(join(*self.plates), *self.cuts)

    def _corner(self, parent, child):
        """Axes and directions of a bend: along the bend, across it on the parent, and up the child."""
        p, c = bounds(self.plates[parent]), bounds(self.plates[child])
        kp, kc = (min(range(3), key=lambda k, b=b: b[k + 3] - b[k]) for b in (p, c))
        if kp == kc:
            raise ValueError("plates of a bend must be at right angles")
        along = 3 - kp - kc
        mid = [0.0] * 3
        mid[along], mid[kc], mid[kp] = (c[along] + c[along + 3]) / 2, c[kc] + self.t / 2, p[kp] + self.t / 2

        def side(plate, k):
            """Which way a plate goes from the corner. It must also fill the corner itself."""
            step = [cq.Vector(*(v + d * (self.t if i == k else 0) for i, v in enumerate(mid))) for d in (-1, 0, 1)]
            low, here, high = (self.plates[plate].isInside(v, 1e-6) for v in step)
            if not here or low == high:
                raise ValueError(f"plates {parent} and {child} do not form a corner")
            return 1 if high else -1

        into, up = side(parent, kc), side(child, kp)
        outside = c[kc] if into > 0 else c[kc + 3]
        return dict(kp=kp, kc=kc, along=along, into=into, up=up, outside=outside,
                    at=(c[kc] + self.t / 2, p[kp] + self.t / 2), ends=(c[along], c[along + 3]))

    def _unfold(self, shape, child):
        """Turn something on a plate into the plane of plate 0."""
        for parent, c in self.bends:
            if c != child:
                continue
            q = self._corner(parent, child)
            a, b = [0.0] * 3, [0.0] * 3
            a[q["kc"]], a[q["kp"]] = q["at"]
            b[:] = a
            b[q["along"]] += 1
            e = {k: cq.Vector(*(float(i == k) for i in range(3))) for k in range(3)}
            turn = e[q["along"]].dot(e[q["kp"]].cross(e[q["kc"]]))  # does +90 take kp to kc?
            shape = shape.rotate(cq.Vector(*a), cq.Vector(*b), -90 * turn * q["into"] * q["up"])
            move = [0.0] * 3
            move[q["kc"]] = -q["into"] * (self.t - self.deduction)
            return self._unfold(shape.translate(cq.Vector(*move)), parent)
        return shape

    def _faces(self):
        out = []
        for i, p in enumerate(self.plates):
            b = bounds(p)
            k = min(range(3), key=lambda k, b=b: b[k + 3] - b[k])
            if abs(b[k + 3] - b[k] - self.t) > 0.01:
                raise ValueError(f"plate {i} is not {self.t} mm thick")
            solid = cut(p, *self.cuts)
            faces = [f for f in solid.Faces() if f.geomType() == "PLANE" and abs(f.Center().toTuple()[k] - b[k]) < 1e-6]
            move = [0.0] * 3
            move[k] = self.t / 2
            out.append(max(faces, key=lambda f: f.Area()).translate(cq.Vector(*move)))
        return out

    def flat(self):
        """Outline face and bend lines in the plane of plate 0, turned onto XY."""
        k = min(range(3), key=lambda k: bounds(self.plates[0])[k + 3] - bounds(self.plates[0])[k])
        thick = cq.Vector(*(float(i == k) for i in range(3)))
        slabs = [cq.Solid.extrudeLinear(self._unfold(f, i), thick) for i, f in enumerate(self._faces())]
        blank = join(*slabs)
        lines = []
        for parent, child in self.bends:
            q = self._corner(parent, child)
            ends = []
            for end in q["ends"]:
                v = [0.0] * 3
                v[q["along"]], v[q["kp"]] = end, q["at"][1]
                v[q["kc"]] = q["outside"] + q["into"] * (self.r + self.t - self.allowance / 2)
                ends.append(cq.Vector(*v))
            up = self._unfold_side(q, parent)
            lines.append((self._unfold(cq.Edge.makeLine(*ends), parent), up))
        turn = {0: ((0, 1, 0), -90), 1: ((1, 0, 0), 90), 2: ((0, 0, 1), 0)}[k]  # + side towards the viewer

        def lay(s):
            return s.rotate(cq.Vector(), cq.Vector(*turn[0]), turn[1])

        flat = lay(blank)
        b = bounds(flat)
        home = cq.Vector(-b[0], -b[1], -b[2])
        top = [f for f in flat.translate(home).Faces() if f.geomType() == "PLANE" and f.normalAt().z > 0.999]
        if len(top) != 1:
            raise ValueError("the flat pattern is not one piece")
        face = top[0].translate(cq.Vector(0, 0, -1))
        return face, [(lay(e).translate(home + cq.Vector(0, 0, b[2])), up) for e, up in lines]

    def _unfold_side(self, q, parent):
        """True if the child bends towards the viewer of the flat pattern."""
        normal = [0.0] * 3
        normal[q["kp"]] = q["up"]
        a = cq.Edge.makeLine(cq.Vector(), cq.Vector(*normal))
        a = self._unfold(a, parent)
        d = a.endPoint() - a.startPoint()
        k = min(range(3), key=lambda k: bounds(self.plates[0])[k + 3] - bounds(self.plates[0])[k])
        return d.toTuple()[k] > 0  # the + side of plate 0 faces the viewer

    def check(self) -> list[str]:
        """Overlapping blank, missing relief cuts and a mass that does not add up."""
        out = []
        face, _ = self.flat()
        plates = self._faces()
        width = sum(q["ends"][1] - q["ends"][0] for q in (self._corner(*b) for b in self.bends))
        expect = sum(f.Area() for f in plates) - width * self.deduction
        if abs(face.Area() - expect) > 0.002 * expect:
            out.append(f"blank {face.Area():.0f} mm2, expected {expect:.0f}: plates overlap when unfolded")
        volume = expect * self.t - width * self.t * (self.t - self.deduction)
        if not self.seams and abs(volume - self.solid().Volume()) > 0.002 * volume:
            out.append(f"volume from the blank {volume:.0f} mm3, from the bent part {self.solid().Volume():.0f}")
        for parent, child in self.bends:
            q = self._corner(parent, child)
            solid = cut(self.plates[parent], *self.cuts)
            for end, side in zip(q["ends"], (-1, 1), strict=True):
                v = [0.0] * 3
                v[q["along"]], v[q["kp"]] = end + side * 0.4, q["at"][1]
                v[q["kc"]] = q["outside"] + q["into"] * (self.r + self.t - 0.4)
                if solid.isInside(cq.Vector(*v), 1e-6):
                    out.append(f"no relief beside the bend between plates {parent} and {child}")
        return out


def write_dxf(sheet: Sheet, path):
    face, lines = sheet.flat()
    doc = cq.exporters.DxfDocument(metadata={"generator": "OpenWeld"})
    doc.add_layer("CUT", color=7).add_layer("BEND_UP", color=3).add_layer("BEND_DOWN", color=1)
    doc.add_shape(cq.Workplane(obj=face).wires(), layer="CUT")
    for edge, up in lines:
        doc.add_shape(cq.Workplane(obj=edge), layer="BEND_UP" if up else "BEND_DOWN")
    doc.document.saveas(str(path))
