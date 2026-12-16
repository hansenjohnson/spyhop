"""Data folder layout, user-editable config CSVs, and settings."""
from __future__ import annotations

import csv
import io
import json
import os
import platform
import re
from pathlib import Path

from . import schema

APP_DIR_NAME = "Spyhop"


def _base_dir() -> Path:
    system = platform.system()
    if system == "Windows":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))


def clean_timezone(v) -> str:
    """Settings → General → Clock: 'local' (the computer's), 'UTC', 'auto' (from the platform's position)
    or a fixed offset such as 'UTC-04:00'. Anything else (older IANA names) becomes 'local'."""
    from .tzguess import parse_offset, offset_name
    v = str(v or "").strip()
    if v in ("local", "auto"):
        return v
    if v.upper() in ("UTC", "Z", "GMT", "UTC+00:00", "UTC-00:00"):
        return "UTC"
    z = parse_offset(v)
    if z is not None:
        return offset_name(z.utcoffset(None).total_seconds() / 3600)
    return "local"


def default_data_dir() -> Path:
    """Spyhop's own folder (SPYHOP_DATA_DIR, else the system's place for application data)."""
    env = os.environ.get("SPYHOP_DATA_DIR")
    return Path(env).expanduser() if env else _base_dir() / APP_DIR_NAME


# 0.75: the coded lists carry a code per entry (standard sightings-database codes; a small set as the defaults, a
# template can bring full lists). Tables store the labels (name); an export can swap in the codes. Codes may repeat
# (several labels can export as one code); labels may not.
DEFAULT_LISTS: dict[str, tuple[list[str], list[list[str]]]] = {
    # group: a heading in the drop-down; shown: no = left out of the drop-down (still valid; found by typing)
    "species": (["name", "code", "definition", "group", "scientific_name", "shown", "color"], [
        ["North Atlantic right whale", "RIWH", "", "Large whales", "Eubalaena glacialis", "yes", "red"],
        ["Humpback whale", "HUWH", "", "Large whales", "Megaptera novaeangliae", "yes", "darkorange"],
        ["Fin whale", "FIWH", "", "Large whales", "Balaenoptera physalus", "yes", "royalblue"],
        ["Sei whale", "SEWH", "", "Large whales", "Balaenoptera borealis", "yes", "teal"],
        ["Blue whale", "BLWH", "", "Large whales", "Balaenoptera musculus", "yes", "navy"],
        ["Sperm whale", "SPWH", "", "Large whales", "Physeter macrocephalus", "yes", "saddlebrown"],
        ["Fin or sei whale", "UNFS", "A large rorqual that was either a fin or a sei whale.", "Large whales", "Balaenoptera", "yes", "steelblue"],
        ["Unid. rorqual", "UNRO", "A rorqual (baleen whale with throat grooves), species not known.", "Large whales", "Balaenopteridae", "yes", "gray"],
        ["Unid. large whale", "UNLW", "A large whale whose species couldn't be told.", "Large whales", "Cetacea", "yes", "dimgray"],
        ["Minke whale", "MIWH", "", "Medium whales", "Balaenoptera acutorostrata", "yes", "mediumseagreen"],
        ["Long-finned pilot whale", "LFPW", "", "Small cetaceans", "Globicephala melas", "yes", "black"],
        ["Risso's dolphin", "GRAM", "", "Small cetaceans", "Grampus griseus", "yes", "slategray"],
        ["Common dolphin", "SADO", "", "Small cetaceans", "Delphinus delphis", "yes", "gold"],
        ["Atlantic white-sided dolphin", "WSDO", "", "Small cetaceans", "Lagenorhynchus acutus", "yes", "khaki"],
        ["Bottlenose dolphin", "BODO", "A bottlenose dolphin, either species.", "Small cetaceans", "Tursiops", "yes", "lightslategray"],
        ["Unid. dolphin", "UNDO", "A small toothed whale whose species couldn't be told.", "Small cetaceans", "Odontoceti", "yes", "silver"],
        ["Harbor porpoise", "HAPO", "", "Small cetaceans", "Phocoena phocoena", "yes", "plum"],
        ["Gray seal", "GRSE", "", "Other marine mammals", "Halichoerus grypus", "yes", "rosybrown"],
        ["Harbor seal", "HASE", "", "Other marine mammals", "Phoca vitulina", "yes", "tan"],
        ["Unid. seal", "UNSE", "A seal whose species couldn't be told.", "Other marine mammals", "Phocidae", "yes", "wheat"],
        ["Leatherback sea turtle", "LETU", "", "Sea turtles", "Dermochelys coriacea", "yes", "darkgreen"],
        ["Loggerhead sea turtle", "LOTU", "", "Sea turtles", "Caretta caretta", "yes", "olive"],
        ["Unid. sea turtle", "UNTU", "A sea turtle whose species couldn't be told.", "Sea turtles", "Testudines", "yes", "yellowgreen"],
        ["Basking shark", "BASH", "", "Sharks", "Cetorhinus maximus", "yes", "darkolivegreen"],
        ["White shark", "WTSH", "", "Sharks", "Carcharodon carcharias", "yes", "darkslategray"],
        ["Ocean sunfish", "OCSU", "An ocean sunfish or a sharp-tailed mola.", "Other fish", "Molidae", "yes", "lightsteelblue"],
        ["Dead bird", "UNBI", "A dead bird of any species (exported as an unidentified bird; note the species in Notes).", "Birds", "Aves", "yes", "sienna"],
        ["Vessel sighted", "UNVE", "A vessel of any type.", "Vessels, gear and debris", "", "yes", "gray"],
        ["Fishing gear - reported", "FG-U", "Fixed fishing gear seen in the water (buoys, high-flyers).", "Vessels, gear and debris", "", "yes", "darkorange"],
        ["Fishing gear - recovered", "DE-G", "Loose or lost fishing gear taken out of the water.", "Vessels, gear and debris", "", "yes", "chocolate"],
        ["Marine debris", "DE-U", "Debris or pollution of any kind.", "Vessels, gear and debris", "", "yes", "sienna"],
        ["Other", "", "A species not in this list: fill in the right one after the survey.", "", "", "yes", "black"],
    ]),
    "event_types": (["name", "code", "color", "shown"], [
        ["CTD cast", "CTD", "blue", "yes"],
        ["Drifter deployed", "DRFD", "deepskyblue", "yes"],
        ["Drifter recovered", "DRFR", "deepskyblue", "yes"],
        ["Drone flight", "UAS", "darkviolet", "yes"],          # 0.65: one per flight (Template → Tables → Drones)
        ["Acoustic drifter", "ACDR", "deepskyblue", "yes"],   # 0.65: one per deployment (Tables → Acoustics)
        ["Tag deployed", "TAG", "crimson", "yes"],
        ["Tagging attempt", "TAGA", "lightcoral", "yes"],
        ["Biopsy sample", "BIOP", "darkgoldenrod", "yes"],
        ["Biopsy attempt", "BIOA", "goldenrod", "yes"],
        ["Mooring deployed", "MOOD", "teal", "yes"],
        ["Mooring recovered", "MOOR", "teal", "yes"],
        ["Plankton tow", "PLNK", "seagreen", "yes"],
        ["Other", "OTH", "black", "yes"],
    ]),
    "crew": (["name", "full_name", "shown"], [
        ["OBS1", "Observer 1", "yes"],
        ["OBS2", "Observer 2", "yes"],
        ["OBS3", "Observer 3", "yes"],
        ["OBS4", "Observer 4", "yes"],
        ["NA", "None", "yes"],             # an empty watch position: may fill several positions at once
        ["Other", "Someone not in this list (fill in after the survey)", "yes"],
    ]),
    # Effort values (0.39): status on/off decides plotting, reporting and the Error check; color = the track.
    # Start, End and ERROR are required (Start/End begin and end a survey; ERROR is added by Error check → Fix).
    # Effort values (0.39): status on/off decides plotting, reporting and the Error check; color = the track.
    # Start, End and ERROR are required (Start/End begin and end a survey; ERROR is added by Error check → Fix).
    # 0.78: code, how an export codes the entry (0.81: written in, like the other lists' codes; the default ones are
    # leg types: 0 off watch, 1 transit, 2 survey line, 4 circling).
    "effort": (["name", "status", "code", "definition", "color"], [
        ["Start", "off", "0", "Survey began (the first row only).", "gray"],
        ["ON", "on", "1", "Observers are on watch.", "green"],
        ["TRANSECT", "on", "2", "Conducting a systematic line-transect survey.", "royalblue"],
        ["DIRECTED", "on", "1", "Conducting a directed survey or activity.", "darkorange"],
        ["PHOTO-ID", "on", "4", "Conducting a photo-ID survey.", "darkorchid"],
        ["FOLLOW", "on", "4", "Conducting a focal follow.", "mediumvioletred"],
        ["OFF", "off", "0", "Observers are off watch.", "gray"],
        ["Other", "off", "0", "An effort value not in this list: fill in the right one after the survey.", "darkgray"],
        ["End", "off", "0", "Survey ended (the last row only; use End survey in the Survey tab).", "gray"],
        ["ERROR", "off", "0", "A trackline break (GPS jump or loss), added by Error check → Fix; not drawn or counted.", "red"],
    ]),
    # value: the visibility in nautical miles (to 0.1 nm; 2 nm is a usual survey threshold)
    "visibility": (["name", "value", "definition"], [
        ["0.1 nm", "0.1", "Clear visibility, averaged across both sides. Below the 2 nm survey threshold."],
        ["0.2 nm", "0.2", "Clear visibility, averaged across both sides. Below the 2 nm survey threshold."],
        ["0.5 nm", "0.5", "Clear visibility, averaged across both sides. Below the 2 nm survey threshold."],
        ["1 nm", "1", "Clear visibility, averaged across both sides. Below the 2 nm survey threshold."],
        ["1.5 nm", "1.5", "Clear visibility, averaged across both sides. Below the 2 nm survey threshold."],
        ["2 nm", "2", "Clear visibility, averaged across both sides."],
        ["2.5 nm", "2.5", "Clear visibility, averaged across both sides."],
        ["3 nm", "3", "Clear visibility, averaged across both sides."],
        ["4 nm", "4", "Clear visibility, averaged across both sides."],
        ["5 nm", "5", "Clear visibility, averaged across both sides."],
        ["6 nm", "6", "Clear visibility, averaged across both sides."],
        ["8 nm", "8", "Clear visibility, averaged across both sides."],
        ["10+ nm", "10", "Clear visibility of 10 nm or more."],
    ]),
    # weather codes (0.75: Cloud is a column of its own)
    "weather": (["name", "code", "definition"], [
        ["Clear", "C", "No precipitation, fog or haze."],
        ["Haze", "H", "Haze."],
        ["Patchy fog", "P", "Fog in patches."],
        ["Fog", "F", "Fog."],
        ["Gray", "G", "Dark, heavy overcast with no precipitation."],
        ["Drizzle", "D", "Drizzle."],
        ["Light rain", "L", "Light rain or passing showers."],
        ["Rain", "R", "Rain."],
        ["Rain and fog", "B", "Rain or other precipitation together with fog."],
        ["Snow", "S", "Snow."],
        ["Thunderstorm", "T", "Thunderstorms or squalls."],
        ["Not recorded", "X", "Weather wasn't recorded."],
    ]),
    # cloud cover codes
    "cloud": (["name", "code", "definition"], [
        ["Clear", "1", "Less than 10% cloud cover."],
        ["Scattered", "2", "10–50% cloud cover."],
        ["Broken", "3", "50–90% cloud cover."],
        ["Overcast", "4", "More than 90% cloud cover."],
        ["Obscured", "9", "The sky can't be seen or judged (fog, darkness)."],
        ["Not recorded", "0", "Cloud cover wasn't recorded."],
    ]),
    # Beaufort; value: the sea state as a number (the code of a half is the next whole number; 7 = 7 or more)
    "sea_state": (["name", "code", "value", "definition"], [
        ["0", "0", "0", "Calm. Wind under 1 kn; mirror-smooth sea."],
        ["0.5", "1", "0.5", "Between 0 and 1; exported as 1."],
        ["1", "1", "1", "Light air. Wind 1–3 kn; ripples, no crests."],
        ["1.5", "2", "1.5", "Between 1 and 2; exported as 2."],
        ["2", "2", "2", "Light breeze. Wind 4–6 kn; small wavelets, crests don't break."],
        ["2.5", "3", "2.5", "Between 2 and 3; exported as 3."],
        ["3", "3", "3", "Gentle breeze. Wind 7–10 kn; large wavelets, scattered whitecaps."],
        ["3.5", "4", "3.5", "Between 3 and 4; exported as 4."],
        ["4", "4", "4", "Moderate breeze. Wind 11–16 kn; small waves, frequent whitecaps."],
        ["4.5", "5", "4.5", "Between 4 and 5; exported as 5."],
        ["5", "5", "5", "Fresh breeze. Wind 17–21 kn; moderate waves, many whitecaps, some spray."],
        ["5.5", "6", "5.5", "Between 5 and 6; exported as 6."],
        ["6", "6", "6", "Strong breeze. Wind 22–27 kn; large waves, whitecaps everywhere, more spray."],
        ["6.5", "7", "6.5", "Between 6 and 7; exported as 7."],
        ["7+", "7", "7", "Near gale or worse; wind 28 kn or more."],
    ]),
    # glare codes (per side, an export can work them out from Gstart, Gend and the heading)
    "glare": (["name", "code", "definition"], [
        ["None", "0", "No glare."],
        ["Slight", "1", "Some glare; searching is little affected."],
        ["Moderate", "2", "Glare that makes searching harder. Also the even gray sheen under overcast that stops you seeing into the water."],
        ["Severe", "3", "Glare that makes it very hard to see animals on that side."],
    ]),
    # how precise the count is
    "count_precision": (["name", "code", "definition"], [
        ["Exact", "00", "The count is exact."],
        ["±1", "01", "Within 1 of the true number."],
        ["±2", "02", "Within 2."],
        ["±5", "03", "Within 5."],
        ["±10", "04", "Within 10."],
        ["±25", "05", "Within 25."],
        ["±50", "06", "Within 50."],
        ["±100", "07", "Within 100."],
        ["±1000", "08", "Within 1000."],
        ["At least", "09", "The count is a minimum: there were at least this many."],
        ["Estimated", "10", "An estimate with no stated precision."],
        ["Number unknown", "11", "The number couldn't be judged."],
    ]),
    # how sure the identification is
    "id_reliability": (["name", "code", "definition"], [
        ["Definite", "3", "Sure of the identification."],
        ["Probable", "2", "Fairly sure of the identification."],
        ["Possible", "1", "Unsure of the identification."],
        ["Not recorded", "9", "Not recorded. Use it for vessels, gear, debris and other human activity."],
    ]),
    # photos and video taken
    "photos": (["name", "code", "definition"], [
        ["None", "1", "No photos or video taken."],
        ["Photos", "2", "Still photos (digital or film)."],
        ["Video", "4", "Video."],
        ["Photos and video", "5", "Both still photos and video."],
    ]),
    # 0.59: the cue that first drew the observer's eye to the animals (the Cue column in Sightings)
    "cues": (["name", "definition"], [
        ["Blow", "The blow (spout) was seen first."],
        ["Body", "Part of the body (back, head, fin, flukes) seen at the surface."],
        ["Sub", "The body seen under the water."],
        ["Splash", "Splashes, white water or a slick, before any animal was seen."],
        ["Breach", "The animal leaping clear of the water, or most of the way."],
        ["Other", "A cue not in this list: fill in the right one after the survey."],
    ]),
    # how reticle distances are worked out (reticle.py): Unit = reticles-<name> on a sighting.
    # binoculars: magnification (a key of reticle.PRESETS, a suggestion) and degrees per division;
    # marks: evenly spaced calibrated marks, degrees between marks; inclinometer: the reading is the angle itself.
    "reticles": (["name", "method", "magnification", "deg_per_division", "shown"], [
        ["binos", "binoculars", "7", "0.573", "yes"],
        ["big-eyes", "binoculars", "25", "0.0771", "yes"],
        ["incl", "inclinometer", "", "", "yes"],
        ["Other", "other", "", "", "yes"],
    ]),
    # behavior codes (0.75); several labels may share a code (Surface feed and Subsurface feed are both 54)
    "behaviors": (["name", "code", "definition", "group", "shown"], [
        ["Travel", "34", "Moving steadily in one direction, with regular surfacings and dives.", "Movement", "yes"],
        ["Mill", "78", "Moving slowly in changing directions, with no clear heading; not obviously feeding or resting.", "Movement", "yes"],
        ["Rest / log", "22", "Lying still or nearly still at the surface (logging), with little or no forward movement.", "Movement", "yes"],
        ["Bow riding", "12", "Riding the pressure wave at a vessel's bow or in its wake.", "Movement", "yes"],
        ["Feed", "54", "Feeding seen or strongly suggested (prey at the surface, birds working, defecation), depth unknown.", "Feeding", "yes"],
        ["Surface feed", "54", "Feeding at the surface: mouth open, lunging or gulping prey at or near the surface.", "Feeding", "yes"],
        ["Subsurface feed", "54", "Feeding below the surface: repeated long, regular dives in one area, often with fluke-up dives.", "Feeding", "yes"],
        ["Skim feed", "54", "Swimming slowly at the surface with the mouth open, filtering prey (e.g. right whales skimming copepods).", "Feeding", "yes"],
        ["Bubble net", "58", "Bubbles blown in a ring, cloud or line to trap prey, usually followed by a vertical lunge.", "Feeding", "yes"],
        ["Social / SAG", "90", "Interacting with other animals: physical contact, rolling, chasing; a surface active group (SAG).", "Social", "yes"],
        ["Nursing", "42", "A calf positioned under or beside its mother's belly, apparently nursing.", "Social", "yes"],
        ["Breach", "13", "Leaping clear of the water, or nearly so, and landing with a splash.", "Surface activity", "yes"],
        ["Flipper slap", "19", "Raising a pectoral flipper and slapping it on the water.", "Surface activity", "yes"],
        ["Tail slap / lobtail", "20", "Raising the flukes and slapping them on the water.", "Surface activity", "yes"],
        ["Fluke-up dive", "24", "Diving with the flukes raised clear of the water, usually a deep or long dive.", "Diving", "yes"],
        ["Fluke-down dive", "23", "Diving without showing the flukes, usually a shallow or short dive.", "Diving", "yes"],
        ["First surfacing", "17", "The first time the animals are seen at the surface after a dive (the start of a surfacing). With a dive, it gives the dive time in Tools → Resights.", "Diving", "yes"],
        ["Avoidance", "10", "Moving away from the vessel, changing heading or diving as the vessel approaches.", "Reaction to the vessel", "yes"],
        ["Approach vessel", "10", "Moving toward the vessel or staying close beside it.", "Reaction to the vessel", "yes"],
        ["Entangled", "92", "Fishing gear, line or debris seen on the animal.", "Condition", "yes"],
        ["Other", "", "A behavior not in this list: describe it in Notes, and fill in the right one after the survey.", "", "yes"],
    ]),
}

