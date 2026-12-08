"""The NARWC export (spyhop/narwc): the reference fixture, sample surveys in the three formats, resight
consolidation, the checks, the server routes and the command line."""
import csv
import io
import re
import zipfile
from pathlib import Path

import pytest

from spyhop import narwc, tables as T
from spyhop.narwc import convert, fields
from spyhop.recorder import Recorder

DATA = Path(__file__).parent / "data" / "narwc"
REF = DATA / "2022-01-24-NEA-V.csv"
LT = "+00:00"


def _write(path: Path, header: list[str], rows: list[dict]):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _header(path: Path) -> list[str]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return next(csv.reader(fh))


def make_survey(tmp_path, meta: dict, effort: list[dict], sightings: list[dict], track: list[dict], extra_species=(),
                narwc_settings: dict | None = None, settings: dict | None = None, on=(), own=None):
    """A Spyhop survey folder (with its template copy) holding the given rows (on: Effort columns to switch on)."""
    rec = Recorder(tmp_path)
    if on or own:
        items = []
        for tab in ("sightings", "effort"):
            it = T.builtin_default(tab)
            for c in it["columns"]:
                if c["key"] in on:
                    c.pop("off", None)
            it["columns"] += (own or {}).get(tab, [])          # 0.79: the team's own columns (instrument readings)
            items.append(it)
        rec.cfg.save_tables(items + [x for x in (rec.cfg.tables or []) if not x.get("builtin")])
    if extra_species:
        rows = [dict(r) for r in rec.cfg.lists["species"]] + [dict(r) for r in extra_species]
        rec.cfg.save_list("species", rows)
    upd = dict(settings or {})
    if narwc_settings is not None:
        upd["narwc_export"] = narwc_settings
    if upd:
        rec.cfg.save_settings(upd)
    rec.start_survey("Ref", meta=meta)
    pre = rec.survey["prefix"]
    folder = rec.cfg.survey_dir(pre)
    rec.close_survey()
    for kind, rows in (("effort", effort), ("sightings", sightings)):
        p = folder / f"{pre}_{kind}.csv"
        hdr = _header(p) if p.exists() else [c["key"] for c in T.builtin_schema(kind, T.builtin_default(kind))[0]]
        hdr += [k for r in rows for k in r if k not in hdr and k != "RowID"]          # 0.79: own columns too
        for i, r in enumerate(rows, 1):
            r.setdefault("RowID", f"{kind[0]}{i}")
        _write(p, hdr, rows)
    _write(folder / f"{pre}_track.csv", ["DateTime", "Lat", "Lon", "SOG", "COG", "Effort"], track)
    return folder


# ------------------------------------------------------------------ the reference fixture (NEAQ, 24 Jan 2022)
def _ref_rows():
    with open(REF, newline="") as fh:
        return list(csv.DictReader(fh))


def _t(r):
    t = r["TIME"].zfill(6)
    return f"{r['YEAR']}-{int(r['MONTH']):02d}-{int(r['DAY']):02d}T{t[:2]}:{t[2:4]}:{t[4:]}{LT}"


CLOUD = {"1": "Clear", "2": "Scattered"}
SPECIES = {"RIWH": "North Atlantic right whale", "FV-U": "Fishing vessel"}
IDREL = {"1": "Possible", "3": "Definite", "9": "Not recorded"}
CONF = {"0": "Exact", "9": "At least"}
PHOTOS = {"1": "None", "2": "Photos"}
POS = {"P": "Port", "S": "Starboard", "R": "Recorder", "REC": "Recorder"}


def build_reference(tmp_path):
    """The survey as Spyhop would have recorded it: the track from every record, an Effort row at each watch or
    condition change and each note, the five sightings."""
    rows = _ref_rows()
    effort, sightings, track = [], [], []
    prev = None
    for i, r in enumerate(rows, 1):
        when = _t(r)
        track.append({"DateTime": when, "Lat": r["LATITUDE"], "Lon": r["LONGITUDE"], "SOG": "8", "COG": r["HEADING"]})
        cond = {"Visibility": f"{r['VISIBLTY']} nm", "SeaState": r["BEAUFORT"], "Cloud": CLOUD[r["CLOUD"]], "Weather": "Clear"}
        if r["SIGHTNO"]:
            sightings.append({"SightNo": r["SIGHTNO"], "DateTime": when, "Lat": r["LATITUDE"], "Lon": r["LONGITUDE"],
                              "VesHdg": r["HEADING"], "Species": SPECIES[r["SPECCODE"]], "Count": r["NUMBER"],
                              "IDrel": IDREL[r["IDREL"]], "NumConf": CONF[r["CONFIDNC"]], "Images": PHOTOS[r["PHOTOS"]],
                              "Notes": r["NOTES"]})
        else:
            changed = prev is not None and any(prev[k] != r[k] for k in ("BEAUFORT", "CLOUD", "VISIBLTY", "WX"))
            stuck = r["LEGSTAGE"] == "1" and prev is not None and prev["LEGSTAGE"] in ("1", "2")    # the logger's stuck run
            if i == 1 or r["NOTES"].strip() or changed or r["LEGSTAGE"] in ("1", "5") and not stuck:
                value = "Start" if i == 1 else "End" if r["LEGSTAGE"] == "5" else "ON" if r["LEGSTAGE"] in ("1", "2") else "OFF"
                obs = {POS[p]: who for who, p in re.findall(r"\b([A-Z]{2,3})\s*-\s*(REC|P|S|R)\b", r["NOTES"])}
                effort.append({"DateTime": when, "Lat": r["LATITUDE"], "Lon": r["LONGITUDE"], "Effort": value, **cond, **obs,
                               "Notes": r["NOTES"]})
        prev = r
    meta = {"platform_name": "Helen H", "platform_type": "Shipboard", "chief_scientist": "Amy Warren",
            "chief_scientist_email": "data@example.org",
            "survey_notes": "Steamed south of Nantucket.\n\nFive sightings."}
    fv = [{"name": "Fishing vessel", "code": "FV-U", "definition": "A fishing vessel, type unknown.", "group": "Vessels, gear and debris",
           "scientific_name": "", "shown": "yes", "color": "gray"}]
    return make_survey(tmp_path, meta, effort, sightings, track, extra_species=fv), rows


