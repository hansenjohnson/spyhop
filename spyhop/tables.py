"""Custom linked tables (0.65): extra data tables a template defines in tables.json (its data part).

Each table is a survey CSV like Sightings, with a number column (No: 1, 2, 3…, or typed, e.g. 1B; 0.94: shown with the table's prefix outside it, drones_1),
standard columns (time, position, heading, notes) and its own columns. Link columns hold plain row numbers
of Sightings (SightNo) or of another of these tables (0.68).

0.68: a table's rows can be **events**: "event": {"type": "Drone flight"} (every row is that type) or
{"column": "EventType"} (each row's type is in that column, from the Event types list: Events). The
Events tab is then made from all of them (read-only; recorder.DerivedEvents), instead of being a table of
its own with rows paired to these tables (0.65–0.67).

`clean(doc)` checks a whole tables.json and returns (tables, problems): every problem at once.
`schema_tab(t)` turns a table into the column definitions schema.py uses for the built-in tables.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import re

from . import schema

BUILTIN = {"sightings", "effort", "events", "marks", "recordings", "images", "summary", "survey", "settings", "tools"}
STANDARD_KEYS = {"RowID", "DateTime", "PlatformLat", "PlatformLon", "VesHdg", "Notes", "Event", "Voice", "Map"}
TYPES = ("text", "int", "float", "choice", "multi", "bool", "time", "lat", "lon", "link", "links", "derived")
TYPE_LABELS = {"text": "Text", "int": "Whole number", "float": "Number", "choice": "One of a list", "multi": "Several of a list",
               "bool": "Yes / no", "time": "Time", "lat": "Latitude", "lon": "Longitude", "link": "Link to a row",
               "links": "Links to rows", "derived": "Worked out"}
TARGETS = {"sightings": "Sightings (SigNo)"}    # 0.68: and any table of the template (by its number)
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,29}$")
TABLE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
PREFIX_RE = re.compile(r"^[^\s;,#]{1,24}$")   # 0.94: a table's prefix outside it (drones_ → drones_1): any characters but spaces, ; , #
OPTION_PREFIX = "tbl:"            # inline options are registered as fixed lists "tbl:<table>.<column>"


# -------------------------------------------------------------- the presets (§9 of the spec)
def _c(key, type="text", label=None, **kw):
    d = {"key": key, "label": label or key, "type": type}
    d.update(kw)
    return d


OBS = {"list": "crew"}
# 0.115: the Follow table's events, and how a "surfacing" worked-out column reads them (by words, so renamed
# options still work): a first blow starts a surfacing, a blow outside one starts one too, a dive ends it, End stops
FOLLOW_EVENTS = ("First blow", "Blow", "Fluke dive", "Dive (no flukes)", "Behavior", "End")
SURFACING_WHAT = ("up", "down", "blows")


def follow_kind(event: str) -> str:
    """first | blow | dive | end | "" (anything else, e.g. a behavior: no change)."""
    e = str(event or "").strip().lower()
    if not e:
        return ""
    if "first" in e and "blow" in e:
        return "first"
    if "blow" in e:
        return "blow"
    if "dive" in e or "sound" in e:
        return "dive"
    if e in ("end", "stop", "stopped", "lost") or e.startswith(("end ", "stop", "lost")):
        return "end"
    return ""
SIG = _c("SigNo", "link", "SigNo", target="sightings", required=True, from_selection=True,
         help="The sighting (SigNo) this row belongs to. A resight counts for its original.")
FLIGHT = _c("Flight", "link", "Flight", target="drones", from_selection=False,
            help="The drone flight (in Drones) it was taken from, when taken by drone.")
STORAGE = ["−80 °C", "LN2", "Dry ice", "Ethanol", "Other"]

PRESETS = {
    "other_events": {                           # 0.68: events with no table of their own (in the default template)
        "key": "other_events", "label": "Events", "file": "other_events", "number": {"column": "No", "prefix": "event_"},
        "event": {"column": "EventType"},
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("EventType", "choice", "Event", list="event_types", required=True, help="What happened (Template → Dropdowns → Event types)."),
            _c("ID", help="An ID for it if it has one: a tag, a station, a sample…"),
        ]},
    "follows": {
        # 0.115: surfacing, blows and dives of a followed sighting (or of one animal of it, by Field ID); where it
        # was is a resight in Sightings (Entry → Follow → Position…). Was a general follow table (0.65–0.114).
        "key": "follows", "label": "Follow", "file": "follows", "number": {"column": "No"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True, "hidden": ["PlatformLat", "PlatformLon"]},
        "columns": [
            SIG,
            _c("FieldID", "text", "Field ID", copy_forward=True,
               help="Which animal of the sighting is followed (A, B, a photo-ID…), so animals of one sighting are "
                    "timed apart; blank for the sighting as a whole."),
            _c("FEvent", "choice", "Event", required=True, options=list(FOLLOW_EVENTS),
               help="First blow starts a surfacing; a dive ends it; End stops the follow (a later row starts it again)."),
            _c("Behavior", "multi", "Behaviors", list="behaviors", help="What it did (with Event Behavior, or on any row)."),
            _c("Obs", "choice", copy_forward=True, **OBS),
            _c("SincePrev", "derived", "Since prev", derive={"since_prev": ["SigNo", "FieldID"]},
               help="Time since the previous row of the same sighting and Field ID (on a blow: the blow interval)."),
            _c("Up", "derived", "Time up", derive={"surfacing": ["up", "FEvent", "SigNo", "FieldID"]},
               help="On a dive: how long the animal was up, from the first blow of the surfacing."),
            _c("Down", "derived", "Time down", derive={"surfacing": ["down", "FEvent", "SigNo", "FieldID"]},
               help="On a first blow: how long the dive before it lasted."),
            _c("Blows", "derived", derive={"surfacing": ["blows", "FEvent", "SigNo", "FieldID"]},
               help="The blow's number in its surfacing; on a dive, the surfacing's blows."),
        ]},
    "drones": {
        "key": "drones", "label": "Drones", "file": "drones", "number": {"column": "No"},
        "event": {"type": "Drone flight"}, "per_parent": "one per event",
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
        "key": "acoustics", "label": "Acoustics", "file": "acoustics", "number": {"column": "No"},
        "event": {"type": "Acoustic drifter"}, "per_parent": "one per event",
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
        "key": "casts", "label": "Casts", "file": "casts", "number": {"column": "No"},
        "event": {"type": "CTD cast"}, "per_parent": "one per event",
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
            _c("SeaState", "choice", "Sea state", list="sea_state"),
            _c("Operator", "choice", copy_forward=True, **OBS),
            _c("Status", "choice", options=["Complete", "Partial", "Aborted", "Other"]),
        ]},
    "blow": {
        "key": "blow", "label": "Blow", "file": "blow", "number": {"column": "No"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("SampleID", label="Sample ID"), SIG, FLIGHT,
            _c("Plates", "int"), _c("Exhalations", "int"),
            _c("Quality", "choice", options=["Good", "Fair", "Poor", "None visible"]),
            _c("Storage", "choice", options=STORAGE),
            _c("Collector", "choice", **OBS),
        ]},
    "poop": {
        "key": "poop", "label": "Poop", "file": "poop", "number": {"column": "No"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            _c("SampleID", label="Sample ID"), SIG, FLIGHT,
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
        "key": "biopsy", "label": "Biopsy", "file": "biopsy", "number": {"column": "No"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True},
        "columns": [
            SIG, FLIGHT,
            _c("SampleID", label="Sample ID", help="Only when a sample was taken."),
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
    "photos": {                                # 0.71: photo and video passes of a sighting (many per sighting)
        "key": "photos", "label": "Photos", "file": "photos", "number": {"column": "No"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "notes": True},
        "columns": [
            SIG,
            _c("Camera", "choice", "Camera", options=["Camera 1", "Camera 2", "Drone", "Phone", "Other"], copy_forward=True, required=True,
               help="The camera or device (change the choices in Template → Tables → Photos)."),
            _c("FrameStart", "int", "First frame", help="The number of the pass's first frame (image or clip)."),
            _c("FrameEnd", "int", "Last frame", help="The number of its last frame."),
            _c("ImageCode", "multi", "Image code", options=["Left head", "Left body", "Right head", "Right body", "Dorsal flukes",
                                                             "Ventral flukes", "Belly", "Dorsal fin", "Head (top)", "Peduncle", "Other"],
               help="What the frames show (optional; several can be chosen)."),
            _c("Photographer", "choice", copy_forward=True, **OBS),
        ]},
    "matching": {                              # 0.102: which known individual was in which sighting (a catalog list)
        "key": "matching", "label": "Matching", "file": "matching", "number": {"column": "No", "prefix": "match_"},
        "per_parent": "many per sighting",
        "standard": {"time": True, "position": True, "heading": False, "notes": True, "hidden": ["PlatformLat", "PlatformLon"]},
        "columns": [
            SIG,
            _c("FieldID", "derived", "Field ID", derive={"from_link": ["SigNo", "FieldID"]},
               help="The sighting's Field ID (follows the sighting)."),
            _c("WhaleID", "choice", "Whale ID", list="whale_catalog", required=True,
               help="The individual (from Template → Dropdowns → Whale catalog)."),
            _c("WhaleName", "derived", "Name", derive={"from_list": ["WhaleID", "whale_name"]},
               help="Copied from the catalog when the Whale ID is chosen."),
            _c("Sex", "derived", derive={"from_list": ["WhaleID", "sex"]}, help="Copied from the catalog when the Whale ID is chosen."),
            _c("SampleNeed", "derived", "Sample need", derive={"from_list": ["WhaleID", "sample_need"]},
               help="Copied from the catalog when the Whale ID is chosen."),
            _c("Confidence", "choice", options=["Definite", "Probable", "Possible"]),
            _c("MatchedBy", "choice", "Matched by", **OBS),
        ]},
}
PRESET_ORDER = ["other_events", "follows", "drones", "acoustics", "casts", "blow", "poop", "biopsy", "photos", "matching"]
# 0.102: the drop-down list a preset needs (added, empty, with the table when the template has no list of that key)
PRESET_LISTS = {
    "matching": {"key": "whale_catalog", "label": "Whale catalog", "hide": ["code", "definition"], "columns": [
        {"key": "whale_name", "label": "Name", "type": "text", "picker": True},
        {"key": "sex", "label": "Sex", "type": "choice", "options": ["M", "F", "X"], "picker": True},
        {"key": "sample_need", "label": "Sample need", "type": "multi", "picker": True},
    ], "rows": []},
}
# the event types of the presets' tables (in the default event types since 0.65; 0.68: they colour the map)
PRESET_EVENT_TYPES = {"Drone flight": ("darkviolet", "UAS"), "Acoustic drifter": ("deepskyblue", "ACDR"), "CTD cast": ("blue", "CTD")}


def preset(key: str) -> dict:
    return copy.deepcopy(PRESETS[key])


# -------------------------------------------------------------- 0.69: Sightings and Effort
# Their columns can be changed in Template → Tables too, within limits:
#   core      always there; only its label can change (the CSV name never does)
#   feature   can be switched off (left out of the CSV), renamed (label only) or made required
#   position  Effort's watch positions (Port, Recorder, Starboard…): a list of the template, added or removed
#   own       the team's own columns, as in a table of its own (no links or calculated columns)
#   fixed     internal ones the designer doesn't show (RowID, VesHdg, Voice, Map)
# A tables.json item {"key": "sightings", "builtin": true, "columns": [...]} holds them, in their order; it's left
# out of the file when it's the same as the default.
EDITABLE = ("sightings", "effort", "events", "recordings", "images")
DATA_EDITABLE = ("sightings", "effort")          # those with Default columns, Mandatory and watch positions
# 0.70.3: Events and Recordings: their columns can be relabelled, and columns added: Events shows the column of that
# name from each event table ("pulled"); Recordings stores its custom columns in the recordings CSV
DERIVED_EDITABLE = ("events", "recordings", "images")      # 0.101: Images like Audio
FIXED_COLS = {"RowID", "VesHdg", "Voice", "Map"}
CORE = {"sightings": ("SightNo", "DateTime", "PlatformLat", "PlatformLon", "Species", "Count", "SigLat", "SigLon", "Notes"),
        "effort": ("DateTime", "PlatformLat", "PlatformLon", "Effort", "Notes")}
POSITIONS = ("Port", "Recorder", "Starboard")          # Effort's default watch positions
# columns switched on and off together (Ref goes with Bearing, Unit with Dist…)
GROUPS = {"sightings": {"Bearing": "bearing", "BrgRef": "bearing", "Distance": "bearing", "DistUnit": "bearing",
                        "AnHead": "anhead", "AnHeadRef": "anhead"},
          "effort": {"Glare": "glare", "GlareStart": "glare", "GlareEnd": "glare", "GlareRef": "glare"}}
GROUP_LABELS = {"bearing": "Bearing, Ref, Dist and Unit", "glare": "Glare, Gstart, Gend and Gref", "anhead": "AnHead and AnHRef"}
# the built-in columns that may be blank (all the others are required by default; the Error check's old rule)
NOT_REQUIRED = {"sightings": {"Behaviors", "Cue", "Bearing", "BrgRef", "Distance", "DistUnit", "Altitude", "ResightOf", "FieldID", "Notes",
                              "AnHead", "AnHeadRef"},
                "effort": {"Notes", "GlareStart", "GlareEnd", "GlareRef", "Transect", "Area", "Stratum", "Altitude"}}
OWN_TYPES = ("text", "int", "float", "choice", "multi", "bool", "time", "lat", "lon")


def base_columns(tab: str) -> list[dict]:
    """The built-in columns as schema.py defines them (copied when schema.py is first loaded)."""
    return schema.BASE_COLUMNS[tab]


def kind(tab: str, key: str) -> str:
    if key in FIXED_COLS:
        return "fixed"
    if tab in DERIVED_EDITABLE:
        c = next((c for c in base_columns(tab) if c["key"] == key), None)
        return "fixed" if c is None or c.get("hidden") else "core"
    if key in CORE[tab]:
        return "core"
    if tab == "effort" and key in POSITIONS:
        return "position"
    return "feature"


def copyable(c: dict) -> bool:
    """0.84: an Effort column whose Copy forward can be set: not one Spyhop fills (Time, position, Seg, the status)."""
    return not (c.get("auto") or c.get("readonly") or c["key"] in ("Effort",) or c["type"] in ("seq", "hidden", "id"))


def builtin_default(tab: str) -> dict:
    """A built-in table's columns as they come, in the form an item of tables.json has."""
    cols = []
    for c in base_columns(tab):
        k = kind(tab, c["key"])
        if k == "fixed":
            continue
        d = {"key": c["key"], "label": c["label"],
             "required": tab in DATA_EDITABLE and c["key"] not in NOT_REQUIRED[tab] and not c.get("readonly")}
        if k == "position":
            d["position"] = True
        if k == "feature" and c.get("off"):          # 0.75: off in the default template (Transect)
            d["off"] = True
        cols.append(d)
    return {"key": tab, "builtin": True, "columns": cols}


