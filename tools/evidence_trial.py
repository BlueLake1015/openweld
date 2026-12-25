"""Simulated registration, image replay and multipass evidence. No machine transport."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import csv
import io
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from openweld.tracking.junction import compare, detect
from openweld.tracking.texture import check
from openweld.tracking.zero_gap import ZeroGapReview
from tools.material_bounds import BASE as HEIGHTS
from tools.material_bounds import FIELDS, evaluate, labels, parse, routes
from tools.production import OUT as BASE
from tools.production import export
from tools.zero_gap_trial import X, bursts, survey, truth, visible

OUT = BASE.parent / "evidence"
CASES = (
    "clean",
    "persistent scratch",
    "decorrelated",
    "one side slips",
    "no texture",
    "shared bias",
    "bad reference",
)


def pattern(seed, station):
    rng = np.random.default_rng(seed + station * 50000)
    signal = gaussian_filter1d(rng.standard_normal(2048), 1.6)
    return 0.031 * np.tanh(signal / 0.35)


def imprint(b, material, dy):
    shifted = np.interp(X - dy, X, material)
    raw = np.array(b.intensities) + np.where(abs(X) > 2.35, shifted, 0)
    return replace(b, intensities=tuple(raw.clip(0, 1)))


def evidence(seed, case):
    sign = 1 if seed % 2 else -1
    marks = dict.fromkeys(range(95), "small scratch")
    scratch = case in ("persistent scratch", "shared bias", "bad reference")
    scan = ZeroGapReview(survey=survey(seed), strict=True)
    original = []
    for b in bursts(seed, False, marks if case == "bad reference" else {}, direction=sign):
        material = pattern(seed, b.index) if case != "no texture" else np.zeros(2048)
        entry = imprint(b, material, 0)
        original.append((entry, scan.push(entry)))
    run = ZeroGapReview(scan=scan, strict=True)
    for b in bursts(seed, True, marks if scratch else {}, direction=sign):
        i = b.index
        motion = truth(i, True)[0] - truth(i, False)[0]
        if case == "shared bias":
            motion += sign * 0.008
        if case == "one side slips":
            motion = np.where(X > 0, motion + 0.012, motion)
        material = (
            pattern(seed + int(case == "decorrelated") * 5000, i)
            if case != "no texture"
            else np.zeros(2048)
        )
        follow = imprint(b, material, motion)
        current = run.push(follow)
        before, reference = original[i]
        outcome, error = check(before, follow, reference, current)
        if visible(i):
            wrong = bool(current.point and abs(current.point[0] - truth(i, True)[0]) > 0.004)
            yield outcome, error, int(current.point is not None), int(wrong)
    run.finish()


def texture():
    for seed in range(33000, 33016):
        for case in CASES:
            observations = list(evidence(seed, case))
            original = sum(r[2] for r in observations)
            wrong = sum(r[3] for r in observations)
            kept = [r for r in observations if r[0] == "consistent"]
            yield [
                seed,
                case,
                original,
                wrong,
                len(kept),
                sum(r[3] for r in kept),
                *(
                    sum(r[0] == k for r in observations)
                    for k in ("weak", "disagreement", "innovation", "missing")
                ),
                "HOLD",
            ]


def example(kind, i, follow=False):
    """Known synthetic stripe coordinates for independent replay scoring."""
    y, x = np.ogrid[:360, :640]
    center = 298 + i * 2
    z = 174 + i
    if follow:
        center += 6
        z -= 4
    if kind == "step":
        height = z + 0.04 * (x - center) + np.where(x < center, -16, 16)
    elif kind == "bend":
        height = z - 0.24 * abs(x - center)
    elif kind == "break":
        height = z + 0.04 * (x - center)
    else:
        raise ValueError("unknown feature")
    band = 180 * np.exp(-0.5 * ((y - height) / 4) ** 2)
    if kind == "break":
        band[:, abs(x.ravel() - center) < 10] = 0
    rng = np.random.default_rng(i + 100 * int(follow))
    image = (band + rng.normal(12, 3, band.shape)).clip(0, 255).astype(np.uint8)
    return image, center, z


def replay():
    for kind in ("step", "bend", "break"):
        for i in range(12):
            scan, x, y = example(kind, i)
            follow, _, _ = example(kind, i, True)
            ref = detect(scan)
            for case in ("shift", "blank", "large", "different"):
                image = {
                    "shift": follow,
                    "blank": np.zeros_like(scan),
                    "large": np.roll(follow, 40, axis=1),
                    "different": example("bend" if kind == "step" else "step", i, True)[0],
                }[case]
                current = detect(image)
                change = compare(ref, current)
                yield [
                    kind,
                    i,
                    case,
                    ref.feature if ref else "",
                    round(float(np.hypot(ref.x - x, ref.y - y)), 4) if ref else "",
                    current.feature if current else "",
                    int(change is not None),
                    round(float(np.hypot(change[0] - 6, change[1] + 4)), 4)
                    if change and case == "shift"
                    else "",
                    "HOLD",
                ]


def bounds():
    for mode, route in routes():
        for case in (
            "ordinary",
            "local",
            "near limit",
            "uniform",
            "understated",
            "shared error",
            "missing",
        ):
            file = io.StringIO()
            field = csv.writer(file)
            field.writerow(FIELDS)
            for i, key in enumerate(labels()):
                high = (
                    case == "uniform"
                    or (case == "local" and i == 156)
                    or (case == "near limit" and i == 186)
                )
                actual = 0.9 if high or (case in ("understated", "shared error") and i == 186) else 0
                measured = HEIGHTS[i] + (0 if case == "shared error" else actual) - 0.03
                field.writerow(
                    [
                        *key,
                        "" if case == "missing" and i == 186 else 0.9 if high else 0.1,
                        0.02,
                        measured,
                    ]
                )
            try:
                upper = parse(file.getvalue())
            except ValueError:
                yield [mode, case, "invalid evidence", 0, "", "", "", "HOLD"]
                continue
            result = evaluate(route, upper)
            audit = ""
            if result["strips"]:
                from tools.clearance_trial import minimum
                from tools.pass_clearance import fixtures, inspect_route, propose

                plan, _ = propose(route, upper, fixtures(), xy=0.3, z=0.06, during=True)
                actual = HEIGHTS.copy()
                if case in ("near limit", "shared error"):
                    actual[186] += 0.9
                elif case == "local":
                    actual[156] += 0.9
                audit = minimum(inspect_route(plan, actual, fixtures(), xy=0.3, z=0.06, during=True))[
                    "gap"
                ]
            yield [
                mode,
                case,
                result["result"],
                result["strips"],
                result.get("lift_mm", ""),
                result.get("min_gap_mm", ""),
                audit,
                "HOLD",
            ]


def generate(out):
    out.mkdir(exist_ok=True, parents=True)
    export(
        out,
        "replay",
        "feature index case reference error_px follow retained delta_error_px release",
        replay(),
    )
    export(
        out, "bounds", "mode case result strips lift_mm envelope_gap_mm audit_gap_mm release", bounds()
    )
    export(
        out,
        "texture",
        "seed case original wrong retained wrong_retained weak disagreement innovation missing release",
        texture(),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    generate(p.parse_args().out)
