"""A survey → the NARWC file's records (POP, intermediate or line-transect), with what the report needs.

Built on the merged CSV's records (recorder.merge_records): Effort rows, sightings and track points in time
order, each with the conditions in force. Here they become NARWC events:

- track points thinned to one fix per block of the clock (fix_interval, 30 s), plus every Effort row and
  sighting; a point in the same second as one of those is left out (the record is there already);
- resights left out, their values combined into their first sighting (§8 of the spec);
- watch stages (LEGSTAGE) and leg types (LEGTYPE) from the Effort entries' codes (leg types 0–4);
- labels turned into the codes of the survey's template copy; Behaviors split into BEHAV1–15.
"""
from __future__ import annotations

import bisect
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import fields as F
from .codes import NON_ANIMAL
from .source import Survey, parse_time

SKIP_COLS = {"RowID", "DateTime", "Lat", "Lon", "Notes", "Voice", "Map"}


@dataclass
class Issue:
    level: str          # error, warning, info
    check: str
    message: str
    tab: str = ""
    row_id: str = ""
    time: str = ""

    def as_dict(self) -> dict:
        return {"level": self.level, "check": self.check, "message": self.message, "tab": self.tab,
                "row_id": self.row_id, "time": self.time}


@dataclass
class Result:
    format: str
    settings: dict
    header: list[str]
    rows: list[dict]
    issues: list[Issue] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    conversions: list[str] = field(default_factory=list)
    groups: list[dict] = field(default_factory=list)       # resight groups: {sightno, rows, chosen: {what: (value, from)}}
    unmapped: dict = field(default_factory=dict)            # (field, value) → [times]
    survey: Survey | None = None


def _num(v) -> float | None:
    try:
        f = float(str(v).strip().replace(",", "."))
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def norm_code(code: str) -> str:
    """A code as the file has it: numeric codes without leading zeros (CONFIDNC 09 → 9), others as they are."""
    c = str(code or "").strip()
    return str(int(c)) if re.fullmatch(r"\d+", c) else c


def utc(t: datetime) -> datetime:
    return t.astimezone(timezone.utc)


class Coder:
    """Labels → codes (and values) for the survey's lists; remembers what couldn't be turned into one."""

    def __init__(self, sv: Survey, res: Result):
        self.sv, self.res = sv, res
        self._maps = {}

    def _map(self, name: str) -> dict:
        if name not in self._maps:
            self._maps[name] = {str(r.get("name", "")).strip().lower(): r for r in self.sv.lists.get(name) or []}
        return self._maps[name]

    def entry(self, tab: str, key: str, label: str) -> dict | None:
        name = self.sv.list_of(tab, key)
        return self._map(name).get(label.strip().lower()) if name else None

    def code(self, fld: str, tab: str, key: str, label: str, when: str = "") -> str:
        label = (label or "").strip()
        if not label:
            return ""
        name = self.sv.list_of(tab, key)
        if not name:
            return label
        e = self._map(name).get(label.lower())
        code = norm_code(e.get("code", "")) if e else ""
        if not code:
            self.res.unmapped.setdefault((fld, label), []).append(when)
        return code

    def value(self, fld: str, tab: str, key: str, label: str, when: str = "") -> float | None:
        label = (label or "").strip()
        if not label:
            return None
        e = self.entry(tab, key, label)
        v = _num(e.get("value")) if e else None
        if v is None:
            from ..qc import visibility_nm
            v = visibility_nm(label) if fld == "VISIBLTY" else _num(label)
        if v is None:
            self.res.unmapped.setdefault((fld, label), []).append(when)
        return v


def fmt_num(v: float | None, decimals: int = 1) -> str:
    if v is None:
        return ""
    r = round(v, decimals)
    return f"{r:.{decimals}f}".rstrip("0").rstrip(".") if decimals else str(int(round(v)))


def glare_sides(code: str, gs: str, ge: str, gref: str, heading: float | None, var: float | None) -> tuple[str, str] | None:
    """(GLAREL, GLARER) from the glare code and its bearings: the amount on each side of the trackline the
    glare sector reaches (left: relative 180–360°, right: 0–180°), 0 on the other. None when it can't be told."""
    if code == "":
        return "", ""
    if code == "0":
        return "0", "0"
    a, b = _num(gs), _num(ge)
    if a is None and b is None:
        return None
    a = a if a is not None else b
    b = b if b is not None else a
    ref = (gref or "").strip().upper()[:1]
    if ref == "C":
        a, b = (a % 12) * 30, (b % 12) * 30
    elif ref in ("T", "M"):
        if heading is None:
            return None
        off = heading - ((var or 0.0) if ref == "M" else 0.0)
        a, b = a - off, b - off
    elif ref != "R":
        return None
    a, b = a % 360, b % 360
    span = (b - a) % 360
    pts = [(a + span * i / 36) % 360 for i in range(37)]
    left = any(180 < p < 360 for p in pts)
    right = any(0 < p < 180 for p in pts)
    if not left and not right:          # dead ahead or astern: both sides
        left = right = True
    return (code if left else "0"), (code if right else "0")


