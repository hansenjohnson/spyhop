"""0.102: lists with columns of their own, columns copied from a list or a linked row, and the Matching preset."""
import pytest

from spyhop import schema, tables as T, templates
from spyhop.recorder import Recorder, ValueErrorMsg

ROWS = [{"name": "9001", "whale_name": "ALPHA", "sex": "F", "sample_need": "Dart"},
        {"name": "9002", "sex": "M"},
        {"name": "9003", "whale_name": "GAMMA", "sex": "X", "sample_need": "Dart, Photogrammetry"}]


def _setup(tmp_path, rows=ROWS):
    r = Recorder(tmp_path)
    r.cfg.save_custom_lists([dict(T.PRESET_LISTS["matching"], rows=rows)])
    r.cfg.save_tables([T.preset("matching")])
    return r


def test_list_columns_are_cleaned_and_checked():
    lists, probs = T.clean_lists([{"label": "Cat", "columns": [
        {"label": "Sex", "type": "choice", "options": "M, F"}, {"label": "Year", "type": "number"},
        {"label": "Need", "type": "multi", "picker": True}, {"label": "Code", "type": "text"}],
        "rows": [{"name": "1", "sex": "F", "year": "2025.0", "need": "Dart,  Blow; Dart"}, {"name": "2", "sex": "Q", "year": "x"}]}])
    assert "“code” is taken" in " ".join(probs)
    assert any("Sex “Q”" in p for p in probs) and any("Year “x”" in p for p in probs)
    lists, probs = T.clean_lists([{"label": "Cat", "columns": [{"label": "Need", "type": "multi"}],
                                   "rows": [{"name": str(i), "need": "a"} for i in range(30)] + [{"name": "1"}] * 20}])
    assert len(probs) == 13 and probs[-1].endswith("and 8 more problems.")
    ok, probs = T.clean_lists([{"label": "Cat", "columns": [{"label": "Need", "type": "multi"}], "rows": [{"name": "1", "need": "Dart,  Blow; Dart"}]}])
    assert not probs and ok[0]["rows"][0]["need"] == "Dart; Blow" and ok[0]["rows"][-1]["name"] == "Other"


def test_copied_from_the_list_and_from_the_linked_row(tmp_path):
    r = _setup(tmp_path)
    r.start_survey("M", meta={"platform_type": "Shipboard"})
    s1 = r.new_row("sightings", {"Species": "Fin whale", "FieldID": "A"})["row"]
    s2 = r.new_row("sightings", {"Species": "Fin whale", "ResightOf": "1"})["row"]
    m = r.new_row("matching", {"SigNo": s2["SightNo"], "WhaleID": "9003"})
    row = m["row"]
    assert row["SigNo"] == "1" and "links to 1" in " ".join(m.get("warnings", []))      # a resight: its first sighting
    assert (row["FieldID"], row["WhaleName"], row["Sex"], row["SampleNeed"]) == ("A", "GAMMA", "X", "Dart; Photogrammetry")
    assert r.tables["matching"].rows[0]["FieldID"] == "A"
    r.edit("sightings", s1["RowID"], {"FieldID": "B"})                # follows the sighting
    assert r.tables["matching"].rows[0]["FieldID"] == "B"
    r.edit("matching", row["RowID"], {"WhaleID": "9002"})              # copied again when the whale changes
    assert (r.tables["matching"].rows[0]["WhaleName"], r.tables["matching"].rows[0]["Sex"]) == ("", "M")
    r.undo("matching")
    assert r.tables["matching"].rows[0]["WhaleName"] == "GAMMA"
    with pytest.raises(ValueErrorMsg):
        r.edit("matching", row["RowID"], {"Sex": "F"})                 # copied columns are read only
    r.edit("matching", row["RowID"], {"WhaleID": "Other"})
    assert r.tables["matching"].rows[0]["Sex"] == ""
    # a copy is kept: the list changing later doesn't change rows already recorded
    r.edit("matching", row["RowID"], {"WhaleID": "9001"})
    prefix = r.survey["prefix"]
    r.end_survey()
    r.close_survey()
    r.cfg.save_list("whale_catalog", [{"name": "9001", "whale_name": "RENAMED", "sex": "F"}])
    r.open_survey(prefix)
    assert r.tables["matching"].rows[0]["WhaleName"] == "ALPHA"
    header = (r.cfg.survey_dir(r.survey["prefix"]) / f"{r.survey['prefix']}_matching.csv").read_text().splitlines()[0]
    assert "WhaleID" in header and "SampleNeed" in header


