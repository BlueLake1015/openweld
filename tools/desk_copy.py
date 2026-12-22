"""Create or restore an OpenWeld desk snapshot into a new file without overwriting."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def inspect(db):
    if (
        db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        or db.execute("PRAGMA foreign_key_check").fetchall()
    ):
        raise ValueError("database integrity")
    expected = {
        "recipes": "id name rev author content digest reviewer created",
        "runs": "id recipe part operator scenario status detail created",
        "history": "id who action detail created",
    }
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables != set(expected):
        raise ValueError("unexpected database")
    summary = {}
    for table, names in expected.items():
        fields = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
        if fields != names.split():
            raise ValueError("incompatible columns")
        summary[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    for content, digest in db.execute("SELECT content,digest FROM recipes"):
        if (
            hashlib.sha256(content.encode()).hexdigest() != digest
            or json.loads(content).get("machine_release") is not False
        ):
            raise ValueError("recipe mismatch")
    return summary


def duplicate(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        path = Path(tmp) / "snapshot.sqlite"
        with (
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
            closing(sqlite3.connect(path)) as dst,
        ):
            src.execute("BEGIN")
            original = inspect(src)
            src.backup(dst)
            if inspect(dst) != original:
                raise ValueError("record counts changed")
        path.chmod(0o600)
        # Atomic publication on this filesystem. Never replace a live database.
        os.link(path, destination)
    return {"counts": original, "machine_release": False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    a = p.parse_args()
    print(json.dumps(duplicate(a.source, a.destination), indent=2))
