"""M92 continuous motion, buildup chronology and rejected-path checks."""

# SPDX-License-Identifier: Apache-2.0
from collections import Counter
from copy import deepcopy

import numpy as np
import pytest

from tools.clearance_trial import OUT, attempt, inventory, levels, minimum, routes
from tools.m92_motion import (
    CENTER,
    HIGH,
    HOME,
    LOW,
    MODEL,
    assembly,
    candidates,
    crossings,
    sweep,
)
from tools.pass_clearance import (
    Blocked,
    adapt,
    fixtures,
    head,
    inspect_route,
    obstacles,
    propose,
    validate,
)
from tools.pilot_cabinet import read


@pytest.fixture(scope="module")
def paths():
    return dict(routes())


def test_inventory():
    r = inventory()
    assert r["simulation_only"] and not r["machine_release"]
    assert (
        r["solids"],
        r["donor_candidates"],
        r["mesh_separated"],
        r["unresolved"],
        r["boolean_samples"],
    ) == (1444, 298, 234, 64, 192)
    model = assembly()
    assert len(set(model.names)) == 1444
    assert sum(n.startswith("S1-MB25") for n in model.names) == 9
    assert len(head()[0]) == 29
    assert np.allclose(
        model.boxes[model.names.index("T1-nozzle-space")],
        [[178, 278, 100], [202, 302, 150]],
        atol=1e-5,
        rtol=0,
    )


@pytest.mark.parametrize("pose", [LOW, HIGH, HOME, CENTER, np.array([215.0, 288.0, 114.0])])
@pytest.mark.parametrize("margin", [-0.0001, 0.25])
def test_interval_candidates_match_direct_overlap(pose, margin):
    m = assembly()
    boxes = m.at(pose)
    observed = set()
    for i, b in enumerate(boxes):
        other = boxes[i + 1 :]
        hit = (
            np.flatnonzero(((other[:, 0] <= b[1] + margin) & (other[:, 1] >= b[0] - margin)).all(axis=1))
            + i
            + 1
        )
        for j in hit:
            if np.any(m.rates[i, 0] != m.rates[j, 1]) or np.any(m.rates[i, 1] != m.rates[j, 0]):
                observed.add((i, j))
    a, b, lo, hi = candidates(margin)
    inside = ((lo <= pose) & (pose <= hi)).all(axis=1)
    assert set(zip(a[inside], b[inside], strict=True)) == observed


def test_crossing_between_endpoints():
    points = np.array([[0, 0, 0], [10, 0, 0], [0, 0, 0]], float)
    lower = np.array([[4, -1, -1], [4, 1, -1], [10, 0, 0]])
    hit, enter, leave = crossings(points, lower, lower + 1)
    assert hit.tolist() == [[True, False, True], [True, False, True]]
    assert np.allclose(enter[:, 0], [0.4, 0.5])
    assert np.allclose(leave[:, 0], [0.5, 0.6])
    assert enter[0, 2] == leave[0, 2] == 1


@pytest.mark.parametrize(
    "bad", [[HOME], [HOME, [76, 290, np.nan]], [HOME, [74, 290, 100]], [HOME, [145, 290, 131]]]
)
def test_range_validation(bad):
    with pytest.raises(ValueError):
        list(sweep(bad))


@pytest.mark.parametrize("mode,original", [("offline", -0.580562), ("online", -0.556494)])
def test_high_build(paths, mode, original):
    route = paths[mode]
    before = deepcopy(route)
    result = attempt(route, "high")
    assert result["original"]["gap"] == original
    assert result["nominal"]["gap"] == 0.7 and result["guarded"]["gap"] == 0.5
    assert result["scanner"]["gap"] > 71
    assert route == before and len(result["route"]) == 254
    assert result["donor_pairs"] == 276 and min(result["rail"]) > 140
    assert all(r[:5] == s[:5] and r[5] <= s[5] for r, s in zip(route, result["route"], strict=True))
    assert attempt(route, "low")["route"] == route


def test_bow_lift_gradient(paths):
    route = paths["offline"]
    adjusted = adapt(route, levels(route, "bow"), fixtures())
    lift = np.array([b[5] - a[5] for a, b in zip(route, adjusted, strict=True)])
    assert 1.9 < max(lift) < 2.0
    for i, r in enumerate(route):
        if r[0] == "track":
            ds = np.linalg.norm(np.subtract(r[3:5], route[i - 1][3:5]))
            assert abs(lift[i] - lift[i - 1]) <= 0.05 * ds + 1e-10


def test_completed_strips_only(paths):
    route = paths["online"]
    tops = levels(route, "high")
    _, columns, closed = obstacles(route, tops, fixtures(), 0, 0)
    assert len(columns) == 246 and (closed == 0).sum() == 12
    assert (closed < 3).sum() == 12 and (closed < 4).sum() == 13
    report = inspect_route(route, tops, fixtures())
    for r in report:
        if r["obstacle"].startswith("strip-"):
            assert int(r["obstacle"][6:]) < r["leg"]
    assert minimum(report)["obstacle"] == "strip-232"