def test_copied_columns_must_name_a_list_column(tmp_path):
    r = _setup(tmp_path)
    t = T.preset("matching")
    t["columns"][3]["derive"] = {"from_list": ["WhaleID", "nope"]}
    t["columns"][1]["derive"] = {"from_link": ["Confidence", "FieldID"]}
    with pytest.raises(ValueError) as e:
        r.cfg.save_tables([t])
    assert "has no column “nope”" in str(e.value) and "isn't a link column" in str(e.value)


def test_preset_and_list_columns_travel_in_the_template(tmp_path):
    r = _setup(tmp_path)
    r.start_survey("M", meta={"platform_type": "Shipboard"})
    assert schema.TABS["matching"]["title"] == "Matching"
    cols = {c["key"]: c for c in schema.TABS["matching"]["columns"]}
    assert cols["WhaleID"]["label"] == "Whale ID" and cols["WhaleID"]["list"] == "whale_catalog" and "Status" not in cols
    assert cols["SampleNeed"]["readonly"] and cols["PlatformLat"].get("hidden_by_default")
    assert T.PRESET_LISTS["matching"]["rows"] == []                     # the preset brings an empty list
    pub = r.cfg.public()
    assert pub["list_columns"]["whale_catalog"] == ["name", "whale_name", "sex", "sample_need", "shown"]
    assert pub["custom_lists"][0]["columns"][2]["type"] == "multi"
    t = templates.read_template(templates.unzip(templates.make_zip(r.cfg)))
    b = Recorder(tmp_path / "b")
    templates.apply_all(b.cfg, t)
    assert b.cfg.custom_lists[0]["columns"][1]["options"] == ["M", "F", "X"]
    assert [x["sample_need"] for x in b.cfg.lists["whale_catalog"][:3]] == ["Dart", "", "Dart; Photogrammetry"]
    assert [x["key"] for x in b.cfg.tables] == ["matching"]


def test_own_lists_are_csv_files_edited_by_hand(tmp_path):
    """0.103: a list of the team's own is <key>.csv beside the other lists (headed by the names shown in Template →
    Dropdowns), read again with Reload; tables.json has its name and columns only."""
    import json
    r = _setup(tmp_path)
    p = r.cfg.list_path("whale_catalog")
    assert p.read_text().splitlines()[:2] == ["Label,Name,Sex,Sample need,Shown", "9001,ALPHA,F,Dart,yes"]      # 0.105: no Code, Definition
    assert "rows" not in json.loads(r.cfg.tables_text())["lists"][0]
    # edited in a spreadsheet: headings by name or key, any order, in Windows' encoding, an extra column
    p.write_bytes("Whale ID,Sex,sample_need,Name,Darted?\r\n9100,F,Dart; Blow,CAFÉ,No\r\n9101,M,,,Yes\r\n".encode("cp1252"))
    r.cfg.reload()
    rows = r.cfg.lists["whale_catalog"]
    assert [x["name"] for x in rows] == ["9100", "9101", "Other"]
    assert rows[0]["whale_name"] == "CAFÉ" and rows[0]["sample_need"] == "Dart; Blow" and rows[1]["sex"] == "M"
    probs = r.cfg.public()["own_list_problems"]["whale_catalog"]
    assert "Darted?" in probs[0] and "Columns…" in probs[0]
    # a value that isn't one of a column's choices is listed (the entry is kept)
    p.write_text("Label,Sex\n9200,Q\n", encoding="utf-8")
    r.cfg.reload()
    assert r.cfg.lists["whale_catalog"][0]["sex"] == "Q" and "Sex “Q”" in r.cfg.public()["own_list_problems"]["whale_catalog"][0]
    # locked while a survey is open: a hand edit is put back on Reload
    p.write_text("Label,Sex\n9300,F\n", encoding="utf-8")
    r.cfg.reload()
    r.start_survey("M", meta={"platform_type": "Shipboard"})
    snap = r.cfg.locked_snapshot()
    p.write_text("Label,Sex\n9301,M\n", encoding="utf-8")
    r.cfg.reload()
    assert r.cfg.restore_locked(snap) == ["whale_catalog.csv"]
    r.cfg.reload()
    assert r.cfg.lists["whale_catalog"][0]["name"] == "9300"


def test_a_deleted_list_takes_its_csv_file(tmp_path):
    r = Recorder(tmp_path)
    r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "A"}]}])
    assert r.cfg.list_path("cameras").read_text() == "Label,Code,Definition,Shown\nA,,,yes\nOther,OTH,Not in the list: fill in the right entry after the survey.,yes\n"
    r.cfg.save_custom_lists([])
    assert not r.cfg.list_path("cameras").exists()
    with pytest.raises(ValueError, match="Spyhop's own lists"):
        r.cfg.save_custom_lists([{"key": "rules", "label": "Rules"}])
    with pytest.raises(ValueError, match="another column is called"):
        r.cfg.save_custom_lists([{"label": "Cat", "columns": [{"label": "Code", "key": "c2"}]}])


