"""Column definitions for each data tab, and the fixed (hardcoded) choice lists.

Column keys are the CSV headers. Display labels are kept short for the grid.
Types:
  id        hidden stable row id
  seq       auto-incrementing number (SightNo, EventNo)
  datetime  ISO 8601 with UTC offset in the CSV; shown in the survey time zone
  lat/lon   decimal degrees in the CSV; shown in the chosen DDM/DD/DMS format
  int, float, text
  choice    one value from a list (list = name of a config or fixed list)
  multi     several values from a list, stored separated by "; "
  bool      Map checkbox, stored as 1/0
"""
from __future__ import annotations


def col(key, type="text", label=None, list=None, auto=False, width=None, hidden=False,
        default="", copy=True, skip=False, help="", optional=None, readonly=False, na=False, off=False):
    """skip=True: a new row's cursor jumps over this column (filled in later, e.g. IDs).
    help: one-line description shown under the table when the column is selected.
    optional: the name of a Settings → General choice that shows or hides the column (it's always in the CSV).
    readonly: worked out by Spyhop, not typed (e.g. the effort segment).
    na: a number column that also takes NA (not applicable, e.g. calves of fishing gear).
    off: a feature column switched off in the default template (0.75: Transect); Template → Tables switches it on."""
    d = {"key": key, "type": type, "label": label or key, "list": list, "auto": auto,
         "width": width, "hidden": hidden, "default": default, "copy": copy, "skip": skip,
         "help": help, "optional": optional, "readonly": readonly, "na": na}
    if off:
        d["off"] = True
    return d


FIXED_LISTS = {
    # (0.75: count precision, ID reliability, sea state, glare and photos are drop-down lists, Template → Dropdowns)
    "brgref": ["M", "T", "R", "C"],              # C: clock bearing (1–12) relative to the heading
    # plus one "reticles-<name>" for each entry of the reticles list (Template → Dropdowns → Reticles)
    "distunit": ["m", "km", "nm", "mi", "yd"],
    "shapes": ["Circle", "Diamond", "Square", "Triangle", "Star"],
    "colors": ["red", "orange", "gold", "yellow", "green", "darkgreen", "teal", "cyan", "blue", "navy",
               "purple", "magenta", "pink", "brown", "black", "gray", "white"],
    "platform_type": ["Shipboard", "Aerial", "Stationary", "Other"],
    "rec_for": ["Sighting", "Effort", "Note"],          # 0.64: what a voice recording is for (0.68: + each custom table)
}

# 0.64: voice recordings. The table a recording is for (Recordings → For) and back.
REC_FOR = {"sightings": "Sighting", "effort": "Effort", "note": "Note"}   # 0.68: + "<table label>" per custom table
REC_TAB = {v: k for k, v in REC_FOR.items() if k != "note"}
# what a recording's Status can be (Phase 1: recording, saved, note, no-row, failed)
REC_STATUS = ("recording", "saved", "waiting", "transcribing", "filled", "checked", "transcribed", "no-speech", "note", "no-row", "failed")
VOICE_HELP = ("Voice: which recording this row came from (rec=N), and which of its values came from speech: "
              "u = not checked yet, q = a guess, m = not heard. Filled in by Spyhop; editing a value checks it.")

# Survey details kept with each survey in <survey>_metadata.csv
SURVEY_META = [
    ("platform_name", "Platform name", "Vessel, aircraft or station name"),
    ("platform_type", "Platform type", "Shipboard, Aerial, Stationary or Other"),
    # 0.48: a Stationary platform's position, used for every record of the survey (no GPS needed)
    ("platform_lat", "Station latitude", "Stationary platforms: the station's latitude, used for every record (e.g. 41 54.05 N)"),
    ("platform_lon", "Station longitude", "Stationary platforms: the station's longitude (e.g. 070 19.80 W)"),
    ("organization", "Organization", "Organization running the survey"),
    ("chief_scientist", "Chief scientist", "Chief scientist for this survey"),
    ("chief_scientist_email", "Chief scientist email", "name@example.org"),
    ("survey_notes", "Survey notes", "General notes or a summary of the survey: conditions, what went well, problems, follow-up"),
]
META_MULTILINE = {"survey_notes"}
STATION_META = ("platform_lat", "platform_lon")    # shown only for a Stationary platform (0.48)       # a text box of several lines in the Survey tab