def test_reference_fixture(tmp_path):
    folder, ref = build_reference(tmp_path)
    res = narwc.check(folder, {"format": "pop"})
    assert res.header == fields.COLUMNS["pop"]
    out = res.rows
    # every sighting and Effort row is there, in time order; fixes thinned to one per 30-s block of the clock
    by_time = {}
    for r in out:
        by_time.setdefault(r["TIME"], []).append(r)
    ev_times = {r["TIME"] for r in out if r["_kind"] != "Track"}
    secs = lambda t: int(t[:2]) * 3600 + int(t[2:4]) * 60 + int(t[4:])   # noqa: E731
    fix_secs = [secs(r["TIME"]) for r in out if r["_kind"] == "Track"]
    assert len({s // 30 for s in fix_secs}) == len(fix_secs)                 # one per block
    assert [r["SIGHTNO"] for r in out if r["SIGHTNO"]] == ["1", "2", "3", "4", "5"]
    assert sum(r["_kind"] == "Effort" for r in out) == 17
    dropped = []
    stuck = {r["TIME"].zfill(6) for i, r in enumerate(ref, 1) if 790 <= i <= 868}
    for r in ref:
        t = r["TIME"].zfill(6)
        mine = by_time.get(t)
        if not mine:
            dropped.append(t)        # an extra fix in a block already taken (the logger's drifting schedule)
            assert secs(t) // 30 in {s // 30 for s in fix_secs} or t in ev_times
            continue
        m = mine.pop(0) if not r["SIGHTNO"] else next(x for x in mine if x["SIGHTNO"] == r["SIGHTNO"])
        if r["SIGHTNO"]:
            mine.remove(m)
        assert m["LAT_DD"] == f"{float(r['LATITUDE']):.5f}" and m["LONG_DD"] == f"{float(r['LONGITUDE']):.5f}", t
        assert m["HEADING"] == str(int(r["HEADING"]) % 360), t                                         # 360 → 0
        assert m["LEGTYPE"] == "5"
        assert m["LEGSTAGE"] == ("2" if t in stuck else r["LEGSTAGE"]), t                              # the stuck 1s: 2
        for k in ("WX", "CLOUD", "VISIBLTY", "BEAUFORT", "SIGHTNO", "SPECCODE", "IDREL", "NUMBER", "CONFIDNC", "PHOTOS",
                  "NUMCALF", "ANHEAD", "BEHAV1"):
            assert m[k] == r[k], (t, k, m[k], r[k])
        if m["_kind"] != "Track":
            assert m["NOTES"] == r["NOTES"].strip(), t
    assert len(dropped) < 20
    assert sum(1 for r in out if r["HEADING"] == "0") >= 1 and not any(r["HEADING"] == "360" for r in out)
    # begin, then continue a second later with the roster; the end last
    begin = next(r for r in out if r["LEGSTAGE"] == "1")
    assert begin["TIME"] == "124734" and "BEGIN" in begin["NOTES"]
    assert out[-1]["LEGSTAGE"] == "5" and out[-1]["TIME"] == "220302"
    assert [r["LEGSTAGE"] for r in out[:3]] == ["0", "0", "0"]
    assert res.stats["heading_360"] >= 1
    assert not [i for i in res.issues if i.level == "error"], [i.message for i in res.issues if i.level == "error"]
    # EVENTNO counts up from 1
    assert [int(r["EVENTNO"]) for r in out] == list(range(1, len(out) + 1))


def test_reference_export_files(tmp_path):
    folder, _ = build_reference(tmp_path)
    out = narwc.export(folder, {"format": "pop"})
    assert out["csv_name"] == "Ref_narwc_pop.csv" and "cover" not in out
    z = zipfile.ZipFile(io.BytesIO(out["zip"]))
    assert sorted(z.namelist()) == sorted([out["csv_name"], "narwc_report.html", "narwc_report.txt"])    # no cover sheet: the team's
    text = z.read(out["csv_name"]).decode()
    first = text.splitlines()[0]
    assert first == ",".join(fields.COLUMNS["pop"]) and first.endswith("BEHAV15,NOTES")
    rpt = z.read("narwc_report.txt").decode()
    assert "Track fixes:" in rpt and "Spyhop" in rpt and "New England Aquarium" in rpt and "cover sheet" in rpt
    for x in ("Helen H", "shipboard survey", "24 JAN 2022", "Amy Warren"):      # the details the cover sheet asks for
        assert x in rpt, x
    # 0.87: the survey notes are the cover sheet's summary; no Guide line, no altitude units
    assert "Summary: Steamed south of Nantucket. Five sightings." in rpt and "Guide:" not in rpt and "Altitude units" not in rpt
    assert "Steamed south of Nantucket. Five sightings." in z.read("narwc_report.html").decode()


# ------------------------------------------------------------------ sample surveys (ship and aircraft)
def _sample(tmp_path, aerial=False, fmt="pop", settings=None, **kw):
    T0 = "2026-06-01T12:"
    track = []
    for s in range(0, 40 * 60, 7):                         # a point every 7 s for 40 minutes, heading 090
        mm, ss = divmod(s, 60)
        track.append({"DateTime": f"{T0}{mm:02d}:{ss:02d}{LT}", "Lat": "41.00000", "Lon": f"{-70 + s * 0.0001:.5f}",
                      "SOG": "100" if aerial else "8", "COG": "360" if s == 0 else "90"})
    t = lambda m, s=0: f"{T0}{m:02d}:{s:02d}{LT}"          # noqa: E731
    cond = {"Visibility": "5 nm", "SeaState": "2.5", "Cloud": "Broken", "Weather": "Haze", "Glare": "Slight",
            "GlareStart": "300", "GlareEnd": "330", "GlareRef": "R", "Area": "B1", "Stratum": "S"}
    effort = [
        {"DateTime": t(0), "Effort": "Start", **cond},
        {"DateTime": t(2), "Effort": "ON", "Port": "OBS1", "Starboard": "OBS2", "Recorder": "OBS3", **cond},
        {"DateTime": t(10), "Effort": "TRANSECT", "Segment": "", "Port": "OBS1", "Starboard": "OBS2", "Recorder": "OBS3", **cond},
        {"DateTime": t(15), "Effort": "PHOTO-ID", **cond},
        {"DateTime": t(20), "Effort": "TRANSECT", "Port": "OBS1", "Starboard": "OBS2", "Recorder": "OBS3", **cond},
        {"DateTime": t(30), "Effort": "OFF", **cond, "Notes": "Fog"},
        {"DateTime": t(39), "Effort": "End", **cond},
    ]
    sig = lambda n, m, s, **x: {"SightNo": str(n), "DateTime": t(m, s), "Lat": "41.0", "Lon": "-69.99", "Species": "North Atlantic right whale",  # noqa: E731
                                "Count": "2", "IDrel": "Definite", "NumConf": "Exact", "Images": "Photos", **x}
    sightings = [
        sig(1, 5, 0, Calves="0", Behaviors="Travel; Feed", AnHead="90", AnHeadRef="R", Observer="OBS1", SigLat="41.01", SigLon="-69.98",
            Notes="first"),
        sig(2, 5, 0, Species="Fin whale", Count="1", Behaviors="Mill", Observer="OBS2"),         # simultaneous
        sig(3, 12, 0, Observer="OBS4", Bearing="12.5", BrgRef="R"),                                                         # LEGSTAGE 6 (line-transect)
        sig(4, 13, 0, ResightOf="1", Count="4", NumConf="±1", Calves="1", Behaviors="Feed; Breach", Images="Photos and video",
            IDrel="Probable", Notes="more of them"),
        sig(5, 30, 0, Observer="OBS1"),                                                         # same second as OFF
    ]
    meta = {"platform_name": "N1", "platform_type": "Aerial" if aerial else "Shipboard", "chief_scientist": "A. Person"}
    settings = {**({"observer_altitude": "1000"} if aerial else {}), **(settings or {})}
    return make_survey(tmp_path, meta, effort, sightings, track, narwc_settings={"format": fmt, **kw}, settings=settings,
                       on=() if fmt == "pop" else ("Transect", "Area", "Stratum"))


def _rows(res):
    return {(r["TIME"], r["SIGHTNO"]): r for r in res.rows}


def test_pop_ship(tmp_path):
    res = narwc.check(_sample(tmp_path))
    rows = res.rows
    times = [r["TIME"] for r in rows]
    assert times == sorted(times)
    fix_secs = [int(r["TIME"][2:4]) * 60 + int(r["TIME"][4:]) for r in rows if r["_kind"] == "Track"]
    assert len({s // 30 for s in fix_secs}) == len(fix_secs)
    assert rows[0]["HEADING"] == "0" and rows[0]["LEGSTAGE"] == "0" and rows[0]["LEGTYPE"] == "5"
    st = [(r["TIME"], r["LEGSTAGE"]) for r in rows if r["_kind"] == "Effort"]
    assert st == [("120000", "0"), ("120200", "1"), ("121000", "2"), ("121500", "2"), ("122000", "2"), ("123000", "5"), ("123900", "0")]
    s1, s2 = _rows(res)[("120500", "1")], _rows(res)[("120500", "2")]
    assert s1["EVENTNO"] == s2["EVENTNO"] and s1["BEAUFORT"] == s2["BEAUFORT"] == "3" and s1["LAT_DD"] == s2["LAT_DD"]
    assert s1["SPECCODE"] == "RIWH" and s2["SPECCODE"] == "FIWH"
    assert s1["ANHEAD"] == "8" and s2["ANHEAD"] == ""             # 0.78: 90° relative, heading 090 → 180° true → S (8)
    # resight 4 combined into 1: largest count with its precision, larger calves, behaviors combined, highest photos
    assert s1["NUMBER"] == "4" and s1["CONFIDNC"] == "1" and s1["NUMCALF"] == "1" and s1["PHOTOS"] == "5"
    assert s1["IDREL"] == "3" and s1["SPECCODE"] == "RIWH"
    assert [s1[f"BEHAV{i}"] for i in (1, 2, 3)] == ["34", "54", "13"]
    assert s1["NOTES"] == "first [Combined with 1 resight.] Resight notes: more of them"
    assert not any(r["SIGHTNO"] == "4" for r in rows)
    assert s2["NUMCALF"] == ""                      # 0 → blank
    # glare at 300–330° relative: left side only
    assert (s1["GLAREL"], s1["GLARER"]) == ("1", "0")
    # sighting 5 in the same second as OFF: before it, with the watch on, and reported
    i5 = next(i for i, r in enumerate(rows) if r["SIGHTNO"] == "5")
    assert rows[i5 + 1]["_kind"] == "Effort" and rows[i5 + 1]["LEGSTAGE"] == "5" and rows[i5]["LEGSTAGE"] == "2"
    assert rows[i5]["EVENTNO"] != rows[i5 + 1]["EVENTNO"]
    assert any(i.check == "Sighting at a watch change" for i in res.issues)
    assert any(i.check == "Resights combined" for i in res.issues)
    assert rows[0]["ALT"] == "" and res.header == fields.COLUMNS["pop"]


def test_pop_aircraft(tmp_path):
    res = narwc.check(_sample(tmp_path, aerial=True))            # not every species watched for: restricted (0.78)
    assert {r["LEGTYPE"] for r in res.rows} == {"9"}
    assert {r["ALT"] for r in res.rows} == {"1000"}
    assert not any(i.check == "Speed" and "below" in i.message for i in res.issues)
    assert "altitude" not in narwc.survey_details(res)              # 0.87: not on the cover sheet
    res = narwc.check(_sample(tmp_path / "m", aerial=True, settings={"altitude_unit": "m", "observer_altitude": "305", "all_species": True}))
    assert {r["ALT"] for r in res.rows} == {"305"} and {r["LEGTYPE"] for r in res.rows} == {"7"}
    # 0.82: New sightings' Alt from the GPS altitude: records without an Alt of their own take the GPS altitude near
    # their time (the survey's instrument record), in the altitude unit; where there's none, the default
    folder = _sample(tmp_path / "g", aerial=True, settings={"altitude_source": "gps"})
    pre = folder.name if (folder / f"{folder.name}_metadata.csv").exists() else next(folder.glob("*_metadata.csv")).name[:-13]
    rows = [{"DateTime": f"2026-06-01T12:{m:02d}:00{LT}", "Source": "GPS", "Role": "primary", "Key": "gps_alt", "Label": "GPS altitude",
             "Unit": "m", "Value": "152.4"} for m in range(0, 20)]
    _write(folder / f"{pre}_nmea.csv", ["DateTime", "Source", "Role", "Key", "Label", "Unit", "Value"], rows)
    res = narwc.check(folder)
    alt = [(r["TIME"], r["ALT"]) for r in res.rows if r["_kind"] in ("Track", "Effort")]
    assert all(a == "500" for t, a in alt if t <= "121900") and all(a == "1000" for t, a in alt if t >= "122200"), alt
    assert {a for _, a in alt} == {"500", "1000"}                     # 152.4 m = 500 ft; after 12:20, the default


@pytest.mark.parametrize("fmt", ["intermediate", "line-transect"])
def test_survey_line_formats(tmp_path, fmt):
    res = narwc.check(_sample(tmp_path, fmt=fmt, mapping={"ANGLEL": "sightings.Bearing"}))   # 0.78: angles from a column
    assert res.header == fields.COLUMNS[fmt] and res.header[-1] == "NOTES"
    eff = [(r["TIME"], r["LEGTYPE"], r["LEGSTAGE"]) for r in res.rows if r["_kind"] == "Effort"]
    assert eff == [("120000", "0", ""), ("120200", "1", ""), ("121000", "2", "1"), ("121500", "2", "3"),
                   ("122000", "2", "4"), ("123000", "2", "5"), ("123900", "0", "")]
    rows = _rows(res)
    assert rows[("120500", "1")]["LEGTYPE"] == "1" and rows[("120500", "1")]["LEGSTAGE"] == ""
    s3 = rows[("121200", "3")]
    assert s3["LEGTYPE"] == "2" and s3["LEGSTAGE"] == ("6" if fmt == "line-transect" else "2")
    s1 = rows[("120500", "1")]
    assert s1["S_LAT"] == "41.01000" and s1["S_LONG"] == "-69.98000" and s1["S_TIME"] == "120500"
    assert s1["BLOCK"] == "B1" and s1["STRATUM"] == "S" and s1["ANGLEL"] == "" and s3["ANGLEL"] == "12.5"
    fix = next(r for r in res.rows if r["TIME"] > "121600" and r["_kind"] == "Track")
    assert fix["LEGTYPE"] == "4" and fix["LEGSTAGE"] == ""             # circling, after a break-off
    assert not any(i.check in ("Angles", "Speed", "Missing required values") for i in res.issues)   # 0.84: rules


def test_behav_over_15_and_unmapped(tmp_path):
    rec = Recorder(tmp_path / "x")
    names = [r["name"] for r in rec.cfg.lists["behaviors"]]
    codes = {r["code"] for r in rec.cfg.lists["behaviors"]}
    assert len(codes) > 15
    folder = _sample(tmp_path)
    p = next(folder.glob("*_sightings.csv"))
    rows = list(csv.DictReader(open(p, newline="")))
    rows[1]["Behaviors"] = "; ".join(names)
    rows[2]["Species"] = "Sea serpent"
    _write(p, list(rows[0].keys()), rows)
    res = narwc.check(folder)
    s2 = next(r for r in res.rows if r["SIGHTNO"] == "2")
    assert all(s2[f"BEHAV{i}"] for i in range(1, 16)) and res.stats["behav_over"] == 1
    assert any(i.check == "More than 15 behaviors" for i in res.issues)
    assert ("SPECCODE", "Sea serpent") in res.unmapped
    assert any(i.check == "No NARWC code" and "Sea serpent" in i.message for i in res.issues)


def test_consolidation_rules():
    class Sv:
        lists = {"id_reliability": [{"name": "Definite", "code": "3"}, {"name": "Probable", "code": "2"}, {"name": "Not recorded", "code": "9"}],
                 "photos": [{"name": "None", "code": "1"}, {"name": "Photos", "code": "2"}, {"name": "Video", "code": "4"}]}
        columns = {"sightings": {"IDrel": {"list": "id_reliability"}, "Images": {"list": "photos"}, "Species": {}, "Count": {}}}

        def list_of(self, tab, key):
            return self.columns.get(tab, {}).get(key, {}).get("list")
    sv = Sv()
    res = convert.Result("pop", fields.clean_settings({}), [], [])
    coder = convert.Coder(sv, res)
    st = fields.clean_settings({})
    g = [{"SightNo": "1", "DateTime": "2026-01-01T10:00:00+00:00", "Species": "Unid whale", "IDrel": "Probable", "Count": "2",
          "NumConf": "Exact", "Images": "Video", "Behaviors": "A", "Notes": ""},
         {"SightNo": "1a", "DateTime": "2026-01-01T10:05:00+00:00", "Species": "Fin whale", "IDrel": "Definite", "Count": "2",
          "NumConf": "±1", "Images": "Photos", "Behaviors": "B; A", "Notes": "close"},
         {"SightNo": "1b", "DateTime": "2026-01-01T10:09:00+00:00", "Species": "Sei whale", "IDrel": "Definite", "Count": "",
          "NumConf": "", "Images": "None", "Behaviors": "", "Notes": ""}]
    vals, how = convert.consolidate(g, coder, sv, st)
    assert vals["SPECCODE"] == "Sei whale"                  # the most reliable; latest on a tie
    assert vals["NUMBER"] == "2" and vals["CONFIDNC"] == "Exact"   # the first of the largest
    assert vals["PHOTOS"] == "Video" and vals["BEHAV"] == "A; B"
    assert convert.resight_note(g[0], g[1:]) == "[Combined with 2 resights.] Resight notes: close"
    assert convert.resight_note({"Notes": "x"}, [{"Notes": ""}]) == "x [Combined with 1 resight.]"


@pytest.mark.parametrize("code,gs,ge,ref,hdg,exp", [
    ("0", "", "", "", None, ("0", "0")),
    ("2", "10", "40", "R", 0, ("0", "2")),
    ("2", "200", "220", "R", 0, ("2", "0")),
    ("2", "350", "10", "R", 0, ("2", "2")),
    ("2", "9", "11", "C", 0, ("2", "0")),           # 9 to 11 o'clock: left
    ("3", "100", "120", "T", 90, ("0", "3")),       # true 100–120 with heading 090: right
    ("1", "", "", "R", 0, None),
])
def test_glare_sides(code, gs, ge, ref, hdg, exp):
    assert convert.glare_sides(code, gs, ge, ref, hdg, 0) == exp


def test_settings_clean():
    s = fields.clean_settings({"format": "intermediate", "fix_interval": "60", "mapping": {"SPECCODE": "sightings.Species",
                                                                                          "LEGNO": "effort.Leg", "XX": "a.b"}})
    assert s["format"] == "intermediate" and s["fix_interval"] == 60 and s["mapping"] == {"LEGNO": "effort.Leg"}
    for bad in ({"format": "x"}, {"fix_interval": 0}, {"mapping": {"SPECCODE": "effort.Species"}}):
        with pytest.raises(ValueError):
            fields.clean_settings(bad)
    assert fields.source(fields.clean_settings({"mapping": {"NUMBER": ""}}), "NUMBER") is None


def test_unknown_leg_and_settings_in_template(tmp_path):
    from spyhop.config import Config
    folder = _sample(tmp_path, fmt="intermediate")
    res = narwc.check(folder)              # the template copy's settings
    assert res.format == "intermediate"
    # an Effort entry without a leg code: off watch, and an error
    p = next(folder.glob("*_effort.csv"))
    rows = list(csv.DictReader(open(p, newline="")))
    rows[1]["Effort"] = "Mystery"
    _write(p, list(rows[0].keys()), rows)
    res = narwc.check(folder)
    assert any(i.check == "Leg code" and "Mystery" in i.message for i in res.issues)


def test_cli_equals_tool(tmp_path, capsys):
    from spyhop.narwc.__main__ import main
    folder = _sample(tmp_path)
    assert main([str(folder), "--check"]) in (0, 1)
    assert "NARWC export report" in capsys.readouterr().out
    out_dir = tmp_path / "out"
    assert main([str(folder), "--out", str(out_dir), "--format", "intermediate"]) == 0
    zips = list(out_dir.glob("*.zip"))
    assert len(zips) == 1 and not list(out_dir.glob("*.docx"))
    z = zipfile.ZipFile(zips[0])
    name = next(n for n in z.namelist() if n.endswith(".csv"))
    tool = narwc.export(folder, {**narwc.load(folder).settings["narwc_export"], "format": "intermediate"})
    assert z.read(name).decode() == narwc.to_csv(tool["result"])
    assert main([str(tmp_path / "nope")]) == 2


def test_server_routes_and_settings(tmp_path):
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    a = App(tmp_path / "a")
    folder = _sample(tmp_path / "a")          # the same data folder: a saved survey
    assert a.rec.cfg.settings.get("export_tools") == [] and a.rec.cfg.settings.get("narwc_export") is None

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            info = await (await c.get("/api/narwc/info")).json()
            assert info["ok"] and info["settings"]["format"] == "auto"
            bad = await (await c.post("/api/narwc/check", json={})).json()          # 0.78: the open survey only
            assert not bad["ok"] and "Open a survey" in bad["error"]
            assert (await (await c.post("/api/survey/open", json={"prefix": folder.name})).json())["ok"]
            r = await (await c.post("/api/narwc/check", json={"survey": "ignored", "settings": {"format": "intermediate"}})).json()
            assert r["ok"] and r["format"] == "intermediate" and r["records"] > 50
            r = await (await c.post("/api/narwc/export", json={})).json()
            assert r["ok"] and (folder / "exports" / r["zip"]).is_file() and "cover" not in r
            dl = await c.get(r["zip_url"])
            assert dl.status == 200 and (await dl.read())[:2] == b"PK"
            assert (await c.get(f"/api/narwc/download/{folder.name}/..%2Fx")).status in (404, 400)
            assert (await c.get(r["zip_url"].replace(folder.name, "nope"))).status in (400, 404)
            bad = await (await c.post("/api/settings", json={"updates": {"narwc_export": {"format": "x"}}})).json()
            assert not bad["ok"]
            ok = await (await c.post("/api/settings", json={"updates": {"narwc_export": {"format": "pop", "fix_interval": 60},
                                                                         "export_tools": ["narwc", "other"]}})).json()
            assert ok["ok"] and a.rec.cfg.settings["narwc_export"]["fix_interval"] == 60 and a.rec.cfg.settings["export_tools"] == ["narwc"]
        async with TestClient(TestServer(a.build(viewer=True))) as c:     # not for viewers
            assert (await c.post("/api/narwc/export", json={"survey": folder.name})).status in (401, 403)
            assert (await c.get("/api/narwc/info")).status in (401, 403)
    asyncio.run(go())


# ------------------------------------------------------------------ 0.77: templates and safeguards
def _cfg(tmp_path, **narwc):
    from spyhop.config import Config
    cfg = Config(tmp_path)
    cfg.save_settings({"narwc_export": {"format": "pop", **narwc}})
    return cfg


def _levels(found, field=None):
    return [f["level"] for f in found if field is None or f["field"] == field]


def test_template_check_finds_gaps(tmp_path):
    from spyhop.narwc import template_check as C
    cfg = _cfg(tmp_path)
    assert not [f for f in C.check_config(cfg, "Shipboard") if f["level"] != "info"]
    # intermediate needs LEGNO from Transect, switched off in the default template
    cfg.save_settings({"narwc_export": {"format": "intermediate"}})
    f = C.check_config(cfg)
    assert "error" in _levels(f, "LEGNO") and "switched off" in next(x for x in f if x["field"] == "LEGNO")["message"]
    assert not any("shipboard POP" in x["message"] for x in f)          # 0.78: that's for the templates' README
    cfg.save_settings({"narwc_export": {"format": "pop"}})
    # a list entry with no code, a code not in the guide, an Effort entry with no Leg_ID, a visibility with no value
    sp = [dict(r) for r in cfg.lists["species"]] + [{"name": "Sea serpent", "code": ""}, {"name": "Kraken", "code": "KRKN"}]
    cfg.save_list("species", sp)
    vis = [dict(r) for r in cfg.lists["visibility"]] + [{"name": "Good", "value": ""}]
    cfg.save_list("visibility", vis)
    f = C.check_config(cfg)
    assert "error" in _levels(f, "SPECCODE") and "warning" in _levels(f, "SPECCODE")
    assert any("Sea serpent" in x["message"] for x in f) and any("Kraken (KRKN)" in x["message"] for x in f)
    assert "error" in _levels(f, "VISIBLTY") and any("Good" in x["message"] for x in f)
    # renaming a label changes nothing
    cfg.save_list("species", [dict(r) for r in cfg.lists["species"] if r["name"] not in ("Sea serpent", "Kraken")])
    cfg.save_list("visibility", [dict(r) for r in cfg.lists["visibility"] if r["name"] != "Good"])
    cloud = [dict(r) for r in cfg.lists["cloud"]]
    cloud[0]["name"] = "Clear sky"
    cfg.save_list("cloud", cloud)
    assert not [x for x in C.check_config(cfg) if x["level"] != "info"]
    # a required column removed from the mapping's reach: map CLOUD to a column that isn't there
    cfg.save_settings({"narwc_export": {"format": "pop", "mapping": {"CLOUD": "effort.Sky", "SPECCODE": ""}}})
    f = C.check_config(cfg)
    assert "isn't in the template" in next(x for x in f if x["field"] == "CLOUD")["message"]
    assert "isn't mapped" in next(x for x in f if x["field"] == "SPECCODE")["message"]
    # an aircraft with no altitude anywhere
    cfg.save_settings({"narwc_export": {"format": "pop", "mapping": {"ALT": ""}}, "observer_altitude": ""})
    assert "error" in _levels(C.check_config(cfg, "Aerial"), "ALT")
    assert C.summary(C.check_config(cfg, "Aerial"), "POP").startswith("This template no longer covers NARWC POP: ")


def test_template_check_leg_ids_and_summary(tmp_path):
    from spyhop.narwc import template_check as C
    cfg = _cfg(tmp_path, format="line-transect")
    eff = [dict(r) for r in cfg.lists["effort"]]
    for r in eff:
        if r["name"] == "TRANSECT":
            r["code"] = "1"
    cfg.save_list("effort", eff)
    f = C.check_config(cfg)
    assert any(x["field"] == "LEGTYPE" and "survey line" in x["message"] for x in f)
    cols, _ = {"sightings": {}, "effort": {}}, None
    # every entry off watch: nobody is ever on watch
    f = C.check({"effort": [{"name": "OFF", "code": "0"}, {"name": "Odd", "code": ""}]}, cols, {"format": "pop"})
    msgs = " ".join(x["message"] for x in f)
    assert "Odd" in msgs and "puts observers on watch" in msgs
    assert C.check({}, {}, {"format": "nope"})[0]["level"] == "error"
    # 0.81: codes are written in: a Status that doesn't match the leg is a warning; a code that isn't a leg, an error
    f = C.check({"effort": [{"name": "ON", "status": "off", "code": "1"}, {"name": "X", "status": "on", "code": "ON"}]}, cols, {"format": "pop"})
    assert any(x["level"] == "warning" and "Status doesn't match" in x["message"] and "ON" in x["message"] for x in f)
    assert any(x["level"] == "error" and "without a NARWC leg code (X)" in x["message"] for x in f)


def test_narwc_template_files(tmp_path):
    """The public NARWC POP template (built from the Phase 0 lists): used in Spyhop, it covers NARWC POP, brings the
    rules and the export settings, and the tool shows."""
    from spyhop import templates
    from spyhop.config import Config
    from spyhop.narwc import template_check as C
    cfg = Config(tmp_path)
    t = templates.read_template(templates.unzip((DATA / "narwc.spyhop-template.zip").read_bytes()))
    templates.apply_all(cfg, t)
    cfg.reload()
    assert cfg.settings["narwc_export"]["format"] == "auto" and templates.identity(cfg)["name"] == "narwc" and templates.identity(cfg)["description"]
    assert not [f for f in C.check_config(cfg, "Shipboard") if f["level"] != "info"]
    assert len(cfg.rules) == 9 and not cfg.rule_problems and all(r["message"].startswith("NARWC: ") for r in cfg.rules)
    # 0.80: the Log hidden, audio off, Photos without Cine
    assert cfg.settings["event_log"] == "hide" and cfg.settings["audio"] is False
    assert "narwc" in cfg.settings["export_tools"]                     # 0.81: using it ticks the tool (untick to hide)
    assert "aphia_id" not in cfg.lists["species"][0] and [r["code"] for r in cfg.lists["effort"]][:3] == ["0", "1", "2"]
    assert [r["name"] for r in cfg.lists["photos"]] == ["None", "Photos", "Video", "Photos and video"]
    # 0.80: the rules on a few sightings (unidentified → Definite; calves ↔ Mother and calf; travelling → AnHead)
    from spyhop import rules as RU
    S = [{"SightNo": "1", "Species": "Unidentified large whale", "IDrel": "Probable", "Count": "2"},
         {"SightNo": "2", "Species": "North Atlantic right whale", "IDrel": "Definite", "Count": "2", "Calves": "1", "Behaviors": "Feeding"},
         {"SightNo": "3", "Species": "North Atlantic right whale", "IDrel": "Definite", "Count": "2", "Behaviors": "Mother and calf"},
         {"SightNo": "4", "Species": "Fin whale", "IDrel": "Definite", "Count": "1", "Behaviors": "Travelling"},
         {"SightNo": "5", "Species": "North Atlantic right whale", "IDrel": "Definite", "Calves": "1", "NumConf": "Number unknown",
          "Behaviors": "Travelling", "AnHead": "90", "AnHeadRef": "T"},
         {"SightNo": "6", "Species": "Unidentified vessel", "IDrel": "Definite", "Count": "1"},
         {"SightNo": "7", "Species": "North Atlantic right whale", "IDrel": "Definite", "Count": "1", "Calves": "1"}]
    hit = {(i, r0["SightNo"]) for i, rule in enumerate(cfg.rules) for r0, _ in RU.broken(rule, S)}
    assert hit == {(4, "1"), (5, "2"), (6, "3"), (7, "4"), (1, "7")}, hit       # 0.81: only calves → a note
    assert cfg.rules[1]["level"] == "info"
    assert len(cfg.lists["species"]) > 300 and {fields.LEG_OF_CODE[r["code"]] for r in cfg.lists["effort"]} == set(fields.LEGS)
    assert any(r["name"] == "Number unknown" for r in cfg.lists["count_precision"])


def _narwc_rec(tmp_path, fmt="pop"):
    rec = Recorder(tmp_path)
    rec.decoder.feed(__import__("spyhop.nmea", fromlist=["with_checksum"]).with_checksum(
        "GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
    rec.cfg.save_settings({"narwc_export": {"format": fmt}, "export_tools": ["narwc"]})
    rec.start_survey("N", meta={"platform_type": "Shipboard", "platform_name": "P", "organization": "O",
                                "chief_scientist": "C", "chief_scientist_email": "c@example.org"})
    return rec


def test_error_check_narwc_group_and_overrides(tmp_path):
    from spyhop import qc
    from spyhop.narwc import overrides
    rec = _narwc_rec(tmp_path)
    rec.new_row("effort", {"Effort": "ON", "SeaState": "2", "Visibility": "5 nm", "Cloud": "Clear", "Weather": "Clear",
                           "Glare": "None", "Port": "OBS1", "Recorder": "OBS2", "Starboard": "OBS3"})
    s1 = rec.new_row("sightings", {"Species": "Fin whale", "Count": "2", "NumConf": "Exact", "Images": "None", "Observer": "OBS1"})["row"]
    rep = qc.run_qc(rec)
    # 0.84: a blank IDrel is the Blank cells check's (and the template's rules'), not the NARWC group's
    assert not [i for i in rep["issues"] if i["check"].startswith("NARWC: ") and "IDREL" in i["message"]]
    assert any(i["check"] == "Blank cells" and i["column"] == "IDrel" and i["row_id"] == s1["RowID"] for i in rep["issues"])
    assert any(c[0] == "NARWC" for c in rep["checks"])
    rec.edit("sightings", s1["RowID"], {"IDrel": "Definite"})
    # 0.84: with Tools → NARWC hidden (Settings → General → Export tools), no NARWC group
    rec.cfg.settings["export_tools"] = []
    rec.new_row("sightings", {"Species": "Sei whale", "Count": "3", "NumConf": "±1", "IDrel": "Definite", "Images": "Photos",
                              "ResightOf": "1", "Observer": "OBS1"})
    assert not [i for i in qc.run_qc(rec)["issues"] if i["check"].startswith("NARWC")]
    rec.undo("sightings")
    rec.cfg.settings["export_tools"] = ["narwc"]
    # a resight that differs: an info issue until a value is chosen
    r1 = rec.new_row("sightings", {"Species": "Sei whale", "Count": "3", "NumConf": "±1", "IDrel": "Definite", "Images": "Photos",
                                   "ResightOf": "1", "Observer": "OBS1"})["row"]
    diff = [i for i in qc.run_qc(rec)["issues"] if i["check"] == "NARWC: Resight values differ"]
    assert diff and "Species" in diff[0]["message"] and diff[0]["row_id"] == s1["RowID"]
    folder, pre = rec.cfg.survey_dir(rec.survey["prefix"]), rec.survey["prefix"]
    res = narwc.check(folder)
    s = next(r for r in res.rows if r["SIGHTNO"] == "1")
    assert s["SPECCODE"] == "SEWH" and s["NUMBER"] == "3"          # the rules: latest on a tie, largest count
    overrides.save(folder, pre, "1", "Species", "Fin whale")
    overrides.save(folder, pre, "1", "Count", "2")
    overrides.save(folder, pre, "1", "NumConf", "Exact")
    overrides.save(folder, pre, "1", "Images", "Photos")
    assert overrides.load(folder, pre) == {"1": {"Species": "Fin whale", "Count": "2", "NumConf": "Exact", "Images": "Photos"}}
    res = narwc.check(folder)
    s = next(r for r in res.rows if r["SIGHTNO"] == "1")
    assert s["SPECCODE"] == "FIWH" and s["NUMBER"] == "2" and s["CONFIDNC"] == "0"
    assert "chosen in Tools" in narwc.report_text(res)
    assert not [i for i in qc.run_qc(rec)["issues"] if i["check"] == "NARWC: Resight values differ"]
    g = convert.conflicts(narwc.load(folder), rec.cfg.settings["narwc_export"])
    sp = next(c for c in g[0]["columns"] if c["key"] == "Species")
    assert sp["values"] == ["Fin whale", "Sei whale"] and sp["rule"] == "Sei whale" and sp["chosen"] == "Fin whale"
    overrides.save(folder, pre, "1", "Species", None)
    overrides.save(folder, pre, "1", "Count", None)
    overrides.save(folder, pre, "1", "NumConf", None)
    overrides.save(folder, pre, "1", "Images", None)
    assert not overrides.path(folder, pre).exists()
    # no NARWC template: no NARWC group
    rec.cfg.settings["narwc_export"] = None
    assert not [i for i in qc.run_qc(rec)["issues"] if i["check"].startswith("NARWC")]
    assert r1


def test_narwc_routes_0_77(tmp_path):
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    a = App(tmp_path / "a")
    a.rec.cfg.save_settings({"narwc_export": {"format": "pop"}})

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            r = await (await c.post("/api/narwc/template", json={"settings": {"format": "intermediate"}})).json()
            assert r["ok"] and r["format"] == "intermediate" and r["counts"]["error"] >= 1 and r["narwc_template"]
            # saving Dropdowns with a gap: a warning comes back
            rows = [dict(x) for x in a.rec.cfg.lists["cloud"]] + [{"name": "Weird", "code": ""}]
            r = await (await c.post("/api/config/list", json={"list": "cloud", "rows": rows})).json()
            assert r["ok"] and r["warnings"] and r["warnings"][0].startswith("This template no longer covers NARWC POP")
            # the export settings are fixed during a survey
            _sim = __import__("spyhop.nmea", fromlist=["with_checksum"]).with_checksum
            a.rec.decoder.feed(_sim("GPRMC,120000,A,4154.000,N,07020.000,W,10.0,045.0,041126,14.5,W"))
            await c.post("/api/survey/start", json={"name": "S", "meta": {"platform_type": "Shipboard"}})
            bad = await (await c.post("/api/settings", json={"updates": {"narwc_export": {"format": "intermediate"}}})).json()
            assert not bad["ok"] and "Export tool settings" in bad["error"]
            # combined values: none yet; choosing one for a sighting
            await c.post("/api/tab/sightings/add", json={"prefill": {"Species": "Fin whale", "Count": "1"}})
            await c.post("/api/tab/sightings/add", json={"prefill": {"Species": "Sei whale", "Count": "1", "ResightOf": "1"}})
            g = await (await c.get("/api/narwc/resights")).json()
            assert g["groups"][0]["sightno"] == "1" and g["groups"][0]["open"] == ["Species"], g
            g = await (await c.post("/api/narwc/resights/override", json={"sightno": "1", "column": "Species", "value": "Fin whale"})).json()
            assert g["groups"][0]["open"] == [] and g["groups"][0]["columns"][0]["chosen"] == "Fin whale"
            bad = await (await c.post("/api/narwc/resights/override", json={"sightno": "9", "column": "Species", "value": "x"})).json()
            assert not bad["ok"]
        async with TestClient(TestServer(a.build(viewer=True))) as c:
            assert (await c.post("/api/narwc/resights/override", json={})).status in (401, 403)
    asyncio.run(go())


def test_surftemp_from_records_own_reading(tmp_path):
    """0.79: SURFTEMP only on a record with its own water-temperature reading (an instrument column on Effort or
    Sightings, °F converted), never carried forward; track fixes have none."""
    T0 = "2026-06-01T12:"
    t = lambda m: f"{T0}{m:02d}:00{LT}"          # noqa: E731
    sst = lambda unit: {"key": "SST", "label": "SST", "type": "float", "fill": {"instrument": "water_temp"}, "unit": unit,  # noqa: E731
                        "hidden_by_default": True}
    track = [{"DateTime": f"{T0}{m:02d}:{s:02d}{LT}", "Lat": "41", "Lon": f"{-70 + m * 0.01:.4f}", "SOG": "8", "COG": "90"}
             for m in range(10) for s in (0, 30)]
    cond = {"Visibility": "5 nm", "SeaState": "2", "Cloud": "Clear", "Weather": "Clear", "Glare": "None"}
    effort = [{"DateTime": t(0), "Effort": "Start", **cond}, {"DateTime": t(1), "Effort": "ON", "SST": "59", **cond},
              {"DateTime": t(5), "Effort": "ON", **cond}, {"DateTime": t(9), "Effort": "End", **cond}]
    sightings = [{"SightNo": "1", "DateTime": t(3), "Lat": "41", "Lon": "-69.97", "Species": "Fin whale", "Count": "1",
                  "IDrel": "Definite", "NumConf": "Exact", "Images": "None", "SST": "15.2"},
                 {"SightNo": "2", "DateTime": t(6), "Lat": "41", "Lon": "-69.94", "Species": "Fin whale", "Count": "1",
                  "IDrel": "Definite", "NumConf": "Exact", "Images": "None"}]
    folder = make_survey(tmp_path, {"platform_type": "Shipboard"}, effort, sightings, track, narwc_settings={"format": "pop"},
                         own={"sightings": [sst("°C")], "effort": [sst("°F")]})
    res = narwc.check(folder)
    by = {(r["_kind"], r["TIME"]): r for r in res.rows}
    assert by[("Effort", "120100")]["SURFTEMP"] == "15"                     # 59 °F
    assert by[("Sighting", "120300")]["SURFTEMP"] == "15.2"
    assert by[("Effort", "120500")]["SURFTEMP"] == "" and by[("Sighting", "120600")]["SURFTEMP"] == ""   # not carried forward
    assert all(r["SURFTEMP"] == "" for r in res.rows if r["_kind"] == "Track")
    assert "SURFTEMP" not in fields.MAPPABLE and "SURFTEMP" in fields.DERIVED


def test_idrel_9_for_non_animal_sightings(tmp_path):
    """0.80: any ID reliability may be recorded for vessels, gear and debris; the export writes the guide's 9 for
    them (and says how many in the report), and keeps an animal's own."""
    T0 = "2026-06-01T12:"
    t = lambda m: f"{T0}{m:02d}:00{LT}"          # noqa: E731
    track = [{"DateTime": t(m), "Lat": "41", "Lon": f"{-70 + m * 0.01:.4f}", "SOG": "8", "COG": "90"} for m in range(6)]
    cond = {"Visibility": "5 nm", "SeaState": "2", "Cloud": "Clear", "Weather": "Clear", "Glare": "None"}
    effort = [{"DateTime": t(0), "Effort": "Start", **cond}, {"DateTime": t(1), "Effort": "ON", **cond}, {"DateTime": t(5), "Effort": "End", **cond}]
    base = {"Lat": "41", "Lon": "-69.97", "Count": "1", "NumConf": "Exact", "Images": "None"}
    sightings = [{"SightNo": "1", "DateTime": t(2), "Species": "Vessel sighted", "IDrel": "Definite", **base},
                 {"SightNo": "2", "DateTime": t(3), "Species": "Marine debris", "IDrel": "", **base},
                 {"SightNo": "3", "DateTime": t(4), "Species": "Fin whale", "IDrel": "Probable", **base}]
    folder = make_survey(tmp_path, {"platform_type": "Shipboard"}, effort, sightings, track, narwc_settings={"format": "pop"})
    res = narwc.check(folder)
    got = {r["SIGHTNO"]: r["IDREL"] for r in res.rows if r["_kind"] == "Sighting"}
    assert got == {"1": "9", "2": "9", "3": "2"}
    assert res.stats["idrel_9"] == 1


def test_format_suggested_by_the_data(tmp_path):
    """0.88: one NARWC template: the format is suggested from the survey's data (POP: no survey line; line-transect:
    every sighting on a survey line has a bearing and distance; else intermediate), and the report says why."""
    rec = _narwc_rec(tmp_path, "auto")
    t = lambda m: f"2026-11-04T12:{m:02d}:00+00:00"          # noqa: E731
    rec.new_row("effort", {"Effort": "ON", "SeaState": "2", "Visibility": "5 nm", "Cloud": "Clear", "DateTime": t(1)})
    rec.new_row("sightings", {"Species": "Fin whale", "Count": "2", "DateTime": t(2)})
    folder = rec.cfg.survey_dir(rec.survey["prefix"])
    sv = narwc.load(folder)
    assert convert.suggest_format(sv)[0] == "pop"
    res = narwc.check(folder)
    assert res.format == "pop" and "no Effort entry is on a survey line" in res.format_reason
    rec.new_row("effort", {"Effort": "TRANSECT", "SeaState": "2", "Visibility": "5 nm", "Cloud": "Clear", "DateTime": t(3)})
    s = rec.new_row("sightings", {"Species": "Fin whale", "Count": "1", "DateTime": t(4)})["row"]
    fmt, why = convert.suggest_format(narwc.load(folder))
    assert fmt == "intermediate" and s["SightNo"] in why
    rec.edit("sightings", s["RowID"], {"Bearing": "20", "Distance": "1"})
    assert convert.suggest_format(narwc.load(folder))[0] == "line-transect"
    res = narwc.check(folder, {"format": "pop"})                  # chosen: the report says what the data suggest
    assert res.format == "pop" and "chosen" in res.format_reason and "Line-transect" in res.format_reason
    assert "Why: chosen" in narwc.report_text(res)