def builtin_info(tab: str) -> dict:
    """For Template → Tables: each built-in column's kind, default label, help and group."""
    out = {}
    for c in base_columns(tab):
        k = kind(tab, c["key"])
        if k != "fixed":
            out[c["key"]] = {"kind": k, "label": c["label"], "help": c.get("help", ""), "type": c["type"],
                             "group": GROUPS.get(tab, {}).get(c["key"], ""), "readonly": bool(c.get("readonly")),
                             # 0.84: Effort: copied to the next row (Template → Tables → Effort: Copy forward)
                             "copy": bool(c.get("copy")), "copyable": tab == "effort" and copyable(c),
                             "hidden": bool(c.get("hidden_by_default"))}     # 0.97: hidden in the table to start with
    return out


def clean_builtin(t: dict, lists, problems: list[str]) -> dict:
    """A Sightings or Effort item of tables.json, checked (problems added) and complete: every core and
    feature column is in it (one left out comes back where it was), in the item's order."""
    tab = t["key"]
    title = schema.TABS[tab]["title"] if tab in schema.TABS else tab.title()
    where = f"Table “{title}”"
    base = {c["key"]: c for c in builtin_default(tab)["columns"]}
    used = {c["key"] for c in base_columns(tab)} | STANDARD_KEYS
    out, seen = [], set()
    for ci, c in enumerate(t.get("columns") or [], 1):
        if not isinstance(c, dict):
            problems.append(f"{where}, column {ci}: not an object.")
            continue
        k = str(c.get("key") or "").strip()
        label = re.sub(r"\s+", " ", str(c.get("label") or "")).strip()[:30]
        if k in seen:
            problems.append(f"{where}: the column “{k}” is listed twice.")
            continue
        if k in base and c.get("type"):
            problems.append(f"{where}: “{k}” is one of its built-in columns: give your own column another CSV name.")
            continue
        if k in base:
            b = base[k]
            d = {"key": k, "label": label or b["label"], "required": bool(c.get("required", b["required"]))}
            if kind(tab, k) == "feature" and c.get("off"):
                d["off"] = True
            if b.get("position"):
                d["position"] = True
            sb = next(x for x in base_columns(tab) if x["key"] == k)
            if tab == "effort" and "copy" in c and copyable(sb) and bool(c["copy"]) != bool(sb.get("copy")):
                d["copy"] = bool(c["copy"])         # 0.84: Copy forward changed from its default
            if "hidden_by_default" in c and bool(c["hidden_by_default"]) != bool(sb.get("hidden_by_default")):
                d["hidden_by_default"] = bool(c["hidden_by_default"])     # 0.97: Hidden changed from its default
        elif tab in ("recordings", "images") and not c.get("type"):
            continue                # 0.122: a built-in column Spyhop no longer shows (Audio's Alt, For), from an older template
        elif k in FIXED_COLS:
            problems.append(f"{where}: “{k}” is one of Spyhop's own columns and can't be changed.")
            continue
        elif tab == "events":                    # 0.70.3: a column of that name from each event table
            if not KEY_RE.match(k) or k in used:
                problems.append(f"{where}: the column “{label or k}” needs the CSV name of a column of the event tables "
                                "(letters, digits and _), not one Events already has.")
                continue
            d = {"key": k, "label": label or k, "pulled": True}
        elif c.get("position"):
            if tab != "effort":
                problems.append(f"{where}: only Effort has watch positions.")
                continue
            if not KEY_RE.match(k) or k in used:
                problems.append(f"{where}: the watch position “{label or k}” needs a CSV name of its own (letters, digits and _, starting with a letter).")
                continue
            d = {"key": k, "label": label or k, "required": bool(c.get("required", True)), "position": True}
            if "copy" in c and not c["copy"]:
                d["copy"] = False
        else:
            d = _clean_col(c, ci, where, problems, lists, {}, set(used), types=OWN_TYPES)
            if d is None:
                continue
        if c.get("off") and k not in base:         # 0.88: any column but a required one can be switched off
            d["off"] = True
        if c.get("hidden_by_default") and k not in base:      # 0.97: hidden in the table until Columns… shows it
            d["hidden_by_default"] = True
        used.add(k)
        seen.add(k)
        out.append(d)
    # a core or feature column left out comes back, after the column it follows by default
    order = [c["key"] for c in builtin_default(tab)["columns"]]
    for i, k in enumerate(order):
        if k in seen or base[k].get("position"):
            continue
        prev = next((p for p in reversed(order[:i]) if p in seen), None)
        at = next((j + 1 for j, x in enumerate(out) if x["key"] == prev), 0) if prev else 0
        out.insert(at, dict(base[k]))
        seen.add(k)
    # columns that go together are on or off together
    for g in set(GROUPS.get(tab, {}).values()):
        mem = [d for d in out if GROUPS[tab].get(d["key"]) == g]
        off = any(d.get("off") for d in mem)
        for d in mem:
            if off:
                d["off"] = True
            else:
                d.pop("off", None)
    return {"key": tab, "builtin": True, "columns": out}


