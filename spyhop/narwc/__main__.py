"""python -m spyhop.narwc <survey folder> [--format pop|intermediate|line-transect] [--out folder] [--check]

The same export as Export Data → NARWC Sightings and Effort Database file, from a survey folder (<data>/<survey>/). It uses the NARWC export settings
in the survey's template copy; --format changes the format only.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import check, export, fields, report_text
from .source import load


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m spyhop.narwc", description="Export a Spyhop survey for the NARWC Sightings and Effort database.")
    ap.add_argument("folder", help="the survey folder (<data folder>/<survey>)")
    ap.add_argument("--format", choices=list(fields.FORMATS), help="the NARWC format (default: the template's setting, else the one the data suggest)")
    ap.add_argument("--out", help="where to write the zip (default: the survey's exports folder)")
    ap.add_argument("--check", action="store_true", help="check only: print the report, write nothing")
    a = ap.parse_args(argv)
    try:
        sv = load(a.folder)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    settings = dict(sv.settings.get("narwc_export") or {})
    if a.format:
        settings["format"] = a.format
    try:
        fields.clean_settings(settings)
    except ValueError as e:
        print(f"The template's NARWC export settings: {e}", file=sys.stderr)
        return 2
    if a.check:
        res = check(a.folder, settings)
        print(report_text(res), end="")
        return 1 if any(i.level == "error" for i in res.issues) else 0
    out = export(a.folder, settings)
    dest = Path(a.out) if a.out else Path(a.folder) / "exports"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / out["zip_name"]).write_bytes(out["zip"])
    res = out["result"]
    n_err = sum(1 for i in res.issues if i.level == "error")
    n_warn = sum(1 for i in res.issues if i.level == "warning")
    print(f"{dest / out['zip_name']}\n{len(res.rows)} records; {n_err} error(s), {n_warn} warning(s): "
          "see narwc_report.html in the zip.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
