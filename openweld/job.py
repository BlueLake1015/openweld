"""Weld jobs (YAML). Example: programs/v_groove_100mm.yaml."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from .machine import Machine, load_machine
from .process.wps import WeldProcedure
from .weld import Job, Seam

OPTIONS = {
    "scan_speed": float, "air_speed": float, "clear_mm": float, "live_tracking": bool, "touch_check": bool,
    "touch_beside_mm": float, "touch_tolerance_mm": float,
}  # fmt: skip


def load_job(path: str | Path) -> tuple[Job, Machine]:
    path = Path(path)
    d = yaml.safe_load(path.read_text())
    unknown = set(d) - {"job", "machine", "work_origin_mm", "wps", "seams", "options"}
    if unknown:
        raise ValueError(f"job: unknown fields {sorted(unknown)}")
    machine = load_machine(path.parent / d["machine"])
    origin = np.array(d["work_origin_mm"], dtype=float)
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("work_origin_mm: expected X, Y, Z")
    seams = []
    for s in d["seams"]:
        a, b = (np.array(s[k], dtype=float) + origin for k in ("start_mm", "end_mm"))
        if a.shape != (3,) or b.shape != (3,) or not np.isfinite([a, b]).all():
            raise ValueError(f"seam {s['name']}: expected X, Y, Z for start and end")
        seams.append(Seam(s["name"], tuple(a.tolist()), tuple(b.tolist())))
    if not seams:
        raise ValueError("job has no seams")
    options = d.get("options") or {}
    for key, value in options.items():
        kind = OPTIONS.get(key)
        if kind is None or (kind is bool) != isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"options.{key}: unknown or wrong type")
    return Job(str(d["job"]), WeldProcedure.from_dict(d.get("wps") or {}), seams, **options), machine