def builtin_items(tabs: list[dict]) -> dict[str, dict]:
    """The Sightings and Effort items of a list of tables (cleaned), the default for one not there."""
    have = {t["key"]: t for t in tabs if t.get("builtin")}
    return {k: have.get(k) or builtin_default(k) for k in EDITABLE}


def builtin_schema(tab: str, item: dict) -> tuple[list[dict], list[str], dict]:
    """(schema columns, the switched-off columns' keys, fixed lists) for Sightings or Effort as the item has it.
    The fixed columns keep their places: RowID first, VesHdg after Lon, Voice and Map last."""
    base = {c["key"]: c for c in base_columns(tab)}
    cols, off, fixed = [copy.deepcopy(base["RowID"])], [], {}
    for d in item["columns"]:
        k = d["key"]
        if d.get("off"):
            off.append(k)
            continue
        if k in base:
            c = copy.deepcopy(base[k])
            c["label"] = d["label"]
        elif d.get("pulled"):                     # 0.70.3: Events: the event tables' column of that name
            c = schema.col(k, "text", d["label"], readonly=True, help=f"The {k} column of each event's own table (blank where its table has none).")
            c["pulled"] = True
        elif d.get("position"):
            c = schema.col(k, "choice", d["label"], list="crew", help=f"Observer at the {d['label']} position. List: Template → Dropdowns → Crew.")
        else:
            c = _schema_col(tab, d, fixed)
            c["own"] = True
        c["required"] = bool(d.get("required"))
        if d.get("position"):
            c["position"] = True
        if "copy" in d and not c.get("own"):          # 0.84: Effort's Copy forward
            c["copy"] = bool(d["copy"])
        if "hidden_by_default" in d:                  # 0.97: hidden in the table to start with (Template → Tables)
            c["hidden_by_default"] = bool(d["hidden_by_default"])
        cols.append(c)
        if k == "PlatformLon" and "VesHdg" in base:
            cols.append(copy.deepcopy(base["VesHdg"]))
    if "VesHdg" in base and not any(c["key"] == "VesHdg" for c in cols):
        cols.insert(1, copy.deepcopy(base["VesHdg"]))
    # the other fixed columns (the hidden ones of Events and Recordings) keep their place, after the column they
    # follow in schema.py (so the CSVs keep their order); Voice and Map last
    order = list(base)
    for i, k in enumerate(order):
        if kind(tab, k) != "fixed" or k in ("Voice", "Map") or any(c["key"] == k for c in cols):
            continue
        prev = next((p for p in reversed(order[:i]) if any(c["key"] == p for c in cols)), None)
        at = next((j + 1 for j, c in enumerate(cols) if c["key"] == prev), len(cols))
        cols.insert(at, copy.deepcopy(base[k]))
    cols += [copy.deepcopy(base[k]) for k in ("Voice", "Map") if k in base]
    return cols, off, fixed


