#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# (This script is Apache-2.0. The design data it extracts and the designs that
#  use it are CERN-OHL-S-2.0, like the PAROL6 hardware they come from.)
"""Measure the PAROL6 interfaces that the OpenWeld CAD has to fit.

Run once (results are committed as cad/ref_interfaces.json):

    .venv/bin/python cad/analyse_refs.py
    .venv/bin/python cad/analyse_refs.py --verify-urdf <robot_descriptions>/urdf/parol6_description

What it does, and why it is done by measurement instead of by guessing:

1. The official pneumatic gripper holder (vendored, unmodified STL) is the part
   that carries the joint-5 homing surface and the joint-6 homing pin.  OpenWeld
   reuses it unchanged, so we must know exactly where its gripper-mounting
   faces and screw holes are.  The STL has no metadata, only triangles, so we
     a) find the Ø54 disc (the part that clamps the J6 shaft coupler) by a
        least-squares circle fit and the flange-face plane by the largest
        planar facet,
     b) map STL coordinates into the PAROL6 flange frame F (origin on the J6
        axis at the flange face, +Z out of the flange, +X "up" at standby),
        using the rotation found by registering the STL against the
        robot_descriptions pneumatic-gripper model (mean point distance
        0.33 mm, see --verify-urdf), and
     c) cut sections through the walls and fit circles to every closed loop:
        that gives each hole's centre and diameter in F.
2. The robot base hole pattern is taken from the vendored small mounting plate
   STEP: cylindrical faces of Ø4.2 (M5 tap drill) holes, referred to the Ø10
   hole on the J1 axis.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor" / "parol6"
OUT = HERE / "ref_interfaces.json"


# --------------------------------------------------------------------------- utils
def fit_circle(pts: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Algebraic (Kasa) least-squares circle fit -> centre, radius, rms residual."""
    x, y = pts[:, 0], pts[:, 1]
    A = np.c_[2 * x, 2 * y, np.ones(len(x))]
    b = x**2 + y**2
    (cx, cy, c), *_ = np.linalg.lstsq(A, b, rcond=None)
    r = float(np.sqrt(c + cx**2 + cy**2))
    res = float(np.sqrt(np.mean((np.hypot(x - cx, y - cy) - r) ** 2)))
    return np.array([cx, cy]), r, res


def section_loops(mesh: trimesh.Trimesh, axis: int, level: float) -> list[np.ndarray]:
    """Cut the mesh with the plane coord[axis] == level and return the closed
    loops as arrays of 2-D points (the two remaining coordinates, in order)."""
    n = np.zeros(3)
    n[axis] = 1.0
    o = np.zeros(3)
    o[axis] = level
    segs = trimesh.intersections.mesh_plane(mesh, n, o)
    keep = [i for i in range(3) if i != axis]
    segs2 = segs[:, :, keep]
    # union-find over segment endpoints (rounded) -> connected loops
    key = lambda p: (round(p[0], 4), round(p[1], 4))  # noqa: E731
    parent: dict = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for s in segs2:
        a, b = find(key(s[0])), find(key(s[1]))
        if a != b:
            parent[a] = b
    groups: dict = {}
    for s in segs2:
        groups.setdefault(find(key(s[0])), []).append(s)
    return [np.concatenate(g, axis=0) for g in groups.values()]


def circles_in_section(mesh, axis, level, max_d=20.0, max_res=0.08):
    out = []
    for loop in section_loops(mesh, axis, level):
        c, r, res = fit_circle(loop)
        if res < max_res and 2 * r < max_d:
            out.append({"centre": [round(float(c[0]), 3), round(float(c[1]), 3)], "d": round(2 * r, 3), "rms": round(res, 4)})
    return sorted(out, key=lambda h: (h["centre"][0], h["centre"][1]))