def consolidate(group: list[dict], coder: Coder, sv: Survey, st: dict) -> tuple[dict, dict]:
    """(the values the export uses, how each was chosen) for a first sighting and its resights (§8):
    species from the most reliable ID (latest on a tie), the largest count (with its precision), the largest
    calves, behaviors combined, the highest photos code; the first sighting's time, position and the rest."""
    first = group[0]
    rank = {"3": 4, "2": 3, "1": 2, "9": 1, "": 0}

    def src(fld):
        return F.source(st, fld)

    def raw(r, fld):
        if fld == "ANHEAD":                       # 0.78: worked out from the bearing and its reference (build)
            return r.get("_ANHEAD", "")
        s = src(fld)
        return (r.get(s[1], "") or "").strip() if s else ""

    def idrel(r):
        s = src("IDREL")
        return coder.code("IDREL", s[0], s[1], raw(r, "IDREL")) if s else ""

    vals = {f: raw(first, f) for f in F.MAPPABLE if F.MAPPABLE[f][0] == "sightings"}
    how = {}
    if len(group) == 1:
        return vals, how
    vals, how = _by_rules(group, vals, how, coder, raw, idrel, rank, src)
    # 0.77: values chosen in Tools → Resights → Combined values win
    ov = (getattr(sv, "overrides", None) or {}).get(str(first.get("SightNo", "")).strip()) or {}
    for fld in COMBINED:
        s = src(fld)
        if s and s[1] in ov:
            vals[fld] = ov[s[1]]
            how[COMBINED[fld]] = (ov[s[1]], "chosen", "chosen in Tools → Resights")
    return vals, how


# the values combined from resights: field → what the report calls it
COMBINED = {"SPECCODE": "Species", "IDREL": "ID reliability", "NUMBER": "Count", "CONFIDNC": "Count precision",
            "NUMCALF": "Calves", "BEHAV": "Behaviors", "PHOTOS": "Photos"}


def _by_rules(group, vals, how, coder, raw, idrel, rank, src):
    when = [parse_time(r.get("DateTime", "")) for r in group]
    order = list(range(len(group)))
    best = max(order, key=lambda i: (rank.get(idrel(group[i]), 0), when[i] or datetime.min.replace(tzinfo=timezone.utc), i))
    vals["SPECCODE"], vals["IDREL"] = raw(group[best], "SPECCODE"), raw(group[best], "IDREL")
    how["Species"] = (vals["SPECCODE"], group[best].get("SightNo", ""), "the most reliable ID (latest on a tie)")
    how["ID reliability"] = (vals["IDREL"], group[best].get("SightNo", ""), "with the species")
    counts = [(_num(raw(r, "NUMBER")), i) for i, r in enumerate(group)]
    counts = [(c, i) for c, i in counts if c is not None]
    if counts:
        c, i = max(counts, key=lambda x: (x[0], -x[1]))
        vals["NUMBER"], vals["CONFIDNC"] = raw(group[i], "NUMBER"), raw(group[i], "CONFIDNC")
        how["Count"] = (vals["NUMBER"], group[i].get("SightNo", ""), "the largest count")
        how["Count precision"] = (vals["CONFIDNC"], group[i].get("SightNo", ""), "with the count")
    calves = [(_num(raw(r, "NUMCALF")), i) for i, r in enumerate(group)]
    calves = [(c, i) for c, i in calves if c is not None]
    if calves:
        c, i = max(calves, key=lambda x: (x[0], -x[1]))
        vals["NUMCALF"] = raw(group[i], "NUMCALF")
        how["Calves"] = (vals["NUMCALF"], group[i].get("SightNo", ""), "the largest")
    beh = []
    for r in sorted(group, key=lambda r: parse_time(r.get("DateTime", "")) or datetime.min.replace(tzinfo=timezone.utc)):
        for b in (raw(r, "BEHAV") or "").split(";"):
            if b.strip() and b.strip() not in beh:
                beh.append(b.strip())
    vals["BEHAV"] = "; ".join(beh)
    how["Behaviors"] = (vals["BEHAV"], "all", "combined, in order of first appearance")
    s = src("PHOTOS")
    if s:
        best_p = max(range(len(group)), key=lambda i: (_num(coder.code("PHOTOS", s[0], s[1], raw(group[i], "PHOTOS"))) or 0, -i))
        vals["PHOTOS"] = raw(group[best_p], "PHOTOS")
        how["Photos"] = (vals["PHOTOS"], group[best_p].get("SightNo", ""), "the highest code")
    if not vals.get("ANHEAD"):
        for r in group:
            if raw(r, "ANHEAD"):
                vals["ANHEAD"] = raw(r, "ANHEAD")
                how["Animal heading"] = (vals["ANHEAD"], r.get("SightNo", ""), "the first given (none on the first sighting)")
                break
    return vals, how


