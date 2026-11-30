"""Custom linked tables (0.65): extra data tables a template defines in tables.json (its data part).

Each table is a survey CSV like Sightings, with a row number (shown with an optional prefix: D1, C1),
standard columns (time, position, heading, notes) and its own columns. Link columns hold plain row numbers
of Sightings (SightNo) or of another of these tables (0.68).

0.68: a table's rows can be **events**: "event": {"type": "Drone flight"} (every row is that type) or
{"column": "EventType"} (each row's type is in that column, from the Event types list: Other events). The
Events tab is then made from all of them (read-only; recorder.DerivedEvents), instead of being a table of
its own with rows paired to these tables (0.65–0.67).

`clean(doc)` checks a whole tables.json and returns (tables, problems): every problem at once.
`schema_tab(t)` turns a table into the column definitions schema.py uses for the built-in tables.
"""

from __future__ import annotations

import copy
import json
import re

from . import schema

FILE = "tables.json"
BUILTIN = {"sightings", "effort", "events", "marks", "recordings", "summary", "survey", "settings", "tools"}
STANDARD_KEYS = {"RowID", "DateTime", "Lat", "Lon", "VesHdg", "Notes", "Event", "Voice"}
TYPES = ("text", "int", "float", "choice", "multi", "bool", "time", "lat", "lon", "link", "links", "derived")
TYPE_LABELS = {"text": "Text", "int": "Whole number", "float": "Number", "choice": "One of a list", "multi": "Several of a list",
               "bool": "Yes / no", "time": "Time", "lat": "Latitude", "lon": "Longitude", "link": "Link to a row",
               "links": "Links to rows", "derived": "Worked out"}
TARGETS = {"sightings": "Sightings (SigNo)"}    # 0.68: and any table of the template (by its number)
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,29}$")
TABLE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
OPTION_PREFIX = "tbl:"            # inline options are registered as fixed lists "tbl:<table>.<column>"


# -------------------------------------------------------------- the presets (§9 of the spec)
def _c(key, type="text", label=None, **kw):
    d = {"key": key, "label": label or key, "type": type}
    d.update(kw)
    return d


OBS = {"list": "observers"}
SIG = _c("SigNo", "link", "SigNo", target="sightings", required=True, from_selection=True,
         help="The sighting (SigNo) this row belongs to. A resight counts for its original.")
FLIGHT = _c("Flight", "link", "Flight", target="drones", from_selection=False,
            help="The drone flight (in Drones) it was taken from, when taken by drone.")
STORAGE = ["−80 °C", "LN2", "Dry ice", "Ethanol", "Other"]

