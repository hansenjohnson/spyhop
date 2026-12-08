"""The template check: can this template still produce a NARWC file? Checked without data, from the template's
columns, dropdown lists and NARWC export settings: when Survey → Tables or Dropdowns is saved, at Start New Survey
and in Tools → NARWC → Template. It warns, never blocks. Problems in the data are the Error check's NARWC group.
"""
from __future__ import annotations

from . import fields as F
from .codes import VALID
from .convert import norm_code

NUMBER_TYPES = {"int", "float", "seq"}
# the field a list's codes are checked against (BEHAV's list, GLAREL/GLARER's)
CODE_FIELD = {"BEHAV": "BEHAV", "GLARE": "GLARE"}
REQUIRED_MAPPED = {   # mappable fields every file of the format needs a column for
    "pop": ("SIGHTNO", "SPECCODE", "IDREL", "NUMBER", "CONFIDNC", "PHOTOS", "BEAUFORT", "VISIBLTY", "CLOUD"),
    "intermediate": ("SIGHTNO", "SPECCODE", "IDREL", "NUMBER", "CONFIDNC", "PHOTOS", "BEAUFORT", "VISIBLTY", "CLOUD", "LEGNO"),
    "line-transect": ("SIGHTNO", "SPECCODE", "IDREL", "NUMBER", "CONFIDNC", "PHOTOS", "BEAUFORT", "VISIBLTY", "CLOUD", "LEGNO"),
}
TABLE_LABEL = {"sightings": "Sightings", "effort": "Effort"}


def _finding(level: str, message: str, field: str = "", fix: str = "") -> dict:
    return {"level": level, "field": field, "message": message, "fix": fix}


def check(lists: dict, columns: dict, settings: dict | None, platform_type: str = "", observer_alt: str = "",
          all_columns: dict | None = None) -> list[dict]:
    """Findings (level error/warning/info, field, message, fix) for a template.
    lists: list name → rows; columns: table → key → schema column (switched on); settings: narwc_export (None: the
    defaults); all_columns: every column the template defines, switched off ones too (to say "switch it on")."""
    out = []
    try:
        st = F.clean_settings(settings or {})
    except ValueError as e:
        return [_finding("error", f"The NARWC export settings can't be read: {e}", fix="Set them again in Tools → NARWC.")]
    fmt = st["format"]
    auto = fmt == "auto"                 # 0.88: the format chosen at export: what any of the three needs
    if auto:
        fmt = "intermediate"             # every mappable field, but only what all three require
    name = "NARWC" if auto else F.FORMATS[fmt].split(" (")[0]
    req = set(REQUIRED_MAPPED["pop" if auto else fmt])
    for fld in F.MAPPABLE_FOR[fmt]:
        tab, default, label, kind = F.MAPPABLE[fld]
        src = F.source(st, fld)
        where = f"{fld} ({label.split(' (')[0]})"
        if src is None:
            if fld in req:
                out.append(_finding("error", f"{where} isn't mapped to a column, so it would be blank in every {name} file.", fld,
                                    "Map it in Tools → NARWC → Field mapping."))
            continue
        col = columns.get(src[0], {}).get(src[1])
        if col is None:
            off = (all_columns or {}).get(src[0], {}).get(src[1])
            level = "error" if fld in req else "warning"
            if off is not None:
                out.append(_finding(level, f"{where} comes from {TABLE_LABEL[src[0]]} → {src[1]}, which is switched off.", fld,
                                    f"Switch {src[1]} on in Survey → Tables, or map {fld} to another column."))
            else:
                out.append(_finding(level, f"{where} comes from {TABLE_LABEL[src[0]]} → {src[1]}, which isn't in the template "
                                    "(removed, or its key renamed).", fld,
                                    f"Add the column back in Survey → Tables, or map {fld} to another column in Tools → NARWC."))
            continue
        # the column's type fits the field
        lst = col.get("list")
        if kind in ("code", "split", "glare"):
            if not lst or lst not in lists:
                out.append(_finding("error" if fld in req else "warning",
                                    f"{where} needs a dropdown with codes, but {src[1]} has no dropdown list.", fld,
                                    f"Map {fld} to a dropdown column."))
                continue
            out += _list_codes(fld, lst, lists[lst])
        elif kind == "value":
            if lst and lst in lists:
                bad = [r.get("name", "") for r in lists[lst] if r.get("name") != "Other" and _num(r.get("value")) is None
                       and _num(r.get("name")) is None]
                if bad:
                    out.append(_finding("error", f"{where}: {len(bad)} entr{'y' if len(bad) == 1 else 'ies'} of the {lst} list "
                                        f"{'has' if len(bad) == 1 else 'have'} no number in nautical miles ({_few(bad)}).", fld,
                                        f"Give each entry a Value in Survey → Dropdowns → {lst}."))
            elif col.get("type") not in NUMBER_TYPES:
                out.append(_finding("error", f"{where} needs numbers (nautical miles), but {src[1]} is a {col.get('type')} column.", fld))
        elif kind == "number":
            if col.get("type") not in NUMBER_TYPES and not lst:
                out.append(_finding("warning", f"{where} needs numbers, but {src[1]} is a {col.get('type')} column: "
                                    "anything that isn't a number is left blank.", fld))
        elif kind == "heading":                          # 0.78: a bearing in degrees, with AnHeadRef
            if col.get("type") not in NUMBER_TYPES:
                out.append(_finding("warning", f"{where} needs a bearing in degrees, but {src[1]} is a {col.get('type')} column.", fld))
        elif kind == "position" and col.get("type") not in ("lat", "lon", "float"):
            out.append(_finding("error", f"{where} needs a latitude or longitude column.", fld))
    # the effort list: every entry has a leg; the formats with survey lines need one
    eff = lists.get("effort") or []
    no_leg = [r.get("name", "") for r in eff if (r.get("code") or "").strip() not in F.LEG_OF_CODE]
    if no_leg:
        out.append(_finding("error", f"Effort entr{'y' if len(no_leg) == 1 else 'ies'} without a NARWC leg code ({_few(no_leg)}): "
                            "their rows would be exported as off watch.", "LEGSTAGE",
                            "Set the Code in Survey → Dropdowns → Effort: 0 off watch, 1 transit, 2 survey line, 3 cross-leg or 4 circling."))
    # 0.81: codes are written in, so the Status may not match the leg
    odd = [r.get("name", "") for r in eff if (r.get("code") or "").strip() in F.LEG_OF_CODE
           and (r.get("status") == "off") != ((r.get("code") or "").strip() == "0") and r.get("status") in ("on", "off")]
    if odd:
        out.append(_finding("warning", f"Effort entr{'y' if len(odd) == 1 else 'ies'} whose Status doesn't match the leg code ({_few(odd)}): "
                            "the export goes by the code (0 off watch, 1–4 on watch), the map and Summary by the Status.", "LEGSTAGE",
                            "Make them agree in Survey → Dropdowns → Effort."))
    legs = {F.LEG_OF_CODE.get((r.get("code") or "").strip(), "") for r in eff} & set(F.LEGS)
    if not legs - {"off watch"}:
        out.append(_finding("error", "No Effort entry puts observers on watch (a code other than 0).", "LEGSTAGE",
                            "Set the Code of the on-watch entries in Survey → Dropdowns → Effort."))
    if auto and "survey line" not in legs:
        out.append(_finding("info", "No Effort entry is a survey line (Code 2), so every survey is exported in the POP format.", "LEGTYPE"))
    elif fmt != "pop" and "survey line" not in legs:
        out.append(_finding("error", f"No Effort entry is a survey line, which the {name} format is built on.", "LEGTYPE",
                            "Give an entry (e.g. TRANSECT) the Code 2 (survey line)."))
    if fmt != "pop" and "circling" not in legs:
        out.append(_finding("info", "No Effort entry is circling, so a survey line can't be broken off and resumed.", "LEGSTAGE"))
    # the survey's platform (at Start New Survey)
    if platform_type == "Aerial":
        alt = F.source(st, "ALT")
        if not str(observer_alt or "").strip() and not (alt and alt[1] in columns.get(alt[0], {})):
            out.append(_finding("error", "An aircraft needs ALT: set the default observer altitude (Settings → General) or "
                                "keep an Altitude column on Sightings.", "ALT"))
    elif platform_type == "Other":
        out.append(_finding("warning", "The platform type is Other: the export treats it as a ship (LEGTYPE 5 in POP).", "LEGTYPE"))
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(out, key=lambda f: order[f["level"]])