# -------------------------------------------------------------- checking a tables.json
def _bool(v, default=False) -> bool:
    return default if v is None else bool(v)


def clean(doc, lists: dict | None = None, event_types: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """(tables, problems). lists: the Dropdowns lists' names (a choice column's list must be one of them or a
    fixed list); event_types: the names in the Event types list (an owned event type should be there)."""
    problems: list[str] = []
    if isinstance(doc, dict):
        items = doc.get("tables", [])
        own, lprobs = clean_lists(doc.get("lists"))          # 0.73: the team's own lists
        problems.extend(lprobs)
        own_lists = own
        if lists is not None:
            lists = set(lists) | {x["key"] for x in own}
    else:
        items, own_lists = doc, []
    if not isinstance(items, list):
        return [], ["tables.json should hold {\"tables\": [ … ]}."]
    out, keys, files, owned = [], set(), set(), {}
    # 0.68: links may point at any table of the file: their keys and columns, known first
    known_tables = {str(t.get("key") or "").strip().lower(): t for t in items if isinstance(t, dict)}
    builtins = {}
    for ti, t in enumerate(items, 1):
        if not isinstance(t, dict):
            problems.append(f"Table {ti} isn't an object.")
            continue
        where = f"Table {ti}"
        key = str(t.get("key") or "").strip().lower()
        if key in EDITABLE:                         # 0.69: Sightings or Effort
            if key in builtins:
                problems.append(f"Table “{key.title()}” is listed twice.")
            builtins[key] = clean_builtin({**t, "key": key}, lists, problems)
            continue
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
        if file in files or file in ("sightings", "effort", "events", "track", "metadata", "nmea", "recordings", "audio", "images", "template", "tables"):
            problems.append(f"{where}: the file name part “{file}” is taken.")
        files.add(file)
        num = t.get("number") if isinstance(t.get("number"), dict) else {}
        ncol = str(num.get("column") or "No").strip()          # 0.94: No by default (0.87–0.93: ID)
        if not KEY_RE.match(ncol) or ncol in STANDARD_KEYS:
            problems.append(f"{where}: the number column “{ncol}” needs a plain name (letters, digits, _), not a standard column.")
        # 0.94: the prefix shows where a row is referred to outside its table (links, the Log, the map): the table's
        # key and _ unless set ("" for none). 0.93: letters, shown in the table too; 0.90–0.92: none.
        npre = str(num["prefix"] if "prefix" in num and num["prefix"] is not None else f"{key}_").strip()
        if npre and not PREFIX_RE.match(npre):
            problems.append(f"{where}: the prefix “{npre}” can't have spaces, ; , or # (up to 24 characters), e.g. drone_ for drone_1.")
        std_in = t.get("standard") if isinstance(t.get("standard"), dict) else {}
        std = {k: _bool(std_in.get(k), d) for k, d in (("time", True), ("position", True), ("notes", True))}
        std["heading"] = False                      # 0.88: no VesHdg in the template's tables (0.69.1–0.87: with the position)
        # 0.98: which of the standard columns start hidden in the table (Template → Tables → Hidden; still recorded):
        # the platform position by default (0.71–0.97: a "position hidden" tick, off by default)
        present = [k for k, on in (("DateTime", std["time"]), ("PlatformLat", std["position"]), ("PlatformLon", std["position"]),
                                   ("Notes", std["notes"])) if on]
        hid_in = std_in.get("hidden")
        std["hidden"] = ([k for k in present if k in hid_in] if isinstance(hid_in, list)
                         else [k for k in present if k in ("PlatformLat", "PlatformLon")])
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
                    problems.append(f"{where}: the event type “{et}” isn't in Template → Dropdowns → Event types (add it there first).")
                owned[et] = label
                ev = {"type": et}
        cols, ckeys = [], {ncol}
        for ci, c in enumerate(t.get("columns") or [], 1):
            d = _clean_col(c, ci, where, problems, lists, known_tables, ckeys)
            if d is not None:
                cols.append(d)
        # derived columns refer to columns of this table
        for d in cols:
            der = d.get("derive") or {}
            for ref in (der.get("duration") or []) + (der.get("since_prev") or []) + (der.get("position_at") or [])[:1] + (der.get("surfacing") or [])[1:]:
                if ref not in ckeys and ref not in ("DateTime",):
                    problems.append(f"{where}, column “{d['label']}”: “{ref}” isn't a column of this table.")
            for ref in (der.get("duration") or []) + (der.get("position_at") or [])[:1]:
                rc = next((x for x in cols if x["key"] == ref), None)
                if rc is not None and rc["type"] != "time":
                    problems.append(f"{where}, column “{d['label']}”: “{ref}” isn't a time column.")
            # 0.102: copied from a list (a choice column of one of the team's own lists) or a linked row (a link column)
            if der.get("from_list") or der.get("from_link"):
                src, fld = der.get("from_list") or der.get("from_link")
                rc = next((x for x in cols if x["key"] == src), None)
                if der.get("from_list"):
                    own = {x["key"]: x for x in own_lists or []}
                    if rc is None or rc["type"] != "choice" or rc.get("list") not in own:
                        problems.append(f"{where}, column “{d['label']}”: “{src}” isn't a choice column from one of your own lists (Template → Dropdowns).")
                    elif fld not in ["name", "code", "definition"] + [c["key"] for c in own[rc["list"]].get("columns", [])]:
                        problems.append(f"{where}, column “{d['label']}”: the list {own[rc['list']]['label']} has no column “{fld}”.")
                elif rc is None or rc["type"] != "link":
                    problems.append(f"{where}, column “{d['label']}”: “{src}” isn't a link column (one row) of this table.")
        mp = clean_map(t.get("map"), ev, std, where, problems)
        out.append({"key": key, "label": label, "file": file, "number": {"column": ncol, "prefix": npre},
                    **({"event": ev} if ev else {}), **({"map": mp} if mp else {}),
                    "per_parent": str(t.get("per_parent") or "")[:40],         # 0.70.2: no description
                    "standard": std, "columns": cols})
    # 0.69: Sightings and Effort first, and only when they differ from the default
    return [b for k, b in builtins.items() if b != builtin_default(k)] + out, problems


def clean_map(m, ev, std, where, problems) -> dict | None:
    """0.92: whether a table's events go on the map (only tables whose rows are events): {"column": a Map column (to
    choose row by row; default on), "default": its value for new rows ("1" or "0")}. 0.93: always at the platform
    position (0.92: a "Map from" choice). Without a Map column the table's events aren't on the map; a row with no
    platform position isn't drawn (no fallback)."""
    if not ev:
        return None
    m = m if isinstance(m, dict) else {}
    out = {"column": _bool(m.get("column"), True), "default": "0" if str(m.get("default", "1")) in ("0", "False", "false") else "1"}
    if out["column"] and not std.get("position"):
        problems.append(f"{where}: its events are put on the map at the platform position, which it doesn't record: "
                        "switch the position on, or untick Map column.")
    return out


def _clean_col(c, ci, where, problems, lists, known_tables, ckeys, types=TYPES):
    """One column of a table's own: its cleaned definition, or None (problems added). ckeys: the keys used so far."""
    from . import rules as R
    if not isinstance(c, dict):
        problems.append(f"{where}, column {ci}: not an object.")
        return None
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
    if ty not in types:
        problems.append(f"{cw}: " + (f"unknown type “{ty}”." if ty not in TYPES else f"a “{TYPE_LABELS[ty]}” column can't be added to this table."))
        return None
    d = {"key": ck, "label": cl, "type": ty}
    for k in ("required", "copy_forward", "hidden_by_default", "now_button", "na", "from_selection"):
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
                problems.append(f"{cw}: its condition “{wh}” can't be read ({e}). Write it as in Template → Rules, e.g. EventType is Drone flight.")
        if wh:
            d["where"] = wh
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
        elif "surfacing" in der:                # 0.115: time up / time down / blows, from an event column
            sf = [str(x).strip() for x in der["surfacing"]] if isinstance(der["surfacing"], list) else []
            if len(sf) < 2 or sf[0] not in SURFACING_WHAT or not sf[1]:
                problems.append(f"{cw}: say what it works out (time up, time down or blows) and which column holds the events.")
            d["derive"] = {"surfacing": (sf + ["up", ""])[:2] if len(sf) < 2 else sf}
        elif "from_list" in der or "from_link" in der:
            # 0.102: copied from the list entry chosen in another column (when it's chosen), or from the row a link
            # column points at (kept up to date)
            k = "from_list" if "from_list" in der else "from_link"
            pr = der[k] if isinstance(der[k], list) else []
            if len(pr) != 2 or not all(str(x).strip() for x in pr):
                problems.append(f"{cw}: say which column it copies from and what it copies.")
            d["derive"] = {k: [str(x).strip() for x in pr[:2]] + [""] * (2 - len(pr[:2]))}
        elif "position_at" in der:              # 0.89: the platform's latitude or longitude at a time column's time
            pa = der["position_at"] if isinstance(der["position_at"], list) else []
            if len(pa) != 2 or not str(pa[0]).strip() or pa[1] not in ("lat", "lon"):
                problems.append(f"{cw}: a position at a time needs a time column and latitude or longitude.")
            d["derive"] = {"position_at": [str(pa[0]).strip() if pa else "", pa[1] if len(pa) > 1 and pa[1] in ("lat", "lon") else "lat"]}
        else:
            problems.append(f"{cw}: say what it works out (a duration, the time since the previous row, a position at a time, a surfacing's times or blows, or a value copied from a list or a linked row).")
    if c.get("fill"):                       # 0.79: an instrument reading (spyhop/fill.py)
        from . import fill as FILL
        fl, unit, prob = FILL.clean(c["fill"], c.get("unit"))
        if ty != "float":
            problems.append(f"{cw}: an instrument reading is a decimal-number column.")
        elif prob:
            problems.append(f"{cw}: {prob}")
        if fl:
            d["fill"], d["unit"] = fl, unit
    if c.get("suggest"):                    # Phase 2 of the custom tables spec: kept, not used yet
        d["suggest"] = str(c["suggest"])[:100]
    return d


# 0.73: the team's own drop-down lists (Template → Dropdowns → + New list), kept in tables.json beside the tables
# ({"tables": [...], "lists": [{"key", "label", "rows": [{"name", "code", "definition"}]}]}), for the template's
# tables' choice columns. Like every list they end with Other, the placeholder for what's missing.
LIST_COLUMNS = ["name", "code", "definition"]
LIST_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,29}$")