@pytest.mark.parametrize(
    "case,options,reason",
    [
        ("excess", {}, "tracking lift"),
        ("high", {"clamp": 24}, "tracking lift"),
        ("high", {"post": 129.8}, "transfer ceiling"),
    ],
)
def test_no_proposal(paths, case, options, reason):
    r = attempt(paths["online"], case, **options)
    assert r["status"] == "blocked" and r["reason"] == reason and not r["route"]


def test_new_transfer_steps(paths):
    r = attempt(paths["offline"], "high", post=127.9)
    route = r["route"]
    assert len(route) == 256 and route[0][3:] == route[-1][3:] == HOME.tolist()
    assert route[1][3:] == route[-2][3:] == [77, 290, 128.6]
    assert r["guarded"]["gap"] == 0.5


def test_obstruction_at_home(paths):
    route = paths["offline"]
    fixture = (["home block"], np.array([[76, 286, 80, 293, 127.9]]))
    with pytest.raises(Blocked, match="independent clearance"):
        propose(route, levels(route, "low"), fixture)


@pytest.mark.parametrize(
    "fault", ["short", "order", "diagonal", "negative", "nan", "home", "outside", "transfer"]
)
def test_malformed_route(paths, fault):
    route = deepcopy(paths["online"])
    if fault == "short":
        route.pop()
    elif fault == "order":
        route[20][1] = 3
    elif fault == "diagonal":
        route[2][4] += 0.2
    elif fault == "negative":
        route[9][3] -= 2
    elif fault == "nan":
        route[2][5] = np.nan
    elif fault == "home":
        route[0][3] += 1
    elif fault == "outside":
        route[22][5] = 98 - 0.0001
    else:
        route[1][5] = 127
    with pytest.raises(ValueError):
        validate(route)


@pytest.mark.parametrize("bad", [np.ones(234), np.ones(233), np.full(234, np.nan), np.arange(234) - 1])
def test_bad_material(paths, bad):
    with pytest.raises(ValueError):
        propose(paths["offline"], bad, fixtures())


@pytest.mark.parametrize("kw", [{"xy": -1}, {"z": -1}, {"z": np.nan}])
def test_tolerance_validation(paths, kw):
    route = paths["online"]
    with pytest.raises(ValueError):
        propose(route, levels(route, "low"), fixtures(), **kw)


def test_tolerance_and_clamp_challenges():
    rows = read(OUT / "tolerance.csv")
    assert Counter(r["result"] for r in rows) == {
        "within model": 13,
        "interference": 21,
        "below target": 14,
    }
    clamp = read(OUT / "clamps.csv")
    assert len(clamp) == 18 and all(r["endpoint_hits"] == "0" for r in clamp)
    assert [r["leg"] for r in clamp if r["interference"] == "1"] == ["33", "76", "33", "76"]


def test_solid_evidence():
    before, after = read(MODEL / "witness.csv")
    assert before["leg"] == after["leg"] == "244"
    assert float(before["nozzle_overlap_mm3"]) > 0
    assert float(after["nozzle_overlap_mm3"]) == 0
    assert float(after["nozzle_distance_mm"]) == 0.7
    rows = read(MODEL / "services.csv")
    assert len(rows) == 30
    for axis in "XYZ":
        for tag in ("cable", "hose"):
            parts = [r for r in rows if r["run"] == f"{axis}-{tag}"]
            assert len(parts) == 5 and len({r["length_mm"] for r in parts}) == 1
            assert all(float(r["same_loop_gap_mm"]) == 3.5 for r in parts)


def test_carrier_and_routed_geometry():
    pytest.importorskip("cadquery")
    from cad.arc_one.routing import fillets, service_check

    reports = list(service_check(CENTER))
    assert len(reports) == 6
    for name, _, length, radius, gap, _ in reports:
        assert gap == pytest.approx(3.5, abs=0.00001)
        assert length >= 370 and radius >= 28
    with pytest.raises(ValueError, match="bend run"):
        list(fillets([[0, 0, 0], [1, 0, 0], [1, 2, 0]], 10))


@pytest.mark.parametrize("margin", [np.inf, np.nan, -1])
def test_bad_box_margin(margin):
    with pytest.raises(ValueError, match="margin"):
        candidates(margin)


def test_donor_projection_and_manifest():
    pytest.importorskip("shapely")
    cq = pytest.importorskip("cadquery")
    from cad.arc_one.sweep import identify, silhouette
    from tools.travel_review import BOUNDS

    rows = read(MODEL / "solids.csv")
    bounds = np.array([[float(r[k]) for k in BOUNDS] for r in rows]).reshape(-1, 2, 3)
    assert len(identify(bounds)) == 1444
    bounds[44, 1, 1] += 5
    with pytest.raises(ValueError, match="inventory mismatch"):
        identify(bounds)
    base = cq.Solid.makeBox(1, 2, 3)
    a = silhouette(base, 0)
    b = silhouette(base.translate((101, 0, 4)), 0)
    assert a.area == pytest.approx(6) and a.distance(b) == pytest.approx(1)
