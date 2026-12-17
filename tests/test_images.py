"""0.101: Images — photos and image files, one row each in the Images table (spyhop/images.py)."""
import asyncio
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer

from spyhop import images, qc, rules, schema
from spyhop.nmea import with_checksum
from spyhop.recorder import Recorder, ValueErrorMsg

DATA = Path(__file__).parent / "data"
JPEG = (DATA / "image_plain.jpg").read_bytes()
EXIF_JPEG = (DATA / "image_exif.jpg").read_bytes()


def _fix(rec):
    rec.decoder.feed(with_checksum("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))


@pytest.fixture
def rec(tmp_path):
    r = Recorder(tmp_path)
    _fix(r)
    r.cfg.save_settings({"images": True})
    r.start_survey("Img", meta={"platform_type": "Shipboard"})
    return r


def _add(rec, **meta):
    meta.setdefault("from_camera", True)
    return images.add(rec, meta, JPEG, JPEG)


def test_add_writes_files_and_a_row(rec):
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "2"})["row"]
    res = _add(rec, caption="Dorsal fin", link_tab="sightings", link_row=s["RowID"], client_id="c1", width=640, height=480)
    r = res["row"]
    d = images.folder(rec)
    assert r["ImageNo"] == "1" and r["File"].startswith("Img_image001_") and (d / r["File"]).read_bytes() == JPEG
    assert (d / "thumbs" / images.thumb_name(r["File"])).is_file() and (d / (r["File"][:-4] + ".json")).is_file()
    assert not list(d.rglob("*.tmp"))
    assert r["Caption"] == "Dorsal fin" and r["Width"] == "640" and r["TimeFrom"] == "laptop"
    assert r["PlatformLat"].startswith("41.9") and r["Row"] == "Sighting 1" and r["Sighting"] == "Sighting 1" and r["Status"] == "ok"
    # a retry of the same image: the same row, nothing new
    again = _add(rec, client_id="c1")
    assert again["repeat"] and again["row"]["RowID"] == r["RowID"] and len(rec.tables["images"].rows) == 1
    assert (rec.cfg.survey_dir(rec.survey["prefix"]) / "Img_images.csv").is_file()


def test_refusals(rec, tmp_path):
    with pytest.raises(ValueErrorMsg, match="JPEG"):
        images.add(rec, {}, b"GIF89a....", JPEG)
    with pytest.raises(ValueErrorMsg, match="larger"):
        images.add(rec, {}, JPEG[:3] + b"0" * (images.MAX_BYTES + 1), JPEG)
    rec.cfg.save_settings({"images": False})
    with pytest.raises(ValueErrorMsg, match="Images are off"):
        _add(rec)
    rec.cfg.save_settings({"images": True})
    rec.end_survey()
    with pytest.raises(ValueErrorMsg, match="ended"):
        _add(rec)
    r2 = Recorder(tmp_path / "b")
    r2.cfg.save_settings({"images": True})
    with pytest.raises(ValueErrorMsg):
        _add(r2)


