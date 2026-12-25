"""Virtual pivot travel sensitivity. Uses the existing restricted pilot envelope."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from pathlib import Path

import numpy as np

from openweld.tracking.forecast import rotary
from tools.frame_trial import HIGH, LOW, OUT, export, read


def samples():
    for target, pose in zip(
        read(OUT.parent / "paired/orientation.csv"),
        read(OUT.parent / "adaptive/rotary.csv"),
        strict=True,
    ):
        if target["station"] != pose["station"]:
            raise ValueError("orientation and time")
        xyz = np.array([float(target[k]) for k in ("x", "y", "z")])
        normal = [float(target[k]) for k in ("nx", "ny", "nz")]
        angles, shift = rotary(normal, 1)
        if np.any((xyz < LOW) | (xyz > HIGH)):
            raise ValueError("base outside restricted range")
        yield (
            int(target["section"]),
            int(target["station"]),
            float(pose["arrival_s"]),
            xyz,
            angles,
            shift,
        )


def study():
    records = list(samples())
    xyz = np.array([r[3] for r in records])
    slope = np.array([r[5] for r in records])
    for length in (75, 100, 125, 150, 200, 300, 385):
        path = xyz + slope * length
        margin = np.minimum(HIGH - path, path - LOW)
        valid = (margin >= 0).all(axis=1)
        max_speed = np.zeros(2)
        max_accel = np.zeros(2)
        for group in (1, 2):
            rows = [r for r in records if r[0] == group]
            t = np.array([r[2] for r in rows])
            ang = np.array([r[4] for r in rows])
            dt = np.diff(t)
            if np.min(dt) <= 0:
                raise ValueError("arrival sequence")
            speed = np.diff(ang, axis=0) / dt[:, None]
            accel = np.diff(speed, axis=0) * 2 / (dt[1:] + dt[:-1])[:, None]
            max_speed = np.maximum(max_speed, np.max(abs(speed), axis=0))
            max_accel = np.maximum(max_accel, np.max(abs(accel), axis=0))
        yield [
            length,
            int(valid.sum()),
            *np.round(margin.min(axis=0), 5),
            *np.round(max_speed, 5),
            *np.round(max_accel, 5),
            "HOLD",
        ]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    out = p.parse_args().out
    out.mkdir(exist_ok=True, parents=True)
    export(
        out,
        "pivot",
        "pivot_mm in_range spare_x_mm spare_y_mm spare_z_mm roll_deg_s pitch_deg_s roll_deg_s2 pitch_deg_s2 release",
        study(),
    )