PRESETS = {
    "other_events": {                           # 0.68: events with no table of their own (in the default template)
        "key": "other_events", "label": "Other events", "file": "other_events", "number": {"column": "EventNo", "prefix": "O"},
        "event": {"column": "EventType"},
        "description": "Events with no table of their own: their time, position, type, ID and notes.",
        "standard": {"time": True, "position": True, "heading": True, "notes": True},
        "columns": [
            _c("EventType", "choice", "Event", list="event_types", required=True, help="What happened (Templates → Dropdowns → Event types)."),
            _c("ID", help="An ID for it if it has one: a tag, a station, a sample…", skip=True),
        ]},
    "follows": {
        "key": "follows", "label": "Follows", "file": "follows", "number": {"column": "Rec", "prefix": ""},
        "description": "Focal follow records: many per sighting, grouped by Follow (F1, F2…).",
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": True, "notes": True},
        "columns": [
            _c("Follow", help="Which follow (F1, F2…): rows of one follow share it.", copy_forward=True),
            SIG,
            _c("Animal", "choice", options=["Group", "A", "B", "C", "Other"], copy_forward=True),
            _c("FEvent", "choice", "Event", options=["Follow start", "Surface", "Blow", "Dive", "Fluke-up dive", "Behaviour",
                                                     "Position fix", "Lost contact", "Regained", "Follow end", "Other"]),
            _c("Behavior", "multi", list="behaviors"),
            _c("Bearing", "float", unit="°"),
            _c("BrgRef", "choice", "Ref", list="brgref"),
            _c("Distance", "float", "Dist"),
            _c("DistUnit", "choice", "Unit", list="distunit"),
            _c("Resight", "link", target="sightings", help="The resight (in Sightings) a position fix belongs to."),
            _c("Certainty", "choice", options=["Seen", "Probable", "Missed (inferred)"]),
            _c("Obs", "choice", copy_forward=True, **OBS),
            _c("SincePrev", "derived", "Since prev", derive={"since_prev": ["Follow", "Animal"]},
               help="Time since the previous row of the same follow and animal."),
        ]},
    "drones": {
        "key": "drones", "label": "Drones", "file": "drones", "number": {"column": "Flight", "prefix": "D"},
        "event": {"type": "Drone flight"}, "per_parent": "one per event",
        "description": "One row per drone flight; each has its Drone flight event.",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("Launch", "time", now_button=True, help="Time the aircraft left the deck."),
            _c("Land", "time", now_button=True, help="Time it was back on board."),
            _c("Dur", "derived", "Duration", derive={"duration": ["Launch", "Land"]}),
            _c("Aircraft", "choice", options=["Other"], copy_forward=True, required=True),
            _c("Pilot", "choice", copy_forward=True, **OBS),
            _c("VO", "choice", copy_forward=True, **OBS),
            _c("Sensors", "multi", options=["RGB", "Thermal", "Multispectral", "Video"]),
            _c("Purpose", "multi", options=["Photogrammetry", "Body condition", "Behaviour", "Photo-ID", "Thermal",
                                            "Blow sampling", "Fecal sampling", "Biopsy", "Other"]),
            _c("Animals", "links", target="sightings", help="The sightings the flight was over."),
            _c("MaxAlt", "float", "Max alt", unit="m"),
            _c("Altimeter", "choice", options=["Laser", "Barometric", "Both"]),
            _c("Batteries", "int"),
            _c("Files", help="First–last file names."),
            _c("Card"),
            _c("Calibration", "bool", "Calibration flown"),
        ]},
    "acoustics": {
        "key": "acoustics", "label": "Acoustics", "file": "acoustics", "number": {"column": "Drifter", "prefix": "AD"},
        "event": {"type": "Acoustic drifter"}, "per_parent": "one per event",
        "description": "Acoustic drifter deployments: one row per deployment, the recovery on the same row.",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("Recorder", help="Model and serial.", copy_forward=True),
            _c("Deployed", "time", now_button=True),
            _c("DepLat", "lat", "Dep lat"), _c("DepLon", "lon", "Dep lon"),
            _c("HydDepth", "float", "Hydrophone depth", unit="m"),
            _c("SampleRate", "float", "Sample rate", unit="kHz"),
            _c("DutyCycle", label="Duty cycle"),
            _c("Tracker", help="The SPOT / inReach tracker on the drifter."),
            _c("Recovered", "time", now_button=True),
            _c("RecLat", "lat", "Rec lat"), _c("RecLon", "lon", "Rec lon"),
            _c("Status", "choice", options=["Deployed", "Recovered", "Lost", "Other"]),
        ]},
    "casts": {
        "key": "casts", "label": "Casts", "file": "casts", "number": {"column": "Cast", "prefix": "C"},
        "event": {"type": "CTD cast"}, "per_parent": "one per event",
        "description": "CTD casts: one row per cast; each has its CTD cast event.",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("Station"),
            _c("Instrument", "choice", options=["Other"], copy_forward=True),
            _c("Serial", copy_forward=True),
            _c("CastFile", label="File", help="The instrument's file name for this cast."),
            _c("InWater", "time", "In water", now_button=True),
            _c("AtDepth", "time", "At depth", now_button=True),
            _c("OnDeck", "time", "On deck", now_button=True),
            _c("TargetDepth", "float", "Target depth", unit="m"),
            _c("MaxDepth", "float", "Max depth", unit="m"),
            _c("BottomDepth", "float", "Bottom depth", unit="m"),
            _c("WireOut", "float", "Wire out", unit="m"),
            _c("Bottles", "int", na=True),
            _c("BottleDepths", label="Bottle depths"),
            _c("Wind", "float", unit="kn"),
            _c("SeaState", "choice", "Sea state", list="seastate"),
            _c("Operator", "choice", copy_forward=True, **OBS),
            _c("Status", "choice", options=["Complete", "Partial", "Aborted", "Other"]),
        ]},
    "blow": {
        "key": "blow", "label": "Blow", "file": "blow", "number": {"column": "No", "prefix": "B"},
        "description": "Blow samples: many per sighting, optionally from a drone flight.", "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("SampleID", label="Sample ID", skip=True), SIG, FLIGHT,
            _c("Plates", "int"), _c("Exhalations", "int"),
            _c("Quality", "choice", options=["Good", "Fair", "Poor", "None visible"]),
            _c("Storage", "choice", options=STORAGE),
            _c("Collector", "choice", **OBS),
        ]},
    "poop": {
        "key": "poop", "label": "Poop", "file": "poop", "number": {"column": "No", "prefix": "P"},
        "description": "Fecal samples: many per sighting, optionally from a drone flight.", "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("SampleID", label="Sample ID", skip=True), SIG, FLIGHT,
            _c("Method", "choice", options=["Drone", "Net", "Hand net", "Other"]),
            _c("SinceDefecation", "int", "Time since defecation", unit="s"),
            _c("Amount", "choice", options=["Trace", "Small", "Medium", "Large"]),
            _c("Colour", "choice", options=["Red/orange", "Brown", "Green", "Yellow", "Other"]),
            _c("Consistency", "choice", options=["Liquid", "Flocculent", "Solid", "Other"]),
            _c("Preservative", "choice", options=["Frozen", "Ethanol", "RNAlater", "DESS", "Other"]),
            _c("Vials", "int"),
            _c("Collector", "choice", **OBS),
        ]},
    "biopsy": {
        "key": "biopsy", "label": "Biopsy", "file": "biopsy", "number": {"column": "Attempt", "prefix": ""},
        "description": "Biopsy attempts, misses included: many per sighting.", "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            SIG, FLIGHT,
            _c("SampleID", label="Sample ID", skip=True, help="Only when a sample was taken."),
            _c("Device", "choice", options=["Crossbow", "Rifle", "Pole", "Drone", "Other"]),
            _c("Result", "choice", options=["Hit, sample", "Hit, no sample", "Miss", "Not fired"]),
            _c("Region", "choice", options=["Flank", "Below dorsal", "Peduncle", "Other"]),
            _c("Side", "choice", options=["L", "R"]),
            _c("Range", "float", unit="m"),
            _c("Reaction", "choice", options=["None", "Low", "Moderate", "Strong"]),
            _c("Skin", "bool"), _c("Blubber", "bool"),
            _c("Storage", "choice", options=STORAGE),
            _c("Shooter", "choice", **OBS),
            _c("Frames"),
        ]},
}
PRESET_ORDER = ["other_events", "follows", "drones", "acoustics", "casts", "blow", "poop", "biopsy"]
# the event types of the presets' tables (in the default event types since 0.65; 0.68: they colour the map)
PRESET_EVENT_TYPES = {"Drone flight": ("darkviolet", "UAS"), "Acoustic drifter": ("deepskyblue", "ACDR"), "CTD cast": ("blue", "CTD")}