def test_times_from_the_device_and_from_exif(rec):
    now = rec.now()
    late = _add(rec, taken_at=(now - timedelta(minutes=10)).timestamp() * 1000, sent_at=now.timestamp() * 1000)["row"]
    assert late["TimeFrom"] == "device"
    assert abs((datetime.fromisoformat(late["DateTime"]) - (now - timedelta(minutes=10))).total_seconds()) < 5
    # a device whose clock is 1 h fast: corrected by sent_at
    fast = _add(rec, taken_at=(now + timedelta(minutes=50)).timestamp() * 1000, sent_at=(now + timedelta(hours=1)).timestamp() * 1000)["row"]
    assert abs((datetime.fromisoformat(fast["DateTime"]) - (now - timedelta(minutes=10))).total_seconds()) < 5
    exif = {"DateTimeOriginal": "2026:11:04 08:05:00", "OffsetTimeOriginal": "-04:00", "Make": "TestCam", "Model": "Model 1",
            "GPSLatitude": 41.9, "GPSLongitude": -70.3}
    f = images.add(rec, {"from_camera": False, "exif": exif, "orig_name": "IMG_1.JPG"}, EXIF_JPEG, JPEG)["row"]
    assert f["TimeFrom"] == "exif" and datetime.fromisoformat(f["DateTime"]).astimezone(timezone.utc).hour == 12
    assert f["Camera"] == "TestCam Model 1" and f["CaptureTime"] == "2026-11-04 08:05:00 -04:00" and f["OrigName"] == "IMG_1.JPG"
    nod = images.add(rec, {"from_camera": False, "file_time": now.timestamp() * 1000}, JPEG, JPEG)["row"]
    assert nod["TimeFrom"] == "file" and nod["Status"] == "time from file date"
    checks = {(x["check"], x["level"]) for x in qc.run_qc(rec)["issues"] if x["tab"] == "images"}
    assert ("Image times", "warning") in checks


def test_files_follow_the_table_and_links_follow_the_rows(rec):
    s = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    r = _add(rec, link_tab="sightings", link_row=s["RowID"])["row"]
    d = images.folder(rec)
    rec.delete("images", r["RowID"])
    assert not (d / r["File"]).exists() and (d / "deleted" / r["File"]).is_file() and (d / "deleted" / "thumbs" / images.thumb_name(r["File"])).is_file()
    rec.undo("images")
    assert (d / r["File"]).is_file() and not (d / "deleted" / r["File"]).exists()
    rec.redo("images")
    assert (d / "deleted" / r["File"]).is_file()
    rec.undo("images")
    # the linked row deleted: no row; back: ok
    rec.delete("sightings", s["RowID"])
    assert rec.tables["images"].rows[0]["Status"] == "no row"
    issues = [x for x in qc.run_qc(rec)["issues"] if x["check"] == "Image rows"]
    assert issues and issues[0]["level"] == "info"
    rec.undo("sightings")
    assert rec.tables["images"].rows[0]["Status"] == "ok" and rec.tables["images"].rows[0]["Row"] == "Sighting 1"
    # a missing file is an error
    (d / r["File"]).unlink()
    assert any(x["check"] == "Image files" and x["level"] == "error" for x in qc.run_qc(rec)["issues"])


def test_relink_rules_count_export_and_package(rec):
    s1 = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    s2 = rec.new_row("sightings", {"Species": "Sei whale"})["row"]
    r = _add(rec, link_tab="sightings", link_row=s1["RowID"])["row"]
    images.relink(rec, r["RowID"], "sightings", s2["RowID"])
    assert rec.tables["images"].rows[0]["Row"] == "Sighting 2"
    with pytest.raises(ValueErrorMsg):
        images.relink(rec, r["RowID"], "sightings", "nope")
    assert "images" in rules.linking("sightings")
    c = rules.LinkCounter({"images": rec.tables["images"].rows, "sightings": rec.tables["sightings"].rows}, False)
    assert c.count("sightings", s2, "images") == 1 and c.count("sightings", s1, "images") == 0
    _add(rec)
    rec.delete("images", rec.tables["images"].rows[1]["RowID"])
    out = rec.export(["images", "csv"])
    names = zipfile.ZipFile(out).namelist()
    assert any("/images/" in n and n.endswith(".jpg") for n in names) and not any("deleted" in n or "thumbs" in n for n in names)
    assert any(n.endswith("_images.csv") for n in names)
    p = rec.save_package()
    pn = zipfile.ZipFile(p).namelist()
    assert any("/images/" in n and n.endswith(".jpg") for n in pn) and not any("/deleted/" in n for n in pn)
    p2 = rec.save_package(images=False, name="small")
    assert not any("/images/" in n for n in zipfile.ZipFile(p2).namelist())


