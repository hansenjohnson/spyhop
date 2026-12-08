"""The NARWC Sightings and Effort database's formats, as this export writes them.

From the NARWC User's Guide v8 (Kenney, NARWC Reference Document 2023-01, rev. October 2023). The column
order is part of the export's contract: teams' files must keep the same columns in the same order from
release to release, so change it only with a new FORMAT_VERSION and a note in the CHANGELOG.
"""
from __future__ import annotations

GUIDE = "NARWC User's Guide v8 (October 2023)"
FORMAT_VERSION = 1           # of the column orders below

FORMATS = {
    "pop": "POP (platforms of opportunity: ships, or aircraft)",
    "intermediate": "Intermediate (survey lines with break-offs, no right-angle distances)",
    "line-transect": "Line-transect (density-grade surveys with distances)",
}

BEHAV = [f"BEHAV{i}" for i in range(1, 16)]

POP_REQUIRED = ["EVENTNO", "YEAR", "MONTH", "DAY", "TIME", "LAT_DD", "LONG_DD", "HEADING", "ALT", "LEGTYPE", "LEGSTAGE",
                "BEAUFORT", "VISIBLTY", "CLOUD", "SIGHTNO", "SPECCODE", "IDREL", "NUMBER", "CONFIDNC", "PHOTOS"]
POP_OPTIONAL = ["WX", "GLAREL", "GLARER", "SURFTEMP", "NUMCALF", "ANHEAD"] + BEHAV


def _lt_required(with_angles: bool) -> list[str]:
    out = []
    for f in POP_REQUIRED:
        out.append(f)
        if f == "LEGSTAGE":
            out += ["BLOCK", "STRATUM", "LEGNO"]
        if f == "PHOTOS" and with_angles:
            out += ["ANGLEL", "ANGLER"]
    return out


COLUMNS = {
    "pop": POP_REQUIRED + POP_OPTIONAL + ["NOTES"],
    "line-transect": _lt_required(True) + POP_OPTIONAL + ["STRIP", "S_LAT", "S_LONG", "S_TIME", "NOTES"],
    "intermediate": _lt_required(False) + POP_OPTIONAL + ["ANGLEL", "ANGLER", "STRIP", "S_LAT", "S_LONG", "S_TIME", "NOTES"],
}
REQUIRED = {
    "pop": set(POP_REQUIRED),
    "line-transect": set(_lt_required(True)),
    "intermediate": set(_lt_required(False)),
}

# The fields that come from a Spyhop column (the field mapping): field → (table, default column, what it is,
# how the value is turned into the field: code (the list's code), value (the list entry's number), number,
# position, text, split (BEHAV1–15), glare (GLAREL/GLARER from the amount, bearings and heading), heading (a
# bearing with its reference, AnHead + AnHeadRef, → the 16 compass points' codes 0–15))
MAPPABLE = {
    "SIGHTNO": ("sightings", "SightNo", "Sighting number", "number"),
    "SPECCODE": ("sightings", "Species", "Species code", "code"),
    "IDREL": ("sightings", "IDrel", "ID reliability", "code"),
    "NUMBER": ("sightings", "Count", "Number of animals", "number"),
    "CONFIDNC": ("sightings", "NumConf", "Count precision", "code"),
    "PHOTOS": ("sightings", "Images", "Photos", "code"),
    "NUMCALF": ("sightings", "Calves", "Number of calves (blank for none)", "number"),
    "ANHEAD": ("sightings", "AnHead", "Animal heading (a bearing and its reference → a compass point)", "heading"),
    "BEHAV": ("sightings", "Behaviors", "Behaviors (BEHAV1–BEHAV15)", "split"),
    "S_LAT": ("sightings", "SigLat", "Sighting latitude (intermediate, line-transect)", "position"),
    "S_LONG": ("sightings", "SigLon", "Sighting longitude (intermediate, line-transect)", "position"),
    # 0.78: from a column if a team records them (blank by default: Spyhop doesn't work out declination angles)
    "ANGLEL": ("sightings", "", "Declination angle, left (degrees; line-transect, intermediate)", "number"),
    "ANGLER": ("sightings", "", "Declination angle, right (degrees; line-transect, intermediate)", "number"),
    "STRIP": ("sightings", "", "Strip (line-transect, intermediate)", "number"),
    "ALT": ("sightings", "Altitude", "Aircraft altitude (aircraft only; else the default observer altitude)", "number"),
    "BEAUFORT": ("effort", "SeaState", "Beaufort sea state", "code"),
    "VISIBLTY": ("effort", "Visibility", "Visibility (nmi)", "value"),
    "CLOUD": ("effort", "Cloud", "Cloud cover", "code"),
    "WX": ("effort", "Weather", "Weather", "code"),
    "GLARE": ("effort", "Glare", "Glare (GLAREL/GLARER per side, from Gstart, Gend, Gref and the heading)", "glare"),
    "LEGNO": ("effort", "Transect", "Leg (survey line) number (intermediate, line-transect)", "number"),
    "BLOCK": ("effort", "Area", "Survey block: the survey area (intermediate, line-transect)", "text"),          # 0.78: Effort columns
    "STRATUM": ("effort", "Stratum", "Stratum (intermediate, line-transect)", "text"),
}
MAPPABLE_FOR = {
    "pop": [k for k in MAPPABLE if k not in ("S_LAT", "S_LONG", "LEGNO", "BLOCK", "STRATUM", "ANGLEL", "ANGLER", "STRIP")],
    "intermediate": list(MAPPABLE),
    "line-transect": list(MAPPABLE),
}