def _list_codes(fld: str, lst: str, rows: list[dict]) -> list[dict]:
    out = []
    valid = VALID.get(CODE_FIELD.get(fld, fld))
    nocode = [r.get("name", "") for r in rows if r.get("name") != "Other" and not (r.get("code") or "").strip()]
    if nocode:
        out.append(_finding("error", f"{fld}: {len(nocode)} entr{'y' if len(nocode) == 1 else 'ies'} of the {lst} list "
                            f"{'has' if len(nocode) == 1 else 'have'} no code ({_few(nocode)}): they'd be blank in the file.", fld,
                            f"Give them a code in Survey → Dropdowns → {lst}."))
    if valid:
        bad = [f"{r.get('name')} ({r.get('code')})" for r in rows if (r.get("code") or "").strip()
               and norm_code(r["code"]) not in valid]
        if bad:
            out.append(_finding("warning", f"{fld}: {len(bad)} code{'s' if len(bad) != 1 else ''} in the {lst} list "
                                f"{'aren’t' if len(bad) != 1 else 'isn’t'} in the NARWC guide ({_few(bad)}).", fld,
                                f"Check the codes in Survey → Dropdowns → {lst}."))
    return out


def _few(names: list[str], n: int = 4) -> str:
    return ", ".join(names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


def _num(v):
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def check_config(cfg, platform_type: str = "") -> list[dict]:
    """The current template (Spyhop's own Config)."""
    from .source import columns_of
    from .. import tables as T
    ttext = cfg.tables_text()
    cols = columns_of(ttext)
    every = {}
    for tab in ("sightings", "effort"):
        import json
        items = {}
        try:
            items = {x["key"]: x for x in T.clean(json.loads(ttext))[0] if x.get("builtin")} if ttext else {}
        except Exception:  # noqa: BLE001
            items = {}
        item = items.get(tab) or T.builtin_default(tab)
        every[tab] = {c["key"]: c for c in (item.get("columns") or [])}
    return check(cfg.lists, cols, cfg.settings.get("narwc_export"), platform_type,
                 cfg.settings.get("observer_altitude", ""), every)


def summary(findings: list[dict], fmt_name: str) -> str:
    """One line for a banner: "This template no longer covers NARWC POP: …" (errors only), or ""."""
    errs = [f for f in findings if f["level"] == "error"]
    if not errs:
        return ""
    first = errs[0]["message"]
    more = f" (and {len(errs) - 1} more)" if len(errs) > 1 else ""
    return f"This template no longer covers NARWC {fmt_name}: {first}{more} See Tools → NARWC → Template."
