"""Export a survey for the North Atlantic Right Whale Consortium's Sightings and Effort database.

Hidden unless switched on (Settings → Export tools) or the template carries NARWC export settings. Reads the
survey folder's own files, so Export Data (NARWC Sightings and Effort Database file) and the command line (python -m spyhop.narwc) give the same file.

    from spyhop import narwc
    res = narwc.check(folder)                  # the records and the issues, nothing written
    out = narwc.export(folder)                 # {"zip_name", "zip", "csv_name", "result"}

The Consortium's cover sheet is not made here: the field team writes it (with the day's summary).
"""
from __future__ import annotations

import csv
import html
import io
import zipfile
from datetime import datetime, timezone

from . import fields
from .convert import Issue, Result, build
from .source import Survey, load, parse_time

__all__ = ["check", "export", "load", "build", "to_csv", "report_text", "report_html", "survey_details", "Survey", "Result",
           "Issue", "fields"]

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def check(folder, settings: dict | None = None, prefix: str | None = None, combine: dict | None = None) -> Result:
    """combine (0.89): the resight combining rules in force (Tools → Resights), else the survey's template copy's."""
    sv = load(folder, prefix)
    if combine is not None:
        sv.settings["resight_combine"] = combine
    return build(sv, settings)


def to_csv(res: Result) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(res.header)
    for r in res.rows:
        w.writerow([r.get(k, "") for k in res.header])
    return buf.getvalue()


def _version() -> str:
    from .. import __version__
    return __version__


def _first_day(res: Result) -> datetime | None:
    for r in res.rows:
        t = parse_time(r["_src"].get("DateTime", ""))
        if t:
            return t.astimezone(timezone.utc)
    return None


def file_stem(res: Result) -> str:
    """<survey>_narwc_<format> (the database's own codes and file names are given at submission, outside Spyhop)."""
    return f"{res.survey.prefix}_narwc_{res.format}"


def conversions(res: Result) -> list[str]:
    st, s = res.settings, res.stats
    out = [f"Track fixes: {s['fixes']} of {s['track_points']} track points kept (the first in each {st['fix_interval']}-second "
           "block of the clock, none in the second of an Effort row or sighting).",
           f"Effort rows: {s['effort']}; sightings: {s['sightings']}"
           + (f" ({s['resights']} resight row(s) combined into their first sighting)." if s["resights"] else "."),
           "Times are UTC; positions are decimal degrees to 5 places (west and south negative).",
           "Labels were swapped for the codes in the survey's template copy (Template → Dropdowns, Code column)."]
    if s["heading_360"]:
        out.append(f"Headings of 360° written as 0 ({s['heading_360']} record(s)).")
    if s.get("idrel_9"):
        out.append(f"{s['idrel_9']} vessel, gear, debris or human-activity sighting(s) had an ID reliability recorded; IDREL is 9 for them, as the guide asks.")
    if s["half_sea_states"]:
        out.append(f"{s['half_sea_states']} record(s) had a half sea state; BEAUFORT is its entry's code (or the value rounded half up).")
    if res.dropped:
        out.append("Behaviors with no NARWC code were left out: " + ", ".join(f"{k} ({len(v)})" for k, v in sorted(res.dropped.items())) + ".")
    if res.format == "pop":
        out.append("Off watch: LEGSTAGE " + ("0" if st["offwatch"] == "0" else "blank") + ". Begin and end of a watch are their own records.")
    return out


def survey_details(res: Result) -> dict:
    """What the cover sheet asks for that the survey already knows (listed in the report; the sheet is the team's)."""
    sv = res.survey
    m = sv.meta
    d = _first_day(res)
    aerial = (m.get("platform_type") or "").strip() == "Aerial"
    return {
        "file_name": file_stem(res),
        "data_type": "aerial survey" if aerial else "shipboard survey",
        "date": f"{d.day} {MONTHS[d.month - 1]} {d.year}" if d else "",
        "platform": m.get("platform_name", ""),
        "contact": m.get("chief_scientist", ""), "email": m.get("chief_scientist_email", ""),
        # 0.87: the written summary of the survey (Survey → Current → Survey notes); 0.78–0.86 also gave the altitude unit
        "summary": " ".join(str(m.get("survey_notes") or "").split()),
    }


DETAILS = (("file_name", "File name"), ("data_type", "Data type"), ("date", "Date (UTC)"),
           ("platform", "Platform"), ("contact", "Contact"), ("email", "Email"), ("summary", "Summary"))
NO_SUMMARY = "(blank: write one in Survey → Current → Survey notes)"
SENDING = ("Fill in the Consortium's data submission cover sheet, with the summary above (from the survey notes), and send it "
           "with the CSV file to the data manager of the NARWC Sightings and Effort database, hosted by the New England "
           "Aquarium, with the codes the database has given your team (platform, data source and ID source). Headings are true and times UTC. See the Consortium's website for the current contact.")


def _issue_line(i: Issue) -> str:
    where = f" [{i.tab} row {i.row_id}]" if i.tab and i.row_id else ""
    return f"{i.level.upper()}: {i.check}: {i.message}{where}"


