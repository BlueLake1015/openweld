"""Download the original Arc One model, at a fixed version. Nothing is built or run."""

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
    print(f"Reference sources available in {OUT}")
