#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# This generator script is Apache-2.0.  The designs it produces (everything in
# cad/out/, cad/params.json) are licensed CERN-OHL-S-2.0, like the PAROL6
# hardware they attach to.
"""OpenWeld cell CAD generator: every part, assembly, drawing and number.

    .venv/bin/python cad/build_cad.py            # ~30-60 s

Inputs (all committed):
    cad/params_input.json    driving dimensions (edit this, not the code)
    cad/ref_interfaces.json  PAROL6 interfaces measured by cad/analyse_refs.py
    cad/cell_layout.json     fixture placement from tools/layout_study.py
    cad/vendor/parol6/       unmodified PAROL6 files (holder STL, base plate)

Outputs:
    cad/out/step/*.step      one STEP per part (in its assembly frame) and
                             the three assemblies (torch holder, fixture, cell)
    cad/out/stl/*.stl        printed parts + visual meshes (tool mesh in F)
    cad/out/dxf/*.dxf        flat parts: insulator, shield flat pattern,
                             cell base plate, fixture base plate
    cad/out/svg/*.svg        front/top/side projections for the docs
    cad/params.json          every number other code needs (TCP, mass, COM,
                             datum faces, touch points, pivot, hook ...)

Frames (all right-handed, millimetres inside this script):
    F  PAROL6 flange frame: origin on the J6 axis at the flange face, +Z out
       of the flange along J6, +X "up" in the standby pose.
    W  work frame: origin at the seam centre on the coupon top surface,
       X_W along the seam, Z_W up.
    B  robot base frame: origin on the J1 axis on the robot mounting surface
       (= top of the cell base plate), X forward, Z up.
Parts are modelled directly in the frame of the assembly they belong to, so
the numbers in the code are the numbers on the drawings.
"""
from __future__ import annotations

import json
import math
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import cadquery as cq
from cadquery import Vector as V

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
VENDOR = HERE / "vendor" / "parol6"

P = json.loads((HERE / "params_input.json").read_text())
REF = json.loads((HERE / "ref_interfaces.json").read_text())
LAYOUT = json.loads((HERE / "cell_layout.json").read_text())  # read-only input
RHO = P["materials_density_g_cm3"]
FILL = P["printing"]["fill_factor"]


# =========================================================================
# small geometry helpers
# =========================================================================
def box(x0, x1, y0, y1, z0, z1) -> cq.Shape:
    """Axis-aligned box from its bounds (bounds read like a drawing)."""
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, pnt=V(x0, y0, z0))


def cyl(r, p0, p1) -> cq.Shape:
    """Cylinder of radius r from point p0 to point p1."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    h = float(np.linalg.norm(d))
    return cq.Solid.makeCylinder(r, h, pnt=V(*p0), dir=V(*(d / h)))


def cone(r0, r1, p0, p1) -> cq.Shape:
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    h = float(np.linalg.norm(d))
    return cq.Solid.makeCone(r0, r1, h, pnt=V(*p0), dir=V(*(d / h)))


def tube(ro, ri, p0, p1) -> cq.Shape:
    return cyl(ro, p0, p1).cut(cyl(ri, p0, p1))


def fuse(*shapes) -> cq.Shape:
    s = shapes[0]
    for t in shapes[1:]:
        s = s.fuse(t)
    return s.clean()


def cut(a, *bs) -> cq.Shape:
    for b in bs:
        a = a.cut(b)
    return a.clean()


def compound(shapes) -> cq.Shape:
    return cq.Compound.makeCompound(list(shapes))


def rplate(x0, x1, y0, y1, z0, z1, r=0.0) -> cq.Shape:
    """Rectangular plate with rounded vertical corners."""
    wp = cq.Workplane("XY").workplane(offset=z0).center((x0 + x1) / 2, (y0 + y1) / 2).rect(x1 - x0, y1 - y0).extrude(z1 - z0)
    if r > 0:
        wp = wp.edges("|Z").fillet(r)
    return wp.val()


def slot_z(xc, yc, length_cc, width, z0, z1, along="x") -> cq.Shape:
    """Vertical slot (obround through-cut) between z0 and z1."""
    wp = cq.Workplane("XY").workplane(offset=z0).center(xc, yc).slot2D(length_cc + width, width, 0 if along == "x" else 90).extrude(z1 - z0)
    return wp.val()


def transform(shape: cq.Shape, T: np.ndarray) -> cq.Shape:
    """Rigid transform with a 4x4 matrix (mm)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf

    T = np.asarray(T, float)
    tr = gp_Trsf()
    tr.SetValues(*[float(v) for v in T[:3].ravel()])
    return cq.Shape.cast(BRepBuilderAPI_Transform(shape.wrapped, tr, True).Shape())


