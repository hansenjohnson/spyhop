"""Speech into rows (0.66): read a transcript into the cells of a Sightings, Effort or Events row, and the
Voice column's flags. Pure functions: no files, no settings; voice_service builds the context.

parse(text, table, ctx) → {"values": {column: {"value", "sure", "heard"}}, "leftover": "words not used"}

How it reads:
- the transcript becomes tokens (words, numbers; commas and full stops are breaks), spoken numbers are
  read ("two seventy" → 270, "zero two zero" → 020, "two and a half" → 2.5, "about forty" → 40 unsure);
- list values (species, behaviors, cues, observers, event types, effort, weather, glare…) are found by their
  name, code or short name, exactly or nearly (difflib; a near match is unsure); a strict list is never
  given a value outside it;
- keywords ("bearing", "Beaufort", "glare", "port"…) take the number or value after them; some come after
  ("three animals", "one calf", "two reticles", "two o'clock");
- numbers left over go to the numeric columns of the table's script, in its order (the first is sure, any
  others unsure);
- words not used are returned as leftover (offered for Notes, never written by themselves).

Voice column (spec §7): "rec=15; u=Species,Count; q=Calves; m=Observer": u = filled from voice, not checked
yet; q = a guess (unsure); m = needed but not heard (left empty).
"""

from __future__ import annotations

import difflib
import re

# ------------------------------------------------------------------ the Voice column
FLAG_KEYS = ("u", "q", "m")
# 0.79: the same text marks cells filled from an instrument (i) and instrument cells with no recent reading (n);
# they're not voice flags (nothing to check), but an edit of the cell clears them too
INST_KEYS = ("i", "n")
ALL_KEYS = FLAG_KEYS + INST_KEYS


def flags(v: str | None) -> dict:
    """'rec=15; u=Species,Count; q=Calves' → {'rec': '15', 'u': ['Species', 'Count'], 'q': ['Calves'], 'm': []}"""
    out = {"rec": "", "u": [], "q": [], "m": [], "i": [], "n": []}
    for part in str(v or "").split(";"):
        k, _, val = part.strip().partition("=")
        k = k.strip()
        if k == "rec":
            out["rec"] = val.strip()
        elif k in ALL_KEYS:
            out[k] = [c.strip() for c in val.split(",") if c.strip()]
    return out


def flags_text(f: dict) -> str:
    parts = [f"rec={f['rec']}"] if f.get("rec") else []
    for k in ALL_KEYS:
        cols = list(dict.fromkeys(f.get(k) or []))
        if cols:
            parts.append(f"{k}={','.join(cols)}")
    return "; ".join(parts)


def clear_flags(v: str | None, columns=None, keys=FLAG_KEYS) -> str:
    """The Voice text with these columns' flags cleared (all of them when columns is None); keys: which kinds
    (the voice flags; ALL_KEYS for the instrument marks too, 0.79)."""
    f = flags(v)
    for k in keys:
        f[k] = [] if columns is None else [c for c in f[k] if c not in columns]
    return flags_text(f)


def flagged(v: str | None, keys=FLAG_KEYS) -> set:
    f = flags(v)
    return {c for k in keys for c in f[k]}


# ------------------------------------------------------------------ words and numbers
ONES = {"zero": 0, "oh": 0, "o": 0, "nought": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
        "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fourty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
APPROX = {"about", "around", "approximately", "approx", "roughly", "maybe", "perhaps", "like", "circa", "ish", "estimated"}
COUNT_WORDS = {"single": 1, "lone": 1, "solo": 1, "pair": 2, "couple": 2, "both": 2, "trio": 3}
BREAK = ","
HESITATIONS = {"uh", "um", "er", "erm", "ah", "hmm", "mm"}
FILLER = {"uh", "um", "er", "erm", "ah", "okay", "ok", "so", "and", "the", "a", "an", "is", "are", "at", "of", "with",
          "there", "theres", "it", "its", "i", "we", "have", "got", "see", "seen", "saw", "um,", "then", "that", "this", "on", "in"}


def tokens(text: str) -> list[str]:
    t = str(text or "").lower().replace("’", "'")
    t = re.sub(r"o'\s*clock|o clock|oclock", " oclock ", t)
    t = re.sub(r"\bi\.\s?d\b\.?|\beye dee\b", " id ", t)          # 0.67.1: "I.D." → id
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t)                      # 1,200 → 1200
    t = re.sub(r"(\d)\s*°", r"\1 degrees ", t)
    t = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", t)
    t = re.sub(r"(\d)\s*-\s*(\d)", r"\1 to \2", t)               # 1-2 → 1 to 2
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)                       # 300m → 300 m
    t = re.sub(r"[;:.!?]+(\s|$)", " , ", t)
    t = t.replace(",", " , ").replace("-", " ").replace("/", " / ")
    t = re.sub(r"[^a-z0-9.,'/ ]", " ", t).replace("'", "")
    out = []
    for w in t.split():
        if w == "," and (not out or out[-1] == ","):
            continue
        out.append(SPELLINGS.get(w, w))
    return out


SPELLINGS = {"unidentified": "unid", "unknown": "unid", "behaviour": "behavior", "behaviours": "behaviors", "grey": "gray",
             "harbour": "harbor", "colour": "color", "metres": "meters", "metre": "meter", "kilometres": "kilometers",
             "kilometre": "kilometer"}


def stem(w: str) -> str:
    """travelling → travel, feeding → feed, breaches → breach, logged → log (for matching list names)."""
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            b = w[: -len(suf)]
            if suf in ("ing", "ed") and len(b) > 2 and b[-1] == b[-2] and b[-1] not in "ls":
                b = b[:-1]
            elif suf in ("ing", "ed") and len(b) > 3 and b[-1] == b[-2] == "l":
                b = b[:-1]
            return b
    return w


