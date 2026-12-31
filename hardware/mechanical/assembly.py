"""Everything placed together, with the wire tip at machine zero."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from functools import lru_cache

import cadquery as cq

from . import base, chains, drives, fixture, guard, head, mounts
from .part import Item, Part


def parts() -> list[Part]:
    """Every part to make for this design. Parts of the original machine are extra."""
    made = [*head.parts(), *fixture.parts(), *drives.parts(), *chains.parts(), *guard.parts(), *mounts.parts()]
    order = "HFDG"
    return sorted(made, key=lambda p: (order.index(p.ref[0]), p.ref))


@lru_cache(maxsize=1)
def new_items() -> list[Item]:
    out = head.items() + drives.items() + chains.items() + guard.items() + mounts.items()
    for it in fixture.items():
        it.shape = it.shape.translate(cq.Vector(*fixture.CENTRE, 0))
        out.append(it)
    names = [i.ref for i in out]
    if len(set(names)) != len(names):
        raise ValueError("two items share a name")
    return out


@lru_cache(maxsize=1)
def original_items() -> list[Item]:
    names = base.inventory()
    colors = {"fixed": "lightgray", "Y": "lightsteelblue", "XY": "sandybrown", "XYZ": "darkseagreen"}
    return [
        Item(f"A{i} {names[i]['product']}", drives.at_zero(s, g), g, colors[g], made=False)
        for i, (s, g) in base.solids().items()
    ]


def offset(group: str, pose) -> cq.Vector:
    return cq.Vector(*(p if axis in group else 0.0 for p, axis in zip(pose, "XYZ", strict=True)))


def posed(items, pose):
    return [Item(i.ref, i.shape.translate(offset(i.group, pose)), i.group, i.color, i.kg, i.made) for i in items]
