"""Portable station source kit for the online dependency bootstrap."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from tools.pilot_cabinet import ROOT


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
    return rev, len(files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    print(build(p.parse_args().destination))
