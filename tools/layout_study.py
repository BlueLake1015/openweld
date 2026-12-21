"""Cell layout study: where should the weld fixture sit relative to PAROL6?

For a grid of seam positions (distance in front of J1, plate-surface height,
seam direction) this solves IK along a 100 mm seam for every torch spin and
records the best joint-limit margin, manipulability and the wrist's distance
from the arc plume.  The chosen layout is written to cad/cell_layout.json and
used by the CAD generator, the simulator and the docs.

    python tools/layout_study.py            # full grid (~1 min)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openweld.models import parol6  # noqa: E402
from openweld.process.path import choose_spin  # noqa: E402
from openweld.sim.scenario import seam_for  # noqa: E402
from openweld.process.wps import WeldProcedure  # noqa: E402
from openweld.spatial import make_T, rot_z  # noqa: E402
from openweld.tool import TorchTool  # noqa: E402

SEAM_LEN = 0.100


def work_frame(x: float, z: float, yaw_deg: float) -> np.ndarray:
    """Work frame W: origin at the seam centre on the plate surface, X_W along
    the seam, Z_W up.  yaw 90 deg = seam runs left-right (along robot Y)."""
    return make_T(rot_z(np.radians(yaw_deg)), [x, 0.0, z])


def evaluate_cell(args):
    yaw, x, z = args
    tool = TorchTool()
    chain = parol6.load(tool.T_flange_tcp_nominal)
    c = choose_spin(chain, work_frame(x, z, yaw), seam_for(SEAM_LEN), WeldProcedure(), parol6.Q_STANDBY, candidates=np.arange(-180, 180, 15.0))
    return dict(
        yaw_deg=yaw,
        x_m=round(float(x), 3),
        z_m=round(float(z), 3),
        feasible=c.feasible,
        spin_deg=c.spin_deg,
        margin_deg=round(float(np.degrees(c.min_joint_margin_rad)), 1) if c.feasible else None,
        manip=round(c.min_manipulability, 5),
        plume_mm=round(c.wrist_plume_offset_m * 1000, 1),
        util=round(c.max_static_util, 3),
    )


def main() -> int:
    from multiprocessing import Pool

    cells = [(90.0, float(x), float(z)) for x in np.arange(0.16, 0.401, 0.02) for z in np.arange(-0.04, 0.161, 0.02)]
    cells += [(0.0, float(x), float(z)) for x in np.arange(0.16, 0.33, 0.04) for z in np.arange(-0.04, 0.081, 0.04)]
    with Pool() as pool:
        rows = pool.map(evaluate_cell, cells, chunksize=2)
    for r in rows:
        print(r)
    feas = [r for r in rows if r["feasible"]]
    # robust choice: score each feasible cell by the WORST margin of itself and
    # its 4 neighbours, so a +/-20 mm fixture placement error stays feasible
    def neighbour_worst(r):
        worst = r["margin_deg"]
        for dx, dz in ((0.02, 0), (-0.02, 0), (0, 0.02), (0, -0.02)):
            nb = [o for o in rows if o["yaw_deg"] == r["yaw_deg"] and abs(o["x_m"] - r["x_m"] - dx) < 1e-6 and abs(o["z_m"] - r["z_m"] - dz) < 1e-6]
            if not nb or not nb[0]["feasible"]:
                return -1e9
            worst = min(worst, nb[0]["margin_deg"])
        return worst

    # prefer low joint load: a heavily loaded open-loop stepper loses steps
    best = max(feas, key=lambda r: neighbour_worst(r) + 0.01 * r["plume_mm"] - 40.0 * max(0.0, r["util"] - 0.6))
    best["neighbour_worst_margin_deg"] = neighbour_worst(best)
    out = {
        "description": "Chosen weld-fixture placement (seam centre on the plate surface) in the PAROL6 base frame",
        "seam_centre_m": [best["x_m"], 0.0, best["z_m"]],
        "seam_yaw_deg": best["yaw_deg"],
        "seam_length_m": SEAM_LEN,
        "torch_spin_deg": best["spin_deg"],
        "min_joint_margin_deg": best["margin_deg"],
        "min_manipulability": best["manip"],
        "wrist_plume_offset_mm": best["plume_mm"],
        "neighbour_worst_margin_deg": best["neighbour_worst_margin_deg"],
        "max_static_torque_utilisation": best["util"],
        "grid": rows,
    }
    p = ROOT / "cad" / "cell_layout.json"
    p.write_text(json.dumps(out, indent=1))
    print("BEST", {k: v for k, v in out.items() if k != "grid"})
    print(f"feasible {len(feas)}/{len(rows)}; wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