# The fields Spyhop works out (shown in the mapping as "worked out")
DERIVED = {
    "EVENTNO": "In time order; sightings in the same second share one",
    "YEAR": "From the record's time (UTC)", "MONTH": "From the record's time (UTC)", "DAY": "From the record's time (UTC)",
    "TIME": "hhmmss, UTC",
    "LAT_DD": "The platform's position (5 decimals, west negative)", "LONG_DD": "The platform's position (5 decimals, west negative)",
    "HEADING": "Degrees true: the vessel heading of a sighting, else the GPS course (360 written as 0)",
    "LEGTYPE": "From the platform type (POP) or the Effort entry's code",
    "LEGSTAGE": "From the Effort entries' codes: begin, continue, end (and break off / resume on survey lines)",
    "S_TIME": "The sighting's time (hhmmss, UTC)",
    # 0.79: only a record's own reading (never carried forward: the guide wants SST measured where the record is)
    "SURFTEMP": "°C, from the record's own water-temperature reading: an instrument column (water temperature) on Effort or Sightings",
    "NOTES": "The row's own Notes (a sighting combined from resights also lists theirs)",
}
CONSTANT: dict[str, str] = {}      # 0.78: BLOCK and STRATUM are Effort columns now
BLANK: dict[str, str] = {}         # 0.78: ANGLEL, ANGLER and STRIP can be mapped (blank by default)

LEGS = ("off watch", "transit", "survey line", "cross-leg", "circling")
LEGTYPE_OF_LEG = {"off watch": "0", "transit": "1", "survey line": "2", "cross-leg": "3", "circling": "4"}
LEG_OF_CODE = {v: k for k, v in LEGTYPE_OF_LEG.items()}     # 0.78: the effort list's Code (0–4) → its leg

DEFAULTS = {
    "format": "auto",            # 0.88: auto: the format suggested by the survey's data (convert.suggest_format)
    "fix_interval": 30,          # seconds: one track fix per block of the clock
    "offwatch": "0",             # POP LEGSTAGE off watch: "0" or "" (blank)
    "mapping": {},               # field → "<table>.<column key>" or "" (blank); missing: the default column
}


def format_name(fmt: str) -> str:
    """0.88: a format's short name (auto: Suggested by the data)."""
    return "Suggested by the data" if fmt == "auto" else FORMATS[fmt].split(" (")[0]


def clean_settings(d) -> dict:
    """The NARWC export settings of a template, checked (ValueError for a bad value)."""
    if not isinstance(d, dict):
        raise ValueError("The NARWC export settings should be an object.")
    out = dict(DEFAULTS)
    fmt = str(d.get("format") or "auto")
    if fmt not in FORMATS and fmt != "auto":
        raise ValueError(f"The NARWC format is auto or one of {', '.join(FORMATS)}.")
    out["format"] = fmt
    try:
        n = int(float(d.get("fix_interval", 30)))
    except (TypeError, ValueError):
        raise ValueError("The fix interval is a number of seconds.") from None
    if not 1 <= n <= 3600:
        raise ValueError("The fix interval is 1–3600 s.")
    out["fix_interval"] = n
    out["offwatch"] = "" if str(d.get("offwatch", "0")) == "" else "0"
    m = d.get("mapping") or {}
    if not isinstance(m, dict):
        raise ValueError("The field mapping should be an object.")
    mapping = {}
    for f, src in m.items():
        if f not in MAPPABLE:
            continue
        src = str(src or "").strip()
        if src and not (src.count(".") == 1 and src.split(".")[0] in ("sightings", "effort") and src.split(".")[1]):
            raise ValueError(f"{f}: map it to a column as table.column (e.g. sightings.Species), or leave it blank.")
        if src and src.split(".")[0] != MAPPABLE[f][0]:
            raise ValueError(f"{f} comes from a {MAPPABLE[f][0].capitalize()} column.")
        if src != _default_src(f):
            mapping[f] = src
    out["mapping"] = mapping
    return out


def _default_src(field: str) -> str:
    tab, key = MAPPABLE[field][0], MAPPABLE[field][1]
    return f"{tab}.{key}" if key else ""


def source(settings: dict, field: str) -> tuple[str, str] | None:
    """(table, column key) a mappable field comes from, or None (blank)."""
    src = (settings.get("mapping") or {}).get(field, _default_src(field))
    if not src:
        return None
    tab, _, key = src.partition(".")
    return tab, key