# focus (0.51): the column selected in the new row of an add shortcut (blank: the first empty one)
DEFAULT_SHORTCUTS = ["combo", "action", "prefill", "focus"], [
    ["Mod+Enter", "add-current", "", ""],
    ["Mod+Shift+S", "add:sightings", "", ""],
    ["Mod+Shift+E", "add:effort", "", ""],
    ["Mod+Shift+F", "toggle-effort", "", ""],
    ["Mod+Shift+V", "add:events", "", ""],
    ["Mod+Shift+K", "add:marks", "", ""],
    ["Mod+Shift+R", "add:sightings", "Species=North Atlantic right whale", ""],
    ["Mod+Shift+H", "add:sightings", "Species=Humpback whale", ""],
    ["Mod+Shift+L", "add-resight", "", ""],
    ["Mod+Z", "undo", "", ""],
    ["Mod+Shift+Z", "redo", "", ""],
    ["Mod+PageUp", "prev-tab", "", ""],
    ["Mod+PageDown", "next-tab", "", ""],
    ["Alt+ArrowLeft", "prev-tab", "", ""],
    ["Alt+ArrowRight", "next-tab", "", ""],
    ["Mod+1", "tab:sightings", "", ""],
    ["Mod+2", "tab:effort", "", ""],
    ["Mod+3", "tab:events", "", ""],
    ["Mod+4", "tab:summary", "", ""],
    ["Mod+5", "tab:settings", "", ""],
    ["Mod+Shift+C", "center-vessel", "", ""],
    ["Mod+Shift+M", "toggle-log", "", ""],
    # 0.64: voice recording (a foot pedal can send these keys). Not F11/F12: browsers keep those (full screen, tools)
    ["F9", "record:sightings", "", ""],
    ["F10", "record:effort", "", ""],
    ["Shift+F9", "record:events", "", ""],
    ["Shift+F10", "record:note", "", ""],
]
RECORD_TARGETS = ("sightings", "effort", "events", "note")      # 0.64: record:<target> (0.68: events → Events; also any custom table)

# what each list's columns are called in Template → Dropdowns, and which must be unique
LIST_COLUMNS = {
    "species": {"name": "Label", "code": "Code", "definition": "Definition", "group": "Group", "scientific_name": "Scientific name",
                "shown": "Shown", "color": "Color"},
    "event_types": {"name": "Name", "code": "Code", "color": "Color", "shown": "Shown"},
    "behaviors": {"name": "Label", "code": "Code", "definition": "Definition", "group": "Group", "shown": "Shown"},
    "crew": {"name": "Initials", "full_name": "Full name", "shown": "Shown"},
    "effort": {"name": "Label", "status": "Status", "code": "Code", "definition": "Definition", "color": "Color"},
    "visibility": {"name": "Label", "value": "Value (nm)", "definition": "Definition"},
    "weather": {"name": "Label", "code": "Code", "definition": "Definition"},
    "cloud": {"name": "Label", "code": "Code", "definition": "Definition"},
    "sea_state": {"name": "Label", "code": "Code", "value": "Value", "definition": "Definition"},
    "glare": {"name": "Label", "code": "Code", "definition": "Definition"},
    "count_precision": {"name": "Label", "code": "Code", "definition": "Definition"},
    "id_reliability": {"name": "Label", "code": "Code", "definition": "Definition"},
    "photos": {"name": "Label", "code": "Code", "definition": "Definition"},
    "cues": {"name": "Cue", "definition": "Definition"},
    "reticles": {"name": "Name", "method": "How readings are taken", "magnification": "Magnification",
                 "deg_per_division": "Degrees per division", "shown": "Shown"},
}
# 0.75: the lists whose entries carry a code (an export can swap the label for it)
CODED_LISTS = ("species", "behaviors", "weather", "cloud", "sea_state", "glare", "count_precision", "id_reliability", "photos")
# lists that define what recorded values mean: none can change during an active survey (only DISPLAY_COLUMNS can)
LOCKED_LISTS = ("species", "event_types", "crew", "behaviors", "cues", "effort", "visibility", "weather", "cloud", "sea_state",
                "glare", "count_precision", "id_reliability", "photos", "reticles")
# settings that change recorded or calculated data: locked during an active survey too
# (0.45: the trackline-break settings are gone: the trackline breaks only at ERROR rows in the Effort table)
# 0.95: links to resights locked again (it changes what a link stores; 0.73–0.94 a preference). 0.96: Template →
# Configuration is locked as a whole: Monitoring all species (0.95 unlocked) and the export tools switched on too.
# The export tool settings (Template → NARWC) stay unlocked.
LOCKED_SETTINGS = {"mag_variation": "Magnetic variation", "tracking_interval": "Track point every (s)",
                   "altitude_unit": "Altitude unit", "link_resights": "Links to resights",
                   "all_species": "Survey watched for every species in the list", "export_tools": "Export tools"}
UNIQUE_COLUMNS = {"name"}           # 0.75: codes may repeat (several labels can export as one code)
# 0.40: lists with Other, the placeholder for an entry missing from the list. 0.75: the coded lists of conditions and
# confidence (visibility, weather, cloud, sea state, glare, count precision, ID reliability, photos, animal heading)
# are closed: they have no Other
OTHER_LISTS = ("species", "event_types", "crew", "effort", "cues", "reticles", "behaviors")
# every drop-down list has "Other" (0.40): a placeholder for an entry that's missing from the list, which
# can't be added during a survey, to fill in afterwards (0.84: the Error check no longer lists them; a rule can)
OTHER = "Other"
# the only columns of a locked list that may change during a survey: they change how entries look, not what they
# mean (0.75: and the drop-down's groups and Shown ticks)
COLOR_COLUMNS = {"color", "group", "shown"}


def other_row(name: str) -> dict:
    """The default "Other" entry of a list."""
    hdr, rows = DEFAULT_LISTS[name]
    row = next(r for r in rows if r[0] == OTHER)
    return dict(zip(hdr, row))


