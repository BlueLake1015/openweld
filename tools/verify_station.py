"""Rebuild software evidence in fresh temporary directories without modifying the checkout reports."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import gzip
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.station_trial import OUT, ROOT


def same_geometry(left, right):
    """Allow only sub-picometre float variation across BLAS implementations."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(
            same_geometry(value, right[k]) for k, value in left.items()
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            same_geometry(x, y) for x, y in zip(left, right, strict=True)
        )
    if isinstance(left, float):
        return abs(left - right) <= 1e-12
    return left == right


def same_replay(left, right):
    """Compare only the embedded JSON numerically. Require the exact HTML template."""
    prefix, suffix = (ROOT / "tools/replay.html").read_bytes().split(b"__PAYLOAD__")
    if not all(page.startswith(prefix) and page.endswith(suffix) for page in (left, right)):
        return False
    return same_geometry(*(json.loads(page[len(prefix) : -len(suffix)]) for page in (left, right)))


def verify(full=False):
    checks = []

    def execute(*args):
        env = os.environ.copy()
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env["PATH"]
        subprocess.run(args, cwd=ROOT, check=True, env=env)

    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)

        def run(tool, outputs, files=OUT):
            dest = folder / tool
            dest.mkdir()
            execute(sys.executable, "-m", "tools." + tool, "--out", dest)
            for filename in outputs:
                left, right = (dest / filename).read_bytes(), (files / filename).read_bytes()
                if filename.endswith(".gz"):
                    left, right = gzip.decompress(left), gzip.decompress(right)
                if filename == "replay.html":
                    equal = same_replay(left, right)
                else:
                    equal = left == right or (
                        filename in {"curve-review.json", "path.json", "curve.json.gz", "fiducials.json"}
                        and same_geometry(json.loads(left), json.loads(right))
                    )
                if not equal:
                    raise ValueError(f"{filename} differs from recorded evidence")
                checks.append(filename)

        execute("bash", "tools/build_station.sh")
        execute(sys.executable, "-m", "tools.check_electrical")
        run("registration_trial", ["scan.jsonl.gz", "follow.jsonl.gz"], OUT / "brackets")
        run("station_trial", ["stream.json", "stream.csv"])
        run("commission_review", ["commission.json", "evidence-template.csv"])
        run("spatial_trial", ["curve-review.json", "curve.json.gz", "fiducials.json"])
        digital = OUT.parent / "digital"
        run("digital_trial", ["path.json"], digital)
        run("material_review", ["equipment.csv", "components.csv", "cost.json"], digital)
        moving = OUT.parent / "moving"
        run("buildup", ["clearance.json", "strips.csv"], moving)
        run("moving_page", ["inspect.html"], moving)
        validation = OUT.parent / "validation"
        run("joint_study", ["joint.csv", "visibility.csv", "distortion.csv"], validation)
        run("burst_recorder", ["scan.owlat2", "follow.owlat2", "capture.csv"], validation)
        run(
            "release64",
            ["materials.csv", "quotes.csv", "estimate.json", "phases.csv", "fmea.csv", "acceptance.csv"],
            OUT.parent / "review",
        )
        run(
            "cabinet_study",
            ["loads.csv", "branches.csv", "pads.csv", "swaps.csv", "faults.csv", "thermal.csv"],
            ROOT / "hardware/arc_one/cell/CAB3",
        )
        run(
            "vendor_review",
            [
                "clock.csv",
                "motion.csv",
                "optics.csv",
                "selection.csv",
                "independent.csv",
                "intake.json",
                "alias.csv",
            ],
            OUT.parent / "vendor",
        )
        run(
            "edge_trial",
            [
                "summary.json",
                "comparison.csv",
                "backlog.csv",
                "sustained.csv",
                "staggered.csv",
                "faults.csv",
                "scan.owlat3",
                "follow.owlat3",
                "inspect.html",
            ],
            OUT.parent / "encoder",
        )
        product = OUT.parent / "product"
        run("product_materials", ["takeoff.csv", "placements.csv"], product)
        run("access_review", ["doors.csv", "service.csv", "vibration.csv"], product)
        run("product_page", ["dashboard.html"], product)
        intake = OUT.parent / "intake"
        run(
            "batch23",
            [
                "intake.json",
                "phases.csv",
                "motion.csv",
                "plc.json",
                "blank/request.json",
                "blank/independent.csv",
                "blank/quotes.csv",
                "blank/states.csv",
                "blank/lead.csv",
            ],
            intake,
        )
        commissioning = OUT.parent / "commissioning"
        run("commission_page", ["review.html"], commissioning)
        run(
            "commission_pack",
            [
                "phases.csv",
                "acceptance.json",
                "blank/acceptance.csv",
                "blank/reference.csv",
                "blank/observed.csv",
                "blank/continuity.csv",
            ],
            commissioning,
        )
        if full:
            run(
                "datum_trial",
                [
                    "correction.csv",
                    "faults.csv",
                    "repeated.csv",
                    "scan.jsonl.gz",
                    "follow.jsonl.gz",
                    "review.html",
                ],
                OUT.parent / "datum",
            )
            run(
                "sync_trial",
                [
                    "comparison.csv",
                    "example.csv",
                    "example.owlat3f",
                    "stress.csv",
                    "clock.csv",
                    "service.csv",
                    "review.html",
                ],
                OUT.parent / "synchronization",
            )
            run(
                "zero_gap_trial",
                [
                    "comparison.csv",
                    "stress.csv",
                    "controller.csv",
                    "tracking.csv",
                    "held_out.csv",
                    "review.html",
                ],
                OUT.parent / "zero_gap",
            )
            run(
                "clearance_trial",
                [
                    "cases.csv",
                    "paths.csv",
                    "tolerance.csv",
                    "sweep.csv",
                    "clamps.csv",
                    "summary.json",
                    "review.html",
                ],
                OUT.parent / "clearance",
            )
            run(
                "paired_trial",
                [
                    "motion.csv",
                    "joints.csv",
                    "faults.csv",
                    "orientation.csv",
                    "contrast.csv",
                    "timing.csv",
                    "scan.jsonl.gz",
                    "follow.jsonl.gz",
                    "scan.owlat3f",
                    "follow.owlat3f",
                    "drift.json",
                    "report.json",
                    "review.html",
                ],
                OUT.parent / "paired",
            )
            run("trace_trial", ["timing.csv", "ambiguous.owtrace", "done.owtrace"], commissioning)
            run(
                "bias_trial",
                [
                    "bias.csv",
                    "profiles.csv",
                    "offline-observed.csv",
                    "offline-reference.csv",
                    "online-observed.csv",
                    "online-reference.csv",
                ],
                commissioning,
            )
            run(
                "rehearse",
                [
                    "clearance.csv",
                    "leads.csv",
                    "switches.csv",
                    "stops.csv",
                    "continuity.csv",
                    "repeated.csv",
                ],
                commissioning,
            )
            run(
                "field_trial",
                [
                    "matrix.csv",
                    "field.json",
                    "controller.csv",
                    "drift.csv",
                    "scan.jsonl.gz",
                    "follow.jsonl.gz",
                    "scan.owlat3f",
                    "follow.owlat3f",
                ],
                intake,
            )
            run(
                "residual_trial",
                ["residual.csv", "contrast.csv", "trapezoid.csv", "endurance.csv", "bow.csv"],
                product,
            )
            run(
                "product_audit",
                [
                    "travel.csv",
                    "boards.csv",
                    "channels.csv",
                    "diagnostics.csv",
                    "supply.csv",
                    "signals.csv",
                    "async.csv",
                ],
                product,
            )
            run("transport_trial", ["transport.csv"], product)
            run("coupled", ["coupled.json"], validation)
            run("moving_trial", ["scan.jsonl.gz", "follow.jsonl.gz", "motion.csv", "runs.json"], moving)
            run("variable_trial", ["controller.json", "trace.csv"], digital)
            run(
                "dry_acceptance",
                ["matrix.csv", "report.json", "replay.html"],
                OUT.parent / "integration",
            )
            execute(sys.executable, "-m", "tools.endurance", "--out", folder / "endurance.json")
            if json.loads((folder / "endurance.json").read_text()) != json.loads(
                (OUT / "endurance.json").read_text()
            ):
                raise ValueError("endurance regression")
            checks.append("endurance.json")
            run(
                "production",
                [
                    "post.csv",
                    "thermal.csv",
                    "fasteners.csv",
                    "components.csv",
                    "materials.csv",
                    "watch.csv",
                    "signal.csv",
                ],
                OUT.parent / "production",
            )
            run("adaptive_trial", ["motion.csv", "rotary.csv", "layers.csv"], OUT.parent / "adaptive")
            run("robust_trial", ["exposures.csv", "gain.csv"], OUT.parent / "adaptive")
            run(
                "sourcing",
                [
                    "requests.csv",
                    "drives.csv",
                    "replacement.csv",
                    "status.json",
                    "curve.csv",
                    "rails.csv",
                ],
                OUT.parent / "sourcing",
            )
            run("production_page", ["review.html"], OUT.parent / "production")
            run(
                "control_trial",
                ["motion.csv", "clearance.csv", "optical.csv", "timing.csv"],
                OUT.parent / "control",
            )
            run(
                "frame_trial",
                ["modes.csv", "members.csv", "tolerances.csv", "rotation.csv"],
                OUT.parent / "mechanics",
            )
            run(
                "electronics_trial",
                ["budget.csv", "response.csv", "assembly.csv"],
                OUT.parent / "electronics",
            )
            run("twin_trial", ["cases.csv", "trace.csv", "review.html"], OUT.parent / "twin")
            run("reservation_trial", ["burst.csv", "sections.csv"], OUT.parent / "reservations")
            run(
                "envelope_trial",
                ["clearance.csv", "fit.csv", "delay.csv", "cooling.csv"],
                OUT.parent / "reservations",
            )
            run("evidence_trial", ["texture.csv", "replay.csv", "bounds.csv"], OUT.parent / "evidence")
            execute(sys.executable, "-m", "pytest")
        else:
            execute(
                sys.executable,
                "-m",
                "pytest",
                "tests/test_station.py",
                "tests/test_travel.py",
                "tests/test_digital.py",
                "tests/test_extension.py",
                "tests/test_variable.py",
                "tests/test_release.py",
                "tests/test_moving.py",
                "tests/test_moving_trial.py",
                "tests/test_buildup.py",
                "tests/test_review64.py",
                "tests/test_vendor.py",
                "tests/test_edge.py",
                "tests/test_product.py",
                "tests/test_batch23.py",
                "tests/test_batch24.py",
                "tests/test_datum.py",
                "tests/test_synchronization.py",
                "tests/test_zero_gap.py",
                "tests/test_clearance.py",
                "tests/test_paired.py",
                "tests/test_production.py",
                "tests/test_adaptive.py",
                "tests/test_sourcing.py",
                "tests/test_integrated.py",
                "tests/test_reservations.py",
                "tests/test_evidence.py",
            )
    return {"machine_release": False, "simulation_only": True, "reproduced": checks}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--full", action="store_true")
    print(json.dumps(verify(p.parse_args().full), indent=2))