def conflicts(sv: Survey, settings: dict | None = None) -> list[dict]:
    """Tools → Resights → Combined values: each sighting with resights whose rows differ in a combined value: the rows'
    values, the rules' choice and any value chosen instead (0.77)."""
    from .. import resights as R
    st = F.clean_settings(settings if settings is not None else (sv.settings.get("narwc_export") or {}))
    res = Result(st["format"], st, [], [])
    coder = Coder(sv, res)
    S = sv.sightings
    index = R.by_sightno(S)
    groups: dict[int, list[dict]] = {}
    for r in S:
        groups.setdefault(id(R.original_of(r, S, index)), []).append(r)
    out = []
    for grp in groups.values():
        if len(grp) < 2:
            continue
        first = grp[0]
        sn = str(first.get("SightNo", "")).strip()
        ov = (sv.overrides or {}).get(sn) or {}
        plain = Survey(**{**sv.__dict__, "overrides": {}})
        rule_vals, _ = consolidate(grp, coder, plain, st)
        cols = []
        for fld, what in COMBINED.items():
            s = F.source(st, fld)
            if not s or s[0] != "sightings" or s[1] not in sv.columns.get("sightings", {}):
                continue
            key = s[1]
            vals = [(r.get(key) or "").strip() for r in grp]
            distinct = list(dict.fromkeys(v for v in vals if v))
            differ = len(distinct) > 1
            if not differ and key not in ov:
                continue
            cols.append({"key": key, "label": sv.label("sightings", key), "field": fld, "what": what, "values": vals,
                         "rule": rule_vals.get(fld, ""), "chosen": ov.get(key), "differ": differ,
                         "multi": fld == "BEHAV"})
        if cols:
            out.append({"sightno": sn, "rows": [{"sightno": str(r.get("SightNo", "")), "time": r.get("DateTime", ""),
                                                 "row_id": r.get("RowID", "")} for r in grp],
                        "columns": cols,
                        # still to look at: values that differ with nothing chosen (behaviors are combined, and ID
                        # reliability and precision follow the species and count)
                        "open": [c["label"] for c in cols if c["differ"] and c["chosen"] is None
                                 and c["field"] not in ("BEHAV", "IDREL", "CONFIDNC")]})
    return out


def resight_note(first: dict, resights: list[dict]) -> str:
    """The first sighting's notes, then "[Combined with N resights.]" and the resights' notes."""
    n = len(resights)
    note = (first.get("Notes") or "").strip()
    add = f"[Combined with {n} resight{'s' if n != 1 else ''}.]"
    rn = [r.get("Notes", "").strip() for r in resights if (r.get("Notes") or "").strip()]
    if rn:
        add += " Resight notes: " + "; ".join(rn)
    return f"{note} {add}".strip()


