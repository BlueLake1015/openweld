"""Job files (YAML) and cell calibration files (JSON).

A job never contains robot coordinates: seams are in the work-object frame,
and the calibration file maps that frame (and the torch tip) to whatever
robot runs the job.  Example: programs/butt_joint_100mm.yaml.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import yaml

from .process.path import Seam
from .process.wps import WeldProcedure
from .sim.scenario import load_layout, work_frame_nominal
from .tool import TorchTool


@dataclass
class CellCalibration:
    T_flange_tcp: np.ndarray
    T_base_work: np.ndarray
    touch_latency_s: float = 0.0
    tcp_frame: str = "model"  # 'model' or 'api' flange frame (PAROL6 adapter)
    source: str = "nominal (CAD + layout study) - NOT CALIBRATED"
    residuals: dict = field(default_factory=dict)
    date: str = ""

    def tool_in_model_flange(self) -> np.ndarray:
        """The TCP expressed in the MODEL flange frame (what the planner and
        the simulator use), whatever frame the calibration was stored in."""
        if self.tcp_frame == "api":
            from .io.parol6_backend import T_MODELFLANGE_APIFLANGE

            return T_MODELFLANGE_APIFLANGE @ self.T_flange_tcp
        return self.T_flange_tcp

    @property
    def calibrated(self) -> bool:
        return not self.source.startswith("nominal")

    def to_json(self) -> str:
        return json.dumps(
            {
                "T_flange_tcp": np.round(self.T_flange_tcp, 9).tolist(),
                "T_base_work": np.round(self.T_base_work, 9).tolist(),
                "touch_latency_s": self.touch_latency_s,
                "tcp_frame": self.tcp_frame,
                "source": self.source,
                "residuals": self.residuals,
                "date": self.date,
            },
            indent=1,
        )

    @classmethod
    def from_json(cls, text: str) -> "CellCalibration":
        d = json.loads(text)
        return cls(
            np.array(d["T_flange_tcp"]),
            np.array(d["T_base_work"]),
            d.get("touch_latency_s", 0.0),
            d.get("tcp_frame", "model"),
            d.get("source", ""),
            d.get("residuals", {}),
            d.get("date", ""),
        )

    @classmethod
    def nominal(cls) -> "CellCalibration":
        return cls(TorchTool().T_flange_tcp, work_frame_nominal(load_layout()))


@dataclass
class JobSpec:
    name: str
    description: str
    wps: WeldProcedure
    seams: list[Seam]
    spin_deg: float | None  # None = let the planner choose
    calibration_file: str | None
    robot: dict
    supervisor: dict


def load_job(path: str | Path) -> JobSpec:
    p = Path(path)
    d = yaml.safe_load(p.read_text())
    wps = WeldProcedure.from_dict(d.get("wps", {}))
    seams = [
        Seam(
            s["name"],
            np.array(s["start_mm"], dtype=float) / 1000.0,
            np.array(s["end_mm"], dtype=float) / 1000.0,
            np.array(s.get("normal", [0, 0, 1]), dtype=float),
        )
        for s in d["seams"]
    ]
    spin = d.get("spin_deg", "auto")
    cal = d.get("calibration_file")
    if cal is not None and not Path(cal).is_absolute():
        cal = str((p.parent / cal).resolve())
    return JobSpec(
        d["job"],
        d.get("description", ""),
        wps,
        seams,
        None if spin in (None, "auto") else float(spin),
        cal,
        d.get("robot", {"backend": "sim"}),
        d.get("supervisor", {"backend": "sim"}),
    )


def load_calibration(spec: JobSpec) -> CellCalibration:
    if spec.calibration_file and Path(spec.calibration_file).exists():
        return CellCalibration.from_json(Path(spec.calibration_file).read_text())
    return CellCalibration.nominal()
