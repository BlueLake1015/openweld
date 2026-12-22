import json
import sqlite3
from contextlib import closing
from datetime import date

import pytest

from tools.desk_copy import duplicate
from tools.material_review import OUT, costs, details, equipment
from tools.pilot_cabinet import ROOT, read
from tools.release_review import estimate
from tools.workflow import VARIABLE, Desk


def test_matrix():
    rows = read(OUT / "coverage.csv")
    assert [int(r["phase"]) for r in rows] == list(range(13, 25))
    assert {p for r in rows for p in r["priorities"].split()} == {
        r["id"] for r in read(OUT.parent / "priorities.csv")
    }
    for r in rows:
        assert r["open"] and (ROOT / r["test"]).is_file() and (ROOT / r["evidence"]).is_file()
    holds = read(ROOT / "hardware/arc_one/pilot/validation.csv")
    assert len(holds) == 17 and all(r["status"] in ("HOLD", "OPEN") for r in holds)


def test_materials():
    rows = equipment()
    assert len(rows) == 86 and rows == read(OUT / "equipment.csv")
    assert len(details()) == 87 and details() == read(OUT / "components.csv")
    assert all(int(r["fit_quantity"]) == 0 for r in details() if r["status"] == "DNP")
    for candidate in read(OUT / "sourcing.csv"):
        assert any(
            p["board"] == candidate["design"]
            and p["footprint"] == candidate["footprint"]
            and p["description"] == candidate["value"]
            and int(p["fit_quantity"]) > 0
            for p in details()
        )
    calculated = costs(rows)
    assert calculated["complete_cell_cost"] is None
    assert sum(r["unpriced"] for r in calculated["catalog_net_eur_by_scope"].values()) == 78
    assert json.loads(json.dumps(calculated, default=str)) == json.loads((OUT / "cost.json").read_text())


def test_quotation():
    rows = equipment()
    rows[-1].update(
        supplier="simulation", quote_ref="demo", net_eur_each="5.25", valid_until="2026-12-22"
    )
    assert estimate(rows, date(2026, 12, 22), equipment())["quoted_net_eur_by_scope"] == {
        "bench": "10.50"
    }
    assert estimate(rows, date(2026, 12, 23), equipment())["expired"] == ["OW-B22"]
    rows[-1]["qty"] = "1"
    with pytest.raises(ValueError):
        estimate(rows, date.today(), equipment())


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


def test_replay_template():
    from tools.verify_station import same_replay

    page = (ROOT / "tools/replay.html").read_bytes().replace(b"__PAYLOAD__", b'{"x":0.1,"fault":0}')
    assert same_replay(page, page.replace(b'"x":0.1', b'"x":0.10000000000001'))
    assert not same_replay(page, page.replace(b'"fault":0', b'"fault":1'))
    assert not same_replay(page, page + b" ")
