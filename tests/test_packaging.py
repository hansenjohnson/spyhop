"""0.108 (code review C2): survey packages and backups are made from a snapshot taken at one moment, each file is
hashed from the bytes written, the finished zip is checked, and table saves use temporary files of their own."""
from __future__ import annotations

import asyncio
import threading
import zipfile

import pytest

from spyhop.recorder import Recorder, ValueErrorMsg
from spyhop.store import atomic_write_csv, csv_bytes
from test_core import read_csv, rec  # noqa: F401  (the fixture)


def test_edits_while_packaging_dont_damage_the_package(rec, tmp_path):  # noqa: F811
    """A sighting added between the snapshot and the writing (the worker's time) isn't in the package, and the
    package opens cleanly: before 0.108 the hashes came from one read of the files and the zip from another."""
    rec.new_row("sightings", {"Species": "Humpback whale"})
    snap = rec.package_snapshot()
    rec.new_row("sightings", {"Species": "Fin whale"})            # saved to disk at once, after the snapshot
    rec.tables["sightings"].rows[0]["Species"] = "Minke whale"     # and a change to the live rows
    p = rec.write_package(snap)
    other = Recorder(tmp_path / "other")
    other.open_package(p.read_bytes())
    assert [r["Species"] for r in other.tables["sightings"].rows] == ["Humpback whale"]
    assert len(rec.tables["sightings"].rows) == 2                   # the open survey keeps both


def test_package_reads_large_files_up_to_their_length_at_the_snapshot(rec, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Recorder, "PACKAGE_SMALL", 0)               # every file not a table is read in the worker
    rec.new_row("sightings", {"Species": "Humpback whale"})
    snap = rec.package_snapshot()
    big = [what[0] for rel, kind, what in snap["items"] if kind == "file"]
    assert big
    for f in big:                                                    # the files grow meanwhile (track, logs)
        with open(f, "ab") as fh:
            fh.write(b"more\n")
    p = rec.write_package(snap)
    assert rec.check_package_file(p) == ""
    Recorder(tmp_path / "other").open_package(p.read_bytes())       # opens: every checksum matches


def test_a_package_that_fails_its_check_is_removed(rec, monkeypatch):  # noqa: F811
    monkeypatch.setattr(Recorder, "check_package_file", lambda self, path: "Test_sightings.csv doesn't match its checksum")
    snap = rec.package_snapshot()
    with pytest.raises(ValueErrorMsg, match="failed its check"):
        rec.write_package(snap)
    exports = rec.cfg.export_dir
    assert not any(exports.glob("*.zip")) and not any(exports.glob("*.tmp"))


def test_check_package_file_finds_damage(rec, tmp_path):  # noqa: F811
    rec.new_row("sightings", {"Species": "Humpback whale"})
    p = rec.save_package()
    assert rec.check_package_file(p) == ""
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(p) as src, zipfile.ZipFile(bad, "w") as z:
        for n in src.namelist():
            b = src.read(n)
            z.writestr(n, b.replace(b"Humpback", b"Humpbock") if n.endswith("_sightings.csv") else b)
    assert "checksum" in rec.check_package_file(bad)
    bad.write_bytes(b"not a zip")
    assert "can't be read" in rec.check_package_file(bad)


def test_failed_backup_is_reported_as_a_notice(rec, tmp_path, monkeypatch):  # noqa: F811
    """A backup that fails its check: a passing message (a notice), no new status icon."""
    from spyhop.backups import Backups
    sent = []

    class App:
        def _broadcast_soon(self, msg):
            sent.append(msg)

    b = Backups.__new__(Backups)
    b.rec, b.app = rec, App()
    b.drive_state = {"busy": False, "error": ""}
    folder = tmp_path / "drive"
    folder.mkdir()
    b.drive = lambda: {"folder": str(folder), "audio": True, "images": True, "keep": 3}
    b.emit = lambda: None
    b.survey_stamp = lambda: "x"
    monkeypatch.setattr(Recorder, "check_package_file", lambda self, path: "it can't be read: test")
    with pytest.raises(ValueError, match="failed its check"):
        asyncio.run(b.backup_to_drive())
    assert sent and sent[0]["type"] == "notice" and "failed its check" in sent[0]["text"]
    assert not any(folder.iterdir())


def test_concurrent_saves_of_one_table(tmp_path):
    """Two saves of the same table at once (the loop and a worker) each use a temporary file of their own,
    so neither fails or leaves a half-written table; no temporary files are left behind."""
    path = tmp_path / "t.csv"
    header = ["A", "B"]
    errors = []

    def save(n):
        try:
            for i in range(40):
                atomic_write_csv(path, header, [{"A": str(n), "B": str(i)}] * 50)
        except Exception as e:      # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=save, args=(n,)) for n in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errors
    rows = read_csv(path)
    assert len(rows) == 50 and len({r["A"] for r in rows}) == 1      # one save's rows, whole
    assert [p.name for p in tmp_path.iterdir()] == ["t.csv"]


def test_csv_bytes_matches_the_saved_file(tmp_path):
    rows = [{"A": "1", "B": "x,y"}, {"A": "2", "B": 'say "hi"'}]
    atomic_write_csv(tmp_path / "t.csv", ["A", "B"], rows)
    assert (tmp_path / "t.csv").read_bytes() == csv_bytes(["A", "B"], rows)


def test_frozen_copy_doesnt_follow_edits(rec):  # noqa: F811
    rec.new_row("sightings", {"Species": "Humpback whale"})
    f = rec.frozen()
    rec.new_row("sightings", {"Species": "Fin whale"})
    rec.tables["sightings"].rows[0]["Species"] = "Minke whale"
    assert [r["Species"] for r in f.tables["sightings"].rows] == ["Humpback whale"]
    assert len(f.tables["events"].rows) <= 1                         # the Events tab reads the copy


def test_exports_are_not_kept(tmp_path):
    """0.117: an export is made in a hidden staging folder beside the data folder (never in the survey's folder) and
    removed once it's downloaded; leftovers (never saved or downloaded) go at the next startup."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    a = App(tmp_path)
    a.rec.start_survey("X", meta={"platform_type": "Shipboard"})
    a.rec.new_row("sightings", {"Species": "Fin whale"})
    staging = tmp_path / ".exports"

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            r = await (await c.post("/api/export", json={"formats": ["csv"]})).json()
            assert r["ok"] and (staging / r["name"]).is_file()
            got = await c.get(r["url"])
            assert got.status == 200 and len(await got.read()) > 0
            for _ in range(50):                                   # removed just after the last byte goes out
                if not (staging / r["name"]).exists():
                    break
                await asyncio.sleep(0.02)
            assert not (staging / r["name"]).exists()            # downloaded: removed
            assert (await c.get(r["url"])).status == 404
            r = await (await c.post("/api/reports/batch", json={"files": ["x"], "formats": ["csv"]})).json()
            assert not r["ok"]
    asyncio.run(go())
    assert not (a.rec.cfg.survey_dir("X") / "exports").exists()
    (staging / "left.csv").write_text("x")
    assert a.rec.cfg.clear_export_staging() == 1 and not any(staging.iterdir())
