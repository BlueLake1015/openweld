"""Work-object (fixture) frame calibration by 3-2-1 touch sensing.

The fixture carries a steel datum block with three faces:

    TOP  face  (normal +Z_W)  touched at 3 points  -> plane: Z and two tilts
    SIDE face  (normal +-Y_W) touched at 2 points  -> direction of X_W, and Y
    END  face  (normal +-X_W) touched at 1 point   -> X

3 + 2 + 1 = 6 numbers = the 6 degrees of freedom of a rigid frame.  This is
the same 3-2-1 principle used to locate a part in a fixture, used here in
reverse to locate the fixture in the robot.

The datum block geometry in the work frame W comes from the CAD
(cad/params.json): each face is given by a point on it and its outward
normal, both in W.  We find T_base_work such that the measured contact
points lie on the faces.

Contact points are tungsten-tip positions; the tip radius (~0.1-0.2 mm for
a ground tungsten with a small flat) is a known offset along the face
normal and can be passed as ``probe_radius``.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..spatial import make_T


@dataclass
class DatumFace:
    name: str
    point_w: np.ndarray  # a point on the face, work frame (m)
    normal_w: np.ndarray  # outward unit normal, work frame


@dataclass
class FrameResult:
    T_base_work: np.ndarray
    residuals: dict[str, np.ndarray]  # distance of each contact to its face (m)
    rms: float

    @property
    def ok(self) -> bool:
        return self.rms <= 1e-4


def electrode_flank_offset(electrode_dir: np.ndarray, face_normal: np.ndarray, depth: float, half_angle_deg: float = 15.0, n_gen: int = 720) -> float:
    """How far the tungsten POINT still is from a vertical face when the
    electrode's conical FLANK touches the face's top edge.

    The touch is made ``depth`` below the face's top edge.  The electrode is a
    cone with its apex at the TCP, axis along ``-electrode_dir`` (back up the
    electrode), half-angle = half the grind angle.  The cone's cross-section at
    the height of the edge reaches further towards the face than the apex, so
    contact happens early.  Returns the distance (m) between the TCP and the
    face plane at contact, measured along the face normal (>= 0).

    Vertical electrode, 30 deg grind, 1.5 mm deep: 1.5 * tan(15 deg) = 0.402 mm.
    Tilted electrodes (the 10 deg push of the weld orientation) give
    face-dependent values -- which is why this is computed, not tabulated."""
    a = -np.asarray(electrode_dir, float)
    a /= np.linalg.norm(a)  # cone axis, from the tip up the electrode
    n = np.asarray(face_normal, float)
    n /= np.linalg.norm(n)
    up = np.array([0.0, 0.0, 1.0])
    if a @ up <= 1e-6:
        raise ValueError("electrode must point downwards")
    # orthonormal basis around the axis
    t1 = np.cross(a, up if abs(a @ up) < 0.99 else np.array([1.0, 0, 0]))
    t1 /= np.linalg.norm(t1)
    t2 = np.cross(a, t1)
    ta = np.tan(np.radians(half_angle_deg))
    best = 0.0
    for th in np.linspace(0, 2 * np.pi, n_gen, endpoint=False):
        g = a + ta * (np.cos(th) * t1 + np.sin(th) * t2)  # generator direction
        if g @ up <= 1e-9:
            continue
        k = depth / (g @ up)  # walk up the generator to the edge height
        if k * np.linalg.norm(g) > 0.003:  # beyond the cone (1.6 mm rod)
            continue
        best = max(best, float(-(g * k) @ n))  # reach towards the face (-n)
    return best


def _fit_plane(P: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    c = P.mean(axis=0)
    _, _, Vt = np.linalg.svd(P - c)
    return c, Vt[-1]


def calibrate_321(
    top: list[np.ndarray],
    side: list[np.ndarray],
    end: list[np.ndarray],
    faces: dict[str, DatumFace],
    probe_radius: float = 0.0,
    up_hint: np.ndarray = np.array([0.0, 0.0, 1.0]),
    x_hint: np.ndarray | None = None,
    face_offsets: dict[str, float] | None = None,
) -> FrameResult:
    """Closed-form 3-2-1 frame from touch points (robot base frame, m).

    ``faces`` must contain 'top', 'side' and 'end' DatumFaces whose normals
    in W are +Z, +-Y and +-X respectively.  ``x_hint`` (base frame) resolves
    the sign of X_W (e.g. the nominal seam direction).  ``face_offsets``:
    per-face distance (m) between the TCP and the face at contact, e.g. from
    :func:`electrode_flank_offset` for the step faces."""
    fo = {"top": 0.0, "side": 0.0, "end": 0.0, **(face_offsets or {})}
    top = np.asarray(top, float)
    side = np.asarray(side, float)
    end = np.asarray(end, float)
    if len(top) < 3 or len(side) < 2 or len(end) < 1:
        raise ValueError("need 3 top, 2 side and 1 end point")
    f_top, f_side, f_end = faces["top"], faces["side"], faces["end"]

    # 1) TOP plane -> Z_W
    c_top, z = _fit_plane(top)
    if np.dot(z, up_hint) < 0:
        z = -z
    # 2) SIDE line, projected into the top plane -> X_W
    d = side[-1] - side[0]
    d = d - np.dot(d, z) * z
    x = d / np.linalg.norm(d)
    if x_hint is not None and np.dot(x, x_hint) < 0:
        x = -x
    y = np.cross(z, x)
    R = np.column_stack([x, y, z])

    # outward normals of the faces in the base frame
    n_side_b = R @ f_side.normal_w
    n_end_b = R @ f_end.normal_w
    # contact points sit probe_radius away from the face along its normal
    top_c = top - (probe_radius + fo["top"]) * z
    side_c = side - (probe_radius + fo["side"]) * n_side_b
    end_c = end - (probe_radius + fo["end"]) * n_end_b

    # 3) translation: the plane equations n_b.(p - (R w + o)) = 0 for each
    #    face give one linear equation in the origin o per face:
    #    n_b . o = n_b . p - n_b . (R w)
    rows, rhs = [], []
    for pts, f, n_b in ((top_c, f_top, z), (side_c, f_side, n_side_b), (end_c, f_end, n_end_b)):
        for p in pts:
            rows.append(n_b)
            rhs.append(np.dot(n_b, p) - np.dot(n_b, R @ f.point_w))
    o, *_ = np.linalg.lstsq(np.array(rows), np.array(rhs), rcond=None)
    T = make_T(R, o)

    res = {}
    for key, pts, f in (("top", top_c, f_top), ("side", side_c, f_side), ("end", end_c, f_end)):
        n_b = R @ f.normal_w
        q_b = R @ f.point_w + o
        res[key] = np.array([np.dot(n_b, p - q_b) for p in pts])
    allr = np.concatenate(list(res.values()))
    return FrameResult(T, res, float(np.sqrt(np.mean(allr**2))))
