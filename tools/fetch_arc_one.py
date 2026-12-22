"""Fetch pinned reference sources. No builds, device connections, or G-code execution."""

import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "hardware" / "arc_one" / "sources"
PINS = {
    "vishnu-ramasamy/arcResearch": (
        "6e87e99f68eec3e647680a003c3d60d1aa33c143",
        [
            "LICENSE",
            "arcOne/README.md",
            "arcOne/arcOneFullAssembly.STEP.zip",
            "arcOne/fullAssemblyCAD",
            "arcOne/repRapFiles",
        ],
    ),
    "Duet3D/Duet3-Mainboard-6HC": (
        "e19bf75ebb6a777963d69182e72e1b582f9c334d",
        ["LICENSE", "README.md", "Duet3_Mainboard_6HC_v1.02"],
    ),
    "Duet3D/RepRapFirmware": ("0690b443365cab95abfb03db182718df672b3c5c", []),
    "joshkaura/Robotics-Research": (
        "d7f525d8baf1b440f93126b8ea34fb955e338529",
        ["LICENSE", "README.md", "Sample_Data", "src/weldscan"],
    ),
}


def fetch(repo, commit, paths):
    dest = OUT / repo.split("/")[1]
    if dest.exists():
        if (dest / "SOURCE_REVISION").read_text().strip() != commit:
            raise SystemExit(f"Unrecognized local source in {dest}. Move it aside first.")
        return
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=tmp)

        git("init", "--bare", "--quiet")
        git("fetch", "--quiet", "--depth=1", f"https://github.com/{repo}.git", commit)
        if git("rev-parse", "FETCH_HEAD").decode().strip() != commit:
            raise RuntimeError(f"Unexpected revision for {repo}")
        git("archive", "--format=zip", "-o", "source.zip", commit, "--", *paths)
        stage = Path(tmp) / "source"
        with zipfile.ZipFile(Path(tmp) / "source.zip") as archive:
            archive.extractall(stage)
        (stage / "SOURCE_REVISION").write_text(commit + "\n")
        stage.rename(dest)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (revision, files) in PINS.items():
        print(f"{name} @ {revision}", flush=True)
        fetch(name, revision, files)
    with zipfile.ZipFile(OUT / "arcResearch/arcOne/arcOneFullAssembly.STEP.zip") as assembly:
        if assembly.testzip() is not None:
            raise RuntimeError("Bad STEP archive")
    for source, target in [
        ("arcResearch/arcOne/repRapFiles/config.g", "arc_one_config.g.txt"),
        ("Robotics-Research/src/weldscan/profiles.py", "_weldscan/profiles.py"),
        ("Robotics-Research/src/weldscan/model.py", "_weldscan/model.py"),
        ("Robotics-Research/src/weldscan/synthetic.py", "_weldscan/synthetic.py"),
    ]:
        if (OUT / source).read_bytes() != (ROOT / "openweld/tracking" / target).read_bytes():
            raise RuntimeError(f"Vendored file differs from {source}")
    print(f"Reference sources available in {OUT}")
