"""0.111 (code review L1, L5, L6, L9): renumbering's Undo, and messages where Spyhop used to set things aside
without a word."""
from __future__ import annotations

import asyncio
import logging

from spyhop.recorder import Recorder
from spyhop.server import window_closed
from test_core import _custom_rec


def test_renumbering_undo_doesnt_take_an_unrelated_edit(tmp_path, monkeypatch):
    """L1: a link cell that already reads the new number (or a row listed twice) makes no change; its table's
    latest step (an unrelated edit) was grouped into the renumbering, so one Undo reverted both."""
    r = _custom_rec(tmp_path, ("drones", "blow"))
    s1 = r.new_row("sightings", {"Species": "Humpback whale"})["row"]
    b = r.new_row("blow", {"SigNo": "1"})["row"]
    r.edit("blow", b["RowID"], {"Notes": "good sample"})              # the unrelated edit
    d = r.new_row("drones", {})["row"]
    r.tables["drones"].undo_stack.clear()                            # a table with nothing to undo (IndexError before)
    real = r.link_refs

    def refs(tab, number):
        return real(tab, number) + [{"tab": "blow", "row_id": b["RowID"], "column": "Notes"},
                                    {"tab": "drones", "row_id": d["RowID"], "column": "Animals"}]
    monkeypatch.setattr(r, "link_refs", refs)
    r.edit("sightings", s1["RowID"], {"SightNo": "10"}, relink=True)
    assert r.tables["blow"].get(b["RowID"])["SigNo"] == "10"
    r.undo("sightings")
    blow = r.tables["blow"].get(b["RowID"])
    assert blow["SigNo"] == "1" and blow["Notes"] == "good sample"     # the Notes edit stays


def test_a_trackline_set_aside_is_said(tmp_path):
    """L5: a trackline whose columns differ is renamed aside with a message (it vanished from the map silently)."""
    r = Recorder(tmp_path)
    r.start_survey("T")
    p = r.track.path
    p.write_text("When,Where\n1,2\n")
    r2 = Recorder(tmp_path)
    r2.open_survey(r.survey["prefix"])
    assert any(p.name in n and "renamed to" in n and "Nothing was deleted" in n for n in r2.notices)
    assert list(p.parent.glob(p.name + ".bak-*")) and r2.track.points == []


def test_rows_with_more_values_than_columns_are_said(tmp_path):
    """L6: a stray comma (a spreadsheet edit) put values past the last column; they were dropped silently."""
    r = Recorder(tmp_path)
    r.start_survey("C")
    r.new_row("sightings", {"Species": "Humpback whale"})
    r.new_row("sightings", {"Species": "Fin whale"})
    p = r.tables["sightings"].path
    lines = p.read_text(encoding="utf-8").splitlines()
    lines[1] += ",stray"
    lines[2] += ",,"                                                  # empty extra fields don't count
    p.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    r2 = Recorder(tmp_path)
    r2.open_survey(r.survey["prefix"])
    assert len(r2.tables["sightings"].rows) == 2
    assert any("1 row of" in n and "more values than columns" in n for n in r2.notices)
    assert any("stray" in b.read_text() for b in p.parent.glob(p.name + ".bak-*"))
    r3 = Recorder(tmp_path)                                           # a clean file: no message
    r3.open_survey(r.survey["prefix"])
    r3.tables["sightings"].save()
    assert not any("more values" in n for n in Recorder(tmp_path).notices)


def test_background_failures_are_logged(tmp_path, caplog):
    """L9: only a send to a window that closed is quiet; other RuntimeErrors and ConnectionErrors are logged."""
    from spyhop.server import App
    assert window_closed(ConnectionResetError("Cannot write to closing transport"))
    assert window_closed(RuntimeError("websocket connection is closing"))
    assert not window_closed(RuntimeError("backup folder vanished"))
    assert not window_closed(ConnectionRefusedError("tracker server down"))
    a = App(tmp_path)

    async def fail(e):
        raise e

    async def go():
        for e in (RuntimeError("backup folder vanished"), ConnectionRefusedError("tracker server down"),
                  ConnectionResetError("Cannot write to closing transport")):
            t = a.spawn(fail(e))
            await asyncio.gather(t, return_exceptions=True)
            await asyncio.sleep(0)
    with caplog.at_level(logging.WARNING, logger="spyhop.server"):
        asyncio.run(go())
    text = caplog.text
    assert "backup folder vanished" in text and "tracker server down" in text and "closing transport" not in text
