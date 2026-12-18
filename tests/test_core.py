import csv
import os
import re
import shutil
import io
import json
import zipfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from spyhop import geo, schema
from spyhop.nmea import NmeaDecoder, with_checksum, split_sentence
from spyhop.recorder import Recorder, ValueErrorMsg
from spyhop.sources import Simulator


# ---------------------------------------------------------------- geo
@pytest.mark.parametrize("text,is_lat,neg,expected", [
    ("41.5", True, False, 41.5),
    ("41 30", True, False, 41.5),
    ("41°30.000'N", True, False, 41.5),
    ("41 30 00 S", True, False, -41.5),
    ("N41 30.0", True, False, 41.5),
    ("4130.0N", True, False, 41.5),
    ("70 15W", False, False, -70.25),
    ("W070 15.0", False, False, -70.25),
    ("-70.25", False, False, -70.25),
    ("70 15", False, True, -70.25),        # hemisphere inferred
    ("70 15 E", False, True, 70.25),       # explicit beats inferred
    ("70°15'00\"W", False, False, -70.25),
])
def test_parse_coord(text, is_lat, neg, expected):
    assert geo.parse_coord(text, is_lat, neg) == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize("text,is_lat", [("95", True), ("41 75", True), ("41E", True), ("abc", False),
                                         ("-41 N", True), ("", True)])
def test_parse_coord_rejects(text, is_lat):
    with pytest.raises(ValueError):
        geo.parse_coord(text, is_lat)


def test_format_roundtrip():
    for fmt in ("DD", "DDM", "DMS"):
        for v, lat in ((41.512345, True), (-70.987654, False), (-0.5, True)):
            s = geo.format_coord(v, lat, fmt)
            assert geo.parse_coord(s, lat) == pytest.approx(v, abs=2e-5), (fmt, s)


def test_destination_and_bearing():
    lat, lon = geo.destination(41.0, -70.0, 90, 1852 * 10)
    assert geo.haversine_m(41.0, -70.0, lat, lon) == pytest.approx(18520, rel=1e-6)
    assert geo.initial_bearing(41.0, -70.0, lat, lon) == pytest.approx(90, abs=0.1)


def test_true_bearing():
    assert geo.to_true_bearing(45, "M", None, -14) == 31
    assert geo.to_true_bearing(10, "R", 350, None) == 0
    assert geo.to_true_bearing(10, "R", None, None) is None
    assert geo.to_true_bearing(10, "M", None, None) is None


# ---------------------------------------------------------------- nmea
def test_nmea_rmc_hdt():
    d = NmeaDecoder()
    assert d.feed("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A")
    s = d.state
    assert s.lat == pytest.approx(48.1173, abs=1e-4)
    assert s.lon == pytest.approx(11.516667, abs=1e-5)
    assert s.sog == 22.4 and s.cog == 84.4 and s.variation == -3.1
    assert d.feed(with_checksum("HEHDT,271.5,T"))
    assert s.heading == 271.5
    snap = s.snapshot()
    assert snap["has_fix"] and snap["best_heading"] == 271.5


def test_nmea_bad_checksum_and_void():
    d = NmeaDecoder()
    assert not d.feed("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*00")
    assert not d.feed(with_checksum("GPRMC,123519,V,,,,,,,230394,,"))
    assert d.state.lat is None
    assert d.errors == 1


def test_nmea_gga_and_hdg():
    d = NmeaDecoder()
    assert d.feed(with_checksum("GNGGA,092750.000,5321.6802,N,00630.3372,W,1,8,1.03,61.7,M,55.2,M,,"))
    assert d.state.lat == pytest.approx(53.36134, abs=1e-5) and d.state.sats == 8
    assert d.feed(with_checksum("HCHDG,100.0,,,14.0,W"))
    assert d.state.heading == pytest.approx(86.0)


def test_simulator_sentences_parse():
    sim = Simulator()
    d = NmeaDecoder()
    for _ in range(5):
        for s in sim.step(1):
            split_sentence(s)
            d.feed(s)
    assert d.state.lat == pytest.approx(41.9, abs=0.01)
    assert d.errors == 0


# ---------------------------------------------------------------- recorder / store
@pytest.fixture
def rec(tmp_path):
    r = Recorder(tmp_path)
    d = r.decoder
    d.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    d.feed(with_checksum("HEHDT,045.0,T"))
    r.cfg.settings["mag_variation"] = "-14.5"
    r.start_survey("Test")
    return r


def read_csv(p: Path):
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def test_add_sighting_computes_position(rec):
    res = rec.new_row("sightings", {"Species": "huMPback WHALE", "Bearing": "59.5", "Distance": "1"})
    row = res["row"]
    assert row["Species"] == "Humpback whale"
    assert row["SightNo"] == "1"
    assert row["PlatformLat"] == "41.900000" and row["PlatformLon"] == "-70.333333"
    # 59.5 M with -14.5 variation = 45 T, 1 nm
    lat, lon = geo.destination(41.9, -70.333333, 45, 1852)
    assert float(row["SigLat"]) == pytest.approx(lat, abs=1e-6)
    assert float(row["SigLon"]) == pytest.approx(lon, abs=1e-6)
    rows = read_csv(rec.tables["sightings"].path)
    assert rows[0]["SigLat"] == row["SigLat"]          # written to disk immediately
    assert list(rows[0].keys()) == schema.headers("sightings")


def test_relative_bearing_uses_heading(rec):
    row = rec.new_row("sightings", {"BrgRef": "R", "Bearing": "0", "Distance": "1", "DistUnit": "km"})["row"]
    b = geo.initial_bearing(41.9, -70.333333, float(row["SigLat"]), float(row["SigLon"]))
    assert b == pytest.approx(45, abs=0.05)


def test_validation(rec):
    row = rec.new_row("sightings")["row"]
    with pytest.raises(ValueErrorMsg):
        rec.edit("sightings", row["RowID"], {"Count": "two"})
    with pytest.raises(ValueErrorMsg):
        rec.edit("sightings", row["RowID"], {"NumConf": "Maybe"})
    with pytest.raises(ValueErrorMsg):
        rec.edit("sightings", row["RowID"], {"Bearing": "400"})
    w = rec.edit("sightings", row["RowID"], {"Species": "Narwhal"})["warnings"]
    assert w and "species.csv" in w[0]
    r = rec.edit("sightings", row["RowID"], {"Behaviors": "feed; BREACH; Feed", "SigLon": "70 21.0"})["row"]
    assert r["Behaviors"] == "Feed; Breach"
    # 0.87: only ; separates behaviors: a comma belongs to the entry's name
    r2 = rec.edit("sightings", row["RowID"], {"Behaviors": "Feed; Logging, resting"})
    assert r2["row"]["Behaviors"] == "Feed; Logging, resting" and "Logging, resting" in r2["warnings"][0]
    assert float(r["SigLon"]) == pytest.approx(-70.35)


def test_time_edit_keeps_date(rec):
    row = rec.new_row("events", {"EventType": "ctd cast"})["row"]          # 0.68: goes to Events
    assert row["EventType"] == "CTD cast" and row["No"] == "1"          # 0.94: the Events table's No
    r = rec.edit("other_events", row["RowID"], {"DateTime": "07:05"})["row"]
    assert r["DateTime"][:10] == row["DateTime"][:10]
    assert r["DateTime"][11:19] == "07:05:00"


def test_undo_redo_add_edit_delete(rec):
    t = rec.tables["sightings"]
    a = rec.new_row("sightings")["row"]
    rec.edit("sightings", a["RowID"], {"Count": "4"})
    rec.delete("sightings", a["RowID"])
    assert t.rows == []
    rec.undo("sightings")
    assert t.rows[0]["Count"] == "4"
    rec.undo("sightings")
    assert t.rows[0]["Count"] == ""
    rec.undo("sightings")
    assert t.rows == []
    assert read_csv(t.path) == []
    rec.redo("sightings")
    rec.redo("sightings")
    assert t.rows[0]["Count"] == "4"
    assert read_csv(t.path)[0]["Count"] == "4"


def test_effort_copy_forward_after_start(rec):
    t = rec.tables["effort"]
    assert [r["Effort"] for r in t.rows] == ["Start"] and rec.cfg.settings["tracking_enabled"]
    first = rec.new_row("effort", {"SeaState": "3", "Port": "OBS1", "Notes": "start"})["row"]
    assert first["Effort"] == ""                            # after Start: choose ON/OFF yourself
    rec.edit("effort", first["RowID"], {"Effort": "ON"})
    second = rec.toggle_effort()["row"]
    assert second["Effort"] == "OFF"
    assert second["SeaState"] == "3" and second["Port"] == "OBS1"
    assert second["Notes"] == ""                           # notes are not copied
    assert second["DateTime"] >= first["DateTime"]


def test_schema_mismatch_backs_up(tmp_path):
    r = Recorder(tmp_path)
    r.start_survey("S")
    p = r.tables["sightings"].path
    p.write_text("Old,Columns\n1,2\n", encoding="utf-8")
    r2 = Recorder(tmp_path)
    assert r2.tables["sightings"].rows == []
    assert any(x.name.startswith(p.name + ".bak-") for x in p.parent.iterdir())
    assert r2.notices


def test_new_survey_keeps_old_files(rec):
    rec.new_row("sightings", {"Species": "Fin whale"})
    old = rec.tables["sightings"].path
    old_prefix = rec.survey["prefix"]
    with pytest.raises(ValueErrorMsg):
        rec.start_survey("NEAQ 2026-11 Leg 2")             # current one still active
    rec.close_survey()
    rec.start_survey("NEAQ 2026-11 Leg 2")                    # the team's own naming, no date added
    assert rec.survey["prefix"] == "NEAQ 2026-11 Leg 2"
    assert rec.tables["sightings"].path.name == "NEAQ 2026-11 Leg 2_sightings.csv"
    assert old.exists() and rec.tables["sightings"].rows == []
    rec.new_row("events")
    rec.end_survey()
    with pytest.raises(ValueErrorMsg):
        rec.start_survey("NEAQ 2026-11 Leg 2")                # name already used -> clear error
    listed = {s["prefix"]: s for s in rec.list_surveys()}
    assert listed[old_prefix]["sightings"] == 1 and listed["NEAQ 2026-11 Leg 2"]["current"]
    rec.open_survey(old_prefix)
    assert rec.tables["sightings"].rows[0]["Species"] == "Fin whale"


def test_survey_names_with_odd_characters(rec):
    rec.close_survey()
    rec.start_survey('Leg [2] a/b: "test"?')
    p = rec.survey["prefix"]
    assert p == "Leg [2] a_b_ _test__"
    rec.new_row("sightings")
    rec.close_survey()
    rec.start_survey("Other")
    rec.open_survey(p)                                    # glob characters in the name still work
    assert len(rec.tables["sightings"].rows) == 1


def zread(z, suffix):
    zf = zipfile.ZipFile(z)
    return zf.read(next(n for n in zf.namelist() if n.endswith(suffix))).decode("utf-8")


def zcsv(z, suffix):
    import csv as _csv, io as _io
    return list(_csv.DictReader(_io.StringIO(zread(z, suffix))))


def test_track_and_export(rec, tmp_path):
    rec.cfg.settings["tracking_enabled"] = True
    rec.cfg.settings["tracking_interval"] = 1
    rec.new_row("effort", {"Effort": "ON"})
    rec.new_row("sightings", {"Species": "Fin whale", "Bearing": "10", "Distance": "0.5"})
    rec.new_row("marks", {"Name": "Buoy"}, lat=41.95, lon=-70.3)
    for i in range(3):
        rec._last_track_t = 0
        rec.tick_tracker()
    assert len(rec.track.points) == 4                               # Start point + 3
    assert [p["Effort"] for p in rec.track.points] == ["Start", "ON", "ON", "ON"]
    z = rec.export()
    names = zipfile.ZipFile(z).namelist()
    assert any(n.endswith("_track.csv") for n in names)
    assert any(n.endswith(".geojson") for n in names)
    assert any(n.endswith(".gpx") for n in names)
    assert any(n.split("/")[1] == "separate_csv" and n.endswith("_track.csv") for n in names)   # 0.124: its folder
    gj = json.loads(zread(z, ".geojson"))
    layers = {f["properties"]["layer"] for f in gj["features"]}
    assert "sightings" in layers and "marks" not in layers                # 0.124: waypoints only when asked for
    assert not any(n.endswith("waypoints.csv") for n in names) and "Buoy" not in zread(z, ".gpx")
    z = rec.export(["csv", "gpx", "geojson", "waypoints"])
    names = zipfile.ZipFile(z).namelist()
    assert any(n.endswith("separate_csv/waypoints.csv") for n in names) and "Buoy" in zread(z, ".gpx")
    assert "marks" in {f["properties"]["layer"] for f in json.loads(zread(z, ".geojson"))["features"]}
    one = rec.export(["waypoints"])
    assert one.name.startswith("waypoints_") and one.suffix == ".csv"     # on its own: the CSV, not in a folder


def test_clear_survey(rec):
    rec.new_row("sightings")
    p = rec.tables["sightings"].path
    rec.clear_survey()
    assert rec.survey is None and rec.tables["sightings"].rows == []
    assert not p.exists()


def test_config_files_created(tmp_path):
    """A new Spyhop folder: the setup in use in templates/current, and nothing at the top but folders
    (spyhop-local.json appears with the first setting saved)."""
    rec = Recorder(tmp_path)
    cur = tmp_path / "templates" / "current"
    for n in ("species", "event_types", "crew", "behaviors", "shortcuts"):
        assert (cur / f"{n}.csv").exists() and not (tmp_path / f"{n}.csv").exists()
    doc = json.loads((cur / "spyhop-config.json").read_text(encoding="utf-8"))
    assert sorted(doc["reports"]) == ["blue_whales.json", "dead_birds.json", "gear.json", "right_whales.json"]   # 0.96: the template's again
    assert sorted(rec.cfg.reports) == ["blue_whales.json", "dead_birds.json", "gear.json", "right_whales.json"]
    assert (tmp_path / "templates" / "saved").is_dir() and (tmp_path / "templates" / "backups").is_dir()
    for gone in ("settings", "reports", "display.csv"):
        assert not (tmp_path / gone).exists()
    rec.cfg.save_settings({"latlon_format": "DD", "follow_vessel": False, "mag_variation": "-14"})
    shared = json.loads((cur / "spyhop-config.json").read_text(encoding="utf-8"))["settings"]
    assert shared["mag_variation"] == "-14" and "latlon_format" not in shared      # 0.95: only the template's settings
    loc = json.loads((tmp_path / "spyhop-local.json").read_text(encoding="utf-8"))
    assert loc["settings"]["follow_vessel"] is False and loc["settings"]["latlon_format"] == "DD" and "mag_variation" not in loc["settings"]
    names = [s["name"] for s in rec.cfg.tile_sources]
    assert names[:2] == ["Seascape depths (feet)", "Esri Ocean"] and rec.cfg.tile_sources[0]["kind"] == "style"
    assert not any("OpenSeaMap" in n or "tiled" in n for n in names)


def test_source_priority():
    d = NmeaDecoder()
    d.priority = {"GPS A": 0, "GPS B": 1}
    a = with_checksum("GPRMC,120000,A,4200.000,N,07000.000,W,5.0,180.0,041126,,")
    b = with_checksum("GPRMC,120000,A,4100.000,N,07000.000,W,5.0,180.0,041126,,")
    d.feed(a, "GPS A")
    d.feed(b, "GPS B")
    assert d.state.lat == pytest.approx(42.0)       # B ignored while A is fresh
    d.state.updated -= 10                            # A goes quiet
    d.feed(b, "GPS B")
    assert d.state.lat == pytest.approx(41.0)
    d.feed(a, "GPS A")                               # A back: higher priority takes over
    assert d.state.lat == pytest.approx(42.0)


def test_mbtiles_and_bbox(tmp_path):
    import sqlite3
    from spyhop.config import Config
    from spyhop.tiles import TileService, tile_bbox_3857, lonlat_to_tile
    cfg = Config(tmp_path)
    png = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
    db = sqlite3.connect(cfg.charts_dir / "test.mbtiles")
    db.execute("CREATE TABLE metadata (name text, value text)")
    db.execute("CREATE TABLE tiles (zoom_level int, tile_column int, tile_row int, tile_data blob)")
    db.executemany("INSERT INTO metadata VALUES (?,?)", [("name", "Test chart"), ("format", "png"),
                   ("minzoom", "5"), ("maxzoom", "12"), ("bounds", "-71,41,-69,43")])
    x, y = lonlat_to_tile(-70.3, 41.9, 10)
    db.execute("INSERT INTO tiles VALUES (10, ?, ?, ?)", (x, (2 ** 10 - 1) - y, png))   # TMS row
    db.commit(); db.close()
    cfg.reload()
    ts = TileService(cfg)
    info = ts.mbtiles_info()[0]
    assert info["name"] == "Test chart" and info["maxzoom"] == 12 and info["bounds"][0] == -71
    data, ctype = ts.get_mbtile("test.mbtiles", 10, x, y)
    assert ctype == "image/png" and data == png
    assert ts.get_mbtile("test.mbtiles", 10, x + 1, y) is None
    assert tile_bbox_3857(0, 0, 0).startswith("-20037508")


def test_sighting_placed_on_map_gets_bearing_distance(rec):
    slat, slon = geo.destination(41.9, -70.333333, 120, 1852 * 0.7)
    row = rec.new_row("sightings", {"SigLat": f"{slat:.6f}", "SigLon": f"{slon:.6f}"})["row"]
    assert row["BrgRef"] == "M"
    assert float(row["Bearing"]) == pytest.approx(120 + 14.5, abs=1)      # true 120 -> magnetic with 14.5W var
    assert float(row["Distance"]) == pytest.approx(0.7, abs=0.01)
    assert float(row["SigLat"]) == pytest.approx(slat, abs=1e-6)          # the picked point is kept
    assert float(row["SigLon"]) == pytest.approx(slon, abs=1e-6)


@pytest.mark.parametrize("rel, clock", [(2, "12"), (-10, "12"), (92, "3"), (178, "6"), (268, "9")])
def test_sighting_placed_on_map_gets_a_clock_bearing(rec, rel, clock):
    """0.99: a point picked on the map with clock bearings: dead ahead is 12 (not 0), each hour 30°."""
    probe = rec.new_row("sightings", {})["row"]
    hdg = float(probe["VesHdg"] or 0)
    vlat, vlon = float(probe["PlatformLat"]), float(probe["PlatformLon"])
    slat, slon = geo.destination(vlat, vlon, (hdg + rel) % 360, 1852 * 0.5)
    row = rec.new_row("sightings", {"BrgRef": "C", "SigLat": f"{slat:.6f}", "SigLon": f"{slon:.6f}"})["row"]
    assert row["BrgRef"] == "C" and row["Bearing"] == clock, row


def test_track_speed_limit(rec):
    """0.99: a steady run faster than the platform's limit (50 kn shipboard, 200 kn aerial) is flagged; a normal one isn't."""
    from datetime import datetime, timedelta
    rec.set_meta({"platform_type": "Shipboard"})
    e = rec.new_row("effort", {**GOOD_EFFORT})["row"]
    t0 = datetime.fromisoformat(e["DateTime"])

    def run(kn):
        rec.track.clear()
        for i in range(1, 8):                                  # a point a minute, steaming north
            lat = 41.9 + i * kn / 60 / 60
            rec.track.append({"DateTime": (t0 + timedelta(minutes=i)).isoformat(), "PlatformLat": f"{lat:.6f}",
                              "PlatformLon": "-70.333333", "SOG": str(kn), "COG": "0", "Effort": "ON"})
        return [x for x in _qc(rec)["issues"] if x["check"] == "Trackline plausible" and "kn" in x["message"]]
    assert not run(20)
    fast = run(90)
    assert fast and "90 kn" in fast[0]["message"], fast
    rec.set_meta({"platform_type": "Aerial"})
    assert not run(90) and run(240)


@pytest.mark.parametrize("heading", [0, 45, 135, 270])
def test_simulator_fixed_heading(heading):
    sim = Simulator(lat=41.9, lon=-70.3, speed_kn=10, heading=heading)
    lat0, lon0 = sim.lat, sim.lon
    d = NmeaDecoder()
    for _ in range(600):
        for line in sim.step(1):
            d.feed(line)
    b = geo.initial_bearing(lat0, lon0, sim.lat, sim.lon)
    assert (b - heading + 540) % 360 - 180 == pytest.approx(0, abs=0.2)
    assert geo.haversine_m(lat0, lon0, sim.lat, sim.lon) / 1852 == pytest.approx(10 * 600 / 3600, rel=0.001)
    assert d.state.cog == pytest.approx(heading) and d.state.heading == pytest.approx(heading)


def test_simulator_heading_change_is_immediate_and_keeps_position():
    sim = Simulator(heading=0)
    for _ in range(60):
        sim.step(1)
    pos = (sim.lat, sim.lon)
    sim.heading = 90
    assert (sim.lat, sim.lon) == pos
    sim.step(1)
    assert geo.initial_bearing(*pos, sim.lat, sim.lon) == pytest.approx(90, abs=0.01)


def test_old_columns_migrated_with_backup(tmp_path):
    r = Recorder(tmp_path)
    r.start_survey("S")
    p = r.tables["sightings"].path
    # a file from the previous version: no FieldID, VesHdg visible
    old_hdr = [h for h in schema.headers("sightings") if h != "FieldID"] + ["SurfStuff"]
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(old_hdr)
        w.writerow(["abc123" if h == "RowID" else "7" if h == "SightNo" else "Fin whale" if h == "Species"
                    else "x" if h == "SurfStuff" else "" for h in old_hdr])
    r2 = Recorder(tmp_path)
    rows = r2.tables["sightings"].rows
    assert len(rows) == 1 and rows[0]["Species"] == "Fin whale" and rows[0]["SightNo"] == "7"
    assert rows[0]["FieldID"] == "" and rows[0]["RowID"] == "abc123"
    assert read_csv(p)[0]["Species"] == "Fin whale"                     # rewritten in the new layout
    assert list(read_csv(p)[0].keys()) == schema.headers("sightings")
    baks = [x for x in p.parent.iterdir() if x.name.startswith(p.name + ".bak-")]
    assert len(baks) == 1 and "SurfStuff" in baks[0].read_text(encoding="utf-8")
    assert any("SurfStuff" in n and "backup" in n for n in r2.notices)


def test_siglatlon_follow_vessel_without_bearing(rec):
    row = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    assert (row["SigLat"], row["SigLon"]) == (row["PlatformLat"], row["PlatformLon"])
    rid = row["RowID"]
    r = rec.edit("sightings", rid, {"PlatformLat": "41 55.0"})["row"]           # vessel corrected -> follows
    assert r["SigLat"] == r["PlatformLat"] == "41.916667"
    r = rec.edit("sightings", rid, {"Bearing": "90", "Distance": "1"})["row"]
    assert r["SigLat"] != r["PlatformLat"]
    r = rec.edit("sightings", rid, {"Distance": ""})["row"]               # bearing/distance removed -> back to vessel
    assert (r["SigLat"], r["SigLon"]) == (r["PlatformLat"], r["PlatformLon"])
    r = rec.edit("sightings", rid, {"SigLat": "41 56.0"})["row"]           # typed animal position is kept
    assert r["SigLat"] == "41.933333"
    r = rec.edit("sightings", rid, {"Notes": "x"})["row"]
    assert r["SigLat"] == "41.933333"


def test_utc_clock(rec):
    rec.cfg.settings["timezone"] = "UTC"
    row = rec.new_row("events")["row"]
    assert row["DateTime"].endswith("+00:00")
    r = rec.edit("events", f"other_events:{row['RowID']}", {"DateTime": "07:05"})["row"]      # 0.68: via Events
    assert r["DateTime"][11:] == "07:05:00+00:00"


def test_column_order_and_help():
    sk = schema.headers("sightings")
    assert sk.index("FieldID") == sk.index("Images") + 1
    assert "Observer" not in schema.headers("events")
    for tab, spec in schema.TABS.items():
        for c in spec["columns"]:
            if not c["hidden"]:
                assert c["help"], (tab, c["key"])


def test_reordered_columns_migrate(tmp_path):
    r = Recorder(tmp_path)
    r.start_survey("S")
    p = r.tables["other_events"].path
    old = ["RowID", "EventNo", "DateTime", "PlatformLat", "PlatformLon", "EventType", "ID", "Observer", "Notes", "Map"]
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(old)
        w.writerow(["e1", "1", "2026-11-04T10:00:00-05:00", "41.9", "-70.3", "CTD cast", "C-1", "OBS1", "n", "1"])
    r2 = Recorder(tmp_path)
    row = r2.tables["events"].rows[0]
    assert row["ID"] == "C-1" and row["EventType"] == "CTD cast" and "Observer" not in row
    assert any("Observer" in n for n in r2.notices)            # dropped data is called out


def test_no_survey_open_blocks_survey_tabs_but_not_marks(tmp_path):
    r = Recorder(tmp_path)
    assert r.survey is None and r.survey_info() is None
    for tab in ("sightings", "effort", "events"):
        with pytest.raises(ValueErrorMsg):
            r.new_row(tab)
    r.new_row("marks", {"Name": "Buoy"}, lat=41.9, lon=-70.3)       # marks belong to no survey
    r.cfg.settings["tracking_enabled"] = True
    r.tick_tracker()
    assert r.track.points == []
    with pytest.raises(ValueErrorMsg):
        r.export()


def test_start_row_rules(rec):
    t = rec.tables["effort"]
    start = t.rows[0]
    assert start["Effort"] == "Start" and start["PlatformLat"] and rec.tracking_on()
    assert not t.undo_stack                                        # Start can't be undone
    with pytest.raises(ValueErrorMsg):
        rec.edit("effort", start["RowID"], {"Effort": "ON"})       # first row stays Start
    with pytest.raises(ValueErrorMsg):
        rec.delete("effort", start["RowID"])
    with pytest.raises(ValueErrorMsg):
        rec.new_row("effort", {"Effort": "Start"})                 # Start only on the first row
    row = rec.new_row("effort", {"Effort": "ON"})["row"]
    rec.new_row("effort", {"Effort": "OFF"})
    with pytest.raises(ValueErrorMsg):
        rec.edit("effort", row["RowID"], {"Effort": "End"})        # End only on the last row
    rec.edit("effort", row["RowID"], {"Effort": "OFF"})
    rec.undo("effort"); rec.undo("effort"); rec.undo("effort")    # back to just Start
    assert [r["Effort"] for r in t.rows] == ["Start"]
    assert rec.undo("effort") is False                             # the Start row itself can't be undone
    assert [r["Effort"] for r in t.rows] == ["Start"]


def test_end_survey_and_reopen_by_deleting_end(rec):
    rec.new_row("effort", {"Effort": "ON"})
    rec.end_survey()
    info = rec.survey_info()
    assert info["ended"] and not info["active"] and not rec.tracking_on() and info["end_time"]
    assert rec.tables["effort"].rows[-1]["Effort"] == "End"
    for tab in ("sightings", "effort", "events"):
        with pytest.raises(ValueErrorMsg):
            rec.new_row(tab)                                       # ended: no new rows
    s = rec.tables["sightings"]
    rec.new_row("marks")
    end = rec.tables["effort"].rows[-1]
    rec.delete("effort", end["RowID"])                             # continue it
    assert rec.survey_active()
    rec.new_row("sightings")
    assert len(s.rows) == 1


def test_close_and_open_with_resume(rec):
    rec.new_row("sightings", {"Species": "Fin whale"})
    p = rec.survey["prefix"]
    rec.close_survey()
    assert rec.survey is None and not rec.tracking_on() and rec.tables["sightings"].rows == []
    assert rec.cfg.current_survey() is None
    listed = {s["prefix"]: s for s in rec.list_surveys()}
    assert listed[p]["active"] and not listed[p]["current"]
    rec.open_survey(p)          # 0.45: an active survey always records its track once open
    assert rec.tables["sightings"].rows[0]["Species"] == "Fin whale" and rec.tracking_on()
    rec.end_survey()
    assert not rec.tracking_on()
    rec.delete("effort", rec.tables["effort"].rows[-1]["RowID"])     # End deleted: active again
    assert rec.tracking_on()


def test_crash_recovery_asks_to_continue(tmp_path):
    r = Recorder(tmp_path)
    r.start_survey("Leg A")
    r.new_row("sightings", {"Species": "Fin whale"})
    assert r.tracking_on()
    # Spyhop is killed here; next start:
    r2 = Recorder(tmp_path)
    assert r2.survey["prefix"] == "Leg A" and r2.pending_resume == "Leg A"
    assert r2.tracking_on()                                        # 0.45: carries on recording; the window says so
    assert r2.bootstrap()["resume_prompt"] == "Leg A"
    r2.answer_resume("continue")
    assert r2.tracking_on() and r2.pending_resume is None
    r2.end_survey()
    r3 = Recorder(tmp_path)
    assert r3.survey["prefix"] == "Leg A" and r3.pending_resume is None   # ended: nothing to ask
    r3.answer_resume("close")
    assert r3.survey is None


def test_data_folder_is_always_inside_spyhops_folder(tmp_path):
    """0.45: the survey data folder can't be changed: always <Spyhop folder>/data (an old data_dir is ignored)."""
    (tmp_path / "app").mkdir()
    r = Recorder(tmp_path / "app")
    assert r.cfg.data_dir == tmp_path / "app" / "data" and not hasattr(r, "set_data_dir")
    r.cfg.save_settings({"data_dir": str(tmp_path / "usb")})
    assert Recorder(tmp_path / "app").cfg.data_dir == tmp_path / "app" / "data"


def test_survey_details_saved_remembered_and_exported(rec):
    m = rec.set_meta({"platform_name": "R/V Example", "platform_type": "shipboard", "organization": "NEAQ",
                      "chief_scientist": "A. Person", "bogus": "x"})
    assert m["platform_type"] == "Shipboard" and "bogus" not in m
    with pytest.raises(ValueErrorMsg):
        rec.set_meta({"platform_type": "Boat"})
    assert rec.survey_info()["meta"]["platform_name"] == "R/V Example"
    z = rec.export()
    assert any(n.endswith("Test_metadata.csv") for n in zipfile.ZipFile(z).namelist())
    rec.end_survey()
    rec.start_survey("Next leg")                                    # details carried over
    assert rec.read_meta()["organization"] == "NEAQ"
    rec.end_survey()
    rec.start_survey("Plane day", meta={"platform_type": "Aerial", "platform_name": "N123"})
    m2 = rec.read_meta()
    assert m2["platform_type"] == "Aerial" and m2["platform_name"] == "N123" and m2["organization"] == "NEAQ"
    assert rec.read_meta("Test")["platform_name"] == "R/V Example"   # older survey unchanged


def test_marks_shape_and_colour_per_row(rec):
    m = rec.new_row("marks", {"Name": "Buoy"}, lat=41.9, lon=-70.3)["row"]
    assert m["Shape"] == "Circle" and m["Color"] == "purple"
    r = rec.edit("marks", m["RowID"], {"Shape": "star", "Color": "ORANGE"})["row"]
    assert r["Shape"] == "Star" and r["Color"] == "orange"
    r = rec.edit("marks", m["RowID"], {"Color": "#FF8800"})["row"]
    assert r["Color"] == "#ff8800"
    with pytest.raises(ValueErrorMsg):
        rec.edit("marks", m["RowID"], {"Shape": "Hexagon"})
    with pytest.raises(ValueErrorMsg):
        rec.edit("marks", m["RowID"], {"Color": "chartreuse-ish"})


def test_chief_scientist_email(rec):
    m = rec.set_meta({"chief_scientist_email": " person@example.org "})
    assert m["chief_scientist_email"] == "person@example.org"
    with pytest.raises(ValueErrorMsg):
        rec.set_meta({"chief_scientist_email": "not an email"})
    assert rec.read_meta()["chief_scientist_email"] == "person@example.org"
    rec.end_survey()
    with pytest.raises(ValueErrorMsg):
        rec.start_survey("Bad email", meta={"chief_scientist_email": "nope"})
    assert not rec._survey_exists("Bad email")                       # nothing created
    rec.start_survey("Good", meta={"chief_scientist_email": ""})
    assert rec.read_meta()["chief_scientist_email"] == ""



def test_track_marks_start_and_end(rec):
    """Track points carry the effort state in force: Start until the first ON/OFF,
    then ON/OFF, and the last point (written at End survey) is End."""
    t = rec.track
    assert [p["Effort"] for p in t.points] == ["Start"]               # recorded the moment the survey starts
    rec._last_track_t = 0; rec.tick_tracker()
    assert t.points[-1]["Effort"] == "Start"                          # no ON/OFF row yet
    rec.new_row("effort", {"Effort": "ON"})
    rec._last_track_t = 0; rec.tick_tracker()
    rec.new_row("effort", {"Effort": "OFF"})
    rec._last_track_t = 0; rec.tick_tracker()
    rec.end_survey()
    assert [p["Effort"] for p in t.points] == ["Start", "Start", "ON", "OFF", "End"]
    rec._last_track_t = 0; rec.tick_tracker()                        # ended: no more points
    assert len(t.points) == 5
    on_disk = [r["Effort"] for r in read_csv(t.path)]
    assert on_disk == ["Start", "Start", "ON", "OFF", "End"]
    exported = zcsv(rec.export(["csv"]), "_track.csv")
    assert [r["Effort"] for r in exported] == on_disk               # same after recomputing from the Effort table


def test_export_leaves_out_rowid(rec):
    rec.new_row("sightings", {"Species": "Fin whale"})
    rec.new_row("events", {"EventType": "CTD cast"})
    rec.new_row("marks", {"Name": "Buoy"}, lat=41.9, lon=-70.3)
    z = rec.export(["csv", "merged", "waypoints"])
    for name in ("Test_sightings.csv", "Test_effort.csv", "Test_other_events.csv", "waypoints.csv", "Test_merged.csv"):
        rows = zcsv(z, "/" + name)
        assert rows and "RowID" not in rows[0], name
    assert zcsv(z, "/Test_sightings.csv")[0]["Species"] == "Fin whale"
    assert "RowID" in read_csv(rec.tables["sightings"].path)[0]     # Spyhop's own working file keeps it


def test_export_choices(rec):
    rec.new_row("effort", {"Effort": "ON", "SeaState": "2", "Port": "AB"})
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "2"})
    rec.new_row("events", {"EventType": "CTD cast", "ID": "C-1"})
    one = rec.export(["gpx"])                                       # one format: the file itself
    assert one.suffix == ".gpx" and one.exists() and one.read_text(encoding="utf-8").startswith("<?xml")
    gj = rec.export(["geojson"])
    assert gj.suffix == ".geojson" and json.loads(gj.read_text(encoding="utf-8"))["type"] == "FeatureCollection"
    merged = rec.export(["merged"])
    assert merged.name.startswith("Test_merged_") and merged.suffix == ".csv"
    rows = read_csv(merged)
    track = [r for r in rows if r["Record"] == "Track"]
    assert [r["Record"] for r in rows if r["Record"] != "Track"] == ["Effort", "Effort", "Sighting", "Event"]
    assert track and track[0]["Effort"] == "Start" and track[0]["PlatformLat"] and "SOG" in rows[0] and "COG" in rows[0]
    rows = [r for r in rows if r["Record"] != "Track"]
    s = rows[2]
    assert s["Species"] == "Fin whale" and s["Count"] == "2"
    assert s["Effort"] == "ON" and s["SeaState"] == "2" and s["Port"] == "AB"   # conditions carried to the sighting
    assert rows[3]["EventID"] == "C-1" and rows[3]["Effort"] == "ON" and rows[3]["Survey"] == "Test"
    rec._last_track_t = 0
    rec.tick_tracker()                                               # a point while ON: carries the conditions
    on = [r for r in read_csv(rec.export(["merged"])) if r["Record"] == "Track"][-1]
    assert on["Effort"] == "ON" and on["SeaState"] == "2" and on["Port"] == "AB" and on["SOG"] != ""
    html = "<!DOCTYPE html><html><body>summary</body></html>"
    z = rec.export(["gpx", "html"], html=html)                      # several: one zip
    assert z.suffix == ".zip" and zread(z, "_summary.html") == html
    with pytest.raises(ValueErrorMsg):
        rec.export([])
    with pytest.raises(ValueErrorMsg):
        rec.export(["pdf"])
    with pytest.raises(ValueErrorMsg):
        rec.export(["html"])                                        # the summary page must be supplied


def test_instruments_decoded():
    from spyhop.nmea import NmeaDecoder, with_checksum as w
    d = NmeaDecoder()
    for s in ["SDDPT,42.5,0.5,", "WIMWV,32.0,R,12.4,N,A", "WIMWV,40.0,T,10,M,A", "YXMTW,12.4,C",
              "WIMDA,29.92,I,1.0132,B,14.2,C,12.6,C,78.0,,10.3,C,220,T,235,M,11.2,N,5.8,M",
              "VWVHW,10,T,24.5,M,9.6,N,17.8,K", "ERRPM,E,2,1450,,A", "IIXDR,C,15.1,C,AIRTEMP,P,1.013,B,Barometer",
              "SDDBT,98.4,f,30.0,M,16.4,F", "IIMMB,29.9,I,1.012,B", "IIMHU,81,,,"]:
        d.feed(w(s), "udp")
    i = {k: v["value"] for k, v in d.instruments().items()}
    assert i["depth"] == 43.0 and i["depth_transducer"] == 30.0
    assert i["wind_app_angle"] == 32 and i["wind_app_speed"] == 12.4
    assert abs(i["wind_true_speed"] - 11.2) < 0.01 and i["wind_true_dir"] == 220
    assert i["stw"] == 9.6 and i["rpm_engine_2"] == 1450
    assert i["water_temp"] == 12.6 and i["air_temp"] == 15.1 and i["humidity"] == 81
    assert i["pressure"] == 1012.0
    assert d.instruments()["rpm_engine_2"]["group"] == "Engine"


def test_raw_nmea_log(rec):
    from spyhop.nmea import with_checksum as w
    st = rec.set_raw_logging(True, True)
    assert st["on"]
    rec.decoder.feed(w("GPRMC,120000,A,4154.0,N,07020.0,W,10.0,90.0,051126,14.5,W"), "udp:10110")
    rec.decoder.feed(w("SDDPT,42.5,0.5,"), "udp:10110")
    st = rec.raw_log_status()
    assert st["lines"] == 2 and st["name"].startswith("Test_nmea_")
    lines = open(st["path"]).read().splitlines()
    t, src, sentence = lines[0].split("\t")
    assert t.endswith("Z") and src == "udp:10110" and sentence.startswith("$GPRMC")
    rec.set_raw_logging(timestamps=False)                       # new file, plain NMEA
    rec.decoder.feed(w("SDDPT,40.0,0.5,"), "udp")
    st2 = rec.raw_log_status()
    assert open(st2["path"]).read().startswith("$SDDPT")
    rec.close_survey()                                         # 0.97: only while a survey is open
    st3 = rec.raw_log_status()
    assert not st3["on"] and not st3["survey"] and st3["folder"] == "" and rec.decoder.raw_logger is None
    assert not (rec.cfg.data_dir / "nmea_logs").exists() and rec.cfg.export_dir is None
    rec.set_raw_logging(False)
    assert not rec.raw_log_status()["on"] and rec.decoder.raw_logger is None


def _qc(rec):
    from spyhop.qc import run_qc
    return run_qc(rec)


def _complete_meta(rec):
    rec.set_meta({"platform_name": "R/V Test", "platform_type": "Shipboard", "organization": "NEAQ",
                  "chief_scientist": "A. Person", "chief_scientist_email": "a@example.org"})


GOOD_EFFORT = {"Effort": "ON", "Visibility": "10+ nm", "SeaState": "2", "Cloud": "Clear", "Weather": "Clear", "Glare": "None",
               "Port": "OBS1", "Recorder": "OBS2", "Starboard": "OBS3"}
GOOD_SIGHTING = {"Species": "Fin whale", "Count": "2", "Calves": "0", "NumConf": "Exact", "IDrel": "Definite",
                 "Observer": "OBS1", "Images": "None"}


def test_qc_clean_survey(rec):
    _complete_meta(rec)
    rec.new_row("effort", GOOD_EFFORT)
    rec.new_row("sightings", GOOD_SIGHTING)
    rec.new_row("events", {"EventType": "CTD cast"})
    rec.end_survey()
    r = _qc(rec)
    assert r["counts"]["error"] == 0 and r["counts"]["warning"] == 0, r["issues"]


def test_qc_finds_problems(rec):
    rec.new_row("effort", {**GOOD_EFFORT, "Starboard": "OBS1", "SeaState": ""})          # OBS1 twice, sea state blank
    s = rec.new_row("sightings", {**GOOD_SIGHTING, "Count": "2", "Calves": "3", "Bearing": "45",
                                  "Distance": "40", "DistUnit": "nm", "Observer": "OBS4"})["row"]
    rec.new_row("sightings", {"Species": "Fin whale"})                                  # most fields blank
    rec.edit("sightings", s["RowID"], {"PlatformLat": "42.5"})                               # typo, far from the track
    rec.new_row("events", {"EventType": "Mooring deployed"})
    # a track point after the rows, so the trackline covers their time however slowly the test ran
    # (0.61.3: on a slow machine the rows fell after the only track point, the one at Start, and weren't checked)
    from datetime import timedelta
    p0 = rec.track.points[0]
    rec.track.append({**p0, "DateTime": (rec.now() + timedelta(seconds=2)).isoformat(timespec="seconds")})
    r = _qc(rec)
    got = {(x["check"], x["column"]) for x in r["issues"]}
    msgs = " | ".join(x["message"] for x in r["issues"])
    assert ("Survey details complete", "platform_name") in got
    assert ("Survey ended", "") in got
    assert ("Blank cells", "SeaState") in got
    assert ("Blank cells", "Count") in got and ("Blank cells", "Observer") in got
    assert ("Observers in one position at a time", "Port") in got
    assert ("Rules", "Count") in got               # the default rule: Num ≥ Calves (0.52; a built-in check before)
    assert ("Plausible bearings and distances", "Distance") in got and "40.0 nm" in msgs
    assert ("Positions match the trackline", "PlatformLat") in got
    assert ("Sighting observer on watch", "Observer") in got
    assert not any(x["column"] in ("Behaviors", "FieldID", "Notes", "ID") for x in r["issues"] if x["check"] == "Blank cells")
    assert r["counts"]["error"] >= 5 and r["issues"][0]["level"] == "error"
    first = next(x for x in r["issues"] if x["check"] == "Rules")
    assert first["tab"] == "sightings" and first["row_id"] == s["RowID"] and first["label"] == "Sighting 1"


def test_qc_land_and_track():
    from spyhop import qc
    assert qc.on_land(42.35, -71.06)            # Boston
    assert not qc.on_land(41.9, -70.33)         # Cape Cod Bay
    assert not qc.on_land(42.0, -40.0)          # mid-Atlantic


def test_merged_effort_with_odd_times(rec):
    from datetime import datetime, timezone
    # times typed or saved by Excel in other forms still line up with their effort rows
    e = rec.new_row("effort", {"Effort": "ON", "SeaState": "3", "Port": "AB"})["row"]
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})["row"]
    t = datetime.fromisoformat(e["DateTime"]).astimezone(timezone.utc)
    rec.tables["effort"].rows[-1]["DateTime"] = t.strftime("%Y-%m-%d %H:%M:%SZ")      # space + Z
    hdr, rows = rec.merged_rows()
    sight = next(r for r in rows if r["Record"] == "Sighting")
    assert sight["Effort"] == "ON" and sight["SeaState"] == "3" and sight["Port"] == "AB"
    # a sighting before any effort row says so
    rec.tables["sightings"].rows.insert(0, {**s, "RowID": "x", "DateTime": "2020-01-01T00:00:00+00:00"})
    hdr, rows = rec.merged_rows()
    assert rows[0]["Record"] == "Sighting" and rows[0]["Effort"] == "no effort row yet"


def test_instrument_history(rec):
    import time as _t
    from spyhop.nmea import with_checksum as w
    rec.decoder.feed(w("SDDPT,42.5,0.5,"), "udp")
    rec.decoder.feed(w("WIMWV,350.0,T,10,N,A"), "udp")
    rec.decoder.feed(w("GPGGA,120000,4154.0,N,07020.0,W,1,09,0.9,5.0,M,-33.0,M,,"), "udp")   # gps fix text isn't plotted
    rec.sample_instruments()
    rec.decoder.feed(w("SDDPT,44.0,0.5,"), "udp")
    rec.sample_instruments()
    h = rec.instrument_history("depth")
    assert [v for _, v in h["points"]] == [43.0, 44.5] and h["unit"] == "m" and h["start"]
    assert rec.instrument_history("wind_true_angle")["angle"] is True
    assert rec.instrument_history("gps_quality")["points"] == []
    # saved with the survey and read back when it's opened again
    p = rec._inst_path()
    assert p.exists() and "depth" in p.read_text(encoding="utf-8")
    prefix = rec.survey["prefix"]
    rec.close_survey()
    rec.open_survey(prefix)
    assert len(rec.instrument_history("depth")["points"]) == 2
    # stale readings aren't saved
    rec.decoder.inst["depth"]["t"] = _t.time() - 60
    rec.sample_instruments()
    assert len(rec.instrument_history("depth")["points"]) == 2
    assert "Test_nmea.csv" in {n.split("/")[-1] for n in zipfile.ZipFile(rec.export(["csv"])).namelist()}


def test_negative_bearings(rec):
    row = rec.new_row("sightings", {"BrgRef": "R", "Bearing": "-10", "Distance": "1", "DistUnit": "km"})["row"]
    assert row["Bearing"] == "350"                                       # 10° to port
    b = geo.initial_bearing(41.9, -70.333333, float(row["SigLat"]), float(row["SigLon"]))
    assert b == pytest.approx(35, abs=0.05)                              # heading 045 − 10
    assert rec.edit("sightings", row["RowID"], {"Bearing": "-360"})["row"]["Bearing"] == "0"
    assert rec.edit("sightings", row["RowID"], {"Bearing": "-0.5"})["row"]["Bearing"] == "359.5"
    with pytest.raises(ValueErrorMsg):
        rec.edit("sightings", row["RowID"], {"Bearing": "-400"})


def test_past_survey_as_overlay(rec):
    rec.cfg.settings["tracking_enabled"] = True
    rec.new_row("effort", {"Effort": "ON"})
    rec.new_row("sightings", {"Species": "North Atlantic right whale", "Count": "3", "Calves": "1", "FieldID": "Eg-1", "Bearing": "10", "Distance": "0.5"})
    rec.new_row("events", {"EventType": "Other", "ID": "X1"})
    for _ in range(3):
        rec._last_track_t = 0
        rec.tick_tracker()
    rec.new_row("effort", {"Effort": "OFF"})
    rec._last_track_t = 0
    rec.tick_tracker()
    rec.end_survey()
    rec.close_survey()
    name, gj = rec.survey_overlay("Test")
    assert name == "Survey - Test.geojson"
    kinds = [f["geometry"]["type"] for f in gj["features"]]
    assert "LineString" in kinds and kinds.count("Point") == 2
    sight = next(f for f in gj["features"] if f["properties"]["name"].startswith("S1"))
    assert sight["properties"]["number"] == "3 + 1 calves" and sight["properties"]["FieldID"] == "Eg-1"
    ev = next(f for f in gj["features"] if f["properties"]["name"].startswith("Other event_1"))      # 0.90: type and number (was E1); 0.94: with the prefix
    assert ev["properties"]["ID"] == "X1"
    on = [f for f in gj["features"] if f["geometry"]["type"] == "LineString" and f["properties"]["Effort"] == "ON"]
    assert on and on[0]["properties"]["dash"] is None
    json.dumps(gj)                                         # writable as a file
    with pytest.raises(ValueError):
        rec.survey_overlay("Nope")


def test_qc_duplicates_fieldids_and_visibility(rec):
    _complete_meta(rec)
    rec.new_row("effort", {**GOOD_EFFORT, "Visibility": "2 nm"})
    a = rec.new_row("sightings", {**GOOD_SIGHTING, "FieldID": "A", "Bearing": "10", "Distance": "0.5", "DistUnit": "nm"})["row"]
    rec.new_row("sightings", {**GOOD_SIGHTING, "FieldID": "B", "Bearing": "12", "Distance": "0.6", "DistUnit": "nm"})   # same species, seconds apart
    rec.new_row("sightings", {**GOOD_SIGHTING, "Species": "North Atlantic right whale", "FieldID": "A",
                              "Bearing": "200", "Distance": "3", "DistUnit": "nm"})                    # FieldID A reused; beyond 2 nm
    r = _qc(rec)
    checks = [x["check"] for x in r["issues"]]
    assert "FieldIDs consistent" not in checks
    assert "No duplicate records" not in checks
    far = [x for x in r["issues"] if x["check"] == "Distance within visibility"]
    assert len(far) == 1 and "3.00 nm" in far[0]["message"] and "(2 nm)" in far[0]["message"]
    # the very same record entered twice is still caught
    rec.tables["sightings"].add({**a, "RowID": "", "SightNo": "9"})
    r = _qc(rec)
    assert [x["label"] for x in r["issues"] if x["check"] == "No duplicate records"] == ["Sighting 9"]


def test_track_break_fix(rec):
    from datetime import datetime, timedelta
    e = rec.new_row("effort", {**GOOD_EFFORT})["row"]
    t0 = datetime.fromisoformat(e["DateTime"])

    def pt(sec, lat, lon):
        rec.track.append({"DateTime": (t0 + timedelta(seconds=sec)).isoformat(), "PlatformLat": f"{lat:.6f}", "PlatformLon": f"{lon:.6f}",
                          "SOG": "10", "COG": "0", "Effort": "ON"})
    pt(10, 41.90, -70.333333); pt(20, 41.9005, -70.333333)
    pt(30, 42.20, -70.333333)                     # an 18 nm jump in 10 s
    pt(40, 42.2005, -70.333333); pt(400, 42.21, -70.333333)   # then 6 min with no points
    r = _qc(rec)
    tr = [x for x in r["issues"] if x["check"] == "Trackline plausible"]
    assert len(tr) == 2 and all(x["fix"] and x["fix"]["kind"] == "track_break" for x in tr), tr
    res = rec.insert_track_break(tr[0]["fix"]["t0"], tr[0]["fix"]["t1"])
    assert res["added"] == 2
    effs = [r_["Effort"] for r_ in rec.tables["effort"].rows]
    assert effs == ["Start", "ON", "ERROR", "ON"]
    # 0.121: numbered like Add row and Insert row (the next EffNo), not left blank
    assert [r_["EffNo"] for r_ in rec.tables["effort"].rows] == ["1", "2", "3", "4"]
    err = rec.tables["effort"].rows[2]
    assert err["PlatformLat"] == "41.900500" and err["Visibility"] == "10+ nm"
    # one second after the last good track point (t0 + 20 s), so it sorts after it in the merged export
    assert datetime.fromisoformat(err["DateTime"]) == t0 + timedelta(seconds=21)
    merged = [m for m in rec.merged_rows()[1] if m.get("Record") in ("Effort", "Track")]
    i_err = next(i for i, m in enumerate(merged) if m.get("Effort") == "ERROR" and m.get("Record") == "Effort")
    assert any(m.get("Record") == "Track" and datetime.fromisoformat(m["DateTime"]) == t0 + timedelta(seconds=20) for m in merged[:i_err])
    with pytest.raises(ValueErrorMsg):
        rec.insert_track_break(tr[0]["fix"]["t0"], tr[0]["fix"]["t1"])      # already marked
    r = _qc(rec)
    tr2 = [x for x in r["issues"] if x["check"] == "Trackline plausible"]
    assert len(tr2) == 1 and "No track points" in tr2[0]["message"]
    # 0.45: the limits are the Error check's own (120 s; 50 kn since 0.47, 200 kn for aerial)
    from spyhop.qc import track_limit_defaults
    assert r["track_limits"]["gap_s"] == 120 and r["track_limits"]["speed_kn"] == 50      # 0.47: shipboard (and unset) 50 kn
    rec.set_meta({"platform_type": "Aerial"})
    assert track_limit_defaults(rec)["speed_kn"] == 200
    assert "track_break_kn" not in rec.cfg.settings and "track_break_kn" not in __import__("spyhop.config", fromlist=["x"]).LOCKED_SETTINGS
    assert rec._track_state(datetime.fromisoformat(err["DateTime"]) + timedelta(seconds=5)) == "ERROR"


def test_clock_settings_and_zone_guess(rec):
    from spyhop.config import clean_timezone
    from spyhop import tzguess
    assert clean_timezone("UTC-3:30") == "UTC-03:30" and clean_timezone("utc+5") == "UTC+05:00"
    assert clean_timezone("auto") == "auto" and clean_timezone("GMT") == "UTC" and clean_timezone("Europe/Paris") == "local"
    rec.cfg.save_settings({"timezone": "UTC-03:30"})
    assert rec.now().utcoffset().total_seconds() == -3.5 * 3600
    assert tzguess.nautical_zone(-70.3) == "Etc/GMT+5" and tzguess.nautical_zone(100) == "Etc/GMT-7"
    if tzguess.tzfpy is None:
        pytest.skip("tzfpy not installed")
    assert tzguess.zone_at(41.9, -70.33) == ("America/New_York", "position")
    assert tzguess.zone_at(41.3, -69.0)[0] == "America/New_York"            # at sea, 40 nm off: the coast's zone
    assert tzguess.zone_at(38.0, -50.0) == ("Etc/GMT+3", "nautical zone")   # mid-ocean
    rec.cfg.save_settings({"timezone": "auto"})
    assert rec.clock_info()["zone"] == "America/New_York"                   # the fixture's GPS is in Cape Cod Bay


def test_track_glitch_away_and_back_is_one_break(rec):
    from datetime import datetime, timedelta
    e = rec.new_row("effort", {**GOOD_EFFORT})["row"]
    t0 = datetime.fromisoformat(e["DateTime"])
    for sec, lat in [(10, 41.9), (20, 41.9005), (30, 42.3), (40, 42.3), (50, 41.901), (60, 41.9015)]:
        rec.track.append({"DateTime": (t0 + timedelta(seconds=sec)).isoformat(), "PlatformLat": f"{lat:.6f}", "PlatformLon": "-70.333333",
                          "SOG": "10", "COG": "0", "Effort": "ON"})
    tr = [x for x in _qc(rec)["issues"] if x["check"] == "Trackline plausible"]
    assert len(tr) == 1 and "and back" in tr[0]["message"]
    rec.insert_track_break(tr[0]["fix"]["t0"], tr[0]["fix"]["t1"])
    assert [r["Effort"] for r in rec.tables["effort"].rows] == ["Start", "ON", "ERROR", "ON"]
    assert not [x for x in _qc(rec)["issues"] if x["check"] == "Trackline plausible"]


def test_track_glitch_of_one_second_points(rec):
    """0.83: with 1 s track points, Fix's ERROR row (one second after the last good point) falls in the same second
    as the bad point; the export marks that point ERROR (it kept its recorded ON before)."""
    from datetime import datetime, timedelta
    e = rec.new_row("effort", {**GOOD_EFFORT})["row"]
    t0 = datetime.fromisoformat(e["DateTime"])
    for sec, lat in [(10, 41.9), (11, 41.90005), (12, 42.3), (13, 41.90015), (14, 41.9002)]:
        rec.track.append({"DateTime": (t0 + timedelta(seconds=sec)).isoformat(), "PlatformLat": f"{lat:.6f}", "PlatformLon": "-70.333333",
                          "SOG": "10", "COG": "0", "Effort": "ON"})
    tr = [x for x in _qc(rec)["issues"] if x["check"] == "Trackline plausible"]
    assert len(tr) == 1
    rec.insert_track_break(tr[0]["fix"]["t0"], tr[0]["fix"]["t1"])
    err = next(r for r in rec.tables["effort"].rows if r["Effort"] == "ERROR")
    assert datetime.fromisoformat(err["DateTime"]) == t0 + timedelta(seconds=12)
    states = [p["Effort"] for p in rec._export_track()][-5:]
    assert states == ["ON", "ON", "ERROR", "ON", "ON"], states


# ---------------------------------------------------------------- 0.9.0
def test_na_observer_in_several_positions(rec):
    _complete_meta(rec)
    rec.new_row("effort", {**GOOD_EFFORT, "Port": "NA", "Recorder": "NA", "Starboard": "OBS1"})
    issues = [x for x in _qc(rec)["issues"] if x["check"] == "Observers in one position at a time"]
    assert not issues
    rec.new_row("effort", {**GOOD_EFFORT, "Port": "OBS1", "Recorder": "NA", "Starboard": "OBS1"})
    issues = [x for x in _qc(rec)["issues"] if x["check"] == "Observers in one position at a time"]
    assert len(issues) == 1 and "OBS1" in issues[0]["message"]
    assert any(o["name"] == "NA" for o in rec.cfg.lists["crew"])


def test_report_pdf_when_a_browser_is_available(rec, tmp_path):
    from spyhop import browser, reports
    import os
    if not os.environ.get("SPYHOP_CHROME") or browser.find_chrome() is None:
        pytest.skip("set SPYHOP_CHROME to a Chrome / Edge / headless-shell binary to test PDFs")
    gear = next(f for f in reports.load(rec.cfg)[0] if f["name"] == "Gear")
    page = reports.to_html(rec, reports.run(rec, gear))
    p = browser.html_to_pdf(page, tmp_path / "gear.pdf", 300)
    assert p.read_bytes()[:5] == b"%PDF-"


# ---------------------------------------------------------------- 0.9.2: updates
def _fake_github(tmp_path, version="9.9.0", releases=True, drop="spyhop/geo.py"):
    """A local stand-in for the GitHub API: a release (or only the main branch) of a newer Spyhop."""
    import http.server, threading, io as _io, base64 as _b64
    from spyhop import updater
    src = Path(updater.__file__).resolve().parent.parent
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        top = "hansenjohnson-spyhop-abc1234/"
        for rel in updater._program_files(src):
            data = (src / rel).read_bytes()
            if rel.as_posix() == "spyhop/__init__.py":
                data = re.sub(rb'__version__ = "[^"]+"', f'__version__ = "{version}"'.encode(), data)
            if rel.as_posix() == drop:
                continue                                   # pretend the new version dropped a file
            zi = zipfile.ZipInfo(top + rel.as_posix())
            zi.external_attr = ((0o755 if rel.suffix in (".command", ".sh") else 0o644) << 16)
            z.writestr(zi, data)
        z.writestr(top + "NEWFILE.md", b"new")
    zbytes = buf.getvalue()
    init = f'__version__ = "{version}"\n'.encode()
    changelog = f"# Changelog\n\n## {version} — 2026-12-01\n\n- Something new.\n\n## 0.1.0 — 2026-01-01\n\n- Old.\n".encode()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            port = self.server.server_address[1]
            if self.path.endswith("/releases/latest"):
                if not releases:
                    self.send_error(404); return
                body = json.dumps({"tag_name": f"v{version}", "body": "- Release notes", "html_url": "https://example/rel",
                                   "zipball_url": f"http://127.0.0.1:{port}/repo/zipball/v{version}",
                                   "published_at": "2026-12-01T00:00:00Z"}).encode()
            elif "/contents/spyhop/__init__.py" in self.path:
                body = json.dumps({"content": _b64.b64encode(init).decode()}).encode()
            elif "/contents/CHANGELOG.md" in self.path:
                body = json.dumps({"content": _b64.b64encode(changelog).decode()}).encode()
            elif "/zipball/" in self.path:
                body = zbytes
            else:
                self.send_error(404); return
            self.send_response(200); self.end_headers(); self.wfile.write(body)
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/repo"


def test_update_check_and_install(tmp_path, monkeypatch, rec):
    from spyhop import updater
    assert updater.is_newer("v0.10.0", "0.9.1") and not updater.is_newer("0.9.1", "0.9.1") and not updater.is_newer("x", "0.9.1")
    srv, api_url = _fake_github(tmp_path)
    try:
        monkeypatch.setattr(updater, "API", api_url)
        info = updater.check()
        assert info["newer"] and info["latest"] == "9.9.0" and info["source"] == "release" and "Release notes" in info["notes"]
        # install into a copy of the program folder, never into the real one
        prog = tmp_path / "prog"
        shutil.copytree(updater.PROGRAM_DIR, prog, ignore=shutil.ignore_patterns(".venv", ".git", "__pycache__", ".pytest_cache"))
        (prog / ".venv").mkdir()
        (prog / ".venv" / "keep.txt").write_text("mine", encoding="utf-8")
        monkeypatch.setattr(updater, "PROGRAM_DIR", prog)
        monkeypatch.setattr(updater, "_install_packages", lambda: "stubbed")
        res = updater.install(rec.cfg, info)
        assert res["installed"] == "9.9.0" and Path(res["backup"]).exists()
        assert '__version__ = "9.9.0"' in (prog / "spyhop" / "__init__.py").read_text(encoding="utf-8")
        assert (prog / "NEWFILE.md").read_text(encoding="utf-8") == "new"
        assert not (prog / "spyhop" / "geo.py").exists()                 # dropped by the new version
        assert (prog / ".venv" / "keep.txt").read_text(encoding="utf-8") == "mine"         # the environment is left alone
        assert os.access(prog / "Start Spyhop (Mac).command", os.X_OK)
        with zipfile.ZipFile(res["backup"]) as z:
            assert "spyhop/spyhop/geo.py" in z.namelist()                  # the old version is in the backup
        with pytest.raises(updater.UpdateError):
            updater.install(rec.cfg, {**info, "newer": False})
    finally:
        srv.shutdown()


def test_update_check_without_releases_uses_main(monkeypatch):
    from spyhop import updater
    srv, api_url = _fake_github(None, version="9.9.1", releases=False)
    try:
        monkeypatch.setattr(updater, "API", api_url)
        info = updater.check()
        assert info["source"] == "main" and info["latest"] == "9.9.1" and info["newer"]
        assert "Something new" in info["notes"] and "Old." not in info["notes"]
    finally:
        srv.shutdown()
    monkeypatch.setattr(updater, "API", "http://127.0.0.1:9")            # nothing listening
    with pytest.raises(updater.UpdateError):
        updater.check()


def test_keep_awake(tmp_path, monkeypatch):
    """The keep-awake request follows the setting and the survey, and a failure doesn't retry every tick."""
    from spyhop import awake
    from spyhop.server import App

    calls = []
    monkeypatch.setattr(awake.KeepAwake, "_start", lambda self, mode: calls.append(("start", mode)))
    monkeypatch.setattr(awake.KeepAwake, "_stop", lambda self: calls.append(("stop",)))
    monkeypatch.setattr(awake.KeepAwake, "method", lambda self: "test")

    app = App(tmp_path)
    rec, s = app.rec, app.rec.cfg.settings
    assert s["keep_awake"] == "survey" and s["keep_screen_on"] is False
    app.sync_awake()
    assert app.awake.mode is None and not any(c[0] == "start" for c in calls)   # no survey yet

    rec.start_survey("Awake test")
    app.sync_awake()
    assert app.awake.mode == "system" and ("start", "system") in calls
    n = len(calls)
    app.sync_awake()
    assert len(calls) == n                                  # nothing changes: nothing is redone

    rec.cfg.save_settings({"keep_screen_on": True})
    app.sync_awake()
    assert app.awake.mode == "display"

    rec.end_survey()
    app.sync_awake()
    assert app.awake.mode is None                           # ended: normal sleep again

    rec.cfg.save_settings({"keep_awake": "always"})
    app.sync_awake()
    assert app.awake.mode == "display"
    rec.cfg.save_settings({"keep_awake": "nonsense"})
    assert s["keep_awake"] == "survey"                      # unknown values fall back to the default
    rec.cfg.save_settings({"keep_awake": "off"})
    app.sync_awake()
    assert app.awake.mode is None
    app.awake.release()

    # a helper that fails: reported once, then not retried until RETRY_S has passed
    def boom(self, mode):
        calls.append(("try", mode))
        raise RuntimeError("no power manager here")
    monkeypatch.setattr(awake.KeepAwake, "_start", boom)
    k = awake.KeepAwake()
    k.set("system")
    assert k.mode is None and "no power manager" in k.status()["error"]
    tries = sum(c[0] == "try" for c in calls)
    k.set("system")
    assert sum(c[0] == "try" for c in calls) == tries
    k.set(None)
    assert k.status()["error"] == ""


def test_summary_pdf_uses_printed_page(tmp_path, monkeypatch):
    """Export: the summary's PDF is printed from the page made for printing, its HTML stays the interactive one."""
    import zipfile
    from spyhop import recorder as recmod
    printed = []
    monkeypatch.setattr(recmod, "_pdf_bytes", lambda page, wait_ms=3000: printed.append((page, wait_ms)) or b"%PDF-1.4 fake")
    rec = Recorder(tmp_path)
    rec.start_survey("PdfPage")
    html, html_pdf = "<!DOCTYPE html><p>interactive</p>", "<!DOCTYPE html><p>printed</p>"
    z = rec.export(["html"], html, ["html", "pdf"], html_pdf)
    with zipfile.ZipFile(z) as f:
        names = f.namelist()
        page = f.read(next(n for n in names if n.endswith("_summary.html"))).decode()
    assert page == html and any(n.endswith("_summary.pdf") for n in names)
    assert printed == [(html_pdf, 6000)]
    printed.clear()
    rec.export(["html"], html, ["pdf"])          # an older window that sends no printed page
    assert printed == [(html, 6000)]


def _template_zip(files: dict, top: str = "") -> bytes:
    import io as _io, zipfile as _zf
    buf = _io.BytesIO()
    with _zf.ZipFile(buf, "w") as z:
        for n, text in files.items():
            z.writestr(top + n, text)
    return buf.getvalue()


def _serve(routes: dict):
    """A local web server: {path: (status, content-type, bytes)}. Returns (base url, stop)."""
    import http.server, threading as _th

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            st, ct, body = routes.get(self.path.split("?")[0], (404, "text/plain", b"nope"))
            self.send_response(st)
            self.send_header("Content-Type", ct)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    _th.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}", srv.shutdown




def test_save_lists_and_shortcuts(tmp_path):
    from spyhop.config import Config, clean_combo
    cfg = Config(tmp_path)
    rows = [{"name": "Fin whale", "color": "royalblue", "code": "FIWH"},
            {"name": "", "color": "", "code": ""},                       # blank: dropped
            {"name": "Sei whale", "color": "#00aa88", "code": "SEWH", "extra": "x", "shown": "no"}]
    cfg.save_list("species", rows)
    assert [s["name"] for s in cfg.lists["species"]] == ["Fin whale", "Sei whale", "Other"]
    assert [s["shown"] for s in cfg.lists["species"]] == ["yes", "no", "yes"]          # 0.75: blank Shown = yes
    for bad, words in (([{"name": "A", "code": "X"}, {"name": "a", "code": "Y"}], "already used"),
                       ([{"name": "A", "color": "not a color!"}], "isn't a color"),
                       ([{"name": "A", "shown": "maybe"}], "Shown must be yes or no"),
                       ([{"name": "", "code": "X"}], "Label is empty"),
                       ([], "can't be empty")):
        with pytest.raises(ValueError, match=words):
            cfg.save_list("species", bad)
    assert [s["name"] for s in cfg.lists["species"]] == ["Fin whale", "Sei whale", "Other"]   # unchanged
    # 0.75: codes may repeat (several labels export as one code)
    cfg.save_list("behaviors", [{"name": "Surface feed", "code": "54"}, {"name": "Subsurface feed", "code": "54"}])
    assert [b["code"] for b in cfg.lists["behaviors"]] == ["54", "54", ""]
    # values are numbers; the effort list's Leg_ID is a leg (Start, End and ERROR are always off watch)
    with pytest.raises(ValueError, match="must be a number"):
        cfg.save_list("visibility", [{"name": "far", "value": "lots"}])
    cfg.save_list("visibility", [{"name": "Near", "value": "0,5"}, {"name": "Far", "value": "10"}])
    assert [v["value"] for v in cfg.lists["visibility"]] == ["0.5", "10"]            # no Other in the closed lists
    eff = [dict(r) for r in cfg.lists["effort"]]
    eff[0]["code"], eff[0]["status"] = "S", "on"                     # 0.81: codes written in; Start is always off
    eff[1]["code"] = "TR7"
    cfg.save_list("effort", eff)
    assert (cfg.lists["effort"][0]["code"], cfg.lists["effort"][0]["status"], cfg.lists["effort"][1]["code"]) == ("S", "off", "TR7")
    cfg.save_list("crew", [{"name": "HJ", "full_name": "Hansen Johnson"}, {"name": "NA", "full_name": "None"}])
    assert cfg.lists["crew"][0]["full_name"] == "Hansen Johnson"
    with pytest.raises(ValueError):
        cfg.save_list("nonsense", [{"name": "A"}])

    assert clean_combo("shift+mod+r") == "Mod+Shift+R" and clean_combo("alt+ArrowLeft") == "Alt+ArrowLeft"
    assert clean_combo("f2") == "F2" and clean_combo("Ctrl+Shift++") == "Mod+Shift++"
    for bad in ("R", "Shift+R", "Hyper+R", ""):
        with pytest.raises(ValueError):
            clean_combo(bad)
    tabs = {"sightings": {"Species", "Obs"}, "effort": set(), "events": {"EventType"}, "marks": set()}
    cfg.save_shortcuts([{"combo": "shift+mod+b", "action": "add:sightings", "prefill": "Species=Fin whale;Obs=HJ"},
                        {"combo": "Mod+1", "action": "tab:sightings"}, {"combo": "", "action": "", "prefill": ""}], tabs)
    assert cfg.shortcuts == [{"combo": "Mod+Shift+B", "action": "add:sightings", "prefill": "Species=Fin whale;Obs=HJ", "focus": ""},
                             {"combo": "Mod+1", "action": "tab:sightings", "prefill": "", "focus": ""}]
    for bad, words in (([{"combo": "Mod+1", "action": "undo"}, {"combo": "mod+1", "action": "redo"}], "already used"),
                       ([{"combo": "Mod+1", "action": "fly"}], "isn't an action"),
                       ([{"combo": "Mod+1", "action": "add:surfacings"}], "no surfacings table"),
                       ([{"combo": "Mod+1", "action": "add:sightings", "prefill": "Color=red"}], "no column “Color”"),
                       ([{"combo": "Mod+1", "action": "undo", "prefill": "Species=X"}], "only shortcuts that add"),
                       ([{"combo": "Q", "action": "undo"}], "needs Mod or Alt")):
        with pytest.raises(ValueError, match=words):
            cfg.save_shortcuts(bad, tabs)
    assert len(cfg.shortcuts) == 2


def test_lists_locked_during_survey(tmp_path):
    import asyncio
    from spyhop.server import App
    app = App(tmp_path)
    app.rec.start_survey("Locked")

    class Req:
        def __init__(self, body): self.body = body
        async def json(self): return self.body
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.save_list(Req({"list": "species", "rows": [{"name": "X"}]})))
    asyncio.run(app.save_shortcuts(Req({"rows": [{"combo": "Mod+1", "action": "undo"}]})))   # shortcuts aren't locked
    assert app.rec.cfg.shortcuts[0]["action"] == "undo"
    app.rec.end_survey()
    # 0.92: still locked while the ended survey is open (it keeps its template); free once it's closed
    with pytest.raises(ValueErrorMsg, match=r"locked while a survey is open: close the survey"):
        asyncio.run(app.save_list(Req({"list": "species", "rows": [{"name": "X"}]})))
    app.rec.close_survey()
    asyncio.run(app.save_list(Req({"list": "species", "rows": [{"name": "X"}]})))
    assert [s["name"] for s in app.rec.cfg.lists["species"]] == ["X", "Other"]



def _png_bytes():
    import struct, zlib as _z
    raw = b"\x00" + bytes([10, 120, 200]) * 4
    raw = raw * 4
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", _z.crc32(t + d) & 0xffffffff)  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)) + ch(b"IDAT", _z.compress(raw)) + ch(b"IEND", b"")


def test_style_layer_proxy_cache_and_download(tmp_path):
    """A MapLibre style (like Seascape) goes through the tile cache, downloads for offline use, and works offline."""
    import asyncio
    from spyhop.config import Config
    from spyhop.tiles import TileService
    png, pbf = _png_bytes(), b"\x1a\x05fake-mvt"
    routes = {}
    base, stop = None, None

    def build(b):
        style = {"version": 8, "glyphs": b + "/fonts/{fontstack}/{range}.pbf",
                 "sources": {"bathy": {"type": "vector", "url": b + "/vector.json"},
                             "dem": {"type": "raster-dem", "url": b + "/raster.json"},
                             "osm": {"type": "raster", "tiles": ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"]}},
                 "layers": [{"id": "bg", "type": "background"}, {"id": "osm-base", "type": "raster", "source": "osm"},
                            {"id": "lbl", "type": "symbol", "source": "bathy", "layout": {"text-font": ["Noto Sans Regular"]}},
                            {"id": "depth-points", "type": "symbol", "source": "bathy", "source-layer": "soundings"},
                            {"id": "contour-labels", "type": "symbol", "source": "bathy", "source-layer": "contours",
                             "layout": {"text-padding": 50}},
                            {"id": "soundings-shallow", "type": "symbol", "source": "bathy", "source-layer": "spot"}]}
        routes["/style.json"] = (200, "application/json", json.dumps(style).encode())
        routes["/vector.json"] = (200, "application/json", json.dumps({"tiles": [b + "/v/{z}/{x}/{y}.pbf"], "minzoom": 0, "maxzoom": 3}).encode())
        routes["/raster.json"] = (200, "application/json", json.dumps({"tiles": [b + "/r/{z}/{x}/{y}.webp"], "maxzoom": 2}).encode())
        for z in range(4):
            for x in range(2 ** z):
                for y in range(2 ** z):
                    routes[f"/v/{z}/{x}/{y}.pbf"] = (200, "application/x-protobuf", pbf)
                    if z <= 2:
                        routes[f"/r/{z}/{x}/{y}.webp"] = (200, "image/png", png)
        for r in ("0-255", "256-511", "8192-8447"):
            routes[f"/fonts/Noto%20Sans%20Regular/{r}.pbf"] = (200, "application/x-protobuf", b"glyphs")
    base, stop = _serve(routes)
    build(base)
    cfg = Config(tmp_path)
    cfg.settings["tile_cache_enabled"] = False         # downloads are kept anyway
    cfg.tile_sources = [{"name": "Test style", "url": base + "/style.json", "kind": "style", "max_zoom": "22"},
                        {"name": "Test raster", "url": base + "/r/{z}/{x}/{y}.webp", "kind": "raster", "max_zoom": "2"}]
    ts = TileService(cfg)

    async def go():
        local = "http://127.0.0.1:8765"
        st = await ts.gl_style(0, local)
        assert [l["id"] for l in st["layers"]] == ["bg", "lbl", "contour-labels"]   # depth soundings dropped
        assert st["layers"][2]["layout"]["text-padding"] == 2                     # more contour labels
        assert st["sources"]["bathy"]["url"].startswith(local + "/tiles/gl/0/tilejson?u=")
        assert "osm" not in st["sources"]                                          # no OpenStreetMap background (0.26)
        assert st["glyphs"].startswith(local + "/tiles/gl/0/glyphs/{fontstack}/{range}?u=")
        from urllib.parse import parse_qs, urlsplit
        up = lambda u: parse_qs(urlsplit(u).query)["u"][0]        # noqa: E731
        tj = await ts.gl_tilejson(0, up(st["sources"]["bathy"]["url"]), local)
        assert tj["tiles"][0].startswith(local + "/tiles/gl/0/t/{z}/{x}/{y}?u=")
        data, ctype, status = await ts.gl_tile(0, up(tj["tiles"][0]), 1, 0, 1)
        assert data == pbf and status == 200
        assert (await ts.gl_tile(0, "https://evil.example/{z}/{x}/{y}", 1, 0, 0))[2] == 403   # not an open proxy
        g = await ts.gl_file(0, ts.fill_glyphs(up(st["glyphs"]), "Noto Sans Regular", "0-255"), "_glyphs")
        assert g == b"glyphs"

        world = [-85, -180, 85, 180]
        plan = await ts.plan_prefetch(0, world, 0, 5)
        # vector z0–3 (85 tiles) + DEM z0–2 (21) + 3 font ranges; the OpenStreetMap background isn't in the style any more
        assert plan["total"] == 85 + 21 + 3 and not any("openstreetmap" in x for x in plan["skipped"])
        r = await ts.start_prefetch(0, world, 0, 5, name="Cape Cod Bay")
        assert r["total"] == 109 and r["file"] == "Cape Cod Bay.mbtiles"
        await ts._prefetch_task
        s = ts.prefetch_state
        assert s["done"] == 109 and s["failed"] == 0 and not s["running"] and s["saved"] == 85 + 21

        # the download is a file in the charts folder, listed with what's in it
        import sqlite3 as _sq
        chart = cfg.charts_dir / "Cape Cod Bay.mbtiles"
        con = _sq.connect(chart)
        meta = dict(con.execute("SELECT name, value FROM metadata"))
        assert meta["spyhop_kind"] == "style" and meta["spyhop_source"] == "Test style" and meta["maxzoom"] == "5"
        assert con.execute("SELECT COUNT(*) FROM spyhop_tiles").fetchone()[0] == 106
        keys = {k for (k,) in con.execute("SELECT key FROM spyhop_files")}
        assert "style" in keys and sum(k.startswith("tilejson:") for k in keys) == 2 and sum(k.startswith("file:") for k in keys) == 3
        con.close()
        assert "Cape Cod Bay.mbtiles" in cfg.mbtiles
        info = {m["file"]: m for m in ts.mbtiles_info()}["Cape Cod Bay.mbtiles"]
        assert info["kind"] == "style" and info["source"] == "Test style" and info["tiles"] == 106 and info["mb"] is not None

        # again: nothing new to download; another layer can't add to this file
        await ts.start_prefetch(0, world, 0, 5, name="Cape Cod Bay")
        await ts._prefetch_task
        assert ts.prefetch_state["saved"] == 0 and ts.prefetch_state["cached"] == 106
        with pytest.raises(ValueError, match="already a chart"):
            await ts.start_prefetch(1, world, 0, 2, name="Cape Cod Bay")
        with pytest.raises(ValueError, match="name"):
            await ts.start_prefetch(1, world, 0, 2, name="   ")

        rp = await ts.plan_prefetch(1, world, 0, 6)
        assert rp["zmax"] == 2 and "only goes up to zoom 2" in rp["note"] and rp["total"] == 21
        await ts.start_prefetch(1, world, 0, 6, name="Raster test")
        await ts._prefetch_task
        assert ts.prefetch_state["failed"] == 0 and ts.prefetch_state["saved"] == 21
        con = _sq.connect(cfg.charts_dir / "Raster test.mbtiles")     # a plain MBTiles file
        assert con.execute("SELECT COUNT(*) FROM tiles").fetchone()[0] == 21
        assert dict(con.execute("SELECT name, value FROM metadata"))["format"] == "png"
        con.close()
        with pytest.raises(ValueError, match="lowest zoom"):
            await ts.plan_prefetch(1, world, 4, 2)
        with pytest.raises(ValueError, match="limit"):
            await ts.start_prefetch(1, world, 0, 2, limit=10)

    asyncio.run(go())
    asyncio.run(ts.close())
    stop()                                            # the internet is gone, and so is the browsing cache:
    import shutil as _sh                              # everything comes from the chart files
    _sh.rmtree(cfg.tile_cache_dir, ignore_errors=True)
    ts = TileService(cfg)                             # as after a restart
    import time as _t
    ts._offline_until = _t.monotonic() + 3600          # known to be offline (the stopped test server would only time out)

    async def offline():
        local = "http://127.0.0.1:8765"
        st = await ts.gl_style(0, local)
        assert st and st["sources"]["dem"]["url"].startswith(local)
        from urllib.parse import parse_qs, urlsplit
        up = lambda u: parse_qs(urlsplit(u).query)["u"][0]        # noqa: E731
        tj = await ts.gl_tilejson(0, up(st["sources"]["dem"]["url"]), local)
        data, ctype, status = await ts.gl_tile(0, up(tj["tiles"][0]), 2, 3, 1)
        assert status == 200 and ctype == "image/png"
        assert (await ts.get_online(1, 2, 1, 1))[1] == "image/png"
        assert (await ts.gl_tile(0, up(tj["tiles"][0]), 2, 9, 9))[0] is None   # not saved, and no internet
        g = await ts.gl_file(0, ts.fill_glyphs(up(st["glyphs"]), "Noto Sans Regular", "0-255"), "_glyphs")
        assert g == b"glyphs"

        # the downloaded area on its own (preview): only the file's tiles and fonts
        off = ts.offline_style("Cape Cod Bay.mbtiles", local)
        here = local + "/tiles/off/Cape%20Cod%20Bay.mbtiles"
        assert [l["id"] for l in off["layers"]] == ["bg", "lbl", "contour-labels"]
        assert off["sources"]["dem"]["tiles"][0].startswith(here + "/t/") and off["sources"]["dem"]["maxzoom"] == 2
        assert "url" not in off["sources"]["bathy"] and off["glyphs"] == here + "/glyphs/{fontstack}/{range}"
        assert "osm" not in off["sources"]                                         # no OpenStreetMap background (0.26)
        dem_set = off["sources"]["dem"]["tiles"][0].split("/t/")[1].split("/")[0]
        assert ts.offline_style_tile("Cape Cod Bay.mbtiles", dem_set, 2, 3, 1) == png
        assert ts.offline_style_tile("Cape Cod Bay.mbtiles", dem_set, 5, 0, 0) is None
        assert ts.offline_glyphs("Cape Cod Bay.mbtiles", "Noto Sans Regular", "0-255") == b"glyphs"
        assert ts.offline_style("Raster test.mbtiles", local) is None
        ts.delete_chart("Raster test.mbtiles")                       # Settings → Basemap → Delete
        assert not (cfg.charts_dir / "Raster test.mbtiles").exists() and "Raster test.mbtiles" not in cfg.mbtiles
        assert await ts.get_online(1, 2, 1, 1) is None                # gone, and no internet
        with pytest.raises(ValueError, match="no chart file"):
            ts.delete_chart("../settings.json")
        await ts.close()
    asyncio.run(offline())
    assert ts.cache_stats()["tiles"] == 0


def test_offline_backoff_is_per_server(tmp_path):
    """A map server that can't be reached is skipped for a while, without blocking the others."""
    import asyncio, socket
    from spyhop.config import Config
    from spyhop.tiles import TileService, OFFLINE_AFTER
    png = _png_bytes()
    base, stop = _serve({"/t/1/0/0.png": (200, "image/png", png)})
    s = socket.socket(); s.bind(("127.0.0.1", 0)); dead = s.getsockname()[1]; s.close()   # nothing listens here
    ts = TileService(Config(tmp_path))

    async def go():
        for _ in range(OFFLINE_AFTER):
            assert (await ts._download(f"http://127.0.0.1:{dead}/x"))[0] == 0
        assert (await ts._download(f"http://127.0.0.1:{dead}/x"))[2] == "no internet connection"   # skipped now
        st, body, _ = await ts._download(base + "/t/1/0/0.png")                                     # others still work
        assert st == 200 and body == png
        await ts.close()
    try:
        asyncio.run(go())
    finally:
        stop()


def test_reports_presets_run_and_export(rec):
    from spyhop import reports as filters
    saved, errors = filters.load(rec.cfg)                     # first use: the starting presets
    assert not errors
    assert [f["name"] for f in saved] == ["Blue whales", "Dead birds", "Gear", "Right whales"]
    rec.new_row("sightings", {"Species": "North Atlantic right whale", "Count": "3", "Calves": "1", "Notes": "mom & calf"})
    rec.new_row("sightings", {"Species": "Humpback whale", "Count": "2"})
    rec.new_row("sightings", {"Species": "RIWH", "Count": "2"})            # typed as the code
    rec.new_row("sightings", {"Species": "Spyhop mystery whale", "Count": "1"})   # not in the list
    rec.new_row("events", {"EventType": "CTD cast"})
    by = {f["name"]: f for f in saved}
    r = filters.run(rec, by["Right whales"])
    assert r["count"] == 2 and r["total"] == 4
    assert [c["label"] for c in r["columns"]] == ["Time", "Position", "Num", "Calves", "Notes"]
    assert r["totals"] == ["", "", "5", "1", ""] and "°" in r["rows"][0][1] and len(r["row_ids"]) == 2
    rec.new_row("sightings", {"Species": "Fishing gear - reported", "Count": "1", "Notes": "buoy line"})   # 0.34: a sighting
    g = filters.run(rec, by["Gear"])
    assert g["count"] == 1 and g["rows"][0][1] == "Fishing gear - reported"
    # codes in this survey, with counts; a name with no code counts by its name
    c = {x["code"]: x["n"] for x in filters.counts(rec, "sightings")}
    assert c == {"RIWH": 2, "HUWH": 1, "Spyhop mystery whale": 1, "FG-U": 1}
    spec = {"name": "Big groups", "table": "sightings", "codes": [], "columns": ["code", "Count"],
            "rules": [{"column": "Count", "op": "gt", "value": "1"}, {"column": "Notes", "op": "not_contains", "value": "calf"}]}
    r = filters.run(rec, spec)
    assert r["rows"] == [["HUWH", "2"], ["RIWH", "2"]]
    assert filters.run(rec, {**spec, "rules": [], "codes": ["Spyhop mystery whale"]})["count"] == 1
    # on effort only: rows made while effort was ON
    before = filters.run(rec, {**spec, "rules": [], "on_effort": True})["count"]
    import time as _t
    _t.sleep(1.05)                                          # times are to the second
    if rec.tables["effort"].rows[-1].get("Effort") != "ON":
        rec.toggle_effort()
    rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})
    _t.sleep(1.05)
    rec.toggle_effort()
    rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})
    assert filters.run(rec, {**spec, "rules": [], "on_effort": True})["count"] == before + 1
    rec.delete("sightings", rec.tables["sightings"].rows[-1]["RowID"])
    rec.delete("sightings", rec.tables["sightings"].rows[-1]["RowID"])
    # time range in the survey clock
    later = filters.run(rec, {**spec, "rules": [], "time_from": "2999-01-01T00:00"})
    assert later["count"] == 0
    with pytest.raises(filters.ReportError):
        filters.clean({**spec, "columns": ["Nope"]})
    with pytest.raises(filters.ReportError):
        filters.clean({**spec, "rules": [{"column": "Count", "op": "gt", "value": "lots"}]})
    page = filters.to_html(rec, filters.run(rec, spec))
    assert "Big groups" in page and "Sightings:" not in page
    import datetime as _dt
    assert f"<th>Date</th><td>{_dt.date.today().isoformat()}</td>" in page        # one day: one date, no range
    rec.set_meta({"chief_scientist_email": "chief@example.org"})
    assert 'href="mailto:chief@example.org"' in filters.to_html(rec, filters.run(rec, spec))
    tf = filters.run(rec, {**spec, "rules": [], "columns": ["time_fmt"]})
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d [A-Z+\-0-9:]+", tf["rows"][0][0]), tf["rows"][0][0]   # 0.61.1: short on Windows too
    csv_text = filters.to_csv(filters.run(rec, spec))
    assert csv_text.startswith("﻿Species code,Num\r\n")
    # save, rename (replace), delete
    f = filters.save(rec.cfg, spec)
    assert f["file"] == "big_groups.json" and "big_groups.json" in rec.cfg.reports
    g = filters.save(rec.cfg, {**spec, "name": "Groups"}, replace=f["file"])
    assert g["file"] == "groups.json" and "big_groups.json" not in rec.cfg.reports
    filters.delete(rec.cfg, "groups.json")
    with pytest.raises(filters.ReportError):
        filters.delete(rec.cfg, "../species.csv")
    # deleting every preset doesn't bring them back
    for x in filters.load(rec.cfg)[0]:
        filters.delete(rec.cfg, x["file"])
    assert filters.load(rec.cfg)[0] == []
    filters.save(rec.cfg, {**spec, "name": "Right whales", "codes": ["RIWH"]})
    out = rec.export(["report:right_whales.json"])          # 0.67: also during a survey
    assert out.suffix == ".csv"
    rec.end_survey()
    out = rec.export(["report:right_whales.json"])
    assert out.name.startswith("Test_report_right_whales") and out.suffix == ".csv"
    with pytest.raises(ValueErrorMsg):
        rec.export(["report:nope.json"])



def test_saved_routes_folder(tmp_path):
    import json as _json
    from spyhop import routes
    from spyhop.config import Config
    cfg = Config(tmp_path / "app")
    assert cfg.routes_dir.is_dir() and routes.list_routes(cfg) == []
    design = {"spyhop": 1, "mode": "systematic", "speed": 9, "name": "Leg plan", "style": {"color": "#ff0000"},
              "sys": {"start": [41.9, -70.3], "bearing": 0, "legs": 2, "legNm": 5, "spacingNm": 1}}
    gpx = ('<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" xmlns="http://www.topografix.com/GPX/1/1" '
           'xmlns:spyhop="https://github.com/spyhop/route/1"><metadata><name>Leg plan</name><extensions><spyhop:route>'
           + _json.dumps(design).replace("&", "&amp;").replace("<", "&lt;") + '</spyhop:route></extensions></metadata>'
           '<rte><name>Leg plan</name><rtept lat="41.9" lon="-70.3"/><rtept lat="42.0" lon="-70.3"/>'
           '<rtept lat="42.0" lon="-70.28"/></rte></gpx>')
    r = routes.save(cfg, "Leg plan", gpx)
    assert r["file"] == "Leg plan.gpx" and r["mode"] == "systematic" and r["points"] == 3 and r["color"] == "#ff0000"
    assert 6.8 < r["nm"] < 7.0 and r["spyhop"]
    with pytest.raises(routes.RouteError, match="exists"):
        routes.save(cfg, "Leg plan", gpx)                         # a new route with a name in use
    routes.save(cfg, "Leg plan", gpx, overwrite=True)
    routes.save(cfg, "Leg plan", gpx, replace="Leg plan.gpx")     # saving the open one again
    r2 = routes.save(cfg, "Renamed/plan", gpx, replace="Leg plan.gpx")
    assert r2["file"] == "Renamed_plan.gpx" and [x["file"] for x in routes.list_routes(cfg)] == ["Renamed_plan.gpx"]
    # a GPX copied into the folder from elsewhere, and one that isn't GPX
    (cfg.routes_dir / "other.gpx").write_text('<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1">'
                                              '<wpt lat="41" lon="-70"/><wpt lat="41.1" lon="-70"/></gpx>', encoding="utf-8")
    (cfg.routes_dir / "broken.gpx").write_text("nope", encoding="utf-8")
    by = {x["file"]: x for x in routes.list_routes(cfg)}
    assert by["other.gpx"]["mode"] == "imported" and by["other.gpx"]["points"] == 2 and not by["other.gpx"]["spyhop"]
    assert by["broken.gpx"]["error"]
    assert "spyhop:route" in routes.read(cfg, "Renamed_plan.gpx")
    for bad in ("../x.gpx", "x.txt", ".hidden.gpx", "missing.gpx"):
        with pytest.raises(routes.RouteError):
            routes.read(cfg, bad)
    with pytest.raises(routes.RouteError):
        routes.save(cfg, "x", "not gpx")
    routes.delete(cfg, "other.gpx")
    assert "other.gpx" not in {x["file"] for x in routes.list_routes(cfg)}


def test_online_feeds_fetch_and_cache(tmp_path):
    import asyncio, json as _json
    from spyhop import feeds
    from spyhop.config import Config
    cfg = Config(tmp_path)
    poly = {"type": "Feature", "properties": {"zone_name": "Cape Cod Bay", "st_mo": 1, "st_day": 1, "end_mo": 5, "end_day": 15},
            "geometry": {"type": "Polygon", "coordinates": [[[-70.5, 41.8], [-70.1, 41.8], [-70.1, 42.1], [-70.5, 41.8]]]}}
    calls = []

    async def download(url):
        calls.append(url)
        if url.endswith("/FeatureServer?f=json"):
            return 200, _json.dumps({"layers": [{"id": 0, "name": "Slow Zones", "geometryType": "esriGeometryPolygon"},
                                                 {"id": 2, "name": "Labels", "geometryType": "esriGeometryPoint"}]}).encode(), ""
        if "broken" in url:
            return 200, b'{"error": {"code": 400, "message": "Invalid URL"}}', ""
        if "/query?" in url:
            assert "f=geojson" in url and "outSR=4326" in url
            return 200, _json.dumps({"type": "FeatureCollection", "features": [poly]}).encode(), ""
        if url.endswith(".geojson"):
            return 200, _json.dumps({"type": "FeatureCollection", "features": [poly, {"type": "Feature", "geometry": None}]}).encode(), ""
        if "broken" in url:
            return 200, b'{"error": {"code": 400, "message": "Invalid URL"}}', ""
        return 0, b"", "no internet connection"

    run = lambda u: asyncio.run(feeds.fetch(download, u))   # noqa: E731
    assert len(run("https://x.example/arcgis/rest/services/SMA/FeatureServer/3")) == 1
    both = run("https://x.example/arcgis/rest/services/DMA/FeatureServer")
    assert len(both) == 2 and {f["properties"]["_layer"] for f in both} == {"Slow Zones", "Labels"}
    assert len(run("https://x.example/data/zones.geojson")) == 1               # a feature with no geometry is dropped
    with pytest.raises(feeds.FeedError, match="Invalid URL"):
        run("https://x.example/broken/FeatureServer/0")
    with pytest.raises(feeds.FeedError, match="no internet"):
        run("https://offline.example/zones.json")
    # pasted addresses are tidied; bad ones refused
    assert feeds.clean_url("https://x.example/a/FeatureServer/3/query?where=1=1&f=pjson") == "https://x.example/a/FeatureServer/3"
    for bad in ("", "ftp://x/y", "zones.geojson"):
        with pytest.raises(feeds.FeedError):
            feeds.clean_url(bad)
    f = feeds.clean({"name": "SMA", "url": "https://x.example/a/FeatureServer/3", "color": "#d81b60", "refresh_min": 2})
    assert f["refresh_min"] == 5 and len(f["id"]) == 8
    with pytest.raises(feeds.FeedError, match="already"):
        feeds.clean({"name": "sma", "url": "https://x.example/b.geojson"}, [f])
    with pytest.raises(feeds.FeedError):
        feeds.clean({"name": "x", "url": "https://x.example/b.geojson", "color": "red"})
    feeds.save_cache(cfg, f["id"], [poly])
    c = feeds.load_cache(cfg, f["id"])
    assert c["features"][0]["properties"]["zone_name"] == "Cape Cod Bay" and c["fetched"] > 0
    feeds.drop_cache(cfg, f["id"])
    assert feeds.load_cache(cfg, f["id"]) is None
    assert all(p["url"].startswith("https://services2.arcgis.com/") for p in feeds.PRESETS)




# ---------------------------------------------------------------- templates (Template → Current)
class _Req:
    def __init__(self, body=None, query=None, match=None):
        self.body, self.query, self.match_info = body or {}, query or {}, match or {}
    can_read_body = True

    async def json(self):
        return self.body


def _run(coro):
    import asyncio
    return json.loads(asyncio.run(coro).text)


def test_template_resolve():
    from spyhop.templates import resolve, TemplateError
    assert resolve("https://github.com/team/spyhop-config") == ("url", "https://api.github.com/repos/team/spyhop-config/zipball")
    assert resolve("https://github.com/team/cfg/tree/main/aerial/pack") == \
        ("url", "https://api.github.com/repos/team/cfg/zipball/main#aerial/pack")
    assert resolve("https://github.com/team/spyhop/blob/main/configs/neaq-aerial.zip") == \
        ("url", "https://raw.githubusercontent.com/team/spyhop/main/configs/neaq-aerial.zip")
    assert resolve("https://github.com/team/spyhop/raw/v0.12.0/configs/neaq.zip")[1] == \
        "https://raw.githubusercontent.com/team/spyhop/v0.12.0/configs/neaq.zip"
    raw = "https://raw.githubusercontent.com/team/spyhop/main/configs/neaq.zip"
    assert resolve(raw) == ("url", raw)
    rel = "https://github.com/team/spyhop/releases/download/v0.12.0/neaq-config.zip"
    assert resolve(rel) == ("url", rel)
    k, u = resolve("https://www.dropbox.com/scl/fo/abc/xyz?rlkey=k&dl=0")
    assert "dl=1" in u and "rlkey=k" in u
    assert resolve("https://drive.google.com/file/d/FILEID/view?usp=sharing") == \
        ("url", "https://drive.google.com/uc?export=download&id=FILEID")
    for bad in ("https://drive.google.com/drive/folders/abc", "", "not a link"):
        with pytest.raises(TemplateError):
            resolve(bad)


def test_template_check_use_backup(tmp_path):
    """A template from the web: read, compared, used; a backup puts things back; problems stop it;
    a folder on disk works."""
    import json as _json, zipfile as _zf
    from spyhop import templates
    from spyhop.config import Config
    cfg = Config(tmp_path / "app")
    cfg.save_reports({"mine.json": {"name": "Mine", "table": "events", "columns": ["time"]}})
    cur = cfg.current_dir
    species = "name,color,species_code\r\nNorth Atlantic right whale,red,RIWH\r\nHumpback whale,orange,HUWH\r\nSpyhop test whale,pink,SPTW\r\n"
    observers = "name,full_name\r\nHJ,Hansen Johnson\r\n"
    gear = {"name": "Gear (team)", "table": "events", "codes": ["GRPT"], "columns": ["time"]}
    conf = _json.dumps({"spyhop_template": 3, "history": [
        {"date": "2026-10-01", "by": "HJ", "changed": "all", "notes": "First version"},
        {"date": "2026-11-06", "by": "HJ", "changed": "species.csv", "notes": "Added test whale"}],
        "map_display": {"marker_radius": "11"}, "reports": {"team_gear.json": gear}})
    good = _template_zip({"spyhop-config.json": conf, "species.csv": species, "crew.csv": observers,
                          "notes.txt": "hello"}, top="team-cfg-abc123/")
    bad = _template_zip({"species.csv": "color\r\nred\r\n", "spyhop-config.json": "{nope"})
    base, stop = _serve({"/good.zip": (200, "application/zip", good), "/bad.zip": (200, "application/zip", bad),
                         "/page": (200, "text/html", b"<!DOCTYPE html><html>sign in</html>"),
                         "/private": (403, "text/plain", b"no")})
    try:
        files, src = templates.fetch(base + "/good.zip")
        t = templates.read_template(files)
        assert not t["problems"] and t["ignored"] == ["notes.txt"]
        assert [m["notes"] for m in t["history"]] == ["Added test whale", "First version"]    # newest first
        assert t["history"][0]["changed"] == "species.csv" and t["display"] is None and "team_gear.json" in t["reports"]   # 0.95: display ignored
        plan = {r["file"]: r for r in templates.compare(cfg, t)}
        assert plan["species.csv"]["status"] == "changed" and plan["species.csv"]["in_template"] == 4   # with Other (0.40)
        assert plan["crew.csv"]["status"] == "changed"
        assert "Map display" not in plan
        assert plan["Saved report: Gear (team)"]["status"] == "new" and plan["Saved report: Mine"]["status"] == "removed"

        backup = templates.save_backup(cfg)
        assert backup.parent == cfg.backups_dir and backup.name.startswith("spyhop-backup-") and backup.name.endswith(".spyhop-template.zip")
        with _zf.ZipFile(backup) as z:
            names = set(z.namelist())
            old_species = z.read("species.csv").decode()
            doc = _json.loads(z.read("spyhop-config.json"))
        assert {"species.csv", "shortcuts.csv", "spyhop-config.json", "waypoints.csv"} <= names
        assert not any(n.startswith(("reports/", "feeds/")) or n in ("display.csv", "spyhop-config.csv") for n in names)
        assert "mine.json" in doc["reports"] and "map_display" not in doc
        assert "Backup" in doc["history"][-1]["notes"] and doc["includes"] == ["waypoints", "routes", "overlays"]

        changed = templates.apply(cfg, t)
        assert "species.csv" in changed and "Saved report: Mine" in changed and "Map display" not in changed
        assert [s["name"] for s in cfg.lists["species"]] == ["North Atlantic right whale", "Humpback whale", "Spyhop test whale", "Other"]
        assert sorted(cfg.reports) == ["team_gear.json"]                     # replaced as a set (0.96: the template's again)
        assert cfg.display["marker_radius"] == "8"                           # 0.95: this computer's
        assert [e["notes"] for e in templates.local_history(cfg)] == ["First version", "Added test whale"]
        assert cfg.shortcuts                                    # tables not in the template are untouched
        assert all(r["status"] == "same" for r in templates.compare(cfg, templates.read_template(files)))

        # the backup is itself a template: using it puts things back
        restore = templates.read_template(templates.fetch(str(backup))[0])
        assert not restore["problems"]
        templates.apply(cfg, restore)
        assert (cur / "species.csv").read_text(encoding="utf-8-sig").replace("\r\n", "\n") == old_species.replace("\r\n", "\n").lstrip("﻿")
        assert sorted(cfg.reports) == ["mine.json"]

        badt = templates.read_template(templates.fetch(base + "/bad.zip")[0])
        assert any("species.csv needs the column name" in p for p in badt["problems"])
        assert any("spyhop-config.json isn't valid JSON" in p for p in badt["problems"])
        before = (cur / "species.csv").read_text(encoding="utf-8")
        with pytest.raises(templates.TemplateError):
            templates.apply(cfg, badt)
        assert (cur / "species.csv").read_text(encoding="utf-8") == before              # nothing changed

        for path, words in (("/page", "web page"), ("/private", "refused"), ("/missing.zip", "404")):
            with pytest.raises(templates.TemplateError, match=words):
                templates.fetch(base + path)
        with pytest.raises(templates.TemplateError, match="doesn't look like"):
            templates.read_template({"readme.txt": b"hi"})

        # a template as a folder on disk (e.g. a USB stick), with an Excel-saved CSV
        d = tmp_path / "usb"
        d.mkdir()
        (d / "crew.csv").write_bytes("name,full_name\r\nJM,José Martínez\r\n".encode("cp1252"))
        p2 = templates.read_template(templates.fetch(str(d))[0])
        assert not p2["problems"] and "José" in p2["csv"]["crew.csv"] and p2["reports"] is None
        assert templates.compare(cfg, p2)[0]["file"] == "crew.csv"
        z = templates.make_zip(cfg, "made here")
        assert "made here" in templates.read_template(templates.unzip(z))["history"][0]["notes"]

        # a bad spyhop-config.json is a problem, not a crash
        bj = templates.read_template({"spyhop-config.json": b"{not json", "species.csv": species.encode()})
        assert any("spyhop-config.json isn't valid JSON" in p for p in bj["problems"])
        br = templates.read_template({"spyhop-config.json": _json.dumps({"reports": {"x.json": {"table": "boats"}}}).encode()})
        assert any("the saved report x.json" in p for p in br["problems"])
    finally:
        stop()


def test_templates_folder(tmp_path):
    import asyncio, zipfile as _zf
    from spyhop import templates
    from spyhop.server import App
    app = App(tmp_path)
    cfg = app.rec.cfg
    folder = tmp_path / "templates" / "saved"
    assert _run(app.templates_list(_Req()))["templates"] == []
    assert _run(app.templates_status(_Req()))["status"] == {"name": "", "saved": False, "changed": [], "identity": {}, "modified": False, "label": ""}
    assert _run(app.templates_changes(_Req()))["files"] is None     # nothing to compare with yet
    with pytest.raises(ValueErrorMsg, match="your name"):
        asyncio.run(app.templates_save(_Req({"by": "", "notes": "x", "name": "a"})))

    # save a new template: <name>.spyhop-template.zip in templates/saved, with the change logged
    r = _run(app.templates_save(_Req({"by": "H. Johnson", "notes": "First version", "name": "2026-NEA-CCB"})))
    assert r["name"] == "2026-NEA-CCB.spyhop-template.zip" and (folder / r["name"]).is_file()
    with _zf.ZipFile(folder / r["name"]) as z:
        doc = json.loads(z.read("spyhop-config.json"))
    assert doc["history"][-1] == {**doc["history"][-1], "by": "H. Johnson", "notes": "First version", "changed": "all"}
    with pytest.raises(ValueErrorMsg, match="already a template"):
        asyncio.run(app.templates_save(_Req({"by": "H", "notes": "again", "name": "2026-NEA-CCB.zip"})))
    L = _run(app.templates_list(_Req()))
    assert [p["name"] for p in L["templates"]] == ["2026-NEA-CCB.spyhop-template.zip"] and L["templates"][0]["matches"]
    assert L["current"]["name"] == "2026-NEA-CCB.spyhop-template.zip" and L["current"]["how"] == "saved"
    assert L["backups_folder"] == str(tmp_path / "templates" / "backups")
    assert L["status"] == {"name": "2026-NEA-CCB.spyhop-template.zip", "saved": True, "changed": [], "identity": {"name": "2026-NEA-CCB", "version": ""}, "modified": False, "label": "2026-NEA-CCB"}
    assert _run(app.templates_changes(_Req()))["files"] == []

    # change a list: the template now differs; updating it continues the template's own record
    cfg.save_list("crew", [{"name": "JM", "full_name": "J. M."}])
    L = _run(app.templates_list(_Req()))
    assert L["templates"][0]["differs"] == ["crew.csv"] and not L["templates"][0]["matches"]
    assert L["status"] == {"name": "2026-NEA-CCB.spyhop-template.zip", "saved": False, "changed": ["crew.csv"], "identity": {"name": "2026-NEA-CCB", "version": ""}, "modified": True, "label": "2026-NEA-CCB (modified)"}
    assert _run(app.templates_changes(_Req(query={"name": "2026-NEA-CCB.spyhop-template.zip"})))["files"] == ["crew.csv"]
    assert _run(app.templates_changes(_Req()))["files"] == ["crew.csv"]
    templates.save_local_history(cfg, [{"date": "2020-01-01", "by": "X", "changed": "all", "notes": "unrelated"}])
    _run(app.templates_save(_Req({"by": "H. Johnson", "notes": "New observer JM", "changed": "crew.csv",
                                  "name": "2026-NEA-CCB.spyhop-template.zip", "overwrite": True})))
    t = templates.read_template_file(cfg, "2026-NEA-CCB.spyhop-template.zip")
    assert [x["notes"] for x in t["history"]] == ["New observer JM", "First version"] and "JM" in t["csv"]["crew.csv"]
    with pytest.raises(ValueErrorMsg, match="no template called"):
        asyncio.run(app.templates_save(_Req({"by": "H", "notes": "x", "name": "nope.spyhop-template.zip", "overwrite": True})))

    # use a template from the folder: a backup goes to templates/backups, no copy is made
    _run(app.templates_save(_Req({"by": "H", "notes": "with JM", "name": "with-jm"})))
    # 0.48: a new template's record of changes starts with its own first entry, not the old template's
    assert [x["notes"] for x in templates.read_template_file(cfg, "with-jm.spyhop-template.zip")["history"]] == ["with JM"]
    cfg.save_list("crew", [{"name": "ZZ", "full_name": "Z. Z."}])
    chk = _run(app.templates_check(_Req({"template": "with-jm.spyhop-template.zip"})))
    assert chk["kind"] == "folder" and [f["file"] for f in chk["files"] if f["status"] != "same"] == ["crew.csv"]
    assert chk["history"][0]["notes"] == "with JM" and chk["info"]["min_spyhop"] == "0.28.0"
    res = _run(app.templates_use(_Req({"token": chk["token"], "backup": True})))
    assert res["changed"] == ["crew.csv"] and res["copy"] is None
    assert Path(res["backup"]).parent == tmp_path / "templates" / "backups" and res["backup"].endswith(".spyhop-template.zip")
    assert cfg.lists["crew"][0]["name"] == "JM"
    L = _run(app.templates_list(_Req()))
    assert L["current"] == {**L["current"], "name": "with-jm.spyhop-template.zip", "how": "loaded"}
    assert [b["name"] for b in L["backups"]] == [Path(res["backup"]).name]
    assert sorted(p["name"] for p in L["templates"]) == ["2026-NEA-CCB.spyhop-template.zip", "with-jm.spyhop-template.zip"]

    # restore the backup: ZZ again
    chk = _run(app.templates_check(_Req({"backup": Path(res["backup"]).name})))
    assert chk["kind"] == "backup"
    _run(app.templates_use(_Req({"token": chk["token"], "backup": False})))
    assert cfg.lists["crew"][0]["name"] == "ZZ"
    with pytest.raises(ValueErrorMsg, match="name of a"):
        asyncio.run(app.templates_check(_Req({"template": "../settings.json"})))

    # a template from elsewhere (a web address, or here a file outside the folder) is kept as a copy
    outside = tmp_path / "team pack.zip"
    outside.write_bytes((folder / "with-jm.spyhop-template.zip").read_bytes())
    chk = _run(app.templates_check(_Req({"url": str(outside)})))
    assert chk["kind"] == "file"
    res = _run(app.templates_use(_Req({"token": chk["token"], "backup": False})))
    # 0.86: kept under the template's own name (with-jm), not the download's
    assert res["copy"] == "with-jm.spyhop-template.zip" and not (folder / "team pack.spyhop-template.zip").exists()
    assert _run(app.templates_list(_Req()))["current"]["name"] == "with-jm.spyhop-template.zip"

    # download from the folder; names outside it refused
    resp = asyncio.run(app.templates_file(_Req(match={"name": "with-jm.spyhop-template.zip"})))
    assert resp.status == 200
    from aiohttp import web as _web
    with pytest.raises(_web.HTTPNotFound):
        asyncio.run(app.templates_file(_Req(match={"name": "../x.zip"})))
    assert templates.safe_template_name('a/b:c') == "a_b_c.spyhop-template.zip" and templates.safe_template_name("  ") == ""
    assert templates.safe_template_name("x.zip") == "x.spyhop-template.zip"
    assert templates.template_stem("t.spyhop-template.zip") == "t" and templates.template_stem("t.zip") == "t"
    assert templates._download_name("https://drive.google.com/uc?export=download&id=1",
                                    {"Content-Disposition": 'attachment; filename="2026-NEA-CCB-spyhop_config.zip"'}) == "2026-NEA-CCB-spyhop_config.zip"
    assert templates._download_name("https://api.github.com/repos/team/spyhop-config/zipball", {}) == "spyhop-config"


def test_template_holds_data_and_protocol_settings_stay_local(tmp_path):
    """0.95 (0.96: saved reports are the template's again): settings, map display, GPS / NMEA inputs, map feeds and online overlays are each computer's:
    not in a template, and an older template's are left out. Data and protocol settings travel; waypoints, routes
    and overlays are still only added; restoring the backup takes away what the template added."""
    import asyncio, zipfile as _zf
    from spyhop import templates, feeds, __version__
    from spyhop.server import App

    a, b = App(tmp_path / "a"), App(tmp_path / "b")
    ca, cb = a.rec.cfg, b.rec.cfg
    ca.save_settings({"timezone": "UTC", "reminders": [{"id": "weather", "every": 20}],
                      "nmea_sources": [{"type": "serial", "port": "COM4", "baud": 4800}],
                      "online_feeds": [{"id": "abc12345", "name": "SMAs", "url": "https://example.org/FeatureServer/3",
                                        "color": "#ff0000", "refresh_min": 60}],
                      "mag_variation": "-14.5", "link_resights": True, "all_species": True})
    feeds.save_cache(ca, "abc12345", [{"type": "Feature", "properties": {}, "geometry": None}])
    for n, lat in (("Buoy A", "41.5"), ("Harbor", "41.9")):
        a.rec.tables["marks"].add({"Name": n, "Lat": lat, "Lon": "-70.1", "Shape": "Circle", "Color": "red"})
    (ca.routes_dir / "Line 1.gpx").write_text('<?xml version="1.0"?><gpx><rte><rtept lat="41" lon="-70"/></rte></gpx>', encoding="utf-8")
    (ca.overlays_dir / "zones.geojson").write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")

    info = _run(a.templates_changes(_Req()))
    assert (info["waypoints"], info["routes"], info["overlays"]) == (2, 1, 1) and info["min_default"] == "0.28.0"
    with pytest.raises(ValueErrorMsg, match="can't be newer"):
        asyncio.run(a.templates_save(_Req({"by": "H", "notes": "x", "name": "t", "min_spyhop": "99.0.0"})))
    r = _run(a.templates_save(_Req({"by": "H", "notes": "Team setup", "name": "team", "include": ["waypoints", "routes", "overlays"]})))
    tf = ca.saved_dir / r["name"]
    with _zf.ZipFile(tf) as z:
        names = set(z.namelist())
        doc = json.loads(z.read("spyhop-config.json"))
    assert names == {"spyhop-config.json", "species.csv", "event_types.csv", "crew.csv", "behaviors.csv", "shortcuts.csv",
                     "visibility.csv", "weather.csv", "cues.csv", "reticles.csv", "effort.csv", "rules.csv", "tables.json", "checklists.json",
                     "cloud.csv", "sea_state.csv", "glare.csv", "count_precision.csv", "id_reliability.csv", "photos.csv",
                     "waypoints.csv", "routes/Line 1.gpx", "overlays/zones.geojson"}
    assert doc["min_spyhop"] == "0.28.0" and doc["includes"] == ["waypoints", "routes", "overlays"] and doc["made_with"] == __version__
    assert not {"nmea_inputs", "map_feeds", "online_overlays", "map_display"} & set(doc) and "reports" in doc
    assert set(doc["settings"]) == set(templates.SHARED_SETTINGS) and doc["settings"]["mag_variation"] == "-14.5"
    assert doc["settings"]["all_species"] is True and doc["settings"]["link_resights"] is True

    # computer B: a waypoint called Harbor somewhere else, its own route of the same name, its own settings
    cb.save_settings({"nmea_sources": [{"type": "udp", "port": 10110}], "timezone": "local"})
    b.rec.tables["marks"].add({"Name": "Harbor", "Lat": "42.0", "Lon": "-70.5"})
    (cb.routes_dir / "Line 1.gpx").write_text('<?xml version="1.0"?><gpx><rte/></gpx>', encoding="utf-8")
    chk = _run(b.templates_check(_Req({"url": str(tf)})))
    st = {f["file"]: f for f in chk["files"]}
    assert st["waypoints.csv"]["status"] == "new" and st["waypoints.csv"]["add"] == 1
    assert st["routes/Line 1.gpx"]["status"] == "kept" and st["overlays/zones.geojson"]["status"] == "new"
    assert "Magnetic variation" in st[templates.DATA_SETTINGS_LABEL]["detail"] and st[templates.DATA_SETTINGS_LABEL]["part"] == "data"
    assert "every species" in st[templates.DATA_SETTINGS_LABEL]["detail"]          # 0.96: Configuration, locked
    assert not any(k.startswith(("Map feed", "GPS / NMEA", "Map display")) for k in st) and chk["online"] is None
    res = _run(b.templates_use(_Req({"token": chk["token"], "backup": True})))
    assert res["added"]["waypoints"] == 1 and res["added"]["overlays"] == 1 and res["added"]["feeds"] == 0
    assert cb.settings["mag_variation"] == "-14.5" and cb.settings["all_species"] is True
    assert cb.settings["timezone"] == "local" and cb.settings["online_feeds"] == []            # this computer's, untouched
    assert [x["name"] for x in cb.settings["nmea_sources"]] == ["UDP port 10110"]
    # restoring the backup takes away what the template added, and the template's settings go back
    chk3 = _run(b.templates_check(_Req({"backup": Path(res["backup"]).name})))
    assert {"waypoints.csv", "overlays/zones.geojson"} <= {f["file"] for f in chk3["files"] if f["status"] == "removed"}
    _run(b.templates_use(_Req({"token": chk3["token"], "backup": False})))
    assert cb.settings["mag_variation"] != "-14.5" and not (cb.overlays_dir / "zones.geojson").exists()

    # an older template's settings, display, inputs and feeds are left out
    with _zf.ZipFile(tf) as z:
        files = {n: z.read(n) for n in z.namelist()}
    files["spyhop-config.json"] = json.dumps({**doc, "settings": {**doc["settings"], "timezone": "UTC"},
                                              "map_display": {"marker_radius": "11"},
                                              "nmea_inputs": [{"type": "udp", "port": 1}], "map_feeds": []}).encode()
    t = templates.read_template(files)
    assert not t["problems"] and "timezone" not in t["settings"]["settings"] and t["display"] is None
    # a template that needs a newer Spyhop can't be used
    files["spyhop-config.json"] = json.dumps({**doc, "min_spyhop": "9.0.0"}).encode()
    t = templates.read_template(files)
    assert any("needs Spyhop 9.0.0" in x and __version__ in x for x in t["problems"])
    with pytest.raises(templates.TemplateError):
        templates.apply(cb, t)

    # the current template keeps only the template's settings; the rest are in spyhop-local.json
    cur = json.loads(cb.config_path.read_text(encoding="utf-8"))
    loc = json.loads(cb.local_path.read_text(encoding="utf-8"))
    assert set(cur["settings"]) == set(templates.SHARED_SETTINGS) and "nmea_inputs" not in cur and "reports" in cur
    assert loc["settings"]["timezone"] == "local" and loc["settings"]["nmea_sources"] and "reports" not in loc and "map_display" in loc


def test_prefetch_estimate_counts_without_listing(tmp_path):
    """0.27: the download estimate counts tiles arithmetically: a huge area at high zooms is instant
    (listing every tile held up the server for minutes), and a download that big is refused at once."""
    import asyncio, time as _t
    from spyhop.config import Config
    from spyhop.tiles import TileService
    cfg = Config(tmp_path)
    cfg.tile_sources = [{"name": "Esri test", "url": "https://example.org/{z}/{y}/{x}", "kind": "raster", "max_zoom": "19"}]
    ts = TileService(cfg)
    bounds = [30, -80, 50, -60]

    async def go():
        t0 = _t.monotonic()
        plan = await ts.plan_prefetch(0, bounds, 0, 18)
        assert _t.monotonic() - t0 < 0.5 and plan["total"] > 10_000_000 and plan["jobs"] == []
        small = await ts.plan_prefetch(0, bounds, 0, 4, jobs_limit=50000)
        assert small["total"] == len(small["jobs"]) == sum(ts._count_in(bounds, z) for z in range(5))
        assert small["jobs"][0][0] == "raster"
        t0 = _t.monotonic()
        with pytest.raises(ValueError, match="limit"):
            await ts.start_prefetch(0, bounds, 0, 18, name="Too big")
        assert _t.monotonic() - t0 < 0.5
    asyncio.run(go())


def test_file_replay_reads_spyhop_logs_and_plain_nmea(tmp_path):
    """FILE input: a Spyhop raw log (time stamp, input, sentence) is paced by its time stamps;
    a plain NMEA file by the RMC times; a quoted path (Windows' Copy as path) still works."""
    import asyncio, time as _t
    from spyhop.sources import SourceManager, Simulator, clean_path
    from spyhop.nmea import NmeaDecoder, with_checksum
    sim = Simulator(lat=42.5, lon=-69.0)
    stamped, plain = [], []
    for k in range(6):
        for ln in sim.step(1.0):
            body = ln.split("*")[0][1:].split(",")
            if body[0][2:] in ("RMC", "GGA"):
                body[1] = f"1200{k:02d}.00"          # a log 6 s long
            ln = with_checksum(",".join(body))
            stamped.append(f"2026-07-01T12:00:{k:02d}.000Z\tGPS 1\t{ln}")
            plain.append(ln)
    (tmp_path / "a.nmea").write_text("\n".join(stamped) + "\n", encoding="utf-8")
    (tmp_path / "b.nmea").write_text("\r\n".join(plain) + "\r\n", encoding="utf-8")
    assert clean_path(f' "{tmp_path / "a.nmea"}" ') == str(tmp_path / "a.nmea")

    async def run(name, speed):
        dec = NmeaDecoder()
        sm = SourceManager(dec)
        t0 = _t.time()
        await sm.start([{"type": "file", "path": f'"{tmp_path / name}"', "speed": speed, "loop": False}])
        await asyncio.wait_for(asyncio.gather(*sm.tasks), 10)
        took = _t.time() - t0
        st = sm.status[0]
        await sm.stop()
        return dec, st, took

    dec, st, took = asyncio.run(run("a.nmea", 10))
    assert st["state"] == "finished" and st["at"] == len(stamped)
    assert dec.state.lat and abs(dec.state.lat - 42.5) < 0.01
    assert 0.4 < took < 3            # 5 s of log at ×10
    dec, st, took = asyncio.run(run("b.nmea", 10))
    assert st["state"] == "finished" and dec.state.lat and abs(dec.state.lat - 42.5) < 0.01
    assert 0.4 < took < 3


def test_diagnostics_bundle_lists_folders_without_data(tmp_path):
    import zipfile, json as _json
    from spyhop import diag
    from spyhop.config import Config
    cfg = Config(tmp_path / "spy")
    (cfg.routes_dir / "Leg A.gpx").write_text("<gpx/>", encoding="utf-8")
    (cfg.data_dir / "SecretSurvey").mkdir()
    (cfg.data_dir / "SecretSurvey" / "SecretSurvey_sightings.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (cfg.saved_dir / "Ship.spyhop-template.zip").write_bytes(b"PK")
    cfg.save_settings({"online_feeds": [{"url": "https://x.org/f.json?key=SECRET"}],
                       "last_meta": {"chief_scientist": "Dr Secret"}})
    z = diag.make_bundle(cfg, {"survey": "none"}, tmp_path / "out")
    zz = zipfile.ZipFile(z)
    names = zz.namelist()
    assert {"folders.txt", "spyhop-local.json", "current/spyhop-config.json", "current/behaviors.csv"} <= set(names)
    assert "current/crew.csv" not in names
    f = zz.read("folders.txt").decode()
    assert "Leg A.gpx" in f and "Ship.spyhop-template.zip" in f and "routes/" in f and "current/" in f
    assert "SecretSurvey" not in f and "survey folders: 1, 1 files" in f
    s = zz.read("spyhop-local.json").decode()            # 0.95: map feeds are this computer's
    assert "SECRET" not in s and "https://x.org/f.json?…" in s
    assert "Dr Secret" not in s
    assert not any("SecretSurvey" in n for n in names)


def _fake_program(tmp_path):
    prog = tmp_path / "prog"
    (prog / "spyhop").mkdir(parents=True)
    (prog / "spyhop" / "__init__.py").write_text('__version__ = "0.1"\n', encoding="utf-8")
    (prog / "pyproject.toml").write_text("", encoding="utf-8")
    (prog / ".venv" / "bin").mkdir(parents=True)
    (prog / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    return prog


def _wait_helper(log_path, secs=20):
    import time as _t
    t0 = _t.time()
    while _t.time() - t0 < secs:
        if Path(log_path).exists() and "done" in Path(log_path).read_text(encoding="utf-8"):
            return Path(log_path).read_text(encoding="utf-8")
        _t.sleep(0.2)
    raise AssertionError("helper didn't finish: " + (Path(log_path).read_text(encoding="utf-8") if Path(log_path).exists() else "no log"))


def test_uninstall_plan_and_run(tmp_path, monkeypatch):
    import subprocess as _sp, sys as _sys
    from spyhop import uninstall, updater, shortcut
    from spyhop.config import Config
    prog = _fake_program(tmp_path)
    monkeypatch.setattr(updater, "PROGRAM_DIR", prog)
    monkeypatch.setattr(shortcut, "ROOT", prog)
    cfg = Config(tmp_path / "spy")
    (cfg.data_dir / "S1_sightings.csv").write_text("x\n", encoding="utf-8")
    # nothing is deleted beyond the program unless ticked; a chosen data folder is never deleted
    p = uninstall.plan(cfg, "uninstall")
    assert not p["problems"] and [d["path"] for d in p["delete"]] == [str(prog)]
    assert {k["path"] for k in p["keep"]} == {str(cfg.root), str(cfg.data_dir)}
    # survey data needs DELETE typed
    with pytest.raises(uninstall.UninstallError):
        uninstall.start(cfg, "uninstall", True, True, confirm="")
    # a git checkout is never deleted
    (prog / ".git").mkdir()
    assert uninstall.plan(cfg, "uninstall")["problems"]
    (prog / ".git").rmdir()
    # run it: settings deleted, the default data folder inside Spyhop's folder kept
    dead = _sp.Popen([_sys.executable, "-c", "pass"]); dead.wait()
    monkeypatch.setattr(uninstall.os, "getpid", lambda: dead.pid)
    r = uninstall.start(cfg, "uninstall", delete_settings=True, delete_data=False)
    _wait_helper(r["helper_log"])
    assert not prog.exists()
    assert (cfg.data_dir / "S1_sightings.csv").exists()
    assert not (cfg.root / "templates").exists() and not (cfg.root / "routes").exists()


def test_uninstall_refuses_unsafe_folders(tmp_path, monkeypatch):
    from spyhop import uninstall, updater
    from spyhop.config import Config
    cfg = Config(tmp_path / "spy")
    monkeypatch.setattr(updater, "PROGRAM_DIR", Path.home())
    assert uninstall.plan(cfg, "uninstall")["problems"]
    prog = _fake_program(tmp_path)
    monkeypatch.setattr(updater, "PROGRAM_DIR", prog)
    cfg2 = Config(prog / "inside")                     # Spyhop's folder inside the program folder
    assert any("inside the program folder" in x for x in uninstall.plan(cfg2, "uninstall")["problems"])


def test_reinstall_replaces_program_keeps_data(tmp_path, monkeypatch):
    import io as _io, zipfile as _zf, subprocess as _sp, sys as _sys
    from spyhop import uninstall, updater, shortcut
    from spyhop.config import Config
    prog = _fake_program(tmp_path)
    (prog / "old_only.txt").write_text("stale", encoding="utf-8")
    monkeypatch.setattr(updater, "PROGRAM_DIR", prog)
    monkeypatch.setattr(shortcut, "ROOT", prog)
    cfg = Config(tmp_path / "spy")
    (cfg.data_dir / "S1_sightings.csv").write_text("x\n", encoding="utf-8")
    buf = _io.BytesIO()
    with _zf.ZipFile(buf, "w") as z:
        z.writestr("org-spyhop-abc/spyhop/__init__.py", '__version__ = "9.9.9"\n')
        z.writestr("org-spyhop-abc/pyproject.toml", "")
        z.writestr("org-spyhop-abc/start-spyhop.sh", "")
    monkeypatch.setattr(updater, "_get", lambda url, accept=None: buf.getvalue())
    dead = _sp.Popen([_sys.executable, "-c", "pass"]); dead.wait()
    monkeypatch.setattr(uninstall.os, "getpid", lambda: dead.pid)
    r = uninstall.start(cfg, "reinstall", info={"zip": "x", "latest": "9.9.9"}, launch=False)
    _wait_helper(r["helper_log"])
    assert '9.9.9' in (prog / "spyhop" / "__init__.py").read_text(encoding="utf-8")
    assert not (prog / "old_only.txt").exists() and not (prog / ".venv").exists()
    assert (cfg.data_dir / "S1_sightings.csv").exists() and (cfg.current_dir / "species.csv").exists()
    assert not (cfg.root / "updates").exists()                # no copy of the old program is kept
    assert not list(tmp_path.glob(".spyhop-reinstall-*"))


def test_survey_records_template_and_version(tmp_path):
    """0.28: a survey's details silently record the Spyhop version and the template the setup came from,
    and whether the setup still matched it."""
    import csv as _csv
    from spyhop import templates, __version__
    rec = Recorder(tmp_path)
    cfg = rec.cfg

    def meta(prefix):
        with open(cfg.data_dir / prefix / f"{prefix}_metadata.csv", newline="", encoding="utf-8-sig") as fh:
            return {r["field"]: r["value"] for r in _csv.DictReader(fh)}
    rec.start_survey("A")
    m = meta("A")
    assert m["spyhop_version_created"] == __version__ and m["template_created"] == ""
    assert m["template_created_matches"] == "no — not saved as a template"
    rec.end_survey()
    p = templates.save_template(cfg, "Team", "H", "all", "v1")
    cfg.save_settings({"template_current": {"name": p.name, "how": "saved"}})
    rec.start_survey("B")
    assert (meta("B")["template_created"], meta("B")["template_created_matches"]) == ("Team.spyhop-template.zip", "yes")
    rec.set_meta({"organization": "NEAq"})                         # editing the details keeps what was recorded
    assert meta("B")["template_created"] == "Team.spyhop-template.zip" and meta("B")["organization"] == "NEAq"
    rec.end_survey()
    cfg.save_list("crew", [{"name": "JM", "full_name": "J. M."}])
    rec.start_survey("C")
    assert meta("C")["template_created_matches"] == "no — changed since: crew.csv"
    # waypoints don't count as a change of setup
    from spyhop.config import DEFAULT_LISTS
    rec.tables["marks"].add({"Name": "W", "Lat": "41", "Lon": "-70"})
    cfg.save_list("crew", [dict(zip(DEFAULT_LISTS["crew"][0], r)) for r in DEFAULT_LISTS["crew"][1]])
    assert templates.current_status(cfg) == {"name": "Team.spyhop-template.zip", "saved": True, "changed": [], "identity": {"name": "Team", "version": ""}, "modified": False, "label": "Team"}


def test_reticle_distances():
    """0.29: Lerczak & Hobbs (1998) distances from angles below the horizon/horizontal."""
    import math
    from spyhop import reticle as rt
    b = {"reticle_method": "binoculars", "reticle_deg_per_division": 0.573}
    h_ft = 10 / rt.FT                                                   # 10 m eye height
    assert abs(rt.distance_m(0, h_ft, b) - 11290) < 60                  # 0 reticles: the horizon, ~3.57 √h km
    near = rt.distance_m(10, h_ft, b)
    assert abs(near - 10 / math.tan(rt.dip(10) + math.radians(5.73))) < 1   # close in, the flat formula agrees
    d = rt.distance_m(1.3, 33, b)
    assert abs(rt.reading_for(d, 33, b) - 1.3) < 1e-6                   # map pick → reading, and back
    inc = {"reticle_method": "inclinometer"}
    assert abs(rt.distance_m(30, 750, inc) - 750 * rt.FT / math.tan(math.radians(30))) < 1
    # 0.38: evenly spaced marks, counted from the horizontal: mark 2 at 22.5° apart = 45° down
    marks = {"reticle_method": "marks", "reticle_deg_per_division": 22.5}
    assert abs(rt.distance_m(2, 1000, marks) - 1000 * rt.FT) < 1
    assert abs(rt.reading_for(rt.distance_m(1.5, 1000, marks), 1000, marks) - 1.5) < 1e-6
    with pytest.raises(rt.ReticleError, match="degrees between marks"):
        rt.distance_m(3, 1000, {"reticle_method": "marks"})
    with pytest.raises(rt.ReticleError, match="above the horizon"):
        rt.distance_m(-1, 33, b)


def test_reticle_sighting_altitude_and_platforms(tmp_path):
    """0.29: Unit = reticle places the animal from the bearing, the reading and the altitude; Alt is filled
    from the survey's Platform altitude; a Stationary platform records no trackline in the background."""
    from spyhop import reticle as rt, geo
    rec = Recorder(tmp_path)
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    rec.cfg.save_settings({"distance_unit": "reticles-binos", "tracking_interval": 1})      # 0.37: the reticles list
    rec.cfg.save_settings({"observer_altitude": "33"})          # 0.54: Settings → General (was the survey's Platform altitude)
    rec.start_survey("R", meta={"platform_type": "Shipboard"})
    r = rec.new_row("sightings", {"Bearing": "90", "BrgRef": "T", "Distance": "1"}, lat=41.0, lon=-70.0)["row"]
    row = next(x for x in rec.tables["sightings"].rows if x["RowID"] == r["RowID"])
    assert row["Altitude"] == "33" and row["DistUnit"] == "reticles-binos"
    got = geo.haversine_m(41.0, -70.0, float(row["SigLat"]), float(row["SigLon"]))
    assert abs(got - rt.distance_m(1, 33, {"reticle_method": "binoculars", "reticle_deg_per_division": 0.573})) < 2
    rec.edit("sightings", r["RowID"], {"Altitude": "66"})                      # a higher eye: further away
    row = next(x for x in rec.tables["sightings"].rows if x["RowID"] == r["RowID"])
    assert geo.haversine_m(41.0, -70.0, float(row["SigLat"]), float(row["SigLon"])) > got * 1.2
    with pytest.raises(ValueError, match="is a number"):
        rec.cfg.save_settings({"observer_altitude": "high"})
    assert "platform_altitude_ft" not in [m[0] for m in schema.SURVEY_META]
    with pytest.raises(ValueErrorMsg, match="Shipboard, Aerial, Stationary or Other"):
        rec.set_meta({"platform_type": "Vessel"})
    rec.end_survey()
    # a stationary platform: no background track points
    rec.start_survey("S", meta={"platform_type": "Stationary"})
    n = len(rec.track.points)
    rec._last_track_t = 0
    rec.tick_tracker()
    assert len(rec.track.points) == n
    rec.decoder.feed(with_checksum("GPRMC,120001,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    rec._last_track_t = 0
    rec.tick_tracker()
    assert len(rec.track.points) == n                                         # still nothing
    rec.set_meta({"platform_type": "Other"})                                  # a moving platform again
    rec._last_track_t = 0
    rec.tick_tracker()
    assert len(rec.track.points) == n + 1


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_uninstall_reinstall_git_checkout(tmp_path, monkeypatch):
    """0.29: a git checkout can be reinstalled (reset to GitHub's branch, .venv removed) or uninstalled only
    when nothing would be lost; otherwise the plan says why."""
    import subprocess as _sp, sys as _sys
    from spyhop import uninstall, updater, shortcut
    from spyhop.config import Config
    g = lambda *a, cwd=None: _sp.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True)  # noqa: E731
    remote = tmp_path / "remote.git"
    g("init", "--bare", "-b", "main", str(remote))
    prog = _fake_program(tmp_path)
    (prog / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    g("init", "-b", "main", cwd=prog)
    g("-c", "user.email=t@t", "-c", "user.name=t", "add", "-A", cwd=prog)
    g("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-m", "v1", cwd=prog)
    g("remote", "add", "origin", str(remote), cwd=prog)
    g("push", "-u", "origin", "main", cwd=prog)
    monkeypatch.setattr(updater, "PROGRAM_DIR", prog)
    monkeypatch.setattr(shortcut, "ROOT", prog)
    cfg = Config(tmp_path / "spy")
    assert uninstall.plan(cfg, "reinstall")["problems"] == []
    (prog / "spyhop" / "__init__.py").write_text('__version__ = "local edit"\n', encoding="utf-8")
    p = uninstall.plan(cfg, "reinstall")
    assert p["problems"] and "uncommitted changes" in p["problems"][0]
    g("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-am", "local", cwd=prog)
    assert "not pushed" in uninstall.plan(cfg, "uninstall")["problems"][0]
    g("reset", "--hard", "HEAD~1", cwd=prog)
    # reinstall: reset to the remote's branch, the Python set-up removed, the folder and .git kept
    dead = _sp.Popen([_sys.executable, "-c", "pass"]); dead.wait()
    monkeypatch.setattr(uninstall.os, "getpid", lambda: dead.pid)
    (prog / "stray.txt").write_text("x", encoding="utf-8")
    assert "uncommitted" in uninstall.plan(cfg, "reinstall")["problems"][0]      # untracked files count too
    (prog / "stray.txt").unlink()
    r = uninstall.start(cfg, "reinstall", launch=False)
    log = _wait_helper(r["helper_log"])
    assert "git reset" in log and not (prog / ".venv").exists() and (prog / ".git").is_dir()
    assert (prog / "spyhop" / "__init__.py").read_text(encoding="utf-8") == '__version__ = "0.1"\n'


def test_resights(tmp_path):
    """0.30: Add resight copies the species, numbers, confidences and FieldID and links to the first
    sighting; ResightOf is checked; QC, the merged CSV and the grouping helpers know about resights."""
    from spyhop import resights, qc
    rec = Recorder(tmp_path)
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    rec.start_survey("RS", meta={"platform_type": "Shipboard"})
    a = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "2", "Calves": "0", "NumConf": "±2",
                                  "IDrel": "Definite", "FieldID": "HW-7", "Notes": "first"})["row"]
    b = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})["row"]
    r1 = rec.add_resight(a["RowID"])["row"]
    assert r1["ResightOf"] == a["SightNo"] and r1["Species"] == "Humpback whale" and r1["Count"] == "2"
    assert r1["NumConf"] == "±2" and r1["IDrel"] == "Definite" and r1["FieldID"] == "HW-7" and r1["Notes"] == ""
    rec.edit("sightings", r1["RowID"], {"Count": "3", "Calves": "1"})
    r2 = rec.add_resight(r1["RowID"])["row"]                    # a resight of a resight → the first sighting
    assert r2["ResightOf"] == a["SightNo"] and r2["Count"] == "3" and r2["Calves"] == "1"
    # typed by hand: checked, and chains flattened
    with pytest.raises(ValueErrorMsg, match="no sighting 99"):
        rec.edit("sightings", b["RowID"], {"ResightOf": "99"})
    with pytest.raises(ValueErrorMsg, match="itself"):
        rec.edit("sightings", b["RowID"], {"ResightOf": b["SightNo"]})
    w = rec.edit("sightings", b["RowID"], {"ResightOf": r1["SightNo"]})
    row_b = next(x for x in rec.tables["sightings"].rows if x["RowID"] == b["RowID"])
    assert row_b["ResightOf"] == a["SightNo"] and "first sighting" in w["warnings"][0]
    with pytest.raises(ValueErrorMsg, match="resight of this sighting"):
        rec.edit("sightings", a["RowID"], {"ResightOf": r1["SightNo"]})
    rows = rec.tables["sightings"].rows
    gs = resights.groups(rows)
    assert len(gs) == 1 and gs[0][0]["RowID"] == a["RowID"] and len(gs[0]) == 4
    # QC: b is a fin whale linked to a humpback → warning; a dangling link → warning
    issues = qc.run_qc(rec)["issues"]
    assert any(i["check"] == "Resights linked" and "Species" in i["message"] for i in issues)
    rec.edit("sightings", b["RowID"], {"ResightOf": ""})
    rec.delete("sightings", a["RowID"])
    issues = qc.run_qc(rec)["issues"]
    assert sum(1 for i in issues if i["check"] == "Resights linked" and "no such sighting" in i["message"]) == 2
    head, merged = rec.merged_rows()
    assert "ResightOf" in head and any(m.get("ResightOf") == a["SightNo"] for m in merged)
    with pytest.raises(ValueErrorMsg, match="no longer exists"):
        rec.add_resight(a["RowID"])


def test_effort_kinds_segments_and_insert(rec):
    """0.31: LINE/FOLLOW/PHOTO count as on effort; Toggle effort returns to the last kind; effort segments
    number status changes; Insert row averages or copies the time and position, with a note."""
    from spyhop import qc
    from spyhop.recorder import parse_time
    from datetime import datetime, timedelta, timezone
    e = rec.tables["effort"]
    a = rec.new_row("effort", {"Effort": "TRANSECT"})["row"]
    rec.edit("effort", a["RowID"], {"DateTime": "2026-11-04T12:10:00+00:00"})
    rec.new_row("effort", {"Effort": "TRANSECT", "SeaState": "3"})
    rec.toggle_effort()                                           # TRANSECT → OFF
    assert e.rows[-1]["Effort"] == "OFF"
    rec.toggle_effort()                                           # OFF → TRANSECT (the last kind), not ON
    assert e.rows[-1]["Effort"] == "TRANSECT"
    rec.new_row("effort", {"Effort": "FOLLOW"})
    # 0.90: EffNo, a number for each row that stays with it (replaces the effort segment)
    assert [r["EffNo"] for r in e.rows] == ["1", "2", "3", "4", "5", "6"]
    assert rec._track_state(datetime.now(timezone.utc) + timedelta(seconds=5)) == "FOLLOW"
    rec.delete("effort", e.rows[3]["RowID"])
    assert [r["EffNo"] for r in e.rows] == ["1", "2", "3", "5", "6"]
    rec.undo("effort")
    assert [r["EffNo"] for r in e.rows] == ["1", "2", "3", "4", "5", "6"]
    # Insert row: average of the rows either side, with a note; copies; refusals
    s1 = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})["row"]
    s2 = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})["row"]
    rec.edit("sightings", s1["RowID"], {"DateTime": "2026-11-04T12:00:00+00:00", "PlatformLat": "41.9", "PlatformLon": "-70.3"})
    rec.edit("sightings", s2["RowID"], {"DateTime": "2026-11-04T12:10:00+00:00", "PlatformLat": "42.1", "PlatformLon": "-70.5"})
    mid = rec.insert_row("sightings", s1["RowID"], "average")["row"]
    S = rec.tables["sightings"].rows
    assert [r["RowID"] for r in S].index(mid["RowID"]) == 1
    assert parse_time(mid["DateTime"]) == parse_time("2026-11-04T12:05:00+00:00")
    assert abs(float(mid["PlatformLat"]) - 42.0) < 1e-6 and abs(float(mid["PlatformLon"]) + 70.4) < 1e-6
    assert mid["Notes"].startswith("Inserted: time and position averaged from the rows before and after")
    nxt = rec.insert_row("sightings", s2["RowID"], "previous", where="before")["row"]
    assert parse_time(nxt["DateTime"]) == parse_time(mid["DateTime"]) and "copied from the row before" in nxt["Notes"]
    with pytest.raises(ValueErrorMsg, match="no row after"):
        rec.insert_row("sightings", s2["RowID"], "next")
    with pytest.raises(ValueErrorMsg, match="before the Start row"):
        rec.insert_row("effort", e.rows[0]["RowID"], "next", where="before")
    rec.end_survey()
    with pytest.raises(ValueErrorMsg, match="after the End row"):
        rec.insert_row("effort", e.rows[-1]["RowID"], "previous")
    ins = rec.insert_row("effort", e.rows[-2]["RowID"], "previous")["row"]       # fixing an ended survey is allowed
    assert e.rows[-2]["RowID"] == ins["RowID"] and e.rows[-1]["Effort"] == "End"
    head, merged = rec.merged_rows()
    assert "EffNo" in head and "Segment" not in head


def test_survey_notes_and_column_layout(rec):
    rec.set_meta({"survey_notes": "Calm morning.\nFog after 14:00", "organization": "NEAq"})
    assert rec.read_meta()["survey_notes"] == "Calm morning.\nFog after 14:00"
    assert "survey_notes" not in rec.cfg.settings["last_meta"] and rec.cfg.settings["last_meta"]["organization"] == "NEAq"
    from spyhop.server import clean_column_layout
    got = clean_column_layout({"sightings": {"order": ["Species", "Nope", "Species", "DateTime"], "widths": {"Notes": "2000", "Count": 10, "X": 50}},
                               "bogus": {"order": ["a"]}})
    assert got == {"sightings": {"order": ["Species", "DateTime"], "widths": {"Notes": 800, "Count": 30}}}
    rec.cfg.save_settings({"column_layout": got})
    import json
    assert "column_layout" in rec.cfg.local_path.read_text(encoding="utf-8") and "column_layout" not in rec.cfg.config_path.read_text(encoding="utf-8")


def test_clock_bearings_and_insert_at_time(rec):
    """0.32: Ref C clock bearings (each hour 30° from the heading); Insert row at a typed time takes the
    position from the trackline; First surfacing in the default behaviors; fade in minutes."""
    from spyhop import geo, qc
    from spyhop.config import DEFAULT_DISPLAY, DEFAULT_LISTS
    from datetime import timedelta
    assert geo.to_true_bearing(3, "C", 45.0, None) == 135.0 and geo.to_true_bearing(12, "C", 45.0, None) == 45.0
    assert geo.to_true_bearing(13, "C", 45.0, None) is None
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Bearing": "3", "BrgRef": "C",
                                  "Distance": "1", "DistUnit": "nm"})["row"]
    assert s["VesHdg"] == "45"
    want = geo.destination(float(s["PlatformLat"]), float(s["PlatformLon"]), 135.0, 1852.0)
    assert abs(float(s["SigLat"]) - want[0]) < 1e-5 and abs(float(s["SigLon"]) - want[1]) < 1e-5
    w = rec.edit("sightings", s["RowID"], {"Bearing": "20"})["warnings"]
    assert any("clock bearing" in x for x in w)
    assert any(i["check"] == "Plausible bearings and distances" and "clock bearing" in i["message"] for i in qc.run_qc(rec)["issues"])
    # a map-picked position back to the nearest hour
    row = {"PlatformLat": s["PlatformLat"], "PlatformLon": s["PlatformLon"], "SigLat": f"{want[0]:.6f}", "SigLon": f"{want[1]:.6f}", "BrgRef": "C", "VesHdg": "45", "DistUnit": "nm"}
    rec._fill_bearing_distance(row)
    assert row["Bearing"] == "3" and row["BrgRef"] == "C"
    # insert at a typed time: the trackline position then
    from spyhop.recorder import parse_time
    t0 = parse_time(s["DateTime"])
    rec.track.points[:] = [{"DateTime": (t0 - timedelta(minutes=10)).isoformat(), "PlatformLat": "41.0", "PlatformLon": "-70.0", "SOG": "", "COG": "", "Effort": "ON"},
                           {"DateTime": (t0 + timedelta(minutes=10)).isoformat(), "PlatformLat": "41.2", "PlatformLon": "-70.4", "SOG": "", "COG": "", "Effort": "ON"}]
    hhmm = (t0 - timedelta(minutes=5)).astimezone(rec.tz()).strftime("%H:%M:%S")
    r = rec.insert_row("sightings", s["RowID"], "time", time_text=hhmm)["row"]
    assert abs(float(r["PlatformLat"]) - 41.05) < 1e-6 and abs(float(r["PlatformLon"]) + 70.1) < 1e-6
    assert rec.tables["sightings"].rows[0]["RowID"] == r["RowID"]           # in time order, before the sighting
    assert r["Notes"].startswith("Inserted: time typed in") and "trackline" in r["Notes"]
    with pytest.raises(ValueErrorMsg, match="Type the time"):
        rec.insert_row("sightings", s["RowID"], "time", time_text="")
    assert any(b[0] == "First surfacing" for b in DEFAULT_LISTS["behaviors"][1])
    assert DEFAULT_DISPLAY["fade_min"] == "30" and "fade_hours" not in DEFAULT_DISPLAY


def test_pane_layout_is_kept_on_this_computer(tmp_path):
    """0.33: the three panes' sizes and states are a local setting, cleaned by the server."""
    from spyhop.server import clean_pane_layout
    from spyhop.config import Config, DEFAULT_SETTINGS
    assert "view" not in DEFAULT_SETTINGS and "split_ratio" not in DEFAULT_SETTINGS
    got = clean_pane_layout({"fx": 0.05, "fy": "0.7", "min": {"map": 1, "data": 0, "x": True}, "max": "bogus"})
    assert got == {"fx": 0.15, "fy": 0.7, "min": {"map": True, "util": False, "data": False}, "max": None}
    assert clean_pane_layout({"max": "data"})["max"] == "data" and clean_pane_layout(None) == {"min": {"map": False, "util": False, "data": False}, "max": None}
    cfg = Config(tmp_path)
    cfg.save_settings({"pane_layout": got})
    assert "pane_layout" in cfg.local_path.read_text(encoding="utf-8") and "pane_layout" not in cfg.config_path.read_text(encoding="utf-8")


def test_resight_swim_speed_check_and_default_lists(tmp_path):
    """0.34: the Error check warns when animals would have swum faster than 30 kn between one
    sighting of them and the next; vessels, debris and fishing gear are sightings, moorings events."""
    from datetime import datetime, timedelta
    from spyhop import qc
    from spyhop.config import DEFAULT_LISTS
    rec = Recorder(tmp_path)
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    rec.start_survey("SP", meta={"platform_type": "Shipboard"})
    a = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "SigLat": "41.9", "SigLon": "-70.3"})["row"]
    b = rec.add_resight(a["RowID"])["row"]
    c = rec.add_resight(a["RowID"])["row"]
    t0 = datetime.fromisoformat(a["DateTime"])
    rec.edit("sightings", b["RowID"], {"DateTime": (t0 + timedelta(minutes=10)).isoformat(), "SigLat": "41.91", "SigLon": "-70.3"})  # 0.6 nm in 10 min
    rec.edit("sightings", c["RowID"], {"DateTime": (t0 + timedelta(minutes=12)).isoformat(), "SigLat": "42.0", "SigLon": "-70.3"})   # 5.4 nm in 2 min
    fast = [i for i in qc.run_qc(rec)["issues"] if i["check"] == "Resight swim speeds"]
    assert len(fast) == 1 and fast[0]["row_id"] == c["RowID"] and fast[0]["level"] == "warning" and fast[0]["column"] == "SigLat"
    assert "162 kn" in fast[0]["message"] and f"sighting {b['SightNo']}" in fast[0]["message"]
    species = {r[0]: r[1] for r in DEFAULT_LISTS["species"][1]}
    events = {r[0] for r in DEFAULT_LISTS["event_types"][1]}
    assert species["Vessel sighted"] == "UNVE" and species["Fishing gear - reported"] == "FG-U" and species["Marine debris"] == "DE-U"
    assert {"Mooring deployed", "Mooring recovered"} <= events
    assert not events & {"Vessel sighted", "Marine debris", "Gear Reported", "Photo-ID session start", "Fishing gear sighted", "Acoustic recorder deployed"}


def test_smooth_vessel_is_a_setting_of_this_computer(tmp_path):
    """0.35: Smooth vessel movement (drawing only) is on by default and kept in spyhop-local.json."""
    from spyhop.config import Config, DEFAULT_SETTINGS, SHARED_SETTINGS
    assert DEFAULT_SETTINGS["smooth_vessel"] is True and "smooth_vessel" not in SHARED_SETTINGS
    cfg = Config(tmp_path)
    cfg.save_settings({"smooth_vessel": False})
    assert '"smooth_vessel": false' in cfg.local_path.read_text(encoding="utf-8") and "smooth_vessel" not in cfg.config_path.read_text(encoding="utf-8")
    assert Config(tmp_path).settings["smooth_vessel"] is False


def _sim_fix(rec):
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))


def test_one_folder_per_survey_with_its_template(tmp_path):
    """0.36: each survey has its own folder with its tables, details, the template copy, raw logs and
    exports; Delete Survey Data removes the folder. 0.97: the data folder holds nothing else."""
    rec = Recorder(tmp_path)
    _sim_fix(rec)
    rec.cfg.save_settings({"nmea_log_enabled": True})
    rec.start_survey("Leg 1", meta={"platform_type": "Shipboard"})
    d = rec.cfg.data_dir / "Leg 1"
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})
    _sim_fix(rec)
    for t in rec.tables.values():
        t.save()
    names = {p.name for p in d.iterdir()}
    assert {"Leg 1_sightings.csv", "Leg 1_effort.csv", "Leg 1_metadata.csv", "Leg 1_template.zip", "Leg 1_track.csv"} <= names
    rec.new_row("marks", {"Name": "WP1"})
    rec.tables["marks"].save()
    # 0.97: the data folder holds only survey folders; waypoints are in <Spyhop folder>/waypoints
    assert [p.name for p in rec.cfg.data_dir.iterdir()] == ["Leg 1"]
    assert rec.cfg.waypoints_path == tmp_path / "waypoints" / "waypoints.csv" and rec.cfg.waypoints_path.is_file()
    assert rec.raw_log_status()["folder"] == str(d / "nmea_logs") and any((d / "nmea_logs").iterdir())
    assert rec.cfg.export_dir == tmp_path / ".exports" and not (d / "exports").exists()     # 0.117: outside the survey
    st = rec.template_status()
    assert st["saved"] and st["differs"] == []
    with zipfile.ZipFile(d / "Leg 1_template.zip") as z:
        assert "spyhop-config.json" in z.namelist() and "species.csv" in z.namelist()
    assert [s["prefix"] for s in rec.list_surveys()] == ["Leg 1"] and rec.list_surveys()[0]["has_template"]
    # the survey keeps its template when the computer's lists change later
    rec.end_survey()
    rows = rec.cfg.lists["species"] + [{"name": "Spyhop test whale", "color": "pink", "species_code": "SPTW"}]
    rec.cfg.save_list("species", rows)
    assert "species.csv" in rec.template_status()["differs"]
    rec.clear_survey()
    assert not d.exists() and rec.list_surveys() == []
    rec.close_survey()
    assert rec.cfg.export_dir is None and rec.cfg.nmea_log_dir is None


def test_survey_package_save_and_open(tmp_path):
    """0.36: <survey>.spyhop-survey.zip holds the survey's files (RowIDs kept) and its template copy, with
    checksums; another computer opens it as it was, under a new name if the name is taken."""
    rec = Recorder(tmp_path / "a")
    _sim_fix(rec)
    rec.start_survey("Leg 2", meta={"platform_type": "Shipboard"})
    s = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "2"})["row"]
    rec.cfg.save_settings({"nmea_log_enabled": True})
    rec.set_raw_logging()
    _sim_fix(rec)
    rec.save_package()                                          # made in the staging folder (0.117), never packaged
    p = rec.save_package()
    assert p.name == "Leg 2.spyhop-survey.zip" and p.parent == rec.cfg.root / ".exports"
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
        man = json.loads(z.read("Leg 2/spyhop-survey.json"))
    assert "Leg 2/Leg 2_sightings.csv" in names and "Leg 2/Leg 2_template.zip" in names
    assert not any("/exports/" in n or "/nmea_logs/" in n for n in names)
    assert man["survey"] == "Leg 2" and man["status"] == "active" and man["has_template"] and len(man["files"]["Leg 2_sightings.csv"]["sha256"]) == 64
    with zipfile.ZipFile(rec.save_package(logs=True)) as z:
        assert any("/nmea_logs/" in n for n in z.namelist())
    data = p.read_bytes()
    # another computer
    other = Recorder(tmp_path / "b")
    got = other.open_package(data)
    assert got["opened"] == "Leg 2" and other.survey["prefix"] == "Leg 2" and other.tracking_on() == other.survey_active()
    assert [r["RowID"] for r in other.tables["sightings"].rows] == [s["RowID"]]
    assert got["template"]["saved"] and got["template"]["differs"] == []
    # the name is taken: nothing overwritten, a new name suggested; with it the files are renamed
    again = other.open_package(data)
    assert again["exists"] and again["suggest"] == "Leg 2 (2)"
    got2 = other.open_package(data, "Leg 2 (2)")
    d2 = other.cfg.survey_dir("Leg 2 (2)")
    assert got2["opened"] == "Leg 2 (2)" and (d2 / "Leg 2 (2)_sightings.csv").is_file() and (d2 / "Leg 2 (2)_template.zip").is_file()
    assert other.tables["sightings"].rows[0]["Species"] == "Humpback whale"
    assert sorted(x["prefix"] for x in other.list_surveys()) == ["Leg 2", "Leg 2 (2)"]

    def repack(edit):
        src = zipfile.ZipFile(io.BytesIO(data))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in src.namelist():
                b = src.read(n)
                z.writestr(n, edit(n, b))
        return buf.getvalue()
    with pytest.raises(ValueErrorMsg, match="checksum"):
        other.open_package(repack(lambda n, b: b + b"x" if n.endswith("_sightings.csv") else b), "X")
    with pytest.raises(ValueErrorMsg, match="needs Spyhop 9.0.0"):
        other.open_package(repack(lambda n, b: json.dumps({**json.loads(b), "min_spyhop": "9.0.0"}).encode() if n.endswith(".json") else b), "X")
    with pytest.raises(ValueErrorMsg, match="unsafe"):
        other.open_package(repack(lambda n, b: json.dumps({**json.loads(b), "files": {"../evil.csv": {"sha256": ""}}}).encode() if n.endswith(".json") else b), "X")
    with pytest.raises(ValueErrorMsg, match="no spyhop-survey.json"):
        other.open_package(zipfile.ZipFile(p).read("Leg 2/Leg 2_template.zip"), "X")
    with pytest.raises(ValueErrorMsg, match="isn't a zip"):
        other.open_package(b"hello", "X")
    assert not other.cfg.survey_dir("X").exists() and not any(q.name.startswith(".") for q in other.cfg.data_dir.iterdir())


def test_reticles_visibility_weather_lists_and_glare(tmp_path):
    """0.37: reticles, visibility and weather are drop-down lists in the template; each reticle is a Unit
    reticles-<name>; glare start/end/ref in Effort are checked; no UNK observer by default."""
    from spyhop import reticle as rt, geo, qc
    from spyhop.config import DEFAULT_LISTS
    rec = Recorder(tmp_path)
    cfg = rec.cfg
    assert {"visibility", "weather", "reticles"} <= set(cfg.lists) and (cfg.current_dir / "reticles.csv").is_file()
    assert "UNK" not in [r[0] for r in DEFAULT_LISTS["crew"][1]]
    assert rec.list_values("distunit") == ["m", "km", "nm", "mi", "yd", "reticles-binos", "reticles-big-eyes", "reticles-incl", "reticles-Other"]
    assert "reticle_method" not in cfg.settings
    # checked when saved
    for bad, msg in [({"name": "big eyes", "method": "binoculars", "deg_per_division": "0.1"}, "no spaces"),
                     ({"name": "x", "method": "laser"}, "how readings are taken"),
                     ({"name": "x", "method": "binoculars", "deg_per_division": ""}, "degrees per reticle division"),
                     ({"name": "x", "method": "marks", "deg_per_division": ""}, "degrees between marks"),
                     ({"name": "x", "method": "marks", "deg_per_division": "50"}, "at most 45")]:
        with pytest.raises(ValueError, match=msg):
            cfg.save_list("reticles", [bad])
    cfg.save_list("reticles", [{"name": "big-eyes", "method": "Binoculars", "magnification": "25", "deg_per_division": "0.0771"},
                               {"name": "strut", "method": "marks", "magnification": "7", "deg_per_division": "10"},
                               {"name": "incl", "method": "inclinometer", "magnification": "7"}])
    by = {r["name"]: r for r in cfg.lists["reticles"]}
    assert by["strut"]["deg_per_division"] == "10" and by["strut"]["magnification"] == "" and by["incl"]["magnification"] == ""
    assert "marks" not in cfg.list_header("reticles")
    assert by["big-eyes"]["method"] == "binoculars"
    _sim_fix(rec)
    rec.cfg.save_settings({"observer_altitude": "750"})
    rec.start_survey("R", meta={"platform_type": "Aerial"})
    def place(unit, dist):
        r = rec.new_row("sightings", {"Bearing": "90", "BrgRef": "T", "Distance": dist, "DistUnit": unit}, lat=41.0, lon=-70.0)
        row = next(x for x in rec.tables["sightings"].rows if x["RowID"] == r["row"]["RowID"])
        return row, r.get("warnings", [])
    row, _ = place("reticles-strut", "2")
    got = geo.haversine_m(41.0, -70.0, float(row["SigLat"]), float(row["SigLon"]))
    assert abs(got - rt.distance_m(2, 750, rt.settings_for(by["strut"]))) < 2 and 600 < got < 700   # 20° down from 750 ft
    row, _ = place("reticles-incl", "20")
    assert abs(geo.haversine_m(41.0, -70.0, float(row["SigLat"]), float(row["SigLon"])) - got) < 2   # the same angle, read directly
    row, _ = place("reticles-strut", "1")                        # 10° down: further than mark 2
    assert geo.haversine_m(41.0, -70.0, float(row["SigLat"]), float(row["SigLon"])) > got * 1.9
    with pytest.raises(ValueErrorMsg, match="choose one of"):
        place("reticles-nope", "1")
    # glare
    e = rec.new_row("effort", {"Effort": "ON", "Glare": "Moderate", "GlareStart": "100", "GlareEnd": "140", "GlareRef": "T"})["row"]
    assert rec.list_values("visibility")[0] == "0.1 nm" and rec.list_values("weather")[0] == "Clear"
    rec.new_row("effort", {"Effort": "ON", "GlareStart": "2", "GlareEnd": "", "GlareRef": "C"})     # GlareEnd would be copied forward
    rec.new_row("effort", {"Effort": "ON", "GlareStart": "13", "GlareEnd": "3", "GlareRef": "C"})
    issues = [i for i in qc.run_qc(rec)["issues"] if i["check"] == "Glare bearings"]
    msgs = " | ".join(i["message"] for i in issues)
    assert "Glare is Moderate: give Gstart and Gend" in msgs and "Gstart 13 is outside 1–12" in msgs
    assert not any(i["row_id"] == e["RowID"] for i in issues)
    # 0.45: Glare None → Gstart / Gend NA; other glare → bearings (NA refused); Gref defaults to M
    n = rec.new_row("effort", {"Effort": "ON", "Glare": "None", "GlareStart": "", "GlareEnd": ""})["row"]
    assert (n["GlareStart"], n["GlareEnd"]) == ("NA", "NA")
    with pytest.raises(ValueErrorMsg, match="set Glare first"):
        rec.edit("effort", n["RowID"], {"GlareStart": "90"})
    n = rec.edit("effort", n["RowID"], {"Glare": "Slight"})["row"]
    assert (n["GlareStart"], n["GlareEnd"]) == ("", "")
    with pytest.raises(ValueErrorMsg, match="NA only when Glare is None"):
        rec.edit("effort", n["RowID"], {"GlareStart": "NA"})
    assert schema.column("effort", "GlareRef")["default"] == ""          # 0.88: blank until Gstart / Gend is given
    head, merged = rec.merged_rows()
    assert {"GlareStart", "GlareEnd", "GlareRef"} <= set(head)


def test_data_settings_are_locked_during_a_survey(tmp_path):
    """0.37: during an active survey the lists (reticles, visibility and weather too), magnetic variation and
    the tracking settings can't change, by Settings, by reading the files again, or by using a template."""
    import asyncio
    from spyhop.server import App
    from spyhop import templates
    app = App(tmp_path)
    cfg = app.rec.cfg
    _run(app.templates_save(_Req({"by": "HJ", "notes": "first", "name": "Team"})))
    cfg.save_list("weather", [{"name": "Sunny"}, {"name": "Murky"}])            # differs from the saved template now
    other_shortcuts = (cfg.current_dir / "shortcuts.csv").read_text(encoding="utf-8")
    _sim_fix(app.rec)
    app.rec.start_survey("L", meta={"platform_type": "Shipboard"})
    for list_name in ("weather", "reticles", "visibility"):
        with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
            asyncio.run(app.save_list(_Req({"list": list_name, "rows": [{"name": "x", "method": "inclinometer"}]})))
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.settings(_Req({"updates": {"mag_variation": "-14"}})))
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.settings(_Req({"updates": {"tracking_interval": 99}})))
    _run(app.settings(_Req({"updates": {"latlon_format": "DD", "tracking_interval": cfg.settings["tracking_interval"]}})))  # display: fine
    # reading the files again puts a hand-edited locked list back, but takes the shortcuts
    (cfg.current_dir / "weather.csv").write_text("name\nHail\n", encoding="utf-8")
    (cfg.current_dir / "shortcuts.csv").write_text(other_shortcuts.replace("Mod+Shift+K", "Mod+Shift+J"), encoding="utf-8")
    r = _run(app.reload_config(_Req()))
    assert r["kept"] == ["weather.csv"] and [x["name"] for x in cfg.lists["weather"]] == ["Sunny", "Murky"]
    assert "Sunny" in (cfg.current_dir / "weather.csv").read_text(encoding="utf-8")
    assert any(s["combo"] == "Mod+Shift+J" for s in cfg.shortcuts)
    # 0.57: no template can be used or saved during a survey (0.40–0.56 took its preferences)
    chk = _run(app.templates_check(_Req({"template": "Team.spyhop-template.zip"})))
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.templates_use(_Req({"token": chk["token"]})))
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.templates_save(_Req({"by": "H", "notes": "x", "name": "During"})))
    assert [x["name"] for x in cfg.lists["weather"]] == ["Sunny", "Murky"]
    app.rec.end_survey()
    app.rec.close_survey()                      # 0.92: locked while a survey is open
    _run(app.templates_use(_Req({"token": _run(app.templates_check(_Req({"template": "Team.spyhop-template.zip"})))["token"]})))
    assert [x["name"] for x in cfg.lists["weather"]][0] == "Clear"


def test_calves_na_reports_without_resights_and_undo_keys(tmp_path):
    """0.38: Calves takes NA; reports read only the first sighting of each group (no resights);
    undo / redo are Mod+Z / Mod+Shift+Z by default."""
    from spyhop import qc, reports
    from spyhop.config import DEFAULT_SHORTCUTS
    rec = Recorder(tmp_path)
    _sim_fix(rec)
    rec.start_survey("N", meta={"platform_type": "Shipboard"})
    g = rec.new_row("sightings", {"Species": "Fishing gear - reported", "Count": "1", "Calves": "na"})["row"]
    assert next(r for r in rec.tables["sightings"].rows if r["RowID"] == g["RowID"])["Calves"] == "NA"
    with pytest.raises(ValueErrorMsg, match=r"whole number \(or NA\)"):
        rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Calves": "some"})
    assert rec.parse_value("sightings", "Count", "na", {})[0] == "NA"          # 0.94: NA in any cell (was only Calves)
    issues = [i for i in qc.run_qc(rec)["issues"] if i["row_id"] == g["RowID"] and i["column"] == "Calves"]
    assert issues == []
    # reports: resights are left out
    a = rec.new_row("sightings", {"Species": "North Atlantic right whale", "Count": "2", "Calves": "1"})["row"]
    rec.add_resight(a["RowID"])
    rec.add_resight(a["RowID"])
    saved, _ = reports.load(rec.cfg)
    rw = reports.run(rec, {f["name"]: f for f in saved}["Right whales"])
    assert rw["count"] == 1 and rw["total"] == 2 and rw["row_ids"] == [a["RowID"]] and rw["totals"][2] == "2"
    assert {c["code"]: c["n"] for c in reports.counts(rec, "sightings")}["RIWH"] == 1
    keys = {r[1]: r[0] for r in DEFAULT_SHORTCUTS[1]}
    assert keys["undo"] == "Mod+Z" and keys["redo"] == "Mod+Shift+Z"


def test_effort_list_status_definition_color(tmp_path):
    from datetime import datetime, timedelta, timezone
    """0.39: Effort values come from the effort list; status decides on effort; Start/End/ERROR required."""
    from spyhop import schema, qc
    from spyhop.config import LOCKED_LISTS
    rec = Recorder(tmp_path)
    _sim_fix(rec)
    cfg = rec.cfg
    assert [r["name"] for r in cfg.lists["effort"]] == ["Start", "ON", "TRANSECT", "DIRECTED", "PHOTO-ID", "FOLLOW", "OFF", "Other", "End", "ERROR"]
    assert schema.ON_EFFORT == ("ON", "TRANSECT", "DIRECTED", "PHOTO-ID", "FOLLOW") and "effort" in LOCKED_LISTS
    with pytest.raises(ValueError, match="must include End, ERROR"):
        cfg.save_list("effort", [{"name": "Start", "status": "off"}, {"name": "ON", "status": "on"}])
    with pytest.raises(ValueError, match="Status must be on or off"):
        cfg.save_list("effort", [*cfg.lists["effort"], {"name": "X", "status": "maybe"}])
    rows = [dict(r) for r in cfg.lists["effort"] if r["name"] != "FOLLOW"]
    rows.insert(1, {"name": "AERIAL", "status": "on", "definition": "Aerial leg.", "color": "#123456"})
    rows[0]["status"] = "on"                                      # Start is always off effort
    cfg.save_list("effort", rows)
    assert cfg.lists["effort"][0]["status"] == "off" and "AERIAL" in schema.ON_EFFORT and "FOLLOW" not in schema.EFFORT_NAMES
    rec.start_survey("E", meta={"platform_type": "Shipboard"})
    rec.new_row("effort", {"Effort": "aerial"})                  # matched case-insensitively
    assert rec.tables["effort"].rows[-1]["Effort"] == "AERIAL"
    with pytest.raises(ValueErrorMsg, match="choose one of"):
        rec.new_row("effort", {"Effort": "LINE"})
    rec.toggle_effort()
    assert rec.tables["effort"].rows[-1]["Effort"] == "OFF"
    rec.toggle_effort()
    assert rec.tables["effort"].rows[-1]["Effort"] == "AERIAL"    # back as it was last on
    assert schema.is_on(rec._track_state(datetime.now(timezone.utc) + timedelta(seconds=5)))
    rep = qc.run_qc(rec)
    assert not any(i["check"] == "Values from the lists" and i["column"] == "Effort" for i in rep["issues"])
    cfg.lists["effort"] = []
    schema.set_effort_list(None)                                  # back to the defaults for the other tests
    assert schema.ON_EFFORT == schema.DEFAULT_ON_EFFORT


def test_template_parts_colors_and_other(tmp_path):
    """0.40: a template's data part waits during a survey, its preferences don't; colors may change during a
    survey; every list has Other, flagged by the Error check."""
    import asyncio
    from spyhop.server import App
    from spyhop import templates, qc
    from spyhop.config import DEFAULT_LISTS
    app = App(tmp_path)
    cfg, rec = app.rec.cfg, app.rec
    from spyhop.config import OTHER_LISTS
    assert all(any(r[0] == "Other" for r in rows) == (n in OTHER_LISTS) for n, (_, rows) in DEFAULT_LISTS.items())
    cfg.save_list("cues", [{"name": "Sunny"}])                            # Other comes back at the end
    assert [x["name"] for x in cfg.lists["cues"]] == ["Sunny", "Other"]
    cfg.save_list("weather", [{"name": "Sunny"}])                         # 0.75: not in the closed coded lists
    assert [x["name"] for x in cfg.lists["weather"]] == ["Sunny"]
    _run(app.templates_save(_Req({"by": "HJ", "notes": "first", "name": "Team"})))
    cfg.save_list("weather", [{"name": "Sunny"}, {"name": "Fog"}, {"name": "other"}])
    cfg.save_shortcuts([{"combo": "Alt+9", "action": "undo", "prefill": ""}])
    _run(app.settings(_Req({"updates": {"resight_combine": {"species": "first"}}})))          # 0.95: a protocol setting
    _sim_fix(rec)
    rec.start_survey("P", meta={"platform_type": "Shipboard"})
    t = templates.read_template_file(cfg, "Team.spyhop-template.zip")
    plan = {r["file"]: r for r in templates.compare(cfg, t)}
    assert plan["weather.csv"]["part"] == "data" and plan["shortcuts.csv"]["part"] == "prefs"
    assert plan[templates.SETTINGS_LABEL]["status"] == "changed" and plan[templates.SETTINGS_LABEL]["part"] == "prefs"
    assert templates.data_differs(cfg, t) == ["weather.csv"]
    # colors only: allowed during a survey; anything else isn't
    rows = [dict(r) for r in cfg.lists["species"]]
    rows[0]["color"] = "#010203"
    _run(app.save_list(_Req({"list": "species", "rows": rows})))
    assert cfg.lists["species"][0]["color"] == "#010203"
    rows[1]["shown"], rows[1]["group"] = "no", "Whales"                  # 0.75: Shown and groups too
    _run(app.save_list(_Req({"list": "species", "rows": rows})))
    assert cfg.lists["species"][1]["shown"] == "no"
    rows[0]["code"] = "ZZZZ"
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.save_list(_Req({"list": "species", "rows": rows})))
    assert rec.template_status()["differs"] == []                         # colors don't count
    # templates can't be used during a survey (0.57)
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        asyncio.run(app.templates_use(_Req({"token": _run(app.templates_check(_Req({"template": "Team.spyhop-template.zip"})))["token"]})))
    # Other is a placeholder (0.84: no longer listed by a check of its own)
    rec.new_row("effort", {"Effort": "ON", "Port": "Other", "Starboard": "Other"})
    rec.new_row("sightings", {"Species": "Other", "Count": "1", "Cue": "Other", "Bearing": "10", "BrgRef": "T", "Distance": "3", "DistUnit": "reticles-Other"})
    assert not any("placeholder" in i["message"] for i in qc.run_qc(rec)["issues"])
    assert not any(i["check"] == "Observers in one position at a time" and "Other" in i["message"] for i in qc.run_qc(rec)["issues"])


def test_reports_are_preferences_and_work_during_a_survey(tmp_path):
    """0.67: saved reports are template preferences and can be run, saved and deleted during a survey (0.40–0.66: locked)."""
    import asyncio
    from spyhop.server import App
    from spyhop import templates, reports
    app = App(tmp_path)
    cfg, rec = app.rec.cfg, app.rec
    _run(app.templates_save(_Req({"by": "HJ", "notes": "first", "name": "Team"})))
    spec = {"name": "Mine", "table": "sightings", "columns": ["Species"]}
    reports.save(cfg, spec)
    _sim_fix(rec)
    rec.start_survey("R", meta={"platform_type": "Shipboard"})
    assert _run(app.report_run(_Req({"spec": spec})))["result"] is not None
    _run(app.report_save(_Req({"spec": {**spec, "name": "Other"}})))
    _run(app.report_delete(_Req({"file": "other.json"})))
    t = templates.read_template_file(cfg, "Team.spyhop-template.zip")
    plan = templates.compare(cfg, t)
    assert all(r["part"] == "prefs" for r in plan if r["file"].startswith("Saved report: "))
    assert "Saved report: Mine" not in templates.data_differs(cfg, t, plan)
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):                     # 0.57: not during a survey
        asyncio.run(app.templates_use(_Req({"token": _run(app.templates_check(_Req({"template": "Team.spyhop-template.zip"})))["token"]})))
    assert "mine.json" in cfg.reports
    snap = cfg.locked_snapshot()
    cfg.save_reports({})                                                            # a hand edit stays
    assert "saved reports" not in cfg.restore_locked(snap) and cfg.reports == {}


def test_named_inputs_primary_secondary_and_nmea_csv(rec, tmp_path):
    """0.41: named inputs; the primary gives the position, secondaries keep their own; failover;
    <survey>_nmea.csv has every input's readings with lat/lon."""
    import time as _t
    from spyhop.nmea import with_checksum as w
    from spyhop.config import clean_inputs, merge_inputs
    d = rec.decoder
    d.primary, d.failover = "Tablet GPS", False
    d.priority = {"Tablet GPS": 0, "External GPS": 1}
    d.feed(w("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,90.0,111126,,"), "Tablet GPS")
    d.feed(w("GPRMC,120000,A,4200.000,N,07000.000,W,5.0,180.0,111126,,"), "External GPS")
    d.feed(w("SDDPT,12.5,0.5,"), "External GPS")
    assert abs(d.state.lat - 41.9) < 1e-6 and d.state.source == "Tablet GPS" and d.state.sog == 10.0
    assert d.others["External GPS"].lat == 42.0
    assert d.inst["sog"]["source"] == "Tablet GPS" and d.inst["depth"]["source"] == "External GPS"   # filled in
    assert [o["name"] for o in d.secondaries({"External GPS"})] == ["External GPS"]
    rec.sample_instruments()
    text = rec._inst_path().read_text(encoding="utf-8")
    assert rec._inst_path().name.endswith("_nmea.csv") and text.startswith("DateTime,Source,Role,Key,Label,Unit,Value")
    assert ",Tablet GPS,primary,lat,Latitude,°,41.9" in text and ",External GPS,secondary,lat,Latitude,°,42.0" in text
    assert ",External GPS,secondary,depth," in text and "lat" not in rec.inst_hist
    # failover: the primary quiet for over 5 s → the first secondary with a fix stands in
    d.heard["Tablet GPS"] = _t.time() - 10
    d.feed(w("GPRMC,120001,A,4200.000,N,07000.000,W,5.0,180.0,111126,,"), "External GPS")
    assert d.state.source == "Tablet GPS"                                  # failover off
    d.failover = True
    d.feed(w("GPRMC,120002,A,4200.000,N,07000.000,W,5.0,180.0,111126,,"), "External GPS")
    assert d.state.source == "External GPS" and d.state.lat == 42.0
    d.primary = None                                                       # don't leak into other tests
    # names, one primary; a template's inputs keep this computer's choices by name
    c = clean_inputs([{"type": "udp", "port": 1}, {"type": "udp", "port": 1, "name": "UDP port 1"}, {"type": "serial", "port": "COM3", "enabled": False, "role": "primary"}])
    assert [x["name"] for x in c] == ["UDP port 1", "UDP port 1 (2)", "Serial COM3 @ 4800"]
    assert [x["role"] for x in c] == ["primary", "secondary", "secondary"]
    mine = [{"name": "Tablet GPS", "type": "serial", "port": "COM3", "enabled": False},
            {"name": "External GPS", "type": "serial", "port": "COM5", "enabled": True, "role": "primary", "show_on_map": False},
            {"type": "sim"}]
    tpl = [{"name": "Tablet GPS", "type": "serial", "port": "COM3"}, {"name": "External GPS", "type": "serial", "port": "COM9"},
           {"name": "Ship", "type": "udp", "port": 10110}]
    m = merge_inputs(mine, tpl)
    assert [(x["name"], x.get("port"), x["enabled"], x["role"] == "primary") for x in m] == [
        ("Tablet GPS", "COM3", False, False), ("External GPS", "COM9", True, True), ("Ship", 10110, False, False), ("Simulator", None, True, False)]



def test_external_inputs_and_failover_notice(rec, tmp_path):
    """0.42: roles primary / secondary / external; externals never give the platform's position, readings
    or failover; failover_state while a secondary stands in."""
    import time as _t
    from spyhop.nmea import with_checksum as w
    from spyhop.config import clean_inputs, input_definition, merge_inputs
    d = rec.decoder
    d.primary, d.failover, d.externals = "Ship GPS", True, {"Drone"}
    d.priority = {"Ship GPS": 0, "Backup GPS": 1, "Drone": 2}
    d.feed(w("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,90.0,111126,,"), "Ship GPS")
    d.heard["Ship GPS"] = _t.time() - 30                          # the primary has gone quiet
    d.feed(w("GPRMC,120000,A,4300.000,N,06900.000,W,30.0,10.0,111126,,"), "Drone")
    d.feed(w("SDDPT,99.0,0.5,"), "Drone")
    assert abs(d.state.lat - 41.9) < 1e-6 and d.failover_state() is None     # a drone never stands in
    assert "depth" not in d.inst and d.inst_src["Drone"]["depth"]["value"] == 99.5
    assert [o["other"] for o in d.secondaries({"Drone"})] == [True]
    d.feed(w("GPRMC,120001,A,4200.000,N,07000.000,W,5.0,180.0,111126,,"), "Backup GPS")
    f = d.failover_state()
    assert d.state.lat == 42.0 and f["from"] == "Backup GPS" and f["primary"] == "Ship GPS" and f["quiet_s"] >= 29
    rec.sample_instruments()
    assert ",Drone,other,depth," in rec._inst_path().read_text(encoding="utf-8")
    d.primary, d.externals = None, set()
    # roles: one primary among platform inputs; externals stay external, also through a template
    c = clean_inputs([{"type": "udp", "port": 1, "role": "other"}, {"type": "udp", "port": 2, "role": "primary"},
                      {"type": "udp", "port": 3, "role": "primary"}])
    assert [x["role"] for x in c] == ["other", "primary", "secondary"] and c[0]["show_on_map"] is True
    assert input_definition(c[0])["role"] == "other" and "role" not in input_definition(c[1])
    m = merge_inputs([{"name": "Ship", "type": "udp", "port": 2, "role": "primary"}],
                     [{"name": "Ship", "type": "udp", "port": 2}, {"name": "Drone", "type": "udp", "port": 9, "role": "other"}])
    assert [(x["name"], x["enabled"], x["role"]) for x in m] == [("Ship", True, "primary"), ("Drone", False, "other")]


def test_external_tracks_recorded_and_styled(rec):
    """0.43: each external's fixes go to <survey>_<name>_gps.gpx (0.54; .csv 0.44–0.53) while a survey is active (if recording is
    on), and into a trail for the map, read back when the survey is opened again; styles are cleaned."""
    from spyhop.nmea import with_checksum as w
    from spyhop.config import clean_inputs, input_definition
    d = rec.decoder
    d.primary, d.externals = "Ship", {"Drone 1", "Buoy"}
    inputs = clean_inputs([{"name": "Ship", "type": "udp", "port": 1, "role": "primary"},
                           {"name": "Drone 1", "type": "udp", "port": 2, "role": "other", "color": "nope", "line": "zigzag", "trail": "30"},
                           {"name": "Buoy", "type": "udp", "port": 3, "role": "other", "record": False, "label": False}])
    drone, buoy = inputs[1], inputs[2]
    assert (drone["color"], drone["line"], drone["width"], drone["trail"], drone["label"], drone["record"]) == ("#e07000", "solid", 2.0, 30, True, True)
    assert clean_inputs([{"type": "udp", "port": 9, "role": "nonsense"}])[0]["role"] == "primary"   # unknown role: a platform input
    assert buoy["color"] == "#0097a7" and buoy["record"] is False and buoy["label"] is False
    assert input_definition(drone)["color"] == "#e07000" and "color" not in inputs[0]        # styles travel in templates
    for i, (lat, lon) in enumerate([(4200.0, 7000.0), (4200.5, 7000.5)]):
        d.feed(w(f"GPRMC,12000{i},A,{lat:.3f},N,0{lon:.3f},W,8.0,45.0,111126,,"), "Drone 1")
        d.feed(w(f"GPRMC,12000{i},A,4100.000,N,06900.000,W,1.0,0.0,111126,,"), "Buoy")
        d.others["Drone 1"].updated += i             # a new fix each second
        d.others["Buoy"].updated += i                # (Windows' clock can give both feeds the same time)
        rec.tick_externals(d, inputs)
        rec.tick_externals(d, inputs)                # no new fix: nothing added
    p = rec._ext_path("Drone 1")
    assert p.name == "Test_Drone_1_gps.gpx"                    # 0.54: a GPX track (a CSV before)
    import xml.etree.ElementTree as ET
    root = ET.fromstring(p.read_bytes())                        # a complete GPX after every fix
    ns = {"g": "http://www.topografix.com/GPX/1/1", "s": rec.EXT_GPX_NS}
    pts = root.findall(".//g:trkpt", ns)
    assert len(pts) == 2 and pts[0].get("lat") == "42.000000" and pts[0].get("lon") == "-70.000000"
    assert pts[0].find("g:time", ns).text.endswith("Z") and pts[0].find(".//s:sog", ns).text == "8.0"
    assert root.find(".//g:trk/g:name", ns).text == "Drone 1"
    # a file cut off mid-write (a crash) is carried on from its last whole point
    raw = p.read_bytes()
    p.write_bytes(raw[:-12])
    rec._ext_append(p, "Drone 1", '<trkpt lat="42.1" lon="-70.1"><time>2026-11-11T12:00:05Z</time></trkpt>\n')
    assert len(ET.fromstring(p.read_bytes()).findall(".//g:trkpt", ns)) == 3
    p.write_bytes(raw)
    assert rec._ext_path("Buoy").exists() is False                                 # not recorded
    tr = rec.external_tracks(inputs)
    assert len(tr["Drone 1"]) == 2 and len(tr["Buoy"]) == 2
    assert "Test_Drone_1_gps.gpx" in {n.split("/")[-1] for n in zipfile.ZipFile(rec.export(["csv"])).namelist()}
    prefix = rec.survey["prefix"]
    rec.close_survey()
    assert rec.external_tracks(inputs) == {}
    rec.open_survey(prefix)
    assert len(rec.external_tracks(inputs)["Drone 1"]) == 2                          # read back from the file
    d.primary, d.externals = None, set()


def test_only_one_spyhop_per_computer(tmp_path, monkeypatch):
    """0.46: a second Spyhop can't take the lock while one runs (any port); it's free again once that ends."""
    import subprocess, sys, textwrap, time
    from spyhop import instance
    monkeypatch.setenv("SPYHOP_LOCK_DIR", str(tmp_path))
    holder = subprocess.Popen([sys.executable, "-c", textwrap.dedent("""
        import sys, time
        from spyhop import instance
        print(instance.acquire(8765), flush=True)
        time.sleep(30)""")], stdout=subprocess.PIPE, text=True, env={**__import__("os").environ, "SPYHOP_LOCK_DIR": str(tmp_path)})
    try:
        assert holder.stdout.readline().strip() == "True"
        assert instance.running()["port"] == 8765 and instance.running()["pid"] == holder.pid
        assert instance.acquire(9999) is False                     # another port doesn't help
    finally:
        holder.kill(); holder.wait()
    assert instance.acquire(9999, wait_s=2) is True                 # released when the process ends (no stale lock)
    assert instance.running()["port"] == 9999


def test_clock_check_and_sync_command(monkeypatch):
    """0.48: GPS time − computer time from RMC sentences (median of samples); the sync commands ask for
    administrator rights and work out the time when they run."""
    import time as _t
    from types import SimpleNamespace
    from spyhop import clock
    from spyhop.nmea import NmeaDecoder, VesselState
    from spyhop.sources import Simulator, with_checksum
    w = clock.ClockWatch()
    assert w.status()["known"] is False
    monkeypatch.setenv("SPYHOP_TEST_CLOCK_OFFSET", "-37")              # a GPS 37 s behind the computer…
    d = NmeaDecoder(VesselState())
    sim = Simulator()
    # each round a new sentence; its receipt time nudged apart, as Windows' clock can give them all the same time
    for k in range(4):
        for line in sim.sentences():
            d.feed(line, "Sim")
        d.state.gps_time_rx += 0.001 * (k + 1)
        w.feed(d.state)
    st = w.status()
    assert st["known"] and abs(st["offset_s"] + 37) < 1.5 and st["ok"] is False and st["limit_s"] == 2
    monkeypatch.setenv("SPYHOP_TEST_CLOCK_OFFSET", "0.4")
    w.reset()
    for k in range(4):
        for line in sim.sentences():
            d.feed(line, "Sim")
        d.state.gps_time_rx += 0.001 * (k + 1)
        w.feed(d.state)
    assert w.status()["ok"] is True
    mac = clock.sync_command(-37, "darwin")
    assert mac[0] == "osascript" and "with administrator privileges" in mac[-1] and "+ (-37)" in mac[-1]
    win = clock.sync_command(12.4, "win32")
    assert "-Verb RunAs" in win[-1] and "FromSeconds(12)" in win[-1]
    lin = clock.sync_command(5, "linux")
    assert lin[-1].startswith('date -s "@$(( $(date +%s) + (5) ))"')
    # a stale GPS time doesn't count
    w2 = clock.ClockWatch()
    for k in range(4):
        w2.feed(SimpleNamespace(gps_time="2026-11-12T10:00:0%dZ".replace("Z", "+00:00") % k, gps_time_rx=_t.time() - 60 + k, source="x"))
    assert w2.status()["known"] is False


def test_stationary_station_position(tmp_path):
    """0.48: a Stationary survey's station position (entered in the survey details) stands in for the GPS."""
    import pytest as _pt
    r = Recorder(tmp_path)
    with _pt.raises(ValueError):
        r.start_survey("St", {"platform_type": "Stationary", "platform_lat": "41 54.05 N"})   # both or neither
    with _pt.raises(ValueError):
        r.start_survey("St", {"platform_type": "Stationary", "platform_lat": "ninety", "platform_lon": "070 19.80 W"})
    r.start_survey("St", {"platform_type": "Stationary", "platform_lat": "41 54.05 N", "platform_lon": "070 19.80 W"})
    v = r.vessel()
    assert v["station"] and abs(v["lat"] - 41.900833) < 1e-5 and abs(v["lon"] + 70.33) < 1e-5 and v["has_fix"]
    start = r.tables["effort"].rows[0]
    assert abs(float(start["PlatformLat"]) - 41.900833) < 1e-5 and abs(float(start["PlatformLon"]) + 70.33) < 1e-5
    assert r.read_meta()["platform_lat"] == "41.900833"
    r.set_meta({"platform_type": "Shipboard"})
    assert not r.vessel().get("station")


def test_shortcut_focus_hidden_columns_and_template_units(tmp_path):
    """0.51: a shortcut's Focus column; hidden columns in the column layout; a template's default
    distance unit is what new sightings get (before and during a survey)."""
    from spyhop.server import App, clean_column_layout
    from spyhop import schema
    a = App(tmp_path / "a")
    cfg = a.rec.cfg
    tabs = {k: {c["key"] for c in v["columns"]} for k, v in schema.TABS.items()}
    rows = [dict(s) for s in cfg.shortcuts]
    rows.append({"combo": "Mod+Shift+B", "action": "add:sightings", "prefill": "Species=Fin whale", "focus": "Count"})
    rows.append({"combo": "Mod+Alt+L", "action": "add-resight", "prefill": "", "focus": "Behaviors"})
    out = cfg.save_shortcuts(rows, tabs)
    assert {r["combo"]: r["focus"] for r in out}["Mod+Shift+B"] == "Count"
    assert next(r for r in cfg.shortcuts if r["combo"] == "Mod+Shift+B")["focus"] == "Count"
    for bad, msg in ((("add:effort", "Count"), "no column"), (("undo", "Count"), "only shortcuts that add")):
        with pytest.raises(ValueError, match=msg):
            cfg.save_shortcuts(rows + [{"combo": "Mod+Alt+Q", "action": bad[0], "focus": bad[1]}], tabs)
    lay = clean_column_layout({"sightings": {"hidden": ["Images", "Images", "Nope", "FieldID"]}, "effort": {"order": ["Notes"]}})
    assert lay["sightings"] == {"order": [], "widths": {}, "hidden": ["Images", "FieldID"]} and "hidden" not in lay["effort"]
    every = [c["key"] for c in schema.TABS["events"]["columns"] if not c.get("hidden")]
    assert len(clean_column_layout({"events": {"hidden": every}})["events"]["hidden"]) == len(every) - 1
    # 0.95: the distance unit is this computer's: a template doesn't carry it
    b = App(tmp_path / "b")
    b.rec.cfg.save_settings({"distance_unit": "km"})
    for during in (False,):
        cfg.save_settings({"distance_unit": "m"})
        r = _run(a.templates_save(_Req({"by": "H", "notes": "x", "name": f"u{int(during)}"})))
        b.rec.cfg.saved_dir.mkdir(parents=True, exist_ok=True)
        (b.rec.cfg.saved_dir / r["name"]).write_bytes((cfg.saved_dir / r["name"]).read_bytes())
        if during:
            b.rec.start_survey("S1", {"platform_type": "Shipboard", "platform_name": "x"})
        chk = _run(b.templates_check(_Req({"template": r["name"]})))
        _run(b.templates_use(_Req({"token": chk["token"]})))
        if not during:
            b.rec.start_survey("S0", {"platform_type": "Shipboard", "platform_name": "x"})
        assert b.rec.new_row("sightings", {"Distance": "5"})["row"]["DistUnit"] == ("km" if not during else "reticles-incl")   # 0.88: on a distance (5: the default unit)
        if not during:
            b.rec.end_survey(); b.rec.close_survey()


def test_rules_parse_evaluate_and_template(rec, tmp_path):
    from spyhop import rules as R, templates
    from spyhop.qc import run_qc
    cfg = rec.cfg
    # the default rule ships in templates/current/rules.csv, part of the template's preferences (0.56; data part before)
    assert cfg.rules_path.exists() and len(cfg.rules) == 1 and cfg.rules[0]["then"][0]["value"] == "[Calves]"
    assert "rules.csv" not in templates.DATA_TABLES and templates.part_of("rules.csv") == "prefs"
    assert "rules.csv" in zipfile.ZipFile(io.BytesIO(templates.make_zip(cfg))).namelist()
    # parsing: tests with spaces in them, "is one of" lists, [column] values, written without spaces
    c = R.parse_conditions("Count>=1 AND Weather is not one of Fog | Rain AND Glare is not blank")
    assert [(x["column"], x["test"], x["value"]) for x in c] == [("Count", ">=", "1"), ("Weather", "is not one of", "Fog | Rain"), ("Glare", "is not blank", "")]
    probs = []
    assert R.clean_rule({"table": "events", "if": "Nope is 1", "then": "ID is not blank"}, 1, probs) is None or probs
    assert any("no column" in p for p in probs)
    probs = []
    assert R.clean_rule({"table": "sightings", "if": "", "then": "Behaviors > 2"}, 2, probs) is None and probs
    probs = []
    assert R.clean_rule({"table": "sightings", "if": "", "then": "Count >= lots"}, 3, probs) is None and "number" in probs[0]
    kinds = {k["key"]: k["kind"] for k in R.columns("sightings")}
    assert R.holds({"column": "Behaviors", "test": "includes", "value": "mom/calf"}, {"Behaviors": "Feeding; Mom/calf"}, kinds)
    assert not R.holds({"column": "Calves", "test": ">", "value": "0"}, {"Calves": "NA"}, kinds)
    assert R.holds({"column": "Calves", "test": "is", "value": "NA"}, {"Calves": "na"}, kinds)
    assert not R.holds({"column": "IDrel", "test": "is", "value": "Definite"}, {"IDrel": ""}, kinds)
    # save: the team's rules (Sightings, Effort and Events), checked by the Error check
    cfg.save_rules([
        {"table": "events", "level": "error", "if": "EventType is CTD cast", "then": "ID is not blank", "message": "CTD casts need an ID."},
        {"table": "effort", "level": "warning", "if": [{"column": "Weather", "test": "is", "value": "Fog"}],
         "then": [{"column": "Glare", "test": "is not", "value": "Severe"}]},
        {"table": "sightings", "if": "Behaviors includes Mom/calf", "then": "Calves > 0", "resights": "skip"},
        {"table": "sightings", "on": "no", "if": "", "then": "Notes is not blank"},
    ])
    assert len(cfg.rules) == 4 and not cfg.rules[3]["on"] and cfg.rules[2]["resights"] == "skip"
    assert "Weather is Fog" in cfg.rules_path.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        cfg.save_rules([{"table": "effort", "if": "Weather is Fog", "then": ""}])
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "2", "Calves": "0", "Behaviors": "Mom/calf"})["row"]
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "2", "Calves": "0", "Behaviors": "Mom/calf", "ResightOf": s["SightNo"]})
    rec.new_row("effort", {"Effort": "ON", "Weather": "Fog", "Glare": "Severe"})
    rec.new_row("events", {"EventType": "CTD cast"})
    rec.new_row("events", {"EventType": "CTD cast", "ID": "C1"})
    r = run_qc(rec)
    ru = [x for x in r["issues"] if x["check"] == "Rules"]
    assert {(x["tab"], x["column"], x["level"]) for x in ru} >= {("other_events", "ID", "error"), ("effort", "Glare", "warning"), ("sightings", "Calves", "error")}
    assert sum(1 for x in ru if x["tab"] == "sightings") == 1          # the resight is skipped
    assert any(x["message"].startswith("CTD casts need an ID.") for x in ru)
    assert not any("Notes" == x["column"] for x in ru)                 # the rule that's off
    assert any(c[0] == "Rules" for c in r["checks"])


def test_rules_api_and_changeable_during_survey(tmp_path):
    import asyncio
    from spyhop.server import App
    a = App(tmp_path / "a")
    pub = a.rec.cfg.public()
    assert pub["rules"][0]["table"] == "sightings" and "includes" in pub["rules_info"]["tests"]
    assert [c["key"] for c in pub["rules_info"]["columns"]["events"]] == ["EventType", "ID", "Notes"]     # 0.68: the derived Events
    rule = {"table": "events", "if": "EventType is CTD cast", "then": "ID is not blank"}
    assert _run(a.save_rules(_Req({"rules": [rule]})))["ok"]
    with pytest.raises(ValueErrorMsg, match="Open a survey"):
        asyncio.run(a.test_rule(_Req({"rule": rule})))
    a.rec.start_survey("T")
    a.rec.new_row("events", {"EventType": "CTD cast"})
    a.rec.new_row("events", {"EventType": "Other"})
    t = _run(a.test_rule(_Req({"rule": rule})))
    assert t["count"] == 1 and t["applies"] == 1 and t["total"] == 2 and t["rows"][0]["column"] == "ID", t
    # 0.56: the rules only change the Error check, so they can change during a survey (and a hand edit is kept)
    assert _run(a.save_rules(_Req({"rules": [rule, {**rule, "then": "ID is not EV"}]})))["ok"] and len(a.rec.cfg.rules) == 2
    a.rec.cfg.rules_path.write_text("on,table,level,if,then,message,resights\n", encoding="utf-8")
    k = _run(a.reload_config(_Req()))
    assert "rules.csv" not in k.get("kept", []) and a.rec.cfg.rules == []


def test_viewer_port_allows_only_its_list(tmp_path):
    """0.53: on the viewer app every registered route not in sharing.ALLOWED is refused (so routes added later
    are covered), the allowed ones work, and a viewer's bootstrap and messages carry no private details."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import sharing
    from spyhop.server import App
    a = App(tmp_path / "a")
    a.rec.cfg.save_settings({"last_meta": {"chief_scientist_email": "chief@example.org"}, "template_url": "https://example.org/t"})
    a.rec.start_survey("V")
    a.rec.new_row("sightings", {"Species": "Fin whale", "Count": "2"})
    va = a.build(viewer=True)
    routes = set()
    for r in va.router.routes():
        res = r.resource
        if res is not None and r.method != "HEAD":
            routes.add((r.method, res.canonical))
    assert {k for k in routes if k in sharing.ALLOWED} and routes - sharing.ALLOWED - sharing.PIN_ROUTES

    def fill(path):
        return path.replace("{tab}", "sightings").replace("{name}", "x").replace("{i}", "0").replace("{z}", "1") \
            .replace("{x}", "0").replace("{y}", "0").replace("{set}", "a").replace("{fontstack}", "f").replace("{range}", "0-255") \
            .replace("{rest}", "x")

    async def go():
        async with TestClient(TestServer(va)) as c:
            for method, path in sorted(routes - sharing.ALLOWED - sharing.PIN_ROUTES - sharing.DEVICE_ROUTES):
                resp = await c.request(method, fill(path), json={})
                assert resp.status == 403, (method, path, resp.status)
            r = await c.get("/api/bootstrap")
            assert r.status == 200
            d = await r.json()
            s = json.dumps(d)
            # the survey details (shown in the Summary) are fine; the last-used details, addresses and folders aren't
            assert d["viewer"] and "last_meta" not in d["config"]["settings"] and "example.org/t" not in s and str(tmp_path) not in s
            assert "nmea_sources" not in d["config"]["settings"] and d["nmea"]["sources"] == []
            assert d["tables"]["sightings"]["rows"][0]["Species"] == "Fin whale"
            assert (await c.get("/static/js/app.js")).status == 200
            assert (await c.post("/api/qc", json={})).status == 200           # read-only work is allowed
            # the websocket: what a viewer sends is ignored; what it gets has no private settings
            ws = await c.ws_connect("/ws")
            assert len(a.sharing.viewers) == 1
            await ws.send_str(json.dumps({"type": "edit", "tab": "sightings"}))
            a._broadcast_soon({"type": "settings", "settings": a.rec.cfg.settings})
            a._broadcast_soon({"type": "vessel", "vessel": {}, "nmea": {"sources": [{"port": 4800}]}})
            m1 = json.loads((await ws.receive(timeout=3)).data)
            m2 = json.loads((await ws.receive(timeout=3)).data)
            assert "last_meta" not in m1["settings"] and "nmea" not in m2
            await ws.close()
            await asyncio.sleep(0.05)
            assert not a.sharing.viewers and len(a.rec.tables["sightings"].rows) == 1
            # the laptop's own app is unchanged: full access, full bootstrap with the sharing status
        async with TestClient(TestServer(a.build())) as c:
            d = await (await c.get("/api/bootstrap")).json()
            assert not d.get("viewer") and d["sharing"]["enabled"] is False and d["config"]["settings"]["last_meta"]
            assert (await c.post("/api/tab/sightings/add", json={})).status == 200
    asyncio.run(go())


def test_viewer_pin_and_no_internet(tmp_path):
    import asyncio
    import time as _t
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import sharing
    from spyhop.server import App
    a = App(tmp_path / "a")
    a.rec.cfg.save_settings({"viewer_pin": "2468"})
    va = a.build(viewer=True)
    seen = []

    async def fake_session_get(url):
        seen.append(url)
        raise AssertionError("a viewer made the laptop use the internet")

    async def go():
        async with TestClient(TestServer(va)) as c:
            r = await c.get("/", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"] == "/viewer/pin"
            assert (await c.get("/api/bootstrap")).status == 401
            assert (await c.post("/viewer/pin", data={"pin": "1111"})).status == 401
            t0 = _t.monotonic()
            assert (await c.post("/viewer/pin", data={"pin": "0000"})).status == 401
            assert _t.monotonic() - t0 >= 0.9                        # slower after a wrong PIN
            r = await c.post("/viewer/pin", data={"pin": "2468"}, allow_redirects=False)
            assert r.status == 302 and sharing.COOKIE in r.cookies
            assert (await c.get("/api/bootstrap")).status == 200
            a.sharing.pin_changed()                                     # a new PIN (or Disconnect all): type it again
            assert (await c.get("/api/bootstrap")).status == 401
            # tiles for viewers: the cache and MBTiles only
            a.rec.cfg.save_settings({"viewer_pin": ""})
            a.tiles._session = lambda: (_ for _ in ()).throw(AssertionError("internet"))
            r = await c.get("/tiles/s/0/3/2/2")
            assert r.status == 404
        # sharing on and off opens and closes the port (a free port picked here)
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        a.rec.cfg.save_settings({"sharing_enabled": True, "viewer_port": port})
        await a.sharing.sync()
        assert a.sharing.runner is not None and a.sharing.status()["listening_port"] == port
        r2, w2 = await asyncio.open_connection("127.0.0.1", port)
        w2.close()
        a.rec.cfg.save_settings({"sharing_enabled": False})
        await a.sharing.sync()
        assert a.sharing.runner is None
        try:
            await asyncio.open_connection("127.0.0.1", port)
            assert False, "still open"
        except OSError:
            pass
    asyncio.run(go())


DATA = Path(__file__).parent / "data"


def test_tracker_feeds_parse(tmp_path):
    """0.55: SPOT message.json (several devices, hidden messages, one message as a dict, errors) and inReach
    MapShare KML (points only, invalid fixes left out, km/h → kn), from recorded samples."""
    from datetime import datetime, timezone
    from spyhop import trackers as T
    fixes, n = T.parse_spot((DATA / "spot_message.json").read_text(encoding="utf-8"))
    assert n == 4 and len(fixes) == 3                                  # the hidden one is left out
    assert {f["device"] for f in fixes} == {"Buoy A", "Buoy B"}
    a = next(f for f in fixes if f["id"] == "1872001237")
    assert (a["lat"], a["lon"], a["time"], a["battery"]) == (41.85, -70.25, 1794583200.0, "GOOD")
    one, _ = T.parse_spot((DATA / "spot_single.json").read_text(encoding="utf-8"))
    assert len(one) == 1 and one[0]["device"] == "Buoy A"
    assert T.parse_spot((DATA / "spot_nomessages.json").read_text(encoding="utf-8")) == ([], 0)
    with pytest.raises(T.FeedError, match="no such feed"):
        T.parse_spot((DATA / "spot_notfound.json").read_text(encoding="utf-8"))
    with pytest.raises(T.FeedError, match="password"):
        T.parse_spot('{"response":{"errors":{"error":{"code":"E-0161","text":"Invalid password"}}}}')
    kml = T.parse_inreach((DATA / "inreach.kml").read_text(encoding="utf-8"))
    assert len(kml) == 2 and kml[0]["device"] == "Tender" and kml[0]["id"] == "901001"
    assert kml[0]["time"] == datetime(2026, 11, 13, 15, 0, tzinfo=timezone.utc).timestamp()
    assert abs(kml[0]["sog"] - 18.5 / 1.852) < 1e-6 and kml[0]["cog"] == 90.0 and kml[1]["lon"] == -70.27
    with pytest.raises(T.FeedError, match="MapShare"):
        T.parse_inreach("<html><body>Not found</body></html>")
    # addresses: the password and the catch-up dates; pasted feed links are trimmed to the ID / name
    src = {"type": "spot", "feed_id": " https://api.findmespot.com/spot-main-web/consumer/rest-api/2.0/public/feed/0abc/message.xml ", "interval": 30}
    T.clean_tracker(src)
    assert src["feed_id"] == "0abc" and src["interval"] == T.MIN_SPOT_INTERVAL and src["role"] == "other"
    u = T.spot_url({**src, "password": "p w"}, start=1794583200)
    assert u.startswith(T.SPOT_BASE + "/0abc/message.json?") and "feedPassword=p%20w" in u and "startDate=2026-11-13T" in u and "-0000" in u
    ir = {"type": "inreach", "mapshare": "https://share.garmin.com/MyTeam", "interval": 10}
    T.clean_tracker(ir)
    assert ir["mapshare"] == "MyTeam" and ir["interval"] == T.MIN_INREACH_INTERVAL
    assert T.inreach_url(ir, 1794583200).endswith("/MyTeam?d1=2026-11-13T15:20z")


def test_tracker_poller_records_device_fixes(rec):
    """0.55: the poller (with a fake network) hands each device's new fixes, with their own times, to the
    survey's GPX file; duplicates are skipped; a later poll catches up from the last fix; SPOT requests are
    2 s apart; errors land in the status; templates carry the feed but not its password."""
    import asyncio
    import time
    from spyhop import trackers as T
    from spyhop.config import clean_inputs, input_definition, merge_inputs
    asked = []
    pages = {"spot": [(DATA / "spot_message.json").read_text(encoding="utf-8"), (DATA / "spot_single.json").read_text(encoding="utf-8")],
             "inreach": [(DATA / "inreach.kml").read_text(encoding="utf-8")]}

    async def fake(url, password=""):
        asked.append((url, password, time.monotonic()))
        if "nope" in url:
            return 200, (DATA / "spot_notfound.json").read_text(encoding="utf-8")
        if "offline" in url:
            raise aiohttp.ClientConnectionError("no route")
        kind = "spot" if "findmespot" in url else "inreach"
        return 200, pages[kind].pop(0) if len(pages[kind]) > 1 else pages[kind][0]
    import aiohttp
    inputs = clean_inputs([{"name": "Tags", "type": "spot", "feed_id": "0abc", "password": "secret", "interval": 150},
                           {"name": "Tender feed", "type": "inreach", "mapshare": "MyTeam", "password": "pw"},
                           {"name": "Bad", "type": "spot", "feed_id": "0nope"},
                           {"name": "Off", "type": "spot", "feed_id": "offline"}])
    assert all(x["role"] == "other" for x in inputs)
    got = []
    poller = T.TrackerPoller(lambda src, name, fx: (got.append((name, len(fx))), rec.add_external_fixes(name, src, fx)), rec.ext_last_time)
    poller.fetch = fake

    async def go():
        await poller.start(inputs)
        for _ in range(60):
            if all(s.get("last_poll") for s in poller.status.values()):
                break
            await asyncio.sleep(0.1)
        await poller.stop()
    # the survey started before the fixes (their own times): pretend it began at 15:00 UTC
    rec.tables["effort"].rows[0]["DateTime"] = "2026-11-13T15:00:00+00:00"
    asyncio.run(go())
    st = poller.status
    assert st["Tags"]["state"] == "ok" and st["Tags"]["devices"] == ["Buoy A", "Buoy B"]
    assert st["Bad"]["state"] == "error" and "no such feed" in st["Bad"]["error"]
    assert "no internet" in st["Off"]["error"]
    spot_times = sorted(t for u, _, t in asked if "findmespot" in u)
    assert all(b - a >= 1.9 for a, b in zip(spot_times, spot_times[1:]))        # 2 s between SPOT requests
    assert any("feedPassword=secret" in u for u, _, _ in asked) and any(p == "pw" and "garmin" in u for u, p, _ in asked)
    assert ("Buoy A", 2) in got and ("Buoy B", 1) in got and ("Tender", 2) in got
    p = rec._ext_path("Buoy A")
    import xml.etree.ElementTree as ET
    ns = {"g": "http://www.topografix.com/GPX/1/1", "s": rec.EXT_GPX_NS}
    pts = ET.fromstring(p.read_bytes()).findall(".//g:trkpt", ns)
    assert [x.find("g:time", ns).text for x in pts] == ["2026-11-13T15:15:00Z", "2026-11-13T15:20:00Z"]   # the device's times
    assert pts[1].find(".//s:gpstime", ns).text == "2026-11-13T15:20:00Z"
    # the same fixes again are skipped; a newer one is added, asking SPOT only for messages since the last
    src = inputs[0]
    asked.clear()
    assert poller.take(src, T.parse_spot((DATA / "spot_message.json").read_text(encoding="utf-8"))[0]) == 0
    asyncio.run(poller.poll(src))
    assert "startDate=2026-11-13T15:20:01-0000" in asked[0][0]
    assert len(ET.fromstring(p.read_bytes()).findall(".//g:trkpt", ns)) == 3
    latest = {o["name"]: o for o in poller.latest()}
    assert latest["Buoy A"]["lat"] == 41.86 and latest["Tender"]["sog"] and latest["Buoy A"]["age"] > 0
    # a restart: the recorded trail says what's already there
    p2 = T.TrackerPoller(lambda *a: got.append(a), rec.ext_last_time)
    assert p2.take(src, T.parse_spot((DATA / "spot_message.json").read_text(encoding="utf-8"))[0]) == 0
    # templates: the feed, never its password; this computer keeps its own password when a template comes in
    d = input_definition(inputs[0])
    assert d["feed_id"] == "0abc" and "password" not in d and d["role"] == "other"
    merged = merge_inputs(inputs, [d])
    assert next(x for x in merged if x["name"] == "Tags")["password"] == "secret"


def test_ais_from_nmea_inputs(tmp_path):
    """0.56: !AIVDM sentences on the NMEA inputs: single and two-part messages decoded and merged per MMSI,
    VDO (this vessel) ignored, served by /api/ais/local in the online overlay's shape, and switched off by ais_nmea."""
    import time
    from spyhop.ais import AisTargets
    from spyhop.nmea import NmeaDecoder, checksum
    from spyhop.server import App

    def s(body):
        return "!" + body + "*" + checksum(body)
    lines = [s(x) for x in (
        "AIVDM,1,1,,B,177KQJ5000G?tO`K>RA1wUbN0TKH,0",                                                   # type 1
        "AIVDM,2,1,1,A,55?MbV02;H;s<HtKR20EHE:0@T4@Dn2222222216L961O5Gf0NSQEp6ClRp8,0",                 # type 5, part 1
        "AIVDM,2,2,1,A,88888888880,2",                                                                    # part 2
        "AIVDM,1,1,,B,B52K>;h00Fc>jpUlNV@ikwpUoP06,0",                                                   # type 18 (Class B)
        "AIVDO,1,1,,B,177KQJ5000G?tO`K>RA1wUbN0TKH,0")]                                                   # own vessel
    d = NmeaDecoder()
    assert not d.feed(lines[0], "ais")            # off: nothing decoded
    d.ais = AisTargets()
    for ln in lines:
        d.feed(ln, "ais")
    t = d.ais.targets
    assert t[477553000]["lat"] == pytest.approx(47.582833) and t[477553000]["lon"] == pytest.approx(-122.345833)
    assert t[477553000]["nav_status"] == 5 and t[477553000]["heading"] == 181 and t[477553000]["cls"] == "A"
    assert t[351759000]["name"] == "EVER DIADEM" and t[351759000]["type"] == 70 and t[351759000]["destination"] == "NEW YORK"
    assert t[338087471]["cls"] == "B" and t[338087471]["sog"] == 0.1
    assert d.state.lat is None                     # AIS never moves this vessel
    # the static report joins a later position for the same MMSI; a part that never completes is dropped
    d.ais.sentence(["2", "2", "7", "A", "88888888880", "2"], "ais")
    f = {x["properties"]["mmsi"]: x for x in d.ais.features()}
    assert set(f) == {477553000, 338087471} and f[477553000]["geometry"]["coordinates"] == [-122.345833, 47.582833]
    assert f[477553000]["properties"]["local"] and f[477553000]["properties"]["source"] == "ais"
    st = d.ais.status()
    assert st["targets"] == 2 and st["messages"] == 3 and st["inputs"] == ["ais"]
    # old targets are dropped
    d.ais.prune(now=time.time() + 3600)
    assert not d.ais.targets
    # the server: on by default; the setting switches it
    a = App(tmp_path / "a")
    assert a.rec.decoder.ais is not None
    a.rec.decoder.feed(lines[0], "UDP")
    r = _run(a.ais_local(_Req()))
    assert r["on"] and len(r["features"]) == 1 and r["status"]["targets"] == 1
    _run(a.settings(_Req({"updates": {"ais_nmea": False}})))
    assert a.rec.decoder.ais is None and not _run(a.ais_local(_Req()))["on"]
    with pytest.raises(ValueErrorMsg):
        _run(a.settings(_Req({"updates": {"ais_nmea": "yes"}})))


def test_navigation_vmg_eta_and_arrival(tmp_path):
    """0.57: navigating to a waypoint / along a route: VMG from the positions, time to go and ETAs (measured or
    at a fixed speed), arrival within the distance or passing abeam, going on to the next waypoint, the end."""
    from spyhop import geo, nav
    from spyhop.server import App
    a = App(tmp_path / "a")
    n = a.nav
    lat0, lon0 = 42.0, -70.0
    north = lambda nm: geo.destination(lat0, lon0, 0, nm * 1852)       # noqa: E731
    p1, p2, p3 = north(1), north(2), geo.destination(*north(2), 90, 1852)
    route = {"kind": "route", "name": "Leg test", "index": "ahead",
             "points": [{"name": "A", "lat": lat0, "lon": lon0}, {"name": "B", "lat": p1[0], "lon": p1[1]},
                        {"name": "C", "lat": p2[0], "lon": p2[1]}, {"name": "D", "lat": p3[0], "lon": p3[1]}]}
    for bad in ({"kind": "x"}, {"kind": "route", "points": [{"lat": 1, "lon": 1}]}, {"kind": "waypoint", "points": [{"lat": 99, "lon": 0}]}):
        with pytest.raises(ValueError):
            nav.clean_target(bad)
    # the vessel 0.3 nm along the first leg: the waypoint ahead is B
    v0 = north(0.3)
    assert nav.start_index(route["points"], *v0) == 1
    t = n.start(route, *v0)
    assert t["index"] == 1 and a.rec.cfg.settings["nav_active"]["name"] == "Leg test"
    assert a.rec.cfg.settings["nav_average_s"] == 10                    # 0.58 (60 in 0.57)
    a.rec.cfg.save_settings({"nav_average_s": 60})
    # steaming north at 10 kn, one fix a second
    t0 = 1_800_000_000.0
    out = None
    for s in range(31):
        la, lo = geo.destination(*v0, 0, 10 * 1852 / 3600 * s)
        out = n.tick({"lat": la, "lon": lo, "sog": 10.0, "cog": 0.0, "mag_var": -14.0}, now=t0 + s)
    assert out["target"] == "B" and out["vmg_kn"] == pytest.approx(10, abs=0.05) and out["sog_kn"] == pytest.approx(10, abs=0.05)
    left = 0.7 - 10 * 30 / 3600
    assert out["dist_m"] == pytest.approx(left * 1852, abs=2) and out["brg_t"] == pytest.approx(0, abs=0.1) and out["brg_m"] == pytest.approx(14, abs=0.1)
    assert out["ttg_s"] == pytest.approx(left / 10 * 3600, abs=3)
    assert out["remaining_m"] == pytest.approx((left + 2) * 1852, abs=5) and out["ttg_end_s"] == pytest.approx((left + 2) / 10 * 3600, abs=10)
    # a fixed speed times every leg at it
    a.rec.cfg.save_settings({"nav_eta_mode": "fixed", "nav_eta_speed_kn": 5})
    out = n.tick({"lat": la, "lon": lo, "sog": 10.0, "cog": 0.0}, now=t0 + 31)
    assert out["fixed_speed"] and out["ttg_end_s"] == pytest.approx((left - 10 / 3600 + 2) / 5 * 3600, abs=20)
    a.rec.cfg.save_settings({"nav_eta_mode": "measured"})
    # within the arrival distance of B: on to C
    near = geo.destination(p1[0], p1[1], 180, 100)
    out = n.tick({"lat": near[0], "lon": near[1], "sog": 10, "cog": 0}, now=t0 + 200)
    assert out["target"] == "C" and n.take_events() == [{"arrived": "B", "last": False, "kind": "route", "index": 1, "count": 4}]
    # 0.58: passing C abeam 0.5 nm off doesn't count (only the arrival distance does)
    wide = geo.destination(*geo.destination(p2[0], p2[1], 0, 50), 270, 0.5 * 1852)
    out = n.tick({"lat": wide[0], "lon": wide[1], "sog": 10, "cog": 0}, now=t0 + 400)
    assert out["target"] == "C" and not n.take_events()
    near = geo.destination(p2[0], p2[1], 90, 100)
    out = n.tick({"lat": near[0], "lon": near[1], "sog": 10, "cog": 0}, now=t0 + 450)
    assert out["target"] == "D" and n.take_events()[0]["arrived"] == "C"
    # without going on by itself, Next/Previous step through; the last waypoint ends navigation
    a.rec.cfg.save_settings({"nav_auto_advance": False})
    assert n.step(-1)["index"] == 2 and n.step(1)["index"] == 3
    end = geo.destination(p3[0], p3[1], 0, 50)
    out = n.tick({"lat": end[0], "lon": end[1], "sog": 10, "cog": 90}, now=t0 + 900)
    assert out["finished"] and n.target is None and n.take_events()[0] == {"arrived": "D", "last": True, "kind": "route", "index": 3, "count": 4}
    # one waypoint, through the API; no VMG while stopped → no ETA
    r = _run(a.nav_start(_Req({"kind": "waypoint", "name": "Buoy", "points": [{"name": "Buoy", "lat": p2[0], "lon": p2[1]}]})))
    assert r["target"]["kind"] == "waypoint"
    stopped = n.tick({"lat": lat0, "lon": lon0, "sog": 0.0, "cog": 0.0}, now=t0 + 2000)
    assert stopped["ttg_s"] is None and stopped["eta"] is None
    with pytest.raises(ValueErrorMsg):
        _run(a.settings(_Req({"updates": {"nav_arrival_nm": 50}})))
    _run(a.settings(_Req({"updates": {"nav_active": None}})))          # not through the settings
    assert n.target is not None
    _run(a.nav_stop(_Req({})))
    assert n.target is None and n.tick({"lat": lat0, "lon": lon0}) is None


def test_sighting_cue_column_and_list(tmp_path):
    """0.59: a Cue column in Sightings (optional), from the template's Cues list (data part: locked during a
    survey), with Other as the placeholder; in the merged CSV; values outside the list are flagged."""
    from spyhop import qc, templates
    from spyhop.server import App
    a = App(tmp_path / "a")
    cfg = a.rec.cfg
    assert [r["name"] for r in cfg.lists["cues"]] == ["Blow", "Body", "Sub", "Splash", "Breach", "Other"]
    assert (cfg.current_dir / "cues.csv").exists() and templates.part_of("cues.csv") == "data"
    keys = [c["key"] for c in schema.TABS["sightings"]["columns"]]
    assert keys.index("Cue") == keys.index("Behaviors") + 1 and not schema.column("sightings", "Cue")["required"]
    a.rec.start_survey("C", meta={"platform_type": "Shipboard"})
    r = a.rec.new_row("sightings", prefill={"Species": "Humpback whale", "Count": "2", "Cue": "Blow"})
    assert r["row"]["Cue"] == "Blow"
    a.rec.new_row("sightings", prefill={"Species": "Humpback whale", "Count": "1", "Cue": "Fluke"})
    a.rec.new_row("sightings", prefill={"Species": "Humpback whale", "Count": "1", "Cue": "Other"})
    issues = qc.run_qc(a.rec)["issues"]
    assert any(i["column"] == "Cue" and "Fluke" in i["message"] for i in issues)
    assert "Cue" in a.rec.merged_rows()[0]
    # locked during the survey like the other lists
    with pytest.raises(ValueErrorMsg):
        _run(a.save_list(_Req({"name": "cues", "rows": [{"name": "Blow"}]})))


def test_python_versions_and_pinned_requirements():
    """0.60: the tested Python range is the same everywhere, pre-releases don't count, and requirements.lock pins
    every requirement of requirements.txt to one version with checksums."""
    import sys
    from spyhop import PYTHON_TESTED, python_supported
    from spyhop.__main__ import python_warning
    root = Path(__file__).resolve().parent.parent
    lo, hi = PYTHON_TESTED
    for ver, ok in (((3, 9), False), (lo, True), ((3, 13), True), (hi, True), ((hi[0], hi[1] + 1), False)):
        info = type("VI", (tuple,), {"releaselevel": "final"})((*ver, 0))
        assert python_supported(info) is ok, ver
    beta = type("VI", (tuple,), {"releaselevel": "beta"})((3, 13, 0))
    assert not python_supported(beta)
    assert (python_warning() is None) == python_supported(sys.version_info)
    want = f"(3, {lo[1]}) <= v[:2] <= (3, {hi[1]}) and v.releaselevel =="
    for f in ("Start Spyhop (Mac).command", "start-spyhop.sh", "Start Spyhop (Windows).bat"):
        text = (root / f).read_text(encoding="utf-8")
        assert want in text and "requirements.lock" in text and "-r requirements.txt" not in text, f
    assert f'requires-python = ">=3.{lo[1]},<3.{hi[1] + 1}"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    wf = (root / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    for m in range(lo[1], hi[1] + 1):
        assert f'"3.{m}"' in wf, m
    assert "workflow_dispatch" in wf and "push:" not in wf and "schedule:" not in wf      # 0.62.1: only by hand
    # every direct requirement has an upper limit, and the lock pins it with checksums
    direct = [ln.split("#")[0].strip() for ln in (root / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    direct = [d for d in direct if d and not d.startswith("tzdata")]
    assert direct and all("<" in d for d in direct), direct
    lock = (root / "requirements.lock").read_text(encoding="utf-8")
    for d in direct:
        name = re.split(r"[<>=;\s]", d)[0]
        m = re.search(rf"^{re.escape(name)}==([\w.]+)", lock, re.M | re.I)
        assert m, name
    assert lock.count("--hash=sha256:") > 20


def test_short_time_zone_names_on_every_system():
    """0.61.1: Windows gives zones long names ("Eastern Standard Time"); Spyhop shows the short form everywhere."""
    from datetime import datetime, timedelta, timezone
    from spyhop.clock import zone_abbr
    z = lambda name, m: datetime(2026, 1, 1, tzinfo=timezone(timedelta(minutes=m), name))      # noqa: E731
    assert zone_abbr(z("Coordinated Universal Time", 0)) == "UTC"
    assert zone_abbr(z("Eastern Standard Time", -300)) == "EST" and zone_abbr(z("Eastern Daylight Time", -240)) == "EDT"
    assert zone_abbr(z("W. Europe Standard Time", 60)) == "UTC+01:00"
    assert zone_abbr(z("India Standard Time", 330)) == "UTC+05:30" and zone_abbr(z("Newfoundland Standard Time", -210)) == "NST"
    assert zone_abbr(z("EST", -300)) == "EST" and zone_abbr(z("CEST", 120)) == "CEST"


def test_guess_the_distance_unit(rec):
    """0.62: with Settings → General's guess on (0.84: on by default; below 5 nm, above 5 m), a Dist typed without a
    Unit gets one from the number (in between, here exactly 5, the default); a Unit picked on purpose (km, a reticle)
    is kept; the limits are checked."""
    s = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1", "Bearing": "10", "Distance": "800"})["row"]
    assert s["DistUnit"] == "m"
    rec.cfg.save_settings({"unit_guess": False})
    s = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1", "Bearing": "10", "Distance": "800"})["row"]
    assert s["DistUnit"] == "nm"                                         # off: the default
    rec.cfg.save_settings({"unit_guess": True, "distance_unit": "km"})
    s = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1", "Bearing": "10", "Distance": "800"})["row"]
    assert s["DistUnit"] == "m"
    rid = s["RowID"]
    assert rec.edit("sightings", rid, {"Distance": "1.5"})["row"]["DistUnit"] == "nm"
    assert rec.edit("sightings", rid, {"Distance": "5"})["row"]["DistUnit"] == "km"          # in between: the default
    assert rec.edit("sightings", rid, {"Distance": "3", "DistUnit": "mi"})["row"]["DistUnit"] == "mi"   # typed together
    assert rec.edit("sightings", rid, {"Distance": "300"})["row"]["DistUnit"] == "mi"       # picked on purpose: kept
    rec.edit("sightings", rid, {"DistUnit": "reticles-binos"})
    assert rec.edit("sightings", rid, {"Distance": "2"})["row"]["DistUnit"] == "reticles-binos"
    rec.cfg.save_settings({"unit_guess_below": 1, "unit_guess_small": "km", "unit_guess_above": 2, "unit_guess_large": "yd"})
    assert rec.guessed_unit("0.5") == "km" and rec.guessed_unit("3") == "yd" and rec.guessed_unit("1.5") == "km"
    for bad in ({"unit_guess_small": "furlong"}, {"unit_guess_below": 20}, {"unit_guess_above": "x"}, {"unit_guess": "yes"}):
        with pytest.raises(ValueError):
            rec.cfg.save_settings(bad)
    rec.cfg.save_settings({"unit_guess": False, "distance_unit": "nm"})


def test_reminders_settings_and_weather_interval(tmp_path):
    """0.63: Tools → Reminders (was effort_reminder_min). 0.67: Weather can be renamed or deleted; bar (status bar) off by default."""
    from spyhop.config import Config, clean_reminders, weather_minutes, DEFAULT_SETTINGS
    assert DEFAULT_SETTINGS["reminders"][0] == {"id": "weather", "name": "Weather", "every": 30, "sync": False, "when": "survey", "on": True, "bar": False}
    assert "effort_reminder_min" not in DEFAULT_SETTINGS
    r = clean_reminders([{"name": "Visual scan", "every": "15", "sync": 1, "when": "effort"}, {"id": "weather", "name": "x", "every": 45},
                         {"name": "Visual scan", "every": 5, "when": "nonsense", "on": False, "bar": 1}])
    assert [(x["id"], x["name"], x["every"], x["sync"], x["when"], x["on"], x["bar"]) for x in r] == [
        ("visual-scan", "Visual scan", 15, True, "effort", True, False), ("weather", "x", 45, False, "survey", True, False),
        ("visual-scan-2", "Visual scan", 5, False, "survey", False, True)]
    assert weather_minutes({"reminders": r}) == 45 and weather_minutes({}) == 30
    for bad, msg in (([{"name": "", "every": 5}], "needs a name"), ([{"name": "A", "every": 0}], "1 to 1440"),
                     ([{"name": "A", "every": "x"}], "how many minutes"), ("x", "a list")):
        with pytest.raises(ValueError, match=msg):
            clean_reminders(bad)
    cfg = Config(tmp_path)
    cfg.save_settings({"reminders": [{"name": "Watch change", "every": 60, "sync": True}], "battery_warn_pct": "25",
                       "reminder_done": {"watch-change": "2026-11-28T10:00:00Z"}})
    assert [x["name"] for x in cfg.settings["reminders"]] == ["Watch change"] and cfg.settings["battery_warn_pct"] == 25   # no Weather: deleted
    assert clean_reminders([{"name": "Weather", "every": 20}])[0]["id"] == "weather"       # added again: the conditions check
    with pytest.raises(ValueError, match="1–95"):
        cfg.save_settings({"battery_warn_pct": 0})
    # 0.95: reminders are this computer's (0.63–0.94: the template's), with when each was done
    shared = json.loads(cfg.config_path.read_text(encoding="utf-8"))["settings"]
    local = json.loads(cfg.local_path.read_text(encoding="utf-8"))["settings"]
    assert "reminders" not in shared and "reminder_done" not in shared
    assert local["reminder_done"] == {"watch-change": "2026-11-28T10:00:00Z"} and local["reminders"][0]["name"] == "Watch change"
    # a broken list in the settings file comes back as the default
    doc = json.loads(cfg.local_path.read_text(encoding="utf-8"))
    doc["settings"]["reminders"] = "garbage"
    cfg.local_path.write_text(json.dumps(doc), encoding="utf-8")
    assert Config(tmp_path).settings["reminders"] == DEFAULT_SETTINGS["reminders"]


def test_battery_readings(tmp_path, monkeypatch):
    """0.63: the battery for the low-battery warning, without extra packages."""
    from spyhop import battery
    on_batt = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1234)\t84%; discharging; 4:12 remaining present: true\n"
    on_ac = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1234)\t100%; charged; 0:00 remaining present: true\n"
    assert battery.parse_pmset(on_batt) == {"percent": 84, "plugged": False}
    assert battery.parse_pmset(on_ac) == {"percent": 100, "plugged": True}
    assert battery.parse_pmset("Now drawing from 'AC Power'\n") is None            # a Mac without a battery
    root = tmp_path / "ps"
    def dev(name, **files):
        (root / name).mkdir(parents=True)
        for k, v in files.items():
            (root / name / k).write_text(v + "\n", encoding="utf-8")
    assert battery.read_sysfs(root) is None
    dev("AC", type="Mains", online="0")
    dev("BAT0", type="Battery", capacity="40", status="Discharging")
    dev("BAT1", type="Battery", capacity="60", status="Discharging")
    dev("hid-mouse", type="Battery", capacity="5", scope="Device")                  # a mouse's battery: ignored
    assert battery.read_sysfs(root) == {"percent": 50, "plugged": False}
    (root / "AC" / "online").write_text("1\n", encoding="utf-8")
    assert battery.read_sysfs(root) == {"percent": 50, "plugged": True}
    fake = tmp_path / "bat.json"
    fake.write_text('{"percent": 12, "plugged": false}', encoding="utf-8")
    monkeypatch.setenv("SPYHOP_FAKE_BATTERY", str(fake))
    assert battery.read() == {"percent": 12, "plugged": False}
    fake.write_text("null", encoding="utf-8")
    assert battery.read() is None
    monkeypatch.delenv("SPYHOP_FAKE_BATTERY")
    r = battery.read()                       # this machine: a reading or None, never an error
    assert r is None or (0 <= r["percent"] <= 100 and isinstance(r["plugged"], bool))


def _fake_mic_file(path, seconds=8, speech_s=2.0):
    """A test 'microphone': speech-like tone for speech_s, then near silence (looped by the fake mic)."""
    import numpy as np
    import soundfile as sf
    r = 16000
    t = np.arange(int(r * seconds)) / r
    sig = np.where(t < speech_s, 0.3 * np.sin(2 * np.pi * 220 * t) * (1 + np.sin(2 * np.pi * 3 * t)) / 2, 0.0)
    sig = sig + np.random.default_rng(1).normal(0, 0.002, len(t))
    sf.write(str(path), (sig * 32767).astype(np.int16), r)
    return path


def _voice_service(rec, monkeypatch, tmp_path, **settings):
    from types import SimpleNamespace
    pytest.importorskip("soundfile")
    monkeypatch.setenv("SPYHOP_FAKE_MIC", str(_fake_mic_file(tmp_path / "mic.wav")))
    from spyhop.voice_service import VoiceService
    sent = []
    rec.cfg.save_settings({"voice_quiet_s": 0, **settings})
    svc = VoiceService(SimpleNamespace(rec=rec, _broadcast_soon=sent.append))
    svc.sent = sent
    return svc


def test_altitude_settings_and_gps_altitude(tmp_path):
    """0.82: the altitude settings are in Settings → General: the unit is fixed during a survey (the Alt values are in
    it), the default observer altitude isn't. New sightings' Alt can come from the GPS altitude (GGA, at most 60 s old,
    in the altitude unit, marked i), else the default (marked n); typed values are kept."""
    import time as _time
    from spyhop import nmea, voice_parse as V
    from spyhop.config import LOCKED_SETTINGS
    assert "observer_altitude" not in LOCKED_SETTINGS and "altitude_unit" in LOCKED_SETTINGS
    rec = Recorder(tmp_path)
    with pytest.raises(ValueError):
        rec.cfg.save_settings({"altitude_source": "baro"})
    rec.cfg.save_settings({"observer_altitude": "1000", "altitude_unit": "ft"})
    feed = lambda s: rec.decoder.feed(nmea.with_checksum(s))       # noqa: E731
    feed("GPRMC,120000,A,4154.000,N,07020.000,W,110.0,045.0,041126,14.5,W")
    feed("GPGGA,120000,4154.000,N,07020.000,W,1,09,0.9,304.8,M,-33.0,M,,")
    assert rec.decoder.inst["gps_alt"]["value"] == 304.8
    rec.start_survey("Air", {"platform_type": "Aerial"})
    r = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    assert r["Altitude"] == "1000" and not V.flags(r.get("Voice"))["i"]            # the default (altitude_source: setting)
    rec.cfg.save_settings({"altitude_source": "gps"})
    r = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    assert r["Altitude"] == "1000" and V.flags(r["Voice"])["i"] == ["Altitude"]    # 304.8 m = 1000 ft, from the GPS
    r = rec.new_row("sightings", {"Species": "Fin whale", "Altitude": "800"})["row"]
    assert r["Altitude"] == "800" and not V.flags(r.get("Voice"))["i"]             # typed: kept
    rec.cfg.save_settings({"observer_altitude": "900"})                          # changed during the survey: fine
    rec.decoder.inst["gps_alt"]["t"] = _time.time() - 90                         # stale: the default, marked n
    r = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    assert r["Altitude"] == "900" and V.flags(r["Voice"])["n"] == ["Altitude"]


def test_audio_off_records_nothing(rec, monkeypatch, tmp_path):
    """0.80: with audio recording off (Settings → General → Audio, travels with the template), a press is refused,
    the microphone and the backup stay closed."""
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_on=True, voice_backup=True, audio=False)
    try:
        svc.sync()
        assert not svc.engine.running and not svc.backup_wanted()
        with pytest.raises(ValueErrorMsg, match="Audio recording is off"):
            svc.start("sightings", "JS")
        assert not rec.tables["recordings"].rows
        from spyhop.config import SHARED_SETTINGS
        assert "audio" not in SHARED_SETTINGS and "event_log" not in SHARED_SETTINGS     # 0.95: this computer's
    finally:
        svc.engine.close()


def test_voice_press_makes_a_draft_row_and_a_recording(rec, monkeypatch, tmp_path):
    """0.64: a press adds the row at once (time, position, number, Voice link) and records into the survey's audio folder."""
    import soundfile as sf
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_format="flac16", voice_on=True)
    try:
        svc.sync()
        assert svc.engine.running
        time.sleep(1.8)                             # the pre-roll fills (with the mic off, the first press has none)
        st = svc.start("sightings", "JS")
        cur = st["current"]
        row = rec.tables["sightings"].get(cur["row_id"])
        assert row["SightNo"] == "1" and row["Observer"] == "JS" and row["Voice"] == "rec=1" and row["PlatformLat"] and row["DateTime"] == cur["press"]
        rr = rec.tables["recordings"].rows[0]
        assert (rr["RecNo"], rr["For"], rr["Status"], rr["Row"], rr["LinkedTab"], rr["Obs"]) == ("1", "Sighting", "recording", "Sighting 1", "sightings", "JS")
        assert rr["File"].startswith("Test_rec001_") and rr["File"].endswith(".flac")
        time.sleep(1.2)
        # a new press ends this one (saved) and starts the next
        svc.start("events")
        assert rec.tables["recordings"].rows[0]["Status"] == "saved" and float(rec.tables["recordings"].rows[0]["Len"]) >= 1.0
        time.sleep(0.6)
        svc.switch("effort")                        # the draft moves to Effort, same press time
        assert not rec.tables["events"].rows and rec.tables["effort"].rows[-1]["Voice"] == "rec=2"
        assert rec.tables["recordings"].rows[1]["For"] == "Effort" and rec.tables["recordings"].rows[1]["Row"].startswith("Effort ")
        svc.stop()
        a = rec.cfg.survey_dir("Test") / "audio"
        f1 = a / rec.tables["recordings"].rows[0]["File"]
        assert f1.exists() and not f1.with_suffix(".wav").exists() and sf.info(str(f1)).duration >= 2.5   # 1.5 s pre-roll + ~1.2 s
        side = json.loads(f1.with_suffix(".json").read_text(encoding="utf-8"))
        assert side["recno"] == 1 and side["for"] == "Sighting" and side["observer"] == "JS" and side["preroll_s"] == 1.5
        # deleting the row keeps the recording (no-row); undo brings the link back
        rid = rec.tables["sightings"].rows[0]["RowID"]
        rec.delete("sightings", rid)
        assert rec.tables["recordings"].rows[0]["Status"] == "no-row"
        rec.undo("sightings")
        assert rec.tables["recordings"].rows[0]["Status"] == "saved"
        # a note only: no row; later made into an event at its own time
        svc.start("note")
        time.sleep(0.3)
        svc.stop()
        note = rec.tables["recordings"].rows[2]
        assert note["Status"] == "note" and not note["LinkedTab"]
        made = svc.make_row(note["RowID"], "events")
        assert made["row"]["DateTime"] == note["DateTime"] and made["row"]["Voice"] == "rec=3"
        assert rec.tables["recordings"].rows[2]["Status"] == "saved" and rec.tables["recordings"].rows[2]["Row"] == "event_1"
        # discard: the clip, its recording and (by default) its draft row go
        n_s = len(rec.tables["sightings"].rows)
        svc.start("sightings")
        time.sleep(0.3)
        svc.stop(discard=True)
        assert len(rec.tables["sightings"].rows) == n_s and len(rec.tables["recordings"].rows) == 3
        assert not list(a.glob("Test_rec004_*"))
        # the recordings table can't be added to, inserted into or deleted from like a data table
        with pytest.raises(ValueErrorMsg):
            svc.start("marks")
        # a recording's audio can be deleted (with its details)
        svc.delete_recording(note["RowID"])
        assert len(rec.tables["recordings"].rows) == 2
    finally:
        svc.shutdown()


def test_voice_autostop_and_survey_rules(rec, monkeypatch, tmp_path):
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_quiet_s=1)
    try:
        import asyncio
        loop = asyncio.new_event_loop()
        svc.loop = loop
        svc.start("sightings")
        # the fake mic is quiet after its first 2 s: the recording stops itself after 1 s of quiet
        loop.run_until_complete(asyncio.sleep(9))
        assert svc.current is None and rec.tables["recordings"].rows[0]["Status"] == "saved"
        assert any(m.get("stopped", {}).get("why") == "quiet" for m in svc.sent if m.get("type") == "voice")
        rec.end_survey()
        with pytest.raises(ValueErrorMsg, match="ended"):
            svc.start("sightings")
        rec.close_survey()
        with pytest.raises(ValueErrorMsg, match="Start a survey"):
            svc.start("sightings")
        loop.close()
    finally:
        svc.shutdown()


def test_voice_backup_chunks_and_play_around(rec, monkeypatch, tmp_path):
    """0.64: the whole-survey backup: chunks listed in continuous.csv, FLAC on close, and a time → chunk/offset."""
    import soundfile as sf
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_backup=True)
    try:
        svc.sync()
        assert svc.engine.running and svc.engine.cont_on
        svc.engine.cont["chunk_s"] = 1.0             # short chunks for the test
        time.sleep(3.5)
        svc.st["voice_backup"] = False
        svc.sync()
        time.sleep(0.8)                              # the last FLAC conversion
        cd = rec.cfg.survey_dir("Test") / "audio" / "continuous"
        rows = svc._cont_rows(cd)
        assert len(rows) >= 3 and all(r["End"] for r in rows) and all(r["File"].endswith(".flac") for r in rows)
        assert all((cd / r["File"]).exists() and not (cd / r["File"]).with_suffix(".wav").exists() for r in rows)
        assert 0.9 <= sf.info(str(cd / rows[0]["File"])).duration <= 1.2
        t = datetime.fromisoformat(rows[1]["Start"]) + timedelta(seconds=30.5)
        # 30 s before a time inside chunk 1 (whose start is under 30 s ago) → the first chunk, from its start
        got = svc.around(t.isoformat())
        assert got["url"].startswith("/api/voice/audio/continuous/") and got["offset"] >= 0
        with pytest.raises(ValueErrorMsg, match="doesn't cover"):
            svc.around((datetime.fromisoformat(rows[0]["Start"]) - timedelta(hours=2)).isoformat())
        # export: the audio under audio/ in the zip
        p = rec.export(["audio_backup"])
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
        assert any(n.endswith("/audio/continuous/continuous.csv") for n in names) and sum(n.endswith(".flac") for n in names) == len(rows)
    finally:
        svc.shutdown()


def test_voice_settings_and_libraries(tmp_path, monkeypatch):
    from spyhop import voice
    from spyhop.config import Config, voice_scripts, DEFAULT_VOICE_SCRIPTS
    cfg = Recorder(tmp_path).cfg                       # 0.68: with the template's tables (Events) in the schema
    assert voice_scripts(cfg.settings) == DEFAULT_VOICE_SCRIPTS
    cfg.save_settings({"voice_mode": "hold", "voice_preroll_s": 3, "voice_scripts": {"other_events": [{"label": "What", "columns": ["EventType", "Nope"]}]},
                       "voice_device": "USB mic (Core Audio)", "voice_on": True})
    sc = voice_scripts(cfg.settings)
    assert sc["other_events"] == [{"label": "What", "columns": ["EventType"], "example": ""}] and sc["sightings"] == DEFAULT_VOICE_SCRIPTS["sightings"]
    for bad in ({"voice_mode": "shout"}, {"voice_preroll_s": 2}, {"voice_max_s": 5}, {"voice_scripts": {"other_events": [{"label": ""}]}}):
        with pytest.raises(ValueError):
            cfg.save_settings(bad)
    shared = json.loads(cfg.config_path.read_text(encoding="utf-8"))["settings"]
    assert "voice_mode" not in shared and json.loads(cfg.local_path.read_text(encoding="utf-8"))["settings"]["voice_mode"] == "hold"   # 0.95
    # the resampler keeps the length (48 kHz → 16 kHz)
    import numpy as np
    rs = voice.Resampler(48000, 16000)
    assert abs(sum(len(rs(np.zeros(4800, np.int16))) for _ in range(10)) - 16000) <= 1
    monkeypatch.setenv("SPYHOP_FAKE_MIC", str(_fake_mic_file(tmp_path / "m.wav")))
    assert voice.libraries() == (True, "") and voice.list_devices()[0]["label"] == voice.FAKE_DEVICE


# ------------------------------------------------------------------ 0.65: custom linked tables
def test_custom_tables_presets_and_validation(tmp_path):
    from spyhop import tables as T
    from spyhop.config import Config, DEFAULT_LISTS
    cfg = Config(tmp_path)
    ets = [r["name"] for r in cfg.lists["event_types"]]
    assert {"Drone flight", "Acoustic drifter", "CTD cast"} <= set(ets)
    tabs, probs = T.clean({"tables": [T.preset(k) for k in T.PRESET_ORDER], "lists": list(T.PRESET_LISTS.values())},
                          lists=set(DEFAULT_LISTS), event_types=ets)       # 0.102: Matching's list
    assert not probs and [t["key"] for t in tabs] == T.PRESET_ORDER
    bad = {"tables": [
        {"key": "1bad", "label": "X", "columns": []},
        {"key": "marks", "label": "Ev", "columns": []},
        {"key": "a", "columns": [{"key": "PlatformLat", "type": "text"}, {"key": "x", "type": "choice", "list": "nope"},
                                 {"key": "x", "type": "text"}, {"key": "L", "type": "link", "target": "effort"},
                                 {"key": "W", "type": "link", "target": "sightings", "where": "Nope is X"},
                                 {"key": "D", "type": "derived", "derive": {"duration": ["x", "Zz"]}}]},
        {"key": "a", "event": {"type": "Kayak"}, "columns": []},
        {"key": "b2", "event": {"column": "T"}, "columns": [{"key": "T", "type": "text"}]}]}
    _, probs = T.clean(bad, lists=set(DEFAULT_LISTS), event_types=ets)
    joined = "\n".join(probs)
    for want in ("must start with a letter", "built-in", "standard column", "no Dropdowns list “nope”", "used twice",
                 "Sightings or at another table", "has no column Nope", "isn't a column", "used by another table", "Kayak",
                 "must be a choice column from the Event types list"):
        assert want in joined, (want, joined)
    with pytest.raises(ValueError, match="Kayak"):
        cfg.save_tables(bad["tables"][3:4])
    with pytest.raises(ValueError, match="no table “drones”"):             # 0.68: Blow's Flight links to Drones
        cfg.save_tables([T.preset("blow")])
    cfg.save_tables([T.preset("drones"), T.preset("blow")])
    assert [t["key"] for t in cfg.tables] == ["drones", "blow"] and cfg.tables_path.exists()
    assert [t["key"] for t in Config(tmp_path / "new").tables] == ["other_events"]    # 0.68: the default template


def _custom_rec(tmp_path, keys=("other_events", "drones", "blow", "follows")):
    from spyhop import tables as T
    r = Recorder(tmp_path)
    d = r.decoder
    d.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.cfg.save_tables([T.preset(k) for k in keys])
    r.start_survey("Test")
    return r


def test_custom_tables_rows_files_and_survey_copy(tmp_path):
    from spyhop import tables as T
    r = _custom_rec(tmp_path)
    assert schema.CUSTOM == ["other_events", "drones", "blow", "follows"]
    assert list(schema.TABS)[2:8] == ["other_events", "drones", "blow", "follows", "events", "recordings"]
    s1 = r.new_row("sightings", {"Species": "Humpback whale"})["row"]
    b = r.new_row("blow", {"SigNo": s1["SightNo"], "Plates": "3"})["row"]
    assert b["No"] == "1" and b["SigNo"] == "1" and b["DateTime"] and b["PlatformLat"]
    p = r.cfg.survey_dir("Test") / "Test_blow.csv"
    assert p.exists() and read_csv(p)[0]["Plates"] == "3"
    d = r.cfg.survey_dir("Test")                        # 0.67: the tables are in the survey's template copy only
    assert not (d / "Test_tables.json").exists()
    with zipfile.ZipFile(d / "Test_template.zip") as z:
        assert [t["key"] for t in T.load_text(z.read(next(n for n in z.namelist() if n.endswith("tables.json"))).decode())] == ["other_events", "drones", "blow", "follows"]
    # links: numbers only; a missing target is saved with a warning
    w = r.edit("blow", b["RowID"], {"SigNo": "7"})["warnings"]
    assert any("no sighting 7" in x for x in w)
    with pytest.raises(ValueErrorMsg, match="single number"):
        r.edit("blow", b["RowID"], {"SigNo": "1; 2"})
    r.undo("blow")
    # copy forward: Field ID from the row before; since_prev per SigNo + Field ID (0.115)
    f1 = r.new_row("follows", {"FieldID": "A", "SigNo": "1", "FEvent": "First blow"})["row"]
    f2 = r.new_row("follows", {"SigNo": "1", "FEvent": "Blow"})["row"]
    assert f2["FieldID"] == "A"
    r.edit("follows", f1["RowID"], {"DateTime": "11:00:00"})
    r.edit("follows", f2["RowID"], {"DateTime": "11:02:30"})
    assert r.tables["follows"].get(f2["RowID"])["SincePrev"] == "2:30"
    # the template changes later: the survey keeps its own tables (also when reopened)
    r.end_survey()
    r.cfg.save_tables([T.preset("casts")])
    r.sync_tables()
    assert schema.CUSTOM == ["other_events", "drones", "blow", "follows"]
    r.close_survey()
    r.sync_tables()
    assert schema.CUSTOM == ["casts"]
    r.open_survey("Test")
    assert schema.CUSTOM == ["other_events", "drones", "blow", "follows"] and len(r.tables["blow"].rows) == 1
    # an empty survey table refuses rows when no survey is open
    r.close_survey()
    with pytest.raises(ValueErrorMsg):
        r.new_row("casts")


def test_events_are_made_from_the_event_tables(tmp_path):
    """0.68: Events is read-only, made from every table whose rows are events (Events: its Event column;
    Drones: Drone flight), in time order; edits, deletes and new rows go to the rows' own tables; nothing is paired."""
    r = _custom_rec(tmp_path, ("other_events", "drones", "blow"))
    assert schema.event_tabs() == ["other_events", "drones"] and schema.event_table() == "other_events"
    f = r.new_row("drones", {"Aircraft": "Other"})["row"]
    o = r.new_row("events", {"EventType": "CTD cast", "ID": "C7"})["row"]        # "for Events" → Events
    assert r.tables["other_events"].get(o["RowID"])["ID"] == "C7"
    r.edit("drones", f["RowID"], {"DateTime": "11:00:00"})
    r.edit("other_events", o["RowID"], {"DateTime": "11:05:00"})
    f = r.tables["drones"].get(f["RowID"])
    ev = r.tables["events"].rows
    assert [(e["EventNo"], e["EventType"], e["Table"], e["ID"]) for e in ev] == [("drones_1", "Drone flight", "Drones", ""), ("event_1", "CTD cast", "Events", "C7")]
    assert ev[0]["RowID"] == f"drones:{f['RowID']}" and ev[0]["DateTime"] == f["DateTime"]
    # an edit to Events goes to the row (e.g. its marker moved); a fixed type can't change
    r.edit("events", ev[1]["RowID"], {"EventType": "Tag deployed", "PlatformLat": "42.1"})
    assert r.tables["other_events"].get(o["RowID"])["EventType"] == "Tag deployed"
    assert r.tables["events"].rows[1]["PlatformLat"] == "42.100000"
    with pytest.raises(ValueErrorMsg, match="can't change"):
        r.edit("events", ev[0]["RowID"], {"EventType": "Other"})
    assert r.undo("events") is False                 # undo is in the row's own table
    r.undo("other_events")
    assert r.tables["events"].rows[1]["EventType"] == "CTD cast"
    # Error check issues on Events point at the row's own table
    r.edit("other_events", o["RowID"], {"PlatformLat": "42.35", "PlatformLon": "-71.06"})       # Boston: on land
    from spyhop import qc
    land = [i for i in qc.run_qc(r)["issues"] if i["row_id"] == o["RowID"]]
    assert land and all(i["tab"] == "other_events" for i in land) and "event_1" in land[0]["label"]
    r.undo("other_events")
    # deleting an Events row deletes its own row (only that: nothing is paired any more)
    r.delete("events", ev[0]["RowID"])
    assert not r.tables["drones"].rows and len(r.tables["events"].rows) == 1
    # links point at any table: Blow's Flight at a Drones row
    f2 = r.new_row("drones")["row"]
    r.edit("drones", f2["RowID"], {"DateTime": "11:10:00"})            # after E1 (11:05), whatever the time now
    b = r.new_row("blow", {"Flight": f2["No"]})["row"]
    assert r.tables["blow"].get(b["RowID"])["Flight"] == f2["No"]
    assert any("no Drones row 9" in w for w in r.edit("blow", b["RowID"], {"Flight": "9"})["warnings"])
    r.undo("blow")
    r.edit("drones", f2["RowID"], {"No": "5"}, relink=True)            # renumbering follows the links
    assert r.tables["blow"].get(b["RowID"])["Flight"] == "5"
    # the separate CSVs have each table; the optional events CSV is the Events tab
    z = r.export(["csv", "events", "merged"])
    names = zipfile.ZipFile(z).namelist()
    assert any(n.endswith("Test_other_events.csv") for n in names) and any(n.endswith("/Test_events.csv") for n in names)
    rows = zcsv(z, "Test_events.csv".join(["/", ""]))
    assert [x["EventNo"] for x in rows] == ["event_1", "drones_5"] and "SrcTab" not in rows[0] and rows[0]["Table"] == "Events"
    m = [x for x in zcsv(z, "_merged.csv") if x["Record"] == "Event"]
    assert [(x["EventNo"], x["EventTable"]) for x in m] == [("event_1", "Events"), ("drones_5", "Drones")]
    assert not any(n.endswith("/Test_events.csv") for n in zipfile.ZipFile(r.export(["csv"])).namelist())
    # with no Events table, an event with no table of its own has nowhere to go
    r2 = _custom_rec(tmp_path / "b", ("drones",))
    with pytest.raises(ValueErrorMsg, match="Events"):
        r2.new_row("events", {"EventType": "Other"})


def test_custom_tables_renumbering_updates_links(tmp_path):
    r = _custom_rec(tmp_path, ("drones", "blow"))
    s1 = r.new_row("sightings", {"Species": "Humpback whale"})["row"]
    s2 = r.new_row("sightings", {"Species": "Humpback whale", "ResightOf": "1"})["row"]
    b = r.new_row("blow", {"SigNo": "1"})["row"]
    # 0.69.1: off by default, a link to a resight becomes a link to its first sighting (with a warning)
    off = r.new_row("drones", {"Animals": "2"})
    assert off["row"]["Animals"] == "1" and "resight of 1" in " ".join(off.get("warnings") or [])
    r.delete("drones", off["row"]["RowID"])
    r.cfg.settings["link_resights"] = True               # Settings → General → Resights: links to resights
    f = r.new_row("drones", {"Animals": "1; 2"})["row"]
    refs = r.link_refs("sightings", "1")
    assert {(x["tab"], x["column"]) for x in refs} == {("blow", "SigNo"), ("drones", "Animals"), ("sightings", "ResightOf")}
    r.edit("sightings", s1["RowID"], {"SightNo": "10"}, relink=True)
    assert r.tables["blow"].get(b["RowID"])["SigNo"] == "10" and r.tables["drones"].get(f["RowID"])["Animals"] == "10; 2"
    assert r.tables["sightings"].get(s2["RowID"])["ResightOf"] == "10"
    r.undo("sightings")          # the renumbering and every relinked cell, as one step
    assert r.tables["sightings"].get(s1["RowID"])["SightNo"] == "1" and r.tables["blow"].get(b["RowID"])["SigNo"] == "1"
    assert r.tables["drones"].get(f["RowID"])["Animals"] == "1; 2"
    # a link to a deleted sighting stays (it's flagged later)
    r.delete("sightings", s1["RowID"])
    assert r.tables["blow"].get(b["RowID"])["SigNo"] == "1"


def test_custom_tables_in_templates_and_locked(tmp_path):
    from spyhop import templates, tables as T
    from spyhop.server import App
    a = App(tmp_path / "a")
    assert _run(a.save_tables(_Req({"tables": [T.preset("casts")]})))["ok"]
    z = templates.make_zip(a.rec.cfg)
    t = templates.read_template(templates.unzip(z))
    assert "tables.json" in t["csv"] and templates.part_of("tables.json") == "data"
    b = App(tmp_path / "b")
    plan = {x["file"]: x for x in templates.compare(b.rec.cfg, t)}
    assert plan["tables.json"]["status"] == "changed" and "Casts" in plan["tables.json"]["detail"]   # 0.68: b has Events
    templates.apply_all(b.rec.cfg, t)
    assert [x["key"] for x in b.rec.cfg.tables] == ["casts"]
    # locked during a survey; a hand edit is put back on reload
    a.rec.start_survey("T")
    with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
        _run(a.save_tables(_Req({"tables": []})))
    a.rec.cfg.tables_path.write_text('{"tables": []}', encoding="utf-8")
    k = _run(a.reload_config(_Req()))
    assert "tables.json" in k["kept"] and [x["key"] for x in a.rec.cfg.tables] == ["casts"]
    # a template with a broken tables.json has problems
    bad = templates.read_template({"tables.json": b'{"tables": [{"key": "marks"}]}', "species.csv": b"name\nX\n"})
    assert any("built-in" in p for p in bad["problems"])


# ---------------------------------------------------------------- 0.66: speech to text
def _parse_ctx(tab):
    from spyhop import voice_parse as V
    from spyhop.config import DEFAULT_LISTS, DEFAULT_VOICE_SCRIPTS
    lists = {k: [dict(zip(h, r)) for r in rows] for k, (h, rows) in DEFAULT_LISTS.items()}
    for k, v in schema.FIXED_LISTS.items():
        lists.setdefault(k, [{"name": x} for x in v])
    if tab in schema.TABS:
        cols = schema.TABS[tab]["columns"]
    else:                                          # 0.68: Events, a template table
        from spyhop import tables as T
        cols = T.schema_tab(T.clean([T.preset(tab)])[0][0])[0]["columns"]
    return V.Ctx(cols, lists, DEFAULT_VOICE_SCRIPTS[tab], [e["name"] for e in lists["reticles"]])


@pytest.mark.parametrize("tab,text,want,unsure,left", [
    ("sightings", "Humpback, three, one calf, bearing two seven zero, two reticles, blow, travelling.",
     {"Species": "Humpback whale", "Count": "3", "Calves": "1", "Bearing": "270", "Distance": "2", "DistUnit": "reticles-binos",
      "Cue": "Blow", "Behaviors": "Travel"}, set(), ""),
    ("sightings", "Observer OBS1. Fin whale, about forty animals, two o'clock, half a mile, feeding.",
     {"Observer": "OBS1", "Species": "Fin whale", "Count": "40", "Bearing": "2", "BrgRef": "C", "Distance": "0.5", "DistUnit": "nm",
      "Behaviors": "Feed"}, {"Count"}, ""),
    ("sightings", "Sei whale at least five, no calves, bearing 045 relative, three radicals, fluke up dive",
     {"Species": "Sei whale", "Count": "5", "NumConf": "At least", "Calves": "0", "Bearing": "045", "BrgRef": "R", "Distance": "3",
      "DistUnit": "reticles-binos", "Behaviors": "Fluke-up dive"}, {"DistUnit"}, ""),
    ("sightings", "right whale two, with a calf, probable, bearing one fifty, one and a half miles, heading north",
     {"Species": "North Atlantic right whale", "Count": "2", "Calves": "1", "IDrel": "Probable", "Bearing": "150",
      "Distance": "1.5", "DistUnit": "nm", "AnHead": "0", "AnHeadRef": "T"}, set(), ""),
    ("sightings", "minke whale single at 2 o'clock 300 meters breach",
     {"Species": "Minke whale", "Count": "1", "Bearing": "2", "BrgRef": "C", "Distance": "300", "DistUnit": "m", "Cue": "Breach"}, set(), ""),
    ("sightings", "humpback whale 3 animals 270 degrees 2 big eyes reticles",
     {"Species": "Humpback whale", "Count": "3", "Bearing": "270", "Distance": "2", "DistUnit": "reticles-big-eyes"}, set(), ""),
    ("sightings", "unidentified dolphin, about twenty, bow riding",
     {"Species": "Unid. dolphin", "Count": "20", "Behaviors": "Bow riding"}, {"Count"}, ""),
    ("effort", "On effort. Beaufort three and a half, visibility two miles, cloud overcast, glare slight from ten to two o'clock, "
               "port OBS1, recorder OBS2, starboard OBS3",
     {"Effort": "ON", "SeaState": "3.5", "Visibility": "2 nm", "Cloud": "Overcast", "Glare": "Slight", "GlareStart": "10",
      "GlareEnd": "2", "GlareRef": "C", "Port": "OBS1", "Recorder": "OBS2", "Starboard": "OBS3"}, set(), ""),
    ("effort", "off effort, sea state two, haze, no glare", {"Effort": "OFF", "SeaState": "2", "Weather": "Haze", "Glare": "None"}, set(), ""),
    ("effort", "transect, visibility ten plus miles, rain, 4",
     {"Effort": "TRANSECT", "Visibility": "10+ nm", "Weather": "Rain", "SeaState": "4"}, set(), ""),
    ("effort", "sea state seven, weather drizzle, cloud broken", {"SeaState": "7+", "Weather": "Drizzle", "Cloud": "Broken"}, set(), ""),
    ("other_events", "CTD cast, station C seven", {"EventType": "CTD cast", "ID": "C7"}, set(), ""),
    ("other_events", "tag deployed ID four five six", {"EventType": "Tag deployed", "ID": "456"}, set(), ""),
])
def test_voice_parse_phrases(tab, text, want, unsure, left):
    """0.66: the offline grammar: numbers, clock bearings, units and reticles, lists (near matches, word endings), keywords."""
    from spyhop import voice_parse as V
    r = V.parse(text, tab, _parse_ctx(tab))
    got = {k: v["value"] for k, v in r["values"].items()}
    assert got == want
    assert {k for k, v in r["values"].items() if not v["sure"]} == unsure
    assert r["leftover"] == left


def test_voice_parse_numbers_and_flags():
    from spyhop import voice_parse as V
    for words, value in [("zero two zero", 20), ("two seventy", 270), ("one fifty five", 155), ("one oh five", 105),
                         ("two hundred and seventy", 270), ("twelve hundred", 1200), ("two and a half", 2.5),
                         ("one point five", 1.5), ("half", 0.5), ("twenty five", 25), ("1/2", 0.5), ("2.5", 2.5)]:
        assert V.number_at(V.tokens(words), 0)[0] == value, words
    assert V.number_at(V.tokens("zero two zero"), 0)[2] == "020"
    f = V.flags("rec=15; u=Species,Count; q=Calves; m=Observer")
    assert f == {"rec": "15", "u": ["Species", "Count"], "q": ["Calves"], "m": ["Observer"], "i": [], "n": []}
    assert V.flags_text(f) == "rec=15; u=Species,Count; q=Calves; m=Observer"
    assert V.clear_flags("rec=15; u=Species,Count; q=Calves", {"Count", "Calves"}) == "rec=15; u=Species"
    assert V.clear_flags("rec=15; u=Species") == "rec=15" and V.flagged("rec=3") == set()


def test_voice_fill_flags_edit_undo_validate(rec):
    """0.66: values from speech are flagged; an edit checks that cell (undo flags it again); Validate checks the row."""
    row = rec.new_row("sightings", None, _extra={"Voice": "rec=1"})["row"]
    res = rec.voice_fill("sightings", row["RowID"], {"Species": "Humpback whale", "Count": "3", "Calves": "x"},
                         {"q": ["Count"], "m": ["NumConf"]})
    r = rec.tables["sightings"].get(row["RowID"])
    assert r["Species"] == "Humpback whale" and r["Count"] == "3" and "Calves" in res["skipped"]
    assert V_flags(r) == {"rec": "1", "u": ["Species"], "q": ["Count"], "m": ["Calves", "NumConf"], "i": [], "n": []}
    rec.edit("sightings", row["RowID"], {"Count": "4"})
    assert V_flags(rec.tables["sightings"].get(row["RowID"]))["q"] == []
    rec.undo("sightings")
    assert V_flags(rec.tables["sightings"].get(row["RowID"]))["q"] == ["Count"]
    rec.validate("sightings", row["RowID"], ["Species"])
    assert V_flags(rec.tables["sightings"].get(row["RowID"]))["u"] == []
    rec.validate("sightings", row["RowID"])
    assert rec.tables["sightings"].get(row["RowID"])["Voice"] == "rec=1"
    with pytest.raises(ValueErrorMsg):
        rec.edit("sightings", row["RowID"], {"Voice": "rec=2"})          # still Spyhop's own column


def V_flags(row):
    from spyhop import voice_parse
    return voice_parse.flags(row.get("Voice"))


def test_speech_to_text_queue_fills_rows(rec, monkeypatch, tmp_path):
    """0.66: with speech to text on, a recording waits, is transcribed in the worker process (fake engine here),
    read into its row with flags, and the recording says filled → checked; silence is "no-speech"; typed values stay."""
    import asyncio
    from spyhop import voice_stt
    canned = tmp_path / "stt.json"
    canned.write_text(json.dumps({"rec001": "Humpback, about three, one calf, bearing two seven zero, two reticles, blow, near the buoy",
                                  "rec002": ""}), encoding="utf-8")
    monkeypatch.setattr(voice_stt, "FAKE", str(canned))
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_on=True, voice_stt=True, voice_model="tiny.en")
    svc.app.battery = None
    md = rec.cfg.root / "models" / "tiny.en"
    md.mkdir(parents=True)
    (md / "spyhop-model.json").write_text("{}", encoding="utf-8")

    async def wait_for(pred, t=60):
        for _ in range(int(t * 10)):
            if pred():
                return True
            await asyncio.sleep(0.1)
        return False

    async def go():
        loop = asyncio.get_running_loop()
        svc.app.spawn = lambda c: loop.create_task(c)
        svc.attach(loop)
        assert svc.stt_status()["ready"]
        svc.start("sightings", "OBS1")
        await asyncio.sleep(0.8)
        svc.stop()
        assert rec.tables["recordings"].rows[0]["Status"] in ("waiting", "transcribing")
        assert await wait_for(lambda: rec.tables["recordings"].rows[0]["Status"] == "filled")
        rr = rec.tables["recordings"].rows[0]
        assert rr["Transcript"].startswith("Humpback") and rr["Engine"] == "whisper tiny.en"
        row = rec.tables["sightings"].rows[0]
        assert (row["Species"], row["Count"], row["Calves"], row["Bearing"], row["Distance"], row["DistUnit"], row["Cue"], row["Observer"]) == \
            ("Humpback whale", "3", "1", "270", "2", "reticles-binos", "Blow", "OBS1")
        f = V_flags(row)
        assert f["q"] == ["Count"] and "Species" in f["u"] and f["m"] == ["NumConf"]
        d = svc.details(rr["RowID"])
        assert d["leftover"] == "near the buoy" and d["parse"]["Count"]["heard"] == "about three"
        a = rec.cfg.survey_dir("Test") / "audio"
        assert (a / rr["File"]).with_suffix(".txt").read_text(encoding="utf-8").startswith("Humpback")
        svc.leftover_to_notes(rr["RowID"])
        assert rec.tables["sightings"].rows[0]["Notes"] == "near the buoy"
        rec.validate("sightings", row["RowID"])
        assert rec.tables["recordings"].rows[0]["Status"] == "checked"
        # nothing said → no-speech
        svc.start("events")
        await asyncio.sleep(0.5)
        svc.stop()
        assert await wait_for(lambda: rec.tables["recordings"].rows[1]["Status"] == "no-speech")
        # a value typed before the transcript arrives is kept; unsure values left blank in "blank" mode
        rec.cfg.save_settings({"voice_unsure": "blank"})
        rid = rec.tables["recordings"].rows[0]["RowID"]
        rec.edit("sightings", row["RowID"], {"Species": "Fin whale", "Count": ""})
        svc.apply_transcript(rid, {"text": "Humpback, about four"}, "test")
        r2 = rec.tables["sightings"].rows[0]
        assert r2["Species"] == "Fin whale" and r2["Count"] == "" and "Count" in V_flags(r2)["m"]
        assert svc.details(rid)["kept"] == {"Species": "Fin whale"}
        # speech to text off → recordings just say saved; Transcribe all queues them later
        rec.cfg.save_settings({"voice_stt": False})
        svc.start("sightings")
        await asyncio.sleep(0.4)
        svc.stop()
        assert rec.tables["recordings"].rows[2]["Status"] == "saved"
        rec.cfg.save_settings({"voice_stt": True})
        assert svc.stt_status()["untranscribed"] == 1 and svc.transcribe_again(everything=True) == 1
        assert await wait_for(lambda: rec.tables["recordings"].rows[2]["Status"] in ("filled", "no-speech"))
    try:
        asyncio.run(go())
    finally:
        svc.shutdown()


def test_speech_to_text_settings_models_and_lock(rec, tmp_path, monkeypatch):
    """0.66: the settings are checked; models download into models/<key> (checksums) from a fake server;
    the voice lock pins every package, leaves out onnxruntime and agrees with requirements.lock."""
    import hashlib
    import http.server
    import threading
    from spyhop import voice_stt
    with pytest.raises(ValueError):
        rec.cfg.save_settings({"voice_model": "huge"})
    with pytest.raises(ValueError):
        rec.cfg.save_settings({"voice_unsure": "maybe"})
    with pytest.raises(ValueError):
        rec.cfg.save_settings({"voice_stt_min_pct": 2})
    rec.cfg.save_settings({"voice_model": "small.en", "voice_stt_power": "plugged", "voice_words": "  Stellwagen   Bank "})
    assert rec.cfg.settings["voice_words"] == "Stellwagen Bank"
    from spyhop import config
    assert "voice_model" not in config.SHARED_SETTINGS and "voice_unsure" not in config.SHARED_SETTINGS     # 0.95
    # the lock
    names = {n.lower() for n, _ in voice_stt.lock_packages()}
    assert "faster-whisper" in names and "ctranslate2" in names and "onnxruntime" not in names
    lock = (voice_stt.PROGRAM_DIR / "requirements-voice.lock").read_text(encoding="utf-8")
    assert "--hash=sha256:" in lock
    main = {line.split(";")[0].strip(" \\") for line in (voice_stt.PROGRAM_DIR / "requirements.lock").read_text(encoding="utf-8").splitlines() if "==" in line}
    for line in lock.splitlines():
        if line.startswith("numpy=="):
            assert line.split(";")[0].strip(" \\") in main
    # a model from a fake Hugging Face
    files = {"config.json": b"{}", "model.bin": b"x" * 5000, "tokenizer.json": b"{}"}
    listing = [{"type": "file", "path": k, "size": len(v), "lfs": {"oid": hashlib.sha256(v).hexdigest()} if k == "model.bin" else None}
               for k, v in files.items()] + [{"type": "file", "path": "README.md", "size": 3}]

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.endswith("/tree/main"):
                body = json.dumps(listing).encode()
            else:
                body = files.get(self.path.rsplit("/", 1)[-1], b"")
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(voice_stt, "HF_BASE", f"http://127.0.0.1:{srv.server_address[1]}")
    monkeypatch.setattr(voice_stt, "FAKE", "")
    stt = voice_stt.SpeechToText(tmp_path, lambda: None)
    try:
        assert not stt.has_model("tiny.en")
        stt.download("tiny.en")
        for _ in range(100):
            if "tiny.en" not in stt.downloads:
                break
            time.sleep(0.05)
        assert stt.has_model("tiny.en") and (tmp_path / "models" / "tiny.en" / "model.bin").stat().st_size == 5000
        assert not (tmp_path / "models" / "tiny.en" / "README.md").exists()
        m = next(x for x in stt.models() if x["key"] == "tiny.en")
        assert m["downloaded"] and m["bytes"] == 5004
        files["model.bin"] = b"y" * 5000                     # a corrupt download is refused
        stt.download("base.en")
        for _ in range(100):
            if stt.downloads.get("base.en", {}).get("error"):
                break
            time.sleep(0.05)
        assert "checksum" in stt.downloads["base.en"]["error"] and not stt.has_model("base.en")
        stt.delete_model("tiny.en")
        assert not stt.has_model("tiny.en")
    finally:
        srv.shutdown()
        stt.shutdown()


def test_real_whisper_transcribes_a_clip():
    """0.66: the real engine, when it's installed: SPYHOP_TEST_WHISPER_MODEL=<a downloaded model folder> and
    SPYHOP_TEST_WHISPER_WAV=<a clip with speech>. Skipped otherwise (no model is downloaded in CI)."""
    model, wav = os.environ.get("SPYHOP_TEST_WHISPER_MODEL"), os.environ.get("SPYHOP_TEST_WHISPER_WAV")
    if not model or not wav:
        pytest.skip("set SPYHOP_TEST_WHISPER_MODEL and SPYHOP_TEST_WHISPER_WAV to try the real engine")
    pytest.importorskip("faster_whisper")
    from spyhop import stt_worker
    r = stt_worker.transcribe({"path": wav, "model_dir": model, "prompt": "Humpback whale, fin whale", "highpass": True, "threads": 2})
    assert r["text"] and r["words"] and r["speech"] > 0.3


@pytest.mark.parametrize("text,want", [
    ("Bearing, Ten, Relative, Distance, 500 meters, Species, Mola Mola, Cue, Body, Number one, calves, zero, numconf exact, "
     "idrel definite, observer, HDJ, images, none, behaviors, none.",
     {"Bearing": "10", "BrgRef": "R", "Distance": "500", "DistUnit": "m", "Species": "Mola mola", "Cue": "Body", "Count": "1",
      "Calves": "0", "NumConf": "Exact", "IDrel": "Definite", "Observer": "HDJ", "Images": "None"}),
    ("1 o'clock, 500 meters, 1 Harbor seal, Cue body, number 1, calves, zero, numconf, exact, ID rail, definite, observer, HDJ, "
     "images, none, behaviors, none.",
     {"Bearing": "1", "BrgRef": "C", "Distance": "500", "DistUnit": "m", "Species": "Harbor seal", "Cue": "Body", "Count": "1",
      "Calves": "0", "NumConf": "Exact", "IDrel": "Definite", "Observer": "HDJ", "Images": "None"}),
    ("Humpback, ID definite, three, exactly, field ID HW seven, bearing two seven zero",
     {"Species": "Humpback whale", "IDrel": "Definite", "Count": "3", "NumConf": "Exact", "FieldID": "HW7", "Bearing": "270"}),
    ("Fin whale, I.D. probable, two animals, estimated", {"Species": "Fin whale", "IDrel": "Probable", "Count": "2", "NumConf": "Estimated"}),
    ("probably a humpback, three, plus or minus five", {"Species": "Humpback whale", "IDrel": "Probable", "Count": "3", "NumConf": "±5"}),
])
def test_voice_parse_column_names_and_confidence(text, want):
    """0.67.1 (the user's transcripts): column names as keywords ("numconf", "idrel", "ID rail", "I.D."), a comma
    between keyword and value, "none", a word that starts a list entry ("cue, body"), NumConf vs IDrel by position."""
    from spyhop import voice_parse as V
    ctx = _parse_ctx("sightings")
    ctx.lists.raw["crew"].append({"name": "HDJ", "full_name": "Hansen Johnson"})
    ctx.lists.raw["species"].append({"name": "Mola mola", "code": "MOMO"})
    ctx.lists.forms = {}
    r = V.parse(text, "sightings", ctx)
    assert {k: v["value"] for k, v in r["values"].items()} == want
    assert r["values"].get("Cue", {"sure": True})["sure"] is True       # 0.84: "body" is the cue Body itself


def test_deleted_recording_unlinks_its_row(rec):
    """0.67.1: deleting a recording clears rec=N (and its flags) from its row, also in Undo, so no ▶ is left."""
    row = rec.new_row("sightings", None, _extra={"Voice": "rec=5; u=Species"})["row"]
    other = rec.new_row("sightings", None, _extra={"Voice": "rec=6"})["row"]
    rec.edit("sightings", row["RowID"], {"Species": "Fin whale"})
    assert rec.forget_recording(5) == 1
    assert rec.tables["sightings"].get(row["RowID"])["Voice"] == "" and rec.tables["sightings"].get(other["RowID"])["Voice"] == "rec=6"
    rec.undo("sightings")
    assert rec.tables["sightings"].get(row["RowID"])["Voice"] == ""


# ---------------------------------------------------------------- 0.69: Sightings and Effort in Template → Tables
def test_sightings_and_effort_columns_from_the_template(tmp_path):
    """Core columns: label only; features: off (left out of the CSV), renamed, required or not; watch positions
    a list of the template; the team's own columns; Required used by the Error check; the survey keeps its copy."""
    from spyhop import qc, tables as T
    from spyhop.voice_parse import Ctx, parse
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    cfg = r.cfg
    assert not any(t.get("builtin") for t in cfg.tables)              # the default isn't written
    assert T.builtin_info("sightings")["Species"]["kind"] == "core" and T.builtin_info("effort")["Port"]["kind"] == "position"
    # problems, all at once
    with pytest.raises(ValueError) as e:
        cfg.save_tables([{"key": "sightings", "columns": [{"key": "Calves", "type": "int"}, {"key": "Bow", "position": True},
                                                           {"key": "W", "type": "link", "target": "sightings"}, {"key": "Voice"}]},
                         {"key": "effort", "columns": [{"key": "Bad key", "position": True}]}])
    for m in ("is one of its built-in columns", "Only Effort has watch positions", "can't be added to this table", "Spyhop's own columns", "CSV name of its own"):
        assert m.lower() in str(e.value).lower(), m
    cfg.save_tables([
        {"key": "sightings", "columns": [{"key": "Species", "label": "Sp"}, {"key": "Calves", "off": True}, {"key": "Bearing", "off": True},
                                         {"key": "IDrel", "required": False}, {"key": "Depth", "label": "Depth", "type": "float", "required": True}]},
        {"key": "effort", "columns": [{"key": "Port", "label": "Port", "position": True}, {"key": "Starboard", "label": "Stbd", "position": True},
                                      {"key": "Bow", "label": "Bow", "position": True},
                                      {"key": "Swell", "type": "choice", "options": ["Low", "High"]}]},
        T.preset("other_events")])
    s_item, e_item = cfg.tables[0], cfg.tables[1]
    assert s_item["builtin"] and [t["key"] for t in cfg.tables] == ["sightings", "effort", "other_events"]
    # a column left out comes back where it was; Ref, Dist and Unit go off with Bearing
    keys = [c["key"] for c in s_item["columns"]]
    assert keys.index("Count") == keys.index("Species") + 1 and keys[-1] == "Depth"
    assert all(c.get("off") for c in s_item["columns"] if c["key"] in ("Bearing", "BrgRef", "Distance", "DistUnit"))
    assert [c["key"] for c in e_item["columns"] if c.get("position")] == ["Port", "Starboard", "Bow"]
    r.start_survey("S69")
    S, E = schema.TABS["sightings"], schema.TABS["effort"]
    assert schema.column("sightings", "Species")["label"] == "Sp" and schema.column("sightings", "Calves") is None
    assert schema.OFF["sightings"] == ["Calves", "Bearing", "BrgRef", "Distance", "DistUnit"]
    assert [c["key"] for c in schema.positions()] == ["Port", "Starboard", "Bow"] and schema.column("effort", "Recorder") is None
    assert schema.headers("sightings")[:5] == ["RowID", "SightNo", "DateTime", "PlatformLat", "PlatformLon"] and schema.headers("sightings")[-2:] == ["Voice", "Map"]
    # rows: the switched-off columns are blank in memory and left out of the CSV
    row = r.new_row("sightings", {"Species": "Humpback whale", "Count": "2", "Calves": "1", "Depth": "40",
                                        "NumConf": "Exact", "Observer": "JS", "Images": "None"})["row"]
    assert row["Calves"] == "" and row["Depth"] == "40"
    hdr = read_csv(r._path("sightings"))[0].keys()
    assert "Calves" not in hdr and "Bearing" not in hdr and "Depth" in hdr
    assert "Recorder" not in read_csv(r._path("effort"))[0].keys() if read_csv(r._path("effort")) else True
    # the Error check: Depth required, IDrel not; Bow in two positions
    r.edit("sightings", row["RowID"], {"Depth": ""})
    e1 = r.new_row("effort", {"Effort": "ON", "Port": "JS", "Bow": "JS", "Swell": "Low"})["row"]
    issues = qc.run_qc(r)["issues"]
    mine = [i for i in issues if i["row_id"] == row["RowID"] and i["check"] == "Blank cells"]
    assert [i["column"] for i in mine] == ["Depth"]
    assert any(i["check"] == "Observers in one position at a time" and "Port / Stbd / Bow" in i["message"] for i in issues)
    # the merged CSV follows the template
    hdr, rows = r.merged_rows([])
    assert "Bow" in hdr and "Swell" in hdr and "Depth" in hdr and "Recorder" not in hdr and "Calves" not in hdr
    # voice: a watch position by its name
    ctx = Ctx(E["columns"], {"crew": [{"name": "JS"}, {"name": "AB"}]}, [])
    assert parse("bow A B, port J S", "effort", ctx)["values"]["Bow"]["value"] == "AB"
    # the survey keeps its template copy: the template going back to the default doesn't change it
    r.close_survey()
    cfg.save_tables([T.preset("other_events")])
    r.sync_tables()
    assert schema.column("sightings", "Calves") is not None and schema.column("effort", "Recorder") is not None
    r.open_survey("S69")
    assert schema.column("sightings", "Calves") is None and schema.column("sightings", "Depth")["own"]
    assert r.tables["sightings"].rows[0]["Calves"] == ""
    r.close_survey()
    r.sync_tables()
    assert schema.OFF["sightings"] == []


def test_now_times_heading_and_events_id(tmp_path):
    """0.69.1: a blank time with a Now button is a warning in the Error check; the heading goes with the
    position; Events shows its number as ID (the row's own ID is hidden, for Rules)."""
    from spyhop import qc, tables as T, rules as R
    d = T.preset("drones")
    d["standard"] = {"time": True, "position": False, "heading": True, "notes": True}
    assert T.clean([d])[0][0]["standard"]["heading"] is False
    r = _custom_rec(tmp_path, ("other_events", "drones"))
    f = r.new_row("drones", {"Aircraft": "Other"})["row"]
    r.edit("drones", f["RowID"], {"Launch": "12:00:00"})
    now = [i for i in qc.run_qc(r)["issues"] if i["check"] == "Now times filled"]
    assert [(i["tab"], i["column"], i["level"]) for i in now] == [("drones", "Land", "warning")]
    assert schema.column("events", "EventNo")["label"] == "No" and schema.column("events", "ID")["hidden"]
    assert "ID" in [c["key"] for c in R.columns("events")]


def test_trusted_devices_enter_data(tmp_path):
    """0.70: a device asks for data entry, the laptop approves it with an access level; events: rows of the
    template's tables only; full: every data table and running the survey; never settings. The laptop keeps only
    a hash of the device's token; changing or removing it applies at once."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import sharing, tables as T
    from spyhop.server import App
    a = App(tmp_path / "a")
    a.rec.cfg.save_tables([T.preset("other_events"), T.preset("drones")])
    a.rec.cfg.save_settings({"viewer_pin": "2468"})
    a.rec.start_survey("D")
    va = a.build(viewer=True)

    async def access_msg(ws):
        while True:                                  # skip the table and vessel messages in between
            m = json.loads((await ws.receive(timeout=3)).data)
            if m.get("type") == "access":
                return m

    async def go():
        async with TestClient(TestServer(va)) as tab:
            # the PIN first (a device that isn't trusted yet is a viewer)
            assert (await tab.post("/viewer/request", json={"name": "Back deck"})).status == 401
            await tab.post("/viewer/pin", data={"pin": "2468"}, allow_redirects=False)
            assert (await tab.post("/api/tab/other_events/add", json={})).status == 403
            r = await (await tab.post("/viewer/request", json={"name": "Back deck tablet"})).json()
            assert r["pending"] and (await (await tab.get("/viewer/access")).json())["pending"]
            st = a.sharing.status()
            assert st["pending"][0]["name"] == "Back deck tablet" and "hash" not in json.dumps(st)
            ws = await tab.ws_connect("/ws")
            await a.sharing.device_action("approve", st["pending"][0]["id"], "events", "Back deck tablet")
            m = await access_msg(ws)
            assert m == {"type": "access", "access": "events", "denied": False}
            dev = a.rec.cfg.settings["trusted_devices"][0]
            assert dev["access"] == "events" and len(dev["hash"]) == 64 and sharing.DEVICE_COOKIE not in json.dumps(dev)
            # events: the template's tables (and Events → Events), not Sightings, Effort or the survey
            boot = await (await tab.get("/api/bootstrap")).json()
            assert boot["access"] == "events" and boot["device"]["name"] == "Back deck tablet"
            assert "POST /api/tab/drones/add" in boot["viewer_allowed"] and "POST /api/tab/sightings/add" not in boot["viewer_allowed"]
            assert (await tab.post("/api/tab/drones/add", json={})).status == 200
            assert (await tab.post("/api/tab/events/add", json={"prefill": {"EventType": "CTD cast"}})).status == 200
            assert len(a.rec.tables["other_events"].rows) == 1
            r = await tab.post("/api/tab/sightings/add", json={})
            assert r.status == 403 and "Events" in (await r.json())["error"]
            assert (await tab.post("/api/survey/end", json={})).status == 403
            assert (await tab.post("/api/settings", json={"updates": {"viewer_pin": ""}})).status == 403
            # the PIN changing doesn't lock out a trusted device
            a.sharing.pin_changed()
            assert (await tab.get("/api/bootstrap")).status == 200
            # full: sightings, effort, waypoints and the survey (not settings, templates or files)
            did = a.rec.cfg.settings["trusted_devices"][0]["id"]
            await a.sharing.device_action("set", did, "full")
            assert (await access_msg(ws))["access"] == "full"
            assert (await tab.post("/api/tab/sightings/add", json={"prefill": {"Species": "Fin whale"}})).status == 200
            assert (await tab.post("/api/toggle-effort", json={})).status == 200
            assert (await tab.post("/api/survey/meta", json={"updates": {"platform_name": "R/V Test"}})).status == 200
            for path in ("/api/survey/close", "/api/config/tables", "/api/survey/clear", "/api/voice/start"):
                assert (await tab.post(path, json={})).status == 403, path
            assert (await tab.post("/api/survey/end", json={})).status == 200
            # removed: a viewer again (behind the PIN)
            await a.sharing.device_action("remove", did)
            assert (await access_msg(ws))["removed"]
            assert (await tab.get("/api/bootstrap")).status == 401
            await ws.close()
        # another device can't use the first one's cookie name without its token
        async with TestClient(TestServer(va)) as other:
            other.session.cookie_jar.update_cookies({sharing.DEVICE_COOKIE: "guess"})
            assert (await other.get("/api/bootstrap")).status == 401
    asyncio.run(go())


def test_voice_restart_and_record_again(rec, monkeypatch, tmp_path):
    """0.70.2: Start over drops the audio so far (same recording and row, no pre-roll); Record again deletes a
    recording and records its row again: what it filled in unchecked is emptied, checked or typed values stay."""
    import asyncio
    from spyhop import voice_stt
    canned = tmp_path / "stt.json"
    canned.write_text(json.dumps({"rec001": "Humpback, three", "rec002": "Fin whale, two"}), encoding="utf-8")
    monkeypatch.setattr(voice_stt, "FAKE", str(canned))
    svc = _voice_service(rec, monkeypatch, tmp_path, voice_on=True, voice_stt=True, voice_model="tiny.en")
    svc.app.battery = None
    md = rec.cfg.root / "models" / "tiny.en"
    md.mkdir(parents=True)
    (md / "spyhop-model.json").write_text("{}", encoding="utf-8")

    async def wait_for(pred, t=60):
        for _ in range(int(t * 10)):
            if pred():
                return True
            await asyncio.sleep(0.1)
        return False

    async def go():
        loop = asyncio.get_running_loop()
        svc.app.spawn = lambda c: loop.create_task(c)
        svc.attach(loop)
        svc.start("sightings", "OBS1")
        await asyncio.sleep(0.5)
        t0 = svc.current["t0"]
        st = svc.restart()
        assert st["current"]["recno"] == 1 and svc.current["t0"] > t0 and len(rec.tables["sightings"].rows) == 1
        await asyncio.sleep(0.5)
        svc.stop()
        assert await wait_for(lambda: rec.tables["recordings"].rows[0]["Status"] == "filled")
        row = rec.tables["sightings"].rows[0]
        assert (row["Species"], row["Count"]) == ("Humpback whale", "3")
        rec.validate("sightings", row["RowID"], ["Count"])            # Count checked: it stays
        rid = rec.tables["recordings"].rows[0]["RowID"]
        svc.record_again(rid)
        assert svc.current["recno"] == 2 and svc.current["row_id"] == row["RowID"] and len(rec.tables["sightings"].rows) == 1
        r = rec.tables["sightings"].rows[0]
        assert r["Species"] == "" and r["Count"] == "3" and r["Voice"] == "rec=2"
        assert [x["RecNo"] for x in rec.tables["recordings"].rows] == ["2"]
        await asyncio.sleep(0.5)
        svc.stop()
        assert await wait_for(lambda: rec.tables["recordings"].rows[0]["Status"] == "filled")
        r = rec.tables["sightings"].rows[0]
        assert (r["Species"], r["Count"]) == ("Fin whale", "3")          # the checked Count stayed
        with pytest.raises(ValueErrorMsg, match="stop it first"):
            svc.start("sightings")
            svc.record_again(rec.tables["recordings"].rows[0]["RowID"])
        svc.stop(discard=True)
        svc.shutdown()
    asyncio.run(go())


def test_events_and_recordings_columns_from_the_template(tmp_path):
    """0.70.3: Events and Recordings can be relabelled and get columns: Events shows the column of that name from
    each event table (blank where a table has none); Recordings keeps its custom columns in its CSV. Their own
    columns can't be switched off or removed; nothing changes for templates that leave them alone."""
    from spyhop import tables as T
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    casts = T.preset("casts")                         # it has a Station column
    with pytest.raises(ValueError, match="CSV name of a column of the event tables"):
        r.cfg.save_tables([{"key": "events", "columns": [{"key": "Table"}, {"key": "Bad key"}]}])
    r.cfg.save_tables([
        {"key": "events", "columns": [{"key": "EventNo", "label": "Event ID"}, {"key": "Station", "label": "Station"}]},
        {"key": "recordings", "columns": [{"key": "Notes", "label": "Comments"}, {"key": "Quality", "type": "choice", "options": ["Good", "Poor"]}]},
        T.preset("other_events"), casts])
    assert [t["key"] for t in r.cfg.tables][:2] == ["events", "recordings"]
    r.start_survey("ER")
    assert schema.column("events", "EventNo")["label"] == "Event ID" and schema.column("events", "Station")["pulled"]
    assert schema.column("recordings", "Notes")["label"] == "Comments" and schema.column("recordings", "Quality")["own"]
    assert schema.headers("recordings")[-1] == "Map" and "LinkedTab" in schema.headers("recordings")
    c = r.new_row("casts", {"Station": "S4"})["row"]
    r.new_row("other_events", {"EventType": "Other"})
    ev = {e["Table"]: e for e in r.tables["events"].rows}
    assert ev["Casts"]["Station"] == "S4" and ev["Events"]["Station"] == ""
    rows = read_csv(r.export(["events"]))           # one format: the CSV itself
    assert "Station" in rows[0] and "SrcTab" not in rows[0] and "ID" not in rows[0]
    # an edit on Events goes to the event's own row, Station too
    r.edit("events", f"casts:{c['RowID']}", {"Station": "S5"})
    assert r.tables["casts"].get(c["RowID"])["Station"] == "S5"
    # the defaults again: nothing in tables.json for Events or Recordings
    r.close_survey()
    r.cfg.save_tables([{"key": "events", "columns": [d for d in T.builtin_default("events")["columns"]]}, T.preset("other_events")])
    assert [t["key"] for t in r.cfg.tables] == ["other_events"]


def test_photos_preset_and_rules_on_template_tables(tmp_path):
    """0.71: the Photos preset (many rows per sighting; the position recorded but hidden by default); rules on the
    template's tables; "@photos", the number of Photos rows linked to a row (a resight's links count for its first
    sighting, and the other way round)."""
    from spyhop import qc, rules as R, tables as T
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.cfg.save_tables([T.preset("other_events"), T.preset("photos")])
    r.sync_tables()
    tab = schema.TABS["photos"]
    assert [c["key"] for c in tab["columns"] if c.get("hidden_by_default")] == ["PlatformLat", "PlatformLon"]
    assert {"SigNo", "Camera", "FrameStart", "FrameEnd", "ImageCode", "Photographer", "Notes"} <= {c["key"] for c in tab["columns"]}
    # the rules: on Photos, and on Sightings counting Photos rows
    cols = {c["key"]: c for c in R.columns("sightings")}
    assert cols["@photos"]["kind"] == "count" and cols["@photos"]["label"] == "Photos rows linked to it"
    assert "photos" in [t for t, _ in R.schema_info()["tables"]]
    with pytest.raises(ValueError, match="no table “drones”"):
        r.cfg.save_rules([{"table": "drones", "if": "", "then": "Flight >= 1"}])
    with pytest.raises(ValueError, match="doesn't work with"):
        r.cfg.save_rules([{"table": "sightings", "if": "", "then": "@photos is blank"}])
    r.cfg.save_rules([
        {"table": "sightings", "level": "warning", "if": "Images is not None", "then": "@photos >= 1",
         "message": "Images were taken but no Photos row links to this sighting."},
        {"table": "photos", "level": "error", "if": "FrameStart >= 0", "then": "FrameEnd >= [FrameStart]", "message": "Frames backwards."}])
    r.start_survey("IM")
    s1 = r.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Images": "Photos"})["row"]
    s2 = r.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Images": "None"})["row"]
    s3 = r.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Images": "Photos", "ResightOf": s1["SightNo"]})["row"]

    def broken():
        return sorted((i["tab"], i["label"]) for i in qc.run_qc(r)["issues"] if i["check"] == "Rules")
    assert broken() == [("sightings", "Sighting 1"), ("sightings", "Sighting 3")]
    im = r.new_row("photos", {"SigNo": s1["SightNo"], "Camera": "Camera 1", "FrameStart": "120", "FrameEnd": "100"})["row"]
    # the image for 1 covers its resight 3 too (links to resights are off); the backwards frames are an error
    assert broken() == [("photos", "photos_1")]
    issue = next(i for i in qc.run_qc(r)["issues"] if i["check"] == "Rules")
    assert issue["level"] == "error" and issue["column"] == "FrameEnd"
    r.edit("photos", im["RowID"], {"FrameEnd": "140"})
    assert broken() == []
    r.edit("sightings", s2["RowID"], {"Images": "Video"})
    v = next(i for i in qc.run_qc(r)["issues"] if i["check"] == "Rules")
    assert v["label"] == "Sighting 2" and v["column"] == "SightNo" and "no Photos row" in v["message"]
    # the rule's test in Template → Rules counts too
    st = R.LinkCounter({"sightings": r.tables["sightings"].rows, "photos": r.tables["photos"].rows})
    assert [st.count("sightings", x, "photos") for x in r.tables["sightings"].rows] == [1, 0, 1]


def test_audio_csv_events_id_and_image_codes(tmp_path):
    """0.72: the voice recordings are the Audio table, saved as <survey>_audio.csv, also with the template's own Audio columns; Events keeps Table out of view but
    in its CSV; Photos's Image code takes several choices."""
    from spyhop import tables as T
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    assert schema.TABS["recordings"]["title"] == "Audio"
    assert T.preset("photos")["columns"][[c["key"] for c in T.preset("photos")["columns"]].index("ImageCode")]["type"] == "multi"
    r.cfg.save_tables([T.preset("other_events"), T.preset("photos")])
    r.start_survey("A1")
    assert r.tables["recordings"].path.name == "A1_audio.csv"
    assert schema.column("events", "Table")["hidden"]
    r.new_row("other_events", {"EventType": "Other"})
    rows = read_csv(r.export(["events"]))
    assert rows[0]["Table"] == "Events" and rows[0]["EventNo"] == "event_1"
    s = r.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})["row"]
    im = r.new_row("photos", {"SigNo": s["SightNo"], "Camera": "Camera 1", "ImageCode": "Left head; Left body"})["row"]
    assert im["ImageCode"] == "Left head; Left body"
    r.close_survey()
    # with Audio's own columns in the template too
    r.cfg.save_tables([{"key": "recordings", "columns": [{"key": "Quality", "type": "text"}]}, T.preset("other_events")])
    r.start_survey("A2")
    assert r.tables["recordings"].path.name == "A2_audio.csv"


def test_own_lists_metadata_and_link_resights_setting(tmp_path):
    """0.73: the team's own drop-down lists (kept in tables.json, for the template's tables' choice columns; Other
    added; a list in use can't be removed; travels in templates); the exported metadata has the station position
    only for a Stationary survey; Links to resights isn't locked during a survey."""
    from spyhop import tables as T, config as C, templates as TP
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "Nikon D850", "code": "N1"}, {"name": "Canon R5"}]}])
    assert r.cfg.lists["cameras"][-1]["name"] == "Other" and r.cfg.public()["custom_lists"] == [{"key": "cameras", "label": "Cameras", "columns": [], "hide": []}]
    with pytest.raises(ValueError, match="own lists"):
        r.cfg.save_custom_lists([{"label": "Species", "rows": [{"name": "x"}]}])
    with pytest.raises(ValueError, match="already in row"):
        r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "A"}, {"name": "a"}]}])
    im = T.preset("photos")
    cam = next(c for c in im["columns"] if c["key"] == "Camera")
    cam.pop("options", None); cam["list"] = "cameras"
    r.cfg.save_tables([T.preset("other_events"), im])
    assert r.cfg.custom_lists and r.cfg.lists["cameras"][0]["name"] == "Nikon D850"      # kept by a tables save
    with pytest.raises(ValueError, match="cameras"):
        r.cfg.save_custom_lists([])                                                     # Photos's Camera uses it
    r.cfg.save_list("cameras", [{"name": "Nikon D850"}, {"name": "Sony A1"}])            # Template → Dropdowns → Save
    assert [x["name"] for x in r.cfg.lists["cameras"]] == ["Nikon D850", "Sony A1", "Other"]
    t = TP.read_template(TP.unzip(TP.make_zip(r.cfg)))                                 # in the template
    assert "cameras" in t["csv"]["tables.json"] and not t["problems"]
    r.start_survey("L1", {"platform_type": "Shipboard", "platform_lat": "41.5", "platform_lon": "-70.1"})
    s = r.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})["row"]
    row = r.new_row("photos", {"SigNo": s["SightNo"], "Camera": "Sony A1"})["row"]
    assert row["Camera"] == "Sony A1"
    from spyhop import qc
    issues = qc.run_qc(r)["issues"]
    assert not any(i["tab"] == "photos" and i["column"] == "Camera" and i["check"] == "Values from the lists" for i in issues)
    r.edit("photos", row["RowID"], {"Camera": "Leica"})
    assert any(i["tab"] == "photos" and i["column"] == "Camera" and i["check"] == "Values from the lists" for i in qc.run_qc(r)["issues"])
    assert "link_resights" in C.LOCKED_SETTINGS                                       # 0.95: locked again
    r.cfg.save_settings({"link_resights": True})                                        # (the server refuses it during a survey)
    import zipfile

    def meta_fields():
        z = zipfile.ZipFile(r.export(["csv"]))
        m = next(n for n in z.namelist() if n.endswith("_metadata.csv"))
        return [x.split(",")[0] for x in z.read(m).decode().splitlines()]
    f = meta_fields()
    assert "platform_type" in f and "platform_lat" not in f and "platform_lon" not in f
    r.set_meta({"platform_type": "Stationary"})
    assert "platform_lat" in meta_fields()


def test_template_compare_sees_own_list_changes(tmp_path):
    """0.73.1: a template that differs only in the team's own lists shows it. 0.103: the list's entries are its own
    CSV file (cameras.csv, in the data part); tables.json has its name and columns."""
    from spyhop import templates as TP
    r = Recorder(tmp_path)
    r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "A"}]}])
    z = TP.make_zip(r.cfg)
    r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "A"}, {"name": "B"}]}])
    plan = {x["file"]: x for x in TP.compare(r.cfg, TP.read_template(TP.unzip(z)))}
    assert plan["tables.json"]["status"] == "same" and "lists: Cameras" in plan["tables.json"]["detail"]
    assert plan["cameras.csv"]["status"] == "changed" and plan["cameras.csv"]["part"] == "data"
    r.cfg.save_custom_lists([{"label": "Cameras", "columns": [{"label": "Mount"}], "rows": [{"name": "A"}]}])
    assert {x["file"] for x in TP.compare(r.cfg, TP.read_template(TP.unzip(z))) if x["status"] == "changed"} >= {"tables.json"}


def test_internet_use_modes(tmp_path):
    """0.74: Internet use (Settings → General): Full by default; Low data refuses new map tiles, radar and online
    AIS (installs, downloads, updates and web templates are the window's yes); No data refuses everything, at
    the point the request would go out; trackers pause; online overlays show their saved copy; no update check
    at start-up."""
    import asyncio
    from spyhop import net, config as C, feeds
    from spyhop.server import App
    app = App(tmp_path)
    cfg = app.rec.cfg
    assert net.mode(cfg.settings) == "full" and cfg.settings["internet_use"] == "full"
    assert "check_updates_on_start" not in C.DEFAULT_SETTINGS
    assert "internet_use" not in C.SHARED_SETTINGS                  # this computer's own, not the template's
    with pytest.raises(ValueError, match="Full, Low data or No data"):
        cfg.save_settings({"internet_use": "some"})
    calls = []

    class FakeSession:                                               # what would have gone out
        closed = False

        def get(self, url):
            calls.append(url)
            raise OSError("offline in the test")

        async def close(self):
            pass
    app.tiles.session = FakeSession()
    dl = app.tiles._download

    async def go(kind, url="https://example.org/x"):
        tok = net.NET_KIND.set(kind)
        try:
            return await dl(url)
        finally:
            net.NET_KIND.reset(tok)
    cfg.save_settings({"internet_use": "low"})
    st, _, why = asyncio.run(go("tiles"))
    assert st == 0 and "Low data" in why and not calls                # no request made
    asyncio.run(go("feeds"))
    asyncio.run(go("area"))
    assert len(calls) == 2                                            # small data and a download that was asked for
    with pytest.raises(ValueErrorMsg, match="Low data"):
        asyncio.run(app.rainviewer_frames(_Req()))
    assert net.allows(cfg.settings, "trackers") and app.trackers.allowed()
    cfg.save_settings({"internet_use": "none"})
    calls.clear()
    for k in net.KINDS:
        assert not net.allows(cfg.settings, k)
        st, _, why = asyncio.run(go(k))
        assert st == 0 and "No data" in why
    assert not calls and not app.trackers.allowed()
    for coro in (app.update_check(_Req()), app.stt_install(_Req()), app.ais_vessels(_Req(query={"bbox": "-71,41,-70,42"})),
                 app.tiles_prefetch(_Req({"source": 0, "bounds": [41, -71, 42, -70], "zmin": 5, "zmax": 6}))):
        with pytest.raises(ValueErrorMsg, match="No data"):
            asyncio.run(coro)
    with pytest.raises(ValueErrorMsg, match="No data"):
        asyncio.run(app.templates_check(_Req({"url": "https://example.org/team.zip"})))
    # an online overlay: its saved copy, never fetched
    f = feeds.clean({"name": "SMA", "url": "https://example.org/FeatureServer/0", "refresh_min": 15, "id": None}, [])
    cfg.save_settings({"online_feeds": [f]})
    feeds.save_cache(cfg, f["id"], [{"type": "Feature", "geometry": None, "properties": {}}])
    r = _run(app.feed_data(_Req(query={"id": f["id"], "force": "1"})))
    assert r["stale"] and "No data" in r["error"] and len(r["features"]) == 1 and not calls
    assert net.policy_public()["policy"]["low"]["trackers"] is True     # (the bootstrap sends it as "net")


# The valid codes of each coded list, as far as the default lists use them (checked against the database's guide)
VALID_CODES = {
    "species": {"RIWH", "HUWH", "FIWH", "SEWH", "BLWH", "SPWH", "UNFS", "UNRO", "UNLW", "MIWH", "LFPW", "GRAM", "SADO", "WSDO", "BODO",
                "UNDO", "HAPO", "GRSE", "HASE", "UNSE", "LETU", "LOTU", "UNTU", "BASH", "WTSH", "OCSU", "UNBI", "UNVE", "FG-U", "DE-G",
                "DE-U"},
    "behaviors": {f"{i:02d}" for i in range(0, 99)} - {"27", "29", "31", "32", "33", "39", "46", "47", "48", "49", "66", "95", "96"},
    "weather": set("BCDFGHLPRSTX"), "cloud": {"0", "1", "2", "3", "4", "9"}, "sea_state": {str(i) for i in range(8)},
    "glare": {"0", "1", "2", "3"}, "count_precision": {f"{i:02d}" for i in range(12)}, "id_reliability": {"1", "2", "3", "9"},
    "photos": {"1", "2", "3", "4", "5"},
}


def test_coded_default_lists():
    """0.75: the coded lists are drop-down lists with codes (a small set as the defaults); labels unique,
    every entry but Other coded; the effort list's Leg_ID; Transect off, Cloud and AnHead on in the default template."""
    from spyhop.config import DEFAULT_LISTS, CODED_LISTS, OTHER_LISTS
    from spyhop.narwc.fields import LEGS
    from spyhop import tables as T
    for name in CODED_LISTS:
        hdr, rows = DEFAULT_LISTS[name]
        d = [dict(zip(hdr, r)) for r in rows]
        labels = [r["name"] for r in d]
        assert len(labels) == len(set(labels)), name
        for r in d:
            if r["name"] == "Other":
                assert name in OTHER_LISTS and not r["code"]
                continue
            assert r["code"] in VALID_CODES[name], (name, r)
    assert "Unid. baleen whale" not in [r[0] for r in DEFAULT_LISTS["species"][1]]          # UNBW is a beaked whale
    assert all(dict(zip(DEFAULT_LISTS["species"][0], r))["shown"] == "yes" for r in DEFAULT_LISTS["species"][1])
    vis = [dict(zip(DEFAULT_LISTS["visibility"][0], r)) for r in DEFAULT_LISTS["visibility"][1]]
    assert all(float(v["value"]) > 0 for v in vis) and vis[-1]["name"] == "10+ nm"
    ss = {r[0]: (r[1], r[2]) for r in DEFAULT_LISTS["sea_state"][1]}
    assert ss["2.5"] == ("3", "2.5") and ss["7+"] == ("7", "7") and "9" not in ss                # halves round up
    eff = {r[0]: dict(zip(DEFAULT_LISTS["effort"][0], r)) for r in DEFAULT_LISTS["effort"][1]}
    assert all(LEGS[int(e["code"])] for e in eff.values()) and LEGS[int(eff["TRANSECT"]["code"])] == "survey line"
    assert eff["PHOTO-ID"]["code"] == "4" and eff["Start"]["code"] == "0"                  # 0.78: the leg as a code
    assert all((e["status"] == "off") == (e["code"] == "0") for e in eff.values())
    assert "Drone" not in [r[0] for r in DEFAULT_LISTS["photos"][1]]
    sight = {c["key"]: c for c in T.builtin_default("sightings")["columns"]}
    effort = {c["key"]: c for c in T.builtin_default("effort")["columns"]}
    assert not sight["AnHead"].get("off") and not effort["Cloud"].get("off") and effort["Transect"]["off"]
    assert effort["Cloud"]["required"] and not effort["Transect"]["required"] and not sight["AnHead"]["required"]
    cols, off, _ = T.builtin_schema("effort", T.builtin_default("effort"))
    keys = [c["key"] for c in cols]
    assert off == ["Transect", "Area", "Stratum"] and "Transect" not in keys and keys.index("Cloud") == keys.index("Weather") - 1


def test_coded_lists_in_use(tmp_path):
    """0.75: hidden entries stay valid; a code typed stands for its label (unless shared); closed lists refuse
    other values; the Error check reads visibility and sea state from the entries' values; Transect switched on."""
    from spyhop import qc
    rec = Recorder(tmp_path)
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    sp = [dict(r) for r in rec.cfg.lists["species"]]
    sp.insert(0, {"name": "Narwhal", "code": "NARW", "group": "Small cetaceans", "shown": "no"})
    rec.cfg.save_list("species", sp)
    rec.cfg.save_tables([{**T_builtin("effort", Transect=True)}])
    rec.sync_tables()
    assert any(c["key"] == "Transect" for c in schema.TABS["effort"]["columns"])
    rec.start_survey("N", meta={"platform_type": "Shipboard"})
    s = rec.new_row("sightings", {"Species": "narw", "Count": "1"})["row"]                 # hidden, by its code
    assert s["Species"] == "Narwhal"
    s = rec.edit("sightings", s["RowID"], {"Species": "HUWH", "Behaviors": "20; travel", "NumConf": "at least", "AnHead": "-20"})["row"]
    assert (s["Species"], s["Behaviors"], s["NumConf"], s["AnHead"]) == ("Humpback whale", "Tail slap / lobtail; Travel", "At least", "340")
    w = rec.edit("sightings", s["RowID"], {"Behaviors": "54"})          # shared by four behaviors: not a label
    assert w["row"]["Behaviors"] == "54" and w["warnings"]
    for col, bad in (("SeaState", "9"), ("Cloud", "Sunny"), ("NumConf", "Definite"), ("Images", "Drone")):
        with pytest.raises(ValueErrorMsg, match="choose one of"):
            rec.edit("sightings" if col in ("NumConf", "Images") else "effort",
                     (s if col in ("NumConf", "Images") else rec.tables["effort"].rows[0])["RowID"], {col: bad})
    e = rec.new_row("effort", {"Effort": "TRANSECT", "Transect": "12", "SeaState": "6.5", "Visibility": "0.5 nm", "Cloud": "Broken",
                               "Weather": "Drizzle"})["row"]
    assert (e["Transect"], e["SeaState"], e["Cloud"]) == ("12", "6.5", "Broken")
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "Bearing": "0", "BrgRef": "R", "Distance": "1", "DistUnit": "nm"})
    iss = qc.run_qc(rec)["issues"]
    cond = " | ".join(i["message"] for i in iss if i["check"] == "Survey conditions")
    assert "sea state 6.5" in cond and "visibility under 0.5 nm" in cond
    assert any(i["check"] == "Distance within visibility" and "(0.5 nm)" in i["message"] for i in iss)
    assert not any(i["check"] == "Values from the lists" and i["column"] == "Species" and "Narwhal" in i["message"] for i in iss)
    assert any(i["check"] == "Values from the lists" and "“54”" in i["message"] for i in iss)


def T_builtin(tab, **on):
    """A Sightings or Effort item of tables.json, as it comes, with these feature columns switched on."""
    from spyhop import tables as T
    d = T.builtin_default(tab)
    for c in d["columns"]:
        if on.get(c["key"]):
            c.pop("off", None)
    return d


def test_new_survey_details_and_template_identity(tmp_path):
    """0.75: a template carries a name and version, shown with "modified" once the current template differs; the survey
    records it."""
    import zipfile as _zf
    from spyhop.server import App
    from spyhop import templates, qc
    app = App(tmp_path)
    rec, cfg = app.rec, app.rec.cfg
    # 0.86: the name is the file's (a name given in identity is ignored)
    _run(app.templates_save(_Req({"by": "HJ", "notes": "first", "name": "Aerial survey", "identity": {"name": "Other", "version": "1.0"}})))
    with _zf.ZipFile(cfg.saved_dir / "Aerial survey.spyhop-template.zip") as z:
        assert json.loads(z.read("spyhop-config.json"))["identity"] == {"name": "Aerial survey", "version": "1.0"}
    st = templates.current_status(cfg)
    assert st["saved"] and not st["modified"] and st["label"] == "Aerial survey 1.0"
    cfg.save_list("cloud", [{"name": "Clear", "code": "1"}, {"name": "Overcast", "code": "4"}])
    st = templates.current_status(cfg)
    assert st["modified"] and st["label"] == "Aerial survey 1.0 (modified)" and st["changed"] == ["cloud.csv"]
    _sim_fix(rec)
    rec.start_survey("A", meta={"platform_type": "Shipboard"})
    assert not {"platform_code", "ddsource", "idsource", "contact_address"} & set(rec.read_meta())     # 0.77: not survey details
    assert rec.read_meta_system()["template_identity"] == "Aerial survey 1.0 (modified)"
    assert rec.template_status()["identity"] == "Aerial survey 1.0 (modified)"
    rec.end_survey()
    rec.close_survey()                          # 0.92: templates are locked while a survey is open
    # using a template takes its identity (none: none)
    chk = _run(app.templates_check(_Req({"template": "Aerial survey.spyhop-template.zip"})))
    _run(app.templates_use(_Req({"token": chk["token"]})))
    assert templates.identity(cfg) == {"name": "Aerial survey", "version": "1.0"} and not templates.current_status(cfg)["modified"]
    assert templates.identity_label({}) == "" and templates.clean_identity({"name": "", "version": ""}) == {}


def test_animal_heading_is_a_bearing(tmp_path):
    """0.78: AnHead is a bearing with its reference (AnHeadRef, from the bearing reference setting); spoken as a number
    or a compass point (true); Error check's range; the effort list's Code is its leg type and the Status follows."""
    from spyhop import voice_parse as V, qc
    ctx = _parse_ctx("sightings")
    got = V.parse("humpback two, heading north east", "sightings", ctx)["values"]
    assert got["AnHead"]["value"] == "45" and got["AnHeadRef"]["value"] == "T"
    got = V.parse("humpback two, heading two seven zero", "sightings", ctx)["values"]
    assert got["AnHead"]["value"] == "270" and "AnHeadRef" not in got
    rec = Recorder(tmp_path)
    rec.cfg.save_settings({"bearing_reference": "R"})
    rec.start_survey("A", meta={"platform_type": "Shipboard"})
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "AnHead": "-90"})["row"]
    assert (s["AnHead"], s["AnHeadRef"]) == ("270", "R")
    s = rec.edit("sightings", s["RowID"], {"AnHeadRef": "C", "AnHead": "14"})["row"]
    assert any(i["column"] == "AnHead" and "clock" in i["message"] for i in qc.run_qc(rec)["issues"])
    assert rec.label_of_code("effort", "2") is None                  # leg codes aren't shorthand for an entry


def test_instrument_columns(tmp_path):
    """0.79: an instrument reading column (a decimal number with fill + unit): filled at row creation from a reading
    at most 60 s old (converted), else blank and marked n; typed values kept; an edit clears the mark; a row added
    for a past time filled from the survey's instrument record, its note saying so; a bad definition refused."""
    from spyhop import tables as T, nmea, fill, voice_parse as V
    from spyhop.recorder import parse_time
    from datetime import timezone
    rec = Recorder(tmp_path)
    eff = T.builtin_default("effort")
    eff["columns"] += [{"key": "SST", "label": "SST", "type": "float", "fill": {"instrument": "water_temp"}, "unit": "°F"},
                       {"key": "Wind", "label": "Wind", "type": "float", "fill": "nmea:wind_true_speed", "unit": "m/s"}]
    rec.cfg.save_tables([eff])
    with pytest.raises(ValueError, match="decimal-number"):
        bad = T.builtin_default("effort")
        bad["columns"].append({"key": "P", "type": "int", "fill": {"instrument": "pressure"}})
        rec.cfg.save_tables([bad])
    with pytest.raises(ValueError, match="hPa or inHg"):
        bad = T.builtin_default("effort")
        bad["columns"].append({"key": "P", "type": "float", "fill": {"instrument": "pressure"}, "unit": "psi"})
        rec.cfg.save_tables([bad])
    feed = lambda s: rec.decoder.feed(nmea.with_checksum(s))       # noqa: E731
    feed("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W")
    feed("IIMTW,15.0,C")
    feed("IIMWV,045,T,20.0,N,A")
    rec.start_survey("I", meta={"platform_type": "Shipboard"})
    cols = {c["key"]: c for c in schema.TABS["effort"]["columns"]}
    assert cols["SST"]["fill"] == {"instrument": "water_temp"} and cols["SST"]["unit"] == "°F"
    r = rec.new_row("effort", {"Effort": "ON"})["row"]
    assert (r["SST"], r["Wind"]) == ("59", "10.3") and V.flags(r["Voice"])["i"] == ["SST", "Wind"]
    r2 = rec.new_row("effort", {"Effort": "ON", "Wind": "7"})["row"]                       # typed: kept
    assert r2["Wind"] == "7" and V.flags(r2["Voice"])["i"] == ["SST"]
    for src in rec.decoder.inst_src.values():                                              # the readings go stale
        for x in src.values():
            x["t"] -= fill.MAX_AGE_S + 5
    r3 = rec.new_row("effort", {"Effort": "ON"})["row"]
    assert r3["SST"] == "" and V.flags(r3["Voice"])["n"] == ["SST", "Wind"]
    r3 = rec.edit("effort", r3["RowID"], {"SST": "60"})["row"]
    assert V.flags(r3["Voice"])["n"] == ["Wind"] and V.flags(r3["Voice"])["i"] == []
    assert V.flagged(r3["Voice"]) == set()                                                 # not voice flags
    # a row for a past time: from the instrument record near its time
    start = parse_time(rec.tables["effort"].rows[0]["DateTime"])
    later = start + timedelta(minutes=15)
    rec.now = lambda: later                                    # the survey has gone on: insert 2 minutes after Start
    t0 = start.timestamp() + 120
    rec.inst_hist = {"water_temp": {"label": "W", "unit": "°C", "points": [(t0 - 100, 10.0), (t0 + 20, 12.0), (t0 + 500, 14.0)]}}
    when = datetime.fromtimestamp(t0, tz=timezone.utc).astimezone().strftime("%H:%M:%S")
    ins = rec.insert_row("effort", r3["RowID"], "time", time_text=when)["row"]
    assert ins["SST"] == "53.6" and "SST from the survey's instrument record" in ins["Notes"]
    assert V.flags(ins["Voice"])["i"] == ["SST"] and V.flags(ins["Voice"])["n"] == ["Wind"]
    assert fill.text(1013.25, "pressure", "inHg") == "29.92" and fill.text(370, "wind_true_dir", "°") == "10"


def test_effort_alt_copy_forward_rules_effort_and_inserted_heading(tmp_path):
    """0.84: Effort has Alt (filled from the default observer altitude, not copied); Template → Tables → Effort: Copy
    forward per column; a rule on Sightings can test @effort, the effort in force; an inserted row gets a heading;
    the Alt column has no Settings choice any more; Other isn't flagged by a check of its own."""
    from spyhop import qc, rules as R, tables as T
    from spyhop.recorder import parse_time
    rec = Recorder(tmp_path)
    d = rec.decoder
    d.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    d.feed(with_checksum("HEHDT,045.0,T"))
    assert "altitude_column" not in rec.cfg.settings and rec.cfg.settings["unit_guess"] is True
    eff = T_builtin("effort", Area=True)
    for c in eff["columns"]:
        if c["key"] == "Area":
            c["copy"] = False
        if c["key"] == "Visibility":
            c["copy"] = True              # its default: not stored
    rec.cfg.save_tables([eff])
    saved = {c["key"]: c for c in rec.cfg.tables[0]["columns"]}
    assert saved["Area"]["copy"] is False and "copy" not in saved["Visibility"]
    assert T.builtin_info("effort")["Area"]["copyable"] and not T.builtin_info("effort")["Effort"]["copyable"]
    rec.cfg.save_settings({"observer_altitude": "12"})
    rec.start_survey("T")
    r1 = rec.new_row("effort", {"Effort": "ON", "Area": "A1", "Visibility": "5 nm", "Altitude": "15"})["row"]
    assert r1["Altitude"] == "15"
    r2 = rec.new_row("effort", {"Effort": "OFF"})["row"]
    assert r2["Area"] == "" and r2["Visibility"] == "5 nm" and r2["Altitude"] == "12"     # Alt: the default, not copied
    # @effort: the effort in force at the sighting
    assert any(c["key"] == "@effort" for c in R.columns("sightings"))
    probs = []
    rule = R.clean_rule({"table": "sightings", "level": "warning", "if": "@effort is ON", "then": "Bearing is not blank"}, 1, probs)
    assert rule and not probs
    t_on = parse_time(r1["DateTime"])
    at = lambda s: (t_on + timedelta(seconds=s)).isoformat()      # noqa: E731
    eff_rows = [{"DateTime": at(0), "Effort": "ON"}, {"DateTime": at(60), "Effort": "OFF"}]
    rows = [{"DateTime": at(30), "Bearing": ""}, {"DateTime": at(90), "Bearing": ""}, {"DateTime": at(-30), "Bearing": ""}]
    counter = R.LinkCounter({"sightings": rows, "effort": eff_rows})
    assert [r for r, _ in R.broken(rule, rows, None, counter)] == [rows[0]]
    # an inserted sighting's heading: the rows it's made from, or the heading at its time
    s1 = rec.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})["row"]
    s2 = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1"})["row"]
    assert s1["VesHdg"] == "45"
    rec.table("sightings").rows[1]["VesHdg"] = "355"
    rec.table("sightings").rows[0]["VesHdg"] = "15"
    ins = rec.insert_row("sightings", s1["RowID"], "average")["row"]
    assert ins["VesHdg"] == "5"                                     # the mean of 15 and 355
    rec.inst_hist = {"heading_true": {"label": "H", "unit": "°", "points": [(t_on.timestamp(), 123.0)]}}
    assert rec.heading_at(t_on + timedelta(seconds=30)) == 123.0 and rec.heading_at(t_on + timedelta(seconds=300)) is None
    # Other: no check of its own
    rec.new_row("sightings", {"Species": "Other", "Count": "1"})
    assert not any("placeholder" in i["message"] for i in qc.run_qc(rec)["issues"])


def test_web_copy_of_a_template_keeps_everything():
    """0.85: a template pulled from the web is kept as a copy (template_to_zip): its identity is kept too (0.75–0.84
    lost it), as are its lists, tables, rules and settings."""
    from spyhop import templates
    raw = (Path(__file__).parent / "data" / "narwc" / "narwc.spyhop-template.zip").read_bytes()
    a = templates.read_template(templates.unzip(raw))
    b = templates.read_template(templates.unzip(templates.template_to_zip(a)))
    assert a["info"]["identity"]["name"] == "narwc" and b["info"]["identity"] == a["info"]["identity"]
    assert b["csv"] == a["csv"] and b["settings"]["settings"] == a["settings"]["settings"]
    assert b["info"]["min_spyhop"] == a["info"]["min_spyhop"]


def test_official_templates_index(tmp_path, monkeypatch):
    """0.85: Template → Current → Official templates reads the spyhop-templates repository's index.json."""
    from spyhop import templates
    assert templates.official_index_url() == "https://raw.githubusercontent.com/hansenjohnson/spyhop-templates/main/index.json"
    (tmp_path / "index.json").write_text(json.dumps({"format": 1, "templates": [
        {"name": "narwc", "version": "3.1", "description": "NARWC", "min_spyhop": "0.96.0", "file": "zips/narwc.spyhop-template.zip"},
        {"name": "later", "version": "1.0", "min_spyhop": "99.0", "file": "zips/later.spyhop-template.zip"},
        {"name": "broken"}]}), encoding="utf-8")
    monkeypatch.setenv("SPYHOP_OFFICIAL_TEMPLATES", (tmp_path / "index.json").as_uri())
    d = templates.official_templates()
    assert [t["name"] for t in d["templates"]] == ["narwc", "later"]
    assert d["templates"][0]["url"].endswith("/zips/narwc.spyhop-template.zip") and not d["templates"][0]["newer_spyhop"]
    assert d["templates"][1]["newer_spyhop"] and d["page"] == "https://github.com/hansenjohnson/spyhop-templates"


def test_backups_to_a_drive_and_pulled_by_a_device(tmp_path):
    """0.86: Settings → Backups. A backup is the open survey as a survey package, saved to a folder (e.g. on an external
    drive), keeping the latest few; without the audio if asked, never the whole-survey recording. A trusted device the
    laptop allows gets /api/backup/info and /api/backup/pull from the viewer port; others get 403. A device that asked
    for backups is approved with them; the settings are this computer's own, never sent to viewers."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import backups, sharing
    from spyhop.server import App
    assert backups.clean_drive({"every_min": 7, "keep": 0, "on": 1}) == {"on": True, "folder": "", "every_min": 15, "keep": 1, "audio": True, "images": True}
    assert backups.clean_pull({"address": "192.168.1.5:8766/", "every_min": 0})["address"] == "http://192.168.1.5:8766"
    assert backups.clean_pull({"every_min": 0})["every_min"] == 0
    a = App(tmp_path / "a")
    rec = a.rec
    _sim_fix(rec)
    rec.start_survey("B", meta={"platform_type": "Shipboard"})
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "2"})
    sv = rec.cfg.survey_dir(rec.survey["prefix"])
    (sv / "audio" / "continuous").mkdir(parents=True, exist_ok=True)
    (sv / "audio" / "continuous" / "c1.flac").write_bytes(b"x" * 10)
    (sv / "audio" / "rec1.flac").write_bytes(b"y" * 10)
    drive = tmp_path / "usb"
    drive.mkdir()
    with pytest.raises(ValueError, match="no folder"):
        rec.cfg.save_settings({"backup_drive": {"on": True, "folder": str(tmp_path / "gone")}})
        asyncio.run(a.backups.backup_to_drive())
    rec.cfg.save_settings({"backup_drive": {"on": True, "folder": str(drive), "keep": 2}})
    for _ in range(3):
        asyncio.run(a.backups.backup_to_drive())
        time.sleep(1.05)
    files = sorted(drive.iterdir())
    assert len(files) == 2 and all(f.name.startswith("B_") and f.name.endswith(".spyhop-survey.zip") for f in files)
    names = zipfile.ZipFile(files[-1]).namelist()
    assert "B/audio/rec1.flac" in names and not any("continuous" in n for n in names) and "B/spyhop-survey.json" in names
    rec.cfg.save_settings({"backup_drive": {"audio": False, "on": True, "folder": str(drive), "keep": 2}})
    p = asyncio.run(a.backups.backup_to_drive())["path"]
    assert not any("/audio/" in n for n in zipfile.ZipFile(p).namelist())
    assert "backup_drive" in sharing.PRIVATE_SETTINGS and "backup_pull" in sharing.PRIVATE_SETTINGS
    assert backups.prune(drive, "B", 1) and len(list(drive.iterdir())) == 1

    va = a.build(viewer=True)

    async def go():
        async with TestClient(TestServer(va)) as dev:
            assert (await dev.get("/api/backup/info")).status == 403
            await dev.post("/viewer/request", json={"name": "Bridge", "purpose": "backup"})
            st = a.sharing.status()
            assert st["pending"][0]["purpose"] == "backup"
            await a.sharing.device_action("approve", st["pending"][0]["id"], "view", "Bridge")
            d = a.sharing.status()["devices"][0]
            assert d["backup"] is True and d["access"] == "view"
            info = await (await dev.get("/api/backup/info")).json()
            assert info["survey"] == "B" and info["stamp"]
            r = await dev.get("/api/backup/pull?audio=0")
            assert r.status == 200 and (await r.read()).startswith(b"PK") and d["id"] in a.backups.pulls
            assert (await (await dev.get("/viewer/access")).json())["backup"] is True
            boot = await (await dev.get("/api/bootstrap")).json()
            assert boot["device"]["backup"] is True and "backup_drive" not in boot["config"]["settings"]
            await a.sharing.device_action("set", d["id"], backup=False)
            assert (await dev.get("/api/backup/pull")).status == 403
            assert (await dev.post("/api/backups/drive-now", json={})).status == 403        # the laptop's own
        async with TestClient(TestServer(va)) as other:
            assert (await other.get("/api/backup/pull")).status == 403
    asyncio.run(go())


def test_refs_veshdg_yesno_merged_and_codes(tmp_path):
    """0.88: references and units blank until a value; VesHdg only in Sightings and Effort (hidden by default);
    a template's yes/no columns hold yes/no; the merged CSV has no survey notes or station position; Entries without
    a code; no duplicate check for events."""
    from spyhop import tables as T, qc
    r = Recorder(tmp_path)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.cfg.save_tables([T.preset("drones"), T.preset("photos")])
    r.start_survey("T88", {"platform_type": "Shipboard", "survey_notes": "A calm day.\nTwo lines.",
                           "platform_lat": "41.5", "platform_lon": "-70.1"})
    # refs and units
    s = r.new_row("sightings", {"Species": "Humpback whale", "Count": "1"})["row"]
    assert s["BrgRef"] == "" and s["DistUnit"] == "" and s["AnHeadRef"] == ""
    s = r.edit("sightings", s["RowID"], {"Bearing": "30", "Distance": "2"})["row"]
    assert s["BrgRef"] == r.cfg.settings.get("bearing_reference", "M") and s["DistUnit"] == "nm"
    s = r.edit("sightings", s["RowID"], {"AnHead": "90"})["row"]
    assert s["AnHeadRef"] == r.cfg.settings.get("bearing_reference", "M")
    e = r.new_row("effort", {"Effort": "ON", "Glare": "None"})["row"]
    assert e["GlareRef"] == "NA" and e["VesHdg"] == "45"            # 0.94: Glare None → Gref NA
    # VesHdg
    for tab in ("sightings", "effort"):
        c = schema.column(tab, "VesHdg")
        assert c and c["hidden_by_default"] and not c["hidden"]
    for tab in ("drones", "photos"):
        assert schema.column(tab, "VesHdg") is None
    # yes/no
    d = r.new_row("drones", {})["row"]
    assert d["Calibration"] == "no"
    d = r.edit("drones", d["RowID"], {"Calibration": "x"})["row"]
    assert d["Calibration"] == "yes"
    assert r.new_row("sightings", {"Species": "Fin whale"})["row"]["Map"] == "1"       # the built-in Map stays 1/0
    # merged CSV
    hdr, _ = r.merged_rows()
    # (0.89: PlatformLat/PlatformLon are the vessel's position on each row; the station position isn't there)
    assert "SurveyNotes" not in hdr and hdr.count("PlatformLat") == 1 and hdr.count("VesHdg") == 1
    # 0.122: no "Entries without a code" check (a catalog's whale IDs have no codes)
    o = r.new_row("sightings", {"Species": "Other", "Count": "1", "Behaviors": "Travel; Other"})["row"]
    assert not [i for i in qc.run_qc(r)["issues"] if i["check"] == "Entries without a code"]
    # no duplicate check for events
    p1 = r.new_row("photos", {"SigNo": s["SightNo"], "Camera": "Camera 1"})["row"]
    r.new_row("photos", {"SigNo": s["SightNo"], "Camera": "Camera 1"})
    assert not [i for i in qc.run_qc(r)["issues"] if i["check"] == "No duplicate records" and i["tab"] in ("events", "photos")]
    assert p1


def test_crew_shown_fieldid_and_position_at(tmp_path):
    """0.89: the Crew list (was observers) and Shown on events, crew and reticles; a FieldID shared by a sighting and
    its resights; Merged CSV file, resights combined; a calculated platform position at another column's time;
    PlatformLat/PlatformLon."""
    from datetime import datetime, timedelta
    from spyhop import tables as T
    from spyhop.config import DEFAULT_LISTS, LIST_COLUMNS
    assert "crew" in DEFAULT_LISTS and "observers" not in DEFAULT_LISTS and schema.column("sightings", "Observer")["list"] == "crew"
    for k in ("event_types", "crew", "reticles"):
        assert "shown" in DEFAULT_LISTS[k][0] and "shown" in LIST_COLUMNS[k]
    r = Recorder(tmp_path)
    rows = [dict(x) for x in r.cfg.lists["crew"]]
    rows[0]["shown"] = "no"
    r.cfg.save_list("crew", rows)
    assert r.cfg.lists["crew"][0]["shown"] == "no" and r.cfg.lists["crew"][1]["shown"] == "yes"
    drones = T.preset("drones")
    drones["columns"].append({"key": "LaunchLat", "label": "Launch lat", "type": "derived", "derive": {"position_at": ["Launch", "lat"]}})
    drones["columns"].append({"key": "LaunchLon", "label": "Launch lon", "type": "derived", "derive": {"position_at": ["Launch", "lon"]}})
    r.cfg.save_tables([drones])
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.start_survey("T89")
    assert schema.column("drones", "LaunchLat")["type"] == "lat" and schema.column("sightings", "PlatformLat")
    assert schema.TRACK_COLUMNS[1:3] == ["PlatformLat", "PlatformLon"]
    # FieldID: typed on a resight, it goes to its first sighting and the other resights (one undo step)
    s1 = r.new_row("sightings", {"Species": "Humpback whale", "Count": "2", "NumConf": "Estimated"})["row"]
    s2 = r.new_row("sightings", {"Species": "Humpback whale", "Count": "3", "NumConf": "Exact", "ResightOf": s1["SightNo"]})["row"]
    s3 = r.new_row("sightings", {"Species": "Humpback whale", "Count": "1", "ResightOf": s1["SightNo"]})["row"]
    r.edit("sightings", s2["RowID"], {"FieldID": "HW-7"})
    fid = {x["RowID"]: x["FieldID"] for x in r.tables["sightings"].rows}
    assert fid[s1["RowID"]] == fid[s2["RowID"]] == fid[s3["RowID"]] == "HW-7"
    r.undo("sightings")
    assert all(x["FieldID"] == "" for x in r.tables["sightings"].rows)
    s4 = r.new_row("sightings", {"Species": "Fin whale", "Count": "1", "FieldID": "FW-1"})["row"]
    r.edit("sightings", s4["RowID"], {"ResightOf": s1["SightNo"]})          # joins a group with no FieldID: shares its own
    assert {x["FieldID"] for x in r.tables["sightings"].rows} == {"FW-1"}
    # Merged CSV file, resights combined: one Sighting record per group
    hdr, out = r.merged_rows(combined=True)
    sig = [x for x in out if x["Record"] == "Sighting"]
    assert len(sig) == 1 and sig[0]["SightNo"] == s1["SightNo"] and sig[0]["Count"] == "3" and "Resights" in hdr
    assert sig[0]["Resights"] == "; ".join([s2["SightNo"], s3["SightNo"], s4["SightNo"]])
    assert len([x for x in r.merged_rows()[1] if x["Record"] == "Sighting"]) == 4
    # a position at a time: from the trackline
    t0 = datetime(2026, 11, 4, 12, 0, tzinfo=__import__("datetime").timezone.utc)
    r.track.points.clear()
    for sec, lat in ((0, 41.9), (100, 42.0)):
        r.track.points.append({"DateTime": (t0 + timedelta(seconds=sec)).isoformat(), "PlatformLat": str(lat), "PlatformLon": "-70.3",
                               "SOG": "", "COG": "", "Effort": ""})
    d = r.new_row("drones", {"Launch": (t0 + timedelta(seconds=50)).isoformat(), "Aircraft": "Other"})["row"]
    d = r.tables["drones"].get(d["RowID"])
    assert d["LaunchLat"] == "41.950000" and d["LaunchLon"] == "-70.300000"
    r.edit("drones", d["RowID"], {"Launch": (t0 + timedelta(seconds=500)).isoformat()})    # far from the track: blank
    assert r.tables["drones"].get(d["RowID"])["LaunchLat"] == ""


def test_effno_and_cog_heading_warning(tmp_path):
    """0.90: Effort rows numbered EffNo (no effort segment); the template's tables have no number prefix; on a
    shipboard survey, a relative bearing with no heading sensor (the GPS course stands in) is warned about."""
    from spyhop import tables as T, qc
    assert schema.TABS["effort"]["seq"] == "EffNo" and schema.column("effort", "Segment") is None
    r = Recorder(tmp_path)
    r.cfg.save_tables([{**T.preset("drones"), "number": {"column": "Flight", "prefix": ""}}])      # 0.94: none
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,0.4,045.0,041126,14.5,W"))
    r.start_survey("T90", {"platform_type": "Shipboard"})
    assert not schema.TABS["drones"]["prefix"]
    assert [x["EffNo"] for x in r.tables["effort"].rows] == ["1"]
    r.new_row("effort", {"Effort": "ON"})
    assert [x["EffNo"] for x in r.tables["effort"].rows] == ["1", "2"]
    d = r.new_row("drones", {"Aircraft": "Other"})["row"]
    assert d["Flight"] == "1"
    # a relative bearing, no heading sensor: a warning as it's typed, and in the Error check
    out = r.new_row("sightings", {"Species": "Fin whale", "Count": "1"})
    s = out["row"]
    res = r.edit("sightings", s["RowID"], {"Bearing": "30", "BrgRef": "R", "Distance": "1"})
    assert any("GPS course over ground" in w for w in res.get("warnings", [])), res
    hits = [i for i in qc.run_qc(r)["issues"] if i["check"] == "Relative bearings and the GPS course"]
    assert hits and hits[0]["row_id"] == s["RowID"] and hits[0]["level"] == "warning"
    # a true bearing, or a heading sensor: no warning
    r.edit("sightings", s["RowID"], {"BrgRef": "T"})
    assert not [i for i in qc.run_qc(r)["issues"] if i["check"] == "Relative bearings and the GPS course"]
    r.edit("sightings", s["RowID"], {"BrgRef": "R"})
    r.decoder.feed(with_checksum("HEHDT,047.0,T"))
    assert r.heading_from_sensor(None)
    import time as _t
    r.inst_hist["heading_true"] = {"label": "Heading", "unit": "°T", "points": [(_t.time(), 47.0)]}
    assert r.cog_heading_warning(r.tables["sightings"].get(s["RowID"])) is None


def test_events_on_the_map_and_template_lock(tmp_path):
    """0.92: an event table's Map column (included by default, its value for new rows, Map from: the platform position
    or the table's own latitude / longitude); the Log and the exports follow it (no fallback position); Gref isn't
    filled in; the template is locked while a survey is open, not only while it's active."""
    import asyncio
    from spyhop import tables as T
    from spyhop.server import App
    a = App(tmp_path)
    r = a.rec
    ac = T.preset("acoustics")
    ac["map"] = {"column": True, "default": "0", "lat": "DepLat", "lon": "DepLon"}     # 0.93: lat/lon ignored
    other = T.preset("other_events") if "other_events" in T.PRESETS else None
    drones = T.preset("drones")
    drones["map"] = {"column": False}
    tabs, probs = T.clean({"tables": [ac, drones] + ([other] if other else [])})
    assert not probs, probs
    assert tabs[0]["map"] == {"column": True, "default": "0"}
    assert tabs[1]["map"]["column"] is False
    # the platform position when the table doesn't record it
    nopos = dict(T.preset("casts"), standard={"time": True, "position": False, "notes": True})
    assert any("doesn't record" in p for p in T.clean({"tables": [nopos]})[1])
    # a table that isn't events has no map settings
    plain = {k: v for k, v in T.preset("casts").items() if k != "event"}
    assert "map" not in T.clean({"tables": [plain]})[0][0]
    r.cfg.save_tables(tabs)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.start_survey("T92", {"platform_type": "Shipboard"})
    assert schema.column("acoustics", "Map")["default"] == "0" and schema.column("drones", "Map") is None
    assert schema.MARKER_POS["acoustics"] == [("PlatformLat", "PlatformLon")] and "drones" not in schema.MARKER_POS
    d1 = r.new_row("acoustics", {"Recorder": "A"})["row"]
    assert d1["Map"] == "0"
    r.edit("acoustics", d1["RowID"], {"Map": "1"})
    r.edit("acoustics", d1["RowID"], {"PlatformLat": "", "PlatformLon": ""})          # no position: not drawn
    d2 = r.new_row("acoustics", {"Recorder": "B", "DepLat": "41.5", "DepLon": "-70.5", "Map": "1"})["row"]
    r.new_row("drones", {"Aircraft": "Other"})
    log = {x["SrcRowID"]: x for x in r.tables["events"].rows}
    assert log[d1["RowID"]]["Map"] == "1" and "MapLat" not in log[d1["RowID"]]
    dr = next(x for x in r.tables["events"].rows if x["SrcTab"] == "drones")
    assert dr["Map"] == "0"
    gj = r.geojson([])
    evs = [f for f in gj["features"] if f["properties"].get("layer") == "events"]
    assert len(evs) == 1 and evs[0]["geometry"]["coordinates"] == [-70.333333, 41.9]          # the platform position
    assert "Acoustic drifter" in r.gpx([]) and r.gpx([]).count("<wpt") == 1
    # Gref: not filled in (0.92)
    e = r.new_row("effort", {"Effort": "ON", "Glare": "Moderate"})["row"]
    e = r.edit("effort", e["RowID"], {"GlareStart": "100", "GlareEnd": "140"})["row"]
    assert e["GlareRef"] == ""
    # the template is locked while the survey is open, active or ended

    class Req:
        def __init__(self, body): self.body = body
        can_read_body = True
        async def json(self): return self.body
    for rq in (lambda: a.save_tables(Req({"tables": tabs})), lambda: a.save_list(Req({"list": "species", "rows": [{"name": "X"}]}))):
        with pytest.raises(ValueErrorMsg, match="locked while a survey is open"):
            asyncio.run(rq())
    r.end_survey()
    with pytest.raises(ValueErrorMsg, match=r"close the survey \(Survey → Close Survey…\)"):
        asyncio.run(a.save_tables(Req({"tables": tabs})))
    r.close_survey()
    asyncio.run(a.save_tables(Req({"tables": tabs})))


def test_row_identifiers(tmp_path):
    """0.94: a table's rows are No 1, 2, 3… (typed ones like 1B allowed), shown with the table's prefix (its key and _
    unless set; any characters but spaces ; , #) outside the table: the Log, labels, the overlay, typed links."""
    from spyhop import tables as T, qc
    from spyhop.server import App
    r = App(tmp_path).rec
    dr, blow = T.preset("drones"), T.preset("blow")
    assert dr["number"] == {"column": "No"} and T.preset("other_events")["number"] == {"column": "No", "prefix": "event_"}
    assert any("prefix" in p for p in T.clean({"tables": [dict(dr, number={"column": "No", "prefix": "a b"})]})[1])
    assert not T.clean({"tables": [dict(dr, number={"column": "No", "prefix": "UAS-flight.2026_"})]})[1]
    tabs, probs = T.clean({"tables": [dr, blow]})
    assert not probs, probs
    assert tabs[0]["number"] == {"column": "No", "prefix": "drones_"}
    r.cfg.save_tables(tabs)
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.start_survey("T94", {"platform_type": "Shipboard"})
    assert schema.TABS["drones"]["prefix"] == "drones_" and "prefix" not in schema.column("drones", "No")
    d = r.new_row("drones", {"Aircraft": "Other"})["row"]
    assert d["No"] == "1"                                        # plain in the table
    ev = next(x for x in r.tables["events"].rows if x["SrcTab"] == "drones")
    assert ev["EventNo"] == "drones_1"                           # with the prefix outside it
    b = r.new_row("blow", {})["row"]
    b = r.edit("blow", b["RowID"], {"Flight": "drones_1"})["row"]       # a typed drones_1 links Drones' 1
    assert b["Flight"] == "1"
    assert "Drone flight drones_1" in r.gpx([])
    # typed identifiers: 1B, 2P…; new rows count on from the highest number
    r.edit("drones", d["RowID"], {"No": "1B"})
    d2 = r.new_row("drones", {"Aircraft": "Other"})["row"]
    assert d2["No"] == "2"
    r.edit("drones", d2["RowID"], {"No": "2P"})
    assert r.new_row("drones", {"Aircraft": "Other"})["row"]["No"] == "3"
    with pytest.raises(ValueErrorMsg, match="without spaces"):
        r.edit("drones", d2["RowID"], {"No": "2 P"})
    b = r.edit("blow", b["RowID"], {"Flight": "drones_2P"})["row"]
    assert b["Flight"] == "2P" and not r.parse_value("blow", "Flight", "2P", b)[1]      # found: no warning
    issues = [i for i in qc.run_qc(r)["issues"] if i["tab"] == "drones" and i["check"] in ("Unique numbers", "Valid numbers")]
    assert not issues, issues
    r.edit("drones", d2["RowID"], {"No": "1B"})
    assert any(i["check"] == "Unique numbers" and "1B" in i["message"] for i in qc.run_qc(r)["issues"])


def test_na_in_every_cell(tmp_path):
    """0.94: NA is allowed in every cell a person fills in (whatever its list), and everything downstream copes:
    sighting positions, the Error check, the exports, the NARWC check. Glare None → Gref NA too."""
    from spyhop import tables as T, narwc, qc
    from spyhop.recorder import NO_NA_TYPES, NO_NA_KEYS
    r = Recorder(tmp_path)
    r.cfg.save_tables([T.preset("drones"), T.preset("blow"), T.preset("acoustics")])
    r.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    r.start_survey("NA", {"platform_type": "Shipboard"})
    r.new_row("effort", {"Effort": "ON"})
    r.new_row("sightings", {"Species": "Humpback whale", "Bearing": "10", "Distance": "1"})
    for k in schema.CUSTOM:
        r.new_row(k, {})
    for tab in ("sightings", "effort", *schema.CUSTOM):
        row = r.tables[tab].rows[-1]
        for c in schema.TABS[tab]["columns"]:
            if c.get("readonly") or c["type"] in NO_NA_TYPES or c["key"] in NO_NA_KEYS or c["key"] == "Glare":
                continue
            if tab == "effort" and c["key"] in ("GlareStart", "GlareEnd", "GlareRef"):
                continue
            res = r.edit(tab, row["RowID"], {c["key"]: "na"})
            assert res["row"][c["key"]] == "NA", (tab, c["key"], res["row"][c["key"]])
    e = r.tables["effort"].rows[-1]
    e = r.edit("effort", e["RowID"], {"Glare": "None"})["row"]
    assert (e["GlareStart"], e["GlareEnd"], e["GlareRef"]) == ("NA", "NA", "NA")
    e = r.edit("effort", e["RowID"], {"Glare": "NA"})["row"]
    assert e["Glare"] == "NA"
    sp = r.edit("effort", e["RowID"], {"Glare": "Severe"}) if "Severe" in (r.list_values("glare") or []) else None
    if sp:
        assert sp["row"]["GlareRef"] == ""
    res = qc.run_qc(r)
    na = [i for i in res["issues"] if "“NA”" in i.get("message", "") or "'NA'" in i.get("message", "")]
    assert not na, na[:3]
    r.export()
    r.export(["merged", "merged_combined", "events", "gpx", "geojson"])
    narwc.check(r.cfg.survey_dir(r.survey["prefix"]))


def test_hidden_by_default_and_folders(tmp_path):
    """0.97: Template → Tables' Hidden (built-in and own columns); each computer keeps only its changes from it;
    waypoints in waypoints/; nothing exported or logged with no survey open."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import tables as T
    from spyhop.server import App, clean_column_layout
    rec = Recorder(tmp_path / "a")
    sight = T.builtin_default("sightings")
    for c in sight["columns"]:
        if c["key"] == "Notes":
            c["hidden_by_default"] = True
        if c["key"] == "Count":
            c["hidden_by_default"] = False                    # the default already: not stored
    sight["columns"].append({"key": "Quality", "label": "Quality", "type": "text", "hidden_by_default": True})
    drones = T.preset("drones")
    drones["columns"][0]["hidden_by_default"] = True
    rec.cfg.save_tables([sight, drones])
    rec.sync_tables()
    saved = {c["key"]: c for c in T.builtin_items(rec.cfg.tables)["sightings"]["columns"]}
    assert saved["Notes"]["hidden_by_default"] is True and "hidden_by_default" not in saved["Count"]
    assert saved["Quality"]["hidden_by_default"] is True
    cols = {c["key"]: c for c in schema.TABS["sightings"]["columns"]}
    assert cols["Notes"].get("hidden_by_default") and cols["Quality"].get("hidden_by_default") and not cols["Count"].get("hidden_by_default")
    dk = drones["columns"][0]["key"]
    assert next(c for c in schema.TABS["drones"]["columns"] if c["key"] == dk).get("hidden_by_default")
    assert T.builtin_info("sightings")["Notes"]["hidden"] is False
    # this computer's layout: hidden (also hidden here) and shown (shown here though the template hides it)
    got = clean_column_layout({"sightings": {"hidden": ["Species"], "shown": ["Notes", "Species", "Nope"]}})
    assert got["sightings"]["hidden"] == ["Species"] and got["sightings"]["shown"] == ["Notes"]
    # no survey: no exports folder, no raw log, no plan GPX route, no summary PDF
    assert rec.cfg.export_dir is None and rec.cfg.nmea_log_dir is None
    a = App(tmp_path / "b")

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            r = await (await c.post("/api/summary/pdf", json={"html": "<!DOCTYPE html><p>x"})).json()
            assert not r["ok"] and "Open a survey" in r["error"]
            r = await (await c.post("/api/open", json={"what": "exports"})).json()
            assert not r["ok"] and "Unknown target" in r["error"]      # 0.117: no exports folder to open
            assert (await c.get("/api/download/x.csv")).status == 404
    asyncio.run(go())
    assert not any((tmp_path / "b" / "data").iterdir()) and (tmp_path / "b" / "waypoints").is_dir()


def test_standard_columns_hidden_and_save_a_copy_as(tmp_path, monkeypatch):
    """A custom table's standard columns hidden with Hidden (the position by default); Save a copy as… with the
    computer's own Save dialog; the GPS simulator is never in use until ticked (it would record pretend positions)."""
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop import tables as T, server as srv
    from spyhop.config import DEFAULT_SETTINGS
    assert not any(x["enabled"] for x in DEFAULT_SETTINGS["nmea_sources"] if x["type"] == "sim")
    rec = Recorder(tmp_path / "a")
    # standard columns: PlatformLat/Lon hidden unless told otherwise; Time and Notes can be hidden too
    d1 = T.preset("drones")
    d2 = T.preset("photos"); d2["standard"]["hidden"] = ["Notes", "DateTime", "Nope"]
    rec.cfg.save_tables([d1, d2])
    rec.sync_tables()
    by = {t["key"]: t for t in rec.cfg.tables}
    assert by["drones"]["standard"]["hidden"] == ["PlatformLat", "PlatformLon"] and "position_hidden" not in by["drones"]["standard"]
    assert by["photos"]["standard"]["hidden"] == ["DateTime", "Notes"]
    hid = lambda tab: [c["key"] for c in schema.TABS[tab]["columns"] if c.get("hidden_by_default")]
    assert {"PlatformLat", "PlatformLon"} <= set(hid("drones")) and "Notes" not in hid("drones")
    assert {"DateTime", "Notes"} <= set(hid("photos")) and "PlatformLat" not in hid("photos")
    # Save a copy as…
    a = srv.App(tmp_path / "b")
    a.rec.start_survey("S98")
    src = a.rec.cfg.export_dir / "S98_x.csv"
    src.write_text("a\n")
    out = tmp_path / "elsewhere"
    out.mkdir()
    seen = {}

    def fake(start, name, prompt="Save a copy as"):
        seen.update(start=start, name=name)
        return str(out / name) if name != "S98_x.csv" or not seen.get("cancel") else None
    monkeypatch.setattr(srv, "choose_save_dialog", fake)

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            assert not src.exists()                              # 0.117: leftovers are cleared at startup
            src.write_text("a\n")
            r = await (await c.post("/api/save-as", json={"name": "S98_x.csv"})).json()
            assert r["ok"] and r["path"] == str(out / "S98_x.csv") and (out / "S98_x.csv").read_text() == "a\n"
            assert seen["name"] == "S98_x.csv" and a.rec.cfg.settings["last_save_folder"] == str(out)
            assert not src.exists()                              # 0.117: saved, so no copy is kept
            src.write_text("a\n")
            seen["cancel"] = True
            r = await (await c.post("/api/save-as", json={"name": "S98_x.csv"})).json()
            assert r["ok"] and r["path"] is None and seen["start"] == str(out)
            assert not src.exists()                              # cancelled: removed too
            src.write_text("a\n")
            r = await (await c.post("/api/save-as", json={"name": "../spyhop-local.json"})).json()
            assert not r["ok"]
            # no Save dialog on this computer: an error the page shows before downloading the copy instead
            monkeypatch.setattr(srv, "choose_save_dialog", lambda *a, **k: (_ for _ in ()).throw(srv.ValueErrorMsg("Couldn't show a Save dialog")))
            r = await (await c.post("/api/save-as", json={"name": "S98_x.csv"})).json()
            assert not r["ok"] and "Save dialog" in r["error"]
    asyncio.run(go())
    # never for another device, not even with full access (it would open a dialog on the logging computer)
    from spyhop import sharing
    assert not any(sharing.allows(acc, ("POST", "/api/save-as"), None) for acc in ("view", "events", "full"))


def test_viewer_errors_go_to_the_laptops_log(tmp_path, caplog):
    """0.106: a phone or tablet sends its page errors and blocked changes to the laptop's log (named; 20 a minute)."""
    import asyncio
    import logging
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    a = App(tmp_path)

    async def go():
        async with TestClient(TestServer(a.build(viewer=True))) as v:
            for i in range(25):
                r = await v.post("/api/client-log", json={"errors": [{"message": f"boom {i}"}], "perf": "x"},
                                 headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"})
                assert (await r.json())["ok"]
    with caplog.at_level(logging.INFO, logger="spyhop"):
        asyncio.run(go())
    lines = [r.getMessage() for r in caplog.records if r.name == "spyhop.viewer"]
    assert len(lines) == 20 and "viewer (Safari on iPhone, 127.0.0.1): boom 0" in lines[0]
    assert not any("window perf" in r.getMessage() for r in caplog.records)


def test_audio_table_columns(tmp_path):
    """0.114: the Audio table has no Alt; Len and For are headed Duration (s) and Table (the CSV keeps their keys)."""
    cols = {c["key"]: c["label"] for c in schema.TABS["recordings"]["columns"]}
    assert "Alt" not in cols and cols["Len"] == "Duration (s)" and cols["For"] == "Table"
    r = Recorder(tmp_path)
    r.start_survey("A", meta={"platform_type": "Shipboard"})
    assert "Alt" not in r.tables["recordings"].header and "Len" in r.tables["recordings"].header
