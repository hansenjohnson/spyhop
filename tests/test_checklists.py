"""0.118: checklists in the template (Template → Checklists), shown by their triggers, ticked, signed off and kept
with the survey (<survey>_checklists.csv)."""
from __future__ import annotations

import asyncio
import csv
import json

from spyhop import checklists as C
from spyhop import sharing
from spyhop import tables as T
from spyhop import templates
from spyhop.recorder import Recorder


def _rows(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_defaults_and_cleaning(tmp_path):
    r = Recorder(tmp_path)
    keys = [c["key"] for c in r.cfg.checklists]
    assert keys == ["before", "after"]
    assert [c["trigger"]["on"] for c in r.cfg.checklists] == ["start", "end"]
    assert all(c["signoff"] and c["mode"] == "soft" for c in r.cfg.checklists)
    out, probs = C.clean([{"title": "A", "trigger": {"on": "value", "table": "sightings"}, "items": [{"text": "x"}, {"text": ""}]},
                          {"title": "A", "trigger": {"on": "nope"}}, {"items": []}])
    assert [c["key"] for c in out] == ["a", "a_2"]
    assert out[0]["items"] == [{"id": "i1", "kind": "tick", "text": "x", "level": 0, "required": False, "na": False, "action": ""}]
    assert any("column and the value" in p for p in probs) and any("“nope”" in p for p in probs) and any("no name" in p for p in probs)
    try:
        r.cfg.save_checklists([{"title": ""}])
        raise AssertionError("saved")
    except ValueError as e:
        assert "no name" in str(e)


def test_before_a_survey_waits_for_the_survey_then_is_kept(tmp_path):
    r = Recorder(tmp_path)
    run = r.checks.start("before", "start")
    assert run["pending"] and run["left"] == 2
    ids = [i["id"] for i in run["items"] if i["kind"] in C.TICKABLE]
    r.checks.tick("before", 1, ids[0], "yes", pending=True)
    r.checks.tick("before", 1, ids[1], "", note="J. Ortiz, every 2 h", pending=True)
    r.checks.tick("before", 1, ids[2], "NA", pending=True)
    try:
        r.checks.tick("before", 1, ids[1], "NA", pending=True)
        raise AssertionError("N/A allowed")
    except ValueError:
        pass
    again = r.checks.start("before", "start")               # pressed again: the same unfinished one
    assert again["run"] == 1 and again["marks"][ids[0]]["done"] == "yes"
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    assert not r.checks.pending and len(r.checks.runs) == 1
    r.checks.signoff("before", 1, "Ann Observer")
    rows = _rows(r.checks.path())
    assert [x["Done"] for x in rows] == ["yes", "", "NA", "", "", "yes"]
    assert rows[0]["By"] == "Laptop" and rows[1]["Note"] == "J. Ortiz, every 2 h" and rows[0]["Required"] == "yes"
    assert rows[-1]["ItemID"] == C.SIGNOFF and rows[-1]["By"] == "Ann Observer"
    # read back after closing and opening
    r.close_survey()
    assert r.checks.runs == []
    r.open_survey("S")
    back = r.checks.runs[0]
    assert back["signed"]["by"] == "Ann Observer" and back["marks"][ids[2]]["done"] == "NA"
    assert [i["kind"] for i in back["items"]][:2] == ["section", "tick"]          # the layout from the checklist
    # in Export Data's CSVs, the package and the Error check (required items left)
    import zipfile
    with zipfile.ZipFile(r.export(["csv"])) as z:
        assert "S_checklists.csv" in [n.split("/")[-1] for n in z.namelist()]
    qc = __import__("spyhop.qc", fromlist=["run_qc"]).run_qc(r)
    msgs = [x["message"] for x in qc["issues"] if x["check"] == "Checklists"]
    assert msgs == ["Before a survey (time 1): 1 required item not ticked: A GPS position is coming in."]


def test_hard_checklists_need_their_required_items(tmp_path):
    r = Recorder(tmp_path)
    cl = [dict(c) for c in r.cfg.checklists]
    cl[0]["mode"] = "hard"
    r.cfg.save_checklists(cl)
    r.checks.start("before", "start")
    try:
        r.checks.signoff("before", 1, "Ann", pending=True)
        raise AssertionError("signed")
    except ValueError as e:
        assert "required" in str(e)


def test_triggers_on_rows(tmp_path):
    r = Recorder(tmp_path)
    r.cfg.save_tables([T.preset("drones")])
    r.sync_tables()
    r.cfg.save_checklists([
        {"title": "On watch", "trigger": {"on": "effort_on"}, "items": [{"text": "Radio check"}]},
        {"title": "Off watch", "trigger": {"on": "effort_off"}, "items": [{"text": "Lens caps on"}]},
        {"title": "Drone flight", "trigger": {"on": "row", "table": "drones"}, "items": [{"text": "Permit"}]},
        {"title": "Entangled whale", "trigger": {"on": "value", "table": "sightings", "column": "Species", "value": "Humpback whale"},
         "items": [{"text": "Call the hotline"}]},
    ])
    seen = []
    r.listeners.append(lambda m: seen.append(m["due"]) if m.get("type") == "checklists" and m.get("due") else None)
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    r.new_row("effort", {"Effort": "ON"})
    r.new_row("effort", {"Effort": "OFF"})
    r.new_row("effort", {"Effort": "ON"})                     # the first time only
    r.new_row("effort", {"Effort": "OFF"})                    # each time
    r.new_row("drones", {})
    s = r.new_row("sightings", {"Species": "Fin whale"})["row"]
    r.edit("sightings", s["RowID"], {"Species": "Humpback whale"})
    r.edit("sightings", s["RowID"], {"Count": "2"})           # still the same: not again
    r.undo("sightings")
    r.undo("sightings")                                       # back to Fin whale
    r.redo("sightings")                                       # Humpback again: already had one for this row
    assert [(d["key"], d["reason"]) for d in seen] == [("on_watch", "effort_on"), ("off_watch", "effort_off"), ("off_watch", "effort_off"),
                                                       ("drone_flight", "row"), ("entangled_whale", "value")]
    assert seen[-1]["row"] == s["RowID"]
    r.end_survey()                                            # its OFF row isn't another time off watch
    assert len([d for d in seen if d["key"] == "off_watch"]) == 2
    assert {x["Key"] for x in _rows(r.checks.path())} == {"on_watch", "off_watch", "drone_flight", "entangled_whale"}


def test_checklists_travel_with_the_template(tmp_path):
    a = Recorder(tmp_path / "a")
    a.cfg.save_checklists([{"title": "Before a survey", "trigger": {"on": "start"}, "items": [{"text": "PFDs"}]}])
    t = templates.read_template(templates.unzip(templates.make_zip(a.cfg)))
    assert "checklists.json" in t["csv"] and not t["problems"]
    b = Recorder(tmp_path / "b")
    plan = {x["file"]: x for x in templates.compare(b.cfg, t)}
    assert plan["checklists.json"]["status"] == "changed" and plan["checklists.json"]["part"] == "prefs"
    templates.apply_all(b.cfg, t)
    assert [i["text"] for i in b.cfg.checklists[0]["items"]] == ["PFDs"]
    bad = templates.read_template({"checklists.json": json.dumps([{"title": "X", "trigger": {"on": "nope"}}]).encode(),
                                   "species.csv": b"name\nFin whale\n"})
    assert any("checklists.json" in p for p in bad["problems"])


def test_devices_with_events_or_full_access_go_through_them(tmp_path):
    for access, ok in (("view", False), ("events", True), ("full", True)):
        assert sharing.allows(access, ("POST", "/api/checklists/tick"), None) is ok
        assert ("POST /api/checklists/signoff" in sharing.allowed_list(access)) is ok
    assert not sharing.allows("full", ("POST", "/api/config/checklists"), None)
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    app = App(tmp_path)

    async def go():
        async with TestClient(TestServer(app.build())) as c:
            r = await (await c.post("/api/checklists/opened", json={})).json()
            assert r["ok"] and r["runs"] == []                  # no checklist shown when Spyhop opens (the defaults)
            r = await (await c.post("/api/checklists/run", json={"key": "after", "reason": "end"})).json()
            assert r["ok"] and r["run"]["pending"]
            r = await (await c.post("/api/checklists/tick", json={"key": "after", "run": 1, "item": "nope", "done": "yes", "pending": True})).json()
            assert not r["ok"]
            boot = await (await c.get("/api/bootstrap")).json()
            assert boot["checklists"]["pending"][0]["key"] == "after" and boot["config"]["checklists_info"]["triggers"]["value"]
    asyncio.run(go())


def test_what_spyhop_checks_itself(tmp_path):
    """0.119: items Spyhop ticks when they're true (never unticks), how each stands, and Export Data's boxes."""
    import time
    r = Recorder(tmp_path)
    r.cfg.save_checklists([{"title": "After", "trigger": {"on": "end"}, "items": [
        {"kind": "check", "check": "gps", "text": "GPS"}, {"kind": "check", "check": "notes", "text": "Notes"},
        {"kind": "check", "check": "ended", "text": "Ended"}, {"kind": "check", "check": "errors", "text": "No errors"},
        {"kind": "check", "check": "internet", "text": "Internet"}, {"kind": "check", "check": "exported", "text": "Exported"},
        {"kind": "check", "check": "backups", "text": "Backups"},
        {"kind": "tick", "text": "Export", "action": "export", "formats": ["csv", "nope", "narwc"]},
        {"kind": "tick", "text": "X"}]}])
    c = r.cfg.checklists[0]
    assert c["items"][7]["formats"] == ["csv", "narwc"]
    assert C.clean([{"title": "A", "items": [{"kind": "check", "check": "nope", "text": "x"}]}])[0][0]["items"][0]["check"] == "gps"
    assert any("“nope”" in p for p in C.clean([{"title": "A", "items": [{"kind": "check", "check": "nope", "text": "x"}]}])[1])
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    run = r.checks.start("after", "end")
    live = run["live"]
    ids = [i["id"] for i in run["items"]]
    assert live[ids[0]]["ok"] is False and "No position" in live[ids[0]]["text"]
    assert live[ids[1]]["ok"] is False and live[ids[2]]["ok"] is False
    assert live[ids[3]]["ok"] is False and live[ids[3]]["text"].startswith("3 errors")     # the survey details are blank
    assert live[ids[4]]["ok"] is None and live[ids[4]]["text"] == "Internet use: Full"
    assert live[ids[6]]["ok"] is False and "off" in live[ids[6]]["text"]
    assert not run["marks"][ids[0]]["done"] and not run["marks"][ids[3]]["done"]
    # a position, notes and the end: ticked on the next look
    r.state.lat, r.state.lon, r.state.updated = 41.5, -70.6, time.time()
    r.set_meta({"survey_notes": "Calm day."})
    r.end_survey()
    run = r.checks.refresh("after", 1)
    assert all(run["marks"][i]["done"] == "yes" for i in ids[:3]) and run["marks"][ids[0]]["by"] == "Spyhop", run["marks"]
    # gone again: still ticked (the record says it was true then)
    r.state.updated = time.time() - 100
    assert r.checks.refresh("after", 1)["marks"][ids[0]]["done"] == "yes"
    r.checks.mark_saved("exported")
    assert r.checks.runs[0]["marks"][ids[5]]["done"] == "yes"
    rows = _rows(r.checks.path())
    assert [x["By"] for x in rows if x["Item"] == "Exported"] == ["Spyhop"]


def test_saving_an_export_ticks_it(tmp_path):
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    app = App(tmp_path)
    app.rec.cfg.save_checklists([{"title": "After", "trigger": {"on": "end"}, "items": [
        {"kind": "check", "check": "exported", "text": "Exported"}, {"kind": "check", "check": "package", "text": "Package"}]}])
    app.rec.start_survey("S", meta={"platform_type": "Shipboard"})

    async def go():
        async with TestClient(TestServer(app.build())) as c:
            r = await (await c.post("/api/checklists/run", json={"key": "after", "reason": "manual"})).json()
            assert r["ok"] and not r["run"]["marks"].get(r["run"]["items"][0]["id"], {}).get("done")
            e = await (await c.post("/api/export", json={"formats": ["csv"]})).json()
            await (await c.get(e["url"])).read()
            for _ in range(50):
                r = await (await c.post("/api/checklists/refresh", json={"key": "after", "run": 1})).json()
                if r["run"]["marks"][r["run"]["items"][0]["id"]].get("done"):
                    break
                await asyncio.sleep(0.02)
            m = r["run"]["marks"]
            assert m[r["run"]["items"][0]["id"]]["done"] == "yes" and not m.get(r["run"]["items"][1]["id"], {}).get("done")
            pk = await (await c.post("/api/survey/package/save", json={})).json()
            await (await c.get(pk["url"])).read()
            for _ in range(50):
                r = await (await c.post("/api/checklists/refresh", json={"key": "after", "run": 1})).json()
                if r["run"]["marks"][r["run"]["items"][1]["id"]].get("done"):
                    break
                await asyncio.sleep(0.02)
            assert r["run"]["marks"][r["run"]["items"][1]["id"]]["done"] == "yes"
    asyncio.run(go())


def test_a_finished_or_passed_checklist_lets_things_go_on(tmp_path):
    """0.119.1: Start New Survey… after the checklist was finished (or passed with Continue anyway) goes straight on:
    no blank checklist each time (an endless loop when the details were cancelled or the window closed)."""
    r = Recorder(tmp_path)
    run = r.checks.start("before", "start")
    assert not run["complete"]
    for it in run["items"]:
        if it["kind"] in C.TICKABLE:
            r.checks.tick("before", 1, it["id"], "yes", pending=True)
    assert not r.checks.start("before", "start")["complete"]         # not signed off yet
    r.checks.signoff("before", 1, "Ann", pending=True)
    again = r.checks.start("before", "start")
    assert again["run"] == 1 and again["complete"]                    # the same one, done: Start goes on
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    r.end_survey()
    r.close_survey()
    nxt = r.checks.start("before", "start")                          # the next survey: a new one
    assert nxt["run"] == 1 and nxt["pending"] and not nxt["complete"] and not any(m["done"] for m in nxt["marks"].values())
    # soft: Continue anyway passes it (not done); hard: refused until it's done
    assert r.checks.pass_run("before", 1, pending=True)["complete"]
    assert r.checks.start("before", "start")["complete"]
    cl = [dict(c) for c in r.cfg.checklists]
    cl[1]["mode"] = "hard"
    r.cfg.save_checklists(cl)
    r.checks.start("after", "manual")
    try:
        r.checks.pass_run("after", 1, pending=True)
        raise AssertionError("passed")
    except ValueError as e:
        assert "finished first" in str(e)


def test_a_checklist_shown_by_a_row_opens_only_where_the_row_was_added(tmp_path):
    """0.120: the message says who added the row (the laptop, or a phone's or tablet's key), so only that window
    opens the checklist panel; the bootstrap says who each window is."""
    from spyhop.store import AUTHOR
    r = Recorder(tmp_path)
    r.cfg.save_checklists([{"title": "Entangled", "trigger": {"on": "value", "table": "sightings", "column": "Species",
                                                             "value": "Humpback whale"}, "items": [{"text": "Call"}]}])
    seen = []
    r.listeners.append(lambda m: seen.append(m["due"]) if m.get("type") == "checklists" and m.get("due") else None)
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    r.new_row("sightings", {"Species": "Humpback whale"})
    tok = AUTHOR.set(("device:abc123", "Deck tablet"))
    try:
        r.new_row("sightings", {"Species": "Humpback whale"})
        assert r.bootstrap()["author"] == "device:abc123"
    finally:
        AUTHOR.reset(tok)
    assert [d["by"] for d in seen] == ["laptop", "device:abc123"]
    assert r.bootstrap()["author"] == "laptop"


def test_a_started_checklist_can_be_deleted(tmp_path):
    """0.123: a run keeps the items it started with, so after editing the checklist the started one is deleted
    (Full access only); the next one starts from the edited checklist. Before the survey too (pending)."""
    r = Recorder(tmp_path)
    r.checks.start("before", "start")
    r.checks.delete("before", 1, pending=True)
    assert not r.checks.pending
    r.start_survey("S", meta={"platform_type": "Shipboard"})
    run = r.checks.start("after", "manual")
    r.checks.tick("after", run["run"], next(i["id"] for i in run["items"] if i["kind"] in C.TICKABLE), "yes")
    sent = []
    r.emit = sent.append
    cl = [dict(c) for c in r.cfg.checklists]
    cl[1] = {**cl[1], "items": [*cl[1]["items"], {"id": "logbook", "kind": "tick", "text": "Logbook filled in"}]}
    r.cfg.save_checklists(cl)
    assert not any(i["id"] == "logbook" for i in r.checks.start("after", "end")["items"])     # the started one
    r.checks.delete("after", run["run"])
    assert not r.checks.runs and sent[-1]["deleted"] == {"key": "after", "run": run["run"], "pending": False}
    assert not [x for x in _rows(r.checks.path()) if x["Key"] == "after"]
    again = r.checks.start("after", "end")
    assert again["run"] == 1 and any(i["id"] == "logbook" for i in again["items"])
    try:
        r.checks.delete("after", 9)
        raise AssertionError("deleted")
    except KeyError:
        pass
    for access, ok in (("view", False), ("events", False), ("full", True)):
        assert sharing.allows(access, ("POST", "/api/checklists/delete"), None) is ok