def _small(ws, i):
    """A number below 100 at i: (value, n) or None. "twenty five" → 25, "seven" → 7."""
    if i >= len(ws):
        return None
    w = ws[i]
    if w in TENS:
        if i + 1 < len(ws) and ws[i + 1] in ONES and 0 < ONES[ws[i + 1]] < 10:
            return TENS[w] + ONES[ws[i + 1]], 2
        return TENS[w], 1
    if w in ONES and w != "o":
        return ONES[w], 1
    if re.fullmatch(r"\d+", w) and len(w) <= 2:
        return int(w), 1
    return None


_POINTS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
_CW = {"north": "N", "east": "E", "south": "S", "west": "W", "northeast": "NE", "northwest": "NW", "southeast": "SE",
       "southwest": "SW", "northnortheast": "NNE", "eastnortheast": "ENE", "eastsoutheast": "ESE", "southsoutheast": "SSE",
       "southsouthwest": "SSW", "westsouthwest": "WSW", "westnorthwest": "WNW", "northnorthwest": "NNW"}


def compass_at(ws: list[str], i: int) -> tuple[float, int] | None:
    """0.78: a compass point spoken at ws[i] ("north", "north east", "north north east") → (degrees, words used)."""
    best = None
    for n in (1, 2, 3):
        w = "".join(ws[i:i + n])
        if i + n <= len(ws) and w in _CW:
            best = (_POINTS.index(_CW[w]) * 22.5, n)
    return best


def number_at(ws: list[str], i: int):
    """A spoken or written number starting at ws[i]: (value, n_tokens, digits) or None.
    digits keeps leading zeros of digit-by-digit numbers ("zero two zero" → "020")."""
    if i >= len(ws):
        return None
    w = ws[i]
    # written: 270, 2.5, 0.5, 1/2
    if re.fullmatch(r"\d+(\.\d+)?", w):
        v, n = float(w), 1
        if i + 2 < len(ws) and ws[i + 1] == "/" and re.fullmatch(r"\d+", ws[i + 2]) and float(ws[i + 2]):
            v, n = v / float(ws[i + 2]), 3
        v, n = _fraction_tail(ws, i + n, v, n)
        return v, n, w if "." not in w else ""
    if w in ("half",):
        return 0.5, 1, ""
    if w == "a" and i + 1 < len(ws) and ws[i + 1] in ("half", "quarter"):
        return (0.5 if ws[i + 1] == "half" else 0.25), 2, ""
    if w == "point" and i + 1 < len(ws) and ws[i + 1] in ONES:
        d = ""
        j = i + 1
        while j < len(ws) and ws[j] in ONES and ONES[ws[j]] < 10:
            d += str(ONES[ws[j]])
            j += 1
        return float("0." + d), j - i, ""
    if w not in ONES and w not in TENS:
        return None
    # digit by digit: "zero two zero", "two seven zero", "one oh five" (3+ single digits, or a leading zero)
    j, digs = i, ""
    while j < len(ws) and ws[j] in ONES and ONES[ws[j]] < 10 and (ws[j] != "o" or j > i):
        digs += str(ONES[ws[j]])
        j += 1
    if len(digs) >= 3 or (len(digs) == 2 and digs[0] == "0"):
        v, n = _fraction_tail(ws, j, float(digs), j - i)
        return v, n, digs
    # "two seventy", "one fifty five", "one oh five", "two hundred and seventy", "twelve hundred"
    first = _small(ws, i)
    if first is None:
        return None
    v, n = first
    j = i + n
    if 0 < v < 10 and n == 1 and j < len(ws):
        nxt = ws[j]
        if nxt in TENS or (nxt in ONES and 10 <= ONES[nxt] <= 19):
            s = _small(ws, j)
            v, n = v * 100 + s[0], 1 + s[1]
            j = i + n
        elif nxt in ("oh", "o", "zero") and j + 1 < len(ws) and ws[j + 1] in ONES and 0 < ONES[ws[j + 1]] < 10:
            v, n = v * 100 + ONES[ws[j + 1]], 3
            j = i + n
    if j < len(ws) and ws[j] in ("hundred", "thousand"):
        v *= 100 if ws[j] == "hundred" else 1000
        n += 1
        j += 1
        if j < len(ws) and ws[j] == "and":
            k = _small(ws, j + 1)
            if k:
                v += k[0]
                n += 1 + k[1]
                j = i + n
        else:
            k = _small(ws, j)
            if k:
                v += k[0]
                n += k[1]
                j = i + n
    # "one point five"
    if j + 1 < len(ws) and ws[j] == "point" and ws[j + 1] in ONES:
        d, k = "", j + 1
        while k < len(ws) and ws[k] in ONES and ONES[ws[k]] < 10:
            d += str(ONES[ws[k]])
            k += 1
        v += float("0." + d)
        n = k - i
        j = k
    v, n = _fraction_tail(ws, j, float(v), n)
    return v, n, ""


def _fraction_tail(ws, j, v, n):
    """"… and a half", "… and a quarter", "… point five" (written)."""
    if j + 2 < len(ws) and ws[j] == "and" and ws[j + 1] == "a" and ws[j + 2] in ("half", "quarter"):
        return v + (0.5 if ws[j + 2] == "half" else 0.25), n + 3
    if j + 1 < len(ws) and ws[j] == "and" and ws[j + 1] in ("half",):
        return v + 0.5, n + 2
    return v, n


def fmt_num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


# ------------------------------------------------------------------ list matching
GENERIC = {"whale", "whales", "dolphin", "dolphins", "porpoise", "porpoises", "seal", "seals", "shark", "sharks",
           "turtle", "turtles", "sea", "unid", "unidentified", "the"}
COMMON = {"right", "fin", "blue", "gray", "grey", "common", "killer", "pilot", "white", "harbor", "harbour", "dead",
          "other", "on", "off", "none", "clear", "rain", "follow", "rest", "mill", "feed", "travel", "breach", "blow",
          "fog", "mist", "haze", "snow"}