def test_routes_and_device_access(tmp_path):
    from spyhop.server import App
    a = App(tmp_path / "a")
    rec = a.rec
    _fix(rec)
    rec.cfg.save_settings({"images": True})
    rec.start_survey("R", meta={"platform_type": "Shipboard"})
    s = rec.new_row("sightings", {"Species": "Fin whale"})["row"]

    def form(meta):
        fd = FormData()
        fd.add_field("meta", json.dumps(meta), content_type="application/json")
        fd.add_field("image", JPEG, filename="image.jpg", content_type="image/jpeg")
        fd.add_field("thumb", JPEG, filename="thumb.jpg", content_type="image/jpeg")
        return fd

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            res = await (await c.post("/api/images/add", data=form({"from_camera": True, "client_id": "x", "link_tab": "sightings", "link_row": s["RowID"]}))).json()
            assert res["ok"] and res["row"]["Row"] == "Sighting 1"
            name = res["row"]["File"]
            assert (await (await c.get(f"/api/images/file/{name}")).read()) == JPEG
            assert (await c.get(f"/api/images/thumb/{name}")).status == 200
            assert (await c.get("/api/images/file/..%2Fsecret.jpg")).status == 404
            r = await (await c.post("/api/tab/images/add", json={})).json()
            assert not r["ok"] and "photo" in r["error"]
            st = await (await c.get("/api/images/status")).json()
            assert st["count"] == 1 and st["bytes"] > 0
        va = a.build(viewer=True)
        async with TestClient(TestServer(va)) as dev:
            assert (await dev.post("/api/images/add", data=form({"from_camera": True}))).status == 403
            assert (await dev.get(f"/api/images/thumb/{name}")).status in (200, 403)
            await dev.post("/viewer/request", json={"name": "Phone"})
            st = a.sharing.status()
            await a.sharing.device_action("approve", st["pending"][0]["id"], "events", "Phone")
            assert (await dev.get(f"/api/images/thumb/{name}")).status == 200
            r = await (await dev.post("/api/images/add", data=form({"from_camera": True, "link_tab": "sightings", "link_row": s["RowID"]}))).json()
            assert not r["ok"] and "can't add images to Sightings" in r["error"]
            r = await (await dev.post("/api/images/add", data=form({"from_camera": True, "client_id": "p1"}))).json()
            assert r["ok"] and r["row"]["Device"] == "Phone"
            assert (await dev.get("/api/images/status")).status == 403
    asyncio.run(go())
    assert len(rec.tables["images"].rows) == 2
    assert "images" in schema.TABS and schema.TABS["images"]["title"] == "Images"


def test_taken_by_and_the_phones_own_clock_as_camera_time(rec):
    """0.113: Taken by from the add-an-image box; a photo taken in the page without an EXIF time gets the phone's
    own clock (and time zone) as its Camera time, so a phone clock that's off shows in the Error check."""
    rec.cfg.save_list("crew", [{"name": "HJ", "full_name": "Hansen Johnson"}, {"name": "AB"}])
    now = rec.now()
    r = _add(rec, taken_by="HJ", taken_at=now.timestamp() * 1000, sent_at=now.timestamp() * 1000, tz_offset_min=-300)["row"]
    assert r["TakenBy"] == "HJ"
    want = now.astimezone(timezone(timedelta(hours=-5))).strftime("%Y-%m-%d %H:%M:%S -05:00")
    assert r["CaptureTime"] == want and images.capture_time(r) is not None
    # a phone 3 minutes fast: its own clock in Camera time, and the Error check says the clocks differ
    fast = _add(rec, taken_at=(now + timedelta(minutes=3)).timestamp() * 1000, sent_at=(now + timedelta(minutes=3)).timestamp() * 1000,
                tz_offset_min=-300)["row"]
    rep = json.dumps(qc.run_qc(rec), default=str)
    assert f"Image {fast['ImageNo']}" in rep and "differs from the camera" in rep
    # an EXIF time wins; a file with none (not from the camera) has no Camera time
    assert images.add(rec, {"exif": {"DateTimeOriginal": "2026:11:04 08:05:00", "OffsetTimeOriginal": "-04:00"}, "from_camera": True,
                            "taken_at": now.timestamp() * 1000, "tz_offset_min": -300}, JPEG, JPEG)["row"]["CaptureTime"] == "2026-11-04 08:05:00 -04:00"
    assert images.add(rec, {"file_time": now.timestamp() * 1000}, JPEG, JPEG)["row"]["CaptureTime"] == ""