# ------------------------------------------------------------------ holder STL
def analyse_holder(stl: Path) -> dict:
    m = trimesh.load(str(stl))
    m.merge_vertices()
    assert m.is_watertight, "holder STL is not watertight"
    src_bounds = m.bounds.copy()

    # (a) flange-face plane: the largest -Z facet that is NOT the bottom (z=0)
    #     of the walls is the disc's outer face; the disc is the 15 mm thick
    #     part between that face and the top of the STL.
    fa = m.facets_area
    cands = []
    for i in np.argsort(-fa)[:30]:
        nrm = m.facets_normal[i]
        if nrm[2] < -0.999:
            z = float(m.vertices[m.faces[m.facets[i][0]][0]][2])
            if z > 1.0:
                cands.append((fa[i], z))
    z_face = max(cands)[1]
    z_top = float(src_bounds[1][2])
    disc_t = z_top - z_face

    # J6 axis: the centre of the Ø32 coupler recess (the shaft coupler's
    # flange sits in it, so this circle IS the J6 axis).  We do not use the
    # disc's outer circle: the J5 homing flat makes that fit biased.
    rec = [c for c in circles_in_section(m, 2, z_face + 4.0, max_d=40.0) if 30.0 < c["d"] < 34.0]
    assert len(rec) == 1, rec
    c_disc = np.array(rec[0]["centre"])
    # outer radius of the round part of the disc: the STL's +x and +y bounding
    # box sides are tangent to it (the homing flat is on the other side)
    r_disc = float(min(src_bounds[1][0] - c_disc[0], src_bounds[1][1] - c_disc[1]))
    res_disc = float(rec[0]["rms"])

    # (b) STL -> flange frame F.  Registration against robot_descriptions'
    #     pneumatic_gripper_link (which is placed in F by its URDF joint) gave:
    #     X_F = y_s - cy,  Y_F = x_s - cx,  Z_F = z_face - z_s   (det = +1)
    def to_F(p):
        p = np.atleast_2d(p)
        return np.c_[p[:, 1] - c_disc[1], p[:, 0] - c_disc[0], z_face - p[:, 2]]

    mF = m.copy()
    mF.vertices = to_F(m.vertices)
    if mF.volume < 0:
        mF.invert()
    bF = mF.bounds

    # (c) walls.  In F the gripper sat in the corner of an L of two 4 mm walls
    #     standing on the flange face (Z_F > 0): the "top" wall (inner face
    #     normal -X_F) and the "side" wall (inner face normal +Y_F).
    def planar(normal, zmin=0.5):
        best = None
        for i in np.argsort(-mF.facets_area)[:60]:
            if np.dot(mF.facets_normal[i], normal) > 0.999:
                pts = mF.vertices[np.unique(mF.faces[mF.facets[i]])]
                if pts[:, 2].min() > -0.01 and pts[:, 2].max() > zmin:
                    if best is None or mF.facets_area[i] > best[0]:
                        best = (mF.facets_area[i], pts)
        return best

    a_top_in, p_top_in = planar(np.array([-1.0, 0, 0]))
    a_top_out, p_top_out = planar(np.array([1.0, 0, 0]))
    a_side_in, p_side_in = planar(np.array([0, 1.0, 0]))
    a_side_out, p_side_out = planar(np.array([0, -1.0, 0]))
    x_top_in = float(np.mean(p_top_in[:, 0]))
    x_top_out = float(np.mean(p_top_out[:, 0]))
    y_side_in = float(np.mean(p_side_in[:, 1]))
    y_side_out = float(np.mean(p_side_out[:, 1]))

    # wall extents (from a section half-way up the walls)
    wall_z_top = float(bF[1][2])
    loops = section_loops(mF, 2, wall_z_top / 2)
    pts = np.concatenate(loops)
    top_pts = pts[pts[:, 0] > x_top_in - 0.05]
    side_pts = pts[pts[:, 1] < y_side_in + 0.05]
    top_wall = {"x": [x_top_in, x_top_out], "y": [float(top_pts[:, 1].min()), float(top_pts[:, 1].max())]}
    side_wall = {"y": [y_side_out, y_side_in], "x": [float(side_pts[:, 0].min()), float(side_pts[:, 0].max())]}

    # holes through the walls: sections at the wall mid-planes
    top_holes = circles_in_section(mF, 0, 0.5 * (x_top_in + x_top_out))  # (Y, Z)
    side_holes = circles_in_section(mF, 1, 0.5 * (y_side_in + y_side_out))  # (X, Z)
    # keep only holes that are really in the wall region (Z > 0)
    top_holes = [h for h in top_holes if h["centre"][1] > 0]
    side_holes = [h for h in side_holes if h["centre"][1] > 0]

    # coupler interface: sections through the disc web and the recess
    web = circles_in_section(mF, 2, -0.5 * (disc_t + 8.0) - 0.0, max_d=40.0)
    recess = circles_in_section(mF, 2, -4.0, max_d=40.0)

    # J5 homing feature: material of the disc outside its Ø54 circle
    # (section half-way through the disc; the outline beyond r_disc is the
    # squared-off corner that faces the forearm's J5 limit switch)
    sec = np.concatenate(section_loops(mF, 2, -0.5 * disc_t))
    rr = np.hypot(sec[:, 0], sec[:, 1])
    tab2 = sec[rr > r_disc + 0.5]
    tab = np.c_[tab2, np.full(len(tab2), -0.5 * disc_t)] if len(tab2) else np.zeros((0, 3))

    return {
        "source": "cad/vendor/parol6/Pneumatic_gripper_holder.STL (PAROL6 @ bfa5555, unmodified)",
        "stl_bounds_src_mm": np.round(src_bounds, 3).tolist(),
        "stl_volume_mm3": round(float(m.volume), 1),
        "transform_src_to_F": {
            "formula": "X_F = y_s - cy ; Y_F = x_s - cx ; Z_F = z_face - z_s",
            "cx": round(float(c_disc[0]), 4),
            "cy": round(float(c_disc[1]), 4),
            "z_face": round(z_face, 4),
            "matrix_4x4": [
                [0, 1, 0, round(-float(c_disc[1]), 4)],
                [1, 0, 0, round(-float(c_disc[0]), 4)],
                [0, 0, -1, round(z_face, 4)],
                [0, 0, 0, 1],
            ],
        },
        "bounds_F_mm": np.round(bF, 3).tolist(),
        "disc": {"d": round(2 * r_disc, 3), "axis_from": "Ø32 coupler recess circle fit", "recess_fit_rms": round(res_disc, 4), "z_range_F": [round(-disc_t, 3), 0.0]},
        "wall_tip_z_F": round(wall_z_top, 3),
        "gripper_face_top_wall": {
            "description": "inner face of the 'top' wall (normal -X_F): the MHZ2 gripper's back seated here",
            "x_inner_F": round(x_top_in, 3),
            "x_outer_F": round(x_top_out, 3),
            "y_range_F": [round(v, 3) for v in top_wall["y"]],
            "holes_YZ_F": top_holes,
        },
        "gripper_face_side_wall": {
            "description": "inner face of the 'side' wall (normal +Y_F)",
            "y_inner_F": round(y_side_in, 3),
            "y_outer_F": round(y_side_out, 3),
            "x_range_F": [round(v, 3) for v in side_wall["x"]],
            "holes_XZ_F": side_holes,
        },
        "coupler_web_section_Z": round(-0.5 * (disc_t + 8.0), 2),
        "coupler_web_circles_XY_F": web,
        "recess_section_circles_XY_F": recess,
        "j5_homing_tab_F": {
            "description": "disc material outside the Ø54 circle (the flat/tab the forearm limit switch is driven against); OpenWeld keeps it by reusing the holder unchanged",
            "x_range": [round(float(tab[:, 0].min()), 2), round(float(tab[:, 0].max()), 2)] if len(tab) else None,
            "y_range": [round(float(tab[:, 1].min()), 2), round(float(tab[:, 1].max()), 2)] if len(tab) else None,
            "z_range": [round(-disc_t, 2), 0.0],
            "max_radial_excess_mm": round(float(rr.max() - r_disc), 2),
        },
    }


