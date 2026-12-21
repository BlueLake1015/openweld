"""Generate the SIMULATED validation results (docs/results/simulated_results.md).

Everything here is simulation.  Physical results are recorded separately
in docs/results/physical_results.md by the people who run the hardware.

    python tools/run_simulated_validation.py            # ~2-4 min on 16 cores
    python tools/run_simulated_validation.py --quick    # fewer Monte Carlo trials
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from openweld.calibration import error_budget as EB  # noqa: E402
from openweld.calibration.frames import DatumFace  # noqa: E402
from openweld.calibration.procedure import datum_from_params  # noqa: E402
from openweld.io.sim import FaultInjection  # noqa: E402
from openweld.models import parol6  # noqa: E402
from openweld.process.path import evaluate_spin  # noqa: E402
from openweld.process.wps import WeldProcedure  # noqa: E402
from openweld.sequencer import Mode  # noqa: E402
from openweld.sim import scenario as S  # noqa: E402
from openweld.sim import thermal as TH  # noqa: E402
from openweld.sim.dynamics import joint_loads, static_loads  # noqa: E402
from openweld.tool import TorchTool  # noqa: E402

OUT = ROOT / "docs" / "results"
FIG = OUT / "figures"

# reference palette (dataviz skill, light mode)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update(
    {
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK,
        "axes.titlecolor": INK,
        "axes.titlesize": 11,
        "axes.labelsize": 9.5,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "lines.linewidth": 1.6,
        "font.size": 9.5,
        "legend.frameon": False,
    }
)


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return f"figures/{name}"


# --------------------------------------------------------------- sections
def model_checks() -> dict:
    import mujoco

    rng = np.random.default_rng(0)
    m = mujoco.MjModel.from_xml_path(str(parol6.MJCF_DYN_PATH))
    d = mujoco.MjData(m)
    ch = parol6.load(limits="urdf")
    bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "flange")
    fk_err = 0.0
    for _ in range(500):
        q = rng.uniform(ch.lower, ch.upper)
        d.qpos[:] = q
        mujoco.mj_kinematics(m, d)
        fk_err = max(fk_err, float(np.linalg.norm(ch.fk(q)[:3, 3] - d.xpos[bid])))
    tool = TorchTool()
    cht = parol6.load(tool.T_flange_tcp, limits="urdf")
    from openweld.sim.dynamics import build_model

    fr = build_model(tool).dof_frictionloss
    R, p = tool.T_flange_tcp[:3, :3], tool.T_flange_tcp[:3, 3]
    F = np.array([0.5, -1.0, -3.0])
    st_err = 0.0
    for _ in range(100):
        q = rng.uniform(cht.lower, cht.upper)
        tm = static_loads(q, tool, F)
        tj = cht.gravity_torques(q, tool.mass_kg, R.T @ (tool.com_flange_m - p), F, R.T @ (tool.cable_attach_flange_m - p))
        st_err = max(st_err, float(np.max(np.abs(tm - fr * np.sign(tm) - tj))))
    return {"fk_vs_mujoco_max_um": fk_err * 1e6, "statics_vs_mujoco_max_nm": st_err}


def plan_section() -> dict:
    lay = S.load_layout()
    tool = TorchTool()
    wps = WeldProcedure()
    ch = parol6.load(tool.T_flange_tcp)
    Tbw = S.work_frame_nominal(lay)
    seam = S.seam_for(lay["seam_length_m"])
    c = evaluate_spin(ch, Tbw, seam, wps, lay["torch_spin_deg"], parol6.Q_STANDBY)
    t = np.linspace(0, seam.length / (wps.travel_speed_mm_s / 1000), len(c.q_path))
    rep = joint_loads(t, c.q_path, tool)
    lp = ch.link_poses(c.q_path[0])
    th = TH.wrist_exposure(ch.fk(c.q_path[0])[:3, 3], lp["wrist_2_link"][:3, 3], wps.arc_power_w)
    coax = TH.plume_excess_temperature(0.3 * wps.arc_power_w, 0.17, 0.0)
    widths = {}
    for mat in (TH.AISI304, TH.MILD_STEEL):
        for I in (35, 45, 55):
            w = WeldProcedure(current_a=I)
            widths[f"{mat.name} {I} A"] = TH.fusion_width_thin_plate(0.6 * w.arc_power_w, 0.003, 0.001, mat) * 1000

    # chart: torque utilisation
    fig, ax = plt.subplots(figsize=(6.2, 2.8))
    x = np.arange(6)
    ax.bar(x, rep.utilisation * 100, width=0.55, color=BLUE, zorder=3)
    ax.axhline(100, color=INK2, lw=1.0, ls="--")
    ax.axhline(85, color=INK2, lw=0.8, ls=":")
    ax.text(5.45, 101, "derated limit", ha="right", va="bottom", color=INK2, fontsize=8)
    ax.text(5.45, 86, "planning cap 85 %", ha="right", va="bottom", color=INK2, fontsize=8)
    j = int(np.argmax(rep.utilisation))
    ax.text(j, rep.utilisation[j] * 100 + 2, f"{rep.utilisation[j]*100:.0f} %", ha="center", color=INK, fontsize=8.5)
    ax.set_xticks(x, [f"J{i+1}" for i in range(6)])
    ax.set_ylabel("peak torque / limit (%)")
    ax.set_ylim(0, 115)
    ax.set_title(f"Joint load during the weld (torch {TorchTool().mass_kg:.2f} kg + 3 N cable pull)", loc="left")
    f_load = save(fig, "joint_load_utilisation.png")

    # chart: layout margin heatmap (sequential blue)
    import json as _j

    grid = [r for r in _j.loads((ROOT / "cad" / "cell_layout.json").read_text())["grid"] if r["yaw_deg"] == 90]
    xs = sorted({r["x_m"] for r in grid})
    zs = sorted({r["z_m"] for r in grid})
    M = np.full((len(zs), len(xs)), np.nan)
    for r in grid:
        if r["feasible"]:
            M[zs.index(r["z_m"]), xs.index(r["x_m"])] = r["margin_deg"]
    fig, ax = plt.subplots(figsize=(6.2, 3.4))
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
    cmap.set_bad("#f2f2f2")
    im = ax.imshow(M, origin="lower", cmap=cmap, aspect="auto", extent=[xs[0] * 1000 - 10, xs[-1] * 1000 + 10, zs[0] * 1000 - 10, zs[-1] * 1000 + 10])
    bx, bz = lay["seam_centre_m"][0] * 1000, lay["seam_centre_m"][2] * 1000
    ax.plot([bx], [bz], marker="o", ms=9, mfc="none", mec=ORANGE, mew=2)
    ax.annotate("chosen", (bx, bz), (bx + 25, bz + 22), color=INK, fontsize=8.5, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    ax.grid(False)
    ax.set_xlabel("seam centre distance in front of J1, x (mm)")
    ax.set_ylabel("plate surface height, z (mm)")
    cb = fig.colorbar(im, ax=ax, pad=0.02)
    cb.set_label("worst joint-limit margin over the program (deg)", color=INK)
    cb.outline.set_visible(False)
    ax.set_title("Where the fixture can go (seam left-right; grey = not executable)", loc="left")
    f_lay = save(fig, "layout_margin_map.png")

    return {
        "layout": lay,
        "spin_deg": c.spin_deg,
        "min_joint_margin_deg": float(np.degrees(c.min_joint_margin_rad)),
        "min_manipulability": c.min_manipulability,
        "wrist_plume_offset_mm": c.wrist_plume_offset_m * 1000,
        "static_util": c.max_static_util,
        "peak_torque_nm": rep.peak.tolist(),
        "util": rep.utilisation.tolist(),
        "limits_nm": np.minimum(rep.effort_limit, parol6.rated_joint_torque() * 0.7).tolist(),
        "thermal": {"plume_dT_K": th.plume_dT_K, "radiant_w_m2": th.radiant_w_m2, "height_mm": th.height_m * 1000, "radial_mm": th.radial_m * 1000, "coaxial_plume_dT_K": coax},
        "rosenthal_width_mm": widths,
        "wps": WeldProcedure().to_dict()["derived"],
        "fig_load": f_load,
        "fig_layout": f_lay,
    }


def _cycle(seed):
    rng = np.random.default_rng(seed)
    fe = S.FixtureError(dz_mm=float(rng.normal(0, 0.5)), tilt_y_deg=float(rng.normal(0, 0.3)), tilt_x_deg=float(rng.normal(0, 0.2)))
    sc = S.build(Mode.DRY_RUN, fe)
    res = sc.sequencer(Mode.DRY_RUN).run(sc.job)
    s = res.seams[0]
    x0, x1 = sc.job.seams[0].start[0], sc.job.seams[0].end[0]
    true0 = (sc.T_base_work_true @ np.array([x0, 0, 0, 1]))[:3]
    true1 = (sc.T_base_work_true @ np.array([x1, 0, 0, 1]))[:3]
    nom0 = (sc.job.T_base_work @ np.array([x0, 0, 0, 1]))[:3]
    nom1 = (sc.job.T_base_work @ np.array([x1, 0, 0, 1]))[:3]
    n = sc.job.T_base_work[:3, 2]
    return {
        "seed": seed,
        "success": res.success,
        "fault": res.fault,
        "cycle_s": res.cycle_time_s,
        "h_start_mm": s.h_start_mm,
        "h_end_mm": s.h_end_mm,
        "true_start_mm": float(np.dot(true0 - nom0, n) * 1000),
        "true_end_mm": float(np.dot(true1 - nom1, n) * 1000),
        "speed": s.mean_speed_mm_s,
        "length": s.travel_length_mm,
        "dev": s.max_line_dev_mm,
    }


def repeat_task(n=10) -> dict:
    with Pool(min(n, 16)) as p:
        rows = p.map(_cycle, range(100, 100 + n))
    err = np.array([[r["h_start_mm"] - r["true_start_mm"], r["h_end_mm"] - r["true_end_mm"]] for r in rows])
    fig, ax = plt.subplots(figsize=(4.6, 3.6))
    tru = np.array([[r["true_start_mm"], r["true_end_mm"]] for r in rows]).ravel()
    mea = np.array([[r["h_start_mm"], r["h_end_mm"]] for r in rows]).ravel()
    lim = [min(tru.min(), mea.min()) - 0.2, max(tru.max(), mea.max()) + 0.2]
    ax.plot(lim, lim, color=INK2, lw=1.0, ls="--")
    ax.text(lim[1] - 0.05, lim[1] - 0.12, "measured = true", ha="right", va="top", color=INK2, fontsize=8)
    ax.scatter(tru, mea, s=36, color=BLUE, edgecolor="white", linewidth=1.0, zorder=3)
    ax.set_xlabel("true surface offset at seam end (mm)")
    ax.set_ylabel("touch-sensed offset (mm)")
    ax.set_title(f"Touch sensing, {n} simulated cycles x 2 ends", loc="left")
    f = save(fig, "touch_sensing_accuracy.png")
    return {"rows": rows, "err_mean_mm": float(err.mean()), "err_std_mm": float(err.std()), "err_max_abs_mm": float(np.abs(err).max()), "fig": f}


def arc_timeline() -> dict:
    sc = S.build(Mode.SIM_ARC, S.FixtureError(dz_mm=0.4, tilt_y_deg=0.2))
    res = sc.sequencer(Mode.SIM_ARC).run(sc.job)
    t = np.array([s[0] for s in sc.io.samples])
    I = np.array([s[1] for s in sc.io.samples])
    trig = np.array([s[3] for s in sc.io.samples], float)
    sense = np.array([s[4] for s in sc.io.samples], float)
    tt = np.array([x[0] for x in sc.robot.trace])
    h = np.array([sc.world.tip_height(T[:3, 3]) for _, T in sc.robot.trace]) * 1000
    h = np.where(np.isfinite(h), h, np.nan)
    phases = [(e["t"], e["phase"]) for e in res.events if e["event"] == "enter"]
    fig, axs = plt.subplots(3, 1, figsize=(7.2, 5.6), sharex=True, gridspec_kw={"height_ratios": [2.2, 1.6, 1.0]})
    axs[0].plot(tt, np.clip(h, -1, 40), color=BLUE)
    axs[0].set_ylabel("tip height above\nplate (mm)")
    axs[0].set_ylim(-1, 40)
    axs[1].plot(t, I, color=BLUE)
    axs[1].set_ylabel("arc current (A)")
    axs[2].step(t, trig + 1.3, where="post", color=BLUE)
    axs[2].step(t, sense, where="post", color=ORANGE)
    axs[2].set_yticks([0.5, 1.8], ["sense relay", "weld trigger"])
    axs[2].set_ylim(-0.2, 2.5)
    axs[2].grid(False)
    axs[2].set_xlabel("time (s)")
    show = {"TOUCH_END": "touch end", "TOUCH_START": "touch start", "TRAVEL": "lift, travel 94 mm @ 3 mm/s", "POSTFLOW_HOLD": "post-flow", "RETRACT": "retract"}
    for tp, ph in phases:
        if ph in show:
            for a in axs:
                a.axvline(tp, color=GRID, lw=1.0, zorder=0)
            axs[0].text(tp + 0.3, 38, show[ph], rotation=90, va="top", fontsize=7.5, color=INK2)
    axs[0].set_title("Simulated lift-arc weld cycle (SIM_ARC mode)", loc="left")
    f = save(fig, "weld_cycle_timeline.png")
    return {"success": res.success, "cycle_s": res.cycle_time_s, "seam": res.seams[0].__dict__ if res.seams else {}, "fig": f, "events": res.events}


FAULTS = [
    (Mode.SIM_ARC, "arc_lost", 30.0),
    (Mode.SIM_ARC, "no_arc", 1.0),
    (Mode.SIM_ARC, "estop", 30.0),
    (Mode.SIM_ARC, "door", 30.0),
    (Mode.SIM_ARC, "key_dry", 30.0),
    (Mode.DRY_RUN, "estop", 12.0),
    (Mode.DRY_RUN, "door", 25.0),
]


def _fault(args):
    mode, kind, t = args
    sc = S.build(mode, S.FixtureError())
    sc.io.injections.append(FaultInjection(t, kind))
    res = sc.sequencer(mode).run(sc.job)
    trig_t = [s[0] for s in sc.io.samples if s[3]]
    t_off = None
    if trig_t:
        after = [s for s in sc.io.samples if s[0] >= t and not s[3]]
        t_off = (after[0][0] - t) * 1000 if after and max(trig_t) >= t - 0.01 else 0.0
    both = any(s[3] and s[4] for s in sc.io.samples)
    fault_ev = next((e for e in res.events if e["event"] == "fault"), None)
    return {
        "mode": mode.value,
        "inject": kind,
        "at_s": t,
        "fault": res.fault,
        "phase": fault_ev["phase"] if fault_ev else None,
        "trigger_off_after_ms": None if t_off is None else round(t_off, 1),
        "trigger_and_sense_together": both,
        "final_trigger": sc.io.trig,
        "final_sense": sc.io.sense,
    }


def fault_matrix() -> list[dict]:
    with Pool(len(FAULTS)) as p:
        return p.map(_fault, FAULTS)


_MC = {}


def _mc_init():
    lay = S.load_layout()
    tool, wps = TorchTool(), WeldProcedure()
    Tbw = S.work_frame_nominal(lay)
    ch = parol6.load(tool.T_flange_tcp)
    q_work = evaluate_spin(ch, Tbw, S.seam_for(0.1), wps, lay["torch_spin_deg"], parol6.Q_STANDBY).q_path[0]
    _MC["kw"] = dict(
        T_flange_tcp_nom=tool.T_flange_tcp, T_base_work_nom=Tbw, seam=S.seam_for(0.1), spin_deg=lay["torch_spin_deg"], push_deg=wps.push_angle_deg,
        arc_len_m=wps.arc_length_mm / 1000, pivot_b=(Tbw @ np.append(_pivot_w(), 1.0))[:3], q_work=q_work,
    )


def _pivot_w() -> np.ndarray:
    """Pivot dimple in the work frame, from the CAD (cad/params.json)."""
    p = ROOT / "cad" / "params.json"
    if p.exists():
        d = json.loads(p.read_text())
        try:
            return np.array(d["pivot"]["point_W_mm"], float) / 1000.0
        except KeyError:
            pass
    return np.array([-0.118, 0.002, 0.0])


SHORT_FACES = {
    "top": DatumFace("top", np.array([0.090, 0.0, 0.0]), np.array([0, 0, 1.0])),
    "side": DatumFace("side", np.array([0.090, 0.010, -0.0015]), np.array([0, 1.0, 0])),
    "end": DatumFace("end", np.array([0.070, -0.005, -0.0015]), np.array([-1.0, 0, 0])),
}
SHORT_PTS = {
    "top": [np.array([0.080, -0.010, 0.0]), np.array([0.100, -0.010, 0.0]), np.array([0.090, -0.022, 0.0])],
    "side": [np.array([0.080, 0.010, -0.0015]), np.array([0.100, 0.010, -0.0015])],
    "end": [np.array([0.070, -0.005, -0.0015])],
}


def _mc_trial(args):
    seed, strategy = args
    if not _MC:
        _mc_init()
    kw = dict(_MC["kw"])
    rng = np.random.default_rng(seed)
    try:
        if strategy == "long":
            fp = datum_from_params()
            r = EB.run_trial(parol6.load(), rng=rng, faces=fp[0], touch_pts=fp[1], **kw) if fp else EB.run_trial(parol6.load(), rng=rng, **kw)
        elif strategy == "short":
            r = EB.run_trial(parol6.load(), rng=rng, faces=SHORT_FACES, touch_pts=SHORT_PTS, **kw)
        else:
            r = EB.run_trial(parol6.load(), rng=rng, faces=SHORT_FACES, touch_pts=SHORT_PTS, touch_in_weld_orientation=False, **kw)
        return strategy, r.__dict__
    except Exception as e:  # noqa: BLE001
        return strategy, {"error": str(e)}


def calibration_mc(n: int) -> dict:
    jobs = [(s, k) for k in ("other", "short", "long") for s in range(n)]
    with Pool(16) as p:
        out = p.map(_mc_trial, jobs)
    res = {k: [r for s, r in out if s == k and "error" not in r] for k in ("other", "short", "long")}
    errors = {k: sum(1 for s, r in out if s == k and "error" in r) for k in ("other", "short", "long")}
    uncal = [r for r in res["long"]]
    labels = ["no calibration", "3-2-1 touched in\nanother orientation", "3-2-1 in weld orient.,\n20 mm baseline", "3-2-1 in weld orient.,\n187 mm baseline (adopted)"]
    lat = [[r["lateral_max_uncal_mm"] for r in uncal], [r["lateral_max_mm"] for r in res["other"]], [r["lateral_max_mm"] for r in res["short"]], [r["lateral_max_mm"] for r in res["long"]]]
    arc = [[r["arc_len_err_max_uncal_mm"] for r in uncal], [r["arc_len_err_max_mm"] for r in res["other"]], [r["arc_len_err_max_mm"] for r in res["short"]], [r["arc_len_err_max_mm"] for r in res["long"]]]

    def strip(ax, data, target, ylabel, title):
        rng = np.random.default_rng(0)
        for i, d in enumerate(data):
            x = i + rng.uniform(-0.18, 0.18, len(d))
            ax.scatter(x, d, s=10, color=BLUE, alpha=0.55, edgecolor="none", zorder=3)
            p95 = np.percentile(d, 95)
            ax.plot([i - 0.28, i + 0.28], [p95, p95], color=INK, lw=1.6, zorder=4)
            ax.text(i, p95 * 1.35, f"p95 {p95:.2f} mm", ha="center", va="bottom", fontsize=8, color=INK)
        ax.axhline(target, color=ORANGE, lw=1.2, ls="--")
        ax.text(-0.45, target * 0.92, f"target {target} mm", ha="left", va="top", fontsize=8, color=INK)
        ax.set_xticks(range(len(data)), labels, fontsize=8)
        ax.set_yscale("log")
        ax.set_ylim(0.02, 12)
        ax.set_ylabel(ylabel)
        ax.set_title(title, loc="left")

    fig, axs = plt.subplots(2, 1, figsize=(7.6, 7.4))
    fig.subplots_adjust(hspace=0.55)
    strip(axs[0], lat, 0.3, "max error across the seam (mm, log)", "Torch position across the joint")
    strip(axs[1], arc, 0.3, "max arc-length error (mm, log)", "Arc length (with seam-end touch)")
    fig.suptitle(f"Calibration Monte Carlo, {n} simulated imperfect PAROL6 arms per strategy (simulated data)", x=0.01, y=0.98, ha="left", fontsize=10.5, color=INK)
    f = save(fig, "calibration_monte_carlo.png")

    def stats(v):
        v = np.asarray(v)
        return {"p50": float(np.percentile(v, 50)), "p95": float(np.percentile(v, 95)), "max": float(v.max()), "n": int(len(v))}

    names = ["no_calibration", "321_other_orientation", "321_weld_orientation_short", "321_weld_orientation_long"]
    return {
        "lateral": {nm: stats(v) for nm, v in zip(names, lat)},
        "arc_length": {nm: stats(v) for nm, v in zip(names, arc)},
        "pivot_rms_mm": stats([r["pivot_rms_mm"] for r in res["long"]]),
        "tcp_err_mm": stats([r["tcp_err_mm"] for r in res["long"]]),
        "failed_trials": errors,
        "fig": f,
    }


# ------------------------------------------------------------------ report
def write_report(R: dict) -> None:
    P = R["plan"]
    lay = P["layout"]
    L = []
    a = L.append
    a("# Simulated results")
    a("")
    a("> **Everything on this page is SIMULATION.** No arc was struck and no hardware was moved to produce it.")
    a("> Physical results are recorded separately in [physical_results.md](physical_results.md).")
    a(f"> Generated by `tools/run_simulated_validation.py` on {time.strftime('%Y-%m-%d')} ({R['runtime_s']:.0f} s).")
    a("")
    a("## 1. Are the models right? (cross-checks)")
    a("")
    a("| Check | Method | Result | Pass criterion |")
    a("|---|---|---|---|")
    a(f"| Forward kinematics | OpenWeld URDF chain vs MuJoCo on the project's own MJCF, 500 random poses | max {R['models']['fk_vs_mujoco_max_um']:.2f} µm | < 10 µm |")
    a(f"| Joint statics with torch + cable | Jacobian-transpose model vs MuJoCo inverse dynamics, 100 random poses | max {R['models']['statics_vs_mujoco_max_nm']*1000:.1f} mN·m | < 5 mN·m |")
    a("")
    a("## 2. Plan of the reference task (OW-JOB-001)")
    a("")
    a(f"- Fixture: seam centre at **x = {lay['seam_centre_m'][0]*1000:.0f} mm, z = {lay['seam_centre_m'][2]*1000:.0f} mm** in the PAROL6 base frame, seam running left-right; torch spin {P['spin_deg']:.0f}°.")
    a(f"- Worst joint-limit margin over the whole program: **{P['min_joint_margin_deg']:.1f}°** (safe limits = intersection of model, API and docs limits); minimum manipulability {P['min_manipulability']:.4f}.")
    a(f"- Wrist (J5) **{P['wrist_plume_offset_mm']:.0f} mm** sideways from the plume axis.")
    a(f"- WPS: {WeldProcedure().current_a:.0f} A, ~{P['wps']['arc_voltage_v_est']} V, ~{P['wps']['arc_power_w_est']} W, heat input ~{P['wps']['heat_input_j_per_mm_est']} J/mm.")
    a("")
    a(f"![layout]({P['fig_layout']})")
    a("")
    a(f"**Joint loads** (MuJoCo inverse dynamics along the weld path, torch tool {TorchTool().mass_kg:.3f} kg from the CAD, 3 N cable pull downward, joint friction from the model):")
    a("")
    a("| Joint | Peak torque (N·m) | Limit (N·m) | Use |")
    a("|---|---|---|---|")
    for j in range(6):
        a(f"| J{j+1} | {P['peak_torque_nm'][j]:.3f} | {P['limits_nm'][j]:.3f} | {P['util'][j]*100:.0f} % |")
    a("")
    a("Limit = min(URDF effort, 70 % × motor holding torque × gear ratio) at low joint speed (see docs/learn/02-mechanical-design.md).")
    a("")
    a(f"![load]({P['fig_load']})")
    a("")
    t = P["thermal"]
    a("**Thermal** (buoyant-plume and radiation models, openweld/sim/thermal.py):")
    a("")
    a(f"- Side-mounted torch: wrist {t['height_mm']:.0f} mm above and {t['radial_mm']:.0f} mm beside the arc → plume adds **{t['plume_dT_K']:.2f} K**, radiant flux {t['radiant_w_m2']:.0f} W/m² before the heat shield.")
    a(f"- Same arc with a coaxial torch (wrist 170 mm straight above): plume adds **{t['coaxial_plume_dT_K']:.0f} K**. This is why the torch is side-mounted.")
    a("- Rosenthal thin-plate fusion width at 3 mm/s (upper estimate, no copper backing, no latent heat): " + ", ".join(f"{k}: {v:.1f} mm" for k, v in P["rosenthal_width_mm"].items()) + ".")
    a("")
    rt = R["repeat"]
    a("## 3. The repeatable task: 10 simulated dry-run cycles")
    a("")
    a("Each cycle: random fixture error (σ 0.5 mm height, 0.3° along the seam, 0.2° across), full program (approach, touch end, touch start, lift, 94 mm travel at 3 mm/s, crater, post-flow hold, retract, park).")
    a("")
    a("| Cycle | Success | Cycle time (s) | True / sensed offset start (mm) | True / sensed offset end (mm) | Travel (mm) | Speed (mm/s) |")
    a("|---|---|---|---|---|---|---|")
    for r in rt["rows"]:
        a(f"| {r['seed']-99} | {r['success']} | {r['cycle_s']:.1f} | {r['true_start_mm']:+.3f} / {r['h_start_mm']:+.3f} | {r['true_end_mm']:+.3f} / {r['h_end_mm']:+.3f} | {r['length']:.2f} | {r['speed']:.3f} |")
    a("")
    a(f"Touch-sensing error (sensed − true): mean {rt['err_mean_mm']:+.3f} mm, σ {rt['err_std_mm']:.4f} mm, max |{rt['err_max_abs_mm']:.3f}| mm. The constant −0.05 mm is the stop overshoot (2 mm/s × ~25 ms latency); `openweld calibrate latency` measures it and the 3-2-1 program compensates it.")
    a("")
    a(f"![touch]({rt['fig']})")
    a("")
    at = R["arc"]
    a("## 4. One full simulated arc cycle (SIM_ARC)")
    a("")
    a(f"Success: {at['success']}; cycle {at['cycle_s']:.1f} s; arc time {at['seam'].get('arc_time_s', 0):.1f} s; mean current {at['seam'].get('mean_current_a') or 0:.1f} A. The simulated welder ignites only after a touch followed by a lift (lift-arc), exactly like the real process.")
    a("")
    a(f"![timeline]({at['fig']})")
    a("")
    a("## 5. Fault injection: does every fault end in a safe state?")
    a("")
    a("| Mode | Injected | At (s) | Fault reported | In phase | Trigger off after | Trigger+sense ever together | Final trigger / sense |")
    a("|---|---|---|---|---|---|---|---|")
    for f in R["faults"]:
        a(f"| {f['mode']} | {f['inject']} | {f['at_s']} | {f['fault']} | {f['phase']} | {(str(f['trigger_off_after_ms']) + ' ms') if f['trigger_off_after_ms'] is not None else 'never on'} | {f['trigger_and_sense_together']} | {f['final_trigger']} / {f['final_sense']} |")
    a("")
    a("The simulated supervisor samples every 2 ms; the real firmware's timings are tested in `firmware/weld_supervisor/test` (55 tests, 10 000-sequence fuzz).")
    a("")
    mc = R["mc"]
    a("## 6. Calibration Monte Carlo: will the real, imperfect arm hit the joint?")
    a("")
    a("The electrode-flank offset on the step faces (0.41 mm side, 0.70 mm end in the weld orientation) is a deterministic geometric correction applied by the calibration program and validated separately in the cone-contact simulation (tests/test_calibration_misc.py); the Monte Carlo below models point contact.")
    a("")
    a("Each trial builds a *true* PAROL6 by perturbing the model (0.3 mm / 0.15° per joint frame, 0.05–0.1° homing offsets, repeatability noise, ±1 mm TCP and fixture errors), then runs the real calibration procedure through the nominal model and measures the true tip path against the true seam.")
    a("")
    a("| Strategy | Across-joint error p50 / p95 / max (mm) | Arc-length error p95 / max (mm) |")
    a("|---|---|---|")
    names = {"no_calibration": "No calibration", "321_other_orientation": "3-2-1 in another torch orientation", "321_weld_orientation_short": "3-2-1 in weld orientation, 20 mm side baseline", "321_weld_orientation_long": "**3-2-1 in weld orientation, 187 mm side baseline (adopted, CAD datum)**"}
    for k, nm in names.items():
        l, c = mc["lateral"][k], mc["arc_length"][k]
        a(f"| {nm} | {l['p50']:.2f} / {l['p95']:.2f} / {l['max']:.2f} | {c['p95']:.2f} / {c['max']:.2f} |")
    a("")
    a(f"Pivot calibration RMS p95 {mc['pivot_rms_mm']['p95']:.2f} mm (it absorbs kinematic errors, which is why calibrating in the weld configuration matters). Failed trials: {mc['failed_trials']}.")
    a("")
    a(f"![mc]({mc['fig']})")
    a("")
    a("## 7. What these results do NOT show")
    a("")
    a("- Arm deflection, lost steps, belt stretch, backlash under real load, thermal drift of printed parts.")
    a("- Weld-pool physics, distortion, penetration, oxidation, the real arc's EMI.")
    a("- The real touch-sense circuit, welder idle impedance, and controller latency.")
    a("")
    a("Those are measured in the physical dry run and the qualification trials — see [physical_results.md](physical_results.md) and docs/build/04-validation.md.")
    (OUT / "simulated_results.md").write_text("\n".join(L) + "\n")
    (OUT / "simulated_results.json").write_text(json.dumps({k: v for k, v in R.items() if k != "arc"} | {"arc": {k: v for k, v in R["arc"].items() if k != "events"}}, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    R = {}
    print("models...", flush=True)
    R["models"] = model_checks()
    print("plan...", flush=True)
    R["plan"] = plan_section()
    print("repeat task...", flush=True)
    R["repeat"] = repeat_task(10)
    print("arc timeline...", flush=True)
    R["arc"] = arc_timeline()
    print("faults...", flush=True)
    R["faults"] = fault_matrix()
    print("calibration Monte Carlo...", flush=True)
    R["mc"] = calibration_mc(16 if a.quick else 64)
    R["runtime_s"] = time.time() - t0
    write_report(R)
    print(f"done in {R['runtime_s']:.0f} s -> {OUT/'simulated_results.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