def _aliases(entry: dict, kind: str) -> list[tuple[str, bool]]:
    """(spoken form, sure) for a list entry. Short forms that are common words need their context."""
    name = str(entry.get("name", ""))
    out = []
    def add(s, sure=True):
        s = " ".join(tokens(s)).replace(" , ", " ").strip(" ,")
        if s and s not in [a for a, _ in out]:
            out.append((s, sure))
    add(name)
    for k in ("full_name", "code", "aliases"):
        for a in str(entry.get(k) or "").split(";"):
            if a.strip() and (k != "code" or re.search(r"[A-Za-z]", a)):     # 0.75: not numeric codes (BEHAV 54, IDREL 3)
                add(a, sure=k != "code" or kind != "behaviors")
    if kind == "species":
        tk = [w for w in tokens(name) if w != ","]
        short = [w for w in tk if w not in GENERIC]
        if short and short != tk and not (len(short) == 1 and short[0] in COMMON):
            add(" ".join(short))
        if len(tk) > 2 and tk[-1] in GENERIC:
            add(" ".join(tk[-2:]))                 # "North Atlantic right whale" → "right whale"
            if tk[-2] not in COMMON:
                add(tk[-2])
    if kind == "observers" and re.fullmatch(r"[A-Za-z]{2,4}", name):
        add(" ".join(name.lower()))           # "J S" spoken as letters
    if kind == "behaviors":
        for part in re.split(r"\s*/\s*", name):
            add(part)
    if kind == "id_reliability":                        # 0.67.1: "definitely", "probably", "possibly"
        for a in {"definite": ["definitely", "for sure", "certain", "sure"], "probable": ["probably", "likely"],
                  "possible": ["possibly"]}.get(name.lower(), []):
            add(a)
    if kind == "count_precision":                       # 0.75: "exactly", "plus or minus five"
        m = re.fullmatch(r"±(\d+)", name)
        if m:
            add(f"plus or minus {m.group(1)}")
            w = {"1": "one", "2": "two", "5": "five", "10": "ten", "25": "twenty five", "50": "fifty", "100": "a hundred",
                 "1000": "a thousand"}.get(m.group(1))
            if w:
                add(f"plus or minus {w}")
        elif name.lower() == "exact":
            add("exactly")
    if kind == "effort":
        up = name.upper()
        if up in ("ON", "OFF"):
            add(f"{name} effort")
            add(f"{name} watch")
            out[:] = [(a, s) for a, s in out if a not in ("on", "off")]
        add(name.replace("-", " "))
    return out


class Lists:
    """The lists a column can take, with their spoken forms."""

    def __init__(self, lists: dict):
        self.raw = lists
        self.forms: dict[str, list] = {}

    def forms_of(self, kind: str) -> list[tuple[list[str], str, bool]]:
        if kind not in self.forms:
            out = []
            for e in self.raw.get(kind) or []:
                if not isinstance(e, dict):
                    e = {"name": str(e)}
                if not e.get("name"):
                    continue
                for a, sure in _aliases(e, kind):
                    out.append((a.split(), e["name"], sure))
            out.sort(key=lambda x: -len(x[0]))
            self.forms[kind] = out
        return self.forms[kind]

    def by_value(self, kind: str, v: float) -> str | None:
        """0.75: the entry whose value is v (sea state 7 → "7+"), else whose name is v."""
        for e in self.raw.get(kind) or []:
            if isinstance(e, dict) and e.get("value") not in (None, ""):
                try:
                    if float(e["value"]) == v:
                        return e["name"]
                except ValueError:
                    pass
        return None

    def find(self, ws, kind, start=0, end=None, used=None, near=True, first=True):
        """Best match of a list value in ws[start:end] → (value, i, n, sure) or None."""
        end = len(ws) if end is None else end
        best = None
        for i in range(start, end):
            if used and i in used:
                continue
            for form, val, sure in self.forms_of(kind):
                n = len(form)
                if i + n > end or (used and any(k in used for k in range(i, i + n))):
                    continue
                seg = ws[i:i + n]
                if BREAK in seg:
                    continue
                if seg == form:
                    score = 1.0
                elif [stem(x) for x in seg] == [stem(x) for x in form]:
                    score = 0.97
                elif near and n and sum(len(x) for x in form) >= 5:
                    score = difflib.SequenceMatcher(None, " ".join(seg), " ".join(form)).ratio()
                    if score < 0.78:
                        continue
                else:
                    continue
                cand = (score * (1 + 0.15 * n), val, i, n, sure and score >= 0.9)
                if best is None or cand[0] > best[0] or (cand[0] == best[0] and i < best[2]):
                    best = cand
        if not best:
            return None
        return best[1], best[2], best[3], best[4]

    def prefix(self, ws, kind, j, used=None):
        """A word that starts a list entry ("body" → Body at surface): (value, j, 1) of the first such entry, or None."""
        if j >= len(ws) or (used and j in used) or ws[j] == BREAK or len(ws[j]) < 3:
            return None
        for form, val, _sure in self.forms_of(kind):
            if len(form) > 1 and stem(form[0]) == stem(ws[j]):
                return val, j, 1
        return None

    def find_all(self, ws, kind, start=0, end=None, used=None):
        found, used = [], set(used or ())
        while True:
            m = self.find(ws, kind, start, end, used)
            if not m:
                return found
            found.append(m)
            used.update(range(m[1], m[1] + m[2]))