def rot_z(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def axis_angle(axis, ang):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def make_T(R, p):
    T = np.eye(4)
    T[:3, :3] = R
    T[:3, 3] = p
    return T


def screw(thread: str, length: float, head_at, direction) -> cq.Shape:
    """ISO 4762 (DIN 912) socket head cap screw.  head_at = point where the
    head's bearing face sits; direction = unit vector of the shank."""
    d = {"M3": 3.0, "M4": 4.0, "M5": 5.0, "M6": 6.0, "M8": 8.0}[thread]
    dk = {"M3": 5.5, "M4": 7.0, "M5": 8.5, "M6": 10.0, "M8": 13.0}[thread]
    k = d  # head height = d for DIN 912
    p = np.asarray(head_at, float)
    u = np.asarray(direction, float)
    u = u / np.linalg.norm(u)
    return fuse(cyl(dk / 2, p - k * u, p), cyl(d / 2 * 0.92, p, p + length * u))


# =========================================================================
# part registry
# =========================================================================
@dataclass
class Part:
    pid: str
    name: str
    shape: cq.Shape
    material: str
    process: str  # machined / printed / laser-cut + bent / purchased / ...
    group: str  # TH (torch holder, frame F), FX (fixture, W), CL (cell, B)
    qty: int = 1
    color: tuple = (0.75, 0.75, 0.75)
    stl: bool = False
    in_tool_mass: bool = True
    mass_kg_override: float | None = None
    com_override: np.ndarray | None = None
    density_override: float | None = None
    note: str = ""

    @property
    def frame(self) -> str:
        return {"TH": "F", "FX": "W", "CL": "B"}[self.group]

    @property
    def density(self) -> float:
        if self.density_override is not None:
            return self.density_override
        rho = RHO[self.material]
        if "printed" in self.process:
            rho *= FILL
        return rho

    @property
    def volume_mm3(self) -> float:
        return float(self.shape.Volume())

    @property
    def mass_kg(self) -> float:
        if self.mass_kg_override is not None:
            return self.mass_kg_override
        return self.volume_mm3 * self.density * 1e-6

    @property
    def com(self) -> np.ndarray:
        if self.com_override is not None:
            return np.asarray(self.com_override, float)
        c = cq.Shape.centerOfMass(self.shape)
        return np.array([c.x, c.y, c.z])

    @property
    def slug(self) -> str:
        import re

        n = re.sub(r"[^a-z0-9.]+", "_", self.name.lower().replace("+", " and ")).strip("_")
        return f"{self.pid}_{n}"


PARTS: dict[str, Part] = {}


def add(part: Part) -> Part:
    assert part.shape.isValid(), f"{part.pid} is not a valid solid"
    PARTS[part.pid] = part
    return part


# =========================================================================
# 1. TORCH HOLDER (frame F)
# =========================================================================
HOL = REF["pneumatic_gripper_holder"]
TOPW = HOL["gripper_face_top_wall"]
SIDEW = HOL["gripper_face_side_wall"]
Z_TIP = HOL["wall_tip_z_F"]  # 23.6: wall tips = top of the holder
TH = P["torch_holder"]
TOR = P["torch"]
AXIS = TH["axis_offset"]  # Z_F of the torch axis
TIP = TH["tip_distance"]  # J6 axis -> tungsten tip along the torch axis
INS = TH["insulator"]
BR = TH["bracket"]
SH = TH["shield"]
AD = TH["adapter"]
SA = TH["screws_A"]
SB = BR["screws_B"]

# derived stack heights along J6 (Z_F).  Why this order: the holder's walls
# end at Z_TIP; the insulator sits on them, the bracket on the insulator, and
# the clamp ring around the barrel on the bracket.  Every millimetre added
# here pushes the torch (200 g) further from J5 -> keep the stack tight.
Z_INS0 = Z_TIP
Z_INS1 = Z_INS0 + INS["t"]
Z_BR0 = Z_INS1
Z_BR1 = Z_BR0 + BR["base_t"]
R_BORE = (TOR["barrel_d"] + BR["bore_clearance"]) / 2
R_RING = R_BORE + BR["ring_wall"]
XC = BR["xc"]  # bracket centre along X_F at the middle of its slot travel
assert Z_BR1 <= AXIS - R_BORE - 1.0, "bracket base would cut into the barrel bore: raise axis_offset or thin the stack"

# torch geometry along -X_F
X_TIP = -TIP
X_CUP_END = -(TIP - TOR["stickout"])
X_CUP_TOP = X_CUP_END + TOR["cup_length"]
X_TOP = TOR["barrel_top_x"]


def build_holder_proxy() -> cq.Shape:
    """B-rep stand-in for the official STL (used in STEP assemblies, SVGs and
    clearance checks).  Printing uses the real STL; mass uses its volume."""
    r = HOL["disc"]["d"] / 2
    disc = cyl(r, (0, 0, -15.0), (0, 0, 0))
    # squared-off corner = the J5 homing surface (measured: flat at
    # Y_F = -27.05 from X_F -17 to 0, step at X_F = -20)
    tab = (
        cq.Workplane("XY").workplane(offset=-15.0)
        .polyline([(0.25, -r), (-17.0, -r), (-20.05, -24.0), (-20.05, -17.0), (0.0, -17.0)]).close().extrude(15.0).val()
    )
    disc = fuse(disc, tab)
    disc = cut(disc, cyl(16.1, (0, 0, -8.0), (0, 0, 0.1)), cyl(8.0, (0, 0, -15.1), (0, 0, 0)))
    for (x, y) in [(12, 0), (-12, 0), (0, 12), (0, -12)]:
        disc = cut(disc, cyl(1.85, (x, y, -15.1), (x, y, 0)))
    disc = cut(disc, cyl(3.0, (0, -23.125, -8), (0, -23.125, 0.1)), cyl(1.45, (0, -23.125, -15.1), (0, -23.125, 0)))
    top = box(TOPW["x_inner_F"], TOPW["x_outer_F"], TOPW["y_range_F"][0], TOPW["y_range_F"][1], 0, Z_TIP)
    for h in TOPW["holes_YZ_F"]:
        y, z = h["centre"]
        top = cut(top, cyl(h["d"] / 2, (TOPW["x_inner_F"] - 0.1, y, z), (TOPW["x_outer_F"] + 0.1, y, z)))
    side = box(SIDEW["x_range_F"][0], TOPW["x_inner_F"], SIDEW["y_outer_F"], SIDEW["y_inner_F"], 0, Z_TIP)
    for h in SIDEW["holes_XZ_F"]:
        x, z = h["centre"]
        side = cut(side, cyl(h["d"] / 2, (x, SIDEW["y_outer_F"] - 0.1, z), (x, SIDEW["y_inner_F"] + 0.1, z)))
    return fuse(disc, top, side)


def holder_mass_from_stl() -> tuple[float, np.ndarray, float]:
    """Mass and COM (in F) of the official holder from its STL volume."""
    import trimesh

    m = trimesh.load(str(VENDOR / "Pneumatic_gripper_holder.STL"))
    T = np.array(HOL["transform_src_to_F"]["matrix_4x4"], float)
    m.apply_transform(T)
    if m.volume < 0:
        m.invert()
    rho = RHO["PETG"] * FILL
    return float(m.volume * rho * 1e-6), np.asarray(m.center_mass, float), float(m.volume)


def a_screw_xy():
    return [tuple(p) for p in SA["xy"]]


def b_screw_xy():
    return [(XC, BR["slot_y"]), (XC, -BR["slot_y"])]


def build_adapter() -> cq.Shape:
    """TH-02 corner adapter.  It fills the L-corner where the MHZ2 gripper
    sat and is screwed to the holder through the SAME four Ø4.1 wall holes
    the gripper used (M4 into heat-set inserts) - so the official holder is
    used exactly as published.  Its flat top, flush with the wall tips, gives
    the insulator a 40 x 39 mm seat and takes the four 'A' screws."""
    g = AD["wall_gap"]
    x0, x1 = AD["x_min"], TOPW["x_inner_F"] - g
    y0, y1 = SIDEW["y_inner_F"] + g, AD["y_max"]
    z0 = AD["bottom_z"]
    a = box(x0, x1, y0, y1, z0, Z_TIP)
    holes = []
    for h in TOPW["holes_YZ_F"]:  # inserts entered from the +X face
        y, z = h["centre"]
        holes.append(cyl(AD["insert_hole_d"] / 2, (x1 + 0.1, y, z), (x1 - AD["insert_depth"], y, z)))
    for h in SIDEW["holes_XZ_F"]:  # inserts entered from the -Y face
        x, z = h["centre"]
        holes.append(cyl(AD["insert_hole_d"] / 2, (x, y0 - 0.1, z), (x, y0 + AD["insert_depth"], z)))
    # reliefs for the coupler's 4 screw heads and the Ø3.1 hole: they may
    # stand slightly proud of the flange face
    for (x, y) in [(12, 0), (-12, 0), (0, 12), (0, -12), (13.789, -13.789)]:
        holes.append(cyl(AD["relief_d"] / 2, (x, y, z0 - 0.1), (x, y, z0 + AD["relief_depth"])))
    # 'A' screws: clearance + deep counterbore from the bottom (heads hidden
    # inside the adapter, so no robot-side metal reaches the insulator's top)
    for (x, y) in a_screw_xy():
        holes.append(cyl(SA["clear_d"] / 2, (x, y, z0 - 0.1), (x, y, Z_TIP + 0.1)))
        holes.append(cyl(SA["cbore_d"] / 2, (x, y, z0 - 0.1), (x, y, z0 + SA["cbore_depth"])))
    return cut(a, *holes)


def build_insulator() -> cq.Shape:
    """TH-03 G10/FR4 insulator plate.  Only BLIND tapped holes: 'A' (M3) from
    the holder side, 'B' (M4) from the bracket side.  No hole goes through,
    so the only path between robot metal and torch metal is around the edge
    of the plate (creepage) or through solid G10."""
    x0, x1 = INS["x"]
    y0, y1 = INS["y"]
    p = rplate(x0, x1, y0, y1, Z_INS0, Z_INS1, INS["corner_r"])
    holes = []
    for (x, y) in a_screw_xy():
        holes.append(cyl(SA["tap_drill"] / 2, (x, y, Z_INS0 - 0.1), (x, y, Z_INS0 + SA["tap_depth"])))
    for (x, y) in b_screw_xy():
        holes.append(cyl(SB["tap_drill"] / 2, (x, y, Z_INS1 + 0.1), (x, y, Z_INS1 - SB["tap_depth"])))
    return cut(p, *holes)


def bracket_geometry():
    bx0, bx1 = XC - BR["base_len"] / 2, XC + BR["base_len"] / 2
    rx0, rx1 = XC - BR["ring_len"] / 2, XC + BR["ring_len"] / 2
    z_pinch = AXIS + R_BORE + BR["pinch_z_above_bore"]
    z_ear = z_pinch + BR["ear_top_above_screw"]
    return dict(bx0=bx0, bx1=bx1, rx0=rx0, rx1=rx1, z_pinch=z_pinch, z_ear=z_ear)


def build_bracket() -> cq.Shape:
    """TH-04 6061-T6 bracket: base plate + split clamp ring + pinch ears.
    The two slots along X_F give +-adjust_travel of torch height along the
    torch axis; the barrel itself is clamped by a 1.2 mm slit closed with one
    M4 screw (a flexure clamp - no loose parts, self-centring)."""
    g = bracket_geometry()
    hw = BR["base_half_w"]
    base = box(g["bx0"], g["bx1"], -hw, hw, Z_BR0, Z_BR1)
    boss = fuse(
        box(g["rx0"], g["rx1"], -R_RING, R_RING, Z_BR0, AXIS),
        cyl(R_RING, (g["rx0"], 0, AXIS), (g["rx1"], 0, AXIS)),
        box(g["rx0"], g["rx1"], -BR["ear_half_w"], BR["ear_half_w"], AXIS, g["z_ear"]),
    )
    b = fuse(base, boss)
    tr = TH["adjust_travel"]
    cuts = [
        cyl(R_BORE, (g["rx0"] - 1, 0, AXIS), (g["rx1"] + 1, 0, AXIS)),
        box(g["rx0"] - 1, g["rx1"] + 1, -BR["slit_w"] / 2, BR["slit_w"] / 2, AXIS, g["z_ear"] + 1),
        slot_z(XC, BR["slot_y"], 2 * tr, BR["slot_w"], Z_BR0 - 1, Z_BR1 + 1),
        slot_z(XC, -BR["slot_y"], 2 * tr, BR["slot_w"], Z_BR0 - 1, Z_BR1 + 1),
        # pinch screw: clearance + counterbore in the -Y ear, tapped (3.3) in +Y
        cyl(2.25, (XC, -BR["ear_half_w"] - 1, g["z_pinch"]), (XC, 0, g["z_pinch"])),
        cyl(4.0, (XC, -BR["ear_half_w"] - 1, g["z_pinch"]), (XC, -BR["ear_half_w"] + 4.0, g["z_pinch"])),
        cyl(1.65, (XC, 0, g["z_pinch"]), (XC, BR["ear_half_w"] + 1, g["z_pinch"])),
    ]
    zs = Z_BR0 + BR["shield_screw_z_above_base"]
    for y in (BR["shield_screw_y"], -BR["shield_screw_y"]):  # M3 tapped, shield
        cuts.append(cyl(1.25, (g["bx0"] - 0.1, y, zs), (g["bx0"] + 6.0, y, zs)))
    return cut(b, *cuts)


def shield_geometry():
    g = bracket_geometry()
    t, ri = SH["t"], SH["bend_r_inner"]
    xf1 = g["bx0"]  # flange inner face against the bracket end face
    xf0 = xf1 - t
    zp0 = Z_INS1 + SH["gap_above_insulator"]
    zp1 = zp0 + t
    xb, zb = xf0 - ri, zp1 + ri  # bend centre
    return dict(xf0=xf0, xf1=xf1, zp0=zp0, zp1=zp1, xb=xb, zb=zb, ri=ri, ro=ri + t, t=t)


def build_shield() -> cq.Shape:
    """TH-05 1 mm aluminium heat/UV shield, one 90 deg bend.  In the welding
    pose the torch is vertical and the J6 axis horizontal: the panel is then a
    vertical wall between the torch (Z_F = axis_offset) and the wrist (Z_F < 0)
    that stops the arc's radiation from reaching the printed wrist and holder.
    It is a wall parallel to the rising plume, not a roof over it, so it does
    not deflect hot gas sideways onto the wrist."""
    s = shield_geometry()
    hw = SH["half_w"]
    flange = box(s["xf0"], s["xf1"], -hw, hw, s["zb"], SH["flange_top_z"])
    panel = box(SH["end_x"], s["xb"], -hw, hw, s["zp0"], s["zp1"])
    ring = tube(s["ro"], s["ri"], (s["xb"], -hw, s["zb"]), (s["xb"], hw, s["zb"]))
    quad = box(s["xb"], s["xb"] + s["ro"] + 0.01, -hw - 1, hw + 1, s["zb"] - s["ro"] - 0.01, s["zb"])
    bend = ring.intersect(quad)
    sh = fuse(flange, bend, panel)
    zs = Z_BR0 + BR["shield_screw_z_above_base"]
    for y in (BR["shield_screw_y"], -BR["shield_screw_y"]):
        sh = cut(sh, cyl(SH["hole_d"] / 2, (s["xf0"] - 1, y, zs), (s["xf1"] + 1, y, zs)))
    return sh


def build_torch() -> dict[str, cq.Shape]:
    """TH-06 machine torch, purchased: barrel + gas-lens body + cup + electrode
    (envelope and mass model only)."""
    ax = lambda x: (x, 0.0, AXIS)  # noqa: E731
    barrel = cyl(TOR["barrel_d"] / 2, ax(X_CUP_TOP), ax(X_TOP))
    lens = cyl(TOR["gas_lens_d"] / 2, ax(X_CUP_END + 6.0), ax(X_CUP_TOP))
    body = fuse(barrel, lens)
    cup = tube(TOR["cup_od"] / 2, TOR["cup_id"] / 2, ax(X_CUP_END), ax(X_CUP_TOP))
    re = TOR["electrode_d"] / 2
    l_cone = re / math.tan(math.radians(TOR["electrode_included_angle_deg"] / 2))
    tung = fuse(cone(0.0, re, ax(X_TIP), ax(X_TIP + l_cone)), cyl(re, ax(X_TIP + l_cone), ax(TOR["electrode_visible_to_x"])))
    body = cut(body, cyl(re + 0.05, ax(X_CUP_END - 1), ax(TOR["electrode_visible_to_x"])))
    return {"body": body, "cup": cup, "tungsten": tung}


def build_coupler_proxy() -> cq.Shape:
    """PAROL6 BOM shaft coupler (8 mm bore, flange in the holder's Ø32
    recess, hub in the Ø16 bore).  Robot side, NOT part of the tool mass: the
    robot model's flange_link (55.5 g) already carries it."""
    return cut(fuse(cyl(15.75, (0, 0, -8.0), (0, 0, -3.0)), cyl(7.75, (0, 0, -20.0), (0, 0, -8.0))), cyl(4.0, (0, 0, -21), (0, 0, -2)))


def build_fasteners_th() -> dict[str, cq.Shape]:
    out = {}
    # wall screws M4x10 through the holder walls into the adapter's inserts
    ws = []
    for h in TOPW["holes_YZ_F"]:
        y, z = h["centre"]
        ws.append(screw("M4", TH["screws_wall"]["length"], (TOPW["x_outer_F"], y, z), (-1, 0, 0)))
    for h in SIDEW["holes_XZ_F"]:
        x, z = h["centre"]
        ws.append(screw("M4", TH["screws_wall"]["length"], (x, SIDEW["y_outer_F"], z), (0, 1, 0)))
    out["wall_screws"] = compound(ws)
    ins = []
    x1 = TOPW["x_inner_F"] - AD["wall_gap"]
    for h in TOPW["holes_YZ_F"]:
        y, z = h["centre"]
        ins.append(tube(AD["insert_hole_d"] / 2, 2.0, (x1, y, z), (x1 - 8.0, y, z)))
    y0 = SIDEW["y_inner_F"] + AD["wall_gap"]
    for h in SIDEW["holes_XZ_F"]:
        x, z = h["centre"]
        ins.append(tube(AD["insert_hole_d"] / 2, 2.0, (x, y0, z), (x, y0 + 8.0, z)))
    out["inserts"] = compound(ins)
    zc = AD["bottom_z"] + SA["cbore_depth"]
    out["screws_A"] = compound([screw("M3", SA["length"], (x, y, zc), (0, 0, 1)) for (x, y) in a_screw_xy()])
    wb = []
    for (x, y) in b_screw_xy():
        wb.append(tube(SB["washer_d"] / 2, 2.2, (x, y, Z_BR1), (x, y, Z_BR1 + SB["washer_t"])))
        wb.append(screw("M4", SB["length"], (x, y, Z_BR1 + SB["washer_t"]), (0, 0, -1)))
    out["screws_B"] = compound(wb)
    g = bracket_geometry()
    out["pinch_screw"] = screw("M4", 12.0, (XC, -BR["ear_half_w"] + 4.0, g["z_pinch"]), (0, 1, 0))
    s = shield_geometry()
    zs = Z_BR0 + BR["shield_screw_z_above_base"]
    out["shield_screws"] = compound([screw("M3", 6.0, (s["xf0"], y, zs), (1, 0, 0)) for y in (BR["shield_screw_y"], -BR["shield_screw_y"])])
    return out


def build_stickout_gauge() -> cq.Shape:
    """TH-07: slips over the #6 cup; the cup end seats on the internal
    shoulder; the tungsten is pushed down until it bottoms on the floor
    -> stickout = depth between shoulder and floor.  Built along its own +Z
    (cup end at z = 0, open end up); window lets you see the electrode."""
    g = P["stickout_gauge"]
    so = g["stickout"]
    od, fl = g["od"], g["floor_t"]
    body = cyl(od / 2, (0, 0, -so - fl), (0, 0, g["bore_depth"]))
    body = cut(
        body,
        cyl((TOR["cup_od"] + g["bore_clearance"]) / 2, (0, 0, 0), (0, 0, g["bore_depth"] + 1)),
        cyl(g["inner_d"] / 2, (0, 0, -so), (0, 0, 0.1)),
        box(-g["window_w"] / 2, g["window_w"] / 2, 0, od, -so + 0.5, g["bore_depth"] * 0.6),
    )
    # engraved value on the side (shallow groove ring = 'read me')
    return body


def build_torch_holder():
    hm, hcom, hvol = holder_mass_from_stl()
    add(Part("TH-01", "Pneumatic gripper holder (official PAROL6, unmodified)", build_holder_proxy(), "PETG", "printed (STL from PAROL6, 100% as published)", "TH",
             color=(0.85, 0.85, 0.9), mass_kg_override=hm, com_override=hcom,
             note=f"STEP is a B-rep proxy; print cad/out/stl/TH-01_official_holder_print.stl. Mass from STL volume {hvol:.0f} mm3 x PETG x fill {FILL}."))
    add(Part("TH-02", "Corner adapter", build_adapter(), "ASA", "printed", "TH", color=(0.3, 0.3, 0.32), stl=True,
             note="ASA (or PETG), 6 perimeters, 50 % gyroid, print top face down on the bed; 4 x M4 heat-set inserts"))
    add(Part("TH-03", "Insulator plate", build_insulator(), "G10/FR4", "machined (CNC/waterjet + drill/tap)", "TH", color=(0.75, 0.68, 0.2)))
    add(Part("TH-04", "Torch bracket with split clamp ring", build_bracket(), "6061-T6", "machined", "TH", color=(0.7, 0.72, 0.75)))
    add(Part("TH-05", "Heat-UV shield", build_shield(), "Al-1050-H14", "laser-cut + bent", "TH", color=(0.82, 0.84, 0.86)))
    t = build_torch()
    re = TOR["electrode_d"] / 2
    m_cup = t["cup"].Volume() * RHO["alumina"] * 1e-6
    m_w = t["tungsten"].Volume() * RHO["tungsten (EWLa-2)"] * 1e-6
    rho_body = (TOR["mass_kg"] - m_cup - m_w) / (t["body"].Volume() * 1e-6)
    add(Part("TH-06", "Machine TIG torch (purchased)", t["body"], "torch body (lumped)", "purchased", "TH", color=(0.15, 0.15, 0.15), density_override=rho_body,
             note="straight air-cooled machine torch, 125-150 A, 15.9 mm (5/8 in) barrel; body density lumped so torch = %.0f g" % (TOR["mass_kg"] * 1000)))
    add(Part("TH-06b", "Gas-lens cup no6 (purchased)", t["cup"], "alumina", "purchased", "TH", color=(0.9, 0.55, 0.45)))
    add(Part("TH-06c", f"Tungsten electrode {TOR['electrode_d']:g} mm EWLa-2 (purchased)", t["tungsten"], "tungsten (EWLa-2)", "purchased", "TH", color=(0.5, 0.5, 0.6)))
    f = build_fasteners_th()
    add(Part("TH-F1", "Wall screws M4x10 DIN 912", f["wall_screws"], "steel", "purchased", "TH", qty=4, color=(0.2, 0.2, 0.2)))
    add(Part("TH-F2", "Heat-set inserts M4", f["inserts"], "brass", "purchased", "TH", qty=4, color=(0.8, 0.65, 0.2)))
    add(Part("TH-F3", "Screws A M3x20 DIN 912 (holder side)", f["screws_A"], "steel", "purchased", "TH", qty=4, color=(0.2, 0.2, 0.2)))
    add(Part("TH-F4", "Screws B M4x12 DIN 912 + washers (bracket side)", f["screws_B"], "steel", "purchased", "TH", qty=2, color=(0.2, 0.2, 0.2)))
    add(Part("TH-F5", "Pinch screw M4x12 DIN 912", f["pinch_screw"], "steel", "purchased", "TH", color=(0.2, 0.2, 0.2)))
    add(Part("TH-F6", "Shield screws M3x6 DIN 912", f["shield_screws"], "steel", "purchased", "TH", qty=2, color=(0.2, 0.2, 0.2)))
    add(Part("TH-00", "Shaft coupler (PAROL6 BOM, reference)", build_coupler_proxy(), "steel", "purchased (robot BOM)", "TH", color=(0.6, 0.6, 0.6), in_tool_mass=False,
             note="already on the robot; counted in the robot model's flange_link, not in the tool mass"))
    add(Part("TH-07", "Tungsten stickout gauge", build_stickout_gauge(), "6061-T6", "machined (or printed)", "TH", color=(0.6, 0.8, 0.9), stl=True, in_tool_mass=False,
             note="own frame: cup end on z = 0; not mounted on the robot"))


# -------------------------------------------------------------------------
# torch-holder analysis: mass/COM, tip, insulation, deflection, shading
# -------------------------------------------------------------------------
TOOL_IDS = ["TH-01", "TH-02", "TH-03", "TH-04", "TH-05", "TH-06", "TH-06b", "TH-06c", "TH-F1", "TH-F2", "TH-F3", "TH-F4", "TH-F5", "TH-F6"]
ROBOT_METAL = ["TH-00", "TH-F1", "TH-F2", "TH-F3"]
TORCH_METAL = ["TH-04", "TH-05", "TH-06", "TH-06b", "TH-06c", "TH-F4", "TH-F5", "TH-F6"]


def tool_mass_properties() -> dict:
    ms = np.array([PARTS[i].mass_kg for i in TOOL_IDS])
    cs = np.array([PARTS[i].com for i in TOOL_IDS])
    m = float(ms.sum())
    com = (ms[:, None] * cs).sum(0) / m
    return {"mass_kg": m, "com_mm": com, "by_part": {i: round(PARTS[i].mass_kg * 1000, 1) for i in TOOL_IDS}}


def tip_from_geometry() -> np.ndarray:
    """Tungsten point = the electrode solid's vertex furthest along -X_F."""
    vs = np.array([v.toTuple() for v in PARTS["TH-06c"].shape.Vertices()])
    return vs[np.argmin(vs[:, 0])]


def rect_dist(p, r):
    x0, x1, y0, y1 = r
    dx = max(x0 - p[0], 0.0, p[0] - x1)
    dy = max(y0 - p[1], 0.0, p[1] - y1)
    return math.hypot(dx, dy)


def insulation_regions() -> dict:
    """Footprints (X_F, Y_F rectangles) that touch the insulator.  Bottom
    face: everything at ROBOT potential - the printed holder walls and the
    adapter are treated as conductive (worst case: soot, spatter, moisture).
    Top face: everything at TORCH potential - the bracket over its whole slot
    travel and the shield's projection (0.5 mm above the plate)."""
    g = bracket_geometry()
    tr = TH["adjust_travel"]
    s = shield_geometry()
    robot = [
        [TOPW["x_inner_F"], TOPW["x_outer_F"], TOPW["y_range_F"][0], TOPW["y_range_F"][1]],
        [SIDEW["x_range_F"][0], TOPW["x_inner_F"], SIDEW["y_outer_F"], SIDEW["y_inner_F"]],
        [AD["x_min"], TOPW["x_inner_F"] - AD["wall_gap"], SIDEW["y_inner_F"] + AD["wall_gap"], AD["y_max"]],
    ]
    torch = [
        [g["bx0"] - tr, g["bx1"] + tr, -BR["base_half_w"], BR["base_half_w"]],
        [SH["end_x"] - tr, s["xf1"] + tr, -SH["half_w"], SH["half_w"]],
    ]
    return {"insulator_xy": [INS["x"][0], INS["x"][1], INS["y"][0], INS["y"][1]], "t": INS["t"], "robot_side_bottom": robot, "torch_side_top": torch}


def creepage(reg: dict, step=0.25) -> tuple[float, list]:
    """Shortest surface path robot -> torch: along the bottom face to the
    plate edge, up the edge (thickness t), along the top face.  There are no
    through holes, so no other surface path exists.  (Corner radius ignored:
    conservative, the straight corner is shorter.)"""
    x0, x1, y0, y1 = reg["insulator_xy"]
    t = reg["t"]
    best, where = 1e9, None
    per = []
    for x in np.arange(x0, x1 + 1e-9, step):
        per += [(x, y0), (x, y1)]
    for y in np.arange(y0, y1 + 1e-9, step):
        per += [(x0, y), (x1, y)]
    for p in per:
        db = min(rect_dist(p, r) for r in reg["robot_side_bottom"])
        dt = min(rect_dist(p, r) for r in reg["torch_side_top"])
        c = db + t + dt
        if c < best:
            best, where = c, [round(p[0], 2), round(p[1], 2), round(db, 2), round(dt, 2)]
    return best, where


def clearance_robot_torch() -> float:
    a = compound([PARTS[i].shape for i in ROBOT_METAL])
    b = compound([PARTS[i].shape for i in TORCH_METAL])
    return float(a.distance(b))


def bracket_sections(z):
    """Rectangles (x0,x1,y0,y1, sign) of the bracket's cross-section at
    height z (sign -1 = hole).  Used by the beam model below."""
    g = bracket_geometry()
    hw = BR["base_half_w"]
    tr = TH["adjust_travel"]
    if z <= Z_BR1:
        rs = [(g["bx0"], g["bx1"], -hw, hw, 1)]
        for sy in (BR["slot_y"], -BR["slot_y"]):
            rs.append((XC - tr - BR["slot_w"] / 2, XC + tr + BR["slot_w"] / 2, sy - BR["slot_w"] / 2, sy + BR["slot_w"] / 2, -1))
        return rs
    rs = [(g["rx0"], g["rx1"], -R_RING, R_RING, 1)]
    if z > AXIS - R_BORE:
        c = math.sqrt(max(R_BORE**2 - (AXIS - z) ** 2, 0.0))
        rs.append((g["rx0"], g["rx1"], -c, c, -1))
    return rs


def _rect_J(a, b):
    a, b = max(a, b), min(a, b)
    if b <= 0:
        return 0.0
    return a * b**3 * (1 / 3 - 0.21 * (b / a) * (1 - b**4 / (12 * a**4)))


def section_props(z):
    rs = bracket_sections(z)
    A = sum(s * (x1 - x0) * (y1 - y0) for x0, x1, y0, y1, s in rs)
    cx = sum(s * (x1 - x0) * (y1 - y0) * (x0 + x1) / 2 for x0, x1, y0, y1, s in rs) / A
    cy = sum(s * (x1 - x0) * (y1 - y0) * (y0 + y1) / 2 for x0, x1, y0, y1, s in rs) / A
    Ixx = sum(s * ((x1 - x0) * (y1 - y0) ** 3 / 12 + (x1 - x0) * (y1 - y0) * ((y0 + y1) / 2 - cy) ** 2) for x0, x1, y0, y1, s in rs)
    Iyy = sum(s * ((y1 - y0) * (x1 - x0) ** 3 / 12 + (x1 - x0) * (y1 - y0) * ((x0 + x1) / 2 - cx) ** 2) for x0, x1, y0, y1, s in rs)
    # torsion: sum of the solid strips (open-section approximation, conservative)
    pos = rs[0]
    L = pos[1] - pos[0]
    ys = [pos[2], pos[3]]
    for x0, x1, y0, y1, s in rs[1:]:
        ys += [y0, y1]
    ys = sorted(ys)
    J = 0.0
    holes = [(y0, y1) for x0, x1, y0, y1, s in rs[1:]]
    for ya, yb in zip(ys[:-1], ys[1:]):
        mid = (ya + yb) / 2
        if any(h0 < mid < h1 for h0, h1 in holes):
            continue
        J += _rect_J(L, yb - ya)
    return A, Ixx, Iyy, J


def beam_tip_deflection(forces) -> dict:
    """Bracket as a cantilever along +Z_F from its seat on the insulator
    (clamped, z = Z_BR0) to the clamp-ring centre (z = AXIS), where the rigid
    torch is attached.  forces = [(F_vec N, point_F mm), ...] on the torch.
    Euler-Bernoulli bending + Saint-Venant torsion + Timoshenko shear,
    integrated numerically over the varying section.  Returns the tungsten tip
    displacement (mm) caused by the bracket's elasticity alone."""
    E = P["loads"]["E_MPa"]["6061-T6"]
    G = E / (2 * (1 + P["loads"]["nu_al"]))
    pc = np.array([XC, 0.0, AXIS])
    F = sum(np.asarray(f, float) for f, _ in forces)
    M = sum(np.cross(np.asarray(p, float) - pc, np.asarray(f, float)) for f, p in forces)
    zs = np.linspace(Z_BR0, AXIS, 801)
    dz = zs[1] - zs[0]
    th = np.zeros(3)
    d = np.zeros(3)
    for z in zs[:-1] + dz / 2:
        A, Ixx, Iyy, J = section_props(z)
        Mz = M + np.cross(pc - np.array([XC, 0, z]), F)  # internal moment at z
        kap = np.array([Mz[0] / (E * Ixx), Mz[1] / (E * Iyy), Mz[2] / (G * J)])
        th_mid = th + kap * dz / 2
        d += np.cross(th_mid, np.array([0, 0, 1.0])) * dz + np.array([F[0], F[1], 0]) / (G * A * 5 / 6) * dz + np.array([0, 0, F[2] / (E * A)]) * dz
        th += kap * dz
    tip = np.array([X_TIP, 0.0, AXIS])
    return {"tip_mm": d + np.cross(th, tip - pc), "clamp_rot_rad": th, "F": F, "M": M}


def deflection_check(com_torch) -> dict:
    Fc = P["loads"]["cable_force_N"]
    W = TOR["mass_kg"] * P["loads"]["g"]
    top = np.array([X_TOP, 0, AXIS])
    worst_weld, worst_any = 0.0, 0.0
    det_weld = det_any = None
    gdirs = [np.array(v, float) / np.linalg.norm(v) for v in
             [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
              (1, 1, 0), (1, -1, 0), (-1, 1, 0), (-1, -1, 0), (1, 0, 1), (1, 0, -1), (-1, 0, 1), (-1, 0, -1),
              (0, 1, 1), (0, 1, -1), (0, -1, 1), (0, -1, -1)]]
    for a in np.radians(np.arange(0, 360, 15)):
        u = np.array([0, math.cos(a), math.sin(a)])
        # welding pose: torch vertical, gravity along -X_F (down the electrode)
        r = beam_tip_deflection([(Fc * u, top), (W * np.array([-1.0, 0, 0]), com_torch)])
        lat = float(np.hypot(r["tip_mm"][1], r["tip_mm"][2]))
        if lat > worst_weld:
            worst_weld, det_weld = lat, r
        # any robot pose: gravity in any of 18 directions
        for gd in gdirs:
            r = beam_tip_deflection([(Fc * u, top), (W * gd, com_torch)])
            tot = float(np.linalg.norm(r["tip_mm"]))
            if tot > worst_any:
                worst_any, det_any = tot, r
    # stiffer reference for the learner: the printed parts under the same load
    # (adapter + holder walls as one PETG block 46 x 43 x 23.6 mm)
    E_p = P["loads"]["E_MPa"]["PETG"]
    I_p = 43 * 46**3 / 12
    Mmax = float(np.linalg.norm(det_any["M"])) + float(np.linalg.norm(det_any["F"])) * (AXIS - Z_TIP / 2)
    th_p = Mmax * Z_TIP / (E_p * I_p)
    lever = math.hypot(TIP, AXIS - Z_TIP / 2)
    return {
        "deflection_mm": round(max(worst_any, worst_weld), 6),
        "weld_pose_lateral_mm": round(worst_weld, 6),
        "weld_pose_along_electrode_mm": round(float(abs(det_weld["tip_mm"][0])), 6),
        "worst_case_total_mm": round(worst_any, 6),
        "target_mm": P["loads"]["deflection_target_mm"],
        "loads": f"{Fc} N cable pull at the barrel top (any direction normal to the torch) + torch weight {W:.2f} N",
        "printed_parts_estimate_mm": round(th_p * lever, 5),
        "note": "bracket = Euler-Bernoulli + torsion + shear cantilever from its insulator seat to the clamp centre; torch rigid. Contacts (bolted joints, the J6 coupler set screws) and the robot itself are softer and are not included.",
    }


def _seg_hits_box(a, b, bx):
    """Slab test: does segment a->b cross the axis-aligned box bx?"""
    lo, hi = np.array(bx[0::2]), np.array(bx[1::2])
    d = b - a
    t0, t1 = 0.0, 1.0
    for k in range(3):
        if abs(d[k]) < 1e-12:
            if a[k] < lo[k] or a[k] > hi[k]:
                return False
            continue
        ta, tb = (lo[k] - a[k]) / d[k], (hi[k] - a[k]) / d[k]
        ta, tb = min(ta, tb), max(ta, tb)
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 > t1:
            return False
    return True


def shield_shading(n=3000, seed=3) -> dict:
    """Lines of sight from the arc (1.5 mm below the tip) to the printed
    parts: what fraction is blocked (a) by the shield alone and (b) by the
    shield + G10 plate + bracket?  Targets: the holder's disc rim and walls,
    and the wrist housing (57 x 54 mm envelope of PAROL6 wrist.STL,
    Z_F = -15 ... -81), sampled on the faces that see the arc."""
    rng = np.random.default_rng(seed)
    arc = np.array([X_TIP - P["fixture"]["weld"]["arc_length"], 0, AXIS])
    s = shield_geometry()
    g = bracket_geometry()
    shield = [SH["end_x"], s["xb"], -SH["half_w"], SH["half_w"], s["zp0"], s["zp1"]]
    opaque = [shield, [INS["x"][0], INS["x"][1], INS["y"][0], INS["y"][1], Z_INS0, Z_INS1],
              [g["bx0"], g["bx1"], -BR["base_half_w"], BR["base_half_w"], Z_BR0, Z_BR1]]
    out = {}
    for name in ("holder", "wrist"):
        pts = []
        for _ in range(n):
            if name == "holder":
                a = rng.uniform(math.pi / 2, 3 * math.pi / 2)  # the half facing -X_F (the arc side)
                pts.append([27.05 * math.cos(a), 27.05 * math.sin(a), rng.uniform(-15, Z_TIP)])
            else:
                if rng.random() < 0.5:
                    pts.append([-28.5, rng.uniform(-27, 27), rng.uniform(-81, -15)])
                else:
                    pts.append([rng.uniform(-28.5, 28.5), rng.choice([-27.0, 27.0]), rng.uniform(-81, -15)])
        pts = np.array(pts)
        hs = sum(_seg_hits_box(arc, q, shield) for q in pts)
        ha = sum(any(_seg_hits_box(arc, q, bx) for bx in opaque) for q in pts)
        out[name] = {"blocked_by_shield": round(hs / n, 3), "blocked_by_shield_insulator_bracket": round(ha / n, 3)}
    out["samples_each"] = n
    return out


# =========================================================================
# 2. WELD FIXTURE (frame W)
# =========================================================================
FX = P["fixture"]
CP = FX["coupon"]
BB = FX["backing_bar"]
FB = FX["base"]
SS = FX["side_support"]
CB = FX["clamp_bar"]
DT = FX["datum"]
PV = FX["pivot"]
LG = FX["legs"]
Z_BASE1 = -CP["t"] - BB["t"]  # fixture base top (W)
Z_BASE0 = Z_BASE1 - FB["t"]
SEAM_B = np.array(LAYOUT["seam_centre_m"], float) * 1000.0  # mm in B
YAW = float(LAYOUT["seam_yaw_deg"])
T_BW = make_T(rot_z(YAW), SEAM_B)  # W -> B
Z_LEG0 = -SEAM_B[2]  # robot mounting surface in W


def datum_r_eff() -> float:
    """Horizontal offset between the tungsten point and the face at contact:
    with the point DT['touch_depth'] below the top edge, the flank touches
    the top edge where the cone radius is depth * tan(half angle)."""
    return DT["touch_depth"] * math.tan(math.radians(TOR["electrode_included_angle_deg"] / 2))


def fixture_holes_base():
    """Every hole in the fixture base plate: (x, y, d, kind)."""
    h = []
    for x in (-40.0, 0.0, 40.0):
        h.append((x, 0.0, 5.5, "CB_M5_FROM_BELOW(backing bar)"))
    for sy in (1, -1):
        for x in (-40.0, 40.0):
            h.append((x, sy * 35.0, 5.5, "CB_M5_FROM_BELOW(side support)"))
    # datum frame: 2 dowels (round + slot) + 4 x M6 tapped
    h += [(-125.0, -70.0, 6.0, "REAM_6H7(datum dowel, round)"), (107.0, -70.0, 6.0, "REAM_6H7(datum dowel, diamond)")]
    for (x, y) in [(-80.0, -70.0), (40.0, -70.0), (107.0, 22.0), (-125.0, 22.0)]:
        h.append((x, y, 5.0, "TAP_M6(datum frame)"))
    for xc in (sum(LG["x1"]) / 2, sum(LG["x2"]) / 2):
        for y in LG["bolt_y"]:
            h.append((xc, y, 14.0, "ACCESS_14(leg bolt M8, hex key)"))
        for y in (-60.0, -20.0, 25.0):
            h.append((xc, y, 6.4, "CSK_M6_90DEG(to leg)"))
    h.append((FX["ground_stud"]["xy"][0], FX["ground_stud"]["xy"][1], 6.8, "TAP_M8(ground stud)"))
    return h


def build_fixture():
    hb = BB["half_w"]
    # coupons ------------------------------------------------------------
    L, w, t = CP["length"], CP["width"], CP["t"]
    c1 = box(-L / 2, L / 2, 0, w, -t, 0)
    c2 = box(-L / 2, L / 2, -w, 0, -t, 0)
    add(Part("FX-11", "Coupons 100x50x1 AISI 304", compound([c1, c2]), "AISI 304", "purchased (sheared)", "FX", qty=2, color=(0.8, 0.8, 0.85), in_tool_mass=False))
    # copper backing bar ---------------------------------------------------
    bar = box(-BB["x"], BB["x"], -hb, hb, Z_BASE1, -t)
    bar = cut(bar, box(-BB["x"] - 1, BB["x"] + 1, -BB["groove_w"] / 2, BB["groove_w"] / 2, -t - BB["groove_d"], -t + 0.1))
    for x in (-40.0, 0.0, 40.0):
        bar = cut(bar, cyl(2.1, (x, 0, Z_BASE1 - 0.1), (x, 0, Z_BASE1 + 8.0)))
    add(Part("FX-03", "Copper backing bar grooved", bar, "Cu-ETP (C110)", "machined", "FX", color=(0.85, 0.5, 0.25), in_tool_mass=False,
             note="groove 3 x 1 mm under the joint: lets the root penetrate without fusing to the bar; copper pulls heat out of thin sheet"))
    # side supports --------------------------------------------------------
    sups = []
    for sgn in (1, -1):
        y0, y1 = sorted((sgn * SS["y"][0], sgn * SS["y"][1]))
        s = box(-SS["x"], SS["x"], y0, y1, Z_BASE1, -t)
        for x in (-CB["screw_x"], CB["screw_x"]):
            s = cut(s, cyl(2.5, (x, sgn * CB["screw_y"], Z_BASE1 - 0.1), (x, sgn * CB["screw_y"], -t + 0.1)))
        s = cut(s, cyl(FX["end_stop"]["d"] / 2, (FX["end_stop"]["x"], sgn * FX["end_stop"]["y"], -t - 6), (FX["end_stop"]["x"], sgn * FX["end_stop"]["y"], -t + 0.1)))
        for x in (-40.0, 40.0):
            s = cut(s, cyl(2.1, (x, sgn * 35.0, Z_BASE1 - 0.1), (x, sgn * 35.0, Z_BASE1 + 8)))
        sups.append(s)
    add(Part("FX-04", "Side supports", compound(sups), "6061-T6", "machined", "FX", qty=2, color=(0.65, 0.68, 0.72), in_tool_mass=False))
    # clamp bars -----------------------------------------------------------
    bars = []
    for sgn in (1, -1):
        ly0, ly1 = sorted((sgn * CB["lip_y"][0], sgn * CB["lip_y"][1]))
        by0, by1 = sorted((sgn * CB["body_y"][0], sgn * CB["body_y"][1]))
        b = fuse(box(-CB["x"], CB["x"], ly0, ly1, 0, CB["lip_h"]), box(-CB["x"], CB["x"], by0, by1, 0, CB["body_h"]))
        for x in (-CB["screw_x"], CB["screw_x"]):
            b = cut(b, cyl(3.3, (x, sgn * CB["screw_y"], -0.1), (x, sgn * CB["screw_y"], CB["body_h"] + 0.1)))
        bars.append(b)
    add(Part("FX-05", "Clamp bars", compound(bars), "steel", "machined", "FX", qty=2, color=(0.35, 0.37, 0.4), in_tool_mass=False,
             note=f"lip {CB['lip_h']:g} mm high clamps {CB['lip_y'][0]:g}-{CB['lip_y'][1]:g} mm from the joint; the {CB['body_h']:g} mm body starts {CB['body_y'][0]:g} mm out so the cup (R 9.5) passes"))
    cs = []
    for sgn in (1, -1):
        for x in (-CB["screw_x"], CB["screw_x"]):
            cs.append(screw("M6", 20.0, (x, sgn * CB["screw_y"], CB["body_h"]), (0, 0, -1)))
    add(Part("FX-F1", "Clamp screws M6x20 DIN 912", compound(cs), "steel", "purchased", "FX", qty=4, color=(0.2, 0.2, 0.2), in_tool_mass=False))
    # end stops (tertiary datum of the 3-2-1 coupon location) --------------
    es = FX["end_stop"]
    pins = [cyl(es["d"] / 2, (es["x"], s * es["y"], -t - 6), (es["x"], s * es["y"], es["top_z"])) for s in (1, -1)]
    add(Part("FX-09", "End stop pins 6x12 ISO 8734", compound(pins), "steel", "purchased", "FX", qty=2, color=(0.3, 0.3, 0.3), in_tool_mass=False))
    # centring blade (setup only) -------------------------------------------
    bl = FX["blade"]
    blade = fuse(box(-bl["x"], bl["x"], -bl["t"], 0.0, -t - BB["groove_d"], bl["top_z"]),
                 box(-bl["handle_half_len"], bl["handle_half_len"], -bl["t"], 0.0, bl["top_z"], bl["handle_top_z"]))
    add(Part("FX-08", "Centring blade 1.5 mm (setup only)", blade, "1.2842 gauge plate", "laser-cut + ground", "FX", color=(0.2, 0.4, 0.8), in_tool_mass=False,
             note="sits in the -Y half of the groove; its +Y face is the joint line y_W = 0; remove before welding"))
    # datum frame ------------------------------------------------------------
    zb, zl, zt = DT["frame_bottom_z"], DT["pad_top_z"] - DT["step"], DT["pad_top_z"]
    ay0, ay1 = DT["arm_y"]
    frame = fuse(
        box(DT["minus_arm_x"][0], DT["plus_arm_x"][1], DT["spine_y"][0], DT["spine_y"][1], zb, zl),
        box(DT["plus_arm_x"][0], DT["plus_arm_x"][1], DT["spine_y"][1] - 0.01, ay1, zb, zl),
        box(DT["minus_arm_x"][0], DT["minus_arm_x"][1], DT["spine_y"][1] - 0.01, ay1, zb, zl),
        box(DT["plus_pad_x"][0], DT["plus_pad_x"][1], DT["pad_y_min"], DT["side_face_y"], zl - 0.01, zt),
        box(DT["minus_pad_x"][0], DT["minus_pad_x"][1], DT["pad_y_min"], DT["side_face_y"], zl - 0.01, zt),
    )
    # pivot pin hole, dowel holes, M6 counterbored screw holes
    frame = cut(frame, cyl(PV["pin_d"] / 2, (*PV["xy"], PV["pin_bottom_z"]), (*PV["xy"], zl + 0.1)))
    for (x, y) in [(-125.0, -70.0), (107.0, -70.0)]:
        frame = cut(frame, cyl(3.0, (x, y, zb - 0.1), (x, y, zb + 6)))
    for (x, y) in [(-80.0, -70.0), (40.0, -70.0), (107.0, 22.0), (-125.0, 22.0)]:
        frame = cut(frame, cyl(3.3, (x, y, zb - 0.1), (x, y, zl + 0.1)), cyl(5.5, (x, y, zl - 6.5), (x, y, zl + 0.1)))
    add(Part("FX-06", "Datum frame (both reference pads, one piece)", frame, "C45 steel", "machined (pads ground in one setup)", "FX", color=(0.45, 0.47, 0.5), in_tool_mass=False,
             note="top faces z_W=0 and the two side faces y_W=+10 (normal +Y_W) machined in ONE setup: common-zone flatness 0.02"))
    dsc = [screw("M6", 16.0, (x, y, zl - 6.5), (0, 0, -1)) for (x, y) in [(-80.0, -70.0), (40.0, -70.0), (107.0, 22.0), (-125.0, 22.0)]]
    add(Part("FX-F2", "Datum frame screws M6x16 DIN 912", compound(dsc), "steel", "purchased", "FX", qty=4, color=(0.2, 0.2, 0.2), in_tool_mass=False))
    ddw = [cyl(3.0, (x, y, zb - 6), (x, y, zb + 6)) for (x, y) in [(-125.0, -70.0), (107.0, -70.0)]]
    add(Part("FX-F3", "Datum dowels 6x12 (round + diamond)", compound(ddw), "steel", "purchased", "FX", qty=2, color=(0.3, 0.3, 0.3), in_tool_mass=False))
    # pivot pin: hardened, 90 deg cone with its apex at z_W = 0 -----------
    # The top is chamfered 45 deg down to a small land: when the torch is
    # tilted 20 deg about the apex, the cup's bottom edge sweeps close to the
    # pin top; a small, low top keeps ~2 mm between them.
    r_m = PV["cone_mouth_d"] / 2  # dimple mouth radius = dimple depth (90 deg)
    r_l = PV["top_land_d"] / 2
    r_p = PV["pin_d"] / 2
    xy = PV["xy"]
    z_ch = r_m - (r_p - r_l)  # where the 45 deg chamfer meets the cylinder
    pin = fuse(cyl(r_p, (*xy, PV["pin_bottom_z"]), (*xy, z_ch)), cone(r_p, r_l, (*xy, z_ch), (*xy, r_m)))
    pin = cut(pin, cone(0.0, r_m + 0.01, (*xy, 0.0), (*xy, r_m + 0.01)))
    add(Part("FX-07", "TCP pivot pin with 90deg cone", pin, "1.2210 silver steel, hardened", "machined + hardened 58-62 HRC", "FX", color=(0.55, 0.3, 0.3), in_tool_mass=False,
             note="cone apex (the TCP pivot point) at z_W = 0; tilt the torch up to +-20 deg about it"))
    # fixture base plate -----------------------------------------------------
    base = rplate(FB["x"][0], FB["x"][1], FB["y"][0], FB["y"][1], Z_BASE0, Z_BASE1, 5.0)
    for (x, y, d, kind) in fixture_holes_base():
        base = cut(base, cyl(d / 2, (x, y, Z_BASE0 - 0.1), (x, y, Z_BASE1 + 0.1)))
    add(Part("FX-01", "Fixture base plate", base, "6061-T6", "machined", "FX", color=(0.7, 0.72, 0.75), in_tool_mass=False))
    # riser legs ---------------------------------------------------------------
    legs = []
    for (lx0, lx1) in (LG["x1"], LG["x2"]):
        xc = (lx0 + lx1) / 2
        lg = box(lx0, lx1, FB["y"][0], FB["y"][1], Z_LEG0, Z_BASE0)
        for y in LG["bolt_y"]:
            lg = cut(lg, cyl(4.5, (xc, y, Z_LEG0 - 0.1), (xc, y, Z_BASE0 + 0.1)), cyl(7.0, (xc, y, Z_BASE0 - 9.0), (xc, y, Z_BASE0 + 0.1)))
        for y in (-60.0, -20.0, 25.0):
            lg = cut(lg, cyl(2.5, (xc, y, Z_BASE0 - 15.0), (xc, y, Z_BASE0 + 0.1)))
        lg = cut(lg, cyl(LG["dowel_d"] / 2, (xc, LG["dowel_y"], Z_LEG0 - 0.1), (xc, LG["dowel_y"], Z_LEG0 + 8.0)))
        legs.append(lg)
    add(Part("FX-02", "Riser legs", compound(legs), "6061-T6", "machined", "FX", qty=2, color=(0.6, 0.62, 0.66), in_tool_mass=False,
             note=f"height {Z_BASE0 - Z_LEG0:.1f} mm puts the coupon top at z_B = {SEAM_B[2]:.0f} mm"))
    xl1, xl2 = sum(LG["x1"]) / 2, sum(LG["x2"]) / 2
    dw = [cyl(LG["dowel_d"] / 2, (xl1, LG["dowel_y"], Z_LEG0 - 8.0), (xl1, LG["dowel_y"], Z_LEG0 + 8.0))]
    # diamond pin: two lands only in +-Y_W, relieved along X_W (the line
    # between the pins) so it fixes rotation without over-constraining
    dpin = cyl(LG["dowel_d"] / 2, (xl2, LG["dowel_y"], Z_LEG0 - 8.0), (xl2, LG["dowel_y"], Z_LEG0 + 8.0))
    dpin = dpin.intersect(box(xl2 - 1.5, xl2 + 1.5, LG["dowel_y"] - 5, LG["dowel_y"] + 5, Z_LEG0 - 9, Z_LEG0 + 9))
    add(Part("FX-F4", "Fixture locating pins 8 mm (round + diamond)", compound(dw + [dpin]), "steel", "purchased", "FX", qty=2, color=(0.3, 0.3, 0.3), in_tool_mass=False,
             note="round pin under leg 1, diamond pin under leg 2 (lands facing +-Y_W)"))
    lb = []
    for xc in (xl1, xl2):
        for y in LG["bolt_y"]:
            lb.append(screw("M8", 100.0, (xc, y, Z_BASE0 - 9.0), (0, 0, -1)))
    add(Part("FX-F5", "Leg bolts M8x100 DIN 912", compound(lb), "steel", "purchased", "FX", qty=4, color=(0.2, 0.2, 0.2), in_tool_mass=False))
    gs = FX["ground_stud"]
    gx, gy = gs["xy"]
    stud = fuse(cyl(gs["d"] / 2, (gx, gy, Z_BASE0 + 1), (gx, gy, gs["top_z"])),
                cyl(6.5, (gx, gy, Z_BASE1), (gx, gy, Z_BASE1 + 6.5)), cyl(6.5, (gx, gy, Z_BASE1 + 12), (gx, gy, Z_BASE1 + 18.5)))
    add(Part("FX-10", "Ground stud M8 brass + 2 nuts", stud, "brass", "purchased", "FX", color=(0.8, 0.65, 0.2), in_tool_mass=False,
             note="work lead connects HERE (not to the cell base plate)"))


# -------------------------------------------------------------------------
# fixture checks: tungsten touches, cup clear
# -------------------------------------------------------------------------
def torch_tip_solids(tip, axis_up, length=40.0):
    """Tungsten + cup (solid envelope) for a torch whose electrode point is at
    `tip` and whose axis points from the tip towards the cup (`axis_up`)."""
    u = np.asarray(axis_up, float)
    u = u / np.linalg.norm(u)
    tip = np.asarray(tip, float)
    re = TOR["electrode_d"] / 2
    lc = re / math.tan(math.radians(TOR["electrode_included_angle_deg"] / 2))
    w = fuse(cone(0.0, re, tip, tip + lc * u), cyl(re, tip + lc * u, tip + (TOR["stickout"] + 3) * u))
    cup = cyl(TOR["cup_od"] / 2, tip + TOR["stickout"] * u, tip + (TOR["stickout"] + length) * u)
    return w, cup


def fixture_obstacles():
    return compound([PARTS[i].shape for i in ("FX-06", "FX-05", "FX-07", "FX-09", "FX-F1", "FX-F2", "FX-04", "FX-03", "FX-10")])


def fixture_checks() -> dict:
    obs = fixture_obstacles()
    datum = PARTS["FX-06"].shape
    up = np.array([0, 0, 1.0])
    reff = datum_r_eff()
    res = {"electrode_flank_offset_mm": round(reff, 4), "touches": [], "pivot_tilts": [], "seam_ends": []}
    normals = {"side": np.array([0, 1.0, 0]), "end": np.array([1.0, 0, 0]), "top": np.array([0, 0, 1.0])}
    for kind, key in (("top", "touch_points_top"), ("side", "touch_points_side"), ("end", "touch_points_end")):
        for p in DT[key]:
            p = np.array(p, float)
            tip = p if kind == "top" else p + reff * normals[kind]
            w, cup = torch_tip_solids(tip, up)
            res["touches"].append({
                "kind": kind, "point_W_mm": p.tolist(), "tip_W_mm": np.round(tip, 4).tolist(),
                "tungsten_to_datum_mm": round(float(w.distance(datum)), 4),
                "cup_clearance_mm": round(float(cup.distance(obs)), 3),
            })
    apex = np.array([*PV["xy"], 0.0])
    tilt = math.radians(PV["tilt_check_deg"])
    obs_piv = compound([PARTS[i].shape for i in ("FX-06", "FX-07", "FX-05", "FX-09")])
    for az in range(0, 360, 45):
        a = math.radians(az)
        u = np.array([math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)])
        w, cup = torch_tip_solids(apex, u)
        w_lift, _ = torch_tip_solids(apex + 0.05 * u, u)  # lifted 0.05 mm: must be free -> touches only at the apex
        res["pivot_tilts"].append({"azimuth_deg": az, "cup_clearance_mm": round(float(cup.distance(obs_piv)), 3),
                                   "tungsten_lifted_clearance_mm": round(float(w_lift.distance(PARTS["FX-07"].shape)), 4)})
    # weld start/stop: tip arc_length above the seam ends, torch pushed 10 deg
    wd = FX["weld"]
    h = CP["length"] / 2 - CP["arc_inset"]
    for x0, sgn in ((-h, 1), (h, 1)):
        push = math.radians(wd["push_angle_deg"])
        u = np.array([-math.sin(push) * sgn, 0, math.cos(push)])  # leans toward travel (+X)
        tip = np.array([x0, 0, wd["arc_length"]])
        w, cup = torch_tip_solids(tip, u, length=60)
        res["seam_ends"].append({"x_W_mm": x0, "cup_clearance_mm": round(float(cup.distance(obs)), 3)})
    return res


