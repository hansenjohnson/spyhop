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

SKIP_COLS = {"RowID", "DateTime", "PlatformLat", "PlatformLon", "Notes", "Voice", "Map"}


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
    dropped: dict = field(default_factory=dict)             # 0.89: behaviors with no NARWC code, left out → [times]
    survey: Survey | None = None
    format_reason: str = ""                                 # 0.88: why this format (chosen, or suggested by the data)
    suggested: str = ""                                     # 0.88: the format the data suggests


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
            # 0.89: a behavior with no code is left out (the team's own behaviors), noted in the report, not an error
            (self.res.dropped.setdefault(label, []) if fld == "BEHAV" else self.res.unmapped.setdefault((fld, label), [])).append(when)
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


def combined_groups(sv: Survey) -> list[tuple[dict, list[dict], dict]]:
    """0.89: (the combined row, the group's rows, how each value was chosen) for each first sighting, in table order:
    the template's combining rules (Template → Resights → Combining resights; spyhop/combine.py)."""
    from .. import resights as R
    from ..combine import combine
    S = sv.sightings
    index = R.by_sightno(S)
    groups: dict[int, list[dict]] = {}
    for r in S:
        groups.setdefault(id(R.original_of(r, S, index)), []).append(r)
    list_of = {k: c.get("list") for k, c in sv.columns.get("sightings", {}).items() if c.get("list")}
    rules = sv.settings.get("resight_combine")
    out = []
    for r in S:
        if R.original_of(r, S, index) is r:
            grp = sorted(groups[id(r)], key=lambda x: 0 if x is r else 1)
            row, how = combine(grp, rules, sv.lists, list_of)
            out.append((row, grp, how))
    return out


def suggest_format(sv: Survey) -> tuple[str, str]:
    """0.88: (format, why) for a survey, from its data (one NARWC template for the three formats):
    POP when no Effort entry is on a survey line (Effort code 2); line-transect when every sighting on a survey line
    has its bearing and distance; else intermediate (survey lines, without the distances line-transect needs)."""
    legs = {str(r.get("name", "")).strip().lower(): F.LEG_OF_CODE.get((r.get("code") or "").strip(), "")
            for r in sv.lists.get("effort") or []}
    eff = sorted(((t, legs.get(str(r.get("Effort") or "").strip().lower(), "")) for r in sv.effort
                  if (t := parse_time(r.get("DateTime", "")))), key=lambda x: x[0])
    if not any(lg == "survey line" for _, lg in eff):
        return "pop", "no Effort entry is on a survey line (an Effort entry with leg code 2), so the survey is opportunistic"
    times = [t for t, _ in eff]
    on_line = []
    for s in sv.sightings:
        t = parse_time(s.get("DateTime", ""))
        if not t or str(s.get("ResightOf") or "").strip():
            continue
        k = bisect.bisect_right(times, t) - 1
        if k >= 0 and eff[k][1] == "survey line":
            on_line.append(s)
    missing = [s for s in on_line if _num(s.get("Bearing")) is None or _num(s.get("Distance")) is None]
    if on_line and not missing:
        return "line-transect", (f"the survey has survey lines, and all {len(on_line)} sighting{'s' if len(on_line) != 1 else ''} "
                                 "on them have a bearing and distance")
    if not on_line:
        return "intermediate", "the survey has survey lines, but no sightings on them to give right-angle distances"
    return "intermediate", (f"the survey has survey lines, but {len(missing)} of the {len(on_line)} sightings on them have no "
                            "bearing or distance (line-transect needs them for right-angle distances): "
                            + ", ".join(str(s.get("SightNo", "")) for s in missing[:10]) + ("…" if len(missing) > 10 else ""))