def verify_registration(urdf_dir: Path, holder_info: dict) -> dict:
    """Mean distance between the holder (mapped into F) and the URDF's
    pneumatic gripper visual mesh (placed by the URDF joint), for the chosen
    rotation and its 3 alternatives about J6."""
    from scipy.spatial import cKDTree

    t = holder_info["transform_src_to_F"]
    H = trimesh.load(str(VENDOR / "Pneumatic_gripper_holder.STL"))
    T = np.array(t["matrix_4x4"], float)
    H.apply_transform(T)
    G = trimesh.load(str(urdf_dir / "meshes" / "pneumatic" / "pneumatic_gripper_link.STL"))
    # URDF: visual origin z+0.036; joint flange->link: xyz (0,0,-0.015) rpy (0,pi,0)
    Ry = np.diag([-1.0, 1.0, -1.0, 1.0])
    Tv = np.eye(4)
    Tv[2, 3] = 0.036
    Tj = np.eye(4)
    Tj[2, 3] = -0.015
    G.apply_transform(Tj @ Ry @ Tv)
    G.apply_scale(1000.0)
    tree = cKDTree(G.sample(60000, seed=1) if "seed" in trimesh.sample.sample_surface.__code__.co_varnames else G.sample(60000))
    pts = H.sample(4000)
    out = {}
    for ang in (0, 90, 180, 270):
        c, s = np.cos(np.radians(ang)), np.sin(np.radians(ang))
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        d, _ = tree.query(pts @ R.T)
        out[f"extra_rot_{ang}deg_mean_mm"] = round(float(np.mean(d)), 3)
    return out


