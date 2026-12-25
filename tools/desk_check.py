"""Check an installed review workspace in memory without opening machine interfaces."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path

from tools.desk_report import report
from tools.product_audit import ROOT
from tools.workflow import COUPLED, Desk, policy_identity


def check(policy=None):
    identity = policy_identity(policy) if policy else ("demo", "temporary")
    files = {}
    for name in (
        "build/motion/stream",
        "build/process/peer",
        "docs/results/product/dashboard.html",
        "docs/results/production/review.html",
        "docs/results/twin/review.html",
        "docs/results/station/fiducials.json",
    ):
        with (ROOT / name).open("rb") as f:
            files[name] = hashlib.file_digest(f, "sha256").hexdigest()
    fit = json.loads((ROOT / "docs/results/station/fiducials.json").read_text())
    desk = Desk(":memory:", "demo-author", "designer")
    with closing(desk.db):
        rid = desk.save("startup", COUPLED, 427, 41, False, [], fit)
        desk.user, desk.role = "demo-reviewer", "reviewer"
        desk.approve(rid)
        desk.user, desk.role = "demo-operator", "operator"
        for case, expected in [("normal", "completed"), ("late", "latched")]:
            _, status, result = desk.execute(rid, "STARTUP", case)
            if status != expected or result.get("fault") != (0 if case == "normal" else 3):
                raise ValueError(f"check failed for {case} with {result.get('reason', status)}")
        return {"review_identity": identity, "local_files": files, "temporary_demo": report(desk.db)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--roles", type=Path)
    print(json.dumps(check(p.parse_args().roles), indent=2))
