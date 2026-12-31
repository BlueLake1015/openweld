"""Cables, chains, flat patterns, fume extraction and mounts of the gantry."""

import csv
import dataclasses
import math

import numpy as np
import pytest

cq = pytest.importorskip("cadquery")

from hardware.mechanical import base, fume, guard, mounts  # noqa: E402
from hardware.mechanical.part import bounds, box, rod  # noqa: E402
from hardware.mechanical.sheet import Sheet  # noqa: E402
from openweld.machine import load_machine  # noqa: E402

A = load_machine().axes
needs_source = pytest.mark.skipif(not (base.CACHE.exists() or base.SOURCE.exists()), reason="run tools/fetch_arc_one.py")
FLOOR = guard.Z0


# ---------------------------------------------------------------- sheet metal
def z_shape(**change):
    plates = [box(0, 0, 0, 50, 30, 2), box(0, 0, 0, 2, 30, 40), box(-20, 0, 38, 2, 30, 40)]
    return Sheet(**{"t": 2, "r": 2, "plates": plates, "bends": [(0, 1), (1, 2)], "cuts": [rod(5, (-10, 15, 30), (-10, 15, 50))], **change})


def test_flat_pattern_of_a_known_part():
    s = z_shape()
    assert s.check() == []
    assert s.k == pytest.approx(0.325)
    allowance = math.pi / 2 * (2 + 0.65)
    face, bends = s.flat()
    b = bounds(face)
    assert b[3] == pytest.approx(50 + 40 + 22 - 2 * (8 - allowance), abs=1e-6)
    assert b[4] == pytest.approx(30)
    assert [up for _, up in bends] == [True, False]
    # The hole keeps its distance to the outer end of the last flange.
    hole = next(e for e in face.Edges() if e.geomType() == "CIRCLE")
    assert hole.Center().x == pytest.approx(10, abs=1e-6)


def test_flat_pattern_check_notices_mistakes():
    wide = [box(0, -10, 0, 50, 40, 2), box(0, 0, 0, 2, 30, 40)]
    assert any("relief" in p for p in z_shape(plates=wide, bends=[(0, 1)]).check())
    # Two flanges that need the same piece of sheet
    a, b, c = box(0, 0, 0, 50, 50, 2), box(0, 0, 0, 2, 50, 40), box(0, 0, 0, 50, 2, 40)
    d = box(-30, 0, 38, 2, 50, 40)
    twice = Sheet(2, 2, [a, b, c, d, box(0, -30, 38, 50, 2, 40)], [(0, 1), (0, 2), (1, 3), (2, 4)])
    assert twice.check()


@needs_source
def test_all_flat_patterns():
    from hardware.mechanical import assembly

    bent = [p for p in assembly.parts() if p.sheet]
    assert {p.ref for p in bent} == {"H10", "H11", "D01", "D03", "D05", "D06", "D07", "G03"}
    assert {p.ref for p in assembly.parts() if "bend" in p.process} == {p.ref for p in bent}
    for p in bent:
        assert p.sheet.check() == [], p.ref
        assert p.solid.Volume() == pytest.approx(p.sheet.solid().Volume())


# ---------------------------------------------------------------- chains
@needs_source
def test_chain_formula_matches_the_solid():
    from hardware.mechanical import chains

    rng = np.random.default_rng(1)
    for pose in ((10, 525, 85), (260, 130, 235)):
        for name, solid in chains.posed(pose).items():
            b = np.array(bounds(solid))
            assert b == pytest.approx(chains.envelope(name, pose), abs=0.01)
            pts = rng.uniform(b[:3] - 30, b[3:] + 30, (40, 3))
            exact = [solid.distance(cq.Vertex.makeVertex(*p)) for p in pts]
            assert chains.distance(name, pose, pts) == pytest.approx(exact, abs=0.01)


@needs_source
def test_cables_have_room_in_the_chains():
    from hardware.mechanical import chains, routing

    assert chains.fill_check(routing.CABLES) == []
    # Every cable that goes through a chain is in its fill list, and the other way round.
    for name, layers in chains.FILL.items():
        listed = sorted(c for layer in layers for c in layer if c != "|")
        assert listed == sorted(k for k, c in routing.CABLES.items() if f"chain {name}" in c.way)
    thick = dict(routing.CABLES, W14=dataclasses.replace(routing.CABLES["W14"], od=10.0))
    problems = {p[1] for p in chains.fill_check(thick)}
    assert {"layer too wide", "W14"} <= problems


