"""Find KiCad. Drawing works with KiCad 7. The rule checks need the command line of KiCad 8 or later."""

# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def kicad_cli(checks: bool = False) -> tuple[list[str], dict]:
    """Command and environment. Set OPENWELD_KICAD_CLI to a newer kicad-cli if the system one is too old."""
    config = ROOT / "build/kicad"  # keeps KiCad from writing settings into the home folder
    config.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "KICAD_CONFIG_HOME": str(config)}
    path = env.get("OPENWELD_KICAD_CLI") if checks else None
    if path:
        lib = Path(path).resolve().parents[1] / "lib/x86_64-linux-gnu"
        if lib.is_dir() and str(lib) != "/usr/lib/x86_64-linux-gnu":  # an unpacked copy, not installed
            env["LD_LIBRARY_PATH"] = f"{lib}:{lib / 'kicad'}"
        return [path], env
    found = shutil.which("kicad-cli")
    if not found:
        raise SystemExit("ERROR: kicad-cli not found. Install KiCad.")
    return [found], env


def run(*args, checks: bool = False) -> subprocess.CompletedProcess:
    cmd, env = kicad_cli(checks)
    return subprocess.run([*cmd, *map(str, args)], env=env, capture_output=True, text=True)
