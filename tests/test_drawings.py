# SPDX-License-Identifier: Apache-2.0
from contextlib import closing
from zipfile import ZipFile

import cadquery as cq
import pytest

from cad.arc_one.inspection import PARTS, holes
from cad.arc_one.prism import envelope, volume
from tools.desk_recovery import recover
from tools.pilot_cabinet import ROOT, read
from tools.workflow import Desk

CAD = ROOT / "cad/arc_one/conversion"


def test_prism():
    prism = envelope(cq.Solid.makeBox(20, 10, 5), 0, 100)
    assert volume(prism.intersect(cq.Solid.makeBox(5, 2, 2, (70, 10, 0)))) == 0
    assert volume(prism.intersect(cq.Solid.makeBox(5, 2, 2, (70, 9.98, 0)))) == 0.2
    rows = read(CAD.parent / "m92/prisms.csv")
    assert len(rows) == len({(r["rail_or_screw"], r["slider"]) for r in rows}) == 64
    for r in rows:
        assert float(r["common_mm3"]) == float(r["gap_mm"]) == 0
        assert any(float(r[k]) > 0 for k in r if k.endswith("_mm3"))
        assert r["release"] == "HOLD"


@pytest.mark.parametrize("part,count", list(zip([p[0] for p in PARTS], [12, 5, 9, 1, 1], strict=True)))
def test_drawings(part, count):
    obj = cq.importers.importStep(str(CAD / (part + ".step"))).val()
    data = list(holes(obj, part))
    assert len(data) == count
    assert [list(map(str, r)) for r in data] == [
        list(r.values()) for r in read(CAD / "inspection/bores.csv") if r["part"] == part
    ]


@pytest.fixture
def snapshot(tmp_path):
    src = tmp_path / "jobs.db"
    desk = Desk(src, "first", "designer")
    dest = tmp_path / "copy.zip"
    with closing(desk.db):
        desk.save("trial", "groove", 14, 73, False, [])
        before = recover("backup", src, dest)
        assert before["counts"]["recipes"] == 1
    assert before == recover("verify", dest)
    return dest


def test_restore(snapshot, tmp_path):
    restored = tmp_path / "copy.db"
    result = recover("restore", snapshot, restored)
    assert result == recover("verify", snapshot)
    assert restored.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        recover("restore", snapshot, restored)
    with pytest.raises(FileExistsError):
        recover("backup", restored, snapshot)


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_sidecar(snapshot, tmp_path, suffix):
    (tmp_path / ("out.db" + suffix)).touch()
    with pytest.raises(ValueError, match="sidecar"):
        recover("restore", snapshot, tmp_path / "out.db")


def test_altered_archive(snapshot, tmp_path):
    with ZipFile(snapshot) as z, ZipFile(tmp_path / "damaged.zip", "x") as copy:
        copy.writestr("jobs.sqlite", z.read("jobs.sqlite"))
        copy.writestr("review.json", "{}")
    with pytest.raises(ValueError, match="changed snapshot"):
        recover("restore", tmp_path / "damaged.zip", tmp_path / "out.db")
    assert not (tmp_path / "out.db").exists()


def test_release_guard(tmp_path):
    import hashlib

    from tools.review_bundle import ROOT, verify

    filename = "README.md"
    content = (ROOT / filename).read_bytes()
    target = tmp_path / "test.zip"
    with ZipFile(target, "x") as z:
        z.writestr("openweld/" + filename, content)
        z.writestr("openweld/REVISION.txt", "123\n")
        z.writestr("openweld/TRACKED.sha256", f"{hashlib.sha256(content).hexdigest()}  {filename}\n")
    verify(target, "123", [filename])
    with pytest.raises(ValueError, match="revision"):
        verify(target, "124", [filename])
    with ZipFile(target, "a") as z:
        z.writestr("extra", "")
    with pytest.raises(ValueError, match="inventory"):
        verify(target, "123", [filename])
