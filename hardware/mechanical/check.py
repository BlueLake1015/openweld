"""Geometry checks: overlaps in the assembly and gaps over the whole travel."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import itertools

import numpy as np

from openweld.machine import load_machine

from . import assembly, chains, drives, fixture, near
from .part import bounds, box, boxes_touch

GAP = 3.0  # mm that must stay free between parts that move past each other
STEP = 15.0  # mm between checked positions inside the region where two boxes meet

_ITEMS: list = []


def travel():
    a = load_machine().axes
    return np.array([[a[k].min - drives.OVERTRAVEL, a[k].max + drives.OVERTRAVEL] for k in "XYZ"])


def region(ba, bb, ga, gb, span, gap):
    """Poses at which two bounding boxes come within `gap`, or None."""
    out = np.array(span, dtype=float)
    for k, axis in enumerate("XYZ"):
        lo, hi = bb[k] - ba[k + 3] - gap, bb[k + 3] - ba[k] + gap  # allowed move of a against b
        ina, inb = axis in ga, axis in gb
        if ina == inb:
            if not lo < 0 < hi:
                return None
        else:
            if inb:
                lo, hi = -hi, -lo
            out[k] = max(out[k, 0], lo), min(out[k, 1], hi)
            if out[k, 0] > out[k, 1]:
                return None
    return out


def boxy(item) -> bool:
    """Extrusions, rails and the table count as solid boxes: stricter, and far faster."""
    return not item.made and any(k in item.ref for k in ("V-Slot", "Linear Rail - MGN", "T-Slot Table"))


def box_distance(a, b) -> float:
    return float(np.linalg.norm([max(0.0, a[k] - b[k + 3], b[k] - a[k + 3]) for k in range(3)]))


def moved(b, v):
    v = v.toTuple()
    return [b[k] + v[k % 3] for k in range(6)]


def _closest(job):
    """Smallest distance over all poses. Exact shapes only where the boxes come close."""
    i, j, poses, gap = job
    a, b = _ITEMS[i], _ITEMS[j]
    ba, bb = bounds(a.shape), bounds(b.shape)
    sa, sb = (box(*q) if boxy(it) else it.shape for it, q in ((a, ba), (b, bb)))
    best = (np.inf, None)
    for p in poses:
        move = assembly.offset(a.group, p) - assembly.offset(b.group, p)
        d = box_distance(moved(ba, move), bb)
        if d < min(gap, best[0]):
            d = sa.translate(move).distance(sb)
        if d < best[0]:
            best = (d, tuple(round(float(v), 1) for v in p))
            if d == 0:
                break
    return a.ref, b.ref, round(best[0], 3), best[1]


def _run(function, jobs, items):
    # In this process on purpose: the CAD library's threads hang in forked workers.
    global _ITEMS
    _ITEMS = items
    return [function(j) for j in jobs]


def grid(area, moving):
    axes = []
    for k, axis in enumerate("XYZ"):
        lo, hi = area[k]
        n = int(np.ceil((hi - lo) / STEP)) + 1 if axis in moving else 1
        axes.append(np.linspace(lo, hi, n) if n > 1 else [lo])
    return list(itertools.product(*axes))


def gaps(items, new, span, gap=GAP, skip=lambda a, b: False):
    """Smallest distance for every pair of a new part with a part that moves against it."""
    boxes = [bounds(i.shape) for i in items]
    jobs = []
    for i, j in itertools.combinations(range(len(items)), 2):
        a, b = items[i], items[j]
        if a.group == b.group or not (i in new or j in new) or skip(a, b):
            continue
        area = region(boxes[i], boxes[j], a.group, b.group, span, gap)
        if area is not None:
            moving = {k for k in "XYZ" if (k in a.group) != (k in b.group)}
            jobs.append((i, j, grid(area, moving), gap))
    jobs.sort(key=lambda j: -len(j[2]))
    return [r for r in _run(_closest, jobs, items) if r[2] < gap], len(jobs), sum(len(j[2]) for j in jobs)


def original_check(span, depth=0.3):
    """Travel at which the original machine's own parts start to meet.

    Uses boxes, so it can report a pair early but never miss one. Pairs that already
    touch in mid travel are guides, nuts and screws and are left out.
    """
    items = assembly.original_items()
    b = np.array([bounds(i.shape) for i in items])
    carried = np.array([[k in i.group for k in "XYZ"] for i in items])
    middle, found = span.mean(axis=1), []
    for i, a in enumerate(items):
        lo, hi = b[i, :3] - b[:, 3:] + depth, b[i, 3:] - b[:, :3] - depth  # overlap for a move of j against i
        rel = carried.astype(int) - carried[i]
        ok = np.ones(len(items), bool)
        start, end = np.tile(span[:, 0], (len(items), 1)), np.tile(span[:, 1], (len(items), 1))
        for k in range(3):
            still = rel[:, k] == 0
            ok &= ~still | ((lo[:, k] < 0) & (hi[:, k] > 0))
            a0 = np.where(rel[:, k] > 0, lo[:, k], -hi[:, k])
            a1 = np.where(rel[:, k] > 0, hi[:, k], -lo[:, k])
            start[:, k] = np.where(still, start[:, k], np.maximum(start[:, k], a0))
            end[:, k] = np.where(still, end[:, k], np.minimum(end[:, k], a1))
        ok &= (start <= end).all(axis=1) & (rel != 0).any(axis=1)
        ok &= ~((start <= middle) & (end >= middle)).all(axis=1)
        for j in np.flatnonzero(ok):
            if j > i:
                area = [[round(float(u), 1), round(float(v), 1)] for u, v in zip(start[j], end[j], strict=True)]
                found.append((a.ref, items[j].ref, "".join(k for k, r in zip("XYZ", rel[j], strict=True) if r), area))
    return found


def known(found) -> bool:
    """Contacts of the original machine that are wanted or only touch as boxes."""
    a, b = (r.split(" ", 1)[1] for r in found[:2])
    pair = {a, b}
    if any("Screw - M3" in n for n in pair) or any("Tee Nut - M3" in n for n in pair):
        return True  # rail screws sit in the rails below the blocks and brackets
    return any("limitSwitch" in n for n in pair)  # flags pressing their switches


def _common(job):
    i, j = job
    a, b = _ITEMS[i], _ITEMS[j]
    return a.ref, b.ref, round(a.shape.intersect(b.shape).Volume(), 3)


def overlaps(items, new, limit=0.05):
    """Pairs in the same motion group that occupy the same space (mm3)."""
    boxes = [bounds(i.shape) for i in items]
    jobs = [
        (i, j) for i, j in itertools.combinations(range(len(items)), 2)
        if items[i].group == items[j].group and (i in new or j in new) and boxes_touch(boxes[i], boxes[j])
    ]
    return [r for r in _run(_common, jobs, items) if r[2] > limit], len(jobs)


def on_purpose(a, b):
    """Collars stop the nut on their screw, and the X flag presses its switch."""
    refs = (a.ref, b.ref)
    return any(r.startswith("stop ") for r in refs) or ("D03" in refs and any("limitSwitch" in r for r in refs))


def fixture_refs():
    return {i.ref for i in fixture.items()}


def machine_check():
    """Head, motors and brackets against the whole machine, without the weld fixture."""
    skip = fixture_refs()
    new = [i for i in assembly.new_items() if i.ref not in skip]
    items = new + assembly.original_items()
    ids = set(range(len(new)))
    return overlaps(items, ids), gaps(items, ids, travel(), skip=on_purpose)


def corridor():
    """Along the seam at welding height: 4 mm to each side, wire down in the root."""
    x, y, z = fixture.job_origin()
    a = load_machine()
    return np.array([[x - a.scanner.lead_mm - 15, a.axes["X"].max], [y - 4, y + 4], [z - 6, z + 40]])


def fixture_check():
    """Head against the fixture: in the seam corridor, and anywhere at transit height."""
    skip = fixture_refs()
    items = [i for i in assembly.new_items() if i.ref in skip or i.group == "XYZ"]
    # The torch works 15 mm above the plates, so it may come closer than other parts.
    ids = set(range(len(items)))
    welding = gaps(items, ids, corridor())
    span = travel()
    span[2, 0] = transit_height()
    return welding, gaps(items, ids, span)


CARRIERS = ("D01", "D05", "D06", "D07", "D08", "V-Slot 20x40x750")  # what the chains rest on or hang from


def chain_check():
    """Cable chains change shape as they move, so check them position by position.

    3 mm of free space to everything, except the brackets that carry them.
    """
    skip = fixture_refs()
    items = [i for i in assembly.new_items() if i.ref not in skip] + assembly.original_items()
    axes, found = load_machine().axes, {}
    boxes = np.array([bounds(i.shape) for i in items])
    grid = {k: np.linspace(axes[k].min, axes[k].max, n) for k, n in (("X", 9), ("Y", 9), ("Z", 5))}
    for name, group in itertools.product(chains.LINKS, ("fixed", "Y", "XY", "XYZ")):
        own = np.array([i.group == group for i in items])
        base = {"Y": "", "X": "Y", "Z": "XY"}[name[0]]  # group that carries the chain
        vary = [k for k in "XYZ" if k == name[0] or (k in base) != (k in group)]
        for pose in itertools.product(*(grid[k] if k in vary else (axes[k].min,) for k in "XYZ")):
            moves = np.tile(assembly.offset(group, pose).toTuple(), (len(items), 1))
            here = boxes + np.tile(moves, 2)
            around = np.array(chains.envelope(name, pose))
            near_by = own & ((here[:, :3] < around[3:] + GAP) & (here[:, 3:] > around[:3] - GAP)).all(axis=1)
            for k in np.flatnonzero(near_by):
                carrier = any(c in items[k].ref for c in CARRIERS)
                pts = near.shell(items[k], moves[k], around, GAP)
                if len(pts):
                    d = float(chains.distance(name, pose, pts, shrink=0.5 if carrier else 0.0).min())
                    if d < (1e-6 if carrier else GAP) and d < found.get((name, items[k].ref), (99,))[0]:
                        found[name, items[k].ref] = (round(d, 1), tuple(round(float(v)) for v in pose))
    return [(f"{c} chain", ref, f"{d} mm", at) for (c, ref), (d, at) in found.items()]


def transit_height():
    """Wire height at which the head clears the tallest part of the fixture by 5 mm."""
    top = max(bounds(i.shape)[5] for i in fixture.items())
    lowest = min(bounds(i.shape)[2] for i in assembly.new_items() if i.group == "XYZ")
    return top - lowest + 5