def list_key(label: str) -> str:
    k = re.sub(r"[^a-z0-9]+", "_", str(label or "").lower()).strip("_")[:30]
    return k if k and k[0].isalpha() else f"list_{k}"[:30]


def clean_lists(items, taken=()) -> tuple[list[dict], list[str]]:
    """(lists, problems). taken: names of the built-in lists (a list can't use one)."""
    out, problems, keys, labels = [], [], set(), set()
    if items is None:
        return [], []
    if not isinstance(items, list):
        return [], ["tables.json's lists should be a list."]
    for i, x in enumerate(items, 1):
        if not isinstance(x, dict):
            problems.append(f"List {i} isn't an object.")
            continue
        label = str(x.get("label") or "").strip()[:40]
        key = str(x.get("key") or list_key(label)).strip().lower()
        where = f"List “{label or key or i}”"
        if not label:
            problems.append(f"List {i} has no name.")
        if not LIST_KEY_RE.match(key):
            problems.append(f"{where}: its key “{key}” must start with a letter and use only a–z, 0–9 and _.")
        elif key in taken or key in schema.FIXED_LISTS or key in ("shortcuts", "rules", "waypoints"):    # 0.103: <key>.csv
            problems.append(f"{where}: “{key}” is the name of one of Spyhop's own lists.")
        elif key in keys:
            problems.append(f"{where}: the key “{key}” is used by another list.")
        if label and label.lower() in labels:
            problems.append(f"{where}: another list has that name.")
        keys.add(key)
        labels.add(label.lower())
        lcols = _clean_list_columns(x.get("columns"), where, problems)          # 0.102: columns of the list's own
        main, problems = problems, []           # the rows' problems: the first 12 (a catalog may have hundreds)
        rows, seen = [], {}
        for j, r in enumerate(x.get("rows") or [], 1):
            src = r or {}
            r = {c: str(src.get(c, "") or "").strip() for c in LIST_COLUMNS}
            for lc in lcols:
                v = _list_value(lc, src.get(lc["key"], ""))
                r[lc["key"]] = v
                if v and lc["type"] == "number" and _num(v) is None:
                    problems.append(f"{where}, row {j}: {lc['label']} “{v}” isn't a number.")
                elif v and lc.get("options") and lc["type"] in ("choice", "multi"):
                    bad = [p for p in (v.split("; ") if lc["type"] == "multi" else [v]) if p not in lc["options"]]
                    if bad:
                        problems.append(f"{where}, row {j}: {lc['label']} “{'; '.join(bad)}” isn't one of its choices ({', '.join(lc['options'])}).")
            if not any(r.values()):
                continue
            # 0.113: Shown (in the drop-down; an entry not shown is still valid and found by typing): yes or no
            sh = str(src.get("shown", "") or "").strip().lower()
            if sh in ("", "yes", "y", "1", "true", "x", "✓"):
                r["shown"] = "yes"
            elif sh in ("no", "n", "0", "false"):
                r["shown"] = "no"
            else:
                r["shown"] = "yes"
                problems.append(f"{where}, row {j}: Shown must be yes or no.")
            if not r["name"]:
                problems.append(f"{where}, row {j}: the name is empty.")
                continue
            if re.search(r";", r["name"]):
                problems.append(f"{where}, row {j}: a name can't contain ; (it separates several choices).")
            if r["name"].lower() == "other":
                r["name"] = "Other"
            if r["name"].lower() in seen:
                problems.append(f"{where}, row {j}: “{r['name']}” is already in row {seen[r['name'].lower()]}.")
            seen[r["name"].lower()] = j
            rows.append(r)
        main += problems[:12] + ([f"{where}: and {len(problems) - 12} more problems."] if len(problems) > 12 else [])
        problems = main
        other = next((r for r in rows if r["name"] == "Other"), None) or \
            {"name": "Other", "code": "OTH", "definition": "Not in the list: fill in the right entry after the survey.", "shown": "yes"}
        rows = [r for r in rows if r is not other] + [other]          # always there, and last
        hide = [k for k in ("code", "definition") if k in (x.get("hide") or [])]        # 0.105: Code / Definition not used
        if hide:
            for r in rows:
                if r["name"] != "Other":
                    for k in hide:
                        r[k] = ""
        out.append({"key": key, "label": label, **({"hide": hide} if hide else {}), **({"columns": lcols} if lcols else {}), "rows": rows})
    return out, problems