def _only_shown_differs(a: bytes | None, b: bytes | None) -> bool:
    """0.113: two CSV texts of a team's own list that differ only in their Shown column (or one has none)."""
    if a is None or b is None:
        return False

    def rows(x):
        try:
            r = list(csv.reader(io.StringIO(x.decode("utf-8-sig"))))
        except (UnicodeDecodeError, csv.Error):
            return None
        r = [row for row in r if any(c.strip() for c in row)]
        if not r:
            return []
        keep = [i for i, h in enumerate(r[0]) if h.strip().lower() != "shown"]
        return [[row[i].strip() if i < len(row) else "" for i in keep] for row in r]
    ra, rb = rows(a), rows(b)
    return ra is not None and ra == rb


def without_colors(rows) -> list[dict]:
    """A list's rows without their colors, groups and Shown ticks, to tell whether anything else changed."""
    return [{k: str(v or "").strip() for k, v in r.items() if k not in COLOR_COLUMNS} for r in rows or []]
SHORTCUT_VERBS = {"add", "tab", "record"}  # verbs that take ":<argument>" (record: 0.64, voice)
SHORTCUT_ACTIONS = {"add-current", "add-resight", "image", "toggle-effort", "undo", "redo", "next-tab", "prev-tab",
                    "center-vessel", "toggle-log", "max-log", "measure",
                    "toggle-map", "max-map", "toggle-util", "max-util"}      # 0.62: the map and Survey/Tools/Settings panes
_COLOR = re.compile(r"^(#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}|[a-zA-Z]{3,30})$")
_MODS = {"mod": "Mod", "cmd": "Mod", "ctrl": "Mod", "shift": "Shift", "alt": "Alt", "option": "Alt"}


def _clean_reticle(row: dict) -> dict:
    """Check a reticles list entry; returns its cleaned columns. Raises ValueError saying what's wrong."""
    from . import reticle
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", row["name"]):
        raise ValueError("the name may use letters, digits, - _ and . only (no spaces): it becomes the Unit reticles-<name>.")
    method = row.get("method", "").strip().lower()
    if method not in reticle.METHODS:
        raise ValueError("choose how readings are taken: " + ", ".join(reticle.METHODS) + ".")
    out = {"method": method, "magnification": "", "deg_per_division": ""}
    if method == "other":                   # the placeholder: no distance is worked out
        return out
    if method in ("binoculars", "marks"):
        mag = row.get("magnification", "").strip() if method == "binoculars" else ""
        if mag and mag not in reticle.PRESETS:
            raise ValueError("the magnification is one of " + ", ".join(reticle.PRESETS) + " (or blank).")
        what = "degrees per reticle division (e.g. 0.573)" if method == "binoculars" else "degrees between marks (e.g. 5)"
        try:
            per = float(row.get("deg_per_division", "") or "x")
        except ValueError:
            raise ValueError(f"give the {what}.")
        if not 0 < per <= (10 if method == "binoculars" else 45):
            raise ValueError(f"the {what.split(' (')[0]} must be more than 0° and at most {10 if method == 'binoculars' else 45}°.")
        out.update(magnification=mag, deg_per_division=f"{per:g}")
    return out


def clean_combo(combo: str) -> str:
    """'shift+mod+r' → 'Mod+Shift+R'. Raises ValueError for a combination that can't work."""
    parts = [x.strip() for x in str(combo or "").split("+")]
    if len(parts) > 1 and parts[-1] == "" and parts[-2] == "":      # "Mod++" means the + key
        parts = parts[:-2] + ["+"]
    if not parts or not parts[-1]:
        raise ValueError("no key")
    key, mods = parts[-1], set()
    for m in parts[:-1]:
        if m.lower() not in _MODS:
            raise ValueError(f"“{m}” isn't Mod, Shift or Alt")
        mods.add(_MODS[m.lower()])
    if len(key) == 1:
        key = key.upper()
    elif re.fullmatch(r"[fF]([1-9]|1[0-9]|2[0-4])", key):
        key = key.upper()
    if not ({"Mod", "Alt"} & mods) and not re.fullmatch(r"F\d+", key):
        raise ValueError("needs Mod or Alt (or use F1–F12), so it doesn't get in the way of typing")
    return "+".join([m for m in ("Mod", "Shift", "Alt") if m in mods] + [key])


DEFAULT_DISPLAY = {
    "base_map": "Seascape depths (feet)",   # 0.98: the map's base map (the layers menu), this computer's (was the browser's)
    "marker_radius": "8",
    "label_size": "12",
    "track_width": "3",             # on-effort track width (px)
    "track_off_width": "1.5",       # off-effort track width (px): thinner, so on effort stands out
    "track_on_style": "solid",      # solid | dashed | dotted | dashdot
    "track_off_style": "solid",
    "grid_font_size": "13",
    "ui_font_size": "13",
    "status_font_size": "13",       # the status bar along the top
    "tab_font_size": "15",          # 0.63.1: the panes' tab titles, Error check and window buttons
    "sightings_marker_shape": "Diamond",
    "sightings_marker_color": "darkorange",
    "events_marker_shape": "Square",
    "events_marker_color": "royalblue",
    "marks_marker_shape": "Circle",
    "marks_marker_color": "purple",
    "vessel_color": "#d00000",
    "use_species_colors": "1",
    "heading_vector": "1",          # draw the vessel heading vector
    "heading_vector_min": "6",      # its length: minutes ahead at the current speed
    "sighting_lines": "1",          # vectors from the vessel to each sighting
    "sighting_lines_style": "dashed",   # solid | dashed | dotted | dashdot (util.LINE_STYLES)
    "sighting_lines_width": "1.5",
    "fieldid_lines_style": "dotted",
    "fieldid_lines_width": "2.5",
    "resight_lines_style": "dotted",
    "resight_lines_width": "2.5",
    "focus_selected": "0",          # 0.98: off by default. Pan the map to a sighting, event or waypoint selected in its table
    "fieldid_lines": "0",           # dotted line joining sightings with the same FieldID
    "sightings_row_colors": "resights",  # Sightings rows: none | alternate | resights (tint resights) | groups (a tint per sighting and its resights)
    "resight_dive_behaviors": "Fluke-up dive|Fluke-down dive",   # Tools → Resights: behaviors that mean a dive (| between)
    "resight_surface_behavior": "First surfacing",              # … and the one that ends it
    "resight_order": "time",        # Sightings table: time (as recorded) | nested (resights under their first sighting)
    "resight_lines": "1",           # dotted line from a sighting through its resights, in time order
    "resight_marker_shape": "same", # resights' marker: same (as the sighting) | a shape | hidden
    "resight_marker_fill": "hollow",  # hollow (outline in the sighting's color) | filled | faded
    "resight_marker_size": "70",    # % of the sightings' marker size
    "resight_labels": "0",          # label resight markers too
    "show_track_on": "1",
    "show_track_off": "1",
    "show_track_errors": "0",       # 0.47: draw the ERROR stretches (GPS jumps / gaps marked by Error check) in ERROR's color
    "show_survey_ends": "0",        # 0.98: off by default. 0.47: "Start" and "End" labels where the survey started and ended (0.84: one choice, also in the layers menu)
    "fade_enabled": "0",            # fade the track, sightings and events older than fade_min (not waypoints)
    "fade_min": "30",
    "overlay_colors": "{}",         # colors chosen in Tools → Overlays: JSON {file: "#rrggbb"}
}

DEFAULT_SETTINGS = {
    # --- 0.95: only SHARED_SETTINGS are kept in templates/current/spyhop-config.json and carried by templates; the rest
    # are this computer's (spyhop-local.json)
    "latlon_format": "DDM",
    "timezone": "local",            # local | UTC | auto (from the position) | UTC±hh:mm
    "bearing_reference": "M",
    "distance_unit": "nm",
    # 0.62: guess a sighting's Unit from the distance typed: below unit_guess_below → unit_guess_small, above
    # unit_guess_above → unit_guess_large, in between the default unit (Settings → General)
    "unit_guess": True,             # 0.84: on by default (was off), below 5 → nm, above 5 → m
    "unit_guess_below": 5, "unit_guess_small": "nm",
    "unit_guess_above": 5, "unit_guess_large": "m",
    "map_distance_unit": "nm",      # distances on the map, in popups, routes and the Summary (no reticles)
    "mag_variation": "auto",
    "tracking_interval": 1,         # 0.47: a track point every second (was 10)
    "altitude_unit": "ft",          # 0.78: the unit altitudes are recorded in (Alt, the default observer altitude): ft or m
    "all_species": False,           # 0.78: the survey watched for every species in the species list (exports: NARWC's restricted or not)
    "link_resights": False,         # 0.69.1: a link column may hold a resight's SigNo (off: its first sighting's)
    "resight_combine": None,        # 0.89: how a sighting and its resights become one record (combine.py; None: the defaults)
    # 0.63: Tools → Reminders. Weather (the conditions check, was effort_reminder_min) is always first and is
    # reset by a new Effort row; the others are the team's own (watch change, visual scan…). every: minutes;
    # sync: due on the clock (:00, :15, :30…) rather than counted from the last one; when: survey | effort | always
    "reminders": [{"id": "weather", "name": "Weather", "every": 30, "sync": False, "when": "survey", "on": True, "bar": False}],
    "reminder_sound": True,         # a chime when a reminder falls due
    # 0.64: voice recording (Settings → Audio; voice.py, voice_service.py). Shared: they travel in templates.
    "voice_mode": "press",          # press: press to start, press again to stop · hold: hold the key to talk
    "voice_quiet_s": 4,             # also stop after this many seconds of quiet (0: never)
    "voice_preroll_s": 1.5,         # audio kept from just before the press (0, 1.5 or 3 s)
    "voice_max_s": 120,             # the longest recording (s)
    "voice_format": "wav16",        # wav16 | flac16 | wav48 (voice.FORMATS)
    "voice_beeps": True,            # a rising tone at the start, a falling one at the stop
    "voice_backup": False,          # record the whole survey as a backup, while it's active
    "voice_backup_format": "flac16",
    "voice_scripts": None,          # {table: [{label, columns, example}]}: None = the defaults (DEFAULT_VOICE_SCRIPTS)
    # 0.66: speech to text. Shared: how text becomes values
    "voice_unsure": "guess",        # unsure values: guess (fill the best guess, flagged q) | blank (leave empty, flagged m)
    "voice_words": "",              # extra words for the transcriber (place names, IDs…), besides the lists
    "voice_highpass": True,         # cut low rumble (wind, engines) from what the transcriber hears (never the saved audio)
    # 0.63: warn when this computer's battery runs low (battery.py)
    "battery_warn": True,
    "battery_warn_pct": 20,
    "battery_warn_unplug": True,    # … and when it is unplugged (starts running on battery)
    "keep_awake": "survey",         # stop the computer sleeping: off | survey (while one is active) | always
    "keep_screen_on": False,        # … and keep the screen on too
    "nmea_log_enabled": False,      # write every received NMEA sentence to <data folder>/nmea_logs
    "nmea_log_timestamps": True,
    "altitude_source": "setting",   # 0.82: new sightings' Alt: setting (the default observer altitude) | gps (GGA altitude, else the default)
    "observer_altitude": "",     # 0.54: the default observer altitude, filled in as new sightings' Alt (was the survey details' Platform altitude); 0.78: in altitude_unit (was _ft)
    "event_log": "auto",            # 0.78: the Log tab (Events before): auto (two or more event tables), show, hide; 0.80: shared
    "entry_tab": False,             # 0.86: the Entry tab (Entry → Audio), off by default (Settings → Audio)
    "entry_follow": False,          # 0.116: Entry → Follow (needs the Follow table), off by default (Settings → General)
    "audio": True,                  # 0.80: audio recording (Settings → Audio, the Audio table, Entry → Audio); off: none of them
    # 0.101: images (photos from a device's camera, or files added): the Images table, Settings → Images, the 📷 buttons
    "images": False,                # off: none of them (a survey's images and its CSV are kept)
    "images_size": "large",         # large (2560 px long edge) | medium (1600 px) | original (the file as it is, up to 40 MB)
    "images_quality": 0.85,         # JPEG quality of a resized image (0.6–0.95)
    "images_caption": True,         # ask for a caption after each photo
    "tracker_stale_min": 30,        # 0.55: a satellite tracker's marker is greyed out when its last fix is older (min)
    "qc_auto_minutes": 0,           # 0.52: run the Error check every N minutes (1–30) during a survey; 0: off
    # 0.57: navigation to a waypoint or along a route (nav.py; Settings → General → Navigation)
    "nav_arrival_nm": 0.1,          # a waypoint is reached within this distance (nm)
    "nav_auto_advance": True,       # then go on to the next waypoint (else wait for Next)
    "nav_average_s": 10,            # VMG and the average speed over this many seconds (60 in 0.57)
    "nav_eta_mode": "measured",     # ETAs from the measured VMG / average speed, or "fixed": at nav_eta_speed_kn
    "nav_eta_speed_kn": 10,
    "nav_show_box": True,           # the navigation box on the map
    "narwc_export": None,           # 0.76: a template's NARWC export settings (narwc/fields.py; Template → NARWC); set: a NARWC template
    "column_layout": {},            # this computer's column order and widths: {tab: {order: [keys], widths: {key: px}}}
    # --- also in spyhop-config.json, under their own keys (see CONFIG_KEYS)
    "online_feeds": [],             # map feeds (Tools → Overlays → Online overlays; feeds.py) → map_feeds
    "online_display": {},           # online overlays to show, set by a template: {ais, radar_us, radar_world,
                                    # feeds: [urls], radar_opacity, hide_stopped, stamp}; applied once per stamp
    "nmea_sources": [{"name": "UDP port 10110", "type": "udp", "port": 10110, "enabled": True, "role": "primary"},
                     # 0.98: listed (not in use) so a GPS can be simulated without a command-line option
                     {"name": "GPS simulator", "type": "sim", "enabled": False, "role": "secondary"}],
    "nmea_failover": False,         # use a secondary input's position while the primary has been quiet for 5 s (never an "other")
                                    # all inputs in order (spyhop-local.json); the network ones (UDP, TCP, gpsd)
                                    # are also nmea_inputs in spyhop-config.json, which wins when they differ
    # --- this computer only: spyhop-local.json
    "last_save_folder": "",         # 0.98: where the last copy of an export was saved (Save a copy as…)
    "last_meta": {},                # survey details used last time, offered for the next survey
    "reminder_done": {},
    "voice_on": False,              # 0.64: the microphone is on (this computer)
    "voice_device": "",             # 0.64: the microphone (its name and host API; "" = the system default)
    "voice_stt": False,             # 0.66: transcribe recordings on this computer (needs the engine and a model: Settings → Audio)
    "voice_model": "small.en",      # 0.66: the Whisper model used here (voice_stt.MODELS); 0.67.1: Small by default
    "voice_stt_power": "any",       # 0.66: any | plugged (only when plugged in) | battery (… or above voice_stt_min_pct)
    "voice_stt_min_pct": 30,            # 0.63: when each reminder (by id) was last marked done here: {id: ISO time}
    "tracking_enabled": False,
    "clock_zone_last": "",          # the zone last found from the position (used until there's a fix)
    # 0.86: Settings → Backups (this computer's own; spyhop/backups.py)
    "backup_drive": {"on": False, "folder": "", "every_min": 15, "keep": 20, "audio": True},
    "backup_pull": {"address": "", "token": "", "name": "", "folder": "", "every_min": 30, "keep": 20, "audio": True},
    "sharing_enabled": False,       # 0.53: Settings → Sharing: other devices on the network can watch (view only)
    "viewer_port": 8766,            # … on this port (0.0.0.0); Spyhop itself stays on 127.0.0.1:8765
    "viewer_pin": "",               # … with this PIN (blank: anyone on the network)
    "trusted_devices": [],          # 0.70: devices approved for data entry: [{id, name, access, hash, browser, added, seen}]
    "export_tools": [],             # 0.76: export tools shown in Tools on this computer (Template → Configuration → Export tools): ["narwc"]
    "internet_use": "full",         # 0.74: full | low | none (net.py; Settings → General → Internet use). 0.74 also
                                    # dropped the update check at start-up: updates are checked from Settings → About
    "pane_layout": {},              # this computer's panes: {fx, fy, min: {map, util, data}, max} (app.js)
    "follow_vessel": True,
    "nav_active": None,             # 0.57: what Spyhop is navigating to: {kind, name, points, index, started, arrived} (nav.py)
    "ais_nmea": True,               # 0.56: decode AIS (!AIVDM) from the NMEA inputs and offer the "AIS targets (NMEA)" map layer
    "smooth_vessel": True,          # glide the vessel icon between fixes on the map (drawing only; map.js)
    "tile_cache_enabled": True,
    "last_version": "",             # the Spyhop version that last ran (to say when it was updated)
    "template_url": "",             # web address of the team's template (templates.py)
    "template_backup": True,        # save a backup (templates/backups) of the current template before using another
    "template_last": {},            # the last one from the web: {url, pulled, latest: {date, by, changed, notes}, changed}
    "template_author": "",          # the name last given when saving a template
    "template_current": {},         # the saved template the current template came from or was saved to: {name, how: loaded|saved|backup, when}
    "template_identity": {},        # 0.75: the current template's name and version ({name, version}), from the template used or saved
    "template_fingerprints": {},    # {from: use|save, when, files: {part: sha1}}: to list what changed since
    "template_added": {},           # what each template used added, by the backup made before it: {backup: {waypoints:
                                    # [RowIDs], routes, overlays, feeds}}, so restoring that backup removes them
}

