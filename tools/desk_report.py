"""Read-only local simulation report and administrator's copy migration."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import os
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from tools.desk_copy import duplicate, inspect
from tools.workflow import policy_identity


def report(db):
    counts = inspect(db)
    by_part = Counter()
    alarms = []
    by_mode = Counter()
    rows = db.execute("""SELECT runs.id,part,operator,scenario,status,detail,name,rev,author,content,digest
                       FROM runs JOIN recipes ON runs.recipe=recipes.id ORDER BY runs.id""")
    for run, part, operator, case, status, detail, name, rev, author, content, digest in rows:
        result = json.loads(detail)
        reviewer = result.get("reviewed_by")
        if (
            result.get("revision_digest") != digest
            or not reviewer
            or len({author, reviewer, operator}) != 3
            or status not in ("completed", "latched", "rejected")
            or result.get("machine_release", False) is not False
        ):
            raise ValueError(f"run {run} has inconsistent provenance")
        by_part[part] += 1
        by_mode[json.loads(content)["mode"]] += 1
        if status != "completed":
            alarms.append(
                {
                    "id": run,
                    "job": name,
                    "rev": rev,
                    "part": part,
                    "case": case,
                    "status": status,
                    "reason": result.get("reason")
                    or result.get("rejection")
                    or str(result.get("fault", result.get("plc_fault", case))),
                }
            )
    if sum(by_part.values()) != counts["runs"]:
        raise ValueError("unlinked run")
    return {
        "simulation_only": True,
        "machine_release": False,
        "counts": counts,
        "workpieces": dict(by_part),
        "modes": dict(by_mode),
        "completed": counts["runs"] - len(alarms),
        "alarms": alarms,
    }


def archive(source, destination, policy):
    """Upgrade a verified copy, keeping the previous database available for rollback."""
    login, role = policy_identity(policy)
    if role != "administrator":
        raise PermissionError("administrator required")
    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        target = Path(tmp) / "copy.db"
        duplicate(source, target)
        with closing(sqlite3.connect(target)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] != 0:
                raise ValueError("expected version zero")
            before = report(db)
            db.executescript("""BEGIN IMMEDIATE;
                CREATE INDEX runs_by_part ON runs(part,recipe,id);
                CREATE INDEX alarms_by_status ON runs(status,id);
                CREATE INDEX history_by_user ON history(who,id);
                PRAGMA user_version=1;
                COMMIT;""")
            if before != report(db):
                raise ValueError("migration changed report")
        if policy_identity(policy) != (login, role):
            raise PermissionError("policy changed")
        os.link(target, destination)
    return before


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--upgrade-copy", type=Path)
    p.add_argument("--roles", type=Path)
    a = p.parse_args()
    if a.upgrade_copy:
        if not a.roles:
            p.error("provide --roles to migrate a copy")
        result = archive(a.source, a.upgrade_copy, a.roles)
    else:
        with closing(sqlite3.connect(a.source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            result = report(db)
    print(json.dumps(result, indent=2, allow_nan=False))
