# SPDX-License-Identifier: Apache-2.0
"""Tests for the OpenWeld CAD (cad/build_cad.py).

They check the generated GEOMETRY, not just the numbers the generator printed:
the tungsten tip is found as a vertex of the exported STEP, the insulator's
holes are inspected face by face, the datum touches are re-simulated with a
fresh cup/electrode model against the exported fixture STEPs, and the coupon
height is measured in the cell frame.

If cad/params.json is missing or older than its inputs, the build runs first
(~20 s).  Skipped when CadQuery is not installed.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

cq = pytest.importorskip("cadquery")

ROOT = Path(__file__).resolve().parents[1]
CAD = ROOT / "cad"
PARAMS = CAD / "params.json"
INPUTS = [CAD / "build_cad.py", CAD / "params_input.json", CAD / "ref_interfaces.json", CAD / "cell_layout.json"]


def _stale() -> bool:
    if not PARAMS.exists() or not (CAD / "out" / "step").is_dir():
        return True
    t = PARAMS.stat().st_mtime
    return any(p.stat().st_mtime > t for p in INPUTS if p.exists())


@pytest.fixture(scope="session")
def params() -> dict:
    if _stale():
        subprocess.run([sys.executable, str(CAD / "build_cad.py")], check=True, cwd=str(ROOT))
    return json.loads(PARAMS.read_text())


@pytest.fixture(scope="session")
def pin() -> dict:
    return json.loads((CAD / "params_input.json").read_text())


_cache: dict = {}


def step(params, pid) -> "cq.Shape":
    if pid not in _cache:
        _cache[pid] = cq.importers.importStep(str(ROOT / params["parts"][pid]["step"])).val()
    return _cache[pid]


def transform(shape, T):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf

    tr = gp_Trsf()
    tr.SetValues(*[float(v) for v in np.asarray(T, float)[:3].ravel()])
    return cq.Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, tr, True).Shape())


def electrode_and_cup(tip, axis_up, tor):
    """Fresh, independent model of the electrode point + cup envelope."""
    u = np.asarray(axis_up, float)
    u /= np.linalg.norm(u)
    tip = np.asarray(tip, float)
    re = tor["electrode_d"] / 2
    lc = re / math.tan(math.radians(tor["electrode_included_angle_deg"] / 2))
    w = cq.Solid.makeCone(0.0, re, lc, pnt=cq.Vector(*tip), dir=cq.Vector(*u)).fuse(
        cq.Solid.makeCylinder(re, tor["stickout"] + 2 - lc, pnt=cq.Vector(*(tip + lc * u)), dir=cq.Vector(*u)))
    cup = cq.Solid.makeCylinder(tor["cup_od"] / 2, 40.0, pnt=cq.Vector(*(tip + tor["stickout"] * u)), dir=cq.Vector(*u))
    return w, cup


# --------------------------------------------------------------------- solids
def test_every_part_is_a_valid_solid_with_the_reported_mass(params, pin):
    rho = pin["materials_density_g_cm3"]
    for pid, p in params["parts"].items():
        s = step(params, pid)
        assert s.isValid(), pid
        assert s.Volume() > 1.0, pid
        assert len(s.Solids()) >= 1, pid
        if pid in ("TH-01", "CL-08"):  # holder mass comes from the STL; CL-08 is a reference envelope
            continue
        m = s.Volume() * p["density_g_cm3"] * 1e-6
        assert m == pytest.approx(p["mass_kg"], rel=0.01), pid
        if "printed" not in p["process"] and p["material"] in rho and rho[p["material"]]:
            assert p["density_g_cm3"] == pytest.approx(rho[p["material"]])


def test_exports_exist_and_are_not_empty(params):
    ex = [ROOT / e for e in params["exports"]]
    assert ex
    for f in ex:
        assert f.exists() and f.stat().st_size > 200, f
    names = {f.name for f in ex}
    for need in ("ASSY_torch_holder_F.step", "ASSY_fixture_W.step", "ASSY_cell_B.step",
                 "TH-03_insulator.dxf", "TH-05_shield_flat_pattern.dxf", "CL-01_cell_base_plate.dxf",
                 "TH-01_official_holder_print.stl", "torch_holder_assembly_visual_F.stl"):
        assert need in names, need
    for asm in ("torch_holder", "fixture", "cell"):
        for v in ("front", "top", "side"):
            assert f"{asm}_{v}.svg" in names
    assert any(n.startswith("TH-02") and n.endswith(".stl") for n in names), "printed adapter STL"


def test_dxf_files_open_and_the_shield_has_bend_lines(params):
    ezdxf = pytest.importorskip("ezdxf")
    for e in params["exports"]:
        if e.endswith(".dxf"):
            doc = ezdxf.readfile(str(ROOT / e))
            assert len(doc.modelspace()) > 2, e
    doc = ezdxf.readfile(str(CAD / "out" / "dxf" / "TH-05_shield_flat_pattern.dxf"))
    assert len(doc.modelspace().query('LINE[layer=="BEND"]')) >= 1


# ------------------------------------------------------------------- the tool
def test_tip_position_from_geometry_matches_params(params):
    th = params["torch_holder"]
    want = np.array([-th["tip_distance_mm"], 0.0, th["axis_offset_mm"]])
    # 1) the electrode part
    vs = np.array([v.toTuple() for v in step(params, "TH-06c").Vertices()])
    tip = vs[np.argmin(vs[:, 0])]
    assert np.allclose(tip, want, atol=0.1), tip
    # 2) the whole assembled tool: the tip must be its extreme point along -X_F
    asm = cq.importers.importStep(str(CAD / "out" / "step" / "ASSY_torch_holder_F.step")).val()
    vs = np.array([v.toTuple() for v in asm.Vertices()])
    tip2 = vs[np.argmin(vs[:, 0])]
    assert np.allclose(tip2, want, atol=0.1), tip2
    assert np.allclose(th["tip_in_flange_mm"], want, atol=0.1)


def test_tool_mass_within_payload_budget_and_com_consistent(params):
    th = params["torch_holder"]
    assert th["mass_kg"] <= 0.40
    parts = th["parts"]
    m = sum(p["mass_kg"] for p in parts.values())
    assert m == pytest.approx(th["mass_kg"], abs=1e-3)
    # COM recomputed from the exported STEP centroids (holder: STL COM from params)
    num = np.zeros(3)
    for pid, p in parts.items():
        if pid == "TH-01":
            c = np.array(p["com_F_mm"])
        else:
            cc = cq.Shape.centerOfMass(step(params, pid))
            c = np.array([cc.x, cc.y, cc.z])
        num += p["mass_kg"] * c
    assert np.allclose(num / m, th["com_flange_mm"], atol=0.5)
    # the COM must sit between the flange and the torch axis, below the J6 axis (toward the tip)
    c = np.array(th["com_flange_mm"])
    assert 0 < c[2] < th["axis_offset_mm"] and c[0] < 0


def test_bracket_deflection_below_target(params):
    d = params["torch_holder"]["deflection"]
    assert params["torch_holder"]["deflection_mm"] < d["target_mm"]
    # Independent hand bound, deliberately crude and conservative: over its
    # whole height (insulator seat -> torch axis) the bracket is only the two
    # 4.5 mm ring walls, 24 mm long, acting as OPEN sections.
    E, G, L = 69000.0, 69000.0 / 2.66, 47.0 - 29.6
    F = 3.0 + 0.2 * 9.81  # cable pull + torch weight, both lateral, both at the barrel top
    lever_top, lever_tip = 40.0 - (-1.0), 128.0 - 1.0  # from the clamp centre (x_F = -1)
    a, b = 24.0, 4.5
    J = 2 * a * b**3 * (1 / 3 - 0.21 * b / a)  # two open walls (Saint-Venant)
    Iy = 2 * b * a**3 / 12  # bending about Y_F
    twist = F * lever_top * L / (G * J)  # torsion about Z_F -> tip moves along Y_F
    bend = F * lever_top * L / (E * Iy) + F * L**2 / (2 * E * Iy)  # rotation about Y_F
    hand = (twist + bend) * lever_tip
    assert hand < 0.05
    assert params["torch_holder"]["deflection_mm"] <= hand


def _rect_dist(p, r):
    dx = max(r[0] - p[0], 0.0, p[0] - r[1])
    dy = max(r[2] - p[1], 0.0, p[1] - r[3])
    return math.hypot(dx, dy)


def test_insulator_creepage_at_least_10mm(params):
    ins = params["torch_holder"]["insulation"]
    reg = ins["regions"]
    x0, x1, y0, y1 = reg["insulator_xy"]
    t = reg["t"]
    best = 1e9
    for s in np.linspace(0, 1, 801):
        for p in ((x0 + s * (x1 - x0), y0), (x0 + s * (x1 - x0), y1), (x0, y0 + s * (y1 - y0)), (x1, y0 + s * (y1 - y0))):
            best = min(best, min(_rect_dist(p, r) for r in reg["robot_side_bottom"]) + t + min(_rect_dist(p, r) for r in reg["torch_side_top"]))
    assert best >= 10.0
    assert best == pytest.approx(ins["creepage_mm"], abs=0.3)
    # the regions must really cover what touches the plate: holder walls +
    # adapter (bottom) and bracket (top) footprints from the STEP files
    bb = step(params, "TH-04").BoundingBox()
    adj = params["torch_holder"]["adjust_range_mm"][1]
    top = reg["torch_side_top"][0]
    assert top[0] <= bb.xmin - adj + 1e-6 and top[1] >= bb.xmax + adj - 1e-6 and top[2] <= bb.ymin + 1e-6 and top[3] >= bb.ymax - 1e-6
    ba = step(params, "TH-02").BoundingBox()
    assert any(r[0] <= ba.xmin + 1e-6 and r[1] >= ba.xmax - 1e-6 and r[2] <= ba.ymin + 1e-6 and r[3] >= ba.ymax - 1e-6 for r in reg["robot_side_bottom"])


def test_insulator_has_no_through_holes_and_screw_sets_are_separate(params):
    s = step(params, "TH-03")
    bb = s.BoundingBox()
    t = bb.zmax - bb.zmin
    n_holes = 0
    for f in s.Faces():
        # holes = cylindrical faces of small radius (the 3 mm corner rounds are outer faces)
        if f.geomType() == "CYLINDER" and f._geomAdaptor().Cylinder().Radius() < 2.5:
            n_holes += 1
            fb = f.BoundingBox()
            assert fb.zmax - fb.zmin < t - 2.0, "a hole runs (almost) through the insulator"
    assert n_holes >= 6
    bl = params["torch_holder"]["insulation"]["blind_holes"]
    A = np.array(bl["A_from_holder_side"]["xy"])
    B = np.array(bl["B_from_bracket_side"]["xy"])
    assert bl["A_from_holder_side"]["depth"] + bl["B_from_bracket_side"]["depth"] > 0  # sanity
    assert min(np.linalg.norm(a - b) for a in A for b in B) >= 8.0
    # robot-side metal never comes closer than 2 mm (solid G10) to torch-side metal
    robot = cq.Compound.makeCompound([step(params, i) for i in ("TH-00", "TH-F1", "TH-F2", "TH-F3")])
    torch = cq.Compound.makeCompound([step(params, i) for i in ("TH-04", "TH-05", "TH-06", "TH-06b", "TH-06c", "TH-F4", "TH-F5", "TH-F6")])
    assert robot.distance(torch) >= 2.0


def test_holder_interface_was_measured_from_the_official_stl():
    ref = json.loads((CAD / "ref_interfaces.json").read_text())["pneumatic_gripper_holder"]
    assert len(ref["gripper_face_top_wall"]["holes_YZ_F"]) == 2
    assert len(ref["gripper_face_side_wall"]["holes_XZ_F"]) == 2
    assert ref["disc"]["d"] == pytest.approx(54.1, abs=0.1)
    assert ref["wall_tip_z_F"] == pytest.approx(23.6, abs=0.05)
    reg = ref.get("registration_check")
    if reg:  # the chosen orientation must fit the URDF gripper model best
        assert reg["extra_rot_0deg_mean_mm"] < 0.5
        assert reg["extra_rot_0deg_mean_mm"] < min(v for k, v in reg.items() if k != "extra_rot_0deg_mean_mm")


# ---------------------------------------------------------------- the fixture
def test_datum_faces_coplanar_flush_and_on_both_pads(params):
    fr = step(params, "FX-06")
    dat = params["fixture"]["datum"]
    ys = dat["faces"]["side"]["point"][1]
    side, top = [], []
    for f in fr.Faces():
        if f.geomType() != "PLANE":
            continue
        n = f.normalAt()
        bb = f.BoundingBox()
        if n.y > 0.999 and abs(bb.ymin - ys) < 1e-6:
            side.append(bb)
        if n.z > 0.999 and abs(bb.zmax) < 1e-6:
            top.append(bb)
    assert any(b.xmin > 0 for b in side) and any(b.xmax < 0 for b in side), "side face on both pads, same plane"
    assert any(b.xmin > 0 for b in top) and any(b.xmax < 0 for b in top), "top face z_W = 0 on both pads"
    for b in side:
        assert b.zmax - b.zmin == pytest.approx(3.0, abs=1e-6)  # the 3 mm step
    assert dat["baseline_side_mm"] >= 180
    assert dat["coplanarity_tolerance_mm"] <= 0.02


def test_tungsten_touches_every_datum_face_without_the_cup_colliding(params, pin):
    tor = pin["torch"]
    dat = params["fixture"]["datum"]
    reff = dat["electrode_flank_offset_mm"]
    assert reff == pytest.approx(dat["touch_depth_below_top_mm"] * math.tan(math.radians(tor["electrode_included_angle_deg"] / 2)), abs=1e-3)
    datum = step(params, "FX-06")
    obstacles = cq.Compound.makeCompound([step(params, i) for i in ("FX-06", "FX-05", "FX-07", "FX-09", "FX-F1", "FX-F2", "FX-04", "FX-10")])
    up = (0, 0, 1)
    n = {k: np.array(dat["faces"][k]["normal"], float) for k in ("top", "side", "end")}
    for kind in ("top", "side", "end"):
        assert dat["touch_points"][kind]
        for p in dat["touch_points"][kind]:
            p = np.array(p, float)
            off = 0.0 if kind == "top" else reff
            w, cup = electrode_and_cup(p + off * n[kind], up, tor)
            assert w.distance(datum) < 0.01, (kind, p)  # touching
            w_far, _ = electrode_and_cup(p + (off + 0.1) * n[kind], up, tor)
            assert w_far.distance(datum) > 0.05, (kind, p)  # and the face is really there
            assert cup.distance(obstacles) > 2.0, (kind, p)
    # outward normals: top up, side toward the robot (+Y_W), end along +X_W
    assert np.allclose(n["top"], [0, 0, 1]) and np.allclose(n["side"], [0, 1, 0]) and abs(n["end"][0]) == 1
    assert len(dat["touch_points"]["top"]) == 3 and len(dat["touch_points"]["side"]) == 2 and len(dat["touch_points"]["end"]) == 1


def test_pivot_dimple_apex_and_20deg_tilts_clear(params, pin):
    tor = pin["torch"]
    piv = np.array(params["pivot"]["point_W_mm"], float)
    pinp = step(params, "FX-07")
    # the cone apex is a vertex of the pin at the published point
    vs = np.array([v.toTuple() for v in pinp.Vertices()])
    assert np.min(np.linalg.norm(vs - piv, axis=1)) < 1e-3
    obs = cq.Compound.makeCompound([step(params, i) for i in ("FX-06", "FX-07", "FX-05", "FX-09")])
    tilt = math.radians(params["fixture"]["pivot"]["tilt_check_deg"])
    for az in range(0, 360, 30):
        a = math.radians(az)
        u = np.array([math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)])
        w, cup = electrode_and_cup(piv, u, tor)
        assert cup.distance(obs) > 1.0, az
        w_up, _ = electrode_and_cup(piv + 0.05 * u, u, tor)
        assert w_up.distance(pinp) > 0.0, az  # electrode only meets the dimple at its apex
    # robot-base coordinates follow from the published work frame
    T = np.array(params["frames"]["T_B_W_mm"])
    assert np.allclose((T @ np.r_[piv, 1])[:3] / 1000, params["pivot"]["point_base_m"], atol=1e-6)


def test_coupon_top_is_120mm_above_the_robot_mounting_surface_in_the_cell(params):
    layout = json.loads((CAD / "cell_layout.json").read_text())
    T = np.array(params["frames"]["T_B_W_mm"])
    assert np.allclose(T[:3, 3] / 1000, layout["seam_centre_m"], atol=1e-6)
    coupons = transform(step(params, "FX-11"), T)
    bb = coupons.BoundingBox()
    assert bb.zmax == pytest.approx(120.0, abs=0.01)
    assert bb.zmax == pytest.approx(layout["seam_centre_m"][2] * 1000, abs=0.01)
    # the riser legs stand on the robot mounting surface (top of the base plate)
    legs = transform(step(params, "FX-02"), T).BoundingBox()
    assert legs.zmin == pytest.approx(0.0, abs=0.01)
    assert step(params, "CL-01").BoundingBox().zmax == pytest.approx(0.0, abs=1e-6)
    # the seam runs along robot Y (seam_yaw 90 deg)
    assert bb.ymax - bb.ymin == pytest.approx(100.0, abs=0.01)


def test_tool_clears_the_fixture_at_both_seam_ends(params):
    for end, r in params["fixture"]["checks"]["tool_at_weld_poses"].items():
        assert r["electrode_to_fixture_mm"] == pytest.approx(1.5, abs=0.05), end  # = arc length
        assert r["tool_without_electrode_to_fixture_mm"] > 2.0, end


def test_cable_boom_clear_of_robot_reach(params):
    c = params["cell"]
    assert c["boom_post_distance_from_J1_m"] > c["tool_reach_max_m"] + 0.04
    assert c["cable_boom_hook_base_m"][2] > 0.75  # above the highest tool position (~0.66 m)


def test_stickout_gauge_sets_the_stickout(params, pin):
    g = step(params, "TH-07")
    zs = sorted({round(f.Center().z, 4) for f in g.Faces() if f.geomType() == "PLANE" and f.normalAt().z > 0.999})
    so = pin["stickout_gauge"]["stickout"]
    assert -so in zs and 0.0 in zs  # floor (tungsten stop) and shoulder (cup seat)


def test_openweld_reads_the_cad_parameters(params):
    tool = pytest.importorskip("openweld.tool")
    t = tool.TorchTool.from_cad_params(params)
    assert np.allclose(t.T_flange_tcp_nominal[:3, 3] * 1000, params["torch_holder"]["tip_in_flange_mm"], atol=0.1)
    proc = pytest.importorskip("openweld.calibration.procedure")
    faces, pts = proc.datum_from_params(PARAMS)
    assert set(faces) == {"top", "side", "end"} and len(pts["side"]) == 2