COMMON_HEAD = [
    col("RowID", "id", hidden=True),
]

T_HELP = "Time the row was added (survey clock). Type HH:MM or HH:MM:SS to change the time of day."
MAP_HELP = "Show this row on the map — click or press Space to switch on/off."

# 0.88: the vessel's heading when the row was added: the NMEA heading (HDT/HDG), else the GPS course. Sightings and
# Effort only (custom tables had one until 0.87)
VESHDG = dict(col("VesHdg", "float", "VesHdg", auto=True, copy=False, width=60, skip=True,
                 help="Vessel heading (°T) when the row was added: from the heading sensor (NMEA HDT/HDG) if there is one, "
                  "else the GPS course. Bearings relative to the bow are turned into true bearings with it."), hidden_by_default=True)

TABS = {
    "sightings": {
        "title": "Sightings",
        "marker": True,
        "seq": "SightNo",
        "columns": COMMON_HEAD + [
            col("SightNo", "seq", "SigNo", width=60,
                help="Sighting number, assigned automatically. Photos and other records refer to it, so change it with care."),
            col("DateTime", "datetime", "Time", auto=True, help=T_HELP),
            col("PlatformLat", "lat", "PlatformLat", auto=True, help="Platform latitude from GPS when the row was added."),
            col("PlatformLon", "lon", "PlatformLon", auto=True, help="Platform longitude from GPS when the row was added."),
            # 0.88: shown with Columns… (hidden by default; was never shown): needed for bearings relative to the bow
            dict(VESHDG),
            col("Species", "choice", "Species", list="species", width=170,
                help="Species seen. Type part of the name or its code (e.g. HUWH) to filter: entries not shown in the drop-down are found this way too. List: Template → Dropdowns → Species."),
            col("Count", "int", "Num", width=50, help="Best estimate of the number of animals."),
            col("Calves", "int", "Calves", width=55, na=True,
                help="Number of calves, or NA where calves don't apply (dead birds, fishing gear, vessels…)."),
            col("ResightOf", "int", "ResNo", width=60, skip=True,
                help="Resight number: for a resight of animals already recorded (an approach, a focal follow), the SigNo of their first sighting. Blank for a new sighting. Resights aren’t counted again in the summary. “Add resight” fills it in."),
            col("NumConf", "choice", "Prec", list="count_precision", width=70,
                help="How precise Num is: Exact, ±1 … ±1000, At least (Num is a minimum), Estimated or Number unknown. List: Template → Dropdowns → Count precision."),
            col("IDrel", "choice", "IDrel", list="id_reliability", width=80,
                help="Confidence in the species identification: Definite, Probable, Possible (or Not recorded, for vessels, gear and debris). List: Template → Dropdowns → ID reliability."),
            col("Behaviors", "multi", "Behaviors", list="behaviors", width=160,
                help="Behaviors seen. Press Enter or double-click, then ↑/↓ and Space to tick several (each one’s definition is shown). Entries not shown in the list: Show all. List: Template → Dropdowns → Behaviors."),
            col("Cue", "choice", "Cue", list="cues", width=110,
                help="The sighting cue: what first drew the observer’s eye to the animals (blow, body at surface, breach…). List: Template → Dropdowns → Cues."),
            col("Observer", "choice", "Obs", list="crew", width=60, help="Who made the sighting. List: Template → Dropdowns → Crew."),
            col("Bearing", "float", "Bearing", width=65,
                help="Bearing from the vessel to the animals, 0–360°; negative counts back from 360 (−10 = 350, e.g. 10° to port for a relative bearing). With Ref C, a clock bearing 1–12 (picked from a list; 3 = 90° to starboard, 12 = dead ahead). Its reference is in Ref."),
            col("BrgRef", "choice", "Ref", list="brgref", width=45,
                help="Bearing reference: M = magnetic (compass), T = true, R = relative to the bow (000 = dead ahead), C = clock bearing relative to the bow (each hour 30°: 12 = dead ahead, 3 = starboard beam, 6 = astern, 9 = port beam)."),
            col("Distance", "float", "Dist", width=55,
                help="Distance from the platform to the animals, in Unit. With a reticles-… Unit: the reading (reticles below the horizon, a calibrated mark, or degrees below the horizontal, as that entry of Template → Dropdowns → Reticles says)."),
            col("DistUnit", "choice", "Unit", list="distunit", width=60,
                help="Unit of Dist: m, km, nm, mi, yd, or reticles-<name> (a reading taken the way that entry of Template → Dropdowns → Reticles says, turned into a distance with the platform altitude)."),
            col("Altitude", "float", "Alt", width=60,
                help="Observer altitude for this sighting, in the altitude unit (Settings → General → Altitude and reticles): the observers’ eye height above the water, or the aircraft’s altitude. Filled in from the default observer altitude (or the GPS altitude); used to turn reticle readings into distances. Hide it with Columns… if you don’t use it."),
            col("SigLat", "lat", "SigLat",
                help="Animal latitude, calculated from Bearing and Dist (the vessel position if those are blank). You can also type it."),
            col("SigLon", "lon", "SigLon",
                help="Animal longitude, calculated from Bearing and Dist (the vessel position if those are blank). You can also type it."),
            col("AnHead", "float", "AnHead", width=60,       # 0.78: a bearing, with its reference (was a compass-point list)
                help="Animal heading: the direction the animals were heading, 0–360° (negative counts back from 360). Its reference is in AnHRef. With AnHRef C, a clock bearing 1–12 relative to the bow."),
            col("AnHeadRef", "choice", "AnHRef", list="brgref", width=50,
                help="Animal heading reference: M = magnetic, T = true, R = relative to the bow (000 = the way the vessel is heading), C = clock relative to the bow (12 = the same way as the vessel)."),
            col("Images", "choice", "Photos", list="photos", help="Photos or video taken of this sighting. List: Template → Dropdowns → Photos."),
            col("FieldID", "text", "FieldID", width=80, skip=True,
                help="Your own ID for this sighting or animal (photo-ID, catalog number…). Added to the map label after the species code."),
            col("Notes", "text", "Notes", width=220, help="Free-text notes."),
            col("Voice", "text", "Voice", hidden=True, readonly=True, copy=False, help=VOICE_HELP),   # 0.64
            col("Map", "bool", "Map", default="1", width=40, help=MAP_HELP),
        ],
    },
    "effort": {
        "title": "Effort",
        "marker": False,
        "seq": "EffNo",                  # 0.90: a number for each Effort row (replaces the effort segment, Seg)
        "columns": COMMON_HEAD + [
            col("EffNo", "seq", "EffNo", width=55, copy=False,
                help="Effort row number, assigned automatically (1, 2, 3…). It stays with the row when rows are added or removed (# is the row's place in the table)."),
            col("DateTime", "datetime", "Time", auto=True, copy=False, help=T_HELP),
            col("PlatformLat", "lat", "PlatformLat", auto=True, copy=False, help="Platform latitude from GPS when the row was added."),
            col("PlatformLon", "lon", "PlatformLon", auto=True, copy=False, help="Platform longitude from GPS when the row was added."),
            dict(VESHDG),
            col("Effort", "choice", "Effort", list="effort", width=60,
                help="The effort status. Start = survey began (first row only) · End = survey ended (last row only; use End survey in the Survey tab) · the others, and whether each counts as on or off effort: Template → Dropdowns → Effort."),
            # 0.84: the observers' altitude on this stretch of effort (it sets how far they can see)
            col("Altitude", "float", "Alt", width=55, copy=False,
                help="Observer altitude for this stretch of effort, in the altitude unit (Settings → General → Altitude and reticles): the observers’ eye height above the water, or the aircraft’s altitude. It sets how far out the observers can search. Filled in from the default observer altitude (or the GPS altitude) for each new row."),
            col("Transect", "int", "Transect", width=65, off=True,
                help="The survey line (transect) number. Switched on in Template → Tables."),
            col("Area", "text", "Area", width=60, off=True,             # 0.78: survey design (0.81: Area, was Block)
                help="The survey area (block) the platform is in, as the survey design names it. Switched on in Template → Tables."),
            col("Stratum", "text", "Stratum", width=60, off=True,
                help="The survey design's stratum the platform is in: a part of the area surveyed with its own line spacing or effort. Switched on in Template → Tables."),
            col("Visibility", "choice", "Vis", list="visibility", help="Estimated clear visibility, averaged across both sides. List: Template → Dropdowns → Visibility (each entry's value in nm)."),
            col("SeaState", "choice", "SeaSt", list="sea_state", width=55, help="Sea state (Beaufort), 0 to 7+, halves allowed. List: Template → Dropdowns → Sea state."),
            col("Cloud", "choice", "Cloud", list="cloud", help="Cloud cover. List: Template → Dropdowns → Cloud."),
            col("Weather", "choice", "Weather", list="weather", help="Weather: precipitation, fog or haze (cloud cover is in Cloud). List: Template → Dropdowns → Weather."),
            col("Glare", "choice", "Glare", list="glare", help="Sun glare on the search area. List: Template → Dropdowns → Glare."),
            col("GlareStart", "float", "Gstart", width=55, na=True,
                help="Glare start: where the glare starts, a bearing in Gref (0–360°, or 1–12 o'clock with C), going clockwise to Gend. NA when Glare is None (filled in by Spyhop); needed for any other glare."),
            col("GlareEnd", "float", "Gend", width=55, na=True,
                help="Glare end: where the glare ends, a bearing in Gref (0–360°, or 1–12 o'clock with C), clockwise from Gstart. NA when Glare is None; needed for any other glare."),
            col("GlareRef", "choice", "Gref", list="brgref", width=50,
                help="Glare reference, for Gstart and Gend: M = magnetic, T = true, R = relative to the bow, C = clock bearing (12 = dead ahead)."),
            col("Port", "choice", "Port", list="crew", help="Observer on the port side. List: Template → Dropdowns → Crew."),
            col("Recorder", "choice", "Recorder", list="crew", help="Data recorder. List: Template → Dropdowns → Crew."),
            col("Starboard", "choice", "Stbd", list="crew", help="Observer on the starboard side. List: Template → Dropdowns → Crew."),
            col("Notes", "text", "Notes", width=240, copy=False, help="Free-text notes (not copied to the next row)."),
            col("Voice", "text", "Voice", hidden=True, readonly=True, copy=False, help=VOICE_HELP),   # 0.64
        ],
    },
    # 0.68: made from the rows of every table whose rows are events (Events, Drones, Casts…), read-only;
    # recorder.DerivedEvents builds it. Clicking a row goes to it in its own table.
    "events": {
        "title": "Log",         # 0.78: was "Events" (it's made from the event tables)
        "marker": True,
        "derived": True,
        "seq": "",
        "columns": [
            col("RowID", "hidden", "RowID", hidden=True),
            col("EventNo", "text", "No", width=50, readonly=True, help="The event's number in its own table, with the table's prefix if it has one (D3: row 3 of Drones). Click it to go to that row."),
            col("DateTime", "datetime", "Time", readonly=True, help=T_HELP),
            col("PlatformLat", "lat", "PlatformLat", readonly=True, help="Where it happened (from its row)."),
            col("PlatformLon", "lon", "PlatformLon", readonly=True, help="Where it happened (from its row)."),
            col("EventType", "choice", "Event", list="event_types", width=190, readonly=True,
                help="Type of event: the table's own type (Drones → Drone flight), or the row's Event (Events)."),
            # 0.72: not shown (the ID goes to the row); kept for the events CSV and the merged CSV's EventTable
            col("Table", "text", "Table", width=110, hidden=True, readonly=True, help="The table the event is in."),
            # 0.69.1: the row's own ID column (Events: a tag, a station…): not shown (the event's ID is its
            # number), but Rules can test it (e.g. CTD casts need an ID)
            {**col("ID", "text", "ID", hidden=True, readonly=True, help="The ID column of the event's own row, if its table has one."), "rules": True},
            col("Notes", "text", "Notes", width=280, readonly=True, help="The row's notes."),
            # 0.92: on the map or not (its row's Map; off when its table has no Map column), at the platform position
            col("Map", "bool", "Map", width=40, readonly=True, help="On the map: its row's Map tick (tick it in the event's own table). An event whose table has no Map column isn't on the map."),
            col("SrcTab", "hidden", "SrcTab", hidden=True),
            col("SrcRowID", "hidden", "SrcRowID", hidden=True),
        ],
    },
    # 0.64: one row per voice recording (Entry → Audio); its audio is in the survey's audio folder.
    # 0.72: shown as "Audio" ("Recordings" could be taken for hydrophone recordings); <survey>_audio.csv
    "recordings": {
        "title": "Audio",
        "file": "audio",
        "marker": True,
        "seq": "RecNo",
        "columns": COMMON_HEAD + [
            col("RecNo", "seq", "RecNo", width=60, help="Voice recording number."),
            col("DateTime", "datetime", "Time", auto=True, readonly=True, help="When the record key or button was pressed."),
            col("PlatformLat", "lat", "PlatformLat", readonly=True, help="Platform latitude at the press."),
            col("PlatformLon", "lon", "PlatformLon", readonly=True, help="Platform longitude at the press."),
            col("Len", "float", "Duration (s)", readonly=True, width=70, help="How long the recording is, in seconds (without the pre-roll)."),
            col("Obs", "choice", "Obs", list="crew", width=70, help="Who spoke. List: Template → Dropdowns → Crew."),
            col("For", "choice", "Table", list="rec_for", readonly=True, hidden=True, width=75, help="The table it was recorded for: a Sighting, Effort or Event row, or a Note only (no row)."),     # 0.122: not shown (Link says it)
            col("Status", "text", "Status", readonly=True, width=80, help="recording · saved (not transcribed) · waiting / transcribing · filled (values in its row to check) · checked · transcribed (a note, or no row) · no-speech · note (no row) · no-row (its row was deleted) · failed (see Notes)."),
            {**col("Row", "text", "Link", width=110, help="The row it's linked to (e.g. Sighting 12, biopsy_3): type or pick another, or clear it. Its ⓘ panel goes to the row."), "row_link": True},     # 0.122: Link, edited in the cell
            col("LinkedTab", "text", "LinkedTab", hidden=True, readonly=True),
            col("LinkedRowID", "text", "LinkedRowID", hidden=True, readonly=True),
            col("File", "text", "File", readonly=True, width=200, help="The audio file, in the survey folder's audio folder."),
            col("Transcript", "text", "Transcript", readonly=True, width=220, help="The start of what was said (speech to text: Settings → Audio)."),
            col("Engine", "text", "Engine", hidden=True, readonly=True),
            col("ContFile", "text", "ContFile", hidden=True, readonly=True),
            col("ContOffset", "float", "ContOffset", hidden=True, readonly=True),
            col("Notes", "text", "Notes", width=220, help="Free-text notes."),
            col("Map", "bool", "Map", default="1", width=40, help=MAP_HELP),
        ],
    },
    # 0.101: one row per image (a photo from a device's camera, or a file added); the files are in the survey
    # folder's images folder (images/, images/thumbs/, images/deleted/). Rows come only from uploads
    # (POST /api/images/add); its Row links it to one row of a data table.
    "images": {
        "title": "Images",
        "file": "images",
        "marker": True,
        "seq": "ImageNo",
        "prefix": "image_",
        "columns": COMMON_HEAD + [
            col("ImageNo", "seq", "No", width=50, help="Image number (image_N outside the table)."),
            col("DateTime", "datetime", "Time", auto=True, readonly=True,
                help="When the image was taken: the laptop's clock when it arrived from a camera (or when it was taken, for one sent later), or the image's own time for a file added."),
            col("File", "text", "Image", readonly=True, width=74, help="The image (select the row for a larger view). Its file is in the survey folder's images folder."),
            {**col("Row", "text", "Link", width=120, help="The row it shows (e.g. Sighting 12, biopsy_3): type or pick another, or clear it."), "row_link": True},     # 0.122: Link, edited in the cell
            col("Sighting", "text", "Sighting", readonly=True, width=80, help="The sighting its row links to, if any (through the row's own links)."),
            col("Caption", "text", "Caption", width=200, help="What the image shows."),
            col("TakenBy", "choice", "Taken by", list="crew", width=90, help="Who took it. List: Template → Dropdowns → Crew."),
            col("Device", "text", "Device", readonly=True, width=90, help="The device that sent it (the laptop, or a shared device's name)."),
            col("CaptureTime", "text", "Camera time", readonly=True, width=150, help="The time in the image itself (its EXIF), by the camera's own clock; for a photo taken in Spyhop's page that has none, the phone's or tablet's own clock when it was taken."),
            {**col("PlatformLat", "lat", "PlatformLat", readonly=True, help="Platform latitude when it was taken."), "hidden_by_default": True},
            {**col("PlatformLon", "lon", "PlatformLon", readonly=True, help="Platform longitude when it was taken."), "hidden_by_default": True},
            col("Width", "int", "Width", readonly=True, width=60, help="Width of the stored image (px)."),
            col("Height", "int", "Height", readonly=True, width=60, help="Height of the stored image (px)."),
            col("SizeKB", "int", "Size (KB)", readonly=True, width=70, help="Size of the stored image file."),
            {**col("Camera", "text", "Camera", readonly=True, width=120, help="The camera or phone (EXIF make and model)."), "hidden_by_default": True},
            col("Status", "text", "Status", readonly=True, width=110, help="ok · no row (not linked, or its row was deleted) · time from file date (the file had no capture time)."),
            col("Notes", "text", "Notes", width=200, help="Free-text notes."),
            col("Map", "bool", "Map", default="0", width=40, help=MAP_HELP + " Off to start with for images: tick it to show the image on the map (its Images layer comes on)."),
            col("LinkedTab", "text", "LinkedTab", hidden=True, readonly=True),
            col("LinkedRowID", "text", "LinkedRowID", hidden=True, readonly=True),
            col("ClientID", "text", "ClientID", hidden=True, readonly=True),
            col("OrigName", "text", "OrigName", hidden=True, readonly=True),
            col("TimeFrom", "text", "TimeFrom", hidden=True, readonly=True),
        ],
    },
    "marks": {
        "title": "Waypoints",
        "marker": True,
        "seq": None,
        "columns": COMMON_HEAD + [
            col("Name", "text", "Name", width=140, help="Name of the waypoint, shown on the map."),
            col("DateTime", "datetime", "Time", auto=True, help=T_HELP),
            col("Lat", "lat", "Lat", help="Waypoint latitude."),
            col("Lon", "lon", "Lon", help="Waypoint longitude."),
            col("Shape", "choice", "Shape", list="shapes", default="Circle", width=90,
                help="Marker shape on the map for this mark."),
            col("Color", "choice", "Color", list="colors", default="purple", width=95,
                help="Marker color for this mark: pick one, or type a #hex code such as #ff8800."),
            col("Notes", "text", "Notes", width=280, help="Free-text notes."),
            col("Map", "bool", "Map", default="1", width=40, help=MAP_HELP),
        ],
    },
}

