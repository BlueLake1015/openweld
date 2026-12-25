"""Install a versioned offline review dashboard using only the Python standard library."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[1] / "docs/results"
PAGES = {
    "index.html": "twin/review.html",
    "evidence.html": "evidence/review.html",
    "engineering.html": "production/review.html",
    "tracking.html": "paired/review.html",
    "clearance.html": "clearance/review.html",
    "cases.csv": "twin/cases.csv",
    "alarms.csv": "twin/trace.csv",
}


def manifest():
    return {
        "machine_release": False,
        "simulation_only": True,
        "files": {
            name: hashlib.sha256((RESULTS / src).read_bytes()).hexdigest() for name, src in PAGES.items()
        },
    }


def version(folder):
    expected = manifest()
    if (
        folder.is_symlink()
        or not folder.is_dir()
        or {p.name for p in folder.iterdir()} != set(PAGES) | {"manifest.json"}
    ):
        raise ValueError("unexpected review inventory")
    for p in folder.iterdir():
        if p.is_symlink() or not p.is_file():
            raise ValueError("unexpected link")
    if json.loads((folder / "manifest.json").read_text()) != expected:
        raise ValueError("incorrect manifest")
    for name, digest in expected["files"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError("changed review file")
    return expected["files"]["index.html"]


def install(root):
    root.mkdir(exist_ok=True, parents=True)
    expected = manifest()
    target = root / hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()[:16]
    if not os.path.lexists(target):
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            stage = Path(tmp) / "stage"
            stage.mkdir()
            for name, src in PAGES.items():
                (stage / name).write_bytes((RESULTS / src).read_bytes())
            (stage / "manifest.json").write_text(json.dumps(expected, indent=2) + "\n")
            version(stage)
            stage.rename(target)
    version(target)
    return target


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--install", type=Path)
    mode.add_argument("--check", type=Path)
    args = p.parse_args()
    folder = install(args.install) if args.install else args.check
    print(
        json.dumps(
            {"open": str(folder / "index.html"), "verified": version(folder), "machine_release": False}
        )
    )
