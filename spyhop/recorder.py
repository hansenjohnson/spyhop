"""Spyhop's core: ties config, tables, the track and the live vessel state together.

All edits come through here so values are parsed and validated in one place,
and computed fields (sighting position) stay in step.
"""
from __future__ import annotations

import bisect
import csv
import glob
import io
import json
import logging
import os
import math
import re
import time
import zipfile
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape as xml_escape, unescape as xml_unescape
from pathlib import Path

from . import __version__, fill, geo, resights, reticle, schema, tzguess, voice_parse
from .clock import zone_abbr
from .config import Config
from .nmea import NmeaDecoder, RawLog, VesselState
import uuid

from . import store
from .store import Table, Track, WriteError, atomic_write_csv, safe_name

log = logging.getLogger(__name__)


class ValueErrorMsg(ValueError):
    pass


def parse_time(s: str) -> datetime | None:
    """Read a stored time leniently: ISO 8601 with or without a zone, a trailing Z, or a space
    instead of the T (e.g. after editing a CSV in Excel). Times with no zone are taken as local."""
    s = (s or "").strip()
    if not s:
        return None
    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"
    for cand in (s, s.replace(" ", "T", 1)):
        try:
            t = datetime.fromisoformat(cand)
            return t if t.tzinfo else t.astimezone()
        except ValueError:
            continue
    for fmt in ("%m/%d/%Y %H:%M:%S", "%m/%d/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).astimezone()
        except ValueError:
            continue
    return None


def _pdf_bytes(page: str, wait_ms: int = 3000) -> bytes:
    """A page printed to PDF by headless Chrome / Edge (see browser.py)."""
    import tempfile
    from .browser import html_to_pdf, PdfError
    with tempfile.TemporaryDirectory() as tmp:
        try:
            p = html_to_pdf(page, Path(tmp) / "page.pdf", wait_ms)
        except PdfError as e:
            raise ValueErrorMsg(str(e))
        return p.read_bytes()


class DerivedEvents:
    """0.68: the Events tab: every row of the tables whose rows are events (schema.event_tabs()), read-only,
    in time order. RowID "<table>:<RowID>"; EventNo the row's number in its table (0.90: no prefix);
    EventType the table's own type, or the row's (Events). Looks like a store.Table to readers."""

    path = None
    notice = None
    dirty = False

    def __init__(self, rec):
        self.rec = rec
        self.undo_stack: list = []
        self.redo_stack: list = []

    @property
    def header(self) -> list[str]:
        return [c["key"] for c in schema.TABS["events"]["columns"]]

    @property
    def rows(self) -> list[dict]:
        out = []
        pulled = [c["key"] for c in schema.TABS["events"]["columns"] if c.get("pulled")]     # 0.70.3
        for k in schema.event_tabs():
            t = self.rec.tables.get(k)
            if t is None:
                continue
            spec = schema.TABS[k]
            ecol, etype = spec.get("event_column"), spec.get("event_type")
            mp = spec.get("map")            # 0.92: on the map or not (no Map column: not on the map)
            pre = spec.get("prefix", "")    # 0.93: D3
            for r in t.rows:
                n = r.get(spec["seq"], "")
                out.append({"RowID": f"{k}:{r['RowID']}", "EventNo": f"{pre}{n}" if n else "",
                            "Map": (r.get("Map") or mp.get("default", "1")) if mp else "0",
                            "DateTime": r.get("DateTime", ""), "PlatformLat": r.get("PlatformLat", ""), "PlatformLon": r.get("PlatformLon", ""),
                            "EventType": r.get(ecol, "") if ecol else etype, "ID": r.get("ID", ""), "Table": spec["title"],
                            "Notes": r.get("Notes", ""), "SrcTab": k, "SrcRowID": r["RowID"], **{p: r.get(p, "") for p in pulled}})

        def when(r):
            try:
                return datetime.fromisoformat(r["DateTime"]).timestamp()
            except (TypeError, ValueError):
                return float("inf")
        out.sort(key=when)
        return out

    def get(self, row_id: str) -> dict:
        for r in self.rows:
            if r["RowID"] == row_id:
                return r
        raise KeyError(row_id)

    def save(self):
        pass

    def next_seq(self, _key) -> int:
        return 1

    def clear(self):
        pass


def merge_records(effort: list[dict], sightings: list[dict], events: list[dict], pts: list[dict],
                  m_eff: list[str], m_sig: list[str], meta_cols: list[tuple[str, str]] = ()) -> list[dict]:
    """The merged CSV's records (Recorder.merged_rows), from the tables' rows and the track points: one record
    per row and point, in time order (ties: Effort, Sighting, Event, Track; then the tables' order), each
    carrying the effort and conditions in force (the latest Effort row at or before it). "_src" is the row or
    point a record came from (0.76: the NARWC export reads it; merged_rows drops it)."""
    when = lambda r: parse_time(r.get("DateTime", ""))  # noqa: E731
    recs = []   # (time, kind order, original order, record type, row)
    for i, r in enumerate(effort):
        recs.append((when(r), 0, i, "Effort", r))
    for i, r in enumerate(sightings):
        recs.append((when(r), 1, i, "Sighting", r))
    for i, r in enumerate(events):
        recs.append((when(r), 2, i, "Event", r))
    for i, p in enumerate(pts):
        recs.append((when(p), 3, i, "Track", p))
    far = datetime.max.replace(tzinfo=timezone.utc)
    recs.sort(key=lambda x: (x[0] or far, x[1], x[2]))
    state = {k: "" for k in m_eff}
    state["Effort"] = "no effort row yet"
    out = []
    for t, _, _, kind, r in recs:
        row = dict(meta_cols)
        row.update(Record=kind, DateTime=r.get("DateTime", ""), Notes=r.get("Notes", ""))
        if kind == "Track":
            row.update(state)
            row.update(PlatformLat=r.get("PlatformLat", ""), PlatformLon=r.get("PlatformLon", ""), SOG=r.get("SOG", ""), COG=r.get("COG", ""),
                       Effort=r.get("Effort", ""), Notes="")
        elif kind == "Effort":
            if t is not None:
                state = {k: r.get(k, "") for k in m_eff}
            row.update(PlatformLat=r.get("PlatformLat", ""), PlatformLon=r.get("PlatformLon", ""), **{k: r.get(k, "") for k in m_eff})
        else:
            row.update(state)
            if kind == "Sighting":
                row.update(PlatformLat=r.get("PlatformLat", ""), PlatformLon=r.get("PlatformLon", ""),
                           **{k: r.get(k, "") for k in m_sig})
            else:
                row.update(PlatformLat=r.get("PlatformLat", ""), PlatformLon=r.get("PlatformLon", ""), EventNo=r.get("EventNo", ""),
                           EventType=r.get("EventType", ""), EventID=r.get("ID", ""), EventTable=r.get("Table", ""))
        row["_src"] = r
        out.append(row)
    return out



MERGED_META_SKIP = {"survey_notes", "platform_lat", "platform_lon"}     # 0.88: not in the merged CSV

NO_NA_TYPES = ("seq", "bool", "link", "links", "datetime", "hidden", "derived")   # 0.94: where NA isn't allowed
NO_NA_KEYS = {"Effort", "ResightOf", "RowID"}

class Recorder:
    def __init__(self, root: Path):
        self.cfg = Config(root)
        self.state = VesselState()
        self.decoder = NmeaDecoder(self.state)
        self.station = None                             # 0.48: (lat, lon) of a Stationary survey's station
        from .clock import ClockWatch
        self.clock = ClockWatch()                       # 0.48: the computer's clock against the GPS
        self.listeners: list = []
        self.notices: list[str] = list(self.cfg.notices)
        self.tables: dict[str, Table] = {}
        self.track: Track | None = None
        self.survey: dict | None = None
        self.pending_resume: str | None = None
        self._last_track_t = 0.0
        self._platform_cache, self._platform_cache_t = "", 0.0     # platform type, for the tracker
        self.rawlog: RawLog | None = None
        from .checklists import Runs
        self.checks = Runs(self)                        # 0.118: checklists gone through
        # 0.45: the trackline is recorded whenever the open survey is active, and only then (no setting)
        if self.cfg.settings.get("tracking_enabled"):
            self.cfg.save_settings({"tracking_enabled": False})
        self._open_tables()
        cur = self.cfg.current_survey()
        if cur and self._survey_exists(cur["prefix"]):
            self._activate(cur["prefix"], meta=cur)
            if self.survey_active():
                # Spyhop was closed (or crashed) with this survey still running: it carries on recording,
                # and the window says so (Continue, or Close the survey)
                self.pending_resume = self.survey["prefix"]
                self._set_tracking(True)
        elif cur:
            self.cfg.set_current_survey(None)

    # -- events ------------------------------------------------------------
    def emit(self, msg: dict):
        for fn in list(self.listeners):
            try:
                fn(msg)
            except Exception:  # noqa: BLE001 — a broken listener mustn't stop the edit; it's logged
                log.exception("sending a %s message failed", msg.get("type"))

    def emit_tab(self, tab: str):
        t = self.tables[tab]
        if tab in schema.voice_tabs() and tab in self.tables:
            self.voice_links()
        if "images" in self.tables and self.survey is not None:     # 0.101: the files and links follow the tables
            from . import images as _images
            if tab == "images":
                _images.sync_files(self)
                _images.sync_links(self, emit=False)
            elif tab in schema.row_tabs():
                _images.sync_links(self)
        if schema.is_custom(tab):                                   # 0.65
            self.derive_columns(tab)
        for k in schema.CUSTOM:                                     # 0.102: tables copying from this one's rows
            if k != tab and k in self.tables and any(
                    (c.get("derive") or {}).get("from_link") and (schema.column(k, c["derive"]["from_link"][0]) or {}).get("target", "sightings") == tab
                    for c in schema.TABS[k]["columns"]):
                if self.derive_columns(k):
                    self._emit_rows(k)
        self.emit({"type": "tab", "tab": tab, "rows": t.rows,
                   "can_undo": bool(t.undo_stack), "can_redo": bool(t.redo_stack)})
        if tab in schema.event_tabs():                              # 0.68: Events is made from these
            self._emit_rows("events")
        try:
            self.checks.watch(tab)                                  # 0.118: checklists shown by rows
        except Exception:  # noqa: BLE001 — never stops an edit
            log.exception("checking the checklists' triggers failed")

    def _emit_rows(self, tab: str):
        t = self.tables[tab]
        self.emit({"type": "tab", "tab": tab, "rows": t.rows,
                   "can_undo": bool(t.undo_stack), "can_redo": bool(t.redo_stack)})

    # -- time ----------------------------------------------------------------
    def tz(self):
        """Survey clock (Settings → General → Clock): the computer's local time zone, UTC, a fixed UTC
        offset, or the zone guessed from the platform's position."""
        v = self.cfg.settings.get("timezone") or "local"
        if v == "UTC":
            return timezone.utc
        if v == "auto":
            name = self.clock_zone()
            z = tzguess.tzinfo_for(name) if name else None
            if z is not None:
                return z
        elif v.startswith("UTC"):
            z = tzguess.parse_offset(v)
            if z is not None:
                return z
        return datetime.now().astimezone().tzinfo

    def clock_zone(self) -> str | None:
        """The IANA zone for the platform's position (cached; remembered between sessions)."""
        if not hasattr(self, "_zone_guess"):
            self._zone_guess = tzguess.ZoneGuess()
            self._zone_guess.name = self.cfg.settings.get("clock_zone_last") or None
        st = self.state
        name = self._zone_guess.update(st.lat, st.lon) if getattr(st, "lat", None) is not None else self._zone_guess.name
        if name and name != self.cfg.settings.get("clock_zone_last"):
            self.cfg.settings["clock_zone_last"] = name
            try:
                self.cfg.save_settings()
            except OSError:
                pass
        return name

    def clock_info(self) -> dict:
        """What the clock is, for the window: {setting, zone (IANA name or offset), how, abbr, offset_min}."""
        v = self.cfg.settings.get("timezone") or "local"
        now = self.now()
        info = {"setting": v, "zone": None, "how": "", "offset_min": int(now.utcoffset().total_seconds() // 60),
                "abbr": zone_abbr(now)}
        if v == "auto":
            info["zone"] = self.clock_zone()
            info["how"] = self._zone_guess.how if getattr(self, "_zone_guess", None) and self._zone_guess.how else \
                ("last known position" if info["zone"] else "no position yet: the computer's clock")
            if info["zone"] and tzguess.tzinfo_for(info["zone"]) is None:
                info["zone"] = None             # not in this computer's zone database
        return info

    def now(self) -> datetime:
        return datetime.now(self.tz()).replace(microsecond=0)

    # -- surveys -------------------------------------------------------------
    SURVEY_FILES = ("sightings", "effort", "track")       # 0.68: no events.csv (Events is made from the tables)
    NO_SURVEY = "No survey is open. Start a new survey or open one in the Survey tab."

    def _make_survey(self, name: str) -> dict:
        return {"name": name, "prefix": safe_name(name),
                "started": datetime.now().astimezone().isoformat(timespec="seconds"),
                "auto_tracking_done": True}

    def _file(self, prefix: str, kind: str, ext: str = "csv") -> Path:
        """A survey's file: <data folder>/<survey>/<survey>_<kind>.<ext> (one folder per survey, 0.36)."""
        return self.cfg.survey_dir(prefix) / f"{prefix}_{kind}.{ext}"

    def _path(self, tab: str) -> Path | None:
        if tab == "marks":
            return self.cfg.waypoints_path
        if self.survey is None:
            return None
        return self._file(self.survey["prefix"], schema.TABS[tab].get("file") or tab)


    # -- raw NMEA log --------------------------------------------------------
    def template_waypoints(self, rows: list[dict], remove_ids: list[str] = ()) -> list[str]:
        """Waypoints from a template: add these rows (no undo entry, as they didn't come from typing), and
        remove the ones with these RowIDs (restoring a backup). Returns the new rows' RowIDs."""
        t = self.tables["marks"]
        if not rows and not remove_ids:
            return []
        gone = set(remove_ids or ())
        if gone:
            t.rows = [r for r in t.rows if r["RowID"] not in gone]
        ids = []
        for r in rows:
            row = {k: str(r.get(k, "") or "") for k in t.header}
            row["RowID"] = uuid.uuid4().hex[:12]
            t.rows.append(row)
            ids.append(row["RowID"])
        t.undo_stack.clear()
        t.redo_stack.clear()
        t.save()
        self.emit_tab("marks")
        return ids

    def set_raw_logging(self, enabled: bool | None = None, timestamps: bool | None = None):
        upd = {}
        if enabled is not None:
            upd["nmea_log_enabled"] = bool(enabled)
        if timestamps is not None:
            upd["nmea_log_timestamps"] = bool(timestamps)
        if upd:
            self.cfg.save_settings(upd)
        self._raw_log_follow(force=True)
        return self.raw_log_status()

    def _raw_log_follow(self, force: bool = False):
        """(Re)start the raw log in the open survey's folder (0.97: only while a survey is open)."""
        on = bool(self.cfg.settings.get("nmea_log_enabled")) and self.survey is not None
        stem = self.survey["prefix"] if self.survey else ""
        folder = self.cfg.nmea_log_dir
        ts = bool(self.cfg.settings.get("nmea_log_timestamps", True))
        cur = self.rawlog
        if cur and on and not force and cur.path.parent == folder and cur.path.name.startswith(stem + "_nmea_"):
            return
        if cur:
            cur.close()
        self.rawlog = RawLog(folder, stem, ts) if on else None
        self.decoder.raw_logger = self.rawlog.write if self.rawlog else None

    def raw_log_status(self) -> dict:
        st = {"on": False, "folder": str(self.cfg.nmea_log_dir or ""), "survey": self.survey is not None,
              "timestamps": bool(self.cfg.settings.get("nmea_log_timestamps", True))}
        if self.rawlog:
            st.update(self.rawlog.status())
        return st

    # -- 0.65: custom tables: the open survey's copy of their definitions, else the template's ------------
    def table_defs(self) -> list[dict]:
        """The custom tables in force: those of the survey's own template copy (<survey>_template.zip, 0.67;
        0.65–0.66 kept a separate <survey>_tables.json), else the current template's (a survey starting)."""
        p = self.template_copy_path() if self.survey is not None else None
        if p is not None and p.is_file():
            return self._tables_in_zip(p)
        if self.survey is not None and self.survey_has_files():
            return []                                   # a survey without a template copy
        return list(self.cfg.tables)

    @staticmethod
    def _tables_in_zip(p: Path) -> list[dict]:
        from . import tables as T
        try:
            with zipfile.ZipFile(p) as z:
                name = next((n for n in z.namelist() if n == "tables.json" or n.endswith("/tables.json")), None)
                return T.load_text(z.read(name).decode("utf-8")) if name else []
        except (OSError, zipfile.BadZipFile, KeyError, UnicodeDecodeError):
            log.warning("couldn't read the tables from %s", p.name)
            return []

    def survey_has_files(self) -> bool:
        return bool(self.survey) and self._file(self.survey["prefix"], "sightings").exists()

    def sync_tables(self) -> bool:
        """Put the right custom tables in schema.TABS and open their files; True if they changed."""
        from . import tables as T
        defs = self.table_defs()
        want = [d["key"] for d in defs if not d.get("builtin")]
        same = want == schema.CUSTOM and all(json.dumps(schema.tables_source.get(k)) == json.dumps(d)
                                            for k, d in zip(want, [d for d in defs if not d.get("builtin")]))
        # 0.69: Sightings and Effort as the template has them
        bi = T.builtin_items(defs)
        same_bi = all(json.dumps(schema.tables_source.get(f"builtin:{k}")) == json.dumps(v) for k, v in bi.items())
        if same and same_bi:
            return False
        schema.set_custom_tables(defs)
        schema.tables_source = {**{d["key"]: d for d in defs if not d.get("builtin")}, **{f"builtin:{k}": v for k, v in bi.items()}}
        self.cfg.reload_rules()                     # 0.71: rules may be on these tables
        for k in list(self.tables):
            if k not in schema.TABS:
                del self.tables[k]
        for k in [*schema.CUSTOM, *([] if same_bi else T.EDITABLE)]:
            if schema.TABS[k].get("derived"):
                self.tables[k] = DerivedEvents(self)
                continue
            t = Table(k, self._path(k))
            if t.notice:
                self.notices.append(t.notice)
            self.tables[k] = t
        return True

    def _open_tables(self):
        if self.survey is not None:
            self.cfg.survey_dir(self.survey["prefix"]).mkdir(parents=True, exist_ok=True)
        from . import tables as T
        defs = self.table_defs()
        schema.set_custom_tables(defs)
        schema.tables_source = {**{d["key"]: d for d in defs if not d.get("builtin")},
                                **{f"builtin:{k}": v for k, v in T.builtin_items(defs).items()}}
        self.cfg.reload_rules()                     # 0.71: rules may be on these tables
        self.tables = {}
        for tab in schema.TABS:
            if schema.TABS[tab].get("derived"):
                self.tables[tab] = DerivedEvents(self)                # 0.68
                continue
            t = Table(tab, self._path(tab))
            if t.notice:
                self.notices.append(t.notice)
            self.tables[tab] = t
        if self.survey:
            self.cfg.survey_dir(self.survey["prefix"]).mkdir(parents=True, exist_ok=True)
        self.track = Track(self._file(self.survey["prefix"], "track") if self.survey else None)
        if self.track.notice:                       # 0.111 (code review L5)
            self.notices.append(self.track.notice)
        self._raw_log_follow()
        self._load_instruments()
        self._load_externals()
        self.checks.load()                          # 0.118

    def _survey_exists(self, prefix: str) -> bool:
        # explicit paths, not glob(): survey names may contain [ ] * etc.
        return any(self._file(prefix, t).exists() for t in self.SURVEY_FILES)

    # state of the open survey, from its Effort table
    def survey_ended(self) -> bool:
        rows = self.tables["effort"].rows if self.survey else []
        return bool(rows) and rows[-1].get("Effort") == "End"

    def survey_active(self) -> bool:
        return self.survey is not None and not self.survey_ended()

    def tracking_on(self) -> bool:
        return bool(self.cfg.settings.get("tracking_enabled"))

    def _sync_tracking(self):
        """0.45: tracking follows the survey: on while the open survey is active, off otherwise."""
        self._set_tracking(self.survey_active())

    def _set_tracking(self, on: bool):
        if self.tracking_on() != on:
            self.cfg.save_settings({"tracking_enabled": on})
            self.emit({"type": "settings", "settings": self.cfg.settings})
        if on:
            self._last_track_t = 0.0

    # -- survey details (platform, organization, …) ------------------------------------
    def _meta_path(self, prefix: str | None = None) -> Path | None:
        prefix = prefix or (self.survey["prefix"] if self.survey else None)
        return self._file(prefix, "metadata") if prefix else None

    def read_meta(self, prefix: str | None = None) -> dict:
        import csv as _csv
        meta = {k: "" for k, _, _ in schema.SURVEY_META}
        p = self._meta_path(prefix)
        if p and p.exists():
            with open(p, newline="", encoding="utf-8-sig") as fh:
                for r in _csv.DictReader(fh):
                    if r.get("field") in meta:
                        meta[r["field"]] = r.get("value", "") or ""
        return meta

    # recorded with the survey details but not shown or edited: (field, label)
    SYSTEM_META = [("spyhop_version_created", "Started with Spyhop version"),
                   ("template_created", "Template in use when the survey started"),
                   ("template_created_matches", "Current template matched that saved template when the survey started"),
                   ("template_identity", "Template name and version when the survey started (modified: changed since it was saved)"),
                   ("clock_offset_at_start", "GPS time minus the computer's clock when the survey started (s; blank: no GPS time)"),
                   ("spyhop_version_saved", "Details last saved with Spyhop version")]

    def _template_meta(self) -> dict:
        """Which saved template the current template matches (templates.current_status), for a new survey's details."""
        from . import templates
        try:
            st = templates.current_status(self.cfg)
        except Exception as e:  # noqa: BLE001 — never stops a survey starting
            log.warning("couldn't tell which template is in use: %s", e)
            return {"template_created": "", "template_created_matches": "unknown", "template_identity": ""}
        if st["saved"]:
            match = "yes"
        elif st["name"]:
            match = "no — changed since: " + ("; ".join(st["changed"]) or "unknown")
        else:
            match = "no — not saved as a template"
        return {"template_created": st["name"], "template_created_matches": match,
                "template_identity": st.get("label") or ""}          # 0.75: e.g. Aerial survey 1.0 (modified)

    def _write_meta(self, meta: dict, system: dict | None = None):
        """Write <survey>_metadata.csv: the survey details, then SYSTEM_META. The values recorded when the
        survey started are kept; `system` gives them for a new survey."""
        import csv as _csv
        sysv = {"spyhop_version_created": __version__, "template_created": "", "template_created_matches": "", "template_identity": "",
                "clock_offset_at_start": ""}
        p = self._meta_path()
        if system is None and p and p.exists():
            with open(p, newline="", encoding="utf-8-sig") as fh:
                for r in _csv.DictReader(fh):
                    if r.get("field") in sysv:
                        sysv[r["field"]] = r.get("value") or ""
        sysv.update(system or {})
        sysv["spyhop_version_saved"] = __version__
        self._platform_cache_t = 0.0                    # the tracker reads the platform type again
        rows = [{"field": k, "label": label, "value": meta.get(k, "")} for k, label, _ in schema.SURVEY_META]
        rows += [{"field": k, "label": label, "value": sysv.get(k, "")} for k, label in self.SYSTEM_META]
        atomic_write_csv(p, ["field", "label", "value"], rows)

    def _clean_meta(self, updates: dict, base: dict) -> dict:
        """Validate survey-detail updates on top of base; raise ValueErrorMsg if any are bad."""
        meta = dict(base)
        for k, v in (updates or {}).items():
            if k not in meta:
                continue
            v = ("" if v is None else str(v)).strip()
            if k not in schema.META_MULTILINE:
                v = v.replace("\n", " ")
            else:
                v = v.replace("\r\n", "\n")
            if k == "platform_type" and v:
                match = next((o for o in schema.FIXED_LISTS["platform_type"] if o.lower() == v.lower()), None)
                if match is None:
                    raise ValueErrorMsg("Platform type must be Shipboard, Aerial, Stationary or Other.")
                v = match
            if k in schema.STATION_META and v:          # 0.48: the station's position, as decimal degrees
                try:
                    v = f"{geo.parse_coord(v, k == 'platform_lat'):.6f}"
                except ValueError as e:
                    raise ValueErrorMsg(f"{'Station latitude' if k == 'platform_lat' else 'Station longitude'}: {e}")
            if k == "chief_scientist_email" and v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
                raise ValueErrorMsg(f"“{v}” doesn't look like an email address.")
            meta[k] = v
        if meta.get("platform_type") == "Stationary" and bool(meta.get("platform_lat")) != bool(meta.get("platform_lon")):
            raise ValueErrorMsg("Give both the station's latitude and longitude (or neither, to use the GPS).")
        return meta

    # 0.48: a Stationary survey with a station position records that position everywhere, GPS or not
    def _set_station(self, meta: dict | None):
        self.station = None
        if meta and meta.get("platform_type") == "Stationary" and meta.get("platform_lat") and meta.get("platform_lon"):
            try:
                self.station = (float(meta["platform_lat"]), float(meta["platform_lon"]))
            except ValueError:
                pass

    def set_meta(self, updates: dict) -> dict:
        if self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)
        meta = self._clean_meta(updates, self.read_meta())
        self._write_meta(meta)
        self._set_station(meta)
        self.cfg.save_settings({"last_meta": {k: v for k, v in meta.items() if k != "survey_notes"}})
        self.emit({"type": "reload"})
        return meta

    def alt_ft(self, alt) -> float:
        """0.78: an altitude as recorded (Template → Configuration → Altitude unit) in feet, for the reticles."""
        v = float(alt)
        return v / 0.3048 if self.cfg.settings.get("altitude_unit") == "m" else v

    def platform(self) -> tuple[str, str]:
        """(platform type of the open survey, else of the last survey details; the default observer altitude in ft,
        Settings → General → Altitude and reticles, 0.54: it was the survey details' Platform altitude)."""
        meta = self.read_meta() if self.survey else (self.cfg.settings.get("last_meta") or {})
        return meta.get("platform_type") or "", str(self.cfg.settings.get("observer_altitude") or "")

    def survey_info(self) -> dict | None:
        if self.survey is None:
            return None
        rows = self.tables["effort"].rows
        start = rows[0]["DateTime"] if rows and rows[0].get("Effort") == "Start" else ""
        end = rows[-1]["DateTime"] if self.survey_ended() else ""
        return {**self.survey, "active": self.survey_active(), "ended": self.survey_ended(),
                "start_time": start, "end_time": end, "tracking": self.tracking_on(),
                "meta": self.read_meta(), "template": self.template_status(), "narwc": self.narwc_available()}

    def narwc_available(self, prefix: str | None = None) -> bool:
        """0.96: Export Data offers the NARWC file when the template the survey was recorded with (its own copy) had the
        NARWC export switched on (Template → Configuration → Export tools; before 0.96, when it had NARWC settings)."""
        p = self.template_copy_path(prefix)
        if not p or not p.is_file():
            return False
        key = (str(p), p.stat().st_mtime)
        if getattr(self, "_narwc_avail", (None, None))[0] != key:
            from . import templates
            try:
                st = (templates.read_template(templates.unzip(p.read_bytes())).get("settings") or {}).get("settings") or {}
                on = "narwc" in (st.get("export_tools") or []) if "export_tools" in st else bool(st.get("narwc_export"))
            except Exception:  # noqa: BLE001 — an unreadable copy: no NARWC
                on = False
            self._narwc_avail = (key, on)
        return self._narwc_avail[1]

    def _activate(self, prefix: str, meta: dict | None = None):
        """Make an existing survey on disk the open survey (tracking is left off)."""
        self.survey = {"name": prefix, "prefix": prefix, "started": "", "auto_tracking_done": True}
        for k in ("name", "started"):
            if meta and meta.get(k):
                self.survey[k] = meta[k]
        self.cfg.set_current_survey(self.survey)
        self._open_tables()
        try:
            self._set_station(self.read_meta())
        except Exception:  # noqa: BLE001 — details unreadable: use the GPS
            self.station = None

    @staticmethod
    def _ts(iso: str) -> float:
        try:
            return datetime.fromisoformat(iso).timestamp()
        except ValueError:
            return float("inf")

    def start_survey(self, name: str, meta: dict | None = None):
        name = (name or "").strip()
        if not name:
            raise ValueErrorMsg("Please give the survey a name.")
        if self.survey_active():
            raise ValueErrorMsg(f"“{self.survey['prefix']}” is still active. End or close it first.")
        base = {k: "" for k, _, _ in schema.SURVEY_META}
        base.update({k: v for k, v in (self.cfg.settings.get("last_meta") or {}).items() if k in base})
        meta = self._clean_meta(meta or {}, base)        # check the details before creating anything
        survey = self._make_survey(name)
        if self._survey_exists(survey["prefix"]) or self.cfg.survey_dir(survey["prefix"]).exists():
            raise ValueErrorMsg(f"A survey called “{survey['prefix']}” already exists. "
                                "Choose another name, or open it from the list in the Survey tab.")
        self.close_survey()                           # an ended survey may still be open
        self.survey = survey
        self.pending_resume = None
        self.cfg.set_current_survey(survey)
        self._open_tables()
        self._set_station(meta)                       # before the Start row, which takes its position
        self.new_row("effort", {"Effort": "Start"}, _allow_start=True)
        self.tables["effort"].undo_stack.clear()        # the Start row can't be undone
        ck = self.clock.status()
        self._write_meta(meta, system={"spyhop_version_created": __version__, **self._template_meta(),
                                       "clock_offset_at_start": "" if not ck["known"] else f"{ck['offset_s']:+.1f}"})
        self._save_template_copy()
        self.cfg.save_settings({"last_meta": {k: v for k, v in meta.items() if k != "survey_notes"}})
        self._set_tracking(True)
        self._record_point("Start")                   # the track's first point is marked Start
        self.checks.attach_pending()                  # 0.118: checklists gone through before it started
        self.emit({"type": "reload"})

    # -- the template a survey was recorded with (0.36) ---------------------------------
    def template_copy_path(self, prefix: str | None = None) -> Path | None:
        prefix = prefix or (self.survey["prefix"] if self.survey else None)
        return self._file(prefix, "template", "zip") if prefix else None

    def _save_template_copy(self):
        """Keep a copy of the current template (lists, tables, rules, shortcuts, the template's settings)
        in the new survey's folder, so the survey always travels with the template it was recorded with.
        Lists can't change during an active survey, so the copy stays exact."""
        from . import templates
        p = self.template_copy_path()
        try:
            data = templates.make_zip(self.cfg, note=f"The template in use when the survey {self.survey['prefix']} started.",
                                      survey_copy=True)        # 0.95: with the settings an export needs (RECORDED_WITH)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, p)
        except Exception as e:  # noqa: BLE001 — never stops a survey starting
            log.warning("couldn't save the template with the survey: %s", e)
            self.notices.append(f"Couldn't save a copy of the template with this survey ({e}).")

    def template_status(self, prefix: str | None = None) -> dict:
        """The survey's template copy against the current template: {saved, name, differs: [data parts]}.
        Preferences (shortcuts, map display…) and colors may change during a survey, so they don't count."""
        from . import templates
        prefix = prefix or (self.survey["prefix"] if self.survey else None)
        p = self.template_copy_path(prefix)
        meta = self.read_meta_system(prefix)
        out = {"saved": bool(p and p.is_file()), "name": meta.get("template_created", ""), "differs": [],
               "identity": meta.get("template_identity", "")}            # 0.75: e.g. Aerial survey 1.0 (modified)
        if out["saved"]:
            try:
                t = templates.read_template(templates.unzip(p.read_bytes(), ""))
                out["differs"] = templates.data_differs(self.cfg, t)      # the data part only (0.40)
            except Exception as e:  # noqa: BLE001
                out["error"] = str(e)
        return out

    def read_meta_system(self, prefix: str | None = None) -> dict:
        """The SYSTEM_META values recorded in a survey's details file."""
        import csv as _csv
        out = {}
        p = self._meta_path(prefix)
        if p and p.exists():
            with open(p, newline="", encoding="utf-8-sig") as fh:
                for r in _csv.DictReader(fh):
                    if r.get("field") in {k for k, _ in self.SYSTEM_META}:
                        out[r["field"]] = r.get("value", "") or ""
        return out

    # -- survey packages (0.36): <survey>.spyhop-survey.zip ----------------------------------
    PACKAGE_EXT = ".spyhop-survey.zip"
    PACKAGE_MANIFEST = "spyhop-survey.json"
    PACKAGE_FORMAT = 1
    PACKAGE_MIN = "0.36.0"            # the oldest Spyhop that can open a package of this format

    def _package_files(self, prefix: str, logs: bool, audio: bool = True, continuous: bool = True, images: bool = True) -> list[Path]:
        """The files of a survey's folder that go in its package: its data, details, NMEA readings and
        template copy (and its raw NMEA logs if asked); not its exports, backups or temporary files."""
        folder = self.cfg.survey_dir(prefix)
        out = []
        for p in sorted(folder.rglob("*")):
            rel = p.relative_to(folder)
            if not p.is_file() or any(x.startswith(".") for x in rel.parts) or rel.parts[0] == "exports":
                continue
            if rel.parts[0] == "nmea_logs" and not logs:
                continue
            if rel.parts[0] == "audio" and (not audio or (not continuous and len(rel.parts) > 1 and rel.parts[1] == "continuous")):
                continue                    # 0.86: backups can leave out the audio, and always leave out the whole-survey recording
            if rel.parts[0] == "images" and (not images or "deleted" in rel.parts):
                continue                    # 0.101: the images can be left out; deleted ones never go
            if ".bak-" in p.name or p.name.endswith(".tmp") or p.name == self.PACKAGE_MANIFEST:
                continue
            out.append(p)
        return out

    def frozen(self) -> "Recorder":
        """0.108: a copy of this recorder for reading in a worker thread (packages, backups, Export Data): its
        tables' rows, the track's points and the survey taken now, on the event loop, so edits made meanwhile
        don't change what the worker reads. Read only: it never writes the tables."""
        import copy
        f = copy.copy(self)
        f.tables = {}
        for k, t in self.tables.items():
            if isinstance(t, DerivedEvents):
                f.tables[k] = DerivedEvents(f)
            else:
                nt = copy.copy(t)
                nt.rows = [dict(r) for r in t.rows]
                nt.undo_stack, nt.redo_stack, nt.dirty = [], [], False
                f.tables[k] = nt
        if self.track is not None:
            f.track = copy.copy(self.track)
            f.track.points = list(self.track.points)
        f.survey = dict(self.survey) if self.survey else None
        return f

    PACKAGE_SMALL = 256 * 1024          # files this small are read when the snapshot is taken

    def package_snapshot(self, logs: bool = False, audio: bool = True, name: str = "", images: bool = True) -> dict:
        """0.108: what a package will hold, taken on the event loop: the tables' rows (written from these, not
        from the files, which each edit replaces), the bytes of the other small files, and the length of the
        large ones (they only grow at the end: track, NMEA readings and logs) or never change (audio, images)."""
        if self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)
        for t in self.tables.values():
            if t.dirty:
                t.save()
        f = self.frozen()
        prefix = self.survey["prefix"]
        folder = self.cfg.survey_dir(prefix)
        backup = bool(name)                 # 0.86: a backup (Settings → Backups): its own name; no whole-survey recording
        tables = {Path(t.path).resolve(): t for t in f.tables.values() if isinstance(t, Table) and t.path}
        items = []
        for p in self._package_files(prefix, logs, audio=audio, continuous=not backup, images=images):
            rel = p.relative_to(folder).as_posix()
            t = tables.get(p.resolve())
            if t is not None:
                items.append((rel, "rows", (t.header, t.rows)))
                continue
            size = p.stat().st_size
            items.append((rel, "bytes", p.read_bytes()) if size <= self.PACKAGE_SMALL else (rel, "file", (p, size)))
        start = self.tables["effort"].rows[0]["DateTime"] if self.tables["effort"].rows else ""
        manifest = {
            "spyhop_survey": self.PACKAGE_FORMAT, "min_spyhop": self.PACKAGE_MIN, "made_with": __version__,
            "made": datetime.now().astimezone().isoformat(timespec="seconds"),
            "survey": prefix, "name": self.survey.get("name") or prefix,
            "status": "active" if self.survey_active() else "ended",
            "start_time": start, "end_time": self.tables["effort"].rows[-1]["DateTime"] if self.survey_ended() else "",
            "template": self.read_meta_system(prefix).get("template_created", ""),
            "has_template": self.template_copy_path(prefix).is_file(),
            "nmea_logs": bool(logs),
        }
        return {"prefix": prefix, "dest": self.cfg.export_dir / (name or f"{prefix}{self.PACKAGE_EXT}"),
                "items": items, "manifest": manifest, "backup": backup}

    def write_package(self, snap: dict) -> Path:
        """0.108: write a package from package_snapshot() (in a worker thread): each file hashed from the very
        bytes put in the zip, then the zip checked before it replaces anything. Raises ValueErrorMsg if the check
        fails (the bad file is removed)."""
        import hashlib
        import tempfile
        from .store import csv_bytes
        prefix, dest = snap["prefix"], Path(snap["dest"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest.parent)
        os.close(fd)
        tmp = Path(name)
        files = {}
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
                for rel, kind, what in snap["items"]:
                    arc = f"{prefix}/{rel}"
                    if kind in ("rows", "bytes"):
                        b = csv_bytes(*what) if kind == "rows" else what
                        z.writestr(arc, b)
                        files[rel] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                        continue
                    p, size = what                  # read once, up to its length at the snapshot
                    h, left = hashlib.sha256(), size
                    with open(p, "rb") as src, z.open(arc, "w", force_zip64=True) as out:
                        while left > 0:
                            chunk = src.read(min(1 << 20, left))
                            if not chunk:
                                break
                            h.update(chunk)
                            out.write(chunk)
                            left -= len(chunk)
                    files[rel] = {"bytes": size - left, "sha256": h.hexdigest()}
                manifest = dict(snap["manifest"], files=files)
                z.writestr(f"{prefix}/{self.PACKAGE_MANIFEST}", json.dumps(manifest, indent=2, ensure_ascii=False))
            problem = self.check_package_file(tmp)
            if problem:
                raise ValueErrorMsg(f"The {'backup' if snap['backup'] else 'package'} was made but failed its check ({problem}), "
                                    "so it was removed. Try again.")
            os.replace(tmp, dest)
        finally:
            tmp.unlink(missing_ok=True)
        return dest

    MEDIA_DIRS = ("audio", "images")

    def check_package_file(self, path: Path) -> str:
        """0.108: check a package just written: its manifest can be read and lists every file; each file is there
        with its size; the tables and other files (not audio or images, which never change) match their checksums.
        Returns the problem, or ""."""
        import hashlib
        try:
            with zipfile.ZipFile(path) as z:
                mans = [n for n in z.namelist() if n.endswith("/" + self.PACKAGE_MANIFEST)]
                if not mans:
                    return "no manifest"
                root = mans[0][: -len(self.PACKAGE_MANIFEST)]
                man = json.loads(z.read(mans[0]).decode("utf-8"))
                for rel, info in (man.get("files") or {}).items():
                    try:
                        zi = z.getinfo(root + rel)
                    except KeyError:
                        return f"{rel} is missing"
                    if zi.file_size != info.get("bytes"):
                        return f"{rel} has the wrong size"
                    if rel.split("/", 1)[0] in self.MEDIA_DIRS:
                        continue
                    if hashlib.sha256(z.read(zi)).hexdigest() != info.get("sha256"):
                        return f"{rel} doesn't match its checksum"
        except (zipfile.BadZipFile, OSError, ValueError) as e:
            return f"it can't be read: {e}"
        return ""

    def save_package(self, logs: bool = False, audio: bool = True, name: str = "", images: bool = True) -> Path:
        """Save the open survey as <survey>.spyhop-survey.zip in the export staging folder (0.117), to be saved or downloaded and then removed: a top folder named after
        the survey holding its files as Spyhop keeps them (RowID included, so it opens for editing), the
        copy of its template, and spyhop-survey.json (what it is, and a checksum of every file).
        0.108: the snapshot and the writing in one call; the server takes the snapshot on its event loop and
        writes in a worker (package_snapshot, then write_package)."""
        return self.write_package(self.package_snapshot(logs, audio, name, images))

    def read_package(self, data: bytes) -> tuple[dict, dict[str, bytes]]:
        """Check a survey package: (manifest, {path inside the survey folder: bytes}). Raises ValueErrorMsg."""
        import hashlib
        from . import templates
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueErrorMsg("That isn't a zip file, so it can't be a Spyhop survey package.")
        names = [n for n in z.namelist() if not n.endswith("/")]
        mans = sorted((n for n in names if n.rsplit("/", 1)[-1] == self.PACKAGE_MANIFEST), key=lambda n: n.count("/"))
        if not mans:
            raise ValueErrorMsg(f"That isn't a Spyhop survey package: it has no {self.PACKAGE_MANIFEST}. "
                                "(A template, or an Export Data zip, can't be opened as a survey.)")
        root = mans[0][: -len(self.PACKAGE_MANIFEST)]
        try:
            man = json.loads(z.read(mans[0]).decode("utf-8-sig"))
        except ValueError:
            raise ValueErrorMsg(f"The package's {self.PACKAGE_MANIFEST} can't be read.")
        if man.get("spyhop_survey") != self.PACKAGE_FORMAT or not isinstance(man.get("files"), dict) or not man.get("survey"):
            raise ValueErrorMsg("That survey package is in a format this Spyhop doesn't know.")
        need = templates.version_tuple(man.get("min_spyhop")) or (0,)
        if need > (templates.version_tuple(__version__) or (0,)):
            raise ValueErrorMsg(f"That survey package needs Spyhop {man['min_spyhop']} or newer (this is {__version__}). Update Spyhop first.")
        files = {}
        for rel, info in man["files"].items():
            parts = rel.split("/")
            if not rel or rel.startswith("/") or "\\" in rel or any(x in ("", ".", "..") for x in parts):
                raise ValueErrorMsg(f"The package names a file in an unsafe place ({rel}); nothing was opened.")
            try:
                b = z.read(root + rel)
            except KeyError:
                raise ValueErrorMsg(f"The package is incomplete: {rel} is missing.")
            if hashlib.sha256(b).hexdigest() != (info or {}).get("sha256"):
                raise ValueErrorMsg(f"The package is damaged: {rel} doesn't match its checksum.")
            files[rel] = b
        if not any(rel == f"{man['survey']}_{k}.csv" for rel in files for k in self.SURVEY_FILES):
            raise ValueErrorMsg("The package has no survey tables in it.")
        return man, files

    def open_package(self, data: bytes, name: str = "") -> dict:
        """Open a survey package: unpack it into <data folder>/<survey>/ (or a new name when that's taken:
        the files are renamed to match) and open the survey (tracking stays off). Nothing is overwritten:
        if the name is taken, returns {exists, suggest} instead."""
        import shutil
        man, files = self.read_package(data)
        old = man["survey"]
        new = safe_name((name or "").strip()) if name else old
        if not new:
            raise ValueErrorMsg("Please give the survey a name.")
        if self.cfg.survey_dir(new).exists():
            n = 2
            while self.cfg.survey_dir(f"{new} ({n})").exists():
                n += 1
            return {"exists": True, "survey": new, "suggest": f"{new} ({n})", "manifest": man}
        tmp = self.cfg.data_dir / f".{new}.opening-{uuid.uuid4().hex[:6]}"
        try:
            for rel, b in files.items():
                parts = rel.split("/")
                if new != old and parts[-1].startswith(old + "_"):
                    parts[-1] = new + parts[-1][len(old):]        # Old_sightings.csv → New_sightings.csv
                dest = tmp.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b)
            os.replace(tmp, self.cfg.survey_dir(new))
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
        self.open_survey(new)
        return {"opened": new, "renamed_from": old if new != old else "", "manifest": man,
                "template": self.template_status(new)}

    def end_survey(self):
        if self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)
        if self.survey_ended():
            raise ValueErrorMsg("This survey has already ended.")
        was_tracking = self.tracking_on()
        self.new_row("effort", {"Effort": "End"})
        if was_tracking:
            self._record_point("End")                 # the track's last point is marked End
        self._set_tracking(False)
        self.emit({"type": "reload"})

    def close_survey(self):
        if self.survey is None:
            return
        for t in self.tables.values():
            if t.dirty:
                try:
                    t.save()
                except WriteError as e:
                    raise ValueErrorMsg(f"Not closed — {e}")
        self._set_tracking(False)
        self.survey = None
        self.station = None
        self.pending_resume = None
        self.cfg.set_current_survey(None)
        self._open_tables()
        self.emit({"type": "reload"})

    def open_survey(self, prefix: str):
        if not self._survey_exists(prefix):
            raise ValueErrorMsg("No files found for that survey.")
        if self.survey is None or prefix != self.survey["prefix"]:
            self.close_survey()
            self._activate(prefix)
        self.pending_resume = None
        self._sync_tracking()                 # 0.45: an active survey records its track once it's open
        self.emit({"type": "reload"})

    def answer_resume(self, action: str):
        """Reply to the start-up question about a survey left active."""
        self.pending_resume = None
        if action == "continue":
            self._sync_tracking()
        elif action == "close":
            self.close_survey()
        self.emit({"type": "reload"})

    @staticmethod
    def _read_effort_bounds(p: Path) -> tuple[str, str]:
        """(start time, end time) from an Effort CSV."""
        import csv as _csv
        try:
            with open(p, newline="", encoding="utf-8-sig") as fh:
                rows = [r for r in _csv.DictReader(fh) if any(r.values())]
        except OSError:
            return "", ""
        if not rows:
            return "", ""
        end = rows[-1].get("DateTime", "") if rows[-1].get("Effort") == "End" else ""
        return rows[0].get("DateTime", ""), end

    def list_surveys(self) -> list[dict]:
        """Surveys in the data folder (a folder each), most recently changed first."""
        found: dict[str, dict] = {}
        try:
            folders = [d for d in self.cfg.data_dir.iterdir() if d.is_dir() and not d.name.startswith(".")]
        except OSError:
            folders = []
        for d in folders:
            prefix = d.name
            for kind in self.SURVEY_FILES:
                p = self._file(prefix, kind)
                if not p.is_file():
                    continue
                s = found.setdefault(prefix, {"prefix": prefix, "modified": 0.0, "sightings": 0,
                                              "start_time": "", "end_time": ""})
                s["modified"] = max(s["modified"], p.stat().st_mtime)
                if kind == "sightings":
                    with open(p, encoding="utf-8-sig") as fh:
                        s["sightings"] = max(0, sum(1 for line in fh if line.strip()) - 1)
                elif kind == "effort":
                    s["start_time"], s["end_time"] = self._read_effort_bounds(p)
            if prefix in found:
                found[prefix]["has_template"] = self._file(prefix, "template", "zip").is_file()
        cur = self.survey["prefix"] if self.survey else None
        for s in found.values():
            s["current"] = s["prefix"] == cur
            s["active"] = not s["end_time"]
            s["modified_iso"] = datetime.fromtimestamp(s["modified"]).astimezone().isoformat(timespec="seconds")
        return sorted(found.values(), key=lambda s: s["modified"], reverse=True)

    def clear_survey(self):
        if self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)
        for tab, t in self.tables.items():
            if tab != "marks":
                t.clear()
        self.track.clear()
        ip = self._inst_path()
        if ip and ip.exists():
            ip.unlink()
        self.inst_hist = {}
        mp = self._meta_path()
        if mp and mp.exists():
            mp.unlink()
        folder = self.cfg.survey_dir(self.survey["prefix"])
        self.close_survey()
        # the rest of its folder too: the template copy, its raw NMEA logs and exports (asked twice in the UI)
        import shutil
        if folder.is_dir() and folder.parent == self.cfg.data_dir:
            shutil.rmtree(folder, ignore_errors=True)

    # -- "other" inputs (0.43; called external before 0.44): a drone, a drifting buoy, a second vessel --
    # (internal names still say ext/external.) Each one's fixes: a trail kept in memory for the map (since the survey started, or since Spyhop
    # started with no survey open) and, while a survey is active and the input's "record" is on, a track file
    # <survey>_<name>_gps.gpx in the survey folder (0.54: GPX, so it can be shared or opened as an overlay; a CSV
    # in 0.43–0.53), one trkpt per fix with its time (UTC) and speed (kn), course, heading and GPS time as extensions.
    EXT_MAX_POINTS = 50000          # per external, in memory (the file keeps them all)
    EXT_GPX_TAIL = "</trkseg></trk>\n</gpx>\n"
    EXT_GPX_NS = "https://github.com/hansenjohnson/spyhop/gpx/1"

    @staticmethod
    def ext_stem(name: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_.") or "other"

    def _ext_path(self, name: str) -> Path | None:
        return self._file(self.survey["prefix"], f"{self.ext_stem(name)}_gps", "gpx") if self.survey else None

    def _ext_files(self) -> list[Path]:
        if not self.survey:
            return []
        folder = self.cfg.survey_dir(self.survey["prefix"])
        try:
            return sorted(folder.glob(f"{glob.escape(self.survey['prefix'])}_*_gps.gpx"))
        except OSError:
            return []

    _TRKPT = re.compile(r'<trkpt lat="([-0-9.]+)" lon="([-0-9.]+)">\s*<time>([^<]+)</time>')

    def _load_externals(self):
        """The trails of a survey's recorded externals, from its files (so they survive a restart)."""
        self.ext_tracks: dict[str, list] = {}
        self._ext_seen: dict[str, float] = {}
        self.ext_names: dict[str, str] = {}      # file stem → the input's name, as recorded
        for p in self._ext_files():
            stem = p.stem[len(self.survey["prefix"]) + 1: -len("_gps")]
            pts = []
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                log.warning("couldn't read %s: %s", p, e)
                continue
            m = re.search(r"<trk>\s*<name>([^<]*)</name>", text)
            if m:
                self.ext_names[stem] = xml_unescape(m.group(1))
            for la, lo, t in self._TRKPT.findall(text):
                tt = parse_time(t)
                try:
                    pts.append((tt.timestamp(), float(la), float(lo)))
                except (AttributeError, ValueError):
                    continue
            if pts:
                self.ext_tracks[stem] = pts[-self.EXT_MAX_POINTS:]

    def _ext_append(self, p: Path, name: str, trkpt: str):
        """Add one trkpt to a track file, keeping the file a complete GPX after every fix."""
        tail = self.EXT_GPX_TAIL.encode()
        if not p.exists():
            head = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
                    f'<gpx version="1.1" creator="Spyhop {__version__}" xmlns="http://www.topografix.com/GPX/1/1" '
                    f'xmlns:spyhop="{self.EXT_GPX_NS}">\n'
                    f'<metadata><name>{xml_escape(self.survey["name"] if self.survey else "")}: {xml_escape(name)}</name>'
                    f'<desc>Track of the "other" GPS input {xml_escape(name)}, recorded by Spyhop</desc></metadata>\n'
                    f'<trk><name>{xml_escape(name)}</name><trkseg>\n')
            p.write_bytes(head.encode() + trkpt.encode() + tail)
            return
        with open(p, "r+b") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - len(tail)))
            if fh.read() == tail:
                fh.seek(size - len(tail))
            else:                              # cut off mid-write (a crash): continue after the last whole point
                fh.seek(0)
                data = fh.read()
                i = data.rfind(b"</trkpt>")
                fh.seek(i + len(b"</trkpt>\n") if i >= 0 else data.find(b"<trkseg>") + len(b"<trkseg>\n"))
            fh.write(trkpt.encode() + tail)
            fh.truncate()

    def tick_externals(self, decoder, inputs: list[dict]):
        """Called every second: add each external's new fix to its trail, and to its file while a survey is
        active and its recording is on."""
        if not hasattr(self, "ext_tracks"):
            self._load_externals()
        for src in inputs:
            if src.get("role") != "other" or src.get("enabled") is False:
                continue
            name = src.get("name") or ""
            st = decoder.others.get(name)
            if st is None or st.lat is None or st.updated is None or self._ext_seen.get(name) == st.updated:
                continue
            self._ext_seen[name] = st.updated
            stem = self.ext_stem(name)
            self.ext_names[stem] = name
            pts = self.ext_tracks.setdefault(stem, [])
            pts.append((st.updated, st.lat, st.lon))
            if len(pts) > self.EXT_MAX_POINTS:
                del pts[: len(pts) - self.EXT_MAX_POINTS]
            if self.survey_active() and src.get("record", True) is not False:
                hdg = st.heading if st.heading_updated and time.time() - st.heading_updated < 10 else None
                self._ext_write(name, st.updated, st.lat, st.lon, st.sog, st.cog, hdg, st.gps_time)

    def _ext_write(self, name, t, lat, lon, sog=None, cog=None, hdg=None, gps_time=None):
        """One fix to the input's track file (t: the fix's time, epoch s)."""
        p = self._ext_path(name)
        ext = "".join(f"<spyhop:{k}>{v}</spyhop:{k}>" for k, v in (
            ("sog", None if sog is None else round(sog, 2)), ("cog", None if cog is None else round(cog, 1)),
            ("heading", None if hdg is None else round(hdg, 1)), ("gpstime", xml_escape(str(gps_time)) if gps_time else None)) if v is not None)
        when = datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        trkpt = (f'<trkpt lat="{lat:.6f}" lon="{lon:.6f}"><time>{when}</time>'
                 + (f"<extensions>{ext}</extensions>" if ext else "") + "</trkpt>\n")
        try:
            self._ext_append(p, name, trkpt)
        except OSError as e:
            log.warning("couldn't save the track of %s: %s", name, e)

    # 0.55: satellite trackers (trackers.py) hand over their new fixes here, with the device's own fix times
    def ext_last_time(self, name: str) -> float | None:
        """The newest fix of an "other" source already in its trail (from its file after a restart)."""
        if not hasattr(self, "ext_tracks"):
            self._load_externals()
        pts = self.ext_tracks.get(self.ext_stem(name))
        return pts[-1][0] if pts else None

    def add_external_fixes(self, name: str, src: dict, fixes: list[dict]):
        """A tracker device's new fixes (oldest first): into its trail and, while a survey is active (and for
        fixes made since it started), its track file. GPSTime is the device's fix time."""
        if not hasattr(self, "ext_tracks"):
            self._load_externals()
        stem = self.ext_stem(name)
        self.ext_names[stem] = name
        pts = self.ext_tracks.setdefault(stem, [])
        start = self._ts(self.tables["effort"].rows[0]["DateTime"]) if self.survey and self.tables["effort"].rows else None
        start = None if start == float("inf") else start
        record = self.survey_active() and src.get("record", True) is not False
        for f in fixes:
            if pts and f["time"] <= pts[-1][0]:
                continue
            pts.append((f["time"], f["lat"], f["lon"]))
            if record and (start is None or f["time"] >= start):
                gt = datetime.fromtimestamp(f["time"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                self._ext_write(name, f["time"], f["lat"], f["lon"], f.get("sog"), f.get("cog"), None, gt)
        if len(pts) > self.EXT_MAX_POINTS:
            del pts[: len(pts) - self.EXT_MAX_POINTS]

    def external_tracks(self, inputs=None, max_points: int = 5000) -> dict:
        """{input name: [[epoch ms, lat, lon], …]} for the map (thinned to max_points each)."""
        if not hasattr(self, "ext_tracks"):
            self._load_externals()
        for src in inputs or []:
            if src.get("role") == "other" and src.get("name"):
                self.ext_names.setdefault(self.ext_stem(src["name"]), src["name"])
        out = {}
        for stem, pts in self.ext_tracks.items():
            step = max(1, len(pts) // max_points)
            sel = pts[::step]
            if pts and sel[-1] is not pts[-1]:
                sel.append(pts[-1])
            out[self.ext_names.get(stem, stem)] = [[round(t * 1000), round(a, 6), round(b, 6)] for t, a, b in sel]
        return out

    # -- instrument history (Tools → Instruments plots) ---------------------------------
    INST_SAMPLE_S = 5            # one value per reading every this many seconds
    # <survey>_nmea.csv (0.41; _instruments.csv before): every numeric reading of every input in use,
    # position included, one row per input and reading; Role (0.42; Primary yes/no in 0.41) is the input's
    # role: primary, secondary (the platform's other inputs) or external (a drone, buoy, other vessel)
    INST_COLUMNS = ["DateTime", "Source", "Role", "Key", "Label", "Unit", "Value"]
    NO_PLOT = ("lat", "lon")     # in the file, not plotted in Tools → Instruments

    def _inst_path(self, prefix: str | None = None) -> Path | None:
        prefix = prefix or (self.survey["prefix"] if self.survey else None)
        return self._file(prefix, "nmea") if prefix else None

    def _load_instruments(self):
        """history: key -> {"label", "unit", "points": [(epoch seconds, value)]}, from the survey's file."""
        self.inst_hist: dict[str, dict] = {}
        p = self._inst_path()
        if not p or not p.exists():
            return
        try:
            with open(p, newline="", encoding="utf-8-sig") as fh:
                # one value per reading and time: the primary's, else another input's
                rows = [r for r in csv.DictReader(fh) if r.get("Key") not in self.NO_PLOT]
            role = lambda r: r.get("Role") or ("secondary" if r.get("Primary") == "no" else "primary")  # noqa: E731
            rows = [r for r in rows if role(r) not in ("other", "external")]      # not the platform's readings
            has_prim = {(r["Key"], r.get("DateTime")) for r in rows if role(r) == "primary"}
            taken = set()
            for r in rows:
                k = (r["Key"], r.get("DateTime"))
                if role(r) != "primary" and (k in has_prim or k in taken):
                    continue
                if role(r) != "primary":
                    taken.add(k)
                t = parse_time(r.get("DateTime", ""))
                try:
                    v = float(r.get("Value", ""))
                except ValueError:
                    continue
                if t is None:
                    continue
                h = self.inst_hist.setdefault(r["Key"], {"label": r.get("Label", r["Key"]), "unit": r.get("Unit", ""), "points": []})
                h["points"].append((t.timestamp(), v))
        except OSError as e:
            log.warning("couldn't read %s: %s", p, e)

    def sample_instruments(self):
        """Save the current numeric readings (called every INST_SAMPLE_S seconds while a survey is active)."""
        if not self.survey_active():
            return
        p = self._inst_path()
        now = time.time()
        stamp = self.now().isoformat(timespec="seconds")
        rows = []
        fresh = lambda r: (isinstance(r.get("value"), (int, float)) and not isinstance(r.get("value"), bool)  # noqa: E731
                           and now - r.get("t", 0) <= 2 * self.INST_SAMPLE_S)
        prim = self.decoder.primary
        for src, readings in self.decoder.inst_src.items():
            for k, r in readings.items():
                if fresh(r):
                    rl = "other" if src in self.decoder.externals else "primary" if prim is None or src == prim else "secondary"
                    rows.append([stamp, src, rl, k, r["label"], r["unit"], r["value"]])
        for k, r in self.decoder.inst.items():          # the plotted value: the one Instruments shows
            if fresh(r) and k not in self.NO_PLOT:
                h = self.inst_hist.setdefault(k, {"label": r["label"], "unit": r["unit"], "points": []})
                h["points"].append((now, float(r["value"])))
        if not rows:
            return
        try:
            new = not p.exists()
            with open(p, "a", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                if new:
                    w.writerow(self.INST_COLUMNS)
                w.writerows(rows)
        except OSError as e:
            log.warning("couldn't save instrument readings: %s", e)

    def instrument_history(self, key: str, max_points: int = 2000) -> dict:
        h = self.inst_hist.get(key)
        if not h:
            r = self.decoder.inst.get(key, {})
            return {"key": key, "label": r.get("label", key), "unit": r.get("unit", ""), "points": [], "start": self._survey_start_epoch()}
        pts = h["points"]
        angle = h["unit"].startswith("°") and h["unit"] != "°C"
        if len(pts) > max_points:
            # thin to max_points buckets: the mean (angles: the first value, as means of angles mislead)
            n = len(pts) / max_points
            out = []
            for b in range(max_points):
                chunk = pts[int(b * n):int((b + 1) * n)]
                if chunk:
                    out.append(chunk[0] if angle else (chunk[len(chunk) // 2][0], sum(v for _, v in chunk) / len(chunk)))
            pts = out
        return {"key": key, "label": h["label"], "unit": h["unit"], "angle": angle, "start": self._survey_start_epoch(),
                "points": [[round(t * 1000), v] for t, v in pts], "samples": len(h["points"])}

    def _survey_start_epoch(self) -> float | None:
        rows = self.tables["effort"].rows if self.survey else []
        t = parse_time(rows[0].get("DateTime", "")) if rows else None
        return t.timestamp() * 1000 if t else None

    # -- live position ---------------------------------------------------------
    def vessel(self) -> dict:
        d = self.state.snapshot()
        if self.survey is not None and getattr(self, "station", None):
            # 0.48: a Stationary survey's station position stands in for the GPS (it doesn't move)
            d.update(lat=self.station[0], lon=self.station[1], has_fix=True, lost=False, frozen=False,
                     sog=0.0, station=True, source=d.get("source") or "station position")
        d["mag_var"] = self.variation_at(d["lat"], d["lon"]) if d["lat"] is not None else None
        if self.cfg.settings.get("timezone") == "auto":
            d["clock"] = self.clock_info()
        return d

    def variation_at(self, lat, lon) -> float | None:
        setting = self.cfg.settings.get("mag_variation", "auto")
        if setting not in ("auto", "", None):
            try:
                return float(setting)
            except (TypeError, ValueError):
                pass
        v = geo.magnetic_variation(lat, lon) if lat is not None else None
        if v is None:
            v = self.state.variation
        return v

    # -- parsing ----------------------------------------------------------------
    def reticle_entry(self, unit: str) -> dict | None:
        """The reticles list entry for a Unit reticles-<name> (case-insensitive), or None."""
        name = (schema.reticle_name(unit) or "").lower()
        return next((r for r in self.cfg.lists.get("reticles", []) if r["name"].lower() == name), None) if name else None

    def list_values(self, name: str) -> list[str] | None:
        if name == "distunit":            # the units, then one per entry of the reticles list
            return schema.FIXED_LISTS["distunit"] + [schema.RETICLE_UNIT + r["name"] for r in self.cfg.lists.get("reticles", [])]
        if name in schema.FIXED_LISTS:
            return schema.FIXED_LISTS[name]
        if name in self.cfg.lists:
            return [r["name"] for r in self.cfg.lists[name]]
        return None

    def label_of_code(self, name: str, code: str) -> str | None:
        """0.75: the label of the one entry of a list with this code (codes may repeat: None if several have it).
        Not a number in a list whose labels are numbers (sea state: "3" is the label 3, not the code 3)."""
        code = (code or "").strip().lower()
        if name == "effort":                     # 0.78: its codes are leg types (0–4), not shorthand for an entry
            return None
        rows = self.cfg.lists.get(name) or []
        if not code or (not re.search(r"[a-z]", code) and any(re.fullmatch(r"[\d.]+\+?", r.get("name", "")) for r in rows)):
            return None
        hits = [r["name"] for r in rows if str(r.get("code") or "").strip().lower() == code]
        return hits[0] if len(hits) == 1 else None

    def parse_value(self, tab: str, key: str, raw, row: dict) -> tuple[str, str | None]:
        """Return (stored_value, warning)."""
        c = schema.column(tab, key)
        if c is None:
            raise ValueErrorMsg(f"Unknown column {key}")
        s = "" if raw is None else str(raw).strip()
        t = c["type"]
        if s == "":
            return "", None
        # 0.94: NA (not applicable) is allowed in every cell a person fills in, whatever its list or type; not in
        # row numbers, links, ticks, times or Effort's watch state, which Spyhop works from
        if s.upper() in ("NA", "N/A") and t not in NO_NA_TYPES and key not in NO_NA_KEYS:
            return "NA", None
        if t in ("lat", "lon"):
            try:
                ref = self._reference_coord(tab, row, t == "lat")
                v = geo.parse_coord(s, t == "lat", default_negative=ref is not None and ref < 0)
                return f"{v:.6f}", None
            except ValueError as e:
                raise ValueErrorMsg(f"{c['label']}: {e}")
        if tab == "sightings" and key == "ResightOf":
            return self._parse_resight_of(s, row)
        if c.get("na") and s.upper() in ("NA", "N/A"):
            return "NA", None
        if t == "seq" and schema.is_custom(tab):        # 0.94: a custom table's row identifier: 1, 2… or typed (1B)
            if not re.fullmatch(r"[^\s;,#]{1,24}", s):
                raise ValueErrorMsg(f"{c['label']}: a number or a short identifier (e.g. 1B), without spaces, ; , or #")
            return (str(int(s)) if s.isdigit() else s), None
        if t in ("int", "seq"):
            try:
                v = float(s)
            except ValueError:
                raise ValueErrorMsg(f"{c['label']} must be a whole number (or NA)")
            if v != int(v) or v < 0:
                raise ValueErrorMsg(f"{c['label']} must be a whole number ≥ 0")
            return str(int(v)), None
        if t == "float":
            try:
                v = float(s.replace(",", "."))
            except ValueError:
                raise ValueErrorMsg(f"{c['label']} must be a number (or NA)")
            if key in ("Bearing", "VesHdg", "AnHead"):
                # negative bearings count back from 360 (−10 = 350), handy for relative bearings to port
                if not -360 <= v <= 360:
                    raise ValueErrorMsg(f"{c['label']} must be between −360 and 360 (−10 is the same as 350)")
                v = round(v % 360, 6) % 360
            if key == "Distance" and v < 0:
                raise ValueErrorMsg("Distance can't be negative")
            return (f"{v:g}"), None
        if t == "bool":
            on = s.lower() in ("1", "true", "yes", "y", "on", "x")
            if c.get("yesno"):                                      # 0.88: a template column: yes / no
                return ("yes" if on else "no"), None
            return ("1" if on else "0"), None
        if t == "datetime":
            if s.lower() == "now" and schema.is_custom(tab):        # 0.65: a custom table's Now
                return self.now().isoformat(timespec="seconds"), None
            return self.parse_datetime(s, row.get(key, "") or (row.get("DateTime", "") if key != "DateTime" else "")), None
        if t in ("link", "links"):                                  # 0.65: plain SightNo / EventNo
            return self._parse_links(c, s)
        if t == "choice" and c["list"] == "colors" and re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?", s):
            return s.lower(), None
        if t == "choice":
            opts = self.list_values(c["list"]) or []
            for o in opts:
                if o.lower() == s.lower():
                    return o, None
            by_code = self.label_of_code(c["list"], s)        # 0.75: a code (HUWH) stands for its entry's label
            if by_code:
                return by_code, None
            if schema.strict_list(c["list"]):
                raise ValueErrorMsg(f"{c['label']}: choose one of {', '.join(opts)}")
            return s, f"'{s}' isn't in {c['list']}.csv — saved anyway."
        if t == "multi":
            opts = self.list_values(c["list"]) or []
            out, unknown = [], []
            for part in s.split(";"):          # 0.87: only ; separates (an entry's name may have a comma)
                p = part.strip()
                if not p:
                    continue
                match = next((o for o in opts if o.lower() == p.lower()), None) or self.label_of_code(c["list"], p)
                if match is None:
                    unknown.append(p)
                    match = p
                if match not in out:
                    out.append(match)
            warn = f"Not in {c['list']}.csv: {', '.join(unknown)} — saved anyway." if unknown else None
            return "; ".join(out), warn
        return s.replace("\r", " ").replace("\n", " "), None

    def _parse_links(self, c: dict, s: str) -> tuple[str, str | None]:
        parts = [p for p in re.split(r"[;,\s]+", s.replace("#", "")) if p]
        pre = schema.TABS.get(c.get("target"), {}).get("prefix", "")      # 0.94: drones_1 typed for Drones' 1
        if pre:
            parts = [p[len(pre):] if p.upper().startswith(pre.upper()) and len(p) > len(pre) else p for p in parts]
        nums = []
        for p in parts:
            if c.get("target") != "sightings" and not p.isdigit():          # 0.94: a typed identifier (1B)
                if p not in nums:
                    nums.append(p)
                continue
            try:
                v = float(p)
            except ValueError:
                tgs = schema.TABS.get(c.get("target"), {})
                raise ValueErrorMsg(f"{c['label']}: {'numbers' if c['type'] == 'links' else 'a number'} "
                                    f"({'SigNo' if c.get('target') == 'sightings' else tgs.get('title', '') + ' ' + tgs.get('seq', '')})"
                                    f"{', separated by ;' if c['type'] == 'links' else ''}") from None
            if v != int(v) or v < 1:
                raise ValueErrorMsg(f"{c['label']}: whole numbers from 1")
            if str(int(v)) not in nums:
                nums.append(str(int(v)))
        if c["type"] == "link" and len(nums) > 1:
            raise ValueErrorMsg(f"{c['label']} links one row (a single number).")
        tg = c.get("target")
        key = "SightNo" if tg == "sightings" else schema.TABS.get(tg, {}).get("seq", "")     # 0.68: any table's number
        have = {r.get(key) for r in self.tables[tg].rows} if tg in self.tables else set()
        missing = [n for n in nums if n not in have]
        what = "sighting" if tg == "sightings" else f"{schema.TABS.get(tg, {}).get('title', tg)} row"
        warns = [f"{c['label']}: there's no {what} {', '.join(missing)} — saved anyway."] if missing else []
        # 0.69.1: unless the template allows links to resights, a resight's number becomes its first sighting's
        if tg == "sightings" and not self.cfg.settings.get("link_resights") and tg in self.tables:
            first = {r.get("SightNo"): str(r.get("ResightOf") or "").strip() for r in self.tables[tg].rows}
            moved = [(n, first[n]) for n in nums if first.get(n)]
            if moved:
                nums = list(dict.fromkeys(first.get(n) or n for n in nums))
                warns.append(f"{c['label']}: " + "; ".join(f"sighting {n} is a resight of {o}, so it links to {o}" for n, o in moved)
                             + " (links to resights are off: Template → Tables).")
        return "; ".join(nums), " ".join(warns) or None

    def _reference_coord(self, tab: str, row: dict, is_lat: bool):
        """A nearby coordinate (row's vessel position, else live GPS) used to pick
        the hemisphere when someone types a position without N/S/E/W."""
        keys = ("PlatformLat", "SigLat") if is_lat else ("PlatformLon", "SigLon")
        for k in keys:
            try:
                return float(row.get(k) or "x")
            except ValueError:
                continue
        if self.survey is not None and self.station:          # 0.48: the station's position
            return self.station[0] if is_lat else self.station[1]
        v = self.state.lat if is_lat else self.state.lon
        return v

    def parse_datetime(self, s: str, existing: str) -> str:
        tz = self.tz()
        s = s.strip()
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=tz)
            return dt.isoformat(timespec="seconds")
        except ValueError:
            pass
        m = re.fullmatch(r"(\d{1,2})[:.]?(\d{2})(?:[:.]?(\d{2}))?", s)
        if m:
            h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            if h > 23 or mi > 59 or se > 59:
                raise ValueErrorMsg("Time must be HH:MM or HH:MM:SS")
            base = None
            if existing:
                try:
                    base = datetime.fromisoformat(existing).astimezone(tz)
                except ValueError:
                    base = None
            base = base or self.now()
            return base.replace(hour=h, minute=mi, second=se).isoformat(timespec="seconds")
        raise ValueErrorMsg("Time must be HH:MM[:SS] or YYYY-MM-DD HH:MM[:SS]")

    def _parse_resight_of(self, s: str, row: dict) -> tuple[str, str | None]:
        """ResightOf: the SightNo of an earlier sighting of the same animals. One typed against a
        resight is linked to that resight's original, so every resight points at the first sighting."""
        k = resights._key(s)
        if not k.isdigit():
            raise ValueErrorMsg("ResNo must be the SigNo of the first sighting of these animals")
        if k == resights._key(row.get("SightNo")):
            raise ValueErrorMsg("A sighting can't be a resight of itself")
        rows = [r for r in self.table("sightings").rows if r.get("RowID") != row.get("RowID")]
        index = resights.by_sightno(rows)
        target = index.get(k)
        if target is None:
            raise ValueErrorMsg(f"There is no sighting {k} to be a resight of")
        me, cur, seen = resights._key(row.get("SightNo")), target, set()
        while True:                                 # follow the target's own links to its first sighting
            ref = resights._key(cur.get("ResightOf"))
            if ref and ref == me:
                raise ValueErrorMsg(f"Sighting {k} is itself a resight of this sighting")
            nxt = index.get(ref) if ref else None
            if nxt is None or id(nxt) in seen:
                break
            seen.add(id(nxt))
            cur = nxt
        ok = resights._key(cur.get("SightNo"))
        if ok != k:
            return ok, f"Sighting {k} is a resight of {ok}, so this row is linked to {ok}, the first sighting."
        return k, None

    def add_resight(self, row_id: str) -> dict:
        """A new sighting row for another look at the animals of row_id: linked to their first
        sighting, with the species, number, calves, number and ID confidence and FieldID copied
        from the row chosen (the latest resight, if it's a resight itself)."""
        t = self.table("sightings")
        try:
            row = t.get(row_id)
        except KeyError:
            raise ValueErrorMsg("That sighting no longer exists.")
        orig = resights.original_of(row, t.rows)
        if not resights._key(orig.get("SightNo")):
            raise ValueErrorMsg("That sighting has no SigNo to link a resight to.")
        prefill = {k: row.get(k, "") for k in resights.COPIED if row.get(k, "") != ""}
        prefill["ResightOf"] = orig.get("SightNo")
        return self.new_row("sightings", prefill)

    # -- computed fields -----------------------------------------------------------
    def guessed_unit(self, distance) -> str | None:
        """0.62: the Unit Settings → General's guess gives a distance (None when guessing is off or it isn't a number)."""
        s = self.cfg.settings
        if not s.get("unit_guess"):
            return None
        try:
            d = float(distance)
        except (TypeError, ValueError):
            return None
        if d < float(s.get("unit_guess_below", 5)):
            return s.get("unit_guess_small") or "nm"
        if d > float(s.get("unit_guess_above", 5)):
            return s.get("unit_guess_large") or "m"
        unit = s.get("distance_unit", "nm")
        return None if schema.reticle_name(unit) else unit

    def _guess_unit(self, row: dict, changed: set[str]):
        """When Dist is typed and Unit isn't (in the same edit), guess Unit from the number, unless the row's Unit
        is one nobody would guess (a reticle reading, or a unit the guess doesn't use), which was chosen on purpose."""
        if "Distance" not in changed or "DistUnit" in changed:
            return
        g = self.guessed_unit(row.get("Distance"))
        if g is None:
            return
        s = self.cfg.settings
        cur = row.get("DistUnit") or ""
        if schema.reticle_name(cur):                   # a reticle reading: never guessed over
            return
        guessable = {s.get("unit_guess_small") or "nm", s.get("unit_guess_large") or "m", s.get("distance_unit", "nm"), ""}
        if cur in guessable:
            row["DistUnit"] = g

    # 0.92: not Gref (0.88–0.91: filled when Gstart or Gend had a bearing): the observer chooses it
    REFS = {"sightings": (("BrgRef", ("Bearing",)), ("AnHeadRef", ("AnHead",)), ("DistUnit", ("Distance",)))}

    def _fill_refs(self, tab: str, row: dict, changed: set[str]):
        """0.88: when a bearing (or distance) is given and its reference (or unit) is blank, the default goes in:
        Settings → General's bearing reference, or the distance unit (guessed from the distance when that's on)."""
        for ref, vals in self.REFS.get(tab, ()):
            if ref not in row or ref in changed or str(row.get(ref) or "").strip():
                continue
            if not any(k in changed and str(row.get(k) or "").strip() not in ("", "NA") for k in vals):
                continue
            if ref == "DistUnit":           # the default unit; guessed from the distance unless the default is a reticle
                dflt = self.cfg.settings.get("distance_unit", "nm")
                row[ref] = dflt if schema.reticle_name(dflt) else (self.guessed_unit(row.get("Distance")) or dflt)
            else:
                row[ref] = self.cfg.settings.get("bearing_reference", "M")
            changed.add(ref)

    def compute(self, tab: str, row: dict, changed: set[str], old: dict | None = None) -> list[str]:
        warnings = []
        self._fill_refs(tab, row, changed)
        if schema.is_custom(tab):
            self._copy_from_lists(tab, row, changed)
        if tab == "effort":
            self._glare_rule(row, changed)
        if tab == "sightings":
            self._guess_unit(row, changed)
            keys = {"Bearing", "BrgRef", "Distance", "DistUnit", "PlatformLat", "PlatformLon", "VesHdg", "Altitude"}
            b, d = row.get("Bearing", ""), row.get("Distance", "")
            if b == "" or d == "":
                # No bearing/distance: the animal is taken to be at the vessel, unless
                # someone typed (or picked on the map) the animal's position themselves.
                if changed & {"SigLat", "SigLon"}:
                    return warnings
                follows = (old is None or not old.get("SigLat")
                           or (old.get("SigLat") == old.get("PlatformLat") and old.get("SigLon") == old.get("PlatformLon"))
                           or bool(changed & {"Bearing", "Distance"}))
                if follows:
                    row["SigLat"], row["SigLon"] = row.get("PlatformLat", ""), row.get("PlatformLon", "")
                return warnings
            if changed & keys:
                try:
                    lat, lon = float(row["PlatformLat"]), float(row["PlatformLon"])
                except (TypeError, ValueError):
                    warnings.append("No vessel position on this row, so the animal's position "
                                    "can't be calculated.")
                    return warnings
                hdg = None
                try:
                    hdg = float(row.get("VesHdg") or "nan")
                    hdg = None if math.isnan(hdg) else hdg
                except ValueError:
                    pass
                ref = row.get("BrgRef") or self.cfg.settings.get("bearing_reference", "M")
                var = self.variation_at(lat, lon) if ref == "M" else None
                if ref == "C" and not 0 <= float(b) <= 12:
                    warnings.append("With Ref C the bearing is a clock bearing, 1 to 12 (3 = 90° to starboard, 12 = dead ahead). "
                                    "The animal's position wasn't calculated.")
                    return warnings
                true_b = geo.to_true_bearing(float(b), ref, hdg, var)
                if true_b is not None and ({"Bearing", "BrgRef"} & changed) and (w := self.cog_heading_warning(row)):
                    warnings.append(w[0].upper() + w[1:])            # 0.90: relative bearings with the GPS course
                if true_b is None:
                    warnings.append("Can't convert the bearing to true: " + (
                        "no magnetic variation available (set it in Settings)" if ref == "M"
                        else "no vessel heading on this row"))
                    return warnings
                unit = row.get("DistUnit") or self.cfg.settings.get("distance_unit", "nm")
                if schema.reticle_name(unit) is not None:
                    entry = self.reticle_entry(unit)
                    if entry is None:
                        warnings.append(f"There's no reticle “{schema.reticle_name(unit)}” in Template → Dropdowns → Reticles, so the animal's position wasn't calculated.")
                        return warnings
                    alt = row.get("Altitude") or self.platform()[1]
                    if not alt:
                        warnings.append("Set the platform altitude (Survey tab, or this row's Alt) to turn the reticle reading into a distance.")
                        return warnings
                    try:
                        dist_m = reticle.distance_m(float(d), self.alt_ft(alt), reticle.settings_for(entry))
                    except reticle.ReticleError as e:
                        warnings.append(f"{e} The animal's position wasn't calculated.")
                        return warnings
                else:
                    dist_m = geo.to_meters(float(d), unit)
                slat, slon = geo.destination(lat, lon, true_b, dist_m)
                row["SigLat"], row["SigLon"] = f"{slat:.6f}", f"{slon:.6f}"
        return warnings

    def _fill_bearing_distance(self, row: dict):
        """Animal position given directly (e.g. picked on the map): fill in the
        bearing (in the row's reference) and distance from the vessel to it."""
        try:
            vlat, vlon = float(row["PlatformLat"]), float(row["PlatformLon"])
            slat, slon = float(row["SigLat"]), float(row["SigLon"])
        except (KeyError, TypeError, ValueError):
            return
        true_b = geo.initial_bearing(vlat, vlon, slat, slon)
        ref = row.get("BrgRef") or self.cfg.settings.get("bearing_reference", "M")      # 0.88: blank until given
        if ref == "M":
            var = self.variation_at(vlat, vlon)
            if var is None:
                ref, b = "T", true_b
            else:
                b = true_b - var
        elif ref in ("R", "C"):
            try:
                b = true_b - float(row.get("VesHdg") or "x")
            except ValueError:
                ref, b = "T", true_b
            if ref == "C":                          # to the nearest hour, 1–12
                b = (round((b % 360) / 30) % 12) or 12
        else:
            b = true_b
        dm = geo.haversine_m(vlat, vlon, slat, slon)
        unit = row.get("DistUnit") or self.cfg.settings.get("distance_unit", "nm")       # 0.88: blank until given
        row["DistUnit"] = unit
        d = None
        if schema.reticle_name(unit) is not None:
            alt = row.get("Altitude") or self.platform()[1]
            entry = self.reticle_entry(unit)
            try:
                d = reticle.reading_for(dm, self.alt_ft(alt), reticle.settings_for(entry)) if alt and entry else None
            except (ValueError, ZeroDivisionError):
                d = None
            if d is None or d < 0:                 # no reading for it (marks, no altitude): give it in meters
                unit, d = "m", dm
                row["DistUnit"] = "m"
        else:
            d = dm / geo.UNIT_TO_M.get(unit, 1852.0)
        row["BrgRef"] = ref
        row["Bearing"] = f"{b:.0f}" if ref == "C" else f"{b % 360:.0f}"
        row["Distance"] = f"{d:.3g}" if d < 100 else f"{d:.0f}"

    # -- row operations --------------------------------------------------------------
    def table(self, tab: str) -> Table:
        if tab not in self.tables:
            raise ValueErrorMsg(f"Unknown tab {tab}")
        return self.tables[tab]

    # -- 0.65: custom tables: undo groups, links (0.68: no owned events: Events is made from the tables) ----------
    def _group(self, *pairs):
        """Operations in several tables that undo and redo together (e.g. a flight and its event)."""
        if not hasattr(self, "_groups"):
            self._groups = {}
        g = list(pairs)
        for _tab, op in g:
            self._groups[id(op)] = g

    def _group_follow(self, tab: str, op, fn: str) -> list[str]:
        """After undo/redo of op in tab, do the same to the other operations of its group (if they're next)."""
        done = []
        for tab2, op2 in (getattr(self, "_groups", {}) or {}).get(id(op), []):
            if op2 is op or tab2 not in self.tables:
                continue
            t2 = self.tables[tab2]
            stack = t2.undo_stack if fn == "undo" else t2.redo_stack
            # 0.110: the step may be under other people's later steps; skipped if they changed its row
            if any(o is op2 for o in stack) and not (fn == "undo" and t2.blocked_by(op2)):
                self._write(lambda t2=t2, op2=op2: getattr(t2, fn)(op=op2))
                done.append(tab2)
        return done

    @staticmethod
    def _fmt_span(sec: float) -> str:
        sec = int(round(sec))
        sign = "−" if sec < 0 else ""
        sec = abs(sec)
        h, rem = divmod(sec, 3600)
        m, s_ = divmod(rem, 60)
        return f"{sign}{h}:{m:02d}:{s_:02d}" if h else f"{sign}{m}:{s_:02d}"

    def derive_columns(self, tab: str) -> bool:
        """A custom table's worked-out columns: a duration between two times, the time since the previous
        row of the same group. Saved in the CSV, without undo entries."""
        t = self.tables.get(tab)
        cols = [c for c in schema.TABS[tab]["columns"] if c.get("derive")]
        if not t or not cols or not t.rows:
            return False
        changed = False
        for c in cols:
            d = c["derive"]
            if "position_at" in d and len(d["position_at"]) == 2:
                # 0.89: the platform's latitude or longitude at the time in another column, from the trackline
                # (between the track points either side of it; blank more than 60 s outside the track)
                src, which = d["position_at"]
                for r in t.rows:
                    when = parse_time(r.get(src, ""))
                    pos = self.position_at(when) if when else None          # 0.112: the cached trackline
                    v = f"{pos[0 if which == 'lat' else 1]:.6f}" if pos else ""
                    if r.get(c["key"], "") != v:
                        r[c["key"]], changed = v, True
            elif "duration" in d and len(d["duration"]) == 2:
                a, b = d["duration"]
                for r in t.rows:
                    ta, tb = parse_time(r.get(a, "")), parse_time(r.get(b, ""))
                    v = self._fmt_span((tb - ta).total_seconds()) if ta and tb else ""
                    if r.get(c["key"], "") != v:
                        r[c["key"]], changed = v, True
            elif d.get("from_link") and len(d["from_link"]) == 2:
                # 0.102: a value of the row a link column points at (a sighting's Field ID), kept up to date
                src, fld = d["from_link"]
                sc = schema.column(tab, src) or {}
                tg = sc.get("target") or "sightings"
                key = "SightNo" if tg == "sightings" else schema.TABS.get(tg, {}).get("seq", "")
                by = {str(r.get(key)): r for r in (self.tables[tg].rows if tg in self.tables else [])}
                for r in t.rows:
                    lr = by.get(str(r.get(src, "")).strip())
                    v = str(lr.get(fld, "") or "") if lr else ""
                    if r.get(c["key"], "") != v:
                        r[c["key"]], changed = v, True
            elif d.get("surfacing") and len(d["surfacing"]) >= 2:
                # 0.115: a follow's surfacings: per group (sighting, Field ID), in time order, a first blow (or a
                # blow outside a surfacing) starts one, a dive ends it, End stops the follow. Time up on the dive,
                # time down on the first blow after a dive, the blow count on each blow and on the dive.
                what, evc, grp = d["surfacing"][0], d["surfacing"][1], d["surfacing"][2:]
                vals = self.surfacing_values(t.rows, evc, grp)
                for i, r in enumerate(t.rows):
                    v = vals[i].get(what, "")
                    if r.get(c["key"], "") != v:
                        r[c["key"]], changed = v, True
            elif "since_prev" in d:
                grp = d["since_prev"]
                last: dict = {}
                order = sorted(((parse_time(r.get("DateTime", "")), i) for i, r in enumerate(t.rows)), key=lambda x: (x[0] is None, x[0] or 0, x[1]))
                for when, i in order:
                    r = t.rows[i]
                    gk = tuple(r.get(g, "") for g in grp)
                    v = ""
                    if when is not None and gk in last:
                        v = self._fmt_span((when - last[gk]).total_seconds())
                    if when is not None:
                        last[gk] = when
                    if r.get(c["key"], "") != v:
                        r[c["key"]], changed = v, True
        if changed:
            self._write(t.save)
        return changed

    def surfacing_values(self, rows: list[dict], evc: str, grp: list[str]) -> list[dict]:
        """0.115: for each row, {"up", "down", "blows"} (blank where they don't apply): see derive_columns."""
        from .tables import follow_kind
        out = [{} for _ in rows]
        order = sorted(((parse_time(r.get("DateTime", "")), i) for i, r in enumerate(rows)), key=lambda x: (x[0] is None, x[0] or 0, x[1]))
        st: dict = {}                     # group → {"state": None|"up"|"down", "since": time, "blows": n}
        for when, i in order:
            if when is None:
                continue
            r = rows[i]
            g = st.setdefault(tuple(str(r.get(k, "")).strip() for k in grp), {"state": None, "since": None, "blows": 0})
            kind = follow_kind(r.get(evc, ""))
            if kind == "first" or (kind == "blow" and g["state"] != "up"):
                if g["state"] == "down" and g["since"] is not None:
                    out[i]["down"] = self._fmt_span((when - g["since"]).total_seconds())
                g.update(state="up", since=when, blows=1)
                out[i]["blows"] = "1"
            elif kind == "blow":
                g["blows"] += 1
                out[i]["blows"] = str(g["blows"])
            elif kind == "dive":
                if g["state"] == "up" and g["since"] is not None:
                    out[i]["up"] = self._fmt_span((when - g["since"]).total_seconds())
                    out[i]["blows"] = str(g["blows"])
                g.update(state="down", since=when, blows=0)
            elif kind == "end":
                g.update(state=None, since=None, blows=0)
        return out

    def _copy_from_lists(self, tab: str, row: dict, changed: set[str]):
        """0.102: columns copied from the list entry chosen in another column (a catalog's Name, Sex…): copied when
        that column is set or changed, and kept (a later change to the list doesn't change rows already recorded)."""
        for c in schema.TABS[tab]["columns"]:
            fl = (c.get("derive") or {}).get("from_list")
            if not fl or fl[0] not in changed:
                continue
            row[c["key"]] = self.list_entry_value(tab, fl[0], row.get(fl[0], ""), fl[1])

    def list_entry_value(self, tab: str, col: str, value: str, field: str) -> str:
        """The `field` of the entry named `value` in the list of tab's choice column `col` ("" if none)."""
        sc = schema.column(tab, col)
        v = str(value or "").strip().lower()
        if not sc or not sc.get("list") or not v:
            return ""
        for e in self.cfg.lists.get(sc["list"], []):
            if str(e.get("name", "")).strip().lower() == v:
                return str(e.get(field, "") or "")
        return ""

    def link_refs(self, tab: str, number: str) -> list[dict]:
        """The cells that point at this SightNo / EventNo: custom tables' link columns, and (sightings) the
        resights of an original. [{tab, row_id, column}]"""
        out = []
        number = str(number)
        for k in schema.CUSTOM:
            for c in schema.TABS[k]["columns"]:
                if c["type"] in ("link", "links") and c.get("target") == tab:
                    for r in self.tables[k].rows:
                        if number in [x.strip() for x in str(r.get(c["key"], "")).split(";")]:
                            out.append({"tab": k, "row_id": r["RowID"], "column": c["key"]})
        if tab == "sightings":
            for r in self.tables["sightings"].rows:
                if str(r.get("ResightOf", "")) == number:
                    out.append({"tab": "sightings", "row_id": r["RowID"], "column": "ResightOf"})
        return out

    def _relink(self, tab: str, old: str, new: str, first_op) -> int:
        """Point every cell that linked to old (SightNo / EventNo) at new, grouped with the renumbering."""
        refs = self.link_refs(tab, old)
        pairs = [(tab, first_op)]
        touched = set()
        for ref in refs:
            t = self.tables[ref["tab"]]
            r = dict(t.get(ref["row_id"]))
            parts = [x.strip() for x in str(r.get(ref["column"], "")).split(";") if x.strip()]
            r[ref["column"]] = "; ".join(new if x == old else x for x in parts)
            n = len(t.undo_stack)
            self._write(lambda t=t, r=r, rid=ref["row_id"]: t.replace(rid, r))
            # 0.111 (code review L1): only a step this replace made joins the group: a replace that changed
            # nothing (the cell already read that way, or the same row listed twice) records none, and taking
            # the stack's top then grouped an unrelated earlier edit into the renumbering's Undo
            if len(t.undo_stack) > n:
                pairs.append((ref["tab"], t.undo_stack[-1]))
                touched.add(ref["tab"])
        if len(pairs) > 1:
            self._group(*pairs)
        for k in touched - {tab}:
            self.emit_tab(k)
        return len(refs)

    # -- 0.64: rows Spyhop keeps itself (the recordings): changed without undo entries -------------------
    def system_add(self, tab: str, row: dict) -> dict:
        t = self.table(tab)
        full = {c["key"]: c["default"] for c in schema.TABS[tab]["columns"]}
        full.update({k: "" if v is None else str(v) for k, v in row.items()})
        full["RowID"] = full.get("RowID") or uuid.uuid4().hex[:12]
        t.rows.append({k: str(full.get(k, "")) for k in t.header})
        t.undo_stack.clear()
        t.redo_stack.clear()
        self._write(t.save)
        self.emit_tab(tab)
        return t.rows[-1]

    def system_update(self, tab: str, row_id: str, fields: dict, emit: bool = True) -> dict | None:
        t = self.table(tab)
        try:
            r = t.get(row_id)
        except KeyError:
            return None
        r.update({k: "" if v is None else str(v) for k, v in fields.items() if k in r})
        t.undo_stack.clear()
        t.redo_stack.clear()
        self._write(t.save)
        if emit:
            self.emit_tab(tab)
        return r

    def forget_recording(self, recno) -> int:
        """0.67.1: a deleted recording: rows (and the rows kept in Undo / Redo) that point to it lose their Voice link
        and flags, without a new undo step. Returns how many rows changed."""
        want = str(recno)

        def scrub(x):
            n = 0
            if isinstance(x, dict):
                if "Voice" in x and voice_parse.flags(x.get("Voice"))["rec"] == want:
                    x["Voice"] = ""
                    n += 1
                for v in x.values():
                    if isinstance(v, (dict, list, tuple)):
                        n += scrub(v)
            elif isinstance(x, (list, tuple)):
                for v in x:
                    n += scrub(v)
            return n

        changed = 0
        for tab in schema.voice_tabs():
            t = self.tables.get(tab)
            if not t:
                continue
            n = sum(scrub(r) for r in t.rows)
            scrub(t.undo_stack)
            scrub(t.redo_stack)
            if n:
                changed += n
                self._write(t.save)
                self.emit_tab(tab)
        return changed

    def system_delete(self, tab: str, row_id: str):
        t = self.table(tab)
        try:
            i = t.index_of(row_id)
        except KeyError:
            return
        t.rows.pop(i)
        t.undo_stack.clear()
        t.redo_stack.clear()
        self._write(t.save)
        self.emit_tab(tab)

    @staticmethod
    def row_label(tab: str, row: dict) -> str:
        """How a recording names the row it made: Sighting 12, Event 3, Effort 14:02:11."""
        if tab == "sightings":
            return f"Sighting {row.get('SightNo', '')}"
        if tab == "effort":
            return f"Effort {(row.get('DateTime') or '')[11:19]}"
        spec = schema.TABS.get(tab, {})                  # 0.68: a custom table's row: "Drones D3"
        n, pre = row.get(spec.get('seq') or '', ''), spec.get('prefix', '')
        return f"{pre}{n}" if pre and n else f"{spec.get('title', tab)} {n}".strip()      # 0.94: drones_3

    def resolve_link(self, text: str) -> tuple[str, str] | None:
        """0.122: the row a Link cell names (Sighting 12, biopsy_3, Effort 14:02:11, or a sighting's bare SigNo), as
        (table, RowID); None for a blank cell. ValueErrorMsg when no row has that name."""
        want = re.sub(r"\s+", " ", str(text or "")).strip()
        if not want:
            return None
        low = want.lower()
        if want.isdigit():
            low = f"sighting {want}"
        for tab in schema.voice_tabs():
            t = self.tables.get(tab)
            for r in (t.rows if t else []):
                if self.row_label(tab, r).lower() == low:
                    return tab, r["RowID"]
        raise ValueErrorMsg(f"No row is called “{want}”: pick one from the list (Sighting 12, biopsy_3…), or clear the cell.")

    def set_link(self, tab: str, row_id: str, text: str) -> dict:
        """0.122: an Audio or Images row's Link typed or picked in its cell: the row it's linked to (blank: none).
        Kept with the row (not an undo step, as Change link… was)."""
        link = self.resolve_link(text)
        if tab == "images":
            from . import images
            return images.relink(self, row_id, *(link or ("", "")))
        t = self.table("recordings")
        try:
            r = t.get(str(row_id))
        except KeyError:
            raise ValueErrorMsg("That recording isn't in the table.") from None
        r["LinkedTab"], r["LinkedRowID"] = link or ("", "")
        if link is None:
            r["Row"] = ""
            if r.get("Status") == "no-row":
                r["Status"] = "transcribed" if r.get("Transcript") else "saved"
        self._write(t.save)
        self.voice_links()
        self.emit_tab("recordings")
        return r

    def voice_links(self):
        """Keep each recording's Row and Status in step with its row: deleted (or undone) → no-row; back → saved."""
        t = self.tables.get("recordings")
        if not t or not t.rows:
            return
        changed = False
        for r in t.rows:
            tab, rid = r.get("LinkedTab"), r.get("LinkedRowID")
            if tab not in schema.voice_tabs() or not rid:
                continue
            try:
                row = self.tables[tab].get(rid)
            except KeyError:
                row = None
            if row is None and r.get("Status") not in ("no-row", "recording"):
                r["Status"], changed = "no-row", True
            elif row is not None:
                label = self.row_label(tab, row)
                st = r.get("Status")
                if st == "no-row":
                    r["Status"], changed = ("filled" if r.get("Transcript") else "saved"), True
                    st = r["Status"]
                if st in ("filled", "checked"):          # 0.66: checked once no flag is left on its row
                    want = "filled" if voice_parse.flagged(row.get("Voice")) else "checked"
                    if st != want:
                        r["Status"], changed = want, True
                if r.get("Row") != label:
                    r["Row"], changed = label, True
        if changed:
            self._write(t.save)
            self.emit({"type": "tab", "tab": "recordings", "rows": t.rows,
                       "can_undo": bool(t.undo_stack), "can_redo": bool(t.redo_stack)})

    def _write(self, fn):
        try:
            return fn()
        except WriteError as e:
            self.emit({"type": "notice", "level": "error", "text": str(e)})
            return None

    def _require_survey(self, tab: str):
        if tab != "marks" and self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)

    def _check_effort_value(self, t: Table, index: int, value: str, adding: bool):
        n = len(t.rows) + (1 if adding else 0)
        if index == 0 and value != "Start":
            raise ValueErrorMsg("The first Effort row must be Start — it marks when the survey began.")
        if value == "Start" and index != 0:
            raise ValueErrorMsg("Only the first Effort row can be Start.")
        if value == "End" and index != n - 1:
            raise ValueErrorMsg("Only the last Effort row can be End. "
                                "To end the survey, use End survey in the Survey tab.")

    def new_row(self, tab: str, prefill: dict | None = None, lat=None, lon=None, _allow_start=False,
                _index: int | None = None, _extra: dict | None = None, _row_id: str | None = None) -> dict:
        """A new row with the time and position now (prefill may give others). _index: insert it there,
        copying forward from the row before it and not using the live GPS (insert_row). _extra (0.64, voice):
        values set as they are, read-only columns included (the press time, the Voice link).
        0.68: a row "for Events" goes to the Events table (Events itself is made from the tables)."""
        if tab == "events":
            tab = self._events_target()
        self._require_survey(tab)
        if tab != "marks" and self.survey_ended() and _index is None:     # inserting to fix a gap is allowed
            raise ValueErrorMsg("This survey has ended, so no rows can be added. To continue it, "
                                "delete its End row in the Effort tab (or Undo).")
        t = self.table(tab)
        spec = schema.TABS[tab]
        row = {c["key"]: c["default"] for c in spec["columns"]}
        v = self.vessel()
        has_fix = v["has_fix"]
        warnings = []
        at = len(t.rows) if _index is None else _index
        if tab == "effort" and t.rows and at > 0:
            prev = t.rows[at - 1]
            for c in spec["columns"]:
                if c["copy"] and c["type"] != "id":
                    row[c["key"]] = prev.get(c["key"], "")
            if not schema.is_effort_choice(row.get("Effort")):
                row["Effort"] = ""          # after Start, choose ON (or a kind of on effort) or OFF
        if tab == "effort" and not t.rows:
            row["Effort"] = "Start"
        if schema.is_custom(tab) and t.rows and at > 0:             # 0.65: copy forward from the row before
            prev = t.rows[at - 1]
            for c in spec["columns"]:
                if c["copy"] and c["key"] in prev and c["key"] != "RowID" and c["type"] not in ("seq", "hidden") \
                        and not c.get("readonly"):
                    row[c["key"]] = prev.get(c["key"], "")
        if "DateTime" in row:
            row["DateTime"] = self.now().isoformat(timespec="seconds")
        pos_keys = ("Lat", "Lon") if tab == "marks" else ("PlatformLat", "PlatformLon")   # 0.89: a waypoint's own position
        if lat is not None and lon is not None:
            row[pos_keys[0]], row[pos_keys[1]] = f"{float(lat):.6f}", f"{float(lon):.6f}"
        elif _index is not None:
            pass                            # an inserted row: its position comes from prefill
        elif has_fix:
            row[pos_keys[0]], row[pos_keys[1]] = f"{v['lat']:.6f}", f"{v['lon']:.6f}"
        else:
            warnings.append("No GPS fix — position left blank.")
        if "VesHdg" in row and has_fix and v.get("best_heading") is not None and _index is None:
            row["VesHdg"] = f"{v['best_heading']:.0f}"
        # 0.88: a bearing's reference and a distance's unit stay blank until the bearing or distance is given
        # (compute → _fill_refs); 0.1–0.87 filled them in on every new row
        if "Altitude" in row:
            row["Altitude"] = self.platform()[1]
        if spec.get("seq"):
            row[spec["seq"]] = str(t.next_seq(spec["seq"]))
        if tab == "marks":
            row["Name"] = f"WP{len(t.rows) + 1}"
        changed = set()
        for k, raw in (prefill or {}).items():
            if schema.column(tab, k) is None or schema.column(tab, k).get("readonly"):
                continue
            val, w = self.parse_value(tab, k, raw, row)
            row[k] = val
            changed.add(k)
            if w:
                warnings.append(w)
        for k, v in (_extra or {}).items():
            if k in row and k != "RowID":
                row[k] = "" if v is None else str(v)
        if tab == "sightings" and {"SigLat", "SigLon"} <= changed and not row.get("Bearing"):
            self._fill_bearing_distance(row)
        self._fill_instruments(tab, row, changed | set(_extra or {}))        # 0.79
        warnings += self.compute(tab, row, changed)
        if tab == "effort":
            if row.get("Effort") == "Start" and t.rows and not _allow_start:
                raise ValueErrorMsg("Only the first Effort row can be Start.")
            self._check_effort_value(t, at, row.get("Effort", ""), adding=True)
        if _row_id:
            row["RowID"] = _row_id
        added = self._write(lambda: t.add(row, at))
        if tab == "effort":
            self._sync_tracking()
        self.emit_tab(tab)
        return {"row": added or row, "warnings": warnings}

    # -- 0.79: columns filled from instruments (spyhop/fill.py) ---------------------------------------------------
    def _fill_instruments(self, tab: str, row: dict, typed: set):
        """Fill the row's instrument columns that weren't typed: from the latest reading (at most fill.MAX_AGE_S
        old), or, for a row added for a past time, from the survey's instrument record near its time. Marks the
        cells in the Voice column: i (filled) or n (no reading). An inserted row's note says what came from the
        record."""
        # (0.80–0.83: a reading could be set to be typed in on a computer; 0.84: a team that types a reading in gives
        # the template an ordinary number column for it)
        cols = [c for c in schema.TABS[tab]["columns"] if c.get("fill") and c["key"] not in typed]
        # 0.82: Settings → General → New sightings' Alt: the GPS altitude, else the default observer altitude
        if self.cfg.settings.get("altitude_source") == "gps" and "Altitude" in row and "Altitude" not in typed:
            cols.append({"key": "Altitude", "label": "Alt", "fill": {"instrument": "gps_alt"},
                         "unit": "m" if self.cfg.settings.get("altitude_unit") == "m" else "ft", "default": self.platform()[1]})
        if not cols:
            return
        when = parse_time(row.get("DateTime", "")) if row.get("DateTime") else None
        now_wall = time.time()
        past = when is not None and abs(when.timestamp() - self.now().timestamp()) > fill.MAX_AGE_S
        filled, missing, from_record = [], [], []
        inst = self.decoder.inst
        for c in cols:
            key, unit = c["fill"]["instrument"], c.get("unit") or ""
            value = None
            if past:
                pts = (getattr(self, "inst_hist", {}).get(key) or {}).get("points") or []
                if pts:
                    target = when.timestamp()
                    i = bisect.bisect_left(pts, (target, float("-inf")))
                    near = [pts[j] for j in (i - 1, i) if 0 <= j < len(pts) and abs(pts[j][0] - target) <= fill.MAX_AGE_S]
                    if near:
                        value = min(near, key=lambda p: abs(p[0] - target))[1]
                        from_record.append(c)
            else:
                r = inst.get(key)
                if r is not None and isinstance(r.get("value"), (int, float)) and now_wall - r.get("t", 0) <= fill.MAX_AGE_S:
                    value = r["value"]
            if value is None:
                row[c["key"]] = c.get("default", "")
                missing.append(c["key"])
            else:
                row[c["key"]] = fill.text(value, key, unit)
                filled.append(c["key"])
        if "Voice" in row:
            f = voice_parse.flags(row.get("Voice"))
            f["i"] = [k for k in f["i"] if k not in missing] + filled
            f["n"] = [k for k in f["n"] if k not in filled] + missing
            row["Voice"] = voice_parse.flags_text(f)
        if from_record and str(row.get("Notes", "")).startswith("Inserted:"):
            what = ", ".join(c["label"].split(" (")[0] for c in from_record)
            row["Notes"] = f"{row['Notes'].rstrip()} {what} from the survey's instrument record."

    INSERT_METHODS = {"average": "averaged from the rows before and after",
                      "previous": "copied from the row before", "next": "copied from the row after",
                      "time": "at a time typed in"}

    def _track_index(self) -> dict:
        """0.112: the trackline parsed once: {"pts": [(time, lat, lon)], "times": [time], "cog": [(timestamp, cog)]},
        in time order. Kept until the track changes; points added since are parsed on their own (the track only
        grows at the end). Before, every lookup parsed every point's time: ~30 ms for a 10-hour track at 1 s."""
        points = self.track.points if self.track else []
        key = (id(self.track), id(points))
        c = getattr(self, "_track_cache", None)
        if c is None or c["key"] != key or c["n"] > len(points):
            c = {"key": key, "n": 0, "pts": [], "times": [], "cog": []}
        new = points[c["n"]:]
        if new:
            pts, cog = [], []
            for p in new:
                pt = parse_time(p.get("DateTime", ""))
                if pt is None:
                    continue
                try:
                    pts.append((pt, float(p["PlatformLat"]), float(p["PlatformLon"])))
                except (TypeError, ValueError, KeyError):
                    pass
                try:
                    cog.append((pt.timestamp(), float(p.get("COG") or "") % 360))
                except ValueError:
                    pass
            pts.sort(key=lambda x: x[0])
            cog.sort(key=lambda x: x[0])
            all_pts = c["pts"] + pts
            all_cog = c["cog"] + cog
            if c["pts"] and pts and pts[0][0] < c["pts"][-1][0]:
                all_pts.sort(key=lambda x: x[0])         # a point out of order (rare): sort the lot
            if c["cog"] and cog and cog[0][0] < c["cog"][-1][0]:
                all_cog.sort(key=lambda x: x[0])
            # a new dict (never changed in place): a frozen copy of the recorder shares the old one
            c = {"key": key, "n": len(points), "pts": all_pts, "times": [x[0] for x in all_pts], "cog": all_cog}
            self._track_cache = c
        elif c is not getattr(self, "_track_cache", None):
            self._track_cache = c
        return c

    def _track_points(self) -> list[tuple]:
        """0.89: the trackline as [(time, lat, lon)], in time order (0.112: cached; don't change the list)."""
        return self._track_index()["pts"]

    @staticmethod
    def _position_from(pts: list[tuple], when: datetime, slack: float = 60, times: list | None = None) -> tuple[float, float] | None:
        """0.89: the position at a time from track points: in proportion between the two either side; within
        `slack` seconds before the first or after the last, that point; else None."""
        if not pts or when is None:
            return None
        if when <= pts[0][0]:
            return (pts[0][1], pts[0][2]) if (pts[0][0] - when).total_seconds() <= slack else None
        if when >= pts[-1][0]:
            return (pts[-1][1], pts[-1][2]) if (when - pts[-1][0]).total_seconds() <= slack else None
        i = bisect.bisect_right(times if times is not None else [p[0] for p in pts], when)
        (t0, a0, b0), (t1, a1, b1) = pts[i - 1], pts[i]
        f = 0.0 if t1 == t0 else (when - t0) / (t1 - t0)
        return a0 + (a1 - a0) * f, b0 + (b1 - b0) * f

    def position_at(self, when: datetime, slack: float = 60) -> tuple[float, float] | None:
        """0.112: _position_from over the cached trackline."""
        c = self._track_index()
        return self._position_from(c["pts"], when, slack, c["times"])

    def track_position_at(self, when: datetime) -> tuple[float, float] | None:
        """The platform's position at a time, from the trackline: between the two track points either side
        of it (in proportion), or the nearest point when it's before the first or after the last."""
        return self.position_at(when, slack=float("inf"))

    COG_HEADING_MSG = ("this bearing is relative to the bow (Ref {ref}), but there's no heading sensor (NMEA HDT/HDG) at "
                       "{when}, so it was turned into a true bearing with the GPS course over ground (COG). A slow or "
                       "drifting vessel's course can be far from the way its bow points: check the bearing, or take "
                       "true or magnetic bearings.")

    def heading_from_sensor(self, when: datetime | None) -> bool:
        """0.90: whether a heading sensor (gyro / compass: NMEA HDT, HDG) gave the heading at a time (within 60 s), rather
        than the GPS course over ground. None: now."""
        if when is None or abs(when.timestamp() - time.time()) <= 15:
            snap = self.state.snapshot()
            if snap.get("heading") is not None and snap.get("heading_updated") and time.time() - snap["heading_updated"] < 10:
                return True
            if when is None:
                return False
        pts = (getattr(self, "inst_hist", {}).get("heading_true") or {}).get("points") or []
        i = bisect.bisect_left(pts, (when.timestamp(), float("-inf")))
        return any(0 <= j < len(pts) and abs(pts[j][0] - when.timestamp()) <= 60 for j in (i - 1, i))

    def cog_heading_warning(self, row: dict) -> str | None:
        """0.90: on a shipboard survey, a sighting whose bearing is relative to the bow (Ref R or C) when the heading
        came from the GPS course, not a heading sensor: the message, else None."""
        ref = (row.get("BrgRef") or "").strip()
        if ref not in ("R", "C") or not str(row.get("Bearing") or "").strip() or self.platform()[0] != "Shipboard":
            return None
        when = parse_time(row.get("DateTime", ""))
        if self.heading_from_sensor(when):
            return None
        return self.COG_HEADING_MSG.format(ref=ref, when="that time")

    def heading_at(self, when: datetime) -> float | None:
        """0.84: the platform's heading at a time, for an inserted row (so relative bearings can be turned into true
        ones): the gyro / compass heading from the instrument record, else the course over ground (instrument record,
        else the trackline), within 60 s."""
        target = when.timestamp()
        for key in ("heading_true", "cog"):
            pts = (getattr(self, "inst_hist", {}).get(key) or {}).get("points") or []
            if pts:
                i = bisect.bisect_left(pts, (target, float("-inf")))
                near = [pts[j] for j in (i - 1, i) if 0 <= j < len(pts) and abs(pts[j][0] - target) <= 60]
                if near:
                    return min(near, key=lambda p: abs(p[0] - target))[1] % 360
        cog = self._track_index()["cog"]            # 0.112: the cached trackline, nearest point within 60 s
        i = bisect.bisect_left(cog, (target, float("-inf")))
        near = [cog[j] for j in (i - 1, i) if 0 <= j < len(cog) and abs(cog[j][0] - target) <= 60]
        return min(near, key=lambda p: abs(p[0] - target))[1] if near else None

    def _heading_prefill(self, tab: str, prefill: dict, when: datetime, src: list | None = None):
        """0.84: an inserted row's VesHdg: from the rows it's made from (their mean), else the heading at its time."""
        if schema.column(tab, "VesHdg") is None:
            return
        hs = []
        for r in src or []:
            try:
                hs.append(float(r.get("VesHdg") or ""))
            except ValueError:
                pass
        if src and len(hs) == len(src):
            x = sum(math.cos(math.radians(h)) for h in hs)
            y = sum(math.sin(math.radians(h)) for h in hs)
            h = math.degrees(math.atan2(y, x)) % 360
        else:
            h = self.heading_at(when)
        if h is not None:
            prefill["VesHdg"] = f"{h:.0f}"

    def _insert_at_time(self, tab: str, t, row_id: str, text: str) -> dict:
        """Insert a row at a time typed in, in time order, at the platform's position then (trackline)."""
        ref = t.get(row_id)
        if not str(text or "").strip():
            raise ValueErrorMsg("Type the time for the new row (e.g. 14:05 or 14:05:30).")
        when = parse_time(self.parse_datetime(str(text), ref.get("DateTime", "")))
        if when is None:
            raise ValueErrorMsg("That time couldn't be read: type it as 14:05 or 14:05:30.")
        at = len(t.rows)
        for k, r in enumerate(t.rows):
            rt = parse_time(r.get("DateTime", ""))
            if rt is not None and rt > when:
                at = k
                break
        if tab == "effort":
            if at == 0:
                raise ValueErrorMsg("That time is before the Start row: nothing can go before it.")
            if t.rows and t.rows[-1].get("Effort") == "End" and at >= len(t.rows):
                raise ValueErrorMsg("That time is after the End row: nothing can go after it.")
        tz = self.tz()
        hms = when.astimezone(tz).strftime("%H:%M:%S")
        prefill = {"DateTime": when.replace(microsecond=0).isoformat()}
        pos = self.track_position_at(when)
        warn = None
        if pos:
            prefill["PlatformLat"], prefill["PlatformLon"] = f"{pos[0]:.6f}", f"{pos[1]:.6f}"
            prefill["Notes"] = f"Inserted: time typed in ({hms}), position from the trackline at that time."
        else:
            prefill["Notes"] = f"Inserted: time typed in ({hms}); no trackline, so no position."
            warn = "There's no trackline to take the position from, so the position is blank."
        self._heading_prefill(tab, prefill, when)
        res = self.new_row(tab, prefill, _index=at)
        if warn:
            res["warnings"] = [warn, *res.get("warnings", [])]
        return res

    def insert_row(self, tab: str, row_id: str, method: str, where: str = "after", time_text: str = "") -> dict:
        """Insert a row before or after row_id, its time and position averaged from the rows either side
        of the gap, or copied from the row before or after it; or at a time typed in, in time order, at the
        platform's position then. A note says how."""
        self._require_survey(tab)
        t = self.table(tab)
        if method not in self.INSERT_METHODS:
            raise ValueErrorMsg("Choose how to fill in the time and position: average, previous, next or a time.")
        try:
            i = t.index_of(row_id)
        except KeyError:
            raise ValueErrorMsg("That row no longer exists.")
        if method == "time":
            return self._insert_at_time(tab, t, row_id, time_text)
        at = i + 1 if where == "after" else i
        before = t.rows[at - 1] if at > 0 else None
        after = t.rows[at] if at < len(t.rows) else None
        if tab == "effort" and at == 0:
            raise ValueErrorMsg("Nothing can go before the Start row: it marks when the survey began.")
        if tab == "effort" and before is not None and before.get("Effort") == "End":
            raise ValueErrorMsg("Nothing can go after the End row: it must be the last.")
        src = {"previous": [before], "next": [after], "average": [before, after]}[method]
        if any(r is None for r in src):
            raise ValueErrorMsg({"previous": "There is no row before it to copy from.", "next": "There is no row after it to copy from.",
                                 "average": "Averaging needs a row before and a row after."}[method])
        times = [parse_time(r.get("DateTime", "")) for r in src]
        if any(x is None for x in times):
            raise ValueErrorMsg("A row to take the time from has no time.")
        when = times[0] if len(times) == 1 else times[0] + (times[1] - times[0]) / 2
        prefill = {"DateTime": when.replace(microsecond=0).isoformat()}
        pts = [(r.get("PlatformLat"), r.get("PlatformLon")) for r in src if r.get("PlatformLat") not in (None, "") and r.get("PlatformLon") not in (None, "")]
        warn = None
        if len(pts) == len(src):
            prefill["PlatformLat"] = f"{sum(float(a) for a, _ in pts) / len(pts):.6f}"
            prefill["PlatformLon"] = f"{sum(float(b) for _, b in pts) / len(pts):.6f}"
        else:
            warn = "A row to take the position from has none, so the position is blank."
        tz = self.tz()
        hms = lambda x: x.astimezone(tz).strftime("%H:%M:%S")
        note = f"Inserted: time and position {self.INSERT_METHODS[method]} ({' and '.join(hms(x) for x in times)})."
        prefill["Notes"] = note
        self._heading_prefill(tab, prefill, when, src)
        res = self.new_row(tab, prefill, _index=at)
        if warn:
            res["warnings"] = [warn, *res.get("warnings", [])]
        return res

    def toggle_effort(self) -> dict:
        self._require_survey("effort")
        t = self.table("effort")
        last = t.rows[-1].get("Effort") if t.rows else ""
        if schema.is_on(last):
            return self.new_row("effort", {"Effort": schema.default_off()})
        # back on effort the way it was last on (ON, TRANSECT, … : the on-effort entries of the effort list)
        first = "ON" if "ON" in schema.ON_EFFORT else (schema.ON_EFFORT[0] if schema.ON_EFFORT else "ON")
        kind = next((r.get("Effort") for r in reversed(t.rows) if schema.is_on(r.get("Effort"))), first)
        return self.new_row("effort", {"Effort": kind})

    # 0.45: Glare None → Gstart and Gend (0.94: and Gref) are NA; any other glare → they're real bearings (NA isn't allowed,
    # and an NA left from None is cleared so they can be filled in). Error check flags them while blank.
    @staticmethod
    def _glare_rule(row: dict, changed: set[str]):
        g = (row.get("Glare") or "").strip()
        keys = ("GlareStart", "GlareEnd", "GlareRef")          # 0.94: Gref too
        if g.lower() == "none":
            if changed & set(keys) and "Glare" not in changed \
                    and any((row.get(k) or "NA") != "NA" for k in keys):
                raise ValueErrorMsg("Glare is None, so Gstart, Gend and Gref are NA: set Glare first.")
            for k in keys:
                row[k] = "NA"
        elif g and g.upper() != "NA":
            if changed & {"GlareStart", "GlareEnd"} and any(row.get(k) == "NA" for k in changed & {"GlareStart", "GlareEnd"}):
                raise ValueErrorMsg(f"Glare is {g}: Gstart and Gend are bearings (NA only when Glare is None).")
            if "Glare" in changed:                         # left from None: cleared so they can be filled in
                for k in keys:
                    if row.get(k) == "NA":
                        row[k] = ""

    def edit(self, tab: str, row_id: str, updates: dict, relink: bool = False) -> dict:
        """relink (0.65): a changed row number also changes every cell that linked to the old one
        (custom tables' links, an original's resights), as one undo step.
        0.68: an edit to an Events row (e.g. its marker moved on the map) is made to its own row."""
        if tab == "events":
            tab, row_id, updates = self._event_source(row_id, updates)
        self._require_survey(tab)
        if tab in ("recordings", "images") and "Row" in updates:      # 0.122: Link, typed or picked in its cell
            updates = dict(updates)
            res = self.set_link(tab, row_id, updates.pop("Row"))
            if not updates:
                return {"row": res, "warnings": []}
        t = self.table(tab)
        try:
            row = dict(t.get(row_id))
        except KeyError:
            raise ValueErrorMsg("That row no longer exists.")
        warnings = []
        changed = set()
        for k, raw in updates.items():
            if k == "RowID":
                continue
            c = schema.column(tab, k)
            if c and c.get("readonly"):
                raise ValueErrorMsg(f"{c['label']} is filled in by Spyhop and can't be typed.")
            val, w = self.parse_value(tab, k, raw, row)
            if w:
                warnings.append(w)
            if row.get(k, "") != val:
                row[k] = val
                changed.add(k)
        warnings += self.compute(tab, row, changed, old=t.get(row_id))
        if changed and row.get("Voice") and voice_parse.flagged(row["Voice"], voice_parse.ALL_KEYS) & changed:
            # 0.66: an edited cell is checked; 0.79: and no longer the instrument's
            row["Voice"] = voice_parse.clear_flags(row["Voice"], changed, voice_parse.ALL_KEYS)
        was_ended = tab == "effort" and self.survey_ended()
        if tab == "effort" and "Effort" in changed:
            self._check_effort_value(t, t.index_of(row_id), row.get("Effort", ""), adding=False)
        old_row = dict(t.get(row_id))
        n_before = len(t.undo_stack)
        shared = self._shared_fieldid(tab, row, changed)         # 0.89: one FieldID for a sighting and its resights
        if shared:
            new = self._write(lambda: t.replace_many({row_id: row, **shared}))[row_id]
            if new is not None and new == old_row:
                new = None
        else:
            new = self._write(lambda: t.replace(row_id, row))
        op = t.undo_stack[-1] if len(t.undo_stack) > n_before else None
        seq = schema.TABS[tab].get("seq")
        if relink and op is not None and (tab == "sightings" or schema.is_custom(tab)) and seq in changed and old_row.get(seq):
            self._relink(tab, old_row[seq], row.get(seq, ""), op)
        if tab == "effort":
            self._sync_tracking()
        if tab == "effort" and was_ended != self.survey_ended():
            self.emit({"type": "reload"})
        self.emit_tab(tab)
        return {"row": new or row, "warnings": warnings}

    def _shared_fieldid(self, tab: str, row: dict, changed: set) -> dict:
        """0.89: a sighting's FieldID is its animal group's: when it changes on any row of the group (the first
        sighting or a resight), or a row joins a group, the other rows take it. → {RowID: new row} for the others."""
        if tab != "sightings" or not ({"FieldID", "ResightOf"} & changed) or "FieldID" not in row:
            return {}
        from . import resights as R
        rows = [row if r["RowID"] == row["RowID"] else r for r in self.tables["sightings"].rows]
        orig = R.originals(rows)
        mine = orig.get(row["RowID"])
        group = [r for r in rows if orig.get(r["RowID"]) is mine and r["RowID"] != row["RowID"]]
        if not group:
            return {}
        fid = row.get("FieldID", "")
        if "FieldID" not in changed:                 # joined a group: the group's FieldID if it has one, else this row's
            have = (mine.get("FieldID") if mine is not row else "") or next((r.get("FieldID") for r in group if r.get("FieldID")), "")
            if have:
                row["FieldID"] = fid = have
        return {r["RowID"]: dict(r, FieldID=fid) for r in group if r.get("FieldID", "") != fid}

    # -- 0.66: values from speech, and their flags (the Voice column: voice_parse.flags) ------------------
    def voice_fill(self, tab: str, row_id: str, values: dict, flags: dict) -> dict:
        """Put values read from a recording into a row (one undo step), with the Voice column's flags
        (u: from voice, q: a guess, m: not heard). Values that don't parse are left out and flagged m.
        → {applied: {col: value}, skipped: {col: why}}"""
        self._require_survey(tab)
        t = self.table(tab)
        try:
            row = dict(t.get(row_id))
        except KeyError:
            raise ValueErrorMsg("That row no longer exists.") from None
        applied, skipped, changed = {}, {}, set()
        f = voice_parse.flags(row.get("Voice"))
        for k in ("u", "q", "m"):
            f[k] = [c for c in f[k] if c not in values and c not in (flags.get("m") or [])]
        for k, raw in values.items():
            c = schema.column(tab, k)
            if not c or c.get("readonly") or k in ("RowID", "Voice"):
                continue
            try:
                val, _w = self.parse_value(tab, k, raw, row)
            except ValueErrorMsg as e:
                skipped[k] = str(e)
                f["m"].append(k)
                continue
            if row.get(k, "") != val:
                row[k] = val
                changed.add(k)
            applied[k] = val
            f["q" if k in (flags.get("q") or []) else "u"].append(k)
        f["m"] += [k for k in flags.get("m") or [] if k not in applied and schema.column(tab, k)]
        self.compute(tab, row, changed, old=t.get(row_id))
        row["Voice"] = voice_parse.flags_text(f)
        if row != t.get(row_id):
            self._write(lambda: t.replace(row_id, row))
            self.emit_tab(tab)
        return {"applied": applied, "skipped": skipped}

    def voice_rebind(self, tab: str, row_id: str, recno, clear: list) -> dict:
        """0.70.2, Record again: the row is the new recording's (Voice rec=N, no flags), and the values in clear
        (filled by the last recording, never checked) are emptied. One undo step."""
        self._require_survey(tab)
        t = self.table(tab)
        try:
            row = dict(t.get(row_id))
        except KeyError:
            raise ValueErrorMsg("That row no longer exists.") from None
        changed = set()
        for k in clear:
            c = schema.column(tab, k)
            if c and not c.get("readonly") and row.get(k):
                row[k] = ""
                changed.add(k)
        self.compute(tab, row, changed, old=t.get(row_id))
        row["Voice"] = f"rec={recno}"
        self._write(lambda: t.replace(row_id, row))
        self.emit_tab(tab)
        return dict(t.get(row_id))

    def validate(self, tab: str, row_id: str, columns=None) -> dict:
        """Mark a row's voice values (or these columns') as checked: their flags are cleared (one undo step)."""
        self._require_survey(tab)
        t = self.table(tab)
        try:
            row = dict(t.get(row_id))
        except KeyError:
            raise ValueErrorMsg("That row no longer exists.") from None
        new = voice_parse.clear_flags(row.get("Voice"), set(columns) if columns else None)
        if new != (row.get("Voice") or ""):
            row["Voice"] = new
            self._write(lambda: t.replace(row_id, row))
            self.emit_tab(tab)
        return {"row": row}

    # -- 0.68: the Events tab is made from the tables whose rows are events --------------------------
    def _events_target(self) -> str:
        k = schema.event_table()
        if k is None:
            raise ValueErrorMsg("Events are kept in the template's tables: add the Events table "
                                "(Template → Tables → add a preset) for events with no table of their own.")
        return k

    def _event_source(self, row_id: str, updates: dict | None = None):
        """An Events row ("<table>:<RowID>") → (its table, its RowID, the updates in that table's columns)."""
        k, _, rid = str(row_id).partition(":")
        if k not in schema.event_tabs() or not rid:
            raise ValueErrorMsg("That event no longer exists.")
        spec = schema.TABS[k]
        out = {}
        for c, v in (updates or {}).items():
            if c == "EventType":
                if not spec.get("event_column"):
                    raise ValueErrorMsg(f"Every row of {spec['title']} is a {spec['event_type']}: its type can't change.")
                out[spec["event_column"]] = v
            elif c == "EventNo":
                v, pre = str(v), spec.get("prefix", "")
                out[spec["seq"]] = v[len(pre):] if pre and v.upper().startswith(pre.upper()) else v
            elif schema.column(k, c) is not None:
                out[c] = v
        return k, rid, out

    def delete(self, tab: str, row_id: str):
        """0.68: an Events row is deleted from its own table."""
        if tab == "events":
            tab, row_id, _ = self._event_source(row_id)
        self._require_survey(tab)
        t = self.table(tab)
        if tab == "effort" and t.rows and t.rows[0]["RowID"] == row_id:
            raise ValueErrorMsg("The Start row can't be deleted — it marks when the survey began.")
        was_ended = tab == "effort" and self.survey_ended()
        self._write(lambda: t.delete(row_id))
        if tab == "effort":
            self._sync_tracking()
        self.emit_tab(tab)
        if was_ended and not self.survey_ended():
            self.emit({"type": "reload"})

    def _undo_redo(self, tab: str, fn: str) -> bool:
        if schema.TABS.get(tab, {}).get("derived"):
            return False                     # 0.68: Events: undo in the table the row is in
        self._require_survey(tab)
        t = self.table(tab)
        before = self.survey_ended()
        rows_before = [dict(r) for r in t.rows]
        undo_before, redo_before = list(t.undo_stack), list(t.redo_stack)
        # 0.110 (code review H5): only the caller's own latest step (the laptop's windows are one author),
        # refused if someone else has changed that row since
        op = t.pick(fn, store.AUTHOR.get()[0])
        if op is None:
            return False
        try:
            ok = self._write(lambda: getattr(t, fn)(op=op))
        except store.UndoBlocked as e:
            raise ValueErrorMsg(str(e)) from None
        followed = self._group_follow(tab, op, fn) if ok and op is not None else []
        if tab == "effort" and ok and (not t.rows or t.rows[0].get("Effort") != "Start"):
            # never let undo/redo remove or change the Start row
            t.rows, t.undo_stack, t.redo_stack = rows_before, undo_before, redo_before
            self._write(t.save)
            self.emit_tab(tab)
            raise ValueErrorMsg("That would remove the Start row, which every survey needs.")
        if tab == "effort":
            self._sync_tracking()
        self.emit_tab(tab)
        for k in followed:                     # 0.65: the other half of a flight and its event, a renumbering…
            self.emit_tab(k)
        if tab == "effort" and before != self.survey_ended():
            self.emit({"type": "reload"})
        return bool(ok)

    def undo(self, tab: str) -> bool:
        return self._undo_redo(tab, "undo")

    def redo(self, tab: str) -> bool:
        return self._undo_redo(tab, "redo")

    def effort_intervals(self) -> list[tuple[datetime, datetime | None, str]]:
        rows = []
        for r in self.tables["effort"].rows:
            t = parse_time(r.get("DateTime", ""))
            if t is not None:
                rows.append((t, r.get("Effort", "")))
        rows.sort(key=lambda x: x[0])
        out = []
        for i, (t0, st) in enumerate(rows):
            t1 = rows[i + 1][0] if i + 1 < len(rows) else None
            out.append((t0, t1, st))
        return out

    def effort_at(self, when: datetime) -> str:
        state = ""
        for t0, t1, st in self.effort_intervals():
            if t0 <= when:
                state = st
            else:
                break
        return state

    def tick_tracker(self):
        s = self.cfg.settings
        if not s.get("tracking_enabled") or not self.survey_active():
            return
        if self._platform_cache_t < time.time() - 30:          # read the survey details at most every 30 s
            self._platform_cache = self.platform()[0]
            self._platform_cache_t = time.time()
        if self._platform_cache == "Stationary":                # it doesn't move: only Start and End points
            return
        interval = max(1, min(300, int(s.get("tracking_interval", 1) or 1)))
        now = time.time()
        if now - self._last_track_t < interval - 0.5:      # 0.47: the ticker runs about once a second (1 s points)
            return
        self._record_point()

    def _track_state(self, when: datetime) -> str:
        """Effort state in force at a time: Start, an on- or off-effort value, End or ERROR (OFF if unknown)."""
        st = self.effort_at(when)
        return st if st in schema.EFFORT_NAMES else schema.default_off()

    # -- trackline breaks (QC → Fix) ----------------------------------------------------
    def insert_track_break(self, t0_iso: str, t1_iso: str) -> dict:
        """Mark a GPS jump or loss between two track points: an ERROR row in the Effort table at
        the last good point (t0), and, unless an Effort row already follows within the break, a row
        at t1 that puts back the effort and conditions in force before it. Both are placed in
        time order. Off-effort time and distance then leave the break out."""
        self._require_survey("effort")
        t0, t1 = parse_time(t0_iso), parse_time(t1_iso)
        if t0 is None or t1 is None or t1 <= t0:
            raise ValueErrorMsg("That trackline break has no valid start and end time.")
        t = self.tables["effort"]
        timed = [(parse_time(r.get("DateTime", "")), i, r) for i, r in enumerate(t.rows)]
        before = [x for x in timed if x[0] is not None and x[0] <= t0]
        if not before:
            raise ValueErrorMsg("The break is before the survey's Start row.")
        state_row = max(before, key=lambda x: (x[0], x[1]))[2]
        st = state_row.get("Effort", "")
        if st == "End":
            raise ValueErrorMsg("The break is after the survey's End row.")
        if st == "ERROR" or any(x[0] is not None and t0 <= x[0] < t1 and x[2].get("Effort") == "ERROR" for x in timed):
            raise ValueErrorMsg("That break is already marked with an ERROR row.")

        def nearest_point(when):
            best, bd = None, None
            for p in self.track.points if self.track else []:
                pt = parse_time(p.get("DateTime", ""))
                if pt is None:
                    continue
                d = abs((pt - when).total_seconds())
                if bd is None or d < bd:
                    best, bd = p, d
            return best if bd is not None and bd <= 60 else None

        spec = schema.TABS["effort"]
        tz = self.tz()

        def make(when, effort, note):
            row = {c["key"]: c["default"] for c in spec["columns"]}
            for c in spec["columns"]:
                if c["copy"] and c["type"] != "id":
                    row[c["key"]] = state_row.get(c["key"], "")
            row["Effort"] = effort
            row["DateTime"] = when.astimezone(tz).isoformat(timespec="seconds")
            if spec.get("seq"):                          # 0.121: the next EffNo, as Add row and Insert row give
                row[spec["seq"]] = str(t.next_seq(spec["seq"]))
            p = nearest_point(when)
            if p:
                row["PlatformLat"], row["PlatformLon"] = p.get("PlatformLat", ""), p.get("PlatformLon", "")
            row["Notes"] = note
            return row

        def index_for(when):
            for i, r in enumerate(t.rows):
                rt = parse_time(r.get("DateTime", ""))
                if rt is not None and rt > when and i > 0:
                    return i
            n = len(t.rows)
            return n - 1 if n and t.rows[-1].get("Effort") == "End" else n

        hhmm = lambda x: x.astimezone(tz).strftime("%H:%M:%S")
        added = []
        # the ERROR row goes one second after the last track point before the break, so that in the
        # merged export (sorted by time) it comes after that point rather than tying with it
        last = None
        for p in self.track.points if self.track else []:
            pt = parse_time(p.get("DateTime", ""))
            if pt is not None and pt <= t0 and (last is None or pt > last):
                last = pt
        t_err = (last or t0) + timedelta(seconds=1)
        if t_err >= t1:
            t_err = t0
        err = make(t_err, "ERROR", f"Trackline break (GPS jump or loss) until {hhmm(t1)}, added by Error check → Fix.")
        r = self._write(lambda: t.add(err, index_for(t_err)))
        if r:
            added.append(r)
        follows = any(x[0] is not None and t0 < x[0] <= t1 for x in timed)
        if not follows:
            back = make(t1, st if schema.is_effort_choice(st) else "", f"Back after the trackline break from {hhmm(t0)}.")
            r = self._write(lambda: t.add(back, index_for(t1)))
            if r:
                added.append(r)
        self.emit_tab("effort")
        return {"added": len(added), "rows": added}

    def _record_point(self, effort: str | None = None):
        """Append one track point at the current GPS position."""
        v = self.vessel()
        if not v["has_fix"] or self.track is None or self.track.path is None:
            return
        self._last_track_t = time.time()
        when = self.now()
        p = {"DateTime": when.isoformat(timespec="seconds"), "PlatformLat": f"{v['lat']:.6f}",
             "PlatformLon": f"{v['lon']:.6f}",
             "SOG": "" if v["sog"] is None else f"{v['sog']:.1f}",
             "COG": "" if v["cog"] is None else f"{v['cog']:.0f}",
             "Effort": effort or self._track_state(when)}
        try:
            self.track.append(p)
        except OSError as e:
            self.emit({"type": "notice", "level": "error", "text": f"Track not saved: {e}"})
            return
        self.emit({"type": "track", "point": p})

    # -- export -------------------------------------------------------------------
    EXPORT_FORMATS = {
        "csv": "Separate CSV files",
        "merged": "Merged CSV file",
        "merged_combined": "Merged CSV file, resights combined",        # 0.89
        "events": "All events in one CSV file (made from the event tables)",       # 0.68
        "gpx": "GPX file",
        "geojson": "GeoJSON file",
        "html": "Summary report",
        "audio": "Voice recordings (audio)",            # 0.64: the survey's audio folder
        "audio_backup": "Whole-survey audio backup",    # 0.64: audio/continuous
        "images": "Images (files)",                     # 0.101: the survey's images folder (not thumbnails or deleted ones)
        "narwc": "NARWC Sightings and Effort Database file",     # 0.96: from Tools → NARWC (0.76–0.95); 0.124: its name
        "waypoints": "Waypoints",                       # 0.124: off by default (they belong to no survey)
    }
    # 0.124: folders in an export's zip (the rest at its top level)
    EXPORT_FOLDERS = {"csv": "separate_csv", "narwc": "narwc_export", "report": "reports"}
    REPORT_AS = ("html", "pdf")

    def _export_track(self) -> list[dict]:
        """Track points with Effort (Start / ON / OFF / End) recomputed from the final Effort table."""
        pts = []
        row_times = {t0 for t0, _, _ in self.effort_intervals()}
        err_times = {t for t in (parse_time(r.get("DateTime", "")) for r in self.tables["effort"].rows
                                 if r.get("Effort") == "ERROR") if t is not None}
        for p in self.track.points:
            q = dict(p)
            try:
                when = datetime.fromisoformat(p["DateTime"])
                # a point in the same second as an effort row keeps the state recorded at the time, except an
                # ERROR row's (0.83: Error check → Fix puts it one second after the last good point: the first bad one)
                if when in err_times:
                    q["Effort"] = "ERROR"
                elif not (when in row_times and q.get("Effort") in ("Start", "End", *schema.ON_EFFORT, *schema.OFF_EFFORT)):
                    q["Effort"] = self._track_state(when)
            except ValueError:
                pass
            pts.append(q)
        return pts

    def export(self, formats: list[str] | None = None, html: str | None = None,
               report_as: list[str] | None = None, html_pdf: str | None = None) -> Path:
        """Write the chosen formats to the export staging folder (0.117: removed once saved, downloaded or cancelled).

        One file comes back as itself; several files come back as one zip.
        formats: any of EXPORT_FORMATS (default: all but the summary, which the browser builds),
        plus "report:<file>" for each saved report in Template → Reports (saved as CSV).
        report_as: how the summary is saved: "html", "pdf" or both.
        html_pdf: the summary page made for printing (map fitted to the survey, a legend);
        the PDF of the summary uses it when given.
        """
        from . import reports as _reports
        if self.survey is None:
            raise ValueErrorMsg(self.NO_SURVEY)
        formats = list(formats) if formats is not None else ["csv", "merged", "gpx", "geojson"]
        report_defs = {f["file"]: f for f in _reports.load(self.cfg)[0]} if any(
            f.startswith("report:") for f in formats) else {}
        bad = [f for f in formats if f not in self.EXPORT_FORMATS
               and not (f.startswith("report:") and f.split(":", 1)[1] in report_defs)]
        report_as = [x for x in (report_as or ["html"]) if x in self.REPORT_AS] or ["html"]
        if bad:
            raise ValueErrorMsg(f"Unknown export format: {', '.join(bad)}")
        if not formats:
            raise ValueErrorMsg("Choose at least one format to export.")
        if "html" in formats and not (html or "").startswith("<!DOCTYPE html>"):
            raise ValueErrorMsg("The HTML summary is missing.")
        if "narwc" in formats and not self.narwc_available():
            raise ValueErrorMsg("The NARWC file is only for a survey recorded with a template that has the NARWC export switched on.")
        prefix = self.survey["prefix"]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        out = self.cfg.export_dir
        out.mkdir(parents=True, exist_ok=True)
        files: dict[str, bytes] = {}

        def csv_bytes(header, rows) -> bytes:
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=header, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in header})
            return buf.getvalue().encode("utf-8")

        pts = self._export_track()
        marks = "waypoints" in formats                  # 0.124: waypoints only when asked for
        sep, nar, rep = (self.EXPORT_FOLDERS[k] + "/" for k in ("csv", "narwc", "report"))
        if marks and not {"csv", "gpx", "geojson"} & set(formats):
            t = self.tables["marks"]                    # on its own: the waypoints CSV
            files[t.path.name] = csv_bytes([h for h in t.header if h != "RowID"], t.rows)
        if "csv" in formats:
            # data tables without the internal RowID column (only Spyhop's own files need it)
            for tab, t in self.tables.items():
                if tab == "marks" and not marks:
                    continue
                if t.path is not None and t.path.exists():
                    if tab in ("recordings", "images") and not t.rows:
                        continue
                    # 0.64: the Voice column only when the survey has voice rows
                    drop = {"RowID"} | ({"Voice"} if not any(r.get("Voice") for r in t.rows) else set())
                    files[sep + t.path.name] = csv_bytes([h for h in t.header if h not in drop], t.rows)
            mp = self._meta_path()
            if mp and mp.exists():
                # 0.73: the station position only for a Stationary survey (it means nothing for a moving platform)
                with open(mp, newline="", encoding="utf-8-sig") as fh:
                    mrows = list(csv.DictReader(fh))
                still = any(r.get("field") == "platform_type" and r.get("value") == "Stationary" for r in mrows)
                files[sep + mp.name] = csv_bytes(["field", "label", "value"],
                                           [r for r in mrows if still or r.get("field") not in ("platform_lat", "platform_lon")])
            files[sep + self.track.path.name] = csv_bytes(schema.TRACK_COLUMNS, pts)
            ip = self._inst_path()
            if ip and ip.exists():
                files[sep + ip.name] = ip.read_bytes()
            for xp in self._ext_files():                     # 0.43: each recorded external's track
                files[sep + xp.name] = xp.read_bytes()
            cp = self.checks.path()                          # 0.118: the checklists gone through
            if cp and cp.exists():
                files[sep + cp.name] = cp.read_bytes()
        if "events" in formats:                         # 0.68: the Events tab as a file
            hdr = [c["key"] for c in schema.TABS["events"]["columns"] if (not c.get("hidden") or c["key"] == "Table") and c["key"] != "RowID"]
            files[f"{prefix}_events.csv"] = csv_bytes(hdr, self.tables["events"].rows)
        if "merged" in formats:
            header, rows = self.merged_rows(pts)
            files[f"{prefix}_merged.csv"] = csv_bytes(header, rows)
        if "merged_combined" in formats:
            header, rows = self.merged_rows(pts, combined=True)
            files[f"{prefix}_merged_combined.csv"] = csv_bytes(header, rows)
        if "gpx" in formats:
            files[f"{prefix}.gpx"] = self.gpx(pts, marks).encode("utf-8")
        if "geojson" in formats:
            files[f"{prefix}.geojson"] = json.dumps(self.geojson(pts, marks)).encode("utf-8")
        for f in formats:
            if f.startswith("report:"):
                fd = report_defs[f.split(":", 1)[1]]
                files[f"{rep}{prefix}_report_{fd['file'][:-5]}.csv"] = _reports.to_csv(_reports.run(self, fd)).encode("utf-8")
        if "narwc" in formats:                          # 0.96: the CSV and its report, with the NARWC settings in force
            from . import narwc
            from .combine import clean as _combine
            from .narwc import fields as _nf
            res = narwc.export(self.cfg.survey_dir(prefix), _nf.clean_settings(self.cfg.settings.get("narwc_export") or {}),
                               prefix=prefix, combine=_combine(self.cfg.settings.get("resight_combine")))
            with zipfile.ZipFile(io.BytesIO(res["zip"])) as nz:
                for n in nz.namelist():                 # the CSV keeps the database's name; the report gets the survey's
                    files[nar + (f"{prefix}_{n}" if n.startswith("narwc_report") else n)] = nz.read(n)
        audio = self.cfg.survey_dir(prefix) / "audio"
        if "audio" in formats and audio.is_dir():          # 0.64: as they are, under audio/ (Paths: not read into memory)
            for f in sorted(audio.iterdir()):
                if f.is_file() and not f.name.startswith(".") and f.suffix in (".wav", ".flac", ".json", ".txt"):
                    files[f"audio/{f.name}"] = f
        imgs = self.cfg.survey_dir(prefix) / "images"
        if "images" in formats and imgs.is_dir():          # 0.101: the images and their sidecars, under images/
            for f in sorted(imgs.iterdir()):
                if f.is_file() and not f.name.startswith(".") and f.suffix in (".jpg", ".json"):
                    files[f"images/{f.name}"] = f
        if "audio_backup" in formats and (audio / "continuous").is_dir():
            for f in sorted((audio / "continuous").iterdir()):
                if f.is_file() and not f.name.startswith(".") and f.suffix in (".wav", ".flac", ".csv"):
                    files[f"audio/continuous/{f.name}"] = f
        pages: dict[str, str] = {}
        if "html" in formats:
            pages[f"{prefix}_summary"] = html
        for stem, page in pages.items():
            if "html" in report_as:
                files[f"{stem}.html"] = page.encode("utf-8")
            if "pdf" in report_as:
                printed = html_pdf if (stem == f"{prefix}_summary" and (html_pdf or "").startswith("<!DOCTYPE html>")) else page
                files[f"{stem}.pdf"] = _pdf_bytes(printed, 6000 if stem == f"{prefix}_summary" else 3000)

        if not files:
            raise ValueErrorMsg("There's nothing to export in what was chosen (e.g. no recordings).")
        if len(files) == 1 and not isinstance(next(iter(files.values())), Path):
            name, data = next(iter(files.items()))
            stem, _, ext = name.rpartition("/")[2].rpartition(".")     # a single file isn't put in a folder
            dest = out / f"{stem}_{stamp}.{ext}"
            tmp = dest.with_name(dest.name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
            return dest
        folder = f"{prefix}_export_{stamp}"
        dest = out / f"{folder}.zip"
        tmp = dest.with_suffix(".zip.tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(files):
                if isinstance(files[name], Path):
                    # audio is compressed already
                    z.write(files[name], f"{folder}/{name}", compress_type=zipfile.ZIP_STORED if files[name].suffix == ".flac" else zipfile.ZIP_DEFLATED)
                else:
                    z.writestr(f"{folder}/{name}", files[name])
        os.replace(tmp, dest)
        return dest

    # columns of the merged CSV, in order
    MERGED_SIGHTING = ["SightNo", "ResightOf", "Species", "Count", "Calves", "NumConf", "IDrel", "Behaviors", "Cue", "Observer",
                       "Bearing", "BrgRef", "Distance", "DistUnit", "Altitude", "SigLat", "SigLon", "VesHdg", "Images", "FieldID"]
    MERGED_EVENT = ["EventNo", "EventType", "EventID", "EventTable"]

    def combined_sightings(self) -> list[tuple[dict, list[dict], dict]]:
        """0.89: (combined row, the group's rows, how) for each first sighting, by the template's combining rules."""
        from . import resights as R
        from .combine import combine
        S = self.tables["sightings"].rows
        index = R.by_sightno(S)
        groups: dict[int, list[dict]] = {}
        for r in S:
            groups.setdefault(id(R.original_of(r, S, index)), []).append(r)
        list_of = {c["key"]: c["list"] for c in schema.TABS["sightings"]["columns"] if c.get("list")}
        out = []
        for r in S:
            if R.original_of(r, S, index) is r:
                grp = sorted(groups[id(r)], key=lambda x: 0 if x is r else 1)
                row, how = combine(grp, self.cfg.settings.get("resight_combine"), self.cfg.lists, list_of)
                out.append((row, grp, how))
        return out

    @staticmethod
    def merged_columns() -> tuple[list[str], list[str]]:
        """0.69: the merged CSV's effort and sighting columns as the template has them: the switched-off ones
        left out, the watch positions and the team's own columns in."""
        have = {t: [c["key"] for c in schema.TABS[t]["columns"]] for t in ("effort", "sightings")}
        skip = {"RowID", "DateTime", "PlatformLat", "PlatformLon", "Notes", "Voice", "Map"}
        # 0.88: Effort's VesHdg is its row's, not the conditions in force: the merged VesHdg is the sighting's
        eff = [k for k in have["effort"] if k not in skip | {"VesHdg"}]
        sig = [k for k in Recorder.MERGED_SIGHTING if k in have["sightings"]]
        sig += [k for k in have["sightings"] if k not in skip and k not in sig and k not in eff]
        return eff, sig

    def merged_rows(self, pts: list[dict] | None = None, combined: bool = False) -> tuple[list[str], list[dict]]:
        """Sightings, effort, events and track points in one time-ordered table.

        One row per record. Record says which it is (Effort, Sighting, Event or Track);
        Lat/Lon is the vessel position (the event position for events), and track rows
        add SOG and COG. Every row carries the survey details and the effort and
        conditions in force at its time (the latest Effort row at or before it), so each
        sighting, event and track point can be read with its conditions. A track row's
        Effort is its label in the track file (Start/ON/OFF/End/ERROR, recalculated from
        the final Effort table).
        """
        if pts is None:
            pts = self._export_track()
        meta = self.read_meta()
        from . import __version__
        # 0.88: not the survey notes (a paragraph on every row) or the station position (the same on every row: it's
        # in the survey details)
        meta_cols = [("Survey", self.survey["prefix"]), ("SpyhopVersion", __version__)] + [
            ("".join(w.capitalize() for w in k.split("_")), meta.get(k, "")) for k, _, _ in schema.SURVEY_META
            if k not in MERGED_META_SKIP]
        m_eff, m_sig = self.merged_columns()
        header = ([k for k, _ in meta_cols] + ["Record", "DateTime", "PlatformLat", "PlatformLon", "SOG", "COG"] + m_eff
                  + m_sig + self.MERGED_EVENT + ["Notes"])
        sig_rows = self.tables["sightings"].rows
        if combined:                    # 0.89: one Sighting record per group of animals (Template → Resights → Combining)
            cs = self.combined_sightings()
            sig_rows = [dict(c, Resights="; ".join(str(g.get("SightNo", "")) for g in grp[1:])) for c, grp, _ in cs]
            header.insert(header.index("Notes"), "Resights")
            m_sig = [*m_sig, "Resights"]
        out = merge_records(self.tables["effort"].rows, sig_rows, self.tables["events"].rows, pts,
                            m_eff, m_sig, meta_cols)
        for r in out:
            r.pop("_src", None)
        return header, out

    def _marker_pos(self, tab, r):
        for la, lo in schema.MARKER_POS.get(tab, []):
            try:
                return float(r[la]), float(r[lo])
            except (KeyError, ValueError, TypeError):
                continue
        return None

    def geojson(self, pts, marks: bool = False) -> dict:
        feats = []
        for tab in ("sightings", "events", *(("marks",) if marks else ())):
            for r in self.tables[tab].rows:
                pos = self._marker_pos(tab, r)
                if pos and not (tab == "events" and r.get("Map") == "0"):         # 0.92: events off the map left out
                    props = {k: v for k, v in r.items() if k != "RowID"}
                    props["layer"] = tab
                    feats.append({"type": "Feature", "properties": props,
                                  "geometry": {"type": "Point", "coordinates": [pos[1], pos[0]]}})
        # track as line segments split by effort state
        seg, state = [], None
        for p in pts + [None]:
            st = p["Effort"] if p else None
            if seg and (p is None or st != state):
                if len(seg) > 1:
                    feats.append({"type": "Feature",
                                  "properties": {"layer": "track", "Effort": state},
                                  "geometry": {"type": "LineString", "coordinates": seg}})
                seg = seg[-1:] if p else []
            if p:
                seg.append([float(p["PlatformLon"]), float(p["PlatformLat"])])
                state = st
        return {"type": "FeatureCollection", "features": feats}

    # -- a past survey as a map overlay -------------------------------------------------
    @staticmethod
    def survey_overlay_name(prefix: str) -> str:
        return f"Survey - {prefix}.geojson"

    def survey_overlay(self, prefix: str) -> tuple[str, dict]:
        """GeoJSON of another survey in the data folder: its trackline (on effort solid,
        off effort dashed), sightings and events, read straight from its CSV files."""
        if not self._survey_exists(prefix):
            raise ValueError(f"There's no survey called “{prefix}” in the data folder.")

        def rows(kind):
            p = self._file(prefix, kind)
            if not p.exists():
                return []
            try:
                with open(p, newline="", encoding="utf-8-sig") as fh:
                    return list(csv.DictReader(fh))
            except (OSError, csv.Error) as e:
                log.warning("couldn't read %s: %s", p, e)
                return []

        feats = []
        track = []
        for p in rows("track"):
            try:
                track.append((float(p["PlatformLat"]), float(p["PlatformLon"]), p.get("Effort", "")))
            except (KeyError, ValueError, TypeError):
                continue
        # keep the file small: thin long tracks, but never drop a change of effort state
        step = max(1, len(track) // 5000)
        thin = [q for i, q in enumerate(track)
                if i % step == 0 or i == len(track) - 1 or q[2] != track[i - 1][2] or (i + 1 < len(track) and q[2] != track[i + 1][2])]
        seg, state = [], None
        for q in thin + [None]:
            st = q[2] if q else None
            if seg and (q is None or st != state):
                if len(seg) > 1:
                    on = schema.is_on(state)
                    feats.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": seg},
                                  "properties": {"name": f"{prefix} track ({'on' if on else 'off'} effort)",
                                                 "survey": prefix, "Effort": state,
                                                 "stroke-width": 3 if on else 2, "dash": None if on else "4 6"}})
                seg = seg[-1:] if q else []
            if q:
                seg.append([round(q[1], 6), round(q[0], 6)])
                state = st
        for r in rows("sightings"):
            pos = self._marker_pos("sightings", r)
            if pos:
                n = r.get("Count", "")
                calves = f" + {r['Calves']} calves" if r.get("Calves") not in (None, "", "0", "NA") else ""
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(pos[1], 6), round(pos[0], 6)]},
                              "properties": {"name": f"S{r.get('SightNo', '')} {r.get('Species', '')}".strip(),
                                             "survey": prefix, "time": r.get("DateTime", ""), "number": f"{n}{calves}",
                                             "FieldID": r.get("FieldID", ""), "notes": r.get("Notes", "")}})
        # 0.68: its events are the rows of its event tables (from the copy of the template it was recorded with)
        tp = self.template_copy_path(prefix)
        evs = []
        for d in self._tables_in_zip(tp) if tp and tp.is_file() else []:
            ev = d.get("event") or {}
            if not ev:
                continue
            mp = d.get("map") or {}          # 0.92: only with a Map column (0.93: at the platform position)
            if not mp.get("column"):
                continue
            for r in rows(d["file"]):
                if (r.get("Map") or mp.get("default", "1")) == "0":
                    continue
                n = r.get(d["number"]["column"], "")
                evs.append({**r, "EventNo": f"{d['number'].get('prefix', '')}{n}" if n else "",
                            "EventType": r.get(ev["column"], "") if ev.get("column") else ev.get("type", "")})
        for r in evs:
            pos = self._marker_pos("events", r)
            if pos:
                feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(pos[1], 6), round(pos[0], 6)]},
                              "properties": {"name": f"{r.get('EventType', '')} {r.get('EventNo', '')}".strip(),   # 0.90: Drone 3
                                             "survey": prefix, "time": r.get("DateTime", ""), "ID": r.get("ID", ""),
                                             "notes": r.get("Notes", "")}})
        if not feats:
            raise ValueError(f"“{prefix}” has no trackline, sightings or events with positions to draw.")
        return self.survey_overlay_name(prefix), {"type": "FeatureCollection", "features": feats}

    def gpx(self, pts, marks: bool = False) -> str:
        from xml.sax.saxutils import escape
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<gpx version="1.1" creator="Spyhop" xmlns="http://www.topografix.com/GPX/1/1">']
        for tab, name_fn in (("sightings", lambda r: f"S{r['SightNo']} {r['Species']}"),
                             ("events", lambda r: f"{r['EventType']} {r['EventNo']}"),
                             ("marks", lambda r: r["Name"])):
            if tab == "marks" and not marks:            # 0.124: waypoints only when asked for
                continue
            for r in self.tables[tab].rows:
                pos = self._marker_pos(tab, r)
                if pos and not (tab == "events" and r.get("Map") == "0"):         # 0.92: events off the map left out
                    t = ""
                    try:
                        t = datetime.fromisoformat(r["DateTime"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                    except (ValueError, KeyError):
                        pass
                    out.append(f'<wpt lat="{pos[0]:.6f}" lon="{pos[1]:.6f}"><name>{escape(name_fn(r).strip())}</name>'
                               + (f"<time>{t}</time>" if t else "")
                               + f"<desc>{escape(r.get('Notes', ''))}</desc></wpt>")
        out.append(f"<trk><name>{escape(self.survey['name'])}</name><trkseg>")
        for p in pts:
            try:
                t = datetime.fromisoformat(p["DateTime"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                t = ""
            out.append(f'<trkpt lat="{p["PlatformLat"]}" lon="{p["PlatformLon"]}"><time>{t}</time></trkpt>')
        out.append("</trkseg></trk></gpx>")
        return "\n".join(out)

    # -- bootstrap ---------------------------------------------------------------------
    def bootstrap(self) -> dict:
        from . import templates          # the template's parts, for Template → Current
        return {
            "config": self.cfg.public(),
            "schema": {"tabs": schema.TABS, "fixed_lists": schema.FIXED_LISTS, "survey_meta": schema.SURVEY_META,
                       "reticle": {"methods": reticle.METHODS, "presets": {k: list(v) for k, v in reticle.PRESETS.items()}},
                       "template_parts": templates.PARTS,
                       # 0.75: the legs (the effort list's codes, 0.78), the survey details shown as text boxes
                       "meta_multiline": sorted(schema.META_MULTILINE)},
            "survey": self.survey_info(),
            "checklists": self.checks.public(),             # 0.118: checklists gone through
            "author": __import__("spyhop.store", fromlist=["AUTHOR"]).AUTHOR.get()[0],     # 0.120: who's asking (laptop, device:…)
            "resume_prompt": self.pending_resume,
            "surveys": self.list_surveys(),
            "tables": {tab: {"rows": t.rows, "can_undo": bool(t.undo_stack),
                             "can_redo": bool(t.redo_stack)} for tab, t in self.tables.items()},
            "track": self.track.points,
            "vessel": self.vessel(),
            "notices": self.notices,
            "overlays": sorted(p.name for p in self.cfg.overlays_dir.iterdir()
                               if p.suffix.lower() in (".geojson", ".json", ".gpx", ".kml")),
            "tz_name": str(self.tz()),
            "clock": self.clock_info(),
            "tz_offset_min": int(self.now().utcoffset().total_seconds() // 60),
        }