def report_text(res: Result, csv_name: str = "") -> str:
    sv = res.survey
    ci = survey_details(res)
    lines = [f"NARWC export report: {sv.prefix}", "",
             *([f"File: {csv_name}"] if csv_name else []),
             f"Format: {fields.FORMATS[res.format]}", *([f"Why: {res.format_reason}"] if res.format_reason else []),
             f"Spyhop: {_version()}", f"Template: {sv.meta.get('template_identity') or '(no name)'}",
             f"Records: {len(res.rows)}", ""]
    lines.append("For the cover sheet")
    import textwrap
    for k, lab in DETAILS:
        v = ci.get(k) or (NO_SUMMARY if k == "summary" else "(blank)")
        lines += textwrap.wrap(f"{lab}: {v}", 100, initial_indent="  ", subsequent_indent="    ")
    lines += ["", "Conversions"] + [f"  {c}" for c in conversions(res)]
    if res.unmapped:
        lines += ["", "Values with no code"]
        for (fld, val), times in sorted(res.unmapped.items()):
            lines.append(f"  {fld}: {val} ({len(times)})")
    if res.groups:
        lines += ["", "Resights combined"]
        for g in res.groups:
            lines.append(f"  Sighting {g['sightno']} with {', '.join(g['rows'][1:])}")
            for k, (v, frm, why) in g["chosen"].items():
                lines.append(f"    {k}: {v or 'blank'} ({why})" if frm == "chosen" else f"    {k}: {v or 'blank'} (from {frm}: {why})")
    lines += ["", "Check"]
    lines += [f"  {_issue_line(i)}" for i in res.issues] or ["  No problems found."]
    lines += ["", "Sending it"] + ["  " + x for x in textwrap.wrap(SENDING, 100)]
    return "\n".join(lines) + "\n"


def report_html(res: Result, csv_name: str = "") -> str:
    e = html.escape
    sv = res.survey
    ci = survey_details(res)
    lev = {"error": "#b00020", "warning": "#a15c00", "info": "#555"}
    parts = ["<!DOCTYPE html><html><head><meta charset='utf-8'><title>NARWC export report: " + e(sv.prefix) + "</title>"
             "<style>body{font:14px/1.45 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}"
             "table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.25rem .5rem;text-align:left;vertical-align:top}"
             "h2{margin-top:1.6rem}.lev{font-weight:600}</style></head><body>",
             f"<h1>NARWC export report: {e(sv.prefix)}</h1><table>"]
    for k, v in (("File", csv_name), ("Format", fields.FORMATS[res.format]), ("Why", res.format_reason),
                 ("Spyhop", _version()), ("Template", sv.meta.get("template_identity") or "(no name)"), ("Records", str(len(res.rows)))):
        parts.append(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>")
    parts.append("</table><h2>For the cover sheet</h2><table>")
    for k, lab in DETAILS:
        parts.append(f"<tr><th>{lab}</th><td>{e(ci.get(k) or (NO_SUMMARY if k == 'summary' else '(blank)'))}</td></tr>")
    parts.append("</table><h2>Conversions</h2><ul>" + "".join(f"<li>{e(c)}</li>" for c in conversions(res)) + "</ul>")
    if res.unmapped:
        parts.append("<h2>Values with no code</h2><table><tr><th>Field</th><th>Value</th><th>Records</th></tr>")
        for (fld, val), times in sorted(res.unmapped.items()):
            parts.append(f"<tr><td>{e(fld)}</td><td>{e(val)}</td><td>{len(times)}</td></tr>")
        parts.append("</table>")
    if res.groups:
        parts.append("<h2>Resights combined</h2><table><tr><th>Sighting</th><th>Resights</th><th>Values used</th></tr>")
        for g in res.groups:
            vals = "<br>".join(f"{e(k)}: {e(v or 'blank')} <small>({e(why) if frm == 'chosen' else 'from ' + e(frm) + ': ' + e(why)})</small>" for k, (v, frm, why) in g["chosen"].items())
            parts.append(f"<tr><td>{e(g['sightno'])}</td><td>{e(', '.join(g['rows'][1:]))}</td><td>{vals}</td></tr>")
        parts.append("</table>")
    parts.append("<h2>Check</h2>")
    if res.issues:
        parts.append("<table><tr><th>Level</th><th>Check</th><th>Problem</th><th>Row</th></tr>")
        for i in res.issues:
            parts.append(f"<tr><td class='lev' style='color:{lev[i.level]}'>{e(i.level)}</td><td>{e(i.check)}</td><td>{e(i.message)}</td>"
                         f"<td>{e(i.tab + ' ' + i.row_id if i.row_id else '')}</td></tr>")
        parts.append("</table>")
    else:
        parts.append("<p>No problems found.</p>")
    parts.append(f"<h2>Sending it</h2><p>{e(SENDING)}</p></body></html>")
    return "".join(parts)


def export(folder, settings: dict | None = None, prefix: str | None = None, when: datetime | None = None,
           combine: dict | None = None) -> dict:
    """The NARWC CSV and its report (HTML and text), zipped."""
    res = check(folder, settings, prefix, combine)
    csv_name = f"{file_stem(res)}.csv"
    stamp = (when or datetime.now()).strftime("%Y%m%d_%H%M%S")
    zip_name = f"{res.survey.prefix}_narwc_{res.format}_{stamp}.zip"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(csv_name, to_csv(res))
        z.writestr("narwc_report.html", report_html(res, csv_name))
        z.writestr("narwc_report.txt", report_text(res, csv_name))
    return {"zip_name": zip_name, "zip": buf.getvalue(), "csv_name": csv_name, "result": res}
