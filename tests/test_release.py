import sqlite3
from contextlib import closing

import pytest

from tools.desk_copy import duplicate
from tools.pilot_cabinet import ROOT
from tools.workflow import VARIABLE, Desk


def test_recovery(tmp_path):
    src, bak, restore = [tmp_path / p for p in ("db", "snapshot", "restore")]
    desk = Desk(src, "one", "designer")
    with closing(desk.db):
        rid = desk.save("recovery", VARIABLE, 42, 1, False, [])
        desk.user, desk.role = "two", "reviewer"
        desk.approve(rid)
        desk.user, desk.role = "three", "operator"
        desk.service("test record")
        before = desk.snapshot()
        assert duplicate(src, bak)["counts"] == {"recipes": 1, "history": 3, "runs": 0}
        desk.service("after snapshot")
        with pytest.raises(FileExistsError):
            duplicate(src, bak)
        duplicate(bak, restore)
        copy = Desk(restore, "observer", "observer")
        with closing(copy.db):
            assert copy.snapshot() == before
        desk.db.execute("UPDATE recipes SET content='{}'")
        desk.db.commit()
        with pytest.raises(ValueError, match="recipe mismatch"):
            duplicate(src, tmp_path / "broken")
        assert not (tmp_path / "broken").exists()


def test_other_database(tmp_path):
    f = tmp_path / "other"
    with closing(sqlite3.connect(f)) as db:
        db.execute("CREATE TABLE unrelated(n INTEGER)")
    with pytest.raises(ValueError):
        duplicate(f, tmp_path / "rejected")


def test_geometry_comparison():
    from tools.verify_station import same_geometry

    assert same_geometry({"p": [0.1]}, {"p": [0.1 + 1e-14]})
    for other in ({"p": [0.1 + 1e-10]}, {"p": [0.1, 0.2]}, {"q": [0.1]}, {"p": [float("nan")]}):
        assert not same_geometry({"p": [0.1]}, other)
    assert not same_geometry({"release": False}, {"release": 0})