# ------------------------------------------------------------------ the tables
# keywords before a value ("bearing 270") and after a number ("three animals")
KEYWORDS = {
    "sightings": {
        "Bearing": (["bearing", "bearings", "brg"], []),
        "Distance": (["distance", "range", "dist"], []),
        "Count": (["number", "count", "num", "total"], ["animals", "animal", "individuals", "individual", "whales",
                                                         "dolphins", "porpoises", "seals", "of them", "adults", "adult", "head"]),
        "Calves": (["calves", "calf"], ["calves", "calf", "juveniles", "juvenile"]),
        "Observer": (["observer", "obs", "observed by", "seen by"], []),
        "Cue": (["cue", "cued by", "cue was", "q", "queue"], []),
        "Behaviors": (["behavior", "behaviour", "behaviors", "behaviours", "doing", "activity"], []),
        # 0.67.1: IDrel before NumConf and FieldID (FieldID only with "field"); Whisper writes "ID rail" for IDrel
        "IDrel": (["idrel", "id rel", "id rail", "id rails", "id real", "id reel", "id reliability", "id reliable",
                   "id confidence", "id certainty", "identification", "id is", "id"], []),
        "NumConf": (["numconf", "num conf", "number confidence", "num confidence", "count confidence", "confidence",
                     "number conf", "numb conf", "precision", "count precision"], []),
        "AnHead": (["animal heading", "heading", "headed", "heading towards", "heading toward"], []),     # 0.75
        "FieldID": (["field id", "fieldid", "field i d"], []),
        "Altitude": (["altitude"], ["feet", "ft", "meters", "metres"]),
        "Images": (["images", "image", "photos", "photo", "pictures"], []),
    },
    "effort": {
        "SeaState": (["beaufort", "sea state", "seastate", "seas", "sea"], []),
        "Visibility": (["visibility", "vis", "viz"], []),
        "Weather": (["weather"], []),
        "Cloud": (["cloud", "clouds", "cloud cover", "sky"], []),                     # 0.75
        "Transect": (["transect", "line", "track line"], []),
        "Glare": (["glare"], []),
        "Port": (["port"], []),
        "Recorder": (["recorder", "data", "center", "centre"], []),
        "Starboard": (["starboard", "stbd"], []),
        "Segment": (["segment"], []),
    },
    "events": {
        "ID": (["id", "number", "serial", "station"], []),
    },
}
UNITS = [  # (spoken, unit, sure)
    (["nautical", "miles"], "nm", True), (["nautical", "mile"], "nm", True), (["nm"], "nm", True),
    (["statute", "miles"], "mi", True), (["statute", "mile"], "mi", True),
    (["miles"], "nm", True), (["mile"], "nm", True),
    (["kilometers"], "km", True), (["kilometres"], "km", True), (["kilometer"], "km", True), (["kilometre"], "km", True), (["km"], "km", True), (["k"], "km", False), (["clicks"], "km", False),
    (["meters"], "m", True), (["metres"], "m", True), (["meter"], "m", True), (["metre"], "m", True), (["m"], "m", True),
    (["yards"], "yd", True), (["yard"], "yd", True), (["yd"], "yd", True),
]
RETICLE_WORDS = {"reticles": True, "reticle": True, "ticks": True, "tics": True, "tick": True, "marks": True,
                 "radicals": False, "radical": False, "particles": False, "articles": False, "vertical": False,
                 "verticals": False, "rhetoricals": False}
REFS = {"relative": "R", "rel": "R", "true": "T", "magnetic": "M", "mag": "M"}


class Ctx:
    """What the parser needs to know for one table.

    columns: [{key, type, list}] of the table; lists: {list name: [entries]} (fixed lists as plain names);
    script: [{label, columns}] in order; reticles: names of the reticles list; default_reticle: e.g. "binos";
    strict: set of list names whose values must come from the list."""

    def __init__(self, columns, lists, script=None, reticles=None, default_reticle="", strict=()):
        self.columns = {c["key"]: c for c in columns}
        self.lists = Lists(lists)
        self.script = script or []
        self.reticles = [r for r in (reticles or []) if r and r != "Other"]
        self.default_reticle = default_reticle or (self.reticles[0] if self.reticles else "")
        self.strict = set(strict)

    def has(self, k):
        return k in self.columns

    def list_of(self, k):
        return (self.columns.get(k) or {}).get("list")


def parse(text: str, table: str, ctx: Ctx) -> dict:
    ws = tokens(text)
    P = _Parser(ws, table, ctx)
    P.run()
    return {"values": P.values, "leftover": P.leftover(), "tokens": ws}


SKIP_KEYWORD_COLS = {"RowID", "DateTime", "Lat", "Lon", "VesHdg", "Voice", "Map", "SigLat", "SigLon", "Details", "Owner", "ResightOf"}


def column_keywords(table: str, columns: dict) -> dict:
    """The table's keywords: the built-in ones, then each column's key and label as said ("NumConf" → "numconf",
    "num conf"; "Alt (ft)" → "alt"), so a relabelled or new column can be spoken to by its name (0.67.1)."""
    base = KEYWORDS.get(table) or (KEYWORDS["events"] if "ID" in columns or "EventType" in columns else {})
    kw = {k: (list(b), list(a)) for k, (b, a) in base.items() if k in columns or table in KEYWORDS}
    taken = {w for b, _a in kw.values() for w in b}
    for k, c in columns.items():
        if k in SKIP_KEYWORD_COLS or c.get("type") in ("seq", "id", "datetime", "bool") or c.get("hidden") or c.get("readonly"):
            continue
        words = []
        for name in (k, str(c.get("label") or "")):
            name = re.sub(r"\(.*?\)", "", name).strip()
            split = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
            for form in (name.lower(), split.lower()):
                form = " ".join(w for w in tokens(form) if w != ",")
                if form and len(form) >= 3 and form not in taken and form not in words:
                    words.append(form)
        if words:
            b, a = kw.setdefault(k, ([], []))
            b.extend(words)
            taken.update(words)
    return kw