# Columns used to place each tab's marker on the map (lat, lon), first non-empty wins.
MARKER_POS = {
    "sightings": [("SigLat", "SigLon"), ("PlatformLat", "PlatformLon")],
    "events": [("PlatformLat", "PlatformLon")],   # 0.93: always the platform position (0.92: Map from)
    "marks": [("Lat", "Lon")],
    "recordings": [("PlatformLat", "PlatformLon")],
    "images": [("PlatformLat", "PlatformLon")],
}
# 0.64: the tables a voice recording can make a row in (0.68: and every custom table; see voice_tabs())
DATA_TABS = ("sightings", "effort")


def voice_tabs() -> tuple:
    return (*DATA_TABS, *CUSTOM)


def event_tabs() -> list[str]:
    """0.68: the custom tables whose rows are events."""
    return [k for k in CUSTOM if TABS[k].get("event")]


def event_table() -> str | None:
    """0.68: where an event with no table of its own goes (Events): the first table that takes its type from a column."""
    return next((k for k in CUSTOM if TABS[k].get("event_column")), None)

# The Effort values come from the effort list (Template → Dropdowns → Effort, 0.39): each is on or off
# effort. Config sets these from the list whenever it is read (set_effort_list).
EFFORT_REQUIRED = ("Start", "End", "ERROR")      # Start/End: first/last row; ERROR: added by Error check → Fix
DEFAULT_ON_EFFORT = ("ON", "TRANSECT", "DIRECTED", "PHOTO-ID", "FOLLOW")
ON_EFFORT: tuple = DEFAULT_ON_EFFORT              # every Effort value that counts as on effort
OFF_EFFORT: tuple = ("OFF",)                      # off-effort values a user chooses (not Start/End/ERROR)
EFFORT_NAMES: tuple = ("Start", *DEFAULT_ON_EFFORT, "OFF", "End", "ERROR")


