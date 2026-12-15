"""0.110 (code review H2, H3, H4, H5): NMEA input that names Spyhop's own functions, damaged settings files,
guessing the sharing PIN, and Undo when several people write to one table."""
from __future__ import annotations

import asyncio
import json
import re
import time

import pytest
from aiohttp.test_utils import TestClient, TestServer

from spyhop import config as config_mod, store
from spyhop.nmea import SENTENCE_TYPES, NmeaDecoder, with_checksum
from spyhop.recorder import Recorder, ValueErrorMsg
from spyhop.server import App


# ---------------------------------------------------------------- H2: NMEA dispatch
def test_sentences_only_reach_the_handlers_table():
    d = NmeaDecoder()
    # before 0.110 these called the decoder's own _stand_in, and _cur (a tuple: TypeError, uncaught)
    assert d.feed(with_checksum("GPstand_in,1")) is False
    assert d.feed(with_checksum("GPcur,1,2")) is False
    for i in range(5000):
        d.feed(with_checksum(f"GPZ{i:04d},1"))
    assert set(d.counts) == {"other"} and d.counts["other"] == 5002
    assert d.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    assert d.counts["RMC"] == 1 and d.state.lat == pytest.approx(41.9)


def test_every_handler_is_listed_and_a_crashing_one_doesnt_stop_the_input(monkeypatch):
    own = {n[1:] for n in vars(NmeaDecoder) if re.fullmatch(r"_[A-Z][A-Z0-9]{2,4}", n)}
    assert own == set(SENTENCE_TYPES) == set(NmeaDecoder.HANDLERS)

    def boom(self, f, source):
        raise TypeError("a bug")
    monkeypatch.setitem(NmeaDecoder.HANDLERS, "HDT", boom)
    d = NmeaDecoder()
    assert d.feed(with_checksum("HEHDT,045.0,T")) is False and d.errors == 1
    assert d.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))


# ---------------------------------------------------------------- H3: settings files
def test_settings_are_flushed_and_the_last_good_copy_kept(tmp_path, monkeypatch):
    calls = []
    real = config_mod.os.fsync
    monkeypatch.setattr(config_mod.os, "fsync", lambda fd: (calls.append(fd), real(fd))[1])
    r = Recorder(tmp_path)
    r.cfg.save_settings({"distance_unit": "km"})
    assert calls                                                   # flushed to the disk
    r.cfg.save_settings({"distance_unit": "m"})
    lp = r.cfg.local_path
    bak = lp.with_name("." + lp.name + ".bak")
    assert json.loads(bak.read_text())["settings"]["distance_unit"] == "km"     # the save before
    assert not list(lp.parent.glob(f".{lp.name}.*.tmp"))


def test_a_damaged_settings_file_falls_back_to_its_copy(tmp_path):
    r = Recorder(tmp_path)
    r.cfg.save_settings({"distance_unit": "km", "mag_variation": "-14.5"})
    r.cfg.save_settings({"distance_unit": "km", "mag_variation": "-14.5"})    # the .bak has them too
    lp, cp = r.cfg.local_path, r.cfg.config_path
    lp.write_text('{"settings": {"distance_un')                          # a power cut mid-save
    r2 = Recorder(tmp_path)
    assert r2.cfg.settings["distance_unit"] == "km"
    assert any("spyhop-local.json couldn't be read" in n and "copy from the save before" in n for n in r2.notices)
    assert list(lp.parent.glob(f".{lp.name}.damaged-*"))                   # kept, not overwritten
    # both the file and its copy damaged: defaults, said so, the damaged file kept
    cp.write_text("")
    cp.with_name("." + cp.name + ".bak").write_text("[1, 2")
    r3 = Recorder(tmp_path)
    assert r3.cfg.settings["mag_variation"] != "-14.5"
    assert any("back to their defaults" in n for n in r3.notices)
    assert list(cp.parent.glob(f".{cp.name}.damaged-*"))
    # a save stopped between its renames: no file, but its copy
    r3.cfg.save_settings({"distance_unit": "nm"})
    r3.cfg.save_settings({"distance_unit": "nm"})
    lp.unlink()
    assert Recorder(tmp_path).cfg.settings["distance_unit"] == "nm"