def build(sv: Survey, settings: dict | None = None) -> Result:
    from ..recorder import merge_records
    from .. import resights as R
    st = F.clean_settings(settings if settings is not None else (sv.settings.get("narwc_export") or {}))
    fmt = st["format"]
    header = F.COLUMNS[fmt]
    res = Result(format=fmt, settings=st, header=header, rows=[], survey=sv)
    coder = Coder(sv, res)
    for p in sv.problems:
        res.issues.append(Issue("warning", "Template copy", p))

    # -- the platform ----------------------------------------------------------------------------------------
    ptype = (sv.meta.get("platform_type") or "").strip()
    aerial = ptype == "Aerial"
    # 0.78: an aerial survey that didn't watch for every species in the list is restricted (Survey → Data collection)
    pop_legtype = ("7" if sv.settings.get("all_species") else "9") if aerial else ("6" if ptype == "Stationary" else "5")
    if ptype not in ("Shipboard", "Aerial", "Stationary"):
        res.issues.append(Issue("warning", "Platform type", f"The platform type is “{ptype or 'blank'}”: exported as a ship (LEGTYPE 5)."))

    # -- watch and legs ----------------------------------------------------------------------------------------
    legs = {str(r.get("name", "")).strip().lower(): F.LEG_OF_CODE.get((r.get("code") or "").strip(), "")
            for r in sv.lists.get("effort") or []}
    bad_leg = set()

    def leg_of(effort_value: str, row: dict | None = None) -> str:
        v = (effort_value or "").strip()
        if not v:
            return "off watch"
        lg = legs.get(v.lower())
        if lg not in F.LEGS:
            if v not in bad_leg:
                bad_leg.add(v)
                res.issues.append(Issue("error", "Leg code", f"The Effort entry “{v}” has no leg code (Survey → Dropdowns → Effort, Code): "
                                        "its rows were exported as off watch.", "effort", (row or {}).get("RowID", "")))
            return "off watch"
        return lg

    # -- resights: left out; their values go to their first sighting ------------------------------------------
    sightings = sv.sightings
    index = R.by_sightno(sightings)
    groups: dict[int, list[dict]] = {}
    for r in sightings:
        o = R.original_of(r, sightings, index)
        groups.setdefault(id(o), []).append(r)
    firsts = [r for r in sightings if R.original_of(r, sightings, index) is r]

    # -- the merged records -------------------------------------------------------------------------------------
    m_eff = [k for k in sv.columns.get("effort", {}) if k not in SKIP_COLS]
    m_sig = [k for k in sv.columns.get("sightings", {}) if k not in SKIP_COLS]
    recs = merge_records(sv.effort, firsts, [], sv.track, m_eff, m_sig)
    for r in recs:
        r["_t"] = parse_time(r["DateTime"])
    recs = [r for r in recs if r["_t"] is not None]

    # effort rows in time order: the leg before and after each, so a row that leaves the watch (or a line)
    # can go after the sightings of the same second
    eff_recs = [r for r in recs if r["Record"] == "Effort"]
    prev_leg = "off watch"
    for r in eff_recs:
        r["_leg_before"], r["_leg"] = prev_leg, leg_of(r.get("Effort", ""), r["_src"])
        prev_leg = r["_leg"]
        leaving = (r["_leg_before"] != "off watch" and r["_leg"] == "off watch") or \
                  (fmt != "pop" and r["_leg_before"] == "survey line" and r["_leg"] != "survey line")
        r["_order"] = 2 if leaving else 0
    order = {"Effort": 0, "Sighting": 1, "Track": 3}
    recs.sort(key=lambda r: (int(r["_t"].timestamp()), r.get("_order", order[r["Record"]]) if r["Record"] == "Effort" else order[r["Record"]]))

    # -- thinning: one fix per block of the clock, none in the second of an Effort row or sighting ---------------
    event_secs = {int(r["_t"].timestamp()) for r in recs if r["Record"] != "Track"}
    seen_blocks, kept = set(), []
    n_track = 0
    for r in recs:
        if r["Record"] != "Track":
            kept.append(r)
            continue
        n_track += 1
        sec = int(r["_t"].timestamp())
        if sec in event_secs or _num(r.get("Lat")) is None or _num(r.get("Lon")) is None:
            continue
        blk = sec // st["fix_interval"]
        if blk in seen_blocks:
            continue
        seen_blocks.add(blk)
        kept.append(r)
    recs = kept

    # headings from the track (GPS course) for records without their own
    trk = sorted(((int(parse_time(p.get("DateTime", "")).timestamp()), _num(p.get("COG")))
                  for p in sv.track if parse_time(p.get("DateTime", "")) and _num(p.get("COG")) is not None), key=lambda x: x[0])
    tsecs = [t for t, _ in trk]

    def track_heading(sec: int) -> float | None:
        if not trk:
            return None
        i = bisect.bisect_left(tsecs, sec)
        best = None
        for j in (i - 1, i):
            if 0 <= j < len(trk) and abs(trk[j][0] - sec) <= 60 and (best is None or abs(trk[j][0] - sec) < abs(best[0] - sec)):
                best = trk[j]
        return best[1] if best else None

    var_setting = str(sv.settings.get("mag_variation", "auto") or "auto")

    def variation(lat, lon, t) -> float | None:
        if var_setting not in ("auto", ""):
            return _num(var_setting)
        from ..geo import magnetic_variation
        return magnetic_variation(lat, lon, t) if lat is not None and lon is not None else None

    alt_default = _num(sv.settings.get("observer_altitude"))     # 0.78: ALT in the unit recorded (Settings → General since 0.82)
    # 0.82: with New sightings' Alt from the GPS altitude, records without an Alt of their own take the GPS altitude
    # near their time (the survey's instrument record, within 60 s), in the altitude unit; else the default
    alt_gps = sv.gps_alt if sv.settings.get("altitude_source") == "gps" else []
    alt_gps_t = [p[0] for p in alt_gps]

    def alt_at(t):
        if not alt_gps or t is None:
            return alt_default
        import bisect
        i = bisect.bisect_left(alt_gps_t, t.timestamp())
        near = [alt_gps[j] for j in (i - 1, i) if 0 <= j < len(alt_gps) and abs(alt_gps[j][0] - t.timestamp()) <= 60]
        if not near:
            return alt_default
        m = min(near, key=lambda p: abs(p[0] - t.timestamp()))[1]
        return m if sv.settings.get("altitude_unit") == "m" else m / 0.3048
    # 0.79: the columns filled from the water temperature, by record kind
    sst_cols = {kind: [(k, c.get("unit") or "°C") for k, c in sv.columns.get(tab, {}).items()
                       if (c.get("fill") or {}).get("instrument") == "water_temp"]
                for kind, tab in (("Effort", "effort"), ("Sighting", "sightings"))}
    sst_cols = {k: v for k, v in sst_cols.items() if v}

    # 0.78: animal heading, a bearing with its reference → the 16 compass points (codes 0–15), on each sighting row
    s_ah = F.source(st, "ANHEAD")
    stats_anhead_unknown = []
    for r in sv.sightings:
        r["_ANHEAD"] = ""
        v = _num(r.get(s_ah[1])) if s_ah else None
        if v is None:
            continue
        ref = (r.get("AnHeadRef") or "T").strip().upper()[:1] or "T"
        rt = parse_time(r.get("DateTime", ""))
        hdg = _num(r.get("VesHdg"))
        if hdg is None and rt is not None:
            hdg = track_heading(int(rt.timestamp()))
        la, lo = _num(r.get("Lat")), _num(r.get("Lon"))
        from ..geo import to_true_bearing
        true = to_true_bearing(v, ref, hdg, variation(la, lo, rt) if ref == "M" and rt else None)
        if true is None:
            stats_anhead_unknown.append(r)
            continue
        r["_ANHEAD"] = str(int(math.floor(true / 22.5 + 0.5)) % 16)

    # -- the records -----------------------------------------------------------------------------------------------
    leg, broke_off, cur_eff = "off watch", False, None
    positions = [k for k, c in sv.columns.get("effort", {}).items() if c.get("position")]
    duty = [k for k in positions if k.lower() != "recorder"]
    for r in stats_anhead_unknown:
        res.issues.append(Issue("info", "Animal heading", f"Sighting {r.get('SightNo', '')}: its heading ({r.get(s_ah[1])} "
                                f"{r.get('AnHeadRef') or ''}) can't be turned into a true heading (no vessel heading or "
                                "variation), so ANHEAD is blank.", "sightings", r.get("RowID", ""), r.get("DateTime", "")))
    stats = {"track_points": n_track, "fixes": 0, "effort": 0, "sightings": 0, "resights": len(sightings) - len(firsts),
             "half_sea_states": 0, "heading_360": 0, "glare_unknown": 0, "behav_over": 0, "idrel_9": 0}
    out = []
    last_sec, eventno = None, 0
    first_of_event = None
    for r in recs:
        kind, t = r["Record"], r["_t"]
        tu = utc(t)
        src = r["_src"]
        sec = int(t.timestamp())
        lat, lon = _num(r.get("Lat")), _num(r.get("Lon"))
        rec = {k: "" for k in header}
        # watch stage and leg type
        stage, legtype = "", ""
        if kind == "Effort":
            cur_eff = r
            before, leg = r["_leg_before"], r["_leg"]
            if fmt == "pop":
                legtype = pop_legtype
                on_b, on_a = before != "off watch", leg != "off watch"
                stage = "1" if (on_a and not on_b) else "5" if (on_b and not on_a) else "2" if on_a else st["offwatch"]
            else:
                if leg == "survey line":
                    legtype = "2"
                    stage = "2" if before == "survey line" else "4" if (before == "circling" and broke_off) else "1"
                    broke_off = False
                elif before == "survey line":
                    legtype, stage = "2", ("3" if leg == "circling" else "5")
                    broke_off = leg == "circling"
                else:
                    legtype = F.LEGTYPE_OF_LEG[leg]
                    if leg != "circling":
                        broke_off = False
            stats["effort"] += 1
        else:
            if fmt == "pop":
                legtype = pop_legtype
                stage = "2" if leg != "off watch" else st["offwatch"]
            else:
                legtype = F.LEGTYPE_OF_LEG[leg]
                stage = "2" if leg == "survey line" else ""
                if (fmt == "line-transect" and kind == "Sighting" and leg == "survey line" and cur_eff is not None and duty):
                    obs = (src.get("Observer") or "").strip()
                    on_duty = {(cur_eff.get(k) or "").strip() for k in duty} - {""}
                    if obs and obs not in on_duty:
                        stage = "6"
        rec["LEGTYPE"], rec["LEGSTAGE"] = legtype, stage
        # time and place
        rec["YEAR"], rec["MONTH"], rec["DAY"] = str(tu.year), str(tu.month), str(tu.day)
        rec["TIME"] = tu.strftime("%H%M%S")
        rec["LAT_DD"] = f"{lat:.5f}" if lat is not None else ""
        rec["LONG_DD"] = f"{lon:.5f}" if lon is not None else ""
        hdg = _num(r.get("COG")) if kind == "Track" else (_num(src.get("VesHdg")) if kind == "Sighting" else None)
        if hdg is None and kind != "Track":
            hdg = track_heading(sec)
        if hdg is not None:
            h = int(math.floor(hdg + 0.5))
            if h % 360 == 0 and h != 0:
                stats["heading_360"] += 1
            rec["HEADING"] = str(h % 360)
        # conditions in force
        s = F.source(st, "BEAUFORT")
        if s:
            ss = r.get(s[1], "") or ""
            rec["BEAUFORT"] = coder.code("BEAUFORT", "effort", s[1], ss, rec["TIME"])
            if not rec["BEAUFORT"] and ss:
                v = _num(ss)
                if v is not None:
                    rec["BEAUFORT"] = str(min(7, int(math.floor(v + 0.5))))
                    res.unmapped.pop(("BEAUFORT", ss.strip()), None)
            if ss and _num(ss) is not None and _num(ss) != int(_num(ss)):
                stats["half_sea_states"] += 1
        for fld in ("CLOUD", "WX"):
            s = F.source(st, fld)
            if s and fld in header:
                rec[fld] = coder.code(fld, "effort", s[1], r.get(s[1], "") or "", rec["TIME"])
        s = F.source(st, "VISIBLTY")
        if s:
            rec["VISIBLTY"] = fmt_num(coder.value("VISIBLTY", "effort", s[1], r.get(s[1], "") or "", rec["TIME"]), 1)
        s = F.source(st, "LEGNO")
        if s and "LEGNO" in header:
            rec["LEGNO"] = fmt_num(_num(r.get(s[1], "")), 0)
        if kind in sst_cols:                          # 0.79: the record's own water temperature, if it has one
            for key, unit in sst_cols[kind]:
                v = _num(src.get(key))
                if v is not None:
                    rec["SURFTEMP"] = fmt_num((v - 32) * 5 / 9 if unit == "°F" else v, 1)
                    break
        s = F.source(st, "GLARE")
        if s:
            gcode = coder.code("GLARE", "effort", s[1], r.get(s[1], "") or "", rec["TIME"])
            sides = glare_sides(gcode, r.get("GlareStart", ""), r.get("GlareEnd", ""), r.get("GlareRef", ""),
                                _num(rec["HEADING"]), variation(lat, lon, t) if (r.get("GlareRef") or "").upper().startswith("M") else None)
            if sides is None:
                stats["glare_unknown"] += 1
                sides = ("", "")
            rec["GLAREL"], rec["GLARER"] = sides
        for fld in ("BLOCK", "STRATUM"):             # 0.78: Effort columns (the row in force)
            s = F.source(st, fld)
            if s and fld in header:
                rec[fld] = (r.get(s[1]) or "").strip()
        if aerial:
            a = alt_at(t)
            if kind == "Sighting":
                sa = F.source(st, "ALT")
                v = _num(src.get(sa[1])) if sa else None
                if v is not None:
                    a = v
            rec["ALT"] = fmt_num(a, 0)
        # the record itself
        if kind == "Effort":
            rec["NOTES"] = (src.get("Notes") or "").strip()
        elif kind == "Sighting":
            stats["sightings"] += 1
            grp = groups.get(id(src), [src])
            vals, how = consolidate(grp, coder, sv, st)
            if len(grp) > 1:
                res.groups.append({"sightno": src.get("SightNo", ""), "rows": [g.get("SightNo", "") for g in grp], "chosen": how})
            for fld in ("SIGHTNO", "NUMBER"):
                rec[fld] = fmt_num(_num(vals.get(fld)), 0) if F.source(st, fld) else ""
            calves = _num(vals.get("NUMCALF"))
            rec["NUMCALF"] = fmt_num(calves, 0) if calves else ""
            for fld in ("SPECCODE", "IDREL", "CONFIDNC", "PHOTOS"):
                s = F.source(st, fld)
                if s:
                    rec[fld] = coder.code(fld, "sightings", s[1], vals.get(fld, ""), rec["TIME"])
            if rec.get("SPECCODE") in NON_ANIMAL and rec.get("IDREL") != "9":     # 0.80: the guide's 9 for non-animal sightings
                if rec.get("IDREL"):
                    stats["idrel_9"] += 1
                rec["IDREL"] = "9"
            rec["ANHEAD"] = vals.get("ANHEAD", "")          # already a compass point's code (0.78)
            for fld in ("ANGLEL", "ANGLER", "STRIP"):          # 0.78: from columns when mapped
                s = F.source(st, fld)
                if s and fld in header:
                    rec[fld] = fmt_num(_num(src.get(s[1])), 1)
            s = F.source(st, "BEHAV")
            if s:
                codes = []
                for b in (vals.get("BEHAV") or "").split(";"):
                    c = coder.code("BEHAV", "sightings", s[1], b, rec["TIME"])
                    if c and c not in codes:
                        codes.append(c)
                if len(codes) > 15:
                    stats["behav_over"] += 1
                    res.issues.append(Issue("warning", "More than 15 behaviors",
                                            f"Sighting {rec['SIGHTNO']}: {len(codes)} behavior codes; only the first 15 are in the file "
                                            f"(left out: {', '.join(codes[15:])}).", "sightings", src.get("RowID", ""), src.get("DateTime", "")))
                for i, c in enumerate(codes[:15]):
                    rec[F.BEHAV[i]] = c
            if "S_LAT" in header:
                for fld in ("S_LAT", "S_LONG"):
                    s = F.source(st, fld)
                    v = _num(src.get(s[1])) if s else None
                    rec[fld] = f"{v:.5f}" if v is not None else ""
                rec["S_TIME"] = rec["TIME"]
            grp_rest = grp[1:]
            rec["NOTES"] = resight_note(src, grp_rest) if grp_rest else (src.get("Notes") or "").strip()
            rec["_row"] = src
        else:
            stats["fixes"] += 1
        # EVENTNO: sightings in the same second share one, with the first one's event values
        if kind == "Sighting" and first_of_event is not None and first_of_event["_kind"] == "Sighting" and last_sec == sec:
            for k in header:
                if k in ("EVENTNO", "YEAR", "MONTH", "DAY", "TIME", "LAT_DD", "LONG_DD", "HEADING", "ALT", "LEGTYPE", "BEAUFORT",
                         "VISIBLTY", "CLOUD", "WX", "GLAREL", "GLARER", "BLOCK", "STRATUM", "LEGNO"):
                    rec[k] = first_of_event[k]
            if rec["LEGSTAGE"] != "6":
                rec["LEGSTAGE"] = first_of_event["LEGSTAGE"]
        else:
            eventno += 1
            rec["EVENTNO"] = str(eventno)
            first_of_event = rec
        rec["_kind"], rec["_src"] = kind, src
        last_sec = sec
        out.append(rec)
    res.rows = out
    res.stats = stats
    _checks(res, sv, st, aerial)
    return res


