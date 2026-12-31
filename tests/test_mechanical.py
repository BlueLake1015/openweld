"""Mechanical design: parts fit, the machine moves freely, and it matches the machine file."""

import csv
import math

import numpy as np
import pytest

cq = pytest.importorskip("cadquery")

from hardware.mechanical import base, drawing, fixture, head, loads  # noqa: E402
from hardware.mechanical.part import CLEAR, TAP, Item, bounds, box  # noqa: E402
from openweld.job import load_job  # noqa: E402
from openweld.machine import load_machine  # noqa: E402

M = load_machine()
needs_source = pytest.mark.skipif(not (base.CACHE.exists() or base.SOURCE.exists()), reason="run tools/fetch_arc_one.py")


@pytest.fixture(scope="module")
def design():
    from hardware.mechanical import assembly, check

    return assembly, check


def test_design_matches_the_machine_file_and_the_job():
    assert head.LEAD == M.scanner.lead_mm
    assert head.STANDOFF - 85 == M.scanner.offset_z_mm  # the scanner's range is centred 85 mm below its base
    job, _ = load_job(base.ROOT / "jobs/v_groove_100mm.yaml")
    assert job.seams[0].start == fixture.job_origin()
    assert job.wps.groove.thickness_mm == fixture.PLATE


def test_bolt_holes_line_up():
    def at(part, *sizes):
        return {q for a, q, d, _, _ in drawing.cylinders(part) if a == 1 and d in sizes}

    plate = head.head_plate()
    assert at(head.coupling_fixed(), 6.6) <= at(plate, 5.0)
    assert at(head.scanner_bracket(), 6.6) <= at(plate, 5.0)
    assert len(at(plate, 5.0)) == 8
    assert at(head.coupling_moving(), 6.6) == at(head.clamp_rear(), 5.0) - at(head.clamp_cap(), 6.6)
    assert at(head.clamp_cap(), 6.6) <= at(head.clamp_rear(), 5.0)
    assert {(q[0], q[1]) for q in at(head.scanner(), 5)} <= at(head.scanner_bracket(), 5.5)
    assert at(head.window_frame(), 3.3) == at(head.scanner_bracket(), 4.5)


def test_screws_fit_their_threads():
    """Same positions, and the clearance hole belongs to the thread behind it."""
    from hardware.mechanical import guard, mounts

    def sized(part, axis):
        return {(q, d) for a, q, d, _, _ in drawing.cylinders(part) if a == axis}

    clear = {CLEAR[n]: TAP[n] for n in CLEAR}
    solids = {p.ref: p.solid for p in fixture.parts() + head.parts()}
    for loose, threaded, axis, count in (
        ("F06", "F04", 2, 2), ("F03", "F04", 2, 2), ("F03", "F02", 2, 2),
        ("H02", "H01", 1, 4), ("H06", "H01", 1, 4), ("H03", "H04", 1, 4), ("H05", "H04", 1, 4),
        ("H09", "H08", 2, 4), ("H06", "H08", 1, 2), ("H10", "H06", 1, 2),
    ):  # fmt: skip
        threads = sized(solids[threaded], axis)
        pairs = {q for q, d in sized(solids[loose], axis) if d in clear and (q, clear[d]) in threads}
        assert len(pairs) == count, (loose, threaded)
    assert {q for q, _ in sized(guard.inlet_wall(), 1)} >= set(guard.TRAP_HOLES)
    assert {q for q, d in sized(guard.baffle().solid(), 1) if d == 5.5} == set(guard.TRAP_HOLES)
    assert {q for q, _ in sized(mounts.deflector(), 1)} == set(guard.TRAP_HOLES)
    walls = {q for q, _ in sized(guard.wall(), 1)}
    assert {q for q, _ in sized(guard.inlet_wall(), 1)} - walls == set(guard.TRAP_HOLES)  # no open holes left


def test_hole_table_reads_depth_and_side():
    p = next(p for p in head.parts() if p.ref == "H02")
    found = drawing.holes(p, *drawing.SIDES[p.face])
    assert found["⌀6.6 through / ⌀11 7 deep"] == [(35, 20.36), (35, 89.64), (75, 20.36), (75, 89.64)]
    assert len(found["⌀5.5 through / ⌀10 8 deep, far side"]) == 3


def test_coupling_holds_the_torch_and_lets_go():
    preload = 3 * loads.spring()["force_N"]
    push = np.array([5.0, -3.0, 2.0])
    contacts = loads.coupling_contacts(push, preload)
    assert contacts.min() > 0
    # The six contacts must carry the spring force, which is along Y.
    y = [head.ball_centre_y() - head.pin_centre_y()][0] / -9.0
    assert contacts.sum() * y == pytest.approx(preload + push[1], rel=1e-6)
    trip = loads.trip_forces()
    assert all(20 < trip[k] < 80 for k in ("+X", "-X", "+Y", "-Y"))
    assert trip["-Z"] < 250


