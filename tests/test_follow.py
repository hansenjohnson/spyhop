"""0.115: the Follow table (Template → Tables → Follow): surfacings, blows and dives of a followed sighting (or of
one animal of it, by Field ID); time up, time down and blow counts worked out from the times."""
from __future__ import annotations

from datetime import timedelta

from spyhop import tables as T
from spyhop.recorder import Recorder


def _rec(tmp_path):
    r = Recorder(tmp_path)
    r.cfg.save_tables([T.preset("follows")])
    r.sync_tables()
    r.start_survey("F", meta={"platform_type": "Shipboard"})
    r.new_row("sightings", {"Species": "Humpback whale", "Count": "2"})
    return r


def _log(r, t0, events, fid=""):
    for sec, ev in events:
        row = r.new_row("follows", {"SigNo": "1", "FieldID": fid, "FEvent": ev})["row"]
        r.edit("follows", row["RowID"], {"DateTime": (t0 + timedelta(seconds=sec)).isoformat(timespec="seconds")})


def test_the_follow_preset():
    p = T.preset("follows")
    keys = [c["key"] for c in p["columns"]]
    assert keys == ["SigNo", "FieldID", "FEvent", "Behavior", "Obs", "SincePrev", "Up", "Down", "Blows"]
    ev = next(c for c in p["columns"] if c["key"] == "FEvent")
    assert ev["options"] == ["First blow", "Blow", "Fluke dive", "Dive (no flukes)", "Behavior", "End"]
    assert p["standard"]["hidden"] == ["PlatformLat", "PlatformLon"]
    assert [T.follow_kind(x) for x in ev["options"]] == ["first", "blow", "dive", "dive", "", "end"]


def test_time_up_time_down_and_blows(tmp_path):
    r = _rec(tmp_path)
    t0 = r.now().replace(microsecond=0) - timedelta(hours=1)
    _log(r, t0, [(0, "First blow"), (21, "Blow"), (45, "Blow"), (70, "Behavior"), (108, "Fluke dive"),
                 (481, "First blow"), (503, "Blow"), (560, "Dive (no flukes)"),
                 (600, "End"), (900, "Blow"), (920, "Blow")])
    rows = sorted(r.tables["follows"].rows, key=lambda x: x["DateTime"])
    got = [(x["FEvent"], x["Up"], x["Down"], x["Blows"], x["SincePrev"]) for x in rows]
    assert got == [
        ("First blow", "", "", "1", ""),
        ("Blow", "", "", "2", "0:21"),
        ("Blow", "", "", "3", "0:24"),
        ("Behavior", "", "", "", "0:25"),
        ("Fluke dive", "1:48", "", "3", "0:38"),
        ("First blow", "", "6:13", "1", "6:13"),
        ("Blow", "", "", "2", "0:22"),
        ("Dive (no flukes)", "1:19", "", "2", "0:57"),
        ("End", "", "", "", "0:40"),
        ("Blow", "", "", "1", "5:00"),             # after End: a blow starts a new surfacing, no time down
        ("Blow", "", "", "2", "0:20"),
    ]
    # an edit to a time works it out again
    r.edit("follows", rows[4]["RowID"], {"DateTime": (t0 + timedelta(seconds=120)).isoformat(timespec="seconds")})
    fl = r.tables["follows"].get(rows[4]["RowID"])
    assert fl["Up"] == "2:00" and r.tables["follows"].get(rows[5]["RowID"])["Down"] == "6:01"


def test_animals_of_one_sighting_are_timed_apart(tmp_path):
    r = _rec(tmp_path)
    t0 = r.now().replace(microsecond=0) - timedelta(hours=1)
    _log(r, t0, [(0, "First blow"), (60, "Fluke dive"), (400, "First blow")], fid="A")
    _log(r, t0, [(30, "First blow"), (50, "Blow"), (200, "Fluke dive")], fid="B")
    by = {(x["FieldID"], x["FEvent"], x["Up"], x["Down"]) for x in r.tables["follows"].rows}
    assert ("A", "Fluke dive", "1:00", "") in by and ("A", "First blow", "", "5:40") in by and ("B", "Fluke dive", "2:50", "") in by


def test_a_renamed_or_hand_made_surfacing_column(tmp_path):
    """The table editor's "Surfacing (blows and dives) from" column: checked like the other worked-out columns."""
    t = T.preset("follows")
    t["columns"].append({"key": "Dn2", "label": "Dn2", "type": "derived", "derive": {"surfacing": ["down", "Nope", "SigNo"]}})
    _, problems = T.clean([t])
    assert any("Nope" in p for p in problems)
    t["columns"][-1]["derive"] = {"surfacing": ["sideways", "FEvent"]}
    _, problems = T.clean([t])
    assert any("time up, time down or blows" in p for p in problems)


def test_entry_follow_setting_is_this_computers(tmp_path):
    """0.116: Settings → General → Entry tab → Entry → Follow: off by default, a yes/no, kept on this computer
    (not in the template)."""
    from spyhop import config
    r = Recorder(tmp_path)
    assert r.cfg.settings["entry_follow"] is False
    r.cfg.save_settings({"entry_follow": 1})
    assert r.cfg.settings["entry_follow"] is True
    assert "entry_follow" not in config.SHARED_SETTINGS
    assert Recorder(tmp_path).cfg.settings["entry_follow"] is True