def _checks(res: Result, sv: Survey, st: dict, aerial: bool):
    """The data checks of Tools → NARWC → Check (and the export report)."""
    fmt = res.format
    req = F.REQUIRED[fmt]

    def add(level, check, msg, rec=None):
        src = (rec or {}).get("_src") or {}
        kind = (rec or {}).get("_kind")
        res.issues.append(Issue(level, check, msg, {"Effort": "effort", "Sighting": "sightings"}.get(kind, ""),
                                src.get("RowID", ""), src.get("DateTime", "")))

    def t(rec):
        return f"{rec['TIME'][:2]}:{rec['TIME'][2:4]}:{rec['TIME'][4:]}"

    # missing required values: conditions on watch (once per Effort row in force), sightings, aircraft altitude
    cond_seen = set()
    eff_in_force = None
    for rec in res.rows:
        if rec["_kind"] == "Effort":
            eff_in_force = rec
        on = rec["LEGSTAGE"] not in ("", "0") or (fmt != "pop" and rec["LEGTYPE"] not in ("", "0"))
        if on:
            miss = [f for f in ("BEAUFORT", "VISIBLTY", "CLOUD") if f in req and not rec[f]]
            key = (id(eff_in_force), tuple(miss))
            if miss and key not in cond_seen:
                cond_seen.add(key)
                where = f"the Effort row at {t(eff_in_force)}" if eff_in_force else "the start of the survey (no Effort row yet)"
                add("error", "Missing required values", f"On watch with no {', '.join(miss)} from {where}.", eff_in_force or rec)
        if rec["_kind"] == "Sighting":
            miss = [f for f in ("SPECCODE", "IDREL", "CONFIDNC", "PHOTOS") if not rec[f]]
            if miss:
                add("error", "Missing required values", f"Sighting {rec['SIGHTNO']} at {t(rec)}: no {', '.join(miss)}.", rec)
            if not rec["NUMBER"] and rec["CONFIDNC"] != "11":
                add("warning", "Count blank", f"Sighting {rec['SIGHTNO']} at {t(rec)}: no count, and its precision isn't "
                    "“number unknown” (11).", rec)
            n, c = _num(rec["NUMBER"]), _num(rec["NUMCALF"])
            if n is not None and c is not None and c == n:       # 0.81: only calves (a calf on its own): a note
                add("info", "Only calves", f"Sighting {rec['SIGHTNO']} at {t(rec)}: the count is all calves ({int(c)}), so only "
                    "calves were seen. The guide records a lone calf with NUMBER blank and NUMCALF 1; say so in the notes.", rec)
            elif n is not None and c is not None and c > n:
                add("warning", "Calves", f"Sighting {rec['SIGHTNO']} at {t(rec)}: {int(c)} calves with a count of {int(n)} "
                    "(NARWC wants calves fewer than the count).", rec)
        if aerial and not rec["ALT"]:
            key = ("alt",)
            if key not in cond_seen:
                cond_seen.add(key)
                add("error", "Missing required values", "Aircraft altitude (ALT) is blank: set the default observer altitude "
                    "(Settings → General) or fill Alt on the sightings.", rec)
        if not rec["HEADING"] and rec["_kind"] != "Track":
            add("info", "Heading", f"{'Sighting ' + rec['SIGHTNO'] if rec['_kind'] == 'Sighting' else 'Effort row'} at {t(rec)}: "
                "no heading (no GPS course within a minute).", rec)
    # values with no code
    for (fld, val), times in sorted(res.unmapped.items()):
        res.issues.append(Issue("error", "No NARWC code", f"{fld}: “{val}” has no code in its list, so it's blank in the file "
                                f"({len(times)} record{'s' if len(times) != 1 else ''}). Give the entry a code in Survey → Dropdowns, "
                                "or correct the rows."))
    # sightings in the same second as a begin/end (or break-off/resume) record
    stage_secs = {}
    for rec in res.rows:
        if rec["_kind"] == "Effort" and rec["LEGSTAGE"] in ("1", "3", "4", "5"):
            stage_secs[(rec["YEAR"], rec["MONTH"], rec["DAY"], rec["TIME"])] = rec["LEGSTAGE"]
    names = {"1": "begin", "3": "break-off", "4": "resume", "5": "end"}
    for rec in res.rows:
        k = (rec["YEAR"], rec["MONTH"], rec["DAY"], rec["TIME"])
        if rec["_kind"] == "Sighting" and k in stage_secs:
            add("warning", "Sighting at a watch change", f"Sighting {rec['SIGHTNO']} at {t(rec)} is in the same second as a "
                f"{names[stage_secs[k]]} record: they're separate events, but check which came first.", rec)
    # speed between successive events
    prev = None
    hi = 250.0 if aerial else 35.0
    for rec in res.rows:
        la, lo = _num(rec["LAT_DD"]), _num(rec["LONG_DD"])
        if la is None or lo is None:
            continue
        tt = parse_time(rec["_src"].get("DateTime", ""))
        if prev is not None and tt is not None:
            dt = (tt - prev[2]).total_seconds()
            if dt > 0:
                from ..geo import haversine_m
                kn = haversine_m(prev[0], prev[1], la, lo) / 1852 / (dt / 3600)
                if kn > hi:
                    add("warning", "Speed", f"{kn:.0f} kn between {prev[3]} and {t(rec)} (more than {hi:.0f} kn).", rec)
                elif aerial and kn < 40 and rec["LEGSTAGE"] not in ("", "0") and dt >= 60:
                    add("warning", "Speed", f"{kn:.0f} kn on watch between {prev[3]} and {t(rec)} (an aircraft below 40 kn).", rec)
        if tt is not None:
            prev = (la, lo, tt, t(rec))
    # resight groups whose values differ
    for g in res.groups:
        res.issues.append(Issue("info", "Resights combined", f"Sighting {g['sightno']} combines {len(g['rows']) - 1} resight(s) "
                                f"({', '.join(g['rows'][1:])}): " + "; ".join(f"{k}: {v[0] or 'blank'} ({'chosen' if v[1] == 'chosen' else 'from ' + str(v[1])})" for k, v in g["chosen"].items()),
                                "sightings"))
    # line-transect: on-effort sightings need right-angle distances (Spyhop leaves the angles blank)
    if fmt == "line-transect":
        n = sum(1 for rec in res.rows if rec["_kind"] == "Sighting" and rec["LEGTYPE"] == "2" and rec["LEGSTAGE"] == "2"
                and not rec["ANGLEL"] and not rec["ANGLER"] and not rec["STRIP"])
        if n:
            res.issues.append(Issue("warning", "Angles", f"{n} on-effort sighting(s) have no declination angle or strip (ANGLEL, "
                                    "ANGLER, STRIP): map them to the columns your team records them in (Tools → NARWC → Field "
                                    "mapping), add them before sending, or use the intermediate format."))
    if res.stats.get("glare_unknown"):
        res.issues.append(Issue("info", "Glare side", f"{res.stats['glare_unknown']} record(s) have glare with no bearings (or no heading "
                                "for true or magnetic ones), so GLAREL/GLARER are blank on them."))