LIST_COL_TYPES = {"text": "Text", "number": "Number", "choice": "One choice", "multi": "Several choices"}
LIST_COL_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,29}$")
LIST_COL_RESERVED = {"name", "code", "definition", "shown", "color", "group", "other"}


def _num(v: str) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _list_value(lc: dict, v) -> str:
    """A cell of a list's own column, tidied: trimmed; several choices separated by "; " (a comma too)."""
    v = str(v if v is not None else "").strip()
    if lc["type"] == "multi" and v:
        return "; ".join(dict.fromkeys(p.strip() for p in re.split(r"[;,]", v) if p.strip()))
    if lc["type"] == "number" and v:
        n = _num(v)
        return (str(int(n)) if n is not None and n == int(n) and "." not in v else v) if n is not None else v
    return v


def _clean_list_columns(items, where, problems) -> list[dict]:
    """0.102: a list's columns of its own, beyond Label, Code and Definition (Name, Sex… of a catalog):
    [{key, label, type: text|number|choice|multi, options (choices; none: any value), picker (shown in the drop-down)}]."""
    out, keys, labels_seen = [], set(), set()
    if not isinstance(items, list):
        return out
    for i, c in enumerate(items, 1):
        if not isinstance(c, dict):
            continue
        label = str(c.get("label") or "").strip()[:30]
        key = str(c.get("key") or list_key(label)).strip().lower()
        cw = f"{where}, column “{label or key or i}”"
        if not label:
            problems.append(f"{where}, column {i}: it has no name.")
        if not LIST_COL_KEY_RE.match(key):
            problems.append(f"{cw}: its key “{key}” must start with a letter and use only a–z, 0–9 and _.")
        elif key in LIST_COL_RESERVED:
            problems.append(f"{cw}: “{key}” is taken (Label, Code and Definition are always there).")
        elif key in keys:
            problems.append(f"{cw}: another column has the key “{key}”.")
        keys.add(key)
        if label.lower() in ("label", "code", "definition") or label.lower() in labels_seen:
            problems.append(f"{cw}: another column is called “{label}” (column names head the list's CSV file).")
        labels_seen.add(label.lower())
        ty = c.get("type") if c.get("type") in LIST_COL_TYPES else "text"
        d = {"key": key, "label": label or key, "type": ty}
        if ty in ("choice", "multi"):
            opts = c.get("options") or []
            if isinstance(opts, str):
                opts = re.split(r"[;,]", opts)
            opts = list(dict.fromkeys(str(o).strip() for o in opts if str(o).strip()))
            if opts:
                d["options"] = opts
        if c.get("picker"):
            d["picker"] = True
        out.append(d)
    return out