# =========================================================================
# 3. CELL (frame B)
# =========================================================================
CE = P["cell"]
BP = CE["base_plate"]
BM = CE["boom"]
ROB = REF["robot_base_mounting"]


def W2B(p):
    return (T_BW @ np.r_[np.asarray(p, float), 1.0])[:3]


def cell_holes():
    h = []
    for (x, y) in ROB["robot_m5_holes_rel_J1_mm"]:
        h.append((x, y, ROB["tap_drill_mm"], "TAP_M5(robot)"))
    h.append((0.0, 0.0, 10.0, "REF_10(J1 axis, as PAROL6 small_base)"))
    xl1, xl2 = sum(LG["x1"]) / 2, sum(LG["x2"]) / 2
    for (xw, kind) in ((xl1, "REAM_8H7(fixture pin, round)"), (xl2, "REAM_8H7(fixture pin, diamond)")):
        b = W2B((xw, LG["dowel_y"], 0))
        h.append((b[0], b[1], 8.0, kind))
    for xw in (xl1, xl2):
        for y in LG["bolt_y"]:
            b = W2B((xw, y, 0))
            h.append((b[0], b[1], 6.8, "TAP_M8(fixture leg bolt)"))
    px, py = BM["post_xy"]
    for dx in (-35, 35):
        for dy in (-35, 35):
            h.append((px + dx, py + dy, 5.0, "TAP_M6(boom foot)"))
    h.append((CE["pe_stud_xy"][0], CE["pe_stud_xy"][1], 6.8, "TAP_M8(PE bonding stud)"))
    for x in (BP["x"][0] + 20, BP["x"][1] - 20):
        for y in (BP["y"][0] + 20, BP["y"][1] - 20):
            h.append((x, y, 9.0, "CB_M8(bench mounting)"))
    return h