def test_image_time_inside_an_active_survey_is_not_flagged(rec):
    """0.113: an image 13 min after the Start row, with no row since, was "outside the survey's rows"."""
    eff = rec.tables["effort"]
    start = rec.now() - timedelta(minutes=13)
    eff.rows[0]["DateTime"] = start.isoformat(timespec="seconds")
    eff.save()
    _add(rec)
    assert "outside the survey" not in json.dumps(qc.run_qc(rec), default=str)
    # after the survey's End: flagged
    rec.end_survey()
    rec.tables["images"].rows[0]["DateTime"] = (rec.now() + timedelta(hours=1)).isoformat(timespec="seconds")
    assert "outside the survey" in json.dumps(qc.run_qc(rec), default=str)


def test_link_edited_in_its_cell(rec):
    """0.122: an image's or a recording's Link typed in its cell (Sighting 2, a bare SigNo, blank: unlinked)."""
    s1 = rec.new_row("sightings", {"Species": "Fin whale"})["row"]
    s2 = rec.new_row("sightings", {"Species": "Sei whale"})["row"]
    r = _add(rec, link_tab="sightings", link_row=s1["RowID"])["row"]
    assert r["Map"] == "0"                                       # off to start with
    rec.edit("images", r["RowID"], {"Row": "sighting  2"})
    got = rec.tables["images"].rows[0]
    assert (got["LinkedTab"], got["LinkedRowID"], got["Row"]) == ("sightings", s2["RowID"], "Sighting 2")
    rec.edit("images", r["RowID"], {"Row": "1", "Caption": "fluke"})
    got = rec.tables["images"].rows[0]
    assert got["Row"] == "Sighting 1" and got["Caption"] == "fluke"
    with pytest.raises(ValueErrorMsg, match="No row is called"):
        rec.edit("images", r["RowID"], {"Row": "Sighting 9"})
    rec.edit("images", r["RowID"], {"Row": ""})
    got = rec.tables["images"].rows[0]
    assert (got["LinkedTab"], got["LinkedRowID"], got["Row"]) == ("", "", "")
    # a recording
    rr = rec.table("recordings").add({"DateTime": s1["DateTime"], "Status": "saved", "File": "x.webm", "RecNo": "1"})
    rec.edit("recordings", rr["RowID"], {"Row": "Sighting 2"})
    rw = rec.tables["recordings"].get(rr["RowID"])
    assert (rw["LinkedTab"], rw["LinkedRowID"], rw["Row"]) == ("sightings", s2["RowID"], "Sighting 2")
    rec.edit("recordings", rr["RowID"], {"Row": ""})
    assert (rw["LinkedTab"], rw["Row"]) == ("", "")


def test_old_builtin_audio_columns_dropped():
    """0.122: a template saved before 0.114 has Audio's Alt (no type) and For: dropped quietly, not the team's columns."""
    from spyhop import tables
    problems = []
    out = tables.clean_builtin({"key": "recordings", "columns": [{"key": "Alt", "label": "Alt"}, {"key": "For", "label": "For"},
                                                                {"key": "Len", "label": "Len (s)"}]}, {}, problems)
    keys = [c["key"] for c in out["columns"]]
    assert "Alt" not in keys and "For" not in keys and "Len" in keys and not problems