# ---------------------------------------------------------------- routes
@needs_source
def test_routes_are_joined_and_free():
    from hardware.mechanical import chains, routing

    assert routing.reach_check() == []
    assert routing.clash_check() == []
    assert routing.chain_check() == []
    # Each route starts where the one before ends, in the direction of the cable list or against it.
    mouth = {name: [np.array(e[0]) for e in pair] for name, pair in chains.ends().items()}
    for ref, cable in routing.CABLES.items():
        lines = [np.array(mouth[w[6:]]) if w.startswith("chain ") else routing._points(routing.ROUTES[w]) for w in cable.way]
        for a, b, names in zip(lines, lines[1:], zip(cable.way, cable.way[1:], strict=False), strict=False):
            gap = np.linalg.norm(a[:, None] - b[None], axis=2)
            ends = gap[:, [0, -1]].min() if names[0] == "P beam" and names[1] == "sense wall" else gap[np.ix_([0, -1], [0, -1])].min()
            assert ends < 20, (ref, names, ends)


@needs_source
def test_route_check_notices_mistakes(monkeypatch):
    from hardware.mechanical import check, routing

    # A signal bundle that takes the short way in front of the back plate is hit by the bridge.
    r = routing.ROUTES["S rail"]
    short = dataclasses.replace(r, points=(*r.points[:2], (-78, 740, 419), (-78, 740, 640)))
    monkeypatch.setattr(routing, "ROUTES", {"S rail": short})
    hits = {ref for _, ref, *_ in routing.clash_check(check.travel())}
    assert any("V-Slot 20x40x750" in h or "V-Slot 20x80x750" in h or "MGN" in h or "D0" in h or "Plate" in h for h in hits)


@needs_source
def test_saved_cable_lists_are_current():
    from hardware.mechanical import out, routing

    with (out.OUT / "cables.csv").open() as f:
        rows = [tuple(r) for r in list(csv.reader(f))[1:]]
    assert rows == [tuple(map(str, r)) for r in out.cable_rows()]
    lengths = {k: routing.cable_length(c) for k, c in routing.CABLES.items()}
    assert all(1000 * routing.order_length(c) >= lengths[k] for k, c in routing.CABLES.items())
    assert lengths["W14"] > lengths["W11"] > lengths["W13"]
    free = routing.torch_cable()
    assert free["leave_free"] > free["furthest"] > free["nearest"]


# ---------------------------------------------------------------- fume and mounts
def test_fume_numbers():
    s = fume.summary()
    assert s["chosen_flow_m3_h"] > 2 * s["least_flow_to_hold_the_fume_m3_h"]
    assert 8 < s["speeds_m_s"]["duct"] < 15
    # Four times the pressure for twice the flow
    one, two = fume.losses(400), fume.losses(800)
    assert all(two[k] == pytest.approx(4 * one[k]) for k in one)
    # After the calculated time the slowly mixed room is at the limit.
    c = fume.clearing_time()
    left = c["fume_while_welding_mg_m3"] * math.exp(-c["seconds"] * fume.FLOW_M3_H / 3600 / fume.volume() / fume.ASSUMED["mixing"])
    assert left == pytest.approx(c["fume_allowed_mg_m3"])
    assert s["run_on_before_the_door_opens_s"] >= c["seconds"]


def test_controls_can_be_reached():
    items = {i.ref: bounds(i.shape) for i in mounts.items()}
    for name in ("cabinet emergency stop", "stop button", "cabinet main switch"):
        b = items[name]
        assert 600 <= (b[2] + b[5]) / 2 - FLOOR <= 1700, name
    # The strip beside the door stays clear of the door, and the cabinet clear of its swing.
    assert items["G08-1"][2] > guard.HALF[1] + 3
    assert items["cabinet"][1] > guard.Y0
    # Slots of the strips lie over panel screws.
    lower = [mounts.STOP_Z + d for d in (-142.5, 142.5)]
    assert lower == pytest.approx([guard.UPPER[0] + z for z in (294.5, 579.5)])