def set_effort_list(rows) -> None:
    """Take the on-effort values and all names from the effort list's rows ({name, status, …})."""
    global ON_EFFORT, OFF_EFFORT, EFFORT_NAMES
    rows = [r for r in rows or [] if r.get("name")]
    if not rows:
        ON_EFFORT, OFF_EFFORT, EFFORT_NAMES = DEFAULT_ON_EFFORT, ("OFF",), ("Start", *DEFAULT_ON_EFFORT, "OFF", "End", "ERROR")
        return
    ON_EFFORT = tuple(r["name"] for r in rows if r.get("status", "").lower() == "on" and r["name"] not in EFFORT_REQUIRED)
    OFF_EFFORT = tuple(r["name"] for r in rows if r.get("status", "").lower() != "on" and r["name"] not in EFFORT_REQUIRED)
    EFFORT_NAMES = tuple(dict.fromkeys([*(r["name"] for r in rows), *EFFORT_REQUIRED]))


def is_on(effort) -> bool:
    return effort in ON_EFFORT


def is_effort_choice(effort) -> bool:
    """An on- or off-effort value a user picks (not Start, End or ERROR)."""
    return effort in ON_EFFORT or effort in OFF_EFFORT


def default_off() -> str:
    return "OFF" if "OFF" in OFF_EFFORT else (OFF_EFFORT[0] if OFF_EFFORT else "OFF")


