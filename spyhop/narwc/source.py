"""A survey as the NARWC export reads it: the survey folder's own files (sightings, effort, track, details) and the
template copy kept with it (its lists, tables and settings). It needs no running Spyhop, so the command line
and Tools → NARWC read the same thing."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path



def parse_time(s: str) -> datetime | None:
    """An ISO 8601 time as stored (with its offset); naive times are taken as UTC."""
    s = (s or "").strip()
    if not s:
        return None
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    for cand in (s, s.replace(" ", "T", 1)):
        try:
            t = datetime.fromisoformat(cand)
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _read_csv(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return [dict(r) for r in csv.DictReader(fh) if any((v or "").strip() for v in r.values())]


@dataclass
class Survey:
    prefix: str
    folder: Path
    meta: dict                       # survey details (field → value) and the recorded system values
    sightings: list[dict]
    effort: list[dict]
    track: list[dict]
    lists: dict[str, list[dict]]     # the template copy's lists (name → rows)
    settings: dict                   # the template copy's settings (and 0.95: recorded_with)
    columns: dict[str, dict[str, dict]] = field(default_factory=dict)   # table → key → schema column
    problems: list[str] = field(default_factory=list)
    gps_alt: list = field(default_factory=list)      # 0.82: [(epoch s, metres)] from <survey>_nmea.csv, the platform's GPS altitude

    def list_of(self, tab: str, key: str) -> str | None:
        c = self.columns.get(tab, {}).get(key)
        return c.get("list") if c else None

    def label(self, tab: str, key: str) -> str:
        c = self.columns.get(tab, {}).get(key)
        return (c.get("label") or key) if c else key


def columns_of(ttext: str | None) -> dict[str, dict[str, dict]]:
    """Sightings' and Effort's columns (key → schema column; switched-off ones left out) from a tables.json text."""
    from .. import tables as T
    items = {}
    if ttext:
        try:
            items = {x["key"]: x for x in T.clean(json.loads(ttext))[0] if x.get("builtin")}
        except Exception:  # noqa: BLE001 — an odd tables.json: the default columns
            items = {}
    columns = {}
    for tab in ("sightings", "effort"):
        cols = T.builtin_schema(tab, items.get(tab) or T.builtin_default(tab))[0]
        columns[tab] = {c["key"]: c for c in cols}
    return columns


def find_prefix(folder: Path) -> str:
    """The survey's name: from its <name>_metadata.csv (else the folder's name)."""
    for p in sorted(folder.glob("*_metadata.csv")):
        return p.name[: -len("_metadata.csv")]
    return folder.name


def load(folder: Path | str, prefix: str | None = None) -> Survey:
    """Read a survey folder (<data>/<survey>/)."""
    from .. import tables as T, templates
    folder = Path(folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There's no survey folder at {folder}.")
    prefix = prefix or find_prefix(folder)
    f = lambda kind, ext="csv": folder / f"{prefix}_{kind}.{ext}"   # noqa: E731
    if not f("metadata").is_file() and not f("effort").is_file():
        raise FileNotFoundError(f"{folder} doesn't look like a Spyhop survey folder (no {prefix}_metadata.csv).")
    meta = {r.get("field", ""): r.get("value", "") or "" for r in _read_csv(f("metadata"))}
    problems = []
    lists, settings, ttext = {}, {}, None
    zp = f("template", "zip")
    if zp.is_file():
        try:
            t = templates.read_template(templates.unzip(zp.read_bytes()))
            for name, text in t["csv"].items():
                if name.endswith(".csv"):
                    lists[name[:-4]] = [dict(r) for r in csv.DictReader(io.StringIO(text))]
                elif name == "tables.json":
                    ttext = text
            settings = dict(((t.get("settings") or {}).get("settings")) or {})
            # 0.95: the computer's settings the export needs, as they were at the survey's Start
            raw = json.loads(templates.unzip(zp.read_bytes()).get("spyhop-config.json") or b"{}")
            settings.update(raw.get("recorded_with") or {})
        except Exception as e:  # noqa: BLE001 — reported, the export carries on with the defaults
            problems.append(f"The survey's template copy ({zp.name}) couldn't be read: {e}. The default lists were used.")
    else:
        problems.append(f"The survey has no template copy ({zp.name}); the default lists were used.")
    if not lists:
        from ..config import DEFAULT_LISTS
        lists = {n: [dict(zip(h, r)) for r in rows] for n, (h, rows) in DEFAULT_LISTS.items()}
    for x in T.load_lists(ttext):                   # the team's own lists (0.73)
        lists.setdefault(x["key"], [dict(e) for e in x.get("rows") or []])
    columns = columns_of(ttext)
    gps_alt = []                                    # 0.82: the platform's GPS altitude (primary input first)
    for r in _read_csv(f("nmea")):
        if r.get("Key") != "gps_alt" or (r.get("Role") or "primary") in ("other", "external"):
            continue
        t = parse_time(r.get("DateTime", ""))
        try:
            v = float(r.get("Value", ""))
        except ValueError:
            continue
        if t is not None:
            gps_alt.append((t.timestamp(), v, (r.get("Role") or "primary") == "primary"))
    if any(p for _, _, p in gps_alt):
        gps_alt = [x for x in gps_alt if x[2]]
    gps_alt.sort()
    return Survey(gps_alt=[(t, v) for t, v, _ in gps_alt], prefix=prefix, folder=folder, meta=meta, sightings=_read_csv(f("sightings")), effort=_read_csv(f("effort")),
                  track=_read_csv(f("track")), lists=lists, settings=settings, columns=columns, problems=problems)
