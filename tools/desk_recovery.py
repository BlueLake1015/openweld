"""Private, local snapshot and restore rehearsal. Only use trusted OpenWeld desk files."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from tools.desk_copy import duplicate
from tools.desk_report import report

LIMIT = 512 * 1024 * 1024


def manifest(path):
    if not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("snapshot size")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        return {"format": "openweld.desk.1", "sha256": digest, "review": report(db)}


def verify(archive, target):
    with ZipFile(archive) as z:
        if z.namelist() != ["jobs.sqlite", "review.json"] or any(
            i.file_size > LIMIT for i in z.infolist()
        ):
            raise ValueError("unexpected recovery archive")
        with target.open("xb") as f:
            f.write(z.read("jobs.sqlite"))
        target.chmod(0o600)
        expected = z.read("review.json")
    actual = manifest(target)
    if json.dumps(actual, sort_keys=True, allow_nan=False).encode() != expected:
        raise ValueError("changed snapshot or run history")
    return {"sha256": actual["sha256"], "counts": actual["review"]["counts"], "machine_release": False}


def recover(action, source, destination=None):
    if action not in ("backup", "verify", "restore") or (action == "verify") != (destination is None):
        raise ValueError("use a new destination for backup or restore only")
    with tempfile.TemporaryDirectory(dir=destination.parent if destination else None) as d:
        db = Path(d) / "jobs.sqlite"
        if action == "backup":
            duplicate(source, db)
            artifact = Path(d) / "snapshot.zip"
            with ZipFile(artifact, "x", ZIP_DEFLATED) as z:
                z.write(db, db.name)
                z.writestr("review.json", json.dumps(manifest(db), sort_keys=True, allow_nan=False))
            artifact.chmod(0o600)
            result = verify(artifact, Path(d) / "rehearsal.sqlite")
        else:
            result = verify(source, db)
            artifact = db
            if destination and any(
                os.path.lexists(str(destination) + suffix) for suffix in ("-wal", "-shm", "-journal")
            ):
                raise ValueError("existing SQLite sidecar")
        if destination:
            os.link(artifact, destination)
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("backup", "verify", "restore"))
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path, nargs="?")
    args = p.parse_args()
    print(json.dumps(recover(args.action, args.source, args.destination), indent=2))