# settings a team shares, with their names in the check before using a template
# 0.95: what a template carries is only what defines the data and the team's protocol (0.40–0.94: most settings, the
# map display, saved reports, GPS / NMEA inputs and map feeds too; those are now this computer's own, in
# spyhop-local.json). Locked while a survey is open: LOCKED_SETTINGS; the rest of these can change at any time.
SHARED_SETTINGS = {
    "mag_variation": "Magnetic variation",
    "tracking_interval": "Track point every (s)",
    "altitude_unit": "Altitude unit",
    "link_resights": "Links to resights",
    "all_species": "Survey watched for every species in the list",
    "export_tools": "Export tools",                 # 0.96: the template's (Template → Configuration; was this computer's)
    "resight_combine": "Combining resights",
    "narwc_export": "Export tool settings",
}
EXPORT_TOOLS = ("narwc",)          # 0.76: the export tools Settings → General can show (spyhop/narwc)
# The GPS / NMEA inputs a template carries (0.41: serial too, named for the device, e.g. "External GPS").
# Each has a role (0.42): the platform's primary (its position, course, speed and heading), a secondary
# (another of the platform's own inputs: logged, fills in readings, can stand in for the primary), or
# other (0.44; "external" before: not the platform at all: a drone, a drifting buoy, a second vessel;
# logged and drawn on the map, never the platform; "other" so it isn't confused with an external GPS device). Which inputs are in use, primary or secondary, and which show on the map is this
# computer's choice (INPUT_FLAGS), kept by name when a template is used; "other" travels with the input.
TEMPLATE_INPUTS = ("serial", "udp", "tcp", "gpsd", "spot", "inreach")     # 0.55: + satellite trackers (no passwords)
PRIVATE_INPUT_KEYS = ("password",)       # this computer's only: never in a template
INPUT_ROLES = ("primary", "secondary", "other")
INPUT_FLAGS = ("enabled", "role", "show_on_map")


# 0.43: how an "other" source is drawn and kept: its color, line (solid/dashed/dotted/dashdot) and width, how
# much trail (all of it, the last N minutes, or none: a point only), whether its name shows on the map and
# whether its fixes are recorded to <survey>_<name>_gps.gpx (0.44). They belong to the device, so they travel in
# templates with the input (preferences, never data).
EXTERNAL_COLORS = ["#e07000", "#0097a7", "#c2185b", "#7cb342", "#5e35b1", "#6d4c41"]
LINE_STYLES = ("solid", "dashed", "dotted", "dashdot")
EXTERNAL_STYLE = ("color", "line", "width", "trail", "label", "record", "icon")
# 0.45: its icon on the map (vessel and aircraft turn with its heading)
EXTERNAL_ICONS = ("circle", "square", "triangle", "diamond", "star", "vessel", "aircraft", "drone", "tower")


def _clean_external(x: dict, i: int):
    c = str(x.get("color") or "").strip()
    x["color"] = c.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else EXTERNAL_COLORS[i % len(EXTERNAL_COLORS)]
    x["line"] = x.get("line") if x.get("line") in LINE_STYLES else "solid"
    try:
        w = float(x.get("width") or 2)
    except (TypeError, ValueError):
        w = 2
    x["width"] = min(10.0, max(0.5, w))
    t = x.get("trail", "all")
    if t not in ("all", "none"):
        try:
            t = max(1, min(24 * 60, int(t)))
        except (TypeError, ValueError):
            t = "all"
    x["trail"] = t
    x["label"] = x.get("label", True) is not False
    x["record"] = x.get("record", True) is not False
    x["icon"] = x.get("icon") if x.get("icon") in EXTERNAL_ICONS else "circle"


def input_definition(src: dict) -> dict:
    """An input without this computer's choices: what a template holds (role only if other)."""
    d = {k: v for k, v in src.items() if k not in INPUT_FLAGS and k != "session" and k not in PRIVATE_INPUT_KEYS}
    if src.get("role") == "other":
        d["role"] = "other"
    return d


def clean_inputs(sources) -> list[dict]:
    """Inputs with a name each (unique; default from the type and port), a role, the flags as booleans,
    and one primary among the enabled platform inputs (the first marked primary, else the first enabled
    one that isn't other). Others show on the map unless told not to."""
    from .sources import describe
    out, seen = [], set()
    for x in sources or []:
        if not isinstance(x, dict) or not x.get("type"):
            continue
        x = dict(x)
        base = str(x.get("name") or "").strip()[:60] or describe(x)
        name, n = base, 2
        while name.lower() in seen:
            name, n = f"{base} ({n})", n + 1
        seen.add(name.lower())
        x["name"] = name
        x["enabled"] = x.get("enabled", True) is not False
        role = x.get("role")
        if role not in INPUT_ROLES:
            role = "secondary"
        from .trackers import is_tracker, clean_tracker
        if is_tracker(x):                 # 0.55: SPOT / inReach feeds are always "other"
            clean_tracker(x)
            role = "other"
        x["role"] = role
        x["show_on_map"] = bool(x.get("show_on_map", role == "other"))
        if role == "other":
            _clean_external(x, sum(1 for y in out if y["role"] == "other"))
        else:
            for k in EXTERNAL_STYLE:
                x.pop(k, None)
        out.append(x)
    platform = [x for x in out if x["enabled"] and x["role"] != "other"]
    prim = next((x for x in platform if x["role"] == "primary"), platform[0] if platform else None)
    for x in out:
        if x["role"] != "other":
            x["role"] = "primary" if x is prim else "secondary"
    return out


def merge_inputs(mine: list[dict], template: list[dict]) -> list[dict]:
    """This computer's inputs with its template kinds (serial, UDP, TCP, gpsd) replaced by the template's,
    which go where the first of them was (file replays and the simulator keep their places). This
    computer's choices (in use, role, on the map) are kept by name; inputs new to it come in not in
    use (as secondaries, or other), unless none would be in use."""
    mine = clean_inputs(mine)
    template = clean_inputs(template)      # names from the type and port where none is given, as here
    flags = {str(x.get("name", "")).lower(): {k: x.get(k) for k in (*INPUT_FLAGS, *PRIVATE_INPUT_KEYS) if k in x} for x in mine if x.get("name")}
    first = next((i for i, x in enumerate(mine) if x.get("type") in TEMPLATE_INPUTS), None)
    rest = [x for x in mine if x.get("type") not in TEMPLATE_INPUTS]
    at = len(rest) if first is None else sum(1 for x in mine[:first] if x.get("type") not in TEMPLATE_INPUTS)
    new = []
    for x in template or []:
        if not isinstance(x, dict) or x.get("type") not in TEMPLATE_INPUTS:
            continue
        ext = x.get("role") == "other"
        d = input_definition(x)
        d.update(flags.get(str(d.get("name", "")).lower(),
                           {"enabled": False, "role": "other" if ext else "secondary", "show_on_map": ext}))
        if ext:
            d["role"] = "other"           # what the device is travels with it
        new.append(d)
    out = rest[:at] + new + rest[at:]
    if out and not any(x.get("enabled", True) is not False for x in out):
        first_platform = next((x for x in out if x.get("role") != "other"), out[0])
        first_platform.update(enabled=True, role="primary" if first_platform.get("role") != "other" else "other")
    return clean_inputs(out)

# Spyhop's folder:
#   templates/current/   the current template: LIST_FILES, shortcuts.csv and spyhop-config.json (a template, unzipped)
#   templates/saved/     templates (<name>.spyhop-template.zip)
#   templates/backups/   the current template as it was before another was used
#   spyhop-local.json    this computer's own settings and the open survey
#   charts/ overlays/ routes/ feeds/ tile_cache/ logs/ data/ (the default survey data folder)
CONFIG_FILE = "spyhop-config.json"
LOCAL_FILE = "spyhop-local.json"
TEMPLATE_FORMAT = 3

