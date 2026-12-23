"""Inject matched calibration biases through the 250 Hz virtual scanner and controller."""

# SPDX-License-Identifier: Apache-2.0
import argparse
from copy import deepcopy
from pathlib import Path

from openweld.tracking.moving import MovingReview
from tools.coupled import coupled
from tools.digital_trial import truth
from tools.moving_scan import header, scan
from tools.pilot_cabinet import write
from tools.station_errors import FIELDS, compare
from tools.trace_trial import OUT


def survey(run, values):
    rows = []
    for i in range(95):
        point = values.get(i)
        rows.append(
            dict(
                zip(
                    FIELDS,
                    [
                        run,
                        str(i),
                        str(143 + i),
                        "absent" if point is None else "present",
                        *(["", ""] if point is None else [str(round(float(v), 7)) for v in point]),
                    ],
                    strict=True,
                )
            )
        )
    return rows


def bias(row, dy, dz):
    # Signed count conventions differ on the two Y channels.
    for f in row["frames"]:
        for k in ("before", "after"):
            c = f[k]["counts"]
            c["Y1"] += dy
            c["Y2"] -= dy
            c["Z"] += dz


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    records = []
    details = []
    for seed in (41, 217):
        _, data = scan(seed, period_ms=4)
        for dy, dz in ((0, 0), (100, 0), (-100, 0), (0, 100), (0, -100), (150, -100)):
            ref = MovingReview(header(False, 4))
            for row in deepcopy(data):
                bias(row, dy, dz)
                ref.push(row)
            base = {r["index"]: r["target"] for r in ref.finish()["observations"]}

            def shifted(row, dy=dy, dz=dz):
                bias(row, dy, dz)

            run, _ = coupled(
                seed=seed, reference=ref, period_ms=4, observation_model=shifted, station_report=True
            )
            if run["fault"] or run["section_sizes"] != [39, 41]:
                raise ValueError("unexpected model rejection")
            for mode, values in [
                ("offline", base),
                ("online", {i: [y, z] for i, y, z in run["stations"]}),
            ]:
                key = f"SYNTHETIC-{mode}-{seed}-{dy}-{dz}"
                reference = survey(
                    key,
                    {i: truth(i, mode == "online") for i in range(95) if 4 <= i <= 42 or 50 <= i <= 90},
                )
                observed = survey(key, values)
                if seed == 41 and (dy, dz) == (100, 0):
                    for tag, group in [("reference", reference), ("observed", observed)]:
                        write(out / f"{mode}-{tag}.csv", FIELDS, [r.values() for r in group])
                result = compare(reference, observed)
                stats = result["matched_error"]
                if result["matched"] != 80 or result["spurious"]:
                    raise ValueError("endpoint mismatch")
                records.append(
                    [
                        seed,
                        mode,
                        dy,
                        dz,
                        result["matched"],
                        *stats["bias_yz_mm"],
                        stats["rms_mm"],
                        stats["p95_mm"],
                        stats["peak_mm"],
                        run["fault"] if mode == "online" else "",
                    ]
                )
                if seed == 41:
                    for ref_row, obs_row in zip(reference, observed, strict=True):
                        if ref_row["state"] == "present":
                            details.append(
                                [
                                    mode,
                                    dy,
                                    dz,
                                    ref_row["x_mm"],
                                    ref_row["y_mm"],
                                    ref_row["z_mm"],
                                    obs_row["y_mm"],
                                    obs_row["z_mm"],
                                ]
                            )
    write(
        out / "bias.csv",
        [
            "seed",
            "mode",
            "injected_y_um",
            "injected_z_um",
            "stations",
            "mean_y_mm",
            "mean_z_mm",
            "rms_mm",
            "p95_mm",
            "peak_mm",
            "controller_fault",
        ],
        records,
    )
    write(
        out / "profiles.csv",
        [
            "mode",
            "injected_y_um",
            "injected_z_um",
            "x_mm",
            "reference_y_mm",
            "reference_z_mm",
            "observed_y_mm",
            "observed_z_mm",
        ],
        details,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