def load_lists(text: str | None) -> list[dict]:
    """The team's own lists in a tables.json text (none if it can't be read)."""
    try:
        doc = json.loads(text) if text else {}
    except ValueError:
        return []
    return clean_lists(doc.get("lists") if isinstance(doc, dict) else None)[0]


def load_text(text: str | None) -> list[dict]:
    """The tables in a tables.json text (problems are left to Template → Tables: a bad file gives no tables)."""
    if not text:
        return []
    try:
        tabs, probs = clean(json.loads(text))
    except ValueError:
        return []
    return tabs


def dump(tabs: list[dict], lists: list[dict] | None = None) -> str:
    """tables.json: the tables, and the team's own lists without their entries (0.103: each list's entries are in its
    own CSV file beside the other lists', <key>.csv: see list_csv / read_list_csv)."""
    lists = [{k: v for k, v in x.items() if k != "rows"} for x in lists or []]
    return json.dumps({"tables": tabs, **({"lists": lists} if lists else {})}, indent=2, ensure_ascii=False) + "\n"


# -------------------------------------------------------------- 0.103: a list of the team's own as a CSV file
BASE_LABELS = {"name": "Label", "code": "Code", "definition": "Definition", "shown": "Shown"}


def list_csv_header(x: dict) -> tuple[list[str], list[str]]:
    """(keys, headings) of a list's CSV file: Label, Code, Definition, then its own columns, then Shown (0.113), by
    the names shown in Template → Dropdowns. A file without a Shown column: every entry shown."""
    keys = [k for k in LIST_COLUMNS if k not in (x.get("hide") or [])] + [c["key"] for c in x.get("columns") or []] + ["shown"]   # 0.105
    return keys, [BASE_LABELS.get(k) or next(c["label"] for c in x["columns"] if c["key"] == k) for k in keys]


