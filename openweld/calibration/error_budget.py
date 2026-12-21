"""Monte Carlo: does the calibration procedure deliver the weld accuracy?

A *true* robot is built by perturbing the nominal PAROL6 model (link-frame
errors, homing offsets).  The controller only knows the nominal model.
Each trial then runs the real procedure, in simulation:

  1. pivot TCP calibration on a dimple (the true tip is held in the dimple,
     the controller records its *nominal* flange poses);
  2. 3-2-1 touch calibration of the datum block (guarded moves commanded
     through the nominal model stop where the *true* tip meets the *true*
     face);
  3. touch sensing at both seam ends, then the weld line is commanded.

The true tip path is compared with the true seam: lateral error (across
the joint) and arc-length error.  Running the same commands with the
nominal TCP and nominal fixture pose shows what calibration buys.

Assumptions are explicit parameters of :class:`ErrorModel`; see
docs/learn/06-calibration.md for the discussion.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from ..process.path import Seam, torch_rotation
from ..robot_model import SerialChain
from ..spatial import axis_angle_to_matrix, inv_T, make_T
from .frames import DatumFace, calibrate_321
from .tcp import pivot_calibration


@dataclass
class ErrorModel:
    link_pos_sigma_m: float = 0.3e-3  # per axis, per joint frame (printed parts, assembly)
    link_rot_sigma_rad: float = np.radians(0.15)
    homing_sigma_rad: np.ndarray = field(default_factory=lambda: np.radians([0.05, 0.05, 0.05, 0.1, 0.1, 0.1]))
    repeat_sigma_rad: np.ndarray = field(default_factory=lambda: np.radians([0.006, 0.004, 0.004, 0.01, 0.01, 0.01]))
    tcp_sigma_m: float = 1.0e-3  # how far the real tip is from the CAD tip
    fixture_pos_sigma_m: float = 1.0e-3
    fixture_rot_sigma_rad: float = np.radians(0.3)
    jog_sigma_m: float = 0.02e-3  # tip seating in the pivot dimple
    touch_sigma_m: float = 0.01e-3  # touch-sense repeatability after latency compensation


def perturb_chain(nominal: SerialChain, rng: np.random.Generator, em: ErrorModel) -> SerialChain:
    import copy

    true = copy.deepcopy(nominal)
    k = 0
    for jt in true.joints:
        dR = axis_angle_to_matrix(rng.normal(size=3), em.link_rot_sigma_rad * abs(rng.normal()))
        jt.T_origin = jt.T_origin @ make_T(dR, rng.normal(scale=em.link_pos_sigma_m, size=3))
        if jt.movable:
            # homing offset: the joint's zero is rotated about its own axis
            jt.T_origin = jt.T_origin @ make_T(axis_angle_to_matrix(jt.axis, rng.normal(scale=em.homing_sigma_rad[k])))
            k += 1
    return true


@dataclass
class TrialResult:
    lateral_max_mm: float
    arc_len_err_max_mm: float
    lateral_max_uncal_mm: float
    arc_len_err_max_uncal_mm: float
    pivot_rms_mm: float
    tcp_err_mm: float


def default_datum_faces() -> dict[str, DatumFace]:
    """Long-baseline datum, identical to the CAD design (cad/params.json,
    fixture.datum; used when that file is absent): two ground steel pads
    beyond BOTH seam ends, tops flush with the coupons, coplanar 3 mm step
    side faces (normal +Y_W) ~187 mm apart, and an end face on the +X pad
    facing away from the coupons (normal +X_W)."""
    return {
        "top": DatumFace("top", np.array([0.090, -0.008, 0.0]), np.array([0.0, 0.0, 1.0])),
        "side": DatumFace("side", np.array([0.090, 0.010, -0.0015]), np.array([0.0, 1.0, 0.0])),
        "end": DatumFace("end", np.array([0.100, -0.008, -0.0015]), np.array([1.0, 0.0, 0.0])),
    }


def default_touch_points() -> dict[str, list[np.ndarray]]:
    return {
        "top": [np.array([0.085, -0.020, 0.0]), np.array([0.095, 0.004, 0.0]), np.array([-0.097, -0.010, 0.0])],
        "side": [np.array([0.090, 0.010, -0.0015]), np.array([-0.097, 0.010, -0.0015])],
        "end": [np.array([0.100, -0.008, -0.0015])],
    }


def _solve(chain: SerialChain, T: np.ndarray, seeds) -> np.ndarray:
    for sd in seeds:
        r = chain.ik(T, sd)
        if r.success:
            return r.q
    raise RuntimeError("IK failed for a calibration pose")


def _guarded_search(nom, true, T_start_b, d_b, face_pt_b, face_n_b, q0, rng, em, travel=0.012):
    """Command a straight search through the NOMINAL model; stop where the
    TRUE tip meets the TRUE face; return what the controller reports."""

    def dist(s):
        q = _solve(nom, make_T(T_start_b[:3, :3], T_start_b[:3, 3] + d_b * s), (q0,))
        return float(np.dot(true.fk(q)[:3, 3] - face_pt_b, face_n_b)), q

    lo, hi = 0.0, travel
    if dist(lo)[0] <= 0 or dist(hi)[0] > 0:
        raise RuntimeError("search does not cross the face")
    for _ in range(22):  # 12 mm / 2^22 ~ 3 nm
        mid = 0.5 * (lo + hi)
        if dist(mid)[0] > 0:
            lo = mid
        else:
            hi = mid
    q = dist(hi)[1] + rng.normal(scale=em.repeat_sigma_rad)
    return nom.fk(q)[:3, 3] + rng.normal(scale=em.touch_sigma_m, size=3)


def run_trial(
    nominal: SerialChain,
    *,
    touch_in_weld_orientation: bool = True,
    T_flange_tcp_nom: np.ndarray,
    T_base_work_nom: np.ndarray,
    seam: Seam,
    spin_deg: float,
    push_deg: float,
    arc_len_m: float,
    pivot_b: np.ndarray,
    q_work: np.ndarray,
    rng: np.random.Generator,
    em: ErrorModel | None = None,
    faces: dict[str, DatumFace] | None = None,
    touch_pts: dict[str, list[np.ndarray]] | None = None,
) -> TrialResult:
    from ..process.path import reachable_torch_pose

    em = em or ErrorModel()
    faces = faces or default_datum_faces()
    touch_pts = touch_pts or default_touch_points()
    nom = nominal
    nom.set_tool(T_flange_tcp_nom)
    true = perturb_chain(nom, rng, em)
    R_ft = T_flange_tcp_nom[:3, :3]
    t_true = T_flange_tcp_nom[:3, 3] + rng.normal(scale=em.tcp_sigma_m, size=3)
    true.set_tool(make_T(R_ft, t_true))
    dfix = make_T(
        axis_angle_to_matrix(rng.normal(size=3), em.fixture_rot_sigma_rad * abs(rng.normal())),
        rng.normal(scale=em.fixture_pos_sigma_m, size=3),
    )
    T_bw_true = T_base_work_nom @ dfix
    down_b = -T_base_work_nom[:3, 2]

    # ---- 1. pivot: the TRUE tip is held in the dimple -------------------
    T_down, q_down = reachable_torch_pose(true, pivot_b, down_b, q_work)
    flange_poses = []
    for ax, ang in ((None, 0), ([1, 0, 0], 20), ([1, 0, 0], -20), ([0, 1, 0], 20), ([0, 1, 0], -20), ([0, 0, 1], 40)):
        R = T_down[:3, :3] if ax is None else T_down[:3, :3] @ axis_angle_to_matrix(ax, np.radians(ang))
        target = make_T(R, pivot_b + rng.normal(scale=em.jog_sigma_m, size=3))
        r = true.ik(target, q_down)
        if not r.success:
            continue
        flange_poses.append(nom.fk(r.q + rng.normal(scale=em.repeat_sigma_rad), tool=False))
    piv = pivot_calibration(flange_poses)
    t_est = piv.tip_in_flange
    nom.set_tool(make_T(R_ft, t_est))

    # ---- 2. 3-2-1 datum touches -----------------------------------------
    # TOP first; the step touches are then made at a height *relative to the
    # measured top* (1.5 mm below it), exactly as the real procedure does --
    # a 3 mm step is smaller than the arm's uncalibrated absolute error.
    meas: dict[str, list[np.ndarray]] = {}
    dz_top = 0.0
    R_weld_b = T_base_work_nom[:3, :3] @ torch_rotation(seam.direction, seam.normal, push_deg, 0.0, spin_deg)
    for key in ("top", "side", "end"):
        f = faces[key]
        meas[key] = []
        for p_w in touch_pts[key]:
            p_w = np.array(p_w, dtype=float)
            if key != "top":
                p_w[2] += dz_top
            start_b = (T_base_work_nom @ np.append(p_w + 0.006 * f.normal_w, 1.0))[:3]
            if touch_in_weld_orientation:
                # same torch orientation (spin + push) as the weld: the arm is in
                # nearly the same configuration, so its kinematic errors are
                # common to calibration and weld and cancel out
                T_start = make_T(R_weld_b, start_b)
                q0 = _solve(nom, T_start, (q_work,))
            else:
                T_start, q0 = reachable_torch_pose(nom, start_b, down_b, q_work)
            d_b = -(T_base_work_nom[:3, :3] @ f.normal_w)
            face_pt_b = (T_bw_true @ np.append(f.point_w, 1.0))[:3]
            face_n_b = T_bw_true[:3, :3] @ f.normal_w
            meas[key].append(_guarded_search(nom, true, T_start, d_b, face_pt_b, face_n_b, q0, rng, em, travel=0.016))
        if key == "top":
            tops_w = [(inv_T(T_base_work_nom) @ np.append(m, 1.0))[:3] for m in meas["top"]]
            dz_top = float(np.mean([t[2] for t in tops_w]) - faces["top"].point_w[2])
    fr = calibrate_321(meas["top"], meas["side"], meas["end"], faces, x_hint=T_base_work_nom[:3, 0])

    # ---- 3. seam-end touches and the weld ---------------------------------
    R_w = torch_rotation(seam.direction, seam.normal, push_deg, 0.0, spin_deg)
    z_w = R_w[:, 2]
    k = 1.0 / float(np.dot(-z_w, seam.normal))
    lateral_dir = np.cross(seam.normal, seam.direction)

    def weld_errors(T_bw: np.ndarray, use_touch: bool) -> tuple[float, float]:
        def h_at(p_w):
            if not use_touch:
                return 0.0
            T_start = T_bw @ make_T(R_w, p_w - z_w * 0.005 * k)
            q0 = _solve(nom, T_start, (q_work,))
            face_pt = (T_bw_true @ np.append(p_w, 1.0))[:3]
            face_n = T_bw_true[:3, :3] @ seam.normal
            p_rep_b = _guarded_search(nom, true, T_start, T_start[:3, 2], face_pt, face_n, q0, rng, em)
            p_rep_w = (inv_T(T_bw) @ np.append(p_rep_b, 1.0))[:3]
            return float(np.dot(p_rep_w - p_w, seam.normal))

        h0, h1 = h_at(seam.start), h_at(seam.end)
        lat, alen = [], []
        qq = q_work
        for s in np.linspace(0, 1, 9):
            h = h0 + s * (h1 - h0)
            p_w = seam.point(s) + h * seam.normal - z_w * arc_len_m * k
            qq = _solve(nom, T_bw @ make_T(R_w, p_w), (qq, q_work))
            tip_b = true.fk(qq + rng.normal(scale=em.repeat_sigma_rad))[:3, 3]
            rel = (inv_T(T_bw_true) @ np.append(tip_b, 1.0))[:3] - seam.point(s)
            lat.append(abs(np.dot(rel, lateral_dir)))
            alen.append(abs(np.dot(rel, seam.normal) - arc_len_m))  # arc length measured along the plate normal
        return max(lat), max(alen)

    lat_c, al_c = weld_errors(fr.T_base_work, True)
    nom.set_tool(T_flange_tcp_nom)
    lat_u, al_u = weld_errors(T_base_work_nom, False)
    return TrialResult(lat_c * 1e3, al_c * 1e3, lat_u * 1e3, al_u * 1e3, piv.rms * 1e3, float(np.linalg.norm(t_est - t_true) * 1e3))


def monte_carlo(n: int, seed: int = 1, **kw) -> list[TrialResult]:
    rng = np.random.default_rng(seed)
    return [run_trial(rng=rng, **kw) for _ in range(n)]