def extrusion(p0, p1, s=30.0) -> cq.Shape:
    """30x30 slot-8 aluminium profile (simplified: square with 4 slots and a
    Ø6.8 core hole that is tapped M8 at the ends)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    L = float(np.linalg.norm(d))
    wp = cq.Workplane("XY").rect(s, s).extrude(L)
    wp = wp.cut(cq.Workplane("XY").circle(3.4).extrude(L))
    for ang in (0, 90, 180, 270):
        sl = cq.Workplane("XY").center(s / 2 - 3, 0).rect(6.2, 8.0).extrude(L).rotate((0, 0, 0), (0, 0, 1), ang)
        wp = wp.cut(sl)
    sh = wp.val()
    u = d / L
    z = np.array([0, 0, 1.0])
    if np.allclose(u, z):
        R = np.eye(3)
    elif np.allclose(u, -z):
        R = axis_angle([1, 0, 0], math.pi)
    else:
        ax = np.cross(z, u)
        R = axis_angle(ax, math.acos(np.clip(np.dot(z, u), -1, 1)))
    return transform(sh, make_T(R, p0))


def build_cell():
    plate = rplate(BP["x"][0], BP["x"][1], BP["y"][0], BP["y"][1], -BP["t"], 0.0, 10.0)
    for (x, y, d, kind) in cell_holes():
        plate = cut(plate, cyl(d / 2, (x, y, -BP["t"] - 0.1), (x, y, 0.1)))
    add(Part("CL-01", "Cell base plate", plate, BP["material"], "machined (cast tooling plate)", "CL", color=(0.72, 0.74, 0.78), in_tool_mass=False,
             note="robot, fixture and boom on ONE rigid plate: what keeps the calibration valid"))
    px, py = BM["post_xy"]
    s, ft = BM["profile"], BM["foot_t"]
    foot = box(px - BM["foot"] / 2, px + BM["foot"] / 2, py - BM["foot"] / 2, py + BM["foot"] / 2, 0, ft)
    for dx in (-35, 35):
        for dy in (-35, 35):
            foot = cut(foot, cyl(3.3, (px + dx, py + dy, -0.1), (px + dx, py + dy, ft + 0.1)), cyl(5.5, (px + dx, py + dy, ft - 6.5), (px + dx, py + dy, ft + 0.1)))
    foot = cut(foot, cyl(4.5, (px, py, -0.1), (px, py, ft + 0.1)), cyl(7.0, (px, py, -0.1), (px, py, 8.0)))
    add(Part("CL-04", "Boom post foot", foot, "6061-T6", "machined", "CL", color=(0.6, 0.62, 0.66), in_tool_mass=False))
    post = extrusion((px, py, ft), (px, py, BM["post_top_z"]))
    add(Part("CL-02", "Boom post 30x30 profile", post, "6061-T6", "purchased (cut to length)", "CL", color=(0.78, 0.8, 0.84), in_tool_mass=False,
             note=f"length {BM['post_top_z'] - ft:.0f} mm"))
    zt = BM["post_top_z"]
    arm = extrusion((px + s / 2, py, zt + s / 2), (BM["arm_end_x"], py, zt + s / 2))
    add(Part("CL-03", "Boom arm 30x30 profile", arm, "6061-T6", "purchased (cut to length)", "CL", color=(0.78, 0.8, 0.84), in_tool_mass=False,
             note=f"length {px + s / 2 - BM['arm_end_x']:.0f} mm"))
    # corner bracket (purchased cast 30-series bracket, simplified to a gusset)
    gus = box(px - s / 2 - 28, px - s / 2, py - 14, py + 14, zt - 28, zt).cut(cyl(28, (px - s / 2 - 28, py - 15, zt - 28), (px - s / 2 - 28, py + 15, zt - 28)))
    add(Part("CL-05", "Corner bracket 30 series (purchased)", gus, "6061-T6", "purchased", "CL", color=(0.5, 0.5, 0.55), in_tool_mass=False))
    hx = SEAM_B[0] + BM["hook_x_from_seam"]
    eye_c = np.array([hx, py, zt - 22.0])
    eye = fuse(cyl(4.0, (hx, py, zt), (hx, py, zt - 10.0)), cq.Solid.makeTorus(10.0, 3.0, pnt=V(*eye_c), dir=V(0, 1, 0)))
    add(Part("CL-06", "Eye bolt M8 DIN 580 (balancer hook point)", eye, "steel", "purchased", "CL", color=(0.25, 0.25, 0.25), in_tool_mass=False,
             note="hang a 0.5-1.5 kg spring balancer here; it carries the torch cable so only ~3 N reaches the torch"))
    hook = eye_c - np.array([0, 0, 10.0 - 3.0])  # bottom of the eye's inner circle: the balancer hook rests here
    ex, ey = CE["pe_stud_xy"]
    pe = fuse(cyl(4.0, (ex, ey, -10.0), (ex, ey, 30.0)), cyl(6.5, (ex, ey, 0), (ex, ey, 6.5)))
    add(Part("CL-07", "PE bonding stud M8 brass", pe, "brass", "purchased", "CL", color=(0.2, 0.7, 0.2), in_tool_mass=False,
             note="green/yellow >= 6 mm2 to protective earth; see electrical/"))
    rb = CE["robot_base_proxy"]
    add(Part("CL-08", "PAROL6 base envelope (reference only)", box(rb["x"][0], rb["x"][1], rb["y"][0], rb["y"][1], 0, rb["h"]), "6061-T6", "reference", "CL",
             color=(0.85, 0.85, 0.9), in_tool_mass=False, mass_kg_override=0.0, note="PAROL6 base_link envelope, not a part to make"))
    return hook


# =========================================================================
# exports
# =========================================================================
def export_step(shape, path):
    cq.exporters.export(shape, str(path), exportType="STEP")


def export_stl(shape, path, tol=0.05):
    cq.exporters.export(shape, str(path), exportType="STL", tolerance=tol, angularTolerance=0.15)


def export_svgs(shape, stem, views):
    paths = []
    for name, d in views.items():
        p = OUT / "svg" / f"{stem}_{name}.svg"
        cq.exporters.export(shape, str(p), exportType="SVG", opt={
            "width": 900, "height": 650, "marginLeft": 30, "marginTop": 30, "showAxes": False,
            "projectionDir": d, "strokeWidth": 0.25, "strokeColor": (20, 20, 20), "hiddenColor": (160, 160, 160), "showHidden": False})
        paths.append(p)
    return paths


def save_assembly(ids, path, name, T=None):
    assy = cq.Assembly(name=name)
    for i in ids:
        p = PARTS[i]
        sh = p.shape if T is None else transform(p.shape, T)
        assy.add(sh, name=p.slug, color=cq.Color(*p.color, 1.0))
    assy.export(str(path))
    return assy


def dxf_new():
    import ezdxf

    doc = ezdxf.new("R2010", setup=True)
    return doc, doc.modelspace()


def dxf_rrect(msp, x0, x1, y0, y1, r, layer="OUTLINE"):
    b = math.tan(math.radians(90) / 4)
    pts = [(x0 + r, y0, 0), (x1 - r, y0, b), (x1, y0 + r, 0), (x1, y1 - r, b), (x1 - r, y1, 0), (x0 + r, y1, b), (x0, y1 - r, 0), (x0, y0 + r, b)]
    if r <= 0:
        pts = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)]
    msp.add_lwpolyline(pts, format="xyb", close=True, dxfattribs={"layer": layer})


def dxf_slot(msp, xc, yc, lcc, w, layer):
    x0, x1 = xc - lcc / 2, xc + lcc / 2
    msp.add_lwpolyline([(x0, yc - w / 2, 0), (x1, yc - w / 2, 1), (x1, yc + w / 2, 0), (x0, yc + w / 2, 1)], format="xyb", close=True, dxfattribs={"layer": layer})


def dxf_layers(doc, names):
    cols = [1, 2, 3, 4, 5, 6, 30, 140, 200, 7]
    for i, n in enumerate(sorted(set(names))):
        if n not in doc.layers:
            doc.layers.add(n, color=cols[i % len(cols)])


def write_dxfs() -> list[Path]:
    out = []
    # insulator (seen from the BRACKET side, X_F right, Y_F up)
    doc, msp = dxf_new()
    dxf_layers(doc, ["OUTLINE", "TAP_M3_BLIND_FROM_HOLDER_SIDE", "TAP_M4_BLIND_FROM_BRACKET_SIDE", "NOTES"])
    dxf_rrect(msp, INS["x"][0], INS["x"][1], INS["y"][0], INS["y"][1], INS["corner_r"])
    for (x, y) in a_screw_xy():
        msp.add_circle((x, y), SA["tap_drill"] / 2, dxfattribs={"layer": "TAP_M3_BLIND_FROM_HOLDER_SIDE"})
    for (x, y) in b_screw_xy():
        msp.add_circle((x, y), SB["tap_drill"] / 2, dxfattribs={"layer": "TAP_M4_BLIND_FROM_BRACKET_SIDE"})
    msp.add_text(f"TH-03 INSULATOR G10/FR4 t={INS['t']}  NO THROUGH HOLES. M3 x {SA['tap_depth']} deep from holder side (Ø2.5 x {SA['tap_depth'] + 0.5}), "
                 f"M4 x {SB['tap_depth']} deep from bracket side (Ø3.3 x {SB['tap_depth'] + 0.5}). Frame F, view from +Z_F. CERN-OHL-S-2.0",
                 height=1.5, dxfattribs={"layer": "NOTES"}).set_placement((INS["x"][0], INS["y"][0] - 5))
    p = OUT / "dxf" / "TH-03_insulator.dxf"
    doc.saveas(p)
    out.append(p)
    # shield flat pattern (flange end at u = 0, u along the flat length)
    s = shield_geometry()
    fl = SH["flange_top_z"] - s["zb"]
    ba = (math.pi / 2) * (SH["bend_r_inner"] + SH["k_factor"] * SH["t"])
    pl = s["xb"] - SH["end_x"]
    L = fl + ba + pl
    hw = SH["half_w"]
    doc, msp = dxf_new()
    dxf_layers(doc, ["OUTLINE", "HOLES", "BEND", "NOTES"])
    dxf_rrect(msp, 0, L, -hw, hw, 0)
    zs = Z_BR0 + BR["shield_screw_z_above_base"]
    for y in (BR["shield_screw_y"], -BR["shield_screw_y"]):
        msp.add_circle((SH["flange_top_z"] - zs, y), SH["hole_d"] / 2, dxfattribs={"layer": "HOLES"})
    for u in (fl, fl + ba / 2, fl + ba):
        msp.add_line((u, -hw), (u, hw), dxfattribs={"layer": "BEND", "linetype": "DASHED" if u != fl + ba / 2 else "CONTINUOUS"})
    msp.add_text(f"TH-05 SHIELD Al 1050-H14 t={SH['t']}  flat {L:.2f} x {2 * hw:.1f}. BEND 90 deg UP at u={fl + ba / 2:.2f} (centre line), "
                 f"inner R{SH['bend_r_inner']}, K={SH['k_factor']}, bend allowance {ba:.2f}. Flange = short leg with the 2 holes.",
                 height=1.5, dxfattribs={"layer": "NOTES"}).set_placement((0, -hw - 5))
    p = OUT / "dxf" / "TH-05_shield_flat_pattern.dxf"
    doc.saveas(p)
    out.append(p)
    # cell base plate (frame B, view from +Z)
    doc, msp = dxf_new()
    hs = cell_holes()
    dxf_layers(doc, ["OUTLINE", "NOTES"] + [k for *_, k in hs])
    dxf_rrect(msp, BP["x"][0], BP["x"][1], BP["y"][0], BP["y"][1], 10.0)
    for (x, y, d, kind) in hs:
        msp.add_circle((x, y), d / 2, dxfattribs={"layer": kind})
    msp.add_text(f"CL-01 CELL BASE PLATE {BP['material']} t={BP['t']}  origin = J1 axis (robot base frame B). Layers name each hole. CERN-OHL-S-2.0",
                 height=4, dxfattribs={"layer": "NOTES"}).set_placement((BP["x"][0], BP["y"][0] - 12))
    p = OUT / "dxf" / "CL-01_cell_base_plate.dxf"
    doc.saveas(p)
    out.append(p)
    # fixture base plate (frame W)
    doc, msp = dxf_new()
    hs = fixture_holes_base()
    dxf_layers(doc, ["OUTLINE", "NOTES"] + [k for *_, k in hs])
    dxf_rrect(msp, FB["x"][0], FB["x"][1], FB["y"][0], FB["y"][1], 5.0)
    for (x, y, d, kind) in hs:
        msp.add_circle((x, y), d / 2, dxfattribs={"layer": kind})
    msp.add_text(f"FX-01 FIXTURE BASE 6061-T6 t={FB['t']}  origin = seam centre (work frame W, z_W=0 is the coupon top). CERN-OHL-S-2.0",
                 height=3, dxfattribs={"layer": "NOTES"}).set_placement((FB["x"][0], FB["y"][0] - 10))
    p = OUT / "dxf" / "FX-01_fixture_base.dxf"
    doc.saveas(p)
    out.append(p)
    return out


# =========================================================================
# weld-start pose of the tool in the cell (for the cell assembly picture)
# =========================================================================
R_FLANGE_TOOL = np.array([[0.0, 0.0, -1.0], [0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])  # = openweld/tool.py


def torch_rotation(travel, normal, push_deg, work_deg, spin_deg):
    """Same convention as openweld/process/path.py::torch_rotation."""
    t = travel / np.linalg.norm(travel)
    n = normal / np.linalg.norm(normal)
    R0 = np.column_stack([t, np.cross(-n, t), -n])
    R = R0 @ axis_angle([0, 1, 0], math.radians(push_deg))
    R = axis_angle(t, math.radians(work_deg)) @ R
    return R @ axis_angle([0, 0, 1], math.radians(spin_deg))


def weld_start_flange_pose(end: bool = False) -> np.ndarray:
    """T_B_F with the TCP at the arc-start (or arc-end) point of the seam."""
    spin = LAYOUT.get("torch_spin_deg") or 0.0
    h = CP["length"] / 2 - CP["arc_inset"]
    R = torch_rotation(np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), FX["weld"]["push_angle_deg"], 0.0, spin)
    z = R[:, 2]
    p = np.array([h if end else -h, 0, 0]) - z * (FX["weld"]["arc_length"] / float(np.dot(-z, [0, 0, 1])))
    T_W_tcp = make_T(R, p)
    T_F_tcp = make_T(R_FLANGE_TOOL, [X_TIP, 0.0, AXIS])
    return T_BW @ T_W_tcp @ np.linalg.inv(T_F_tcp)


# =========================================================================
# main
# =========================================================================
def main() -> int:
    t0 = time.time()
    if OUT.exists():
        shutil.rmtree(OUT)
    for d in ("step", "stl", "dxf", "svg"):
        (OUT / d).mkdir(parents=True, exist_ok=True)

    build_torch_holder()
    build_fixture()
    hook = build_cell()
    print(f"[{time.time() - t0:5.1f}s] built {len(PARTS)} parts")

    # ---------------- analysis
    mp = tool_mass_properties()
    tip = tip_from_geometry()
    com_torch = (PARTS["TH-06"].com * PARTS["TH-06"].mass_kg + PARTS["TH-06b"].com * PARTS["TH-06b"].mass_kg + PARTS["TH-06c"].com * PARTS["TH-06c"].mass_kg) / (
        PARTS["TH-06"].mass_kg + PARTS["TH-06b"].mass_kg + PARTS["TH-06c"].mass_kg)
    defl = deflection_check(com_torch)
    reg = insulation_regions()
    crp, crp_where = creepage(reg)
    clr = clearance_robot_torch()
    shade = shield_shading()
    fxc = fixture_checks()
    T_BF = weld_start_flange_pose()
    # whole tool (in its weld pose) against the whole fixture, both seam ends
    fx_all = compound([PARTS[i].shape for i in PARTS if i.startswith("FX") and i != "FX-08"])
    tool_poses = {}
    for end in (False, True):
        T_WF = np.linalg.inv(T_BW) @ weld_start_flange_pose(end)
        tool_nw = compound([transform(PARTS[i].shape, T_WF) for i in TOOL_IDS if i != "TH-06c"] + [transform(PARTS["TH-00"].shape, T_WF)])
        tung = transform(PARTS["TH-06c"].shape, T_WF)
        flange_o = T_WF[:3, 3]
        tool_poses["end" if end else "start"] = {
            "tool_without_electrode_to_fixture_mm": round(float(tool_nw.distance(fx_all)), 2),
            "electrode_to_fixture_mm": round(float(tung.distance(fx_all)), 2),
            "flange_origin_W_mm": np.round(flange_o, 1).tolist(),
        }
    fxc["tool_at_weld_poses"] = tool_poses
    print(f"[{time.time() - t0:5.1f}s] analysis done: tool {mp['mass_kg'] * 1000:.1f} g, creepage {crp:.1f} mm, deflection {defl['deflection_mm']:.2e} mm")

    # ---------------- per-part exports
    exports = []
    for p in PARTS.values():
        f = OUT / "step" / f"{p.slug}.step"
        export_step(p.shape, f)
        exports.append(f)
        if p.stl:
            f = OUT / "stl" / f"{p.slug}.stl"
            export_stl(p.shape, f)
            exports.append(f)
    # the official holder: the file to print (unchanged) + the same mesh in F
    shutil.copy(VENDOR / "Pneumatic_gripper_holder.STL", OUT / "stl" / "TH-01_official_holder_print.stl")
    import trimesh

    hm = trimesh.load(str(VENDOR / "Pneumatic_gripper_holder.STL"))
    hm.apply_transform(np.array(HOL["transform_src_to_F"]["matrix_4x4"], float))
    # tool visual mesh in F: real holder mesh + every other tool part
    meshes = [hm]
    for i in TOOL_IDS[1:]:
        tmp = OUT / "stl" / "_tmp.stl"
        export_stl(PARTS[i].shape, tmp, tol=0.1)
        meshes.append(trimesh.load(str(tmp)))
    tmp.unlink()
    tool_mesh = trimesh.util.concatenate(meshes)
    tool_mesh.export(str(OUT / "stl" / "torch_holder_assembly_visual_F.stl"))
    exports += [OUT / "stl" / "TH-01_official_holder_print.stl", OUT / "stl" / "torch_holder_assembly_visual_F.stl"]
    export_stl(compound([PARTS[i].shape for i in ("TH-06", "TH-06b", "TH-06c")]), OUT / "stl" / "TH-06_torch_visual_F.stl")
    exports.append(OUT / "stl" / "TH-06_torch_visual_F.stl")
    print(f"[{time.time() - t0:5.1f}s] part STEP/STL written")

    # ---------------- assemblies
    th_ids = ["TH-00"] + TOOL_IDS
    fx_ids = [i for i in PARTS if i.startswith("FX")]
    cl_ids = [i for i in PARTS if i.startswith("CL")]
    save_assembly(th_ids, OUT / "step" / "ASSY_torch_holder_F.step", "torch_holder")
    save_assembly(fx_ids, OUT / "step" / "ASSY_fixture_W.step", "fixture")
    cell = cq.Assembly(name="cell")
    for i in cl_ids:
        cell.add(PARTS[i].shape, name=PARTS[i].slug, color=cq.Color(*PARTS[i].color, 1.0))
    for i in fx_ids:
        cell.add(transform(PARTS[i].shape, T_BW), name=PARTS[i].slug, color=cq.Color(*PARTS[i].color, 1.0))
    for i in th_ids:
        cell.add(transform(PARTS[i].shape, T_BF), name=PARTS[i].slug + "_at_weld_start", color=cq.Color(*PARTS[i].color, 1.0))
    cell.export(str(OUT / "step" / "ASSY_cell_B.step"))
    exports += [OUT / "step" / n for n in ("ASSY_torch_holder_F.step", "ASSY_fixture_W.step", "ASSY_cell_B.step")]
    print(f"[{time.time() - t0:5.1f}s] assemblies written")

    # ---------------- drawings
    exports += write_dxfs()
    th_c = compound([PARTS[i].shape for i in th_ids])
    exports += export_svgs(th_c, "torch_holder", {"front": (0, -1, 0), "top": (1, 0, 0), "side": (0, 0, 1)})
    fx_c = compound([PARTS[i].shape for i in fx_ids])
    exports += export_svgs(fx_c, "fixture", {"front": (0, -1, 0), "top": (0, 0, 1), "side": (1, 0, 0)})
    cell_c = compound([PARTS[i].shape for i in cl_ids] + [transform(PARTS[i].shape, T_BW) for i in fx_ids] + [transform(PARTS[i].shape, T_BF) for i in th_ids])
    exports += export_svgs(cell_c, "cell", {"front": (0, -1, 0), "top": (0, 0, 1), "side": (1, 0, 0)})
    print(f"[{time.time() - t0:5.1f}s] drawings written")

    # ---------------- params.json
    reff = datum_r_eff()
    sfp = DT["side_face_y"]
    datum = {
        "units": "mm",
        "frame": "W",
        "material": DT["material"],
        "faces": {
            "top": {"point": [90.0, -8.0, 0.0], "normal": [0.0, 0.0, 1.0], "where": "both pads, top faces z_W = 0 (flush with the coupon top)"},
            "side": {"point": [90.0, sfp, -DT["touch_depth"]], "normal": [0.0, 1.0, 0.0], "where": "3 mm step on BOTH pads, coplanar (one-piece frame, one machining setup)"},
            "end": {"point": [DT["plus_pad_x"][1], -8.0, -DT["touch_depth"]], "normal": [1.0, 0.0, 0.0], "where": "+X pad, faces AWAY from the coupons (+X_W): the clamp bars would block a -X_W-facing face"},
        },
        "touch_points": {"top": DT["touch_points_top"], "side": DT["touch_points_side"], "end": DT["touch_points_end"]},
        "touch_points_m": {k: [[round(c / 1000, 6) for c in p] for p in DT[f"touch_points_{k}"]] for k in ("top", "side", "end")},
        "approach_directions": {"top": [0, 0, -1], "side": [0, -1, 0], "end": [-1, 0, 0]},
        "torch_orientation_for_touch": "vertical (electrode along -Z_W), any spin",
        "touch_depth_below_top_mm": DT["touch_depth"],
        "electrode_flank_offset_mm": round(reff, 4),
        "electrode_flank_offset_note": "side/end touches: the electrode FLANK meets the face's top edge, so at contact the tungsten point (TCP) is this far from the face, outside it. Subtract it along the face normal before fitting planes (valid for a sharp 30 deg point; re-measure if the grind changes).",
        "coplanarity_tolerance_mm": DT["coplanarity_tol"],
        "baseline_side_mm": round(abs(DT["touch_points_side"][0][0] - DT["touch_points_side"][1][0]), 1),
        "pads": {"+X": {"x": DT["plus_pad_x"], "y": [DT["pad_y_min"], sfp]}, "-X": {"x": DT["minus_pad_x"], "y": [DT["pad_y_min"], sfp]}},
    }
    piv_W = np.array([*PV["xy"], 0.0])
    piv_B = W2B(piv_W)
    tool_parts = {i: {"name": PARTS[i].name, "mass_kg": round(PARTS[i].mass_kg, 5), "material": PARTS[i].material, "process": PARTS[i].process,
                      "qty": PARTS[i].qty, "com_F_mm": np.round(PARTS[i].com, 2).tolist()} for i in TOOL_IDS}
    params = {
        "_spdx": "CERN-OHL-S-2.0",
        "_generated_by": "cad/build_cad.py (do not edit; edit cad/params_input.json)",
        "units": "mm, kg unless the key says _m",
        "frames": {
            "F": "PAROL6 flange frame: origin on the J6 axis at the flange face (50.5 mm from the J6 centre), +Z out of the flange, +X up at standby",
            "W": "work frame: origin at the seam centre on the coupon top, X_W along the seam, Z_W up",
            "B": "PAROL6 base frame: origin on the J1 axis on the mounting surface (= cell base plate top), X forward, Z up",
            "T_B_W_mm": np.round(T_BW, 6).tolist(),
            "work_origin_in_base_m": [round(v / 1000, 6) for v in SEAM_B],
            "seam_yaw_deg": YAW,
            "source_layout": "cad/cell_layout.json",
        },
        "torch_holder": {
            "axis_offset_mm": AXIS,
            "tip_distance_mm": TIP,
            "tip_in_flange_mm": np.round(tip, 4).tolist(),
            "tool_frame": "Z_T along the electrode toward the work (= -X_F), X_T = +Z_F, Y_T = +Y_F (openweld/tool.py R_FLANGE_TOOL)",
            "mass_kg": round(mp["mass_kg"], 4),
            "mass_target_kg": P["loads"]["mass_target_kg"],
            "mass_breakdown_g": mp["by_part"],
            "mass_note": "everything carried by the J6 coupler; excludes the coupler itself (robot BOM, already in the robot model's 55.5 g flange_link) and the torch cable (balancer)",
            "com_flange_mm": np.round(mp["com_mm"], 2).tolist(),
            "cable_attach_flange_mm": [X_TOP, 0.0, AXIS],
            "deflection_mm": defl["deflection_mm"],
            "deflection": defl,
            "adjust_range_mm": [-TH["adjust_travel"], TH["adjust_travel"]],
            "adjust_note": "moving the bracket by d along its slots moves the tip by d along the electrode: tip_distance = 128 + d. Redo the pivot calibration after any change.",
            "insulation": {
                "creepage_mm": round(crp, 2),
                "creepage_min_mm": TH["creepage_min"],
                "creepage_worst_point_xy_dbottom_dtop": crp_where,
                "min_distance_robot_metal_to_torch_metal_mm": round(clr, 2),
                "insulator": {"material": INS["material"], "t_mm": INS["t"], "xy_mm": reg["insulator_xy"]},
                "regions": reg,
                "blind_holes": {"A_from_holder_side": {"thread": SA["thread"], "depth": SA["tap_depth"], "xy": SA["xy"]},
                                "B_from_bracket_side": {"thread": SB["thread"], "depth": SB["tap_depth"], "xy": [list(p) for p in b_screw_xy()]}},
                "rule": "two separate screw sets, each blind in the G10 from opposite faces; no screw, insert or metal part crosses the plate",
            },
            "shield": {"line_of_sight_blocked": shade, "panel_z_mm": shield_geometry()["zp1"],
                       "flat_pattern_dxf": "cad/out/dxf/TH-05_shield_flat_pattern.dxf"},
            "wrist_to_torch_axis_mm": round(AXIS + 50.5, 1),
            "holder_interface": {
                "reused_part": "PAROL6 STL/GRIPPER_ATTACHMENTS/Pneumatic_gripper_holder.STL (unmodified)",
                "gripper_face": "top wall inner face X_F = %.2f (normal -X_F), holes Ø%.1f at (Y,Z) = %s" % (TOPW["x_inner_F"], TOPW["holes_YZ_F"][0]["d"], [h["centre"] for h in TOPW["holes_YZ_F"]]),
                "side_face": "side wall inner face Y_F = %.2f (normal +Y_F), holes Ø%.1f at (X,Z) = %s" % (SIDEW["y_inner_F"], SIDEW["holes_XZ_F"][0]["d"], [h["centre"] for h in SIDEW["holes_XZ_F"]]),
                "j5_homing": "kept: the holder is printed unchanged; firmware j5_homing_offset stays 8900 (verify with the witness-mark pin after the first homing)",
                "registration_mean_mm": HOL.get("registration_check", {}).get("extra_rot_0deg_mean_mm"),
            },
            "parts": tool_parts,
        },
        "parts": {p.pid: {"name": p.name, "material": p.material, "process": p.process, "qty": p.qty, "mass_kg": round(p.mass_kg, 5),
                          "density_g_cm3": round(p.density, 4), "frame": p.frame, "in_tool_mass": p.in_tool_mass,
                          "step": f"cad/out/step/{p.slug}.step", "stl": f"cad/out/stl/{p.slug}.stl" if p.stl else None, "note": p.note}
                  for p in PARTS.values()},
        "fixture": {
            "coupon_top_z_W_mm": 0.0,
            "coupon_top_z_base_mm": float(SEAM_B[2]),
            "seam_start_end_W_mm": [[-(CP["length"] / 2 - CP["arc_inset"]), 0, 0], [CP["length"] / 2 - CP["arc_inset"], 0, 0]],
            "datum": datum,
            "pivot": {"point_W_mm": piv_W.tolist(), "point_base_m": [round(v / 1000, 6) for v in piv_B], "cone_included_deg": 90.0,
                      "tilt_check_deg": PV["tilt_check_deg"]},
            "locating_321_coupons": {
                "primary_3": "coupon underside on the copper bar + side supports (plane z_W = -1)",
                "secondary_2": "joint edge of the first sheet against the centring blade face y_W = 0 (line contact, take points x_W = +-30)",
                "tertiary_1": "sheet end against the end-stop pin at x_W = -53 (contact at x_W = -50)",
            },
            "fixture_to_cell_pins_base_mm": {"round": np.round(W2B((sum(LG['x1']) / 2, LG['dowel_y'], 0))[:2], 3).tolist(),
                                              "diamond": np.round(W2B((sum(LG['x2']) / 2, LG['dowel_y'], 0))[:2], 3).tolist()},
            "checks": fxc,
        },
        "pivot": {"point_W_mm": piv_W.tolist(), "point_base_m": [round(v / 1000, 6) for v in piv_B]},
        "cell": {
            "base_plate_mm": [BP["x"][1] - BP["x"][0], BP["y"][1] - BP["y"][0], BP["t"]],
            "base_plate_extent_B_mm": {"x": BP["x"], "y": BP["y"]},
            "robot_holes_B_mm": ROB["robot_m5_holes_rel_J1_mm"],
            "cable_boom_hook_base_m": [round(v / 1000, 4) for v in hook],
            "boom_post_xy_B_mm": BM["post_xy"],
            "boom_post_distance_from_J1_m": round(math.hypot(*BM["post_xy"]) / 1000, 3),
            "tool_reach_max_m": CE["tool_reach_max_m"],
            "T_B_F_weld_start_mm": np.round(T_BF, 4).tolist(),
        },
        "exports": sorted(str(p.relative_to(HERE.parent)) for p in exports),
        "build_seconds": None,
    }
    # bill of materials (CSV) - the same rows as the README parts table
    import csv

    bom = OUT / "bom.csv"
    with bom.open("w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["id", "name", "material", "process", "qty", "mass_g_total", "frame", "in_tool_mass", "note"])
        for p in PARTS.values():
            wr.writerow([p.pid, p.name, p.material, p.process, p.qty, round(p.mass_kg * 1000, 1), p.frame, p.in_tool_mass, p.note])
    params["exports"].append(str(bom.relative_to(HERE.parent)))
    params["build_seconds"] = round(time.time() - t0, 1)
    (HERE / "params.json").write_text(json.dumps(params, indent=1))
    print(json.dumps({k: params["torch_holder"][k] for k in ("axis_offset_mm", "tip_distance_mm", "tip_in_flange_mm", "mass_kg", "com_flange_mm", "deflection_mm")}, indent=1))
    print("creepage", round(crp, 2), "mm | robot-torch metal distance", round(clr, 2), "mm | pivot B", [float(v) for v in params["pivot"]["point_base_m"]],
          "m | hook B", [float(v) for v in params["cell"]["cable_boom_hook_base_m"]], "m")
    print(f"[{time.time() - t0:5.1f}s] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