def build(sv: Survey, settings: dict | None = None) -> Result:
    from ..recorder import merge_records
    st = F.clean_settings(settings if settings is not None else (sv.settings.get("narwc_export") or {}))
    suggested, why = suggest_format(sv)
    if st["format"] == "auto":
        fmt, reason = suggested, f"suggested by the data: {why}"
    else:
        fmt = st["format"]
        reason = "chosen in Template → NARWC" + ("" if fmt == suggested else f" (the data suggest {F.FORMATS[suggested].split(' (')[0]}: {why})")
    st = dict(st, format=fmt)
    header = F.COLUMNS[fmt]
    res = Result(format=fmt, settings=st, header=header, rows=[], survey=sv, format_reason=reason, suggested=suggested)
    coder = Coder(sv, res)
    for p in sv.problems:
        res.issues.append(Issue("warning", "Template copy", p))

    # -- the platform ----------------------------------------------------------------------------------------
    ptype = (sv.meta.get("platform_type") or "").strip()
    aerial = ptype == "Aerial"
    # 0.78: an aerial survey that didn't watch for every species in the list is restricted (Template → Configuration)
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
                res.issues.append(Issue("error", "Leg code", f"The Effort entry “{v}” has no leg code (Template → Dropdowns → Effort, Code): "
                                        "its rows were exported as off watch.", "effort", (row or {}).get("RowID", "")))
            return "off watch"
        return lg

    # -- resights: each group of animals is one record, combined by the template's rules (0.89: combine.py) ----
    sightings = sv.sightings
    combined = combined_groups(sv)
    groups = {id(c): (grp, how) for c, grp, how in combined}
    firsts = [c for c, _, _ in combined]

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
        if sec in event_secs or _num(r.get("PlatformLat")) is None or _num(r.get("PlatformLon")) is None:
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

    def alt_at(t, fallback=None):
        """0.84: fallback, the effort row in force's Alt (the default observer altitude when it has none)"""
        dflt = alt_default if fallback is None else fallback
        if not alt_gps or t is None:
            return dflt
        import bisect
        i = bisect.bisect_left(alt_gps_t, t.timestamp())
        near = [alt_gps[j] for j in (i - 1, i) if 0 <= j < len(alt_gps) and abs(alt_gps[j][0] - t.timestamp()) <= 60]
        if not near:
            return dflt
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
        la, lo = _num(r.get("PlatformLat")), _num(r.get("PlatformLon"))
        from ..geo import to_true_bearing
        true = to_true_bearing(v, ref, hdg, variation(la, lo, rt) if ref == "M" and rt else None)
        if true is None:
            stats_anhead_unknown.append(r)
            continue
        r["_ANHEAD"] = str(int(math.floor(true / 22.5 + 0.5)) % 16)
    for c in firsts:                     # a combined record: the first heading given in its group
        grp = groups[id(c)][0]
        c["_ANHEAD"] = next((g["_ANHEAD"] for g in grp if g.get("_ANHEAD")), "")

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
        lat, lon = _num(r.get("PlatformLat")), _num(r.get("PlatformLon"))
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
            a = alt_at(t, _num(r.get("Altitude")))      # 0.84: Effort has an Alt column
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
            grp, how = groups.get(id(src), ([src], {}))
            vals = {f: (src.get(F.source(st, f)[1], "") or "").strip() if F.source(st, f) else ""
                    for f in F.MAPPABLE if F.MAPPABLE[f][0] == "sightings"}
            vals["ANHEAD"] = src.get("_ANHEAD", "")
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
            rec["NOTES"] = (src.get("Notes") or "").strip()         # combined: the group's notes (combine.py)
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
    """The checks of Tools → Error check (NARWC group) (and the export report): turning the data into the format."""

    def add(level, check, msg, rec=None):
        src = (rec or {}).get("_src") or {}
        kind = (rec or {}).get("_kind")
        res.issues.append(Issue(level, check, msg, {"Effort": "effort", "Sighting": "sightings"}.get(kind, ""),
                                src.get("RowID", ""), src.get("DateTime", "")))

    def t(rec):
        return f"{rec['TIME'][:2]}:{rec['TIME'][2:4]}:{rec['TIME'][4:]}"

    # 0.84: the data checks (conditions on watch, counts and calves, sightings' required values) are the NARWC
    # templates' rules (Template → Rules), run by the Error check; these are the checks of turning the data into the format
    alt_seen = False
    for rec in res.rows:
        if aerial and not rec["ALT"] and not alt_seen:
            alt_seen = True
            add("error", "Aircraft altitude", "Aircraft altitude (ALT) is blank: set the default observer altitude "
                "(Settings → General) or fill Alt on the sightings and Effort rows.", rec)
        if not rec["HEADING"] and rec["_kind"] != "Track":
            add("info", "Heading", f"{'Sighting ' + rec['SIGHTNO'] if rec['_kind'] == 'Sighting' else 'Effort row'} at {t(rec)}: "
                "no heading (no GPS course within a minute).", rec)
    # values with no code
    for (fld, val), times in sorted(res.unmapped.items()):
        res.issues.append(Issue("error", "No NARWC code", f"{fld}: “{val}” has no code in its list, so it's blank in the file "
                                f"({len(times)} record{'s' if len(times) != 1 else ''}). Give the entry a code in Template → Dropdowns, "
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
    # resight groups whose values differ
    for g in res.groups:
        res.issues.append(Issue("info", "Resights combined", f"Sighting {g['sightno']} combines {len(g['rows']) - 1} resight(s) "
                                f"({', '.join(g['rows'][1:])}): " + "; ".join(f"{k}: {v[0] or 'blank'} ({'chosen' if v[1] == 'chosen' else 'from ' + str(v[1])})" for k, v in g["chosen"].items()),
                                "sightings"))
    if res.stats.get("glare_unknown"):
        res.issues.append(Issue("info", "Glare side", f"{res.stats['glare_unknown']} record(s) have glare with no bearings (or no heading "
                                "for true or magnetic ones), so GLAREL/GLARER are blank on them."))