# ---------------------------------------------------------------- H4: PIN guessing
def test_pin_guesses_are_counted_before_waiting_and_locked_out(tmp_path):
    waits = []

    async def no_wait(s):
        waits.append(s)
    a = App(tmp_path / "a")
    a.sharing._wait = no_wait
    a.rec.cfg.save_settings({"viewer_pin": "2468"})
    va = a.build(viewer=True)

    async def go():
        async with TestClient(TestServer(va)) as c:
            rs = await asyncio.gather(*(c.post("/viewer/pin", data={"pin": f"{i:04d}"}) for i in range(5)))
            assert [r.status for r in rs] == [401] * 5
            assert a.sharing.failures[next(iter(a.sharing.failures))][0] == 5
            for i in range(5):
                assert (await c.post("/viewer/pin", data={"pin": "1111"})).status == 401
            r = await c.post("/viewer/pin", data={"pin": "2468"}, allow_redirects=False)     # the right PIN, but locked
            assert r.status == 429 and "Too many wrong PINs" in await r.text()
            who = next(iter(a.sharing.failures))
            n, _ = a.sharing.failures[who]
            a.sharing.failures[who] = (n, time.time() - a.sharing.LOCK_S - 1)              # the lockout has passed
            r = await c.post("/viewer/pin", data={"pin": "2468"}, allow_redirects=False)
            assert r.status == 302 and who not in a.sharing.failures
    asyncio.run(go())
    assert sorted(waits)[-1] <= 30 and len(set(waits)) > 1           # the parallel guesses waited longer each
    a.sharing.failures = {"old": (3, time.time() - 2 * 3600), "new": (3, time.time())}
    a.sharing.prune_failures()
    assert set(a.sharing.failures) == {"new"}


# ---------------------------------------------------------------- H5: undo per author
@pytest.fixture
def rec(tmp_path):
    r = Recorder(tmp_path)
    r.start_survey("U")
    return r


def as_device(name):
    return store.AUTHOR.set((f"device:{name}", name))


def test_undo_reaches_only_your_own_changes(rec):
    s = rec.tables["sightings"]
    mine = rec.new_row("sightings", {"Species": "Humpback whale"})["row"]
    tok = as_device("Back deck")
    theirs = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    store.AUTHOR.reset(tok)
    assert rec.undo("sightings")                                   # the laptop's, not the device's later one
    assert [r["RowID"] for r in s.rows] == [theirs["RowID"]]
    assert rec.redo("sightings")
    assert {r["Species"] for r in s.rows} == {"Humpback whale", "Fin whale"}
    tok = as_device("Back deck")
    try:
        assert rec.undo("sightings") and [r["Species"] for r in s.rows] == ["Humpback whale"]
        assert not rec.undo("sightings")                           # nothing else of the device's
    finally:
        store.AUTHOR.reset(tok)
    assert mine["RowID"] in {r["RowID"] for r in s.rows}


def test_undo_is_refused_when_someone_else_changed_that_row_since(rec):
    row = rec.new_row("sightings", {"Species": "Humpback whale"})["row"]
    rec.edit("sightings", row["RowID"], {"Count": "2"})
    tok = as_device("Bridge tablet")
    try:
        rec.edit("sightings", row["RowID"], {"Count": "3"})
    finally:
        store.AUTHOR.reset(tok)
    with pytest.raises(ValueErrorMsg, match="Bridge tablet changed that row since"):
        rec.undo("sightings")
    assert rec.tables["sightings"].rows[0]["Count"] == "3"        # nothing changed


def test_a_change_drops_only_the_redo_steps_it_makes_stale(rec):
    a = rec.new_row("sightings", {"Species": "Humpback whale"})["row"]
    b = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    rec.edit("sightings", a["RowID"], {"Count": "2"})
    rec.undo("sightings")                                         # the laptop can redo Count 2 on a
    tok = as_device("Back deck")
    try:
        rec.edit("sightings", b["RowID"], {"Count": "5"})         # another row: the laptop's redo stays
        assert rec.tables["sightings"].pick("redo", "laptop") is not None
        rec.edit("sightings", a["RowID"], {"Count": "4"})         # the same row: it goes
    finally:
        store.AUTHOR.reset(tok)
    assert not rec.redo("sightings")


def test_undo_over_the_phone_port(tmp_path):
    a = App(tmp_path / "a")
    a.rec.start_survey("P")
    va = a.build(viewer=True)

    async def go():
        async with TestClient(TestServer(va)) as tab:
            r = await (await tab.post("/viewer/request", json={"name": "Back deck"})).json()
            await a.sharing.device_action("approve", a.sharing.status()["pending"][0]["id"], "full", "Back deck")
            assert r["pending"]
            a.rec.new_row("sightings", {"Species": "Humpback whale"})                  # the laptop's
            r = await (await tab.post("/api/tab/sightings/undo", json={})).json()
            assert r["done"] is False and "Nothing of yours to undo" in r["message"]
            assert len(a.rec.tables["sightings"].rows) == 1
            assert (await tab.post("/api/tab/sightings/add", json={})).status == 200
            row = a.rec.tables["sightings"].rows[-1]
            assert a.rec.tables["sightings"].undo_stack[-1].who == "Back deck"
            a.rec.edit("sightings", row["RowID"], {"Count": "7"})                     # the laptop, since
            r = await tab.post("/api/tab/sightings/undo", json={})
            assert r.status == 400 and "the laptop changed that row since" in (await r.json())["error"]
    asyncio.run(go())