def list_csv(x: dict) -> str:
    """The CSV text of a list of the team's own (its entries, Other last)."""
    keys, heads = list_csv_header(x)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(heads)
    for r in x.get("rows") or []:
        w.writerow([r.get(k, "") for k in keys])
    return out.getvalue()


def read_list_csv(x: dict, text: str) -> tuple[list[dict], list[str]]:
    """The entries of a list's CSV file (as edited in a spreadsheet) by the list's column keys, and what was left out.
    A heading is a column's name as shown (Label, Code, Definition, Name, Sex…) or its key, in any case; the entries'
    labels come from the first column not matched when none is called Label."""
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return [], []
    heads = [h.strip() for h in rows[0]]
    keys, labels = list_csv_header(x)
    by_label = {lab.lower(): k for k, lab in zip(keys, labels)}
    by_key = {k.lower(): k for k in keys}
    cols, notes = {}, []
    for i, h in enumerate(heads):
        k = by_label.get(h.lower()) or by_key.get(h.lower())
        if k and k not in cols.values():
            cols[i] = k
    if "name" not in cols.values():
        free = [i for i in range(len(heads)) if i not in cols]
        if free:
            cols[free[0]] = "name"
    left = [heads[i] or f"column {i + 1}" for i in range(len(heads)) if i not in cols]
    if left:
        notes.append(f"its column{'s' if len(left) > 1 else ''} {', '.join(left)} {'aren’t' if len(left) > 1 else 'isn’t'} one of the list’s "
                     f"(add {'them' if len(left) > 1 else 'it'} with Columns… first): left out.")
    out = [{k: (r[i].strip() if i < len(r) else "") for i, k in cols.items()} for r in rows[1:]]
    return out, notes


# -------------------------------------------------------------- into schema.py's form
def option_list(table: str, col: str) -> str:
    return f"{OPTION_PREFIX}{table}.{col}"


def _schema_col(table: str, d: dict, fixed: dict) -> dict:
    """A column of a table's own (cleaned) in schema.py's form; its inline options go in fixed."""
    ty = d["type"]
    stype = {"time": "datetime", "derived": "text"}.get(ty, ty)
    if ty == "derived" and (d.get("derive") or {}).get("position_at"):           # 0.89: shown as a position
        stype = d["derive"]["position_at"][1]
    lst = d.get("list")
    if d.get("options"):
        lst = option_list(table, d["key"])
        fixed[lst] = list(d["options"])
    label = d["label"] + (f" ({d['unit']})" if d.get("unit") else "")
    c = schema.col(d["key"], stype, label, list=lst, copy=bool(d.get("copy_forward")),
                   help=d.get("help", ""), readonly=ty == "derived", na=bool(d.get("na")), width=110 if ty in ("links", "multi") else None)
    for k in ("target", "where", "derive", "now_button", "required", "from_selection", "hidden_by_default", "group", "unit",
              "fill"):
        if k in d:
            c[k] = d[k]
    c["required"] = bool(d.get("required"))
    c["custom_type"] = ty
    if ty == "bool":                       # 0.88: the team's yes/no columns hold yes or no (no when unticked, not blank)
        c["yesno"], c["default"] = True, "no"
    return c


def schema_tab(t: dict) -> tuple[dict, dict[str, list[str]]]:
    """(schema tab, fixed lists for its inline options)."""
    col = schema.col
    std = t["standard"]
    n = t["number"]
    fixed = {}
    cols = [col("RowID", "hidden", "RowID", hidden=True, copy=False)]
    pre = n.get("prefix", "")
    # 0.94: the row's identifier: 1, 2, 3… for new rows; it can be changed by hand (1B, 2P…). Outside the table it's
    # shown with the prefix (drones_1).
    cols.append(col(n["column"], "seq", n["column"], width=60, copy=False,
                    help="The row's number (1, 2, 3… for new rows; you can type another, e.g. 1B)"
                         + (f". Elsewhere (links, the Log, the map) it's shown as {pre}1." if pre else ".")))
    if std["time"]:
        cols.append(col("DateTime", "datetime", "Time", auto=True, copy=False, help="When the row was added (it can be corrected)."))
    if std["position"]:
        cols.append(col("PlatformLat", "lat", "PlatformLat", copy=False, help="Vessel latitude when the row was added."))
        cols.append(col("PlatformLon", "lon", "PlatformLon", copy=False, help="Vessel longitude when the row was added."))
    if std["heading"]:
        cols.append(col("VesHdg", "float", "VesHdg", hidden=True, copy=False))
    for c in cols:                              # 0.98: standard columns hidden in the table to start with
        if c["key"] in std.get("hidden", ()):
            c["hidden_by_default"] = True
    for d in t["columns"]:
        cols.append(_schema_col(t["key"], d, fixed))
    if std["notes"]:
        cols.append(col("Notes", "text", "Notes", width=220, copy=False, help="Free-text notes."))
        if "Notes" in std.get("hidden", ()):
            cols[-1]["hidden_by_default"] = True
    # 0.68: rows of these tables can be recorded by voice too
    cols.append(col("Voice", "text", "Voice", hidden=True, readonly=True, copy=False, help=schema.VOICE_HELP))
    ev = t.get("event") or {}
    mp = t.get("map") if ev else None
    if mp and mp.get("column"):             # 0.92: a Map column chooses which of its events are on the map
        cols.append(col("Map", "bool", "Map", default=mp.get("default", "1"), width=40, copy=False,
                        help="Show this row's event on the map (at the platform position; nowhere if it's blank). "
                             "New rows start " + ("on" if mp.get("default", "1") == "1" else "off") + " (Template → Tables)."))
    tab = {"title": t["label"], "custom": True, "columns": cols, "seq": n["column"], "prefix": pre, "file": t["file"],
           "per_parent": t.get("per_parent", ""),
           "event": dict(ev), "event_type": ev.get("type", ""), "event_column": ev.get("column", ""),
           "map": dict(mp) if mp and mp.get("column") else None}
    return tab, fixed


if schema.BASE_COLUMNS is None:          # imported before schema.py finished (it imports this module)
    schema._finish()