def test_beam_matches_the_cantilever_formula():
    k, kg = loads.beam(np.zeros(3), np.array([0.5, 0, 0]), "20x80", (0, 0, 1))
    u = np.linalg.solve(k[6:, 6:], [0, 10, 10, 0, 0, 0])
    for value, inertia in ((u[1], 2.30e-8), (u[2], 33.6e-8)):
        assert value == pytest.approx(10 * 0.5**3 / (3 * loads.E_ALU * inertia), rel=1e-6)
    assert kg == pytest.approx(557.2e-6 * 0.5 * 2700)


def test_screw_torque():
    # Without friction, work in equals work out.
    old, loads.MU_NUT = loads.MU_NUT, 0.0
    try:
        assert loads.screw_torque(100, 8) == pytest.approx(100 * 0.008 / (2 * math.pi), rel=1e-6)
    finally:
        loads.MU_NUT = old
    assert loads.screw_torque(100, 8, up=False) < 0  # an 8 mm lead does not hold the head by itself


@needs_source
def test_parts_can_be_made(design):
    assembly, _ = design
    parts = assembly.parts()
    assert len({p.ref for p in parts}) == len(parts)
    placed = {i.ref.split("-")[0] for i in assembly.new_items() if i.made}
    assert placed == {p.ref for p in parts}
    for p in parts:
        assert p.solid.isValid() and len(p.solid.Solids()) == 1, p.ref
        cq.Color(next(i.color for i in assembly.new_items() if i.ref.startswith(p.ref)))
        made = sum(i.ref.split("-")[0] == p.ref for i in assembly.new_items())
        assert made == p.qty, p.ref


@needs_source
def test_saved_lists_are_current(design):
    from hardware.mechanical import out

    with (out.OUT / "parts.csv").open() as f:
        saved = {r["part"]: (int(r["qty"]), float(r["kg each"])) for r in csv.DictReader(f)}
    assert saved == {p.ref: (p.qty, round(p.mass_kg, 3)) for p in design[0].parts()}
    with (out.OUT / "original.csv").open() as f:
        rows = [tuple(r) for r in list(csv.reader(f))[1:]]
    assert rows == [tuple(map(str, r)) for r in out.original_rows()]
    assert ("V-Slot 40x40x1600 Linear Rail", "1750", "4") in rows


@needs_source
def test_nothing_collides(design):
    _, check = design
    (same, pairs), (near, _, _) = check.machine_check()
    assert pairs > 50 and not same and not near
    welding, transit = check.fixture_check()
    assert fixture.job_origin()[2] + M.safe_lift_mm >= check.transit_height()
    assert welding[1] > 0 and not welding[0] and not transit[0]
    assert not [f for f in check.original_check(check.travel()) if not check.known(f)]


@needs_source
def test_cable_chains_are_free(design):
    assert not design[1].chain_check()


@needs_source
def test_checks_notice_mistakes(design):
    assembly, check = design
    skip = check.fixture_refs()
    items = [i for i in assembly.new_items() if i.ref not in skip] + assembly.original_items()
    new = {k for k, i in enumerate(items) if i.made}
    # 20 mm more Z travel drives the head plate into the Z limit switch.
    span = check.travel()
    span[2, 1] += 20
    near, _, _ = check.gaps(items, new, span, skip=check.on_purpose)
    assert any(a == "H01" and "limitSwitch" in b for a, b, _, _ in near)
    # 25 mm more Y travel runs the original bridge into the back plate.
    span = check.travel()
    span[1, 1] += 25
    assert any("Aluminum Back Plate" in a + b for a, b, *_ in (f for f in check.original_check(span) if not check.known(f)))
    # A block in the torch's way, touching only in part of the travel, and one inside another part.
    x, y, z = 200, 400, 150
    block = Item("block", box(x, y, z - 30, x + 10, y + 10, z), "fixed", made=True)
    head_items = [i for i in assembly.new_items() if i.group == "XYZ"]
    near, _, _ = check.gaps([block, *head_items], {0}, check.travel())
    assert any("T1 torch" in (a, b) and d == 0 for a, b, d, _ in near)
    inside, _ = check.overlaps([block, Item("other", box(x + 5, y, z - 5, x + 20, y + 5, z), "fixed")], {0})
    assert inside == [("block", "other", 125.0)]


@needs_source
def test_drives_and_brake_have_margin(design):
    rows = loads.axis_drives()
    assert all(r["margin"] > 2.5 for r in rows)
    assert all(r["brake_margin_no_friction"] > 5 for r in rows if r["axis"] == "Z")
    limit = loads.screw_limits()
    assert max(r["rpm"] for r in rows) < 0.5 * limit["whirl_rpm"]
    assert max(r["force_N"] for r in rows) < limit["buckling_N"]


@needs_source
def test_head_moves_little_while_welding(design):
    x, y, z = fixture.job_origin()
    sag = np.array([loads.frame((x + d, y, z))[0] for d in (0, 100)])
    assert np.abs(np.diff(sag, axis=0)).max() < 0.1
    push, first = loads.frame((x, y, z), (0, 10, 0), gravity=False)
    assert 0 < push[1] < 1.0 and first > 8


def test_fixture_clears_the_nozzle():
    nozzle = 14 + 4  # radius plus the largest sideways correction
    bar = next(p for p in fixture.parts() if p.ref == "F06").solid
    assert bounds(bar)[1] > nozzle + 10