DEFAULT_TILE_SOURCES = ["name", "url", "attribution", "overlay", "max_zoom", "kind"], [
    # kind "style": a MapLibre style (vector tiles), drawn with MapLibre GL and cached like the rest
    ["Seascape depths (feet)", "https://tiles.openwaters.io/seascape/style.json?unit=ft",
     "Seascape by Open Waters (CC BY 4.0) — not for navigation", "0", "22", "style"],
    ["Esri Ocean", "https://server.arcgisonline.com/ArcGIS/rest/services/Ocean/World_Ocean_Base/MapServer/tile/{z}/{y}/{x}",
     "Esri, GEBCO, NOAA, Garmin, HERE", "0", "13", "raster"],
    ["Esri Imagery", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
     "Esri, Maxar, Earthstar Geographics", "0", "18", "raster"],
    ["NOAA charts", "https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export?bbox={bbox}&bboxSR=3857&imageSR=3857&size=256,256&format=png&transparent=true&f=image",
     "NOAA Office of Coast Survey", "0", "18", "raster"],
    ["OpenStreetMap", "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
     "© OpenStreetMap contributors", "0", "19", "raster"],
]


def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [{(k or "").strip(): (v or "").strip() for k, v in r.items()}
                for r in csv.DictReader(fh)]


def _write_csv(path: Path, header: list[str], rows: list[list[str]]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


REMINDER_WHEN = ("survey", "effort", "always")


def weather_minutes(settings: dict) -> float:
    """The Weather (conditions) reminder's interval in minutes (0.63; was effort_reminder_min)."""
    for r in settings.get("reminders") or []:
        if isinstance(r, dict) and r.get("id") == "weather":
            try:
                return float(r.get("every") or 30)
            except (TypeError, ValueError):
                break
    return 30.0


def clean_reminders(items) -> list:
    """0.63: Tools → Reminders, checked, with unique ids. 0.67: Weather (id "weather": counted from the last Effort
    row) can be renamed, switched off or deleted like the others; bar: shown in the status bar (off by default)."""
    if not isinstance(items, list):
        raise ValueError("Reminders are a list.")
    out, seen = [], set()
    for x in items:
        if not isinstance(x, dict):
            continue
        rid = re.sub(r"[^a-z0-9_-]", "", str(x.get("id") or "").lower())[:40]
        name = str(x.get("name") or "").strip()[:60] or ("Weather" if rid == "weather" else "")
        if not name:
            raise ValueError("Each reminder needs a name.")
        if not rid or rid in seen:
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "reminder"
            rid, n = base, 2
            while rid in seen:
                rid, n = f"{base}-{n}", n + 1
        try:
            every = float(x.get("every"))
        except (TypeError, ValueError):
            raise ValueError(f"{name}: every how many minutes?") from None
        if not 1 <= every <= 24 * 60:
            raise ValueError(f"{name}: every 1 to 1440 minutes.")
        when = x.get("when") if x.get("when") in REMINDER_WHEN else "survey"
        seen.add(rid)
        out.append({"id": rid, "name": name, "every": int(every) if every == int(every) else every,
                    "sync": bool(x.get("sync")), "when": when, "on": x.get("on") is not False, "bar": bool(x.get("bar"))})
    return out[:20]


# 0.64: the voice recorder's script for each table: numbered prompts, a memory aid (and, later, a help to
# the speech-to-text reading: the order of what's said).
DEFAULT_VOICE_SCRIPTS = {
    "sightings": [
        {"label": "Observer", "columns": ["Observer"], "example": "observer J S"},
        {"label": "Species", "columns": ["Species"], "example": "humpback"},
        {"label": "Number and calves", "columns": ["Count", "Calves", "NumConf"], "example": "at least three, one calf"},
        {"label": "Bearing", "columns": ["Bearing", "BrgRef"], "example": "bearing two seven zero · two o'clock"},
        {"label": "Distance", "columns": ["Distance", "DistUnit"], "example": "two reticles · half a mile"},
        {"label": "Cue and behavior", "columns": ["Cue", "Behaviors"], "example": "blow, travelling"},
        {"label": "Heading", "columns": ["AnHead", "AnHeadRef"], "example": "heading two seven zero · heading north"},
        {"label": "Anything else", "columns": ["Notes"], "example": "fluke up"},
    ],
    "effort": [
        {"label": "Effort", "columns": ["Effort"], "example": "on effort · off effort"},
        {"label": "Sea state", "columns": ["SeaState"], "example": "Beaufort three"},
        {"label": "Visibility", "columns": ["Visibility"], "example": "visibility five miles"},
        {"label": "Cloud and weather", "columns": ["Cloud", "Weather"], "example": "cloud overcast, drizzle"},
        {"label": "Glare", "columns": ["Glare", "GlareStart", "GlareEnd", "GlareRef"], "example": "glare slight, ten to two o'clock"},
        {"label": "Observers", "columns": ["Port", "Recorder", "Starboard"], "example": "port J S, recorder A B, starboard C D"},
        {"label": "Anything else", "columns": ["Notes"], "example": ""},
    ],
    "other_events": [                                  # 0.68: the Events table
        {"label": "Event", "columns": ["EventType"], "example": "CTD cast"},
        {"label": "ID", "columns": ["ID"], "example": "C seven"},
        {"label": "Anything else", "columns": ["Notes"], "example": ""},
    ],
}
VOICE_CHOICES = {"voice_mode": ("press", "hold"), "voice_format": ("wav16", "flac16", "wav48"),
                 "voice_backup_format": ("flac16", "wav16"), "voice_unsure": ("guess", "blank"),
                 "voice_stt_power": ("any", "plugged", "battery")}


def clean_voice_scripts(v) -> dict | None:
    """None (the defaults) or {table: [{label, columns, example}]} with known columns only."""
    from . import schema
    if v is None:
        return None
    if not isinstance(v, dict):
        raise ValueError("Voice scripts are one list of prompts per table.")
    out = {}
    for tab in v:                       # 0.68: Sightings, Effort and the template's own tables
        items = v.get(tab)
        if items is None or not re.fullmatch(r"[a-z][a-z0-9_]{0,29}", str(tab)):
            continue
        if not isinstance(items, list):
            raise ValueError("Voice scripts are one list of prompts per table.")
        if tab not in schema.TABS:      # a table of another template: kept as it is
            out[tab] = [x for x in items[:30] if isinstance(x, dict)]
            continue
        if tab not in schema.voice_tabs():
            continue
        keys = {c["key"] for c in schema.TABS[tab]["columns"] if not c.get("hidden") and not c.get("readonly")}
        rows = []
        for x in items[:30]:
            if not isinstance(x, dict):
                continue
            label = str(x.get("label") or "").strip()[:60]
            cols = [c for c in (x.get("columns") or []) if c in keys][:8]
            if not label:
                raise ValueError(f"{schema.TABS[tab]['title']} script: each prompt needs a label.")
            rows.append({"label": label, "columns": cols, "example": str(x.get("example") or "").strip()[:120]})
        out[tab] = rows
    return out


def voice_scripts(settings: dict) -> dict:
    """The scripts in use: the saved ones, else the defaults; a table of the template without either gets one
    prompt per column it can be given by voice (0.68)."""
    from . import schema
    saved = settings.get("voice_scripts") or {}
    out = {}
    for t in dict.fromkeys([*schema.voice_tabs(), *DEFAULT_VOICE_SCRIPTS]):
        if t in saved:
            out[t] = saved[t]
        elif t in DEFAULT_VOICE_SCRIPTS:
            out[t] = DEFAULT_VOICE_SCRIPTS[t]
        else:
            out[t] = [{"label": c["label"], "columns": [c["key"]], "example": ""} for c in schema.TABS[t]["columns"]
                      if not c.get("hidden") and not c.get("readonly") and c["type"] not in ("seq", "datetime", "lat", "lon")
                      and c["key"] not in ("RowID", "VesHdg")]
    return out


def clean_voice_settings(updates: dict) -> dict:
    u = dict(updates)
    for k, allowed in VOICE_CHOICES.items():
        if k in u and u[k] not in allowed:
            raise ValueError(f"{k}: one of {', '.join(allowed)}.")
    for k, lo, hi in (("voice_quiet_s", 0, 60), ("voice_max_s", 10, 1800)):
        if k in u:
            try:
                n = float(u[k])
            except (TypeError, ValueError):
                raise ValueError(f"{k}: a number of seconds.") from None
            if not lo <= n <= hi:
                raise ValueError(f"{k}: {lo}–{hi} s.")
            u[k] = int(n) if n == int(n) else n
    if "voice_preroll_s" in u:
        try:
            n = float(u["voice_preroll_s"])
        except (TypeError, ValueError):
            n = -1
        if n not in (0, 1.5, 3):
            raise ValueError("The pre-roll is 0, 1.5 or 3 s.")
        u["voice_preroll_s"] = n
    if "voice_model" in u:
        from .voice_stt import MODEL_KEYS
        if u["voice_model"] not in MODEL_KEYS:
            raise ValueError(f"voice_model: one of {', '.join(MODEL_KEYS)}.")
    if "voice_stt_min_pct" in u:
        try:
            n = int(float(u["voice_stt_min_pct"]))
        except (TypeError, ValueError):
            n = -1
        if not 5 <= n <= 95:
            raise ValueError("The battery level is 5–95 %.")
        u["voice_stt_min_pct"] = n
    if "voice_words" in u:
        u["voice_words"] = " ".join(str(u["voice_words"] or "").split())[:600]
    for k in ("voice_beeps", "voice_backup", "voice_on", "voice_stt", "voice_highpass"):
        if k in u:
            u[k] = bool(u[k])
    if "voice_device" in u:
        u["voice_device"] = str(u["voice_device"] or "")[:200]
    if "voice_scripts" in u:
        u["voice_scripts"] = clean_voice_scripts(u["voice_scripts"])
    return u

class Config:
    """Spyhop's folder: the current template (templates/current), this computer's settings
    (spyhop-local.json) and the other folders. Settings are one dict in memory (self.settings);
    save_settings() writes the shared ones to spyhop-config.json and the rest to spyhop-local.json."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.templates_root = self.root / "templates"
        self.current_dir = self.templates_root / "current"
        self.saved_dir = self.templates_root / "saved"
        self.backups_dir = self.templates_root / "backups"
        self.charts_dir = self.root / "charts"
        self.overlays_dir = self.root / "overlays"
        self.routes_dir = self.root / "routes"          # saved routes (Tools → Routes), one GPX file each
        self.waypoints_dir = self.root / "waypoints"    # 0.97: waypoints.csv (Tools → Waypoints), out of the data folder
        self.tile_cache_dir = self.root / "tile_cache"
        self.notices: list[str] = []
        self.root.mkdir(parents=True, exist_ok=True)
        for d in (self.current_dir, self.saved_dir, self.backups_dir, self.charts_dir, self.overlays_dir, self.routes_dir,
                  self.waypoints_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.ensure_defaults()
        self.load()
        self._resolve_data_dir()
        self.reload()

    # -- paths -----------------------------------------------------------------
    @property
    def config_path(self) -> Path:
        return self.current_dir / CONFIG_FILE

    @property
    def local_path(self) -> Path:
        return self.root / LOCAL_FILE

    def list_path(self, name: str) -> Path:
        return self.current_dir / f"{name}.csv"

    @property
    def shortcuts_path(self) -> Path:
        return self.current_dir / "shortcuts.csv"

    @property
    def rules_path(self) -> Path:
        return self.current_dir / "rules.csv"

    @property
    def checklists_path(self) -> Path:
        """0.118: the checklists (checklists.py), part of the template's protocol part."""
        return self.current_dir / "checklists.json"

    def save_checklists(self, items) -> list[dict]:
        """Replace the checklists (Template → Checklists). Raises ValueError listing the problems."""
        from . import checklists as C
        out, probs = C.clean(items)
        if probs:
            raise ValueError("\n".join(probs[:12]))
        self.checklists_path.parent.mkdir(parents=True, exist_ok=True)
        self.checklists_path.write_text(C.dump(out), encoding="utf-8")
        self.reload()
        return self.checklists

    @property
    def tables_path(self) -> Path:
        """0.65: the custom tables (tables.py), part of the template's data part."""
        return self.current_dir / "tables.json"

    def tables_text(self) -> str:
        try:
            return self.tables_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def save_tables(self, items) -> list[dict]:
        """Replace the custom tables (Template → Tables). Raises ValueError listing every problem."""
        from . import tables as T
        own = [{k: v for k, v in x.items() if k != "rows"} for x in self.custom_lists]     # 0.103: entries in their CSVs
        tabs, problems = T.clean({"tables": items, "lists": own}, lists=set(DEFAULT_LISTS),
                                 event_types=[r["name"] for r in self.lists.get("event_types", [])])
        if problems:
            raise ValueError("\n".join(problems))
        self._write_tables(T.dump(tabs, own))
        return self.tables

    def _write_tables(self, text: str):
        p = self.tables_path
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
        self.reload()

    def save_custom_lists(self, lists) -> list[dict]:
        """0.73: replace the team's own drop-down lists. A list a table's column uses can't be removed. Raises
        ValueError listing the problems. 0.103: tables.json has each list's name and columns; its entries are in
        <key>.csv beside the other lists (removed with the list)."""
        from . import tables as T
        out, problems = T.clean_lists(lists, taken=set(DEFAULT_LISTS))
        if not problems:
            try:
                doc = json.loads(self.tables_text() or "{}")
            except ValueError:
                doc = {}
            items = doc.get("tables", []) if isinstance(doc, dict) else doc
            tabs, tprobs = T.clean({"tables": items, "lists": out}, lists=set(DEFAULT_LISTS),
                                   event_types=[r["name"] for r in self.lists.get("event_types", [])])
            problems += tprobs
        if problems:
            raise ValueError("\n".join(problems))
        gone = {x["key"] for x in self.custom_lists} - {x["key"] for x in out}
        for x in out:
            self._write_text(self.list_path(x["key"]), T.list_csv(x))
        for k in gone:
            try:
                self.list_path(k).unlink()
            except OSError:
                pass
        self._write_tables(T.dump(tabs, out))
        return self.custom_lists

    def _write_text(self, p: Path, text: str):
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)

    def _read_own_list(self, x: dict) -> tuple[list[dict], list[str]]:
        """0.103: a list of the team's own from its CSV file (as edited by hand too): its entries, cleaned, and problems."""
        from . import tables as T
        try:
            b = self.list_path(x["key"]).read_bytes()
        except OSError:
            return T.clean_lists([dict(x, rows=[])])[0][0]["rows"], []
        for enc in ("utf-8-sig", "cp1252", "latin-1"):          # a spreadsheet may save it in Windows' encoding
            try:
                text = b.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        rows, notes = T.read_list_csv(x, text)
        lists, probs = T.clean_lists([dict(x, rows=rows)])
        return (lists[0]["rows"] if lists else []), [f"{x['key']}.csv: {n}" for n in notes] + probs

    # -- survey data folder (one folder per survey, nothing else) ------------------------
    @property
    def default_data_dir(self) -> Path:
        return self.root / "data"

    def _resolve_data_dir(self):
        # 0.45: always the "data" folder inside Spyhop's folder (it can't be changed any more)
        p = self.default_data_dir
        p.mkdir(parents=True, exist_ok=True)
        self.data_dir = p

    # One folder per survey (0.36): <data folder>/<survey>/ holds <survey>_sightings.csv … _track.csv,
    # _metadata.csv, _nmea.csv, the copy of the template it was started with (<survey>_template.zip),
    # its raw NMEA logs (nmea_logs/) and its exports (exports/). 0.97: the data folder holds nothing else
    # (waypoints are in waypoints/; nothing is exported or logged with no survey open), so deleting the
    # folders in it wipes the surveys off the computer.
    @property
    def waypoints_path(self) -> Path:
        return self.waypoints_dir / "waypoints.csv"

    def survey_dir(self, prefix: str) -> Path:
        return self.data_dir / prefix

    def _open_prefix(self) -> str | None:
        cur = self.current_survey()
        return cur["prefix"] if cur else None

    EXPORTS_STAGING = ".exports"

    @property
    def export_dir(self) -> Path | None:
        """Where an export, a report, a summary or a survey package is made before it's saved where the user chooses
        (or downloaded): 0.117, a hidden folder beside the data folder, emptied as each file is saved, downloaded or
        cancelled, and at startup; no copy is kept in the survey's folder (0.97–0.116: <survey>/exports). None
        without an open survey."""
        if not self._open_prefix():
            return None
        d = self.root / self.EXPORTS_STAGING
        d.mkdir(parents=True, exist_ok=True)
        return d

    def clear_export_staging(self) -> int:
        """0.117: remove files left in the staging folder (an export never saved or downloaded). Returns how many."""
        d = self.root / self.EXPORTS_STAGING
        n = 0
        if d.is_dir():
            for p in d.iterdir():
                try:
                    if p.is_file():
                        p.unlink()
                        n += 1
                except OSError:
                    pass
        return n

    @property
    def nmea_log_dir(self) -> Path | None:
        """The open survey's raw NMEA logs (0.97: the raw log is kept only while a survey is open)."""
        pre = self._open_prefix()
        return self.survey_dir(pre) / "nmea_logs" if pre else None

    def ensure_defaults(self):
        for name, (hdr, rows) in DEFAULT_LISTS.items():
            if not self.list_path(name).exists():
                _write_csv(self.list_path(name), hdr, rows)
        if not self.shortcuts_path.exists():
            _write_csv(self.shortcuts_path, *DEFAULT_SHORTCUTS)
        if not self.rules_path.exists():
            from .rules import DEFAULT_RULES
            _write_csv(self.rules_path, *DEFAULT_RULES)
        if not self.checklists_path.exists():             # 0.118: a short generic checklist before and after a survey
            from . import checklists as C
            self.checklists_path.parent.mkdir(parents=True, exist_ok=True)
            self.checklists_path.write_text(C.dump(C.clean(C.DEFAULT)[0]), encoding="utf-8")
        if not self.tables_path.exists():                 # 0.68: the default template has the Events table
            from . import tables as T
            self.tables_path.parent.mkdir(parents=True, exist_ok=True)
            self.tables_path.write_text(T.dump(T.clean([T.preset("other_events")])[0]), encoding="utf-8")
        if not self.config_path.exists() and not _bak(self.config_path).exists():  # 0.96: saved reports are the template's again (0.95 the computer's)
            reps = {}
            for p in sorted((Path(__file__).parent / "report_defs").glob("*.json")):     # the starting reports
                try:
                    reps[p.name] = json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            _write_json(self.config_path, {"spyhop_template": TEMPLATE_FORMAT, "history": [], "reports": reps})
        readme = self.charts_dir / "README.txt"
        if not readme.exists():
            self.charts_dir.mkdir(parents=True, exist_ok=True)
            readme.write_text(
                "Offline charts and maps, as .mbtiles files. Areas downloaded in Spyhop (Settings -> Basemap)\n"
                "are saved here, one file per area; you can also add MBTiles files of\n"
                "raster PNG/JPEG tiles. Each file appears under Offline map tiles in the map's layers menu (after\n"
                "\"Refresh\" in that section, or a restart). Copy a file to another computer's charts\n"
                "folder to use it there.\n\n"
                "Free NOAA nautical charts for US waters (updated weekly):\n"
                "  https://distribution.charts.noaa.gov/ncds/  -> click a region -> download the MBTiles file.\n", encoding="utf-8")

    # -- what can't change during an active survey (0.37) ------------------------------
    def locked_snapshot(self) -> dict:
        own = {}
        for x in getattr(self, "custom_lists", []):                 # 0.103: the team's own lists' CSV files
            try:
                own[x["key"]] = self.list_path(x["key"]).read_bytes()
            except OSError:
                own[x["key"]] = None
        return {"lists": {n: [dict(r) for r in self.lists.get(n, [])] for n in LOCKED_LISTS}, "own_files": own,
                "settings": {k: self.settings.get(k) for k in LOCKED_SETTINGS},
                "tables": getattr(self, "tables_loaded", self.tables_text())}   # 0.65: custom tables (as last read)

    def restore_locked(self, snap: dict) -> list[str]:
        """Put back the locked lists and settings from a snapshot (files too) if they changed; returns what was put back."""
        back = []
        for n, rows in snap["lists"].items():
            if self.lists.get(n) != rows and without_colors(self.lists.get(n)) == without_colors(rows):
                continue                     # only colors changed: allowed during a survey (0.40)
            if self.lists.get(n) != rows:
                hdr = list(dict.fromkeys([*DEFAULT_LISTS[n][0], *(k for r in rows for k in r)]))
                _write_csv(self.list_path(n), hdr, [[r.get(c, "") for c in hdr] for r in rows])
                self.lists[n] = rows
                back.append(f"{n}.csv")
        for k, b in (snap.get("own_files") or {}).items():
            p = self.list_path(k)
            try:
                now = p.read_bytes()
            except OSError:
                now = None
            if now != b and not _only_shown_differs(now, b):     # 0.113: Shown ticks may change during a survey
                if b is None:
                    p.unlink(missing_ok=True)
                else:
                    p.write_bytes(b)
                back.append(f"{k}.csv")
        if "tables" in snap and self.tables_text() != snap["tables"]:
            if snap["tables"]:
                self.tables_path.write_text(snap["tables"], encoding="utf-8")
            else:
                try:
                    self.tables_path.unlink()
                except OSError:
                    pass
            back.append("tables.json")
        changed = {k: v for k, v in snap["settings"].items() if self.settings.get(k) != v}
        if changed:
            self.settings.update(changed)
            self.save()
            back += [LOCKED_SETTINGS[k] for k in changed]
        return back

    def list_header(self, name: str) -> list[str]:
        """The columns of a list file as they are now (known ones first)."""
        known = DEFAULT_LISTS[name][0]
        try:
            with open(self.list_path(name), newline="", encoding="utf-8-sig") as fh:
                have = [h.strip() for h in next(csv.reader(fh), []) if h.strip()]
        except OSError:
            have = []
        return known + [h for h in have if h not in known]

    def colors_only_change(self, name: str, rows: list[dict]) -> bool:
        """True if `rows` differ from the list in use only in their colors, groups or Shown ticks (allowed during a survey)."""
        if name not in DEFAULT_LISTS:
            # 0.113: the team's own lists: only their Shown ticks (they have no colors or groups)
            x = next((x for x in self.custom_lists if x["key"] == name), None)
            if x is None:
                return False
            hdr = _tables().list_csv_header(x)[0]
        else:
            hdr = self.list_header(name)
        new = [{c: str((r or {}).get(c, "") or "").strip() for c in hdr} for r in rows or []]
        new = [r for r in new if any(r.values())]
        old = [{c: str(r.get(c, "") or "").strip() for c in hdr} for r in self.lists.get(name, [])]
        return without_colors(new) == without_colors(old)

    def save_list(self, name: str, rows: list[dict]) -> list[dict]:
        """Replace a drop-down list (Template → Dropdowns). Raises ValueError listing the problems."""
        if name not in DEFAULT_LISTS:
            mine = [dict(x) for x in self.custom_lists]           # 0.73: one of the team's own lists
            for x in mine:
                if x["key"] == name:
                    x["rows"] = rows
                    self.save_custom_lists(mine)
                    return self.lists[name]
            raise ValueError("Unknown list")
        hdr = self.list_header(name)
        cols = LIST_COLUMNS[name]
        out, problems, seen = [], [], {c: {} for c in hdr if c in UNIQUE_COLUMNS}
        for i, r in enumerate(rows or [], 1):
            row = {c: str((r or {}).get(c, "") or "").strip() for c in hdr}
            if not any(row.values()):
                continue                                    # a blank row is simply dropped
            if not row["name"]:
                problems.append(f"Row {i}: {cols['name']} is empty.")
            if name == "reticles" and row["name"]:
                try:
                    row.update(_clean_reticle(row))
                except ValueError as e:
                    problems.append(f"Row {i} ({row['name']}): {e}")
            if row["name"].lower() == OTHER.lower():
                row["name"] = OTHER
            if name == "effort" and row["name"]:
                req = next((x for x in schema.EFFORT_REQUIRED if x.lower() == row["name"].lower()), None)
                if req:
                    row["name"], row["status"] = req, "off"          # always these names, never on effort
                st = row.get("status", "").strip().lower()
                if st not in ("on", "off"):
                    problems.append(f"Row {i} ({row['name']}): Status must be on or off.")
                row["status"] = st
                if re.search(r"[,;|]", row["name"]):
                    problems.append(f"Row {i}: the name can't contain , ; or |.")
            if "shown" in row:                              # 0.75: yes (blank) or no
                sh = row["shown"].lower()
                if sh in ("", "yes", "y", "1", "true", "x", "✓"):
                    row["shown"] = "yes"
                elif sh in ("no", "n", "0", "false"):
                    row["shown"] = "no"
                else:
                    problems.append(f"Row {i} ({row['name']}): Shown must be yes or no.")
            if row.get("value"):                            # 0.75: visibility (nm) and sea state
                try:
                    v = float(row["value"].replace(",", "."))
                    if v < 0 or v != v:
                        raise ValueError
                    row["value"] = f"{v:g}"
                except ValueError:
                    problems.append(f"Row {i} ({row['name']}): {cols.get('value', 'Value')} must be a number, 0 or more.")
            if name == "effort" and row["name"] in schema.EFFORT_REQUIRED:   # 0.81: the code is written in, like the others
                row["status"] = "off"
            if row.get("color") and not _COLOR.match(row["color"]):
                problems.append(f"Row {i}: “{row['color']}” isn't a color (use a name like red, or #rrggbb).")
            for c, prev in seen.items():
                v = row.get(c, "").lower()
                if v and v in prev:
                    problems.append(f"Row {i}: {cols.get(c, c)} “{row[c]}” is already used in row {prev[v]}.")
                elif v:
                    prev[v] = i
            out.append(row)
        if not out:
            problems.append("The list can't be empty.")
        if out and name in OTHER_LISTS and not any(r["name"] == OTHER for r in out):   # always there (0.40): put back at the end
            out.append({c: other_row(name).get(c, "") for c in hdr})
        if name == "effort":
            have = {r["name"] for r in out}
            miss = [x for x in schema.EFFORT_REQUIRED if x not in have]
            if miss:
                problems.append(f"The effort list must include {', '.join(miss)} ({'they are' if len(miss) > 1 else 'it is'} needed to start and end a survey and to mark trackline breaks).")
            if not any(r["status"] == "on" for r in out):
                problems.append("At least one entry must be on effort (Status on).")
        if problems:
            raise ValueError("\n".join(problems[:12]) + (f"\n… and {len(problems) - 12} more." if len(problems) > 12 else ""))
        _write_csv(self.list_path(name), hdr, [[r[c] for c in hdr] for r in out])
        self.reload()
        return out

    def save_shortcuts(self, rows: list[dict], tabs: dict | None = None) -> list[dict]:
        """Replace the keyboard shortcuts (Template → Shortcuts). `tabs` maps data tabs to their column keys,
        to check pre-fills. Raises ValueError listing the problems."""
        out, problems, seen = [], [], {}
        for i, r in enumerate(rows or [], 1):
            combo, action, prefill, focus = (str((r or {}).get(k, "") or "").strip() for k in ("combo", "action", "prefill", "focus"))
            if not combo and not action and not prefill:
                continue
            try:
                combo = clean_combo(combo)
            except ValueError as e:
                problems.append(f"Row {i}: the keys {combo or '(none)'} — {e}.")
            verb, _, arg = action.partition(":")
            if not (action in SHORTCUT_ACTIONS or (verb in SHORTCUT_VERBS and re.fullmatch(r"[a-z_]+", arg or ""))):
                problems.append(f"Row {i}: “{action or '(none)'}” isn't an action Spyhop knows.")
            if verb == "add" and tabs is not None and arg not in tabs:
                problems.append(f"Row {i}: there's no {arg} table to add a row to.")
            if verb == "record" and arg not in RECORD_TARGETS and not (tabs and arg in tabs and arg not in ("marks", "recordings", "images")):
                problems.append(f"Row {i}: record:{arg} — record:sightings, record:effort, record:events (Events), "
                                f"record:<one of the template's tables> or record:note.")
            if prefill:
                for part in prefill.split(";"):
                    k, eq, v = part.partition("=")
                    if not part.strip():
                        continue
                    if not eq or not k.strip():
                        problems.append(f"Row {i}: pre-fill “{part.strip()}” should look like Column=value.")
                    elif verb == "add" and tabs and arg in tabs and k.strip() not in tabs[arg]:
                        problems.append(f"Row {i}: the {arg} table has no column “{k.strip()}”.")
                    elif not (verb == "add" or action == "add-current"):
                        problems.append(f"Row {i}: only shortcuts that add a row can pre-fill columns.")
                        break
            if focus:                       # 0.51: the column to select in the new row
                if not (verb == "add" or action in ("add-current", "add-resight")):
                    problems.append(f"Row {i}: only shortcuts that add a row can choose the column to select.")
                elif tabs is not None:
                    where = [arg] if verb == "add" else ["sightings"] if action == "add-resight" else [t for t in ("sightings", "effort", "events") if t in tabs]
                    if not any(focus in tabs.get(t, ()) for t in where):
                        problems.append(f"Row {i}: the {arg if verb == 'add' else 'data'} table has no column “{focus}” to select.")
            key = combo.lower()
            if key in seen:
                problems.append(f"Row {i}: {combo} is already used in row {seen[key]}.")
            else:
                seen[key] = i
            out.append({"combo": combo, "action": action, "prefill": prefill, "focus": focus})
        if problems:
            raise ValueError("\n".join(problems[:12]) + (f"\n… and {len(problems) - 12} more." if len(problems) > 12 else ""))
        _write_csv(self.shortcuts_path, DEFAULT_SHORTCUTS[0], [[r["combo"], r["action"], r["prefill"], r["focus"]] for r in out])
        self.reload()
        return out

    def reload_rules(self):
        """The rules, checked against the tables in use (0.71: called again when the template's tables change,
        since a rule may be on one of them or count its links)."""
        from . import rules as R
        try:
            self.rules, self.rule_problems = R.load(_read_csv(self.rules_path))
        except FileNotFoundError:
            self.rules, self.rule_problems = [], []

    def save_rules(self, rows: list[dict]) -> list[dict]:
        """Replace the rules (Template → Rules). Raises ValueError listing the problems."""
        from . import rules as R
        problems, out = [], []
        for i, r in enumerate(rows or [], 1):
            c = R.clean_rule(r, i, problems)
            if c:
                out.append(c)
        if problems:
            raise ValueError("\n".join(problems))
        _write_csv(self.rules_path, R.COLUMNS, [R.to_csv_row(r) for r in out])
        self.reload()
        return self.rules

    def reload(self):
        """Read the lists, shortcuts and rules again (they're CSV files in templates/current)."""
        self.lists: dict[str, list[dict]] = {}
        for name in DEFAULT_LISTS:
            try:
                self.lists[name] = [r for r in _read_csv(self.list_path(name)) if r.get("name")]
            except FileNotFoundError:
                self.lists[name] = []
        for name in DEFAULT_LISTS:          # every list has Other (0.40); one without it gets it at the end
            rows = self.lists[name]
            if name in OTHER_LISTS and rows and not any(r.get("name") == OTHER for r in rows) and self.list_path(name).exists():
                hdr = self.list_header(name)
                rows.append({c: other_row(name).get(c, "") for c in hdr})
                try:
                    _write_csv(self.list_path(name), hdr, [[r.get(c, "") for c in hdr] for r in rows])
                except OSError:
                    pass
        schema.set_effort_list(self.lists.get("effort"))
        try:
            self.shortcuts = [r for r in _read_csv(self.shortcuts_path) if r.get("combo")]
        except FileNotFoundError:
            self.shortcuts = []
        self.reload_rules()
        from . import checklists as C                  # 0.118
        try:
            self.checklists = C.load_text(self.checklists_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            self.checklists = []
        from . import tables as T                      # 0.65: custom tables
        self.tables_loaded = self.tables_text()
        self.custom_lists = T.load_lists(self.tables_loaded)      # 0.73: the team's own lists
        self.own_list_problems = {}
        for x in self.custom_lists:                                 # 0.103: their entries are in their CSV files
            x["rows"], probs = self._read_own_list(x)
            self.lists[x["key"]] = x["rows"]
            if probs:
                self.own_list_problems[x["key"]] = probs
        try:
            self.tables, self.table_problems = T.clean(json.loads(self.tables_loaded), lists=set(DEFAULT_LISTS),
                                                       event_types=[r["name"] for r in self.lists.get("event_types", [])]) \
                if self.tables_loaded.strip() else ([], [])
        except ValueError as e:
            self.tables, self.table_problems = [], [f"tables.json can't be read ({e})."]
        if self.table_problems:
            self.tables = [t for t in self.tables if t["key"]]
        # the online map layers are defined in code, so fixes arrive with updates
        hdr = DEFAULT_TILE_SOURCES[0]
        self.tile_sources = [dict(zip(hdr, r)) for r in DEFAULT_TILE_SOURCES[1]]
        extra = os.environ.get("SPYHOP_EXTRA_TILE_SOURCES")      # tests only: a CSV of more layers (same columns)
        if extra:
            try:
                self.tile_sources += [r for r in _read_csv(Path(extra)) if r.get("name") and r.get("url")]
            except OSError:
                pass
        self.mbtiles = sorted(p.name for p in self.charts_dir.glob("*.mbtiles"))

    # -- settings, map display, saved reports and the record of changes --------
    def load(self):
        """Read spyhop-local.json and templates/current/spyhop-config.json into settings, display,
        reports and history."""
        s = json.loads(json.dumps(DEFAULT_SETTINGS))
        local = _read_json(self.local_path, self.notices)
        loc = local.get("settings") if isinstance(local.get("settings"), dict) else {}
        s.update({k: v for k, v in loc.items() if k in DEFAULT_SETTINGS and k not in SHARED_SETTINGS})
        self.survey_record = local.get("current_survey") if isinstance(local.get("current_survey"), dict) else None
        doc = _read_json(self.config_path, self.notices)
        self.doc = doc
        shared = doc.get("settings") if isinstance(doc.get("settings"), dict) else {}
        s.update({k: v for k, v in shared.items() if k in SHARED_SETTINGS})
        # 0.95: map feeds, online overlays and the map display are this computer's (were in the template)
        if isinstance(local.get("map_feeds"), list):
            s["online_feeds"] = [f for f in local["map_feeds"] if isinstance(f, dict)]
        if isinstance(local.get("online_overlays"), dict):
            s["online_display"] = local["online_overlays"]
        s["nmea_sources"] = clean_inputs(s.get("nmea_sources"))
        s["timezone"] = clean_timezone(s.get("timezone"))
        try:
            s["reminders"] = clean_reminders(s.get("reminders"))
        except ValueError:
            s["reminders"] = [dict(r) for r in DEFAULT_SETTINGS["reminders"]]
        self.settings = s
        display = dict(DEFAULT_DISPLAY)
        if isinstance(local.get("map_display"), dict):
            display.update({str(k): str(v) for k, v in local["map_display"].items()})
        self.display = display
        self.reports = {str(k): v for k, v in doc["reports"].items()} if isinstance(doc.get("reports"), dict) else {}
        self.history = [e for e in doc.get("history") or [] if isinstance(e, dict)]

    def _config_doc(self) -> dict:
        """templates/current/spyhop-config.json as it should be now."""
        s = self.settings
        doc = {k: v for k, v in self.doc.items()
               if k not in ("settings", "nmea_inputs", "map_feeds", "online_overlays", "map_display", "reports", "history")}
        doc.update({
            "spyhop_template": TEMPLATE_FORMAT,
            "history": self.history,
            "settings": {k: s.get(k) for k in SHARED_SETTINGS},
            "reports": self.reports,                  # 0.96: the template's again
        })
        return doc

    def save(self):
        """Write both files from what's in memory."""
        self.doc = self._config_doc()
        _write_json(self.config_path, self.doc)
        local = {k: v for k, v in self.settings.items() if k not in SHARED_SETTINGS
                 and k not in ("online_feeds", "online_display")}
        out = {"settings": local, "current_survey": self.survey_record, "map_display": dict(self.display),
               "map_feeds": self.settings.get("online_feeds") or []}     # 0.95: this computer's
        if self.settings.get("online_display"):
            out["online_overlays"] = self.settings["online_display"]
        _write_json(self.local_path, out)

    def save_settings(self, updates: dict | None = None):
        if updates and "reminders" in updates:
            updates = {**updates, "reminders": clean_reminders(updates["reminders"])}
        if updates and "reminder_done" in updates:
            d = updates["reminder_done"]
            updates = {**updates, "reminder_done": {str(k)[:40]: str(v)[:40] for k, v in d.items()} if isinstance(d, dict) else {}}
        if updates and any(k.startswith("voice_") for k in updates):
            updates = clean_voice_settings(updates)
        if updates and "battery_warn_pct" in updates:
            try:
                n = int(float(updates["battery_warn_pct"]))
            except (TypeError, ValueError):
                raise ValueError("The battery warning level is a percentage.") from None
            if not 1 <= n <= 95:
                raise ValueError("The battery warning level is 1–95 %.")
            updates = {**updates, "battery_warn_pct": n}
        if updates and "timezone" in updates:
            updates = {**updates, "timezone": clean_timezone(updates["timezone"])}
        if updates and "nmea_sources" in updates:
            updates = {**updates, "nmea_sources": clean_inputs(updates["nmea_sources"])}
        if updates and updates.get("resight_combine") is not None:          # 0.89
            from .combine import clean as _combine_clean
            updates = {**updates, "resight_combine": _combine_clean(updates["resight_combine"])}
        if updates and "narwc_export" in updates and updates["narwc_export"] is not None:
            from .narwc.fields import clean_settings as _narwc_clean
            updates = {**updates, "narwc_export": _narwc_clean(updates["narwc_export"])}
        if updates and "export_tools" in updates:
            v = updates["export_tools"]
            updates = {**updates, "export_tools": [x for x in EXPORT_TOOLS if isinstance(v, (list, tuple)) and x in v]}
        if updates and "internet_use" in updates and updates["internet_use"] not in ("full", "low", "none"):
            raise ValueError("Internet use is Full, Low data or No data.")
        if updates and "event_log" in updates and updates["event_log"] not in ("auto", "show", "hide"):
            updates = {**updates, "event_log": "auto"}
        if updates and "keep_awake" in updates and updates["keep_awake"] not in ("off", "survey", "always"):
            updates = {**updates, "keep_awake": "survey"}
        if updates and "altitude_source" in updates and updates["altitude_source"] not in ("setting", "gps"):
            raise ValueError("New sightings' Alt must be setting or gps.")
        if updates and "altitude_unit" in updates and updates["altitude_unit"] not in ("ft", "m"):
            raise ValueError("The altitude unit is ft or m.")
        if updates and "audio" in updates:
            updates = {**updates, "audio": bool(updates["audio"])}
        for k in ("images", "images_caption"):                          # 0.101
            if updates and k in updates:
                updates = {**updates, k: bool(updates[k])}
        if updates and "images_size" in updates and updates["images_size"] not in ("large", "medium", "original"):
            raise ValueError("The stored size is large, medium or original.")
        if updates and "images_quality" in updates:
            try:
                q = float(updates["images_quality"])
            except (TypeError, ValueError):
                raise ValueError("The JPEG quality is a number from 0.6 to 0.95.") from None
            updates = {**updates, "images_quality": min(0.95, max(0.6, q))}
        if updates and "backup_drive" in updates:
            from .backups import clean_drive
            updates = {**updates, "backup_drive": clean_drive(updates["backup_drive"])}
        if updates and "backup_pull" in updates:
            from .backups import clean_pull
            updates = {**updates, "backup_pull": clean_pull(updates["backup_pull"])}
        if updates and "entry_tab" in updates:
            updates = {**updates, "entry_tab": bool(updates["entry_tab"])}
        if updates and "entry_follow" in updates:
            updates = {**updates, "entry_follow": bool(updates["entry_follow"])}
        if updates and "all_species" in updates:
            updates = {**updates, "all_species": bool(updates["all_species"])}
        if updates and "observer_altitude" in updates:
            v = str(updates["observer_altitude"] if updates["observer_altitude"] is not None else "").strip()
            unit = updates.get("altitude_unit") or self.settings.get("altitude_unit", "ft")
            if v:
                try:
                    f = float(v)
                except ValueError:
                    raise ValueError("The default observer altitude is a number (or blank).")
                top = 60000 if unit == "ft" else 18000
                if not 0 < f <= top:
                    raise ValueError(f"The default observer altitude is more than 0 and at most {top} {unit}.")
                v = f"{f:g}"
            updates = {**updates, "observer_altitude": v}
        if updates and "tracker_stale_min" in updates:
            try:
                n = int(float(updates["tracker_stale_min"]))
            except (TypeError, ValueError):
                raise ValueError("Trackers greyed out after: a number of minutes.")
            updates = {**updates, "tracker_stale_min": max(1, min(7 * 24 * 60, n))}
        for k, (lo, hi, what) in {"nav_arrival_nm": (0.001, 10, "The arrival distance is 0.001–10 nm."),
                                  "nav_average_s": (5, 1800, "Average speeds over 5–1800 s."),
                                  "nav_eta_speed_kn": (0.1, 100, "The fixed speed is 0.1–100 kn.")}.items():
            if updates and k in updates:
                try:
                    f = float(updates[k])
                except (TypeError, ValueError):
                    raise ValueError(what) from None
                if not lo <= f <= hi:
                    raise ValueError(what)
                updates = {**updates, k: int(f) if k == "nav_average_s" else f}
        for k in ("unit_guess_below", "unit_guess_above"):
            if updates and k in updates:
                try:
                    f = float(updates[k])
                except (TypeError, ValueError):
                    raise ValueError("The distance-unit guess limits are numbers.") from None
                if not 0 <= f <= 100000:
                    raise ValueError("The distance-unit guess limits are 0 to 100000.")
                updates = {**updates, k: int(f) if f == int(f) else f}
        for k in ("unit_guess_small", "unit_guess_large"):
            if updates and k in updates and updates[k] not in ("m", "km", "nm", "mi", "yd"):
                raise ValueError("A guessed unit is m, km, nm, mi or yd.")
        if updates and "unit_guess" in updates and not isinstance(updates["unit_guess"], bool):
            raise ValueError("Guessing the distance unit is on or off.")
        lo = (updates or {}).get("unit_guess_below", self.settings.get("unit_guess_below", 5))
        hi = (updates or {}).get("unit_guess_above", self.settings.get("unit_guess_above", 5))
        if updates and ({"unit_guess_below", "unit_guess_above"} & set(updates)) and float(lo) > float(hi):
            raise ValueError("The “below” limit of the distance-unit guess must not be more than the “above” limit.")
        if updates and "nav_eta_mode" in updates and updates["nav_eta_mode"] not in ("measured", "fixed"):
            raise ValueError("ETAs come from the measured speed or a fixed speed.")
        for k in ("nav_auto_advance", "nav_show_box"):
            if updates and k in updates and not isinstance(updates[k], bool):
                raise ValueError("That navigation setting is on or off.")
        if updates and "qc_auto_minutes" in updates:
            try:
                n = int(float(updates["qc_auto_minutes"] or 0))
            except (TypeError, ValueError):
                n = 0
            updates = {**updates, "qc_auto_minutes": max(0, min(30, n))}
        for k, v in (updates or {}).items():
            if k in DEFAULT_SETTINGS:
                self.settings[k] = v
        self.save()

    def save_display(self, updates: dict, replace: bool = False):
        self.display = dict(DEFAULT_DISPLAY) if replace else self.display
        self.display.update({k: str(v) for k, v in updates.items()})
        self.save()

    def save_reports(self, reports: dict):
        self.reports = dict(reports)
        self.save()

    def save_history(self, history: list[dict]):
        self.history = list(history)
        self.save()

    def shared_settings(self) -> dict:
        return {k: self.settings.get(k) for k in SHARED_SETTINGS}

    # -- the open survey ---------------------------------------------------------
    def current_survey(self) -> dict | None:
        data = self.survey_record
        if not data or not data.get("prefix"):
            return None
        if data.get("data_dir") and Path(data["data_dir"]) != self.data_dir:
            return None          # it belongs to a different data folder
        return data

    def set_current_survey(self, survey: dict | None):
        self.survey_record = None if survey is None else {**survey, "data_dir": str(self.data_dir)}
        self.save()

    def public(self) -> dict:
        return {
            "lists": dict(self.lists),
            "shortcuts": self.shortcuts,
            "list_columns": {**{k: self.list_header(k) for k in DEFAULT_LISTS},
                             **{x["key"]: [k for k in ("name", "code", "definition") if k not in x.get("hide", [])]
                                + [c["key"] for c in x.get("columns", [])] + ["shown"] for x in self.custom_lists}},       # 0.105: Code, Definition untickable; 0.113: Shown
            "list_labels": {**LIST_COLUMNS, **{x["key"]: {"name": "Label", "code": "Code", "definition": "Definition",
                                                          **{c["key"]: c["label"] for c in x.get("columns", [])}, "shown": "Shown"} for x in self.custom_lists}},
            # 0.73; 0.102: with the list's own columns
            "custom_lists": [{"key": x["key"], "label": x["label"], "columns": x.get("columns", []), "hide": x.get("hide", [])} for x in self.custom_lists],
            "own_list_problems": getattr(self, "own_list_problems", {}),          # 0.103: what a list's CSV file had wrong
            "list_column_types": _tables().LIST_COL_TYPES,
            "table_preset_lists": _tables().PRESET_LISTS,
            "coded_lists": list(CODED_LISTS),                                                       # 0.75: lists with codes
            "default_shortcuts": [dict(zip(DEFAULT_SHORTCUTS[0], r)) for r in DEFAULT_SHORTCUTS[1]],
            "rules": self.rules,
            "rule_problems": self.rule_problems,
            "checklists": getattr(self, "checklists", []),                                   # 0.118
            "checklists_info": __import__("spyhop.checklists", fromlist=["info"]).info(),
            "rules_info": rules_info(),
            "combine_info": __import__("spyhop.combine", fromlist=["info"]).info(),     # 0.89: Tools → Resights
            "tables": self.tables, "table_problems": self.table_problems,     # 0.65: custom tables
            "table_presets": _table_presets(), "table_event_types": _table_event_types(),
            "fill_sources": __import__("spyhop.fill", fromlist=["public"]).public(),          # 0.79: instrument readings
            "table_builtins": _table_builtins(),                              # 0.69: Sightings and Effort
            "display": self.display,
            "settings": self.settings,
            "tile_sources": self.tile_sources,
            "mbtiles": self.mbtiles,
            "root": str(self.root),
            "data_dir": str(self.data_dir),
            "default_data_dir": str(self.default_data_dir),
            "current_dir": str(self.current_dir),
        }


def _table_builtins() -> dict:
    from . import tables as T
    return {k: {"default": T.builtin_default(k), "info": T.builtin_info(k), "title": schema.TABS[k]["title"]}
            for k in T.EDITABLE} | {"_groups": T.GROUP_LABELS, "_own_types": list(T.OWN_TYPES)}


def _tables():
    from . import tables
    return tables


def _table_presets() -> dict:
    from .tables import PRESETS
    return PRESETS


def _table_event_types() -> dict:
    from .tables import PRESET_EVENT_TYPES
    return PRESET_EVENT_TYPES


def rules_info() -> dict:
    from .rules import schema_info
    return schema_info()


def _parse_json(p: Path) -> dict | None:
    """The file's JSON object, or None if it can't be read or isn't one."""
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def _bak(p: Path) -> Path:
    return p.with_name("." + p.name + ".bak")            # hidden: never read as part of a template folder


def _read_json(p: Path, notices: list | None = None) -> dict:
    """0.110 (code review H3): a settings file. Missing: {} (a new computer). Damaged (a power cut while it was
    saved, say): the copy kept by the save before (.<name>.bak) is used, and the damaged file is kept aside as
    .<name>.damaged-<time> (never overwritten); with no good copy, {} (the defaults). Either way a notice says so."""
    if not p.exists():
        d = _parse_json(_bak(p)) if _bak(p).exists() else None      # a save stopped between its two renames
        return d or {}
    d = _parse_json(p)
    if d is not None:
        return d
    import logging
    from datetime import datetime
    aside = p.with_name(f".{p.name}.damaged-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
    try:
        os.replace(p, aside)
    except OSError:
        aside = p
    good = _parse_json(_bak(p))
    if good is not None:
        msg = (f"{p.name} couldn't be read, so Spyhop used the copy from the save before it. "
               f"The damaged file was kept as {aside.name}.")
    else:
        msg = (f"{p.name} couldn't be read and there was no good copy of it, so its settings are back to their "
               f"defaults. The damaged file was kept as {aside.name}.")
    logging.getLogger(__name__).warning(msg)
    if notices is not None and msg not in notices:
        notices.append(msg)
    return good or {}


def _fsync_dir(d: Path):
    if os.name == "nt":                     # Windows can't open a folder to flush it; its renames are journaled
        return
    try:
        fd = os.open(d, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write_json(p: Path, d: dict):
    """0.110 (code review H3): written to a temporary file and flushed to the disk before it replaces the old
    one, whose last good version is kept as .<name>.bak (so a power cut can't leave only a damaged file)."""
    import tempfile
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=p.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        try:
            os.chmod(tmp, 0o644)
        except OSError:
            pass
        if p.exists() and _parse_json(p) is not None:       # keep the last good version
            bak = _bak(p)
            fd2, name2 = tempfile.mkstemp(prefix=f".{bak.name}.", suffix=".tmp", dir=p.parent)
            os.close(fd2)
            try:
                import shutil
                shutil.copyfile(p, name2)
                os.replace(name2, bak)
            finally:
                Path(name2).unlink(missing_ok=True)
        os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)
    _fsync_dir(p.parent)
