"""Portable station source kit for the online dependency bootstrap."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from tools.pilot_cabinet import ROOT


def verify(destination, rev, files):
    """Check exact membership, revision, archive content and the manifest against this checkout."""
    with ZipFile(destination) as z:
        names = ["openweld/" + f for f in sorted(files)]
        if z.namelist() != [*names, "openweld/REVISION.txt", "openweld/TRACKED.sha256"]:
            raise ValueError("unexpected source inventory")
        if z.read("openweld/REVISION.txt").decode() != rev + "\n":
            raise ValueError("revision mismatch")
        expected = []
        for path in sorted(files):
            data = z.read("openweld/" + path)
            if data != (ROOT / path).read_bytes():
                raise ValueError("source changed during export")
            expected.append(f"{hashlib.sha256(data).hexdigest()}  {path}\n")
        if z.read("openweld/TRACKED.sha256").decode() != "".join(expected):
            raise ValueError("source manifest mismatch")


def build(destination):
    tracks = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().rstrip("\0").split("\0")
    )
    rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("build from a clean checkout")
    # The complete test suite relies on mechanical and electrical references.
    files = tracks
    with ZipFile(destination, "x", ZIP_DEFLATED) as z:
        sums = []
        for name in sorted(files):
            data = (ROOT / name).read_bytes()
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
            z.writestr("openweld/" + name, data)
        z.writestr("openweld/REVISION.txt", rev + "\n")
        z.writestr("openweld/TRACKED.sha256", "".join(sums))
    verify(destination, rev, files)
    return rev, len(files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    print(build(p.parse_args().destination))