def preset(key: str) -> dict:
    return copy.deepcopy(PRESETS[key])


# -------------------------------------------------------------- checking a tables.json
def _bool(v, default=False) -> bool:
    return default if v is None else bool(v)


def clean(doc, lists: dict | None = None, event_types: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """(tables, problems). lists: the Dropdowns lists' names (a choice column's list must be one of them or a
    fixed list); event_types: the names in the Event types list (an owned event type should be there)."""
    from . import rules as R
    problems: list[str] = []
    if isinstance(doc, dict):
        items = doc.get("tables", [])
    else:
        items = doc
    if not isinstance(items, list):
        return [], ["tables.json should hold {\"tables\": [ … ]}."]
    out, keys, files, owned = [], set(), set(), {}
    # 0.68: links may point at any table of the file: their keys and columns, known first
    known_tables = {str(t.get("key") or "").strip().lower(): t for t in items if isinstance(t, dict)}
    for ti, t in enumerate(items, 1):
        if not isinstance(t, dict):
            problems.append(f"Table {ti} isn't an object.")
            continue
        where = f"Table {ti}"
        key = str(t.get("key") or "").strip().lower()
        label = str(t.get("label") or "").strip()[:30] or key.title()
        if label:
            where = f"Table “{label}”"
        if not TABLE_KEY_RE.match(key):
            problems.append(f"{where}: its key “{key}” must start with a letter and use only a–z, 0–9 and _ (up to 30).")
        elif key in BUILTIN:
            problems.append(f"{where}: “{key}” is the name of a built-in table or tab.")
        elif key in keys:
            problems.append(f"{where}: the key “{key}” is used by another table.")
        keys.add(key)
        file = re.sub(r"[^a-z0-9_-]", "", str(t.get("file") or key).lower())[:30] or key
        if file in files or file in ("sightings", "effort", "events", "track", "metadata", "nmea", "recordings", "template", "tables"):
            problems.append(f"{where}: the file name part “{file}” is taken.")
        files.add(file)
        num = t.get("number") if isinstance(t.get("number"), dict) else {}
        ncol = str(num.get("column") or "No").strip()
        prefix = str(num.get("prefix") or "").strip()[:4]
        if not KEY_RE.match(ncol) or ncol in STANDARD_KEYS:
            problems.append(f"{where}: the number column “{ncol}” needs a plain name (letters, digits, _), not a standard column.")
        if prefix and not re.fullmatch(r"[A-Za-z]{1,4}", prefix):
            problems.append(f"{where}: the number prefix is up to 4 letters (e.g. D for D1).")
        std_in = t.get("standard") if isinstance(t.get("standard"), dict) else {}
        std = {k: _bool(std_in.get(k), d) for k, d in (("time", True), ("position", True), ("heading", False), ("notes", True))}
        ev = t.get("event") if isinstance(t.get("event"), dict) else None
        if ev:
            et, ecol = str(ev.get("type") or "").strip(), str(ev.get("column") or "").strip()
            if ecol:
                cdef = next((c for c in t.get("columns") or [] if isinstance(c, dict) and c.get("key") == ecol), None)
                if cdef is None or cdef.get("type") != "choice" or cdef.get("list") != "event_types":
                    problems.append(f"{where}: its events take their type from “{ecol}”, which must be a choice column from the Event types list.")
                ev = {"column": ecol}
            elif not et:
                problems.append(f"{where}: its rows are events: of which type?")
                ev = None
            else:
                if et in owned:
                    problems.append(f"{where}: the event type “{et}” is already the type of “{owned[et]}”.")
                elif event_types is not None and et not in event_types:
                    problems.append(f"{where}: the event type “{et}” isn't in Templates → Dropdowns → Event types (add it there first).")
                owned[et] = label
                ev = {"type": et}
        cols, ckeys = [], {ncol}
        for ci, c in enumerate(t.get("columns") or [], 1):
            if not isinstance(c, dict):
                problems.append(f"{where}, column {ci}: not an object.")
                continue
            ck = str(c.get("key") or "").strip()
            cl = str(c.get("label") or ck).strip()[:30] or ck
            cw = f"{where}, column “{cl or ci}”"
            ty = c.get("type") or "text"
            if not KEY_RE.match(ck):
                problems.append(f"{cw}: its key must start with a letter and use only letters, digits and _ (up to 30).")
            elif ck in STANDARD_KEYS:
                problems.append(f"{cw}: “{ck}” is a standard column (time, position, heading, notes, event).")
            elif ck in ckeys:
                problems.append(f"{cw}: the key “{ck}” is used twice in this table.")
            ckeys.add(ck)
            if ty not in TYPES:
                problems.append(f"{cw}: unknown type “{ty}”.")
                continue
            d = {"key": ck, "label": cl, "type": ty}
            for k in ("required", "copy_forward", "skip", "hidden_by_default", "now_button", "na", "from_selection"):
                if c.get(k):
                    d[k] = True
            for k in ("help", "unit", "group"):
                if c.get(k):
                    d[k] = str(c[k]).strip()[:200 if k == "help" else 30]
            if ty in ("choice", "multi"):
                opts = c.get("options")
                if opts:
                    if isinstance(opts, str):
                        opts = [o.strip() for o in re.split(r"[;\n]", opts)]
                    opts = [str(o).strip() for o in opts if str(o).strip()]
                    if len(set(o.lower() for o in opts)) != len(opts):
                        problems.append(f"{cw}: an option is listed twice.")
                    d["options"] = opts[:100]
                elif c.get("list"):
                    ln = str(c["list"])
                    if lists is not None and ln not in lists and ln not in schema.FIXED_LISTS:
                        problems.append(f"{cw}: there's no Dropdowns list “{ln}”.")
                    d["list"] = ln
                else:
                    problems.append(f"{cw}: give its options, or a Dropdowns list.")
            if ty in ("link", "links"):
                tg = c.get("target")
                if tg not in TARGETS and tg not in known_tables:
                    problems.append(f"{cw}: a link points at Sightings or at another table of the template"
                                    + (f" (there's no table “{tg}”)." if tg else "."))
                d["target"] = tg
                wh = str(c.get("where") or "").strip()
                if wh and (tg in TARGETS or tg in known_tables):
                    try:
                        conds = R.parse_conditions(wh)
                        if not conds:
                            raise ValueError("empty")
                        if tg in TARGETS:
                            known = {x["key"] for x in schema.TABS[tg]["columns"]}
                        else:
                            kt = known_tables[tg]
                            known = STANDARD_KEYS | {str((kt.get("number") or {}).get("column") or "No")} | {
                                str(x.get("key")) for x in kt.get("columns") or [] if isinstance(x, dict)}
                        bad = [x["column"] for x in conds if x["column"] not in known]
                        if bad:
                            raise ValueError(f"{tg} has no column {', '.join(bad)}")
                    except Exception as e:  # noqa: BLE001
                        problems.append(f"{cw}: its condition “{wh}” can't be read ({e}). Write it as in Settings → Rules, e.g. EventType is Drone flight.")
                if wh:
                    d["where"] = wh
                if c.get("show_in_links_panel") is False:
                    d["show_in_links_panel"] = False
            if ty == "derived":
                der = c.get("derive") if isinstance(c.get("derive"), dict) else {}
                if "duration" in der:
                    pair = der["duration"]
                    if not (isinstance(pair, list) and len(pair) == 2):
                        problems.append(f"{cw}: a duration is between two time columns.")
                    d["derive"] = {"duration": list(pair) if isinstance(pair, list) else []}
                elif "since_prev" in der:
                    grp = der["since_prev"] if isinstance(der["since_prev"], list) else []
                    d["derive"] = {"since_prev": [str(g) for g in grp]}
                else:
                    problems.append(f"{cw}: say what it works out (a duration, or the time since the previous row).")
            for k in ("fill", "suggest"):           # Phase 2 of the spec: kept, not used yet
                if c.get(k):
                    d[k] = str(c[k])[:100]
            cols.append(d)
        # derived columns refer to columns of this table
        for d in cols:
            der = d.get("derive") or {}
            for ref in (der.get("duration") or []) + (der.get("since_prev") or []):
                if ref not in ckeys and ref not in ("DateTime",):
                    problems.append(f"{where}, column “{d['label']}”: “{ref}” isn't a column of this table.")
            for ref in der.get("duration") or []:
                rc = next((x for x in cols if x["key"] == ref), None)
                if rc is not None and rc["type"] != "time":
                    problems.append(f"{where}, column “{d['label']}”: “{ref}” isn't a time column.")
        out.append({"key": key, "label": label, "file": file, "number": {"column": ncol, "prefix": prefix},
                    **({"event": ev} if ev else {}),
                    "per_parent": str(t.get("per_parent") or "")[:40], "description": str(t.get("description") or "")[:300],
                    "standard": std, "columns": cols})
    return out, problems


def load_text(text: str | None) -> list[dict]:
    """The tables in a tables.json text (problems are left to Templates → Tables: a bad file gives no tables)."""
    if not text:
        return []
    try:
        tabs, probs = clean(json.loads(text))
    except ValueError:
        return []
    return tabs


def dump(tabs: list[dict]) -> str:
    return json.dumps({"tables": tabs}, indent=2, ensure_ascii=False) + "\n"


# -------------------------------------------------------------- into schema.py's form
def option_list(table: str, col: str) -> str:
    return f"{OPTION_PREFIX}{table}.{col}"


def schema_tab(t: dict) -> tuple[dict, dict[str, list[str]]]:
    """(schema tab, fixed lists for its inline options)."""
    col = schema.col
    std = t["standard"]
    n = t["number"]
    fixed = {}
    cols = [col("RowID", "hidden", "RowID", hidden=True, copy=False)]
    cols.append(col(n["column"], "seq", n["column"], width=60, copy=False, help=f"{t['label']} number" + (f" ({n['prefix']}1, {n['prefix']}2…)" if n["prefix"] else "") + "."))
    cols[-1]["prefix"] = n["prefix"]
    if std["time"]:
        cols.append(col("DateTime", "datetime", "Time", auto=True, copy=False, help="When the row was added (it can be corrected)."))
    if std["position"]:
        cols.append(col("Lat", "lat", "Lat", copy=False, help="Vessel latitude when the row was added."))
        cols.append(col("Lon", "lon", "Lon", copy=False, help="Vessel longitude when the row was added."))
    if std["heading"]:
        cols.append(col("VesHdg", "float", "VesHdg", hidden=True, copy=False))
    for d in t["columns"]:
        ty = d["type"]
        stype = {"time": "datetime", "derived": "text"}.get(ty, ty)
        lst = d.get("list")
        if d.get("options"):
            lst = option_list(t["key"], d["key"])
            fixed[lst] = list(d["options"])
        label = d["label"] + (f" ({d['unit']})" if d.get("unit") else "")
        c = col(d["key"], stype, label, list=lst, copy=bool(d.get("copy_forward")), skip=bool(d.get("skip")),
                help=d.get("help", ""), readonly=ty == "derived", na=bool(d.get("na")), width=110 if ty in ("links", "multi") else None)
        for k in ("target", "where", "derive", "now_button", "required", "from_selection", "hidden_by_default", "show_in_links_panel", "group", "unit"):
            if k in d:
                c[k] = d[k]
        c["custom_type"] = ty
        cols.append(c)
    if std["notes"]:
        cols.append(col("Notes", "text", "Notes", width=220, copy=False, help="Free-text notes."))
    # 0.68: rows of these tables can be recorded by voice too
    cols.append(col("Voice", "text", "Voice", hidden=True, readonly=True, copy=False, help=schema.VOICE_HELP))
    ev = t.get("event") or {}
    tab = {"title": t["label"], "custom": True, "columns": cols, "seq": n["column"], "file": t["file"],
           "description": t.get("description", ""), "per_parent": t.get("per_parent", ""),
           "event": dict(ev), "event_type": ev.get("type", ""), "event_column": ev.get("column", ""), "prefix": n["prefix"]}
    return tab, fixed
