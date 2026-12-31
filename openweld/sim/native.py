"""Build the C and C++ parts of the simulation on first use."""

# SPDX-License-Identifier: Apache-2.0
import fcntl
import os
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LCNC, FW = "third_party/linuxcnc", "firmware/weld_supervisor"
TARGETS = {
    # name: (compiler, sources, include folders, headers)
    "gantry": (
        ["cc", "-std=c11"],
        ["motion/sim/gantry.c", f"{LCNC}/simple_tp.c"],
        ["motion/sim/shim", "motion/components", LCNC],
        ["motion/components/ow_seam.h", f"{LCNC}/axis.c"],
    ),
    "supervisor": (
        ["c++", "-std=c++17"],
        [f"{FW}/test/wis_host_sim.cpp", f"{FW}/src/wis_core.cpp"],
        [],
        [f"{FW}/src/wis_core.h", f"{FW}/src/wis_analog.h"],
    ),
}


@lru_cache
def binary(name: str) -> Path:
    compiler, sources, include, headers = TARGETS[name]
    if not (ROOT / sources[0]).exists():
        raise RuntimeError("the simulation needs a source checkout of OpenWeld")
    folder = ROOT / "build/sim"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / name
    newest = max((ROOT / f).stat().st_mtime for f in sources + headers)
    with (folder / f".{name}.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # tests may run in parallel
        if not out.exists() or out.stat().st_mtime < newest:
            part = folder / f".{name}.{os.getpid()}"
            args = [*compiler, "-O2", *(f"-I{i}" for i in include), *sources, "-lm", "-o", str(part)]
            subprocess.run(args, cwd=ROOT, check=True)
            part.replace(out)
    return out
