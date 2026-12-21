"""Reproduce the two recorded scan screens and flat-profile negative controls."""

import json
from collections import Counter
from pathlib import Path

import numpy as np

from openweld.tracking._weldscan.profiles import load_profiles
from openweld.tracking._weldscan.synthetic import make_profile
from openweld.tracking.detectors import locate

SAMPLES = Path(__file__).resolve().parents[1] / "hardware/arc_one/sources/Robotics-Research/Sample_Data"


def screen(profiles):
    rejected = Counter()
    accepted = 0
    for profile in profiles:
        try:
            locate(profile, "groove")
            accepted += 1
        except ValueError as exc:
            rejected[str(exc)] += 1
    return {"profiles": accepted + sum(rejected.values()), "accepted": accepted, "rejected": dict(rejected)}


def flat_profiles(severity):
    for seed in range(100):
        raw, _ = make_profile(
            np.random.default_rng(seed),
            severity=severity,
            geometry={"left": 600, "width": 850, "root": 1025, "depth": 0},
        )
        yield raw


if __name__ == "__main__":
    if not SAMPLES.is_dir():
        raise SystemExit("Run python tools/fetch_arc_one.py first.")
    results = {name: screen(load_profiles(SAMPLES / name)) for name in ("lds_scan1.csv", "lds_scan2.csv")}
    for level in range(3):
        results[f"no_groove_{level}"] = screen(flat_profiles(level))
    print(json.dumps(results, indent=2))
    if any(results[f"no_groove_{level}"]["accepted"] for level in range(3)):
        raise SystemExit("Flat-profile control failed")