# 0.75: the closed coded lists that used to be fixed lists (and Cloud and Animal heading): a value must be one of
# their entries, like the fixed lists
STRICT_LISTS = ("effort", "count_precision", "id_reliability", "sea_state", "glare", "photos", "cloud")


def strict_list(name: str) -> bool:
    """Lists whose values must be in the list (refused otherwise): the fixed lists, the effort list and STRICT_LISTS."""
    return name in FIXED_LISTS or name in STRICT_LISTS


TRACK_COLUMNS = ["DateTime", "PlatformLat", "PlatformLon", "SOG", "COG", "Effort"]


def headers(tab: str) -> list[str]:
    """The CSV's columns (0.69: without the Sightings / Effort columns the template switches off)."""
    return [c["key"] for c in TABS[tab]["columns"]]


def row_keys(tab: str) -> list[str]:
    """The keys every row has in memory: the CSV's, and (0.69) the switched-off columns, always blank, so code
    that reads e.g. Calves still finds it."""
    return headers(tab) + [k for k in OFF.get(tab, ()) if k not in headers(tab)]


def positions() -> list[dict]:
    """0.69: Effort's watch positions (Port, Recorder, Starboard by default), in the template's order."""
    return [c for c in TABS["effort"]["columns"] if c.get("position")]