# ------------------------------------------------------------ mounting plate
def analyse_base_plate(step: Path) -> dict:
    import cadquery as cq

    s = cq.importers.importStep(str(step))
    holes = {}
    for f in s.faces().vals():
        if f.geomType() != "CYLINDER":
            continue
        cyl = f._geomAdaptor().Cylinder()
        loc, d = cyl.Axis().Location(), cyl.Axis().Direction()
        if abs(abs(d.Z()) - 1) > 1e-6:
            continue
        holes[(round(loc.X(), 2), round(loc.Y(), 2))] = round(2 * cyl.Radius(), 2)
    j1 = [k for k, dia in holes.items() if abs(dia - 10.0) < 0.05]
    assert len(j1) == 1, f"expected one Ø10 centre hole, got {j1}"
    cx, cy = j1[0]
    m5 = sorted((round(x - cx, 2), round(y - cy, 2)) for (x, y), dia in holes.items() if abs(dia - 4.2) < 0.05)
    # PAROL6 uses the six M5 holes that form the 3 x 2 grid around J1 (docs:
    # "two more M5 ... stay empty under PAROL6")
    robot = [p for p in m5 if abs(p[0]) <= 40.01]
    bb = s.val().BoundingBox()
    return {
        "source": "cad/vendor/parol6/small_base.STEP (PAROL6 @ bfa5555)",
        "plate_bbox_rel_J1_mm": [round(bb.xmin - cx, 2), round(bb.xmax - cx, 2), round(bb.ymin - cy, 2), round(bb.ymax - cy, 2), round(bb.zmax - bb.zmin, 2)],
        "all_m5_tap_holes_rel_J1_mm": m5,
        "robot_m5_holes_rel_J1_mm": robot,
        "tap_drill_mm": 4.2,
        "thread": "M5",
        "screw": "6 x M5 x 16 DIN 912 (PAROL6 kit)",
        "note": "robot base frame origin = J1 axis on the mounting surface; +X forward (robot_descriptions base_link mesh: holes at x in {-40,0,40}, y = +-52.5)",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--holder", type=Path, default=VENDOR / "Pneumatic_gripper_holder.STL")
    ap.add_argument("--plate", type=Path, default=VENDOR / "small_base.STEP")
    ap.add_argument("--verify-urdf", type=Path, default=None, help="robot_descriptions urdf/parol6_description directory (data only)")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    holder = analyse_holder(a.holder)
    if a.verify_urdf:
        holder["registration_check"] = verify_registration(a.verify_urdf, holder)
    elif a.out.exists():  # keep the last verification result
        old = json.loads(a.out.read_text()).get("pneumatic_gripper_holder", {}).get("registration_check")
        if old:
            holder["registration_check"] = old
    res = {
        "_spdx": "CERN-OHL-S-2.0",
        "_generated_by": "cad/analyse_refs.py",
        "pneumatic_gripper_holder": holder,
        "robot_base_mounting": analyse_base_plate(a.plate),
    }
    a.out.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