def test_code_and_definition_can_be_switched_off(tmp_path):
    """0.105: a list of the team's own can leave out Code and Definition (Columns…): not in its file or the editor;
    their values are dropped when switched off."""
    r = Recorder(tmp_path)
    r.cfg.save_custom_lists([{"label": "Cameras", "rows": [{"name": "A", "code": "CA", "definition": "first"}]}])
    assert r.cfg.public()["list_columns"]["cameras"] == ["name", "code", "definition", "shown"]
    r.cfg.save_custom_lists([{"label": "Cameras", "hide": ["code"], "rows": r.cfg.lists["cameras"]}])
    assert r.cfg.public()["list_columns"]["cameras"] == ["name", "definition", "shown"]
    assert r.cfg.public()["custom_lists"][0]["hide"] == ["code"]
    assert r.cfg.list_path("cameras").read_text().splitlines()[:2] == ["Label,Definition,Shown", "A,first,yes"]
    assert r.cfg.lists["cameras"][0]["code"] == ""
    # a file with a Code column for a list without one: the column is left out (and said)
    r.cfg.list_path("cameras").write_text("Label,Code\nB,CB\n")
    r.cfg.reload()
    assert r.cfg.lists["cameras"][0] == {"name": "B", "code": "", "definition": "", "shown": "yes"}
    assert "Code" in r.cfg.public()["own_list_problems"]["cameras"][0]
    assert T.PRESET_LISTS["matching"]["hide"] == ["code", "definition"]


def test_own_lists_have_shown_ticks(tmp_path):
    """0.113: a list of the team's own has Shown (an entry not shown is still valid and found by typing), like Species;
    a file without the column shows every entry; Shown ticks may change during a survey, nothing else may."""
    r = _setup(tmp_path)
    p = r.cfg.list_path("whale_catalog")
    assert all(x["shown"] == "yes" for x in r.cfg.lists["whale_catalog"])
    p.write_text("Label,Sex,Shown\n9001,F,no\n9002,M,\n9003,X,maybe\n", encoding="utf-8")
    r.cfg.reload()
    rows = r.cfg.lists["whale_catalog"]
    assert [x["shown"] for x in rows] == ["no", "yes", "yes", "yes"]
    assert "Shown must be yes or no" in r.cfg.public()["own_list_problems"]["whale_catalog"][0]
    p.write_text("Label,Sex\n9001,F\n9002,M\n", encoding="utf-8")         # an older file: no Shown column
    r.cfg.reload()
    assert [x["shown"] for x in r.cfg.lists["whale_catalog"]] == ["yes", "yes", "yes"]
    r.start_survey("M", meta={"platform_type": "Shipboard"})
    rows = [dict(x) for x in r.cfg.lists["whale_catalog"]]
    rows[0]["shown"] = "no"
    assert r.cfg.colors_only_change("whale_catalog", rows)
    rows[1]["sex"] = "F"
    assert not r.cfg.colors_only_change("whale_catalog", rows)
    # a hand edit of only the Shown column is kept on Reload during the survey; anything else is put back
    snap = r.cfg.locked_snapshot()
    lines = p.read_text(encoding="utf-8").splitlines()                    # the file as it is, plus a Shown column
    p.write_text("\n".join([lines[0] + ",Shown", lines[1] + ",no"] + [x + ",yes" for x in lines[2:]]) + "\n", encoding="utf-8")
    r.cfg.reload()
    assert r.cfg.restore_locked(snap) == []
    assert r.cfg.lists["whale_catalog"][0]["shown"] == "no"


def test_shown_ticks_of_an_own_list_saved_during_a_survey(tmp_path):
    import asyncio
    from aiohttp.test_utils import TestClient, TestServer
    from spyhop.server import App
    a = App(tmp_path)
    a.rec.cfg.save_custom_lists([dict(T.PRESET_LISTS["matching"], rows=ROWS)])
    a.rec.start_survey("M", meta={"platform_type": "Shipboard"})

    async def go():
        async with TestClient(TestServer(a.build())) as c:
            rows = [dict(x) for x in a.rec.cfg.lists["whale_catalog"]]
            rows[2]["shown"] = "no"
            r = await c.post("/api/config/list", json={"list": "whale_catalog", "rows": rows})
            assert r.status == 200, await r.text()
            assert a.rec.cfg.lists["whale_catalog"][2]["shown"] == "no"
            rows[0]["sex"] = "M"
            r = await c.post("/api/config/list", json={"list": "whale_catalog", "rows": rows})
            assert r.status == 400 and "locked" in (await r.json())["error"]
    asyncio.run(go())