RETICLE_UNIT = "reticles-"          # Unit "reticles-<name>": an entry of the reticles list


def reticle_name(unit: str) -> str | None:
    """'reticles-binos' → 'binos'; None for any other unit."""
    u = str(unit or "")
    return u[len(RETICLE_UNIT):] if u.startswith(RETICLE_UNIT) and len(u) > len(RETICLE_UNIT) else None


def column(tab: str, key: str) -> dict | None:
    for c in TABS[tab]["columns"]:
        if c["key"] == key:
            return c
    return None


# -------------------------------------------------------------- 0.65: custom tables (tables.py)
CUSTOM: list[str] = []                 # the custom tables' keys, in the template's order
tables_source: dict = {}               # their definitions as given (tables.py), by key
_BASE_FIXED = dict(FIXED_LISTS)
OFF: dict[str, list[str]] = {"sightings": [], "effort": []}     # 0.69: columns the template switches off


def _mark_base():
    """0.69: the built-in columns' required flags (the Error check's old rule) and Effort's watch positions."""
    from . import tables as T
    for tab in T.DATA_EDITABLE:
        for c in TABS[tab]["columns"]:
            c["required"] = c["key"] not in T.NOT_REQUIRED[tab] and not c.get("readonly") and T.kind(tab, c["key"]) != "fixed"
            if T.kind(tab, c["key"]) == "position":
                c["position"] = True