class _Parser:
    def __init__(self, ws, table, ctx):
        self.ws, self.table, self.ctx = ws, table, ctx
        self.used: set[int] = set()
        self.values: dict[str, dict] = {}
        self.kw = column_keywords(table, ctx.columns)

    # -- helpers
    def put(self, col, value, i, n, sure=True, force=False):
        if not self.ctx.has(col) or (col in self.values and not force):
            return False
        self.values[col] = {"value": value, "sure": bool(sure), "heard": " ".join(w for w in self.ws[i:i + n] if w != BREAK)}
        self.used.update(range(i, i + n))
        return True

    def free(self, i):
        return 0 <= i < len(self.ws) and i not in self.used and self.ws[i] != BREAK

    def approx_before(self, i):
        j = i - 1
        while j >= 0 and self.ws[j] in ("like",) and j not in self.used:
            j -= 1
        return j >= 0 and self.ws[j] in APPROX, j

    def num(self, i):
        """A number at i that isn't used: (value, n, digits, sure, start) — "about forty" is unsure."""
        if not self.free(i):
            return None
        r = number_at(self.ws, i)
        if not r:
            return None
        if any(k in self.used for k in range(i, i + r[1])):
            return None
        ap, j = self.approx_before(i)
        return r[0], r[1], r[2], not ap, (j if ap else i)

    def num_after(self, j):
        """A number at j, or after an approximate word at j: (value, start, end, digits, sure) or None."""
        r = self.num(j)
        if r:
            return r[0], r[4], j + r[1], r[2], r[3]
        if j < len(self.ws) and self.ws[j] in APPROX:
            r = self.num(j + 1)
            if r:
                return r[0], j, j + 1 + r[1], r[2], False
        return None

    def keyword_at(self, i, words):
        for kw in sorted(words, key=lambda w: -len(w.split())):
            parts = kw.split()
            if self.ws[i:i + len(parts)] == parts and all(self.free(k) for k in range(i, i + len(parts))):
                return len(parts)
        return 0

    def leftover(self):
        """Unused words as phrases (split where words were used or at commas), without hesitations and without
        connecting words at their ends: "and near the buoy" → "near the buoy"."""
        runs, cur = [], []
        for i, w in enumerate(self.ws):
            if i in self.used or w == BREAK:
                if cur:
                    runs.append(cur)
                cur = []
            elif w not in HESITATIONS:
                cur.append(w)
        if cur:
            runs.append(cur)
        out = []
        for r in runs:
            while r and r[0] in FILLER:
                r = r[1:]
            while r and r[-1] in FILLER:
                r = r[:-1]
            if r:
                out.append(" ".join(r))
        return ", ".join(out)

    # -- the passes
    def run(self):
        t = self.table
        if t == "sightings":
            self.sightings()
        elif t == "effort":
            self.effort()
        else:
            self.generic()                  # 0.68: Other events and the template's own tables
        self.order_fallback()
        # the column names said on their own ("species, …", "cue") aren't left over for Notes
        for i in range(len(self.ws)):
            for before, _after in self.kw.values():
                n = self.keyword_at(i, before)
                if n:
                    self.used.update(range(i, i + n))
                    j = i + n + (1 if i + n < len(self.ws) and self.ws[i + n] == BREAK else 0)
                    r = number_at(self.ws, j) if self.free(j) else None
                    col = next((k for k, (b, _a) in self.kw.items() if b is before), None)
                    if r and col in self.values and fmt_num(r[0]) == str(self.values[col]["value"]):
                        self.used.update(range(j, j + r[1]))     # "number 1" again after "1 harbor seal"
                    break
        self.values = {k: v for k, v in self.values.items() if not v.get("empty")}

    def _confidence(self, after_species=False):
        """0.67.1: "definite / probable / possible" said without a keyword: next to the number → NumConf ("three,
        probable", "probably three"), next to the species → IDrel ("probably a humpback", "humpback, definite"),
        otherwise the first one NumConf and the next IDrel."""
        cols = [c for c in ("NumConf", "IDrel") if self.ctx.has(c)]
        if not cols:
            return
        kind = {c: self.ctx.list_of(c) for c in cols}
        ws = self.ws
        for _ in range(4):
            # 0.75: the word may be in either list (NumConf is a count precision now: "definite" is an IDrel)
            found = [m for m in (self.ctx.lists.find(ws, kind[c], used=self.used, near=False) for c in cols) if m]
            m = min(found, key=lambda x: x[1]) if found else None
            if not m or all(c in self.values for c in cols):
                return
            fits = [c for c in cols if m[0] in [str(e.get("name") if isinstance(e, dict) else e) for e in self.ctx.lists.raw.get(kind[c]) or []]]
            if len(fits) == 1:
                if fits[0] in self.values:
                    self.used.update(range(m[1], m[1] + m[2]))
                    continue
                self.put(fits[0], m[0], m[1], m[2], m[3])
                continue
            k0 = kind[cols[0]]
            i, n = m[1], m[2]
            def near(j):
                return 0 <= j < len(ws) and ws[j] != BREAK and j not in self.used
            def num_at(j):
                return 0 <= j < len(ws) and ws[j] != BREAK and number_at(ws, j) is not None
            sp = self.values.get("Species")
            species_next = False
            if after_species and sp:
                heard = sp["heard"].split()
                for j in (i - len(heard), i + n, i + n + 1):
                    if j >= 0 and ws[j:j + len(heard)] == heard and not any(ws[x] == BREAK for x in range(min(i, j), max(i, j))):
                        species_next = True
                    if j >= 0 and j + 1 < len(ws) and ws[j] in ("a", "an") and ws[j + 1:j + 1 + len(heard)] == heard:
                        species_next = True
            number_next = num_at(i - 1) or num_at(i + n) or (near(i - 1) and ws[i - 1] in ("animals", "whales", "individuals"))
            if species_next and "IDrel" in cols and "IDrel" not in self.values:
                col = "IDrel"
            elif number_next and "NumConf" not in self.values:
                col = "NumConf"
            elif not after_species:
                return                                  # wait until the species is known
            else:
                col = next((c for c in cols if c not in self.values), None)
            if col is None:
                return
            val = m[0]
            if kind[col] != k0:
                names = [str(e.get("name") if isinstance(e, dict) else e) for e in self.ctx.lists.raw.get(kind[col]) or []]
                if val not in names:
                    self.used.update(range(i, i + n))
                    continue
            self.put(col, val, i, n, m[3])

    def lists_for(self, cols):
        """Values from lists anywhere, for these choice columns (no keyword needed)."""
        for col in cols:
            if not self.ctx.has(col) or col in self.values:
                continue
            kind = self.ctx.list_of(col)
            c = self.ctx.columns[col]
            if c.get("type") == "multi":
                found = sorted(self.ctx.lists.find_all(self.ws, kind, used=self.used), key=lambda m: m[1])
                if found:
                    vals = list(dict.fromkeys(m[0] for m in found))
                    self.values[col] = {"value": "; ".join(vals), "sure": all(m[3] for m in found),
                                        "heard": ", ".join(" ".join(self.ws[m[1]:m[1] + m[2]]) for m in found)}
                    for m in found:
                        self.used.update(range(m[1], m[1] + m[2]))
                continue
            m = self.ctx.lists.find(self.ws, kind, used=self.used)
            if m:
                self.put(col, m[0], m[1], m[2], m[3])

    def keyword_values(self, kw_table):
        """keyword + number / list value, and number + after-word. 0.67.1: a comma may come between
        ("calves, zero"); "none" after a list keyword is None if the list has it, else nothing."""
        ws = self.ws
        for col, (before, after) in kw_table.items():
            if not self.ctx.has(col) or col in self.values:
                continue
            c = self.ctx.columns[col]
            kind = c.get("list")
            for i in range(len(ws)):
                n = self.keyword_at(i, before)
                if n:
                    j = i + n
                    while j < len(ws) and (ws[j] in ("is", "of", "was", ":", "the", "was") or ws[j] == BREAK):
                        j += 1
                    if kind:
                        m = self.ctx.lists.find(ws, kind, j, min(len(ws), j + 5), self.used)
                        if m and m[1] <= j + 1:
                            self.used.update(range(i, i + n))
                            self.put(col, m[0], m[1], m[2], m[3])
                            break
                        if j < len(ws) and ws[j] in ("none", "nothing", "no", "nil") and self.free(j):
                            self.used.update(range(i, j + 1))
                            names = [str(e.get("name") if isinstance(e, dict) else e) for e in (self.ctx.lists.raw.get(kind) or [])]
                            if "None" in names:
                                self.put(col, "None", j, 1, True)
                            else:
                                self.values.setdefault(col, {"value": "", "sure": True, "heard": ws[j], "empty": True})
                            break
                        m = self.ctx.lists.prefix(ws, kind, j, self.used)
                        if m:                                    # "cue, body" → Body at surface (unsure)
                            self.used.update(range(i, i + n))
                            self.put(col, m[0], m[1], m[2], False)
                            break
                        r = self.num_after(j)
                        if r and kind in ("sea_state",) and 0 <= r[0] <= 12:
                            self.used.update(range(i, i + n))
                            self.put(col, self.ctx.lists.by_value(kind, r[0]) or fmt_num(r[0]), r[1], r[2] - r[1], r[4])
                            break
                        continue
                    if col == "AnHead" and self.free(j):            # 0.78: "heading north east" → 45, true
                        cp = compass_at(ws, j)
                        if cp:
                            self.used.update(range(i, i + n))
                            self.put(col, fmt_num(cp[0]), j, cp[1])
                            if self.ctx.has("AnHeadRef") and "AnHeadRef" not in self.values:
                                self.values["AnHeadRef"] = {"value": "T", "sure": True, "heard": " ".join(ws[j:j + cp[1]])}
                            break
                    if c.get("type") in ("int", "float", "seq"):
                        r = self.num_after(j)
                        if r:
                            self.used.update(range(i, i + n))
                            self.put(col, r[3] if c["type"] == "float" and r[3] else fmt_num(r[0]), r[1], r[2] - r[1], r[4])
                            break
                        continue
                    if c.get("type") == "text":
                        if j < len(ws) and ws[j] == BREAK:
                            j += 1
                        k = j
                        out = []
                        while k < len(ws) and ws[k] != BREAK and len(out) < 6:
                            r = number_at(ws, k)
                            if r and r[1]:
                                out.append(r[2] or fmt_num(r[0]))
                                k += r[1]
                                continue
                            out.append(ws[k])
                            k += 1
                        if out:
                            val = _id_text(out)
                            self.used.update(range(i, k))
                            self.values[col] = {"value": val, "sure": True, "heard": " ".join(ws[j:k])}
                            break
                if after and c.get("type") in ("int", "float"):
                    r = self.num(i)
                    if r:
                        k = i + r[1]
                        m = self.keyword_at(k, after)
                        if m:
                            self.put(col, fmt_num(r[0]), r[4], (k - r[4]) + m, r[3])
                            break

    # -- Sightings
    def sightings(self):
        ws = self.ws
        # "no calf", "with a calf", "cow calf pair", "mother and calf"
        for i in range(len(ws)):
            if ws[i] in ("no", "without", "zero") and i + 1 < len(ws) and ws[i + 1] in ("calf", "calves"):
                self.put("Calves", "0", i, 2)
            elif ws[i:i + 3] == ["with", "a", "calf"] or ws[i:i + 3] == ["mother", "and", "calf"] or ws[i:i + 3] == ["cow", "calf", "pair"]:
                self.put("Calves", "1", i, 3)
            elif ws[i:i + 2] == ["with", "calf"]:
                self.put("Calves", "1", i, 2)
        # "at least three" → Count 3, NumConf At Least
        for i in range(len(ws) - 1):
            if ws[i:i + 2] == ["at", "least"] and self.free(i) and self.free(i + 1):
                r = self.num(i + 2)
                if r:
                    self.put("Count", fmt_num(r[0]), i + 2, r[1])
                    if self.ctx.has("NumConf"):
                        names = [str(e.get("name") if isinstance(e, dict) else e) for e in (self.ctx.lists.raw.get("count_precision") or [])]
                        self.put("NumConf", next((x for x in names if x.lower() == "at least"), "At least"), i, 2)
                        self.used.update((i, i + 1))
        # clock bearings: "two o'clock" (also "at two")
        for i in range(len(ws)):
            if ws[i] == "oclock" and i > 0:
                j = i - 1
                while j > 0 and ws[j - 1] in ONES | TENS:
                    j -= 1
                r = number_at(ws, j)
                if r and 1 <= r[0] <= 12 and j + r[1] == i:
                    self.put("Bearing", fmt_num(r[0]), j, i - j + 1)
                    if self.ctx.has("BrgRef"):
                        self.values["BrgRef"] = {"value": "C", "sure": True, "heard": "o'clock"}
                    k = j - 1
                    if k >= 0 and ws[k] in ("bearing", "at") and self.free(k):
                        self.used.add(k)
                    break
        # distance with a unit: "two reticles", "half a mile", "300 meters", "two big eyes reticles"
        self._distance()
        # count words: "single humpback", "a pair of"
        for i, w in enumerate(ws):
            if w in COUNT_WORDS and self.free(i) and "Count" not in self.values:
                self.put("Count", str(COUNT_WORDS[w]), i, 1, w not in ("couple",))
        self.keyword_values(self.kw)
        self._confidence()
        # bearing reference words
        for i, w in enumerate(ws):
            if w in REFS and self.free(i) and "BrgRef" not in self.values and "Bearing" in self.values:
                self.put("BrgRef", REFS[w], i, 1)
        # bearing written plainly "270 degrees"
        if "Bearing" not in self.values:
            for i in range(len(ws)):
                r = self.num(i)
                if r and i + r[1] < len(ws) and ws[i + r[1]] in ("degrees", "degree") and 0 <= r[0] <= 360:
                    self.put("Bearing", r[2] or fmt_num(r[0]), r[4], i + r[1] + 1 - r[4], r[3])
                    break
        self.lists_for(["Species", "Observer", "Cue", "Behaviors"])
        self._confidence(after_species=True)

    def _distance(self):
        ws = self.ws
        for i in range(len(ws)):
            r = self.num(i)
            if not r and ws[i] == "a" and i + 1 < len(ws) and ws[i + 1] in ("mile", "kilometer", "kilometre", "reticle", "tick"):
                r = (1.0, 1, "", True, i)
            if not r:
                continue
            k = i + r[1]
            if k < len(ws) and ws[k] == "a":            # "half a mile"
                k += 1
            # a reticle: "[big eyes] reticles", "binos reticles"
            name = ""
            kk = k
            for rn in sorted(self.ctx.reticles, key=lambda x: -len(x)):
                parts = tokens(rn.replace("-", " ").replace("_", " "))
                if ws[k:k + len(parts)] == parts:
                    name, kk = rn, k + len(parts)
                    break
            if kk < len(ws) and ws[kk] in RETICLE_WORDS and (self.ctx.default_reticle or name):
                unit = f"reticles-{name or self.ctx.default_reticle}"
                if self.put("Distance", fmt_num(r[0]), r[4], kk + 1 - r[4], r[3]):
                    self.values["DistUnit"] = {"value": unit, "sure": RETICLE_WORDS[ws[kk]], "heard": " ".join(ws[k:kk + 1])}
                return
            for form, unit, sure in UNITS:
                if ws[k:k + len(form)] == form:
                    if self.put("Distance", fmt_num(r[0]), r[4], k + len(form) - r[4], r[3]):
                        if self.ctx.has("DistUnit"):
                            self.values["DistUnit"] = {"value": unit, "sure": sure, "heard": " ".join(form)}
                    return

    # -- Effort
    def effort(self):
        ws = self.ws
        # observers by position: "port J S, recorder A B, starboard C D"
        for col in [k for k, c in self.ctx.columns.items() if c.get("position")] or ["Port", "Recorder", "Starboard"]:
            before = self.kw.get(col, ([], []))[0]          # 0.69: the template's watch positions, by their names too
            for i in range(len(ws)):
                n = self.keyword_at(i, before)
                if n:
                    j = i + n
                    while j < len(ws) and ws[j] in ("is", "was", "observer"):
                        j += 1
                    m = self.ctx.lists.find(ws, "observers", j, min(len(ws), j + 5), self.used)
                    if m and m[1] == j:
                        self.used.update(range(i, i + n))
                        self.put(col, m[0], m[1], m[2], m[3])
                        break
        # glare: "glare slight", "glare moderate from ten to two o'clock", "glare from 090 to 120"
        for i in range(len(ws)):
            if ws[i] == "glare" and self.free(i):
                self.used.add(i)
                m = self.ctx.lists.find(ws, "glare", i + 1, min(len(ws), i + 4), self.used)
                if m:
                    self.put("Glare", m[0], m[1], m[2], m[3])
                j = (m[1] + m[2]) if m else i + 1
                if j < len(ws) and ws[j] == "from":
                    self.used.add(j)
                    j += 1
                a = self.num(j)
                if a and j + a[1] < len(ws) and ws[j + a[1]] in ("to", "through", "till", "until"):
                    b = self.num(j + a[1] + 1)
                    if b:
                        end = j + a[1] + 1 + b[1]
                        clock = end < len(ws) and ws[end] == "oclock"
                        self.put("GlareStart", fmt_num(a[0]), j, a[1], a[3])
                        self.put("GlareEnd", fmt_num(b[0]), j + a[1] + 1, b[1], b[3])
                        self.used.add(j + a[1])
                        if clock:
                            self.used.add(end)
                            self.put("GlareRef", "C", end, 1)
                        elif j + a[1] + 1 + b[1] < len(ws) and ws[end] in REFS:
                            self.put("GlareRef", REFS[ws[end]], end, 1)
                break
        if self.ctx.has("Glare") and "Glare" not in self.values:
            for i in range(len(ws) - 1):
                if ws[i:i + 2] == ["no", "glare"]:
                    self.put("Glare", "None", i, 2)
        # visibility as distances: "visibility one to two miles", "visibility five miles", "vis more than ten"
        self._visibility()
        self.keyword_values(self.kw)
        self.lists_for(["Effort", "Weather", "Cloud", "Visibility", "Glare"])          # 0.75: Cloud ("clear" stays Weather)

    def _visibility(self):
        if not self.ctx.has("Visibility"):
            return
        ws = self.ws
        raw = self.ctx.lists.raw.get(self.ctx.list_of("Visibility")) or []
        entries = [str(e.get("name") if isinstance(e, dict) else e) for e in raw]
        ranges = []
        for e in raw:                       # 0.75: entries with a value in nm ("2 nm" = 2): a point each
            try:
                v = float(e.get("value")) if isinstance(e, dict) and str(e.get("value") or "").strip() else None
            except ValueError:
                v = None
            if v is not None:
                ranges.append((e["name"], (v, v)))
        for e in entries if not ranges else []:
            m = re.fullmatch(r"\s*([<>])\s*([\d.]+).*", e)
            if m:
                v = float(m.group(2))
                ranges.append((e, (0, v) if m.group(1) == "<" else (v, 1e9)))
                continue
            m = re.fullmatch(r"\s*([\d.]+)\s*-\s*([\d.]+).*", e)
            if m:
                ranges.append((e, (float(m.group(1)), float(m.group(2)))))
        if not ranges:
            return
        for i in range(len(ws)):
            n = self.keyword_at(i, KEYWORDS["effort"]["Visibility"][0])
            if not n:
                continue
            j = i + n
            while j < len(ws) and ws[j] in ("is", "of", "about", "around", "more", "less", "than", "over", "under", "greater"):
                j += 1
            a = self.num(j)
            if not a:
                return
            k = j + a[1]
            b = None
            if k < len(ws) and ws[k] in ("to", "through"):
                b = self.num(k + 1)
            end = (k + 1 + b[1]) if b else k
            while end < len(ws) and ws[end] in ("nautical", "miles", "mile", "nm", "plus"):
                end += 1
            lo, hi = (a[0], b[0]) if b else (a[0], a[0])
            words = " ".join(ws[i:j])
            if "more" in words or "over" in words or "greater" in words or (end > 0 and ws[end - 1] == "plus"):
                lo = hi = a[0] + 1e-3
            if "less" in words or "under" in words:
                lo = hi = a[0] - 1e-3
            best = None
            if all(x == y for _, (x, y) in ranges):          # 0.75: values: the nearest (sure when it's the one said)
                said = hi if b else round(lo)  if abs(lo - round(lo)) < 0.01 else lo
                e, (x, _) = min(ranges, key=lambda r: (abs(r[1][0] - said), -r[1][0]))
                best = (e, abs(x - said) < 1e-6 and not b)
                self.used.update(range(i, j))
                self.put("Visibility", best[0], j, end - j, best[1])
                return
            for e, (x, y) in ranges:
                if b and abs(x - lo) < 1e-6 and abs(y - hi) < 1e-6:
                    best = (e, True)
                    break
                if not b and x <= lo <= y:
                    edge = abs(lo - x) < 1e-9 or abs(lo - y) < 1e-9
                    if best is None or (best[1] is False and not edge):
                        best = (e, not edge)
            if best:
                self.used.update(range(i, j))
                self.put("Visibility", best[0], j, end - j, best[1])
            return

    # -- Other events and the template's own tables (0.68): column-name keywords, then list values anywhere
    def generic(self):
        self._distance()
        self.keyword_values(self.kw)
        self.lists_for([k for k, c in self.ctx.columns.items() if c.get("type") in ("choice", "multi") and c.get("list")
                        and not c.get("hidden") and not c.get("readonly")])

    # -- numbers with no keyword, in the script's order
    LIMITS = {"Bearing": (0, 360), "SeaState": (0, 12), "Calves": (0, 1e9), "Count": (1, 1e9), "Distance": (0, 1e9)}
    NO_FALLBACK = {"GlareStart", "GlareEnd", "Segment", "Altitude", "ResightOf", "VesHdg", "AnHead"}

    def order_fallback(self):
        """Numbers said with no keyword go to the script's number columns in order (the first sure, others unsure)."""
        cols = []
        for p in self.ctx.script:
            for k in p.get("columns") or []:
                c = self.ctx.columns.get(k)
                numeric = c and (c.get("type") in ("int", "float") or c.get("list") == "sea_state")
                if numeric and k not in cols and k not in self.NO_FALLBACK:
                    cols.append(k)
        if self.table == "effort" and self.ctx.has("SeaState") and "SeaState" not in cols:
            cols.insert(0, "SeaState")
        first = True
        ws = self.ws
        i = 0
        while i < len(ws):
            r = self.num(i)
            if not r:
                i += 1
                continue
            col = None
            for k in cols:
                if k in self.values:
                    continue
                lo, hi = self.LIMITS.get(k, (-1e18, 1e18))
                if not lo <= r[0] <= hi:
                    continue
                if k == "Calves" and "Count" in self.values and r[0] > float(self.values["Count"]["value"] or 0):
                    continue
                col = k
                break
            if col is not None:
                self.put(col, r[2] if col == "Bearing" and r[2] else fmt_num(r[0]), r[4], i + r[1] - r[4], r[3] and first)
                first = False
            i += r[1]


def _id_text(words: list[str]) -> str:
    """"c seven" → "C7", "a b one two" → "AB12", "tag four five" → "tag 45"."""
    out = ""
    prev_short = False
    for w in words:
        short = (w.isalpha() and len(w) <= 3) or w.isdigit()
        if out and not (short and prev_short):
            out += " "
        out += w.upper() if w.isalpha() and len(w) <= 3 else w
        prev_short = short
    return out