def set_custom_tables(defs: list[dict]):
    """Swap in the custom tables (the open survey's copy, or the current template's). Their keys go in TABS
    (after Effort, before the derived Events and Recordings: 0.68), their inline options in FIXED_LISTS."""
    from . import tables as T
    for k in CUSTOM:
        TABS.pop(k, None)
        MARKER_POS.pop(k, None)
    CUSTOM.clear()
    for k in [k for k in FIXED_LISTS if k.startswith(T.OPTION_PREFIX)]:
        FIXED_LISTS.pop(k)
    # 0.69: Sightings and Effort as the template has them
    for k, item in T.builtin_items(defs).items():
        cols, off, fixed = T.builtin_schema(k, item)
        TABS[k]["columns"] = cols
        OFF[k] = off
        FIXED_LISTS.update(fixed)
    defs = [d for d in defs if not d.get("builtin")]
    items = list(TABS.items())
    TABS.clear()
    for k, v in items:
        if k == "events":
            for d in defs:
                tab, fixed = T.schema_tab(d)
                TABS[d["key"]] = tab
                FIXED_LISTS.update(fixed)
                CUSTOM.append(d["key"])
                if tab.get("map"):                  # 0.92: its events are on the map only with a Map column
                    MARKER_POS[d["key"]] = [("PlatformLat", "PlatformLon")]
        TABS[k] = v
    # 0.68: recordings can be for any custom table too (For = its label)
    for k in [k for k in REC_FOR if k not in ("sightings", "effort", "note")]:
        REC_TAB.pop(REC_FOR.pop(k), None)
    for d in defs:
        REC_FOR[d["key"]] = d["label"]
        REC_TAB[d["label"]] = d["key"]
    FIXED_LISTS["rec_for"] = ["Sighting", "Effort", *[d["label"] for d in defs], "Note"]


def is_custom(tab: str) -> bool:
    return tab in CUSTOM


def row_tabs() -> list[str]:
    """The tables rows are added to by hand: Sightings, Effort and the custom ones (0.68: Events is made from them)."""
    return ["sightings", "effort", *CUSTOM]


BASE_COLUMNS: dict | None = None      # 0.69: Sightings and Effort before any template's changes


def _finish():
    global BASE_COLUMNS
    _mark_base()
    BASE_COLUMNS = {k: __import__("copy").deepcopy(TABS[k]["columns"]) for k in ("sightings", "effort", "events", "recordings", "images")}


try:                                    # tables.py imported first (it imports this): it calls _finish() at its end
    from . import tables as _tables
    _tables.EDITABLE
    _finish()
except (ImportError, AttributeError):
    pass
