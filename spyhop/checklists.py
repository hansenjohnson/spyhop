"""Checklists (0.118): lists of things to do and tick, kept in the template (its protocol part, checklists.json in
templates/current: not locked, they may change during a survey), each shown by one trigger, and a record of each
time one was gone through, kept with the survey as <survey>_checklists.csv.

A checklist: {key, title, trigger: {on, table?, column?, value?}, mode: soft|hard, signoff: bool, items: [...]}.
An item: {id, kind: section|tick|note|reminder, text, level: 0|1, required, na, action}. "note" is a tick with a
note (who to call, what was used); a reminder is text to read (no tick); a section is a heading. action: a button
that opens a part of Spyhop (ACTIONS; the browser knows what each does).

A run is one time a checklist was gone through: the items as they were then, each item's tick (yes, NA or blank),
who ticked it (the laptop or a device's name), when and a note, and the sign-off (a name from the Crew list).
Runs before a survey exists (Start New Survey…, Spyhop opening) wait in memory and go into the survey when it
starts. Triggers on rows (Effort, an event table, a column's value) are seen in Recorder.emit_tab, whatever made
the change (the laptop, a phone, voice, undo)."""
from __future__ import annotations

import csv
import json
import re
import threading
from pathlib import Path

from . import schema
from .store import AUTHOR, atomic_write_csv

TRIGGERS = {
    "open": "When Spyhop opens",
    "start": "When Start New Survey… is clicked",
    "effort_on": "The first time Effort goes on",
    "effort_off": "Each time Effort goes off",
    "row": "On an event: a row added to a table",
    "value": "When a column is set to a value",
    "end": "When End Survey is clicked",
    "export": "When Export Data… is clicked",
    "close": "When Close Survey is clicked",
    "manual": "Only from Tools → Checklists",
}
UI_TRIGGERS = ("open", "start", "end", "export", "close", "manual")    # clicked in a window (the rest: rows)
GATES = ("start", "export", "close")      # 0.119.1: shown before going on: one done (or passed) lets it go on next time
KINDS = {"section": "Section", "tick": "Tick", "note": "Tick, with a note", "check": "Spyhop checks it",
         "reminder": "Reminder (text, no tick)"}
TICKABLE = ("tick", "note", "check")
# 0.119: what Spyhop can check by itself: it ticks the item when it's true (it never unticks: the record says it was
# true then), and shows how things stand while the checklist is open. None: shown only (ticked by hand).
CHECKS = {
    "gps": "A GPS position is coming in",
    "template": "The template in use is saved, unchanged",
    "internet": "Internet use (shown, ticked by hand)",
    "backups": "Backups to a drive are on and working",
    "errors": "The Error check finds no errors",
    "notes": "Survey notes are written",
    "ended": "The survey has ended",
    "exported": "Export Data… was saved",
    "package": "A survey package was saved",
}
# 0.119: Export Data…'s formats, for a checklist's Export Data… button (the boxes it ticks)
EXPORT_FORMATS = {
    "csv": "Separate CSV files", "merged": "Merged CSV file", "merged_combined": "Merged CSV file, resights combined",
    "events": "All events in one CSV file", "gpx": "GPX file", "geojson": "GeoJSON file", "html": "Summary report",
    "audio": "Voice recordings (audio)", "images": "Images (files)", "audio_backup": "Whole-survey audio backup",
    "narwc": "NARWC Sightings and Effort Database file", "waypoints": "Waypoints",
}
ACTIONS = {
    "": "No button",
    "crew": "Crew list", "dropdowns": "Template → Dropdowns", "tables": "Template → Tables",
    "settings": "Settings → General", "inputs": "Settings → Inputs", "backups": "Settings → Backups",
    "details": "Survey details", "qc": "Error check", "replay": "Replay Survey", "summary": "Tools → Summary",
    "export": "Export Data…", "package": "Save Survey Package…",
}
MODES = {"soft": "Ask before going on if any aren't ticked", "hard": "Must all be ticked (or N/A) and signed off"}
SIGNOFF = "signoff"
COLUMNS = ["Checklist", "Key", "Run", "Reason", "Row", "ItemID", "Item", "Required", "Done", "By", "At", "Note"]
_KEY = re.compile(r"[^a-z0-9]+")

# Spyhop's own (generic, neutral): a short list before and after a survey (templates carry their own)
DEFAULT = [
    {"key": "before", "title": "Before a survey", "trigger": {"on": "start"}, "mode": "soft", "signoff": True, "items": [
        {"kind": "section", "text": "Safety"},
        {"kind": "tick", "text": "Safety brief given and safety gear checked", "required": True},
        {"kind": "note", "text": "Someone ashore knows the plan and when to expect check-ins"},
        {"kind": "section", "text": "Equipment"},
        {"kind": "tick", "text": "Batteries charged, memory cards empty, camera clocks set", "na": True},
        {"kind": "section", "text": "Spyhop"},
        {"kind": "check", "check": "gps", "text": "A GPS position is coming in", "required": True, "action": "inputs"},
        {"kind": "tick", "text": "The Crew list has today's team", "action": "crew"},
    ]},
    {"key": "after", "title": "After a survey", "trigger": {"on": "end"}, "mode": "soft", "signoff": True, "items": [
        {"kind": "check", "check": "errors", "text": "Error check: no errors left (and the warnings reviewed)", "required": True, "action": "qc"},
        {"kind": "check", "check": "notes", "text": "Survey details and notes filled in", "action": "details"},
        {"kind": "tick", "text": "Equipment cleaned and charged", "na": True},
        {"kind": "check", "check": "exported", "text": "Data exported", "required": True, "action": "export"},
        {"kind": "check", "check": "package", "text": "A survey package saved", "action": "package"},
    ]},
]


def _key(text: str) -> str:
    return _KEY.sub("_", (text or "").lower()).strip("_")[:40] or "checklist"


def clean(doc) -> tuple[list[dict], list[str]]:
    """The checklists of a checklists.json document (a list, or {"checklists": [...]}), cleaned, and what was wrong."""
    probs: list[str] = []
    if isinstance(doc, dict):
        doc = doc.get("checklists")
    if not isinstance(doc, list):
        return [], ["checklists.json should hold a list of checklists."]
    out, keys = [], set()
    for n, c in enumerate(doc, 1):
        if not isinstance(c, dict):
            probs.append(f"Checklist {n} isn't an object.")
            continue
        title = str(c.get("title") or "").strip()
        if not title:
            probs.append(f"Checklist {n} has no name.")
            continue
        key = _key(str(c.get("key") or "") or title)
        base, i = key, 2
        while key in keys:
            key, i = f"{base}_{i}", i + 1
        keys.add(key)
        trig = c.get("trigger") if isinstance(c.get("trigger"), dict) else {"on": c.get("trigger") or "manual"}
        on = trig.get("on") if trig.get("on") in TRIGGERS else None
        if on is None:
            probs.append(f"{title}: “{trig.get('on')}” isn't a trigger Spyhop knows.")
            on = "manual"
        t = {"on": on}
        if on in ("row", "value"):
            t["table"] = str(trig.get("table") or "").strip()
            if not t["table"]:
                probs.append(f"{title}: choose the table its trigger watches.")
        if on == "value":
            t["column"] = str(trig.get("column") or "").strip()
            t["value"] = str(trig.get("value") or "").strip()
            if not t["column"] or not t["value"]:
                probs.append(f"{title}: choose the column and the value that show it.")
        items, ids = [], set()
        for j, it in enumerate(c.get("items") or [], 1):
            if not isinstance(it, dict):
                continue
            text = str(it.get("text") or "").strip()
            if not text:
                continue
            kind = it.get("kind") if it.get("kind") in KINDS else "tick"
            iid = re.sub(r"[^A-Za-z0-9_-]", "", str(it.get("id") or ""))[:24]
            if not iid or iid in ids or iid == SIGNOFF:
                iid = f"i{j}"
                while iid in ids:
                    iid += "x"
            ids.add(iid)
            tick = kind in TICKABLE
            item = {"id": iid, "kind": kind, "text": text, "level": 1 if it.get("level") in (1, "1", True) and kind != "section" else 0,
                    "required": bool(it.get("required")) and tick, "na": bool(it.get("na")) and tick,
                    "action": it.get("action") if it.get("action") in ACTIONS and it.get("action") and kind != "section" else ""}
            if kind == "check":                                   # 0.119
                item["check"] = it.get("check") if it.get("check") in CHECKS else "gps"
                if it.get("check") not in CHECKS:
                    probs.append(f"{title}: “{it.get('check')}” isn't something Spyhop can check.")
            if item["action"] == "export":                         # 0.119: the boxes Export Data… ticks
                f = [x for x in (it.get("formats") or []) if x in EXPORT_FORMATS]
                if f:
                    item["formats"] = f
            items.append(item)
        out.append({"key": key, "title": title, "trigger": t, "mode": "hard" if c.get("mode") == "hard" else "soft",
                    "signoff": c.get("signoff", True) is not False, "items": items})
    return out, probs


def load_text(text: str | None) -> list[dict]:
    if text is None:
        return []
    try:
        return clean(json.loads(text))[0]
    except ValueError:
        return []


def dump(checklists: list[dict]) -> str:
    return json.dumps({"checklists": checklists}, indent=2, ensure_ascii=False) + "\n"


def info() -> dict:
    """For the editor."""
    return {"triggers": TRIGGERS, "kinds": KINDS, "actions": ACTIONS, "modes": MODES, "ui_triggers": list(UI_TRIGGERS),
            "checks": CHECKS, "export_formats": EXPORT_FORMATS}


# ------------------------------------------------------------------ runs
def _done(v) -> str:
    v = str(v or "").strip().lower()
    return "yes" if v in ("yes", "y", "1", "true") else "NA" if v in ("na", "n/a") else ""


class Runs:
    """The runs of the open survey (or, with none open, those waiting for the next survey)."""

    def __init__(self, rec):
        self.rec = rec
        self.lock = threading.RLock()
        self.runs: list[dict] = []          # the open survey's
        self.pending: list[dict] = []       # before a survey starts
        self.opened = False                 # "When Spyhop opens" shown once per start of Spyhop
        self._match: dict[str, set] = {}    # value triggers: the rows that match now
        self._seen: dict[str, set] = {}     # row triggers: the rows there now
        self._effort_n = 0
        self.saved: dict[str, dict] = {}    # 0.119: per survey: when Export Data… / a package was saved
        self.extra = None                   # 0.119: the server's (App) callable: {"backups": status}
        self._cache: dict[str, tuple] = {}  # slow checks (Error check, template) kept a few seconds

    # -- the definitions
    def defs(self) -> list[dict]:
        return getattr(self.rec.cfg, "checklists", []) or []

    def get_def(self, key: str) -> dict | None:
        return next((c for c in self.defs() if c["key"] == key), None)

    # -- files
    def path(self) -> Path | None:
        s = self.rec.survey
        return self.rec._file(s["prefix"], "checklists") if s else None

    def load(self):
        """After a survey is opened, started or closed (Recorder._open_tables)."""
        with self.lock:
            self.runs = []
            p = self.path()
            if p and p.is_file():
                try:
                    with open(p, newline="", encoding="utf-8-sig") as fh:
                        rows = list(csv.DictReader(fh))
                except (OSError, csv.Error, UnicodeDecodeError):
                    rows = []
                by = {}
                for r in rows:
                    k = (r.get("Key") or "", r.get("Run") or "")
                    run = by.get(k)
                    if run is None:
                        try:
                            n = int(k[1])
                        except ValueError:
                            continue
                        run = by[k] = {"key": k[0], "title": r.get("Checklist") or k[0], "run": n, "reason": r.get("Reason") or "",
                                       "row": r.get("Row") or "", "items": [], "marks": {}, "signed": None, "started": r.get("At") or ""}
                    iid = r.get("ItemID") or ""
                    if iid == SIGNOFF:
                        if r.get("By"):
                            run["signed"] = {"by": r.get("By"), "at": r.get("At") or ""}
                        continue
                    run["items"].append({"id": iid, "kind": "tick", "text": r.get("Item") or "", "level": 0,
                                         "required": (r.get("Required") or "").lower() == "yes", "na": True, "action": ""})
                    run["marks"][iid] = {"done": _done(r.get("Done")), "by": r.get("By") or "", "at": r.get("At") or "", "note": r.get("Note") or ""}
                for run in by.values():
                    d = self.get_def(run["key"])           # the layout (sections, reminders, levels) from the checklist now
                    if d and {i["id"] for i in run["items"]} <= {i["id"] for i in d["items"]}:
                        text = {i["id"]: i for i in run["items"]}
                        run["items"] = [{**i, "text": text[i["id"]]["text"], "required": text[i["id"]]["required"]} if i["id"] in text
                                        else i for i in d["items"] if i["id"] in text or i["kind"] in ("section", "reminder")]
                self.runs = sorted(by.values(), key=lambda r: (r["key"], r["run"]))
            self.baseline()

    def save(self):
        p = self.path()
        if p is None:
            return
        rows = []
        for run in self.runs:
            base = {"Checklist": run["title"], "Key": run["key"], "Run": run["run"], "Reason": run["reason"], "Row": run["row"]}
            for it in run["items"]:
                if it["kind"] not in TICKABLE:
                    continue
                m = run["marks"].get(it["id"]) or {}
                rows.append({**base, "ItemID": it["id"], "Item": it["text"], "Required": "yes" if it["required"] else "",
                             "Done": m.get("done", ""), "By": m.get("by", ""), "At": m.get("at", ""), "Note": m.get("note", "")})
            s = run.get("signed")
            rows.append({**base, "ItemID": SIGNOFF, "Item": "Signed off", "Done": "yes" if s else "",
                         "By": (s or {}).get("by", ""), "At": (s or {}).get("at", "") or run.get("started", "")})
        p.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_csv(p, COLUMNS, rows)

    # -- state
    def public(self) -> dict:
        with self.lock:
            return {"runs": [self._pub(r) for r in self.runs], "pending": [self._pub(r) for r in self.pending]}

    def _pub(self, run: dict) -> dict:
        return {**run, "left": self.required_left(run), "done": self.done_count(run), "complete": self.complete(run)}

    def complete(self, run: dict) -> bool:
        """0.119.1: done: no required items left and signed off (when it has a sign-off), or passed (soft: Continue anyway)."""
        d = self.get_def(run["key"]) or {}
        return bool(run.get("passed")) or (not self.required_left(run) and (bool(run.get("signed")) or d.get("signoff") is False))

    def pass_run(self, key: str, n: int, pending: bool = False) -> dict:
        """0.119.1: Continue anyway (a soft checklist): it lets things go on from now on, not done."""
        with self.lock:
            run = self.find(key, n, pending)
            if (self.get_def(key) or {}).get("mode") == "hard" and not self.complete(run):
                raise ValueError("This checklist must be finished first: its required items ticked (or N/A) and signed off.")
            run["passed"] = True
            self._emit()
            return self._pub(run)

    def delete(self, key: str, n: int, pending: bool = False):
        """0.123: a run deleted (Tools → Checklists → Delete), ticks, notes and sign-off with it. The checklist's next
        trigger starts a new run from the checklist as it is now (a run keeps the items it started with)."""
        with self.lock:
            run = self.find(key, n, pending)
            (self.pending if pending else self.runs).remove(run)
            if not pending:
                self.save()
            self._emit(deleted={"key": key, "run": n, "pending": pending})

    @staticmethod
    def required_left(run: dict) -> int:
        return sum(1 for i in run["items"] if i["kind"] in TICKABLE and i["required"] and not (run["marks"].get(i["id"]) or {}).get("done"))

    @staticmethod
    def done_count(run: dict) -> list[int]:
        t = [i for i in run["items"] if i["kind"] in TICKABLE]
        return [sum(1 for i in t if (run["marks"].get(i["id"]) or {}).get("done")), len(t)]

    def _emit(self, due: dict | None = None, deleted: dict | None = None):
        msg = {"type": "checklists", **self.public()}
        if due:
            msg["due"] = due
        if deleted:
            msg["deleted"] = deleted
        self.rec.emit(msg)

    def _who(self) -> str:
        a = AUTHOR.get()
        return "Laptop" if a[0] == "laptop" else a[1]

    def _now(self) -> str:
        return self.rec.now().isoformat(timespec="seconds")

    def _scope(self) -> list[dict]:
        return self.runs if self.rec.survey is not None else self.pending

    def find(self, key: str, n: int, pending: bool = False) -> dict:
        lst = self.pending if pending else self.runs
        run = next((r for r in lst if r["key"] == key and r["run"] == n), None)
        if run is None:
            raise KeyError("That checklist isn't open any more.")
        return run

    # -- going through one
    def start(self, key: str, reason: str = "manual", row: str = "", new: bool = False) -> dict:
        """A run of a checklist (the unfinished one there is, for a window's trigger, unless new)."""
        d = self.get_def(key)
        if d is None:
            raise KeyError("No checklist by that name in the template.")
        with self.lock:
            lst = self._scope()
            if reason in GATES and not new:
                # 0.119.1: the latest one, done or not: done (or passed), it lets Start New Survey… etc. go on, rather
                # than a blank one each time (before the survey starts, its pending one is the latest)
                old = [r for r in lst if r["key"] == key]
                if old:
                    return {**self._pub(old[-1]), "pending": lst is self.pending}
            elif reason in UI_TRIGGERS and not new:
                old = [r for r in lst if r["key"] == key and not r.get("signed")]
                if old:
                    return {**self._pub(old[-1]), "pending": lst is self.pending}
            n = max([r["run"] for r in lst if r["key"] == key] + [0]) + 1
            run = {"key": key, "title": d["title"], "run": n, "reason": reason, "row": row,
                   "items": [dict(i) for i in d["items"]], "marks": {}, "signed": None, "started": self._now()}
            lst.append(run)
            self.auto(run)
            if lst is self.runs:
                self.save()
            # 0.120: "by": shown only where the row was added (the laptop, or that phone or tablet)
            self._emit({"key": key, "run": n, "reason": reason, "row": row, "pending": lst is self.pending, "by": AUTHOR.get()[0]}
                       if reason not in UI_TRIGGERS else None)
            return {**self._pub(run), "pending": lst is self.pending}

    def tick(self, key: str, n: int, item: str, done: str, note: str | None = None, pending: bool = False) -> dict:
        with self.lock:
            run = self.find(key, n, pending)
            it = next((i for i in run["items"] if i["id"] == item and i["kind"] in TICKABLE), None)
            if it is None:
                raise KeyError("That item isn't in the checklist.")
            done = _done(done)
            if done == "NA" and not it["na"]:
                raise ValueError("This item can't be marked N/A.")
            m = run["marks"].setdefault(item, {"done": "", "by": "", "at": "", "note": ""})
            if done != m["done"]:
                m.update(done=done, by=self._who() if done else "", at=self._now() if done else "")
            if note is not None:
                m["note"] = str(note).strip()[:500]
            self._changed(run)
            return self._pub(run)

    def signoff(self, key: str, n: int, by: str, pending: bool = False) -> dict:
        with self.lock:
            run = self.find(key, n, pending)
            by = str(by or "").strip()[:80]
            d = self.get_def(key) or {}
            if by and d.get("mode") == "hard" and self.required_left(run):
                raise ValueError("Tick the required items (or mark them N/A) before signing off.")
            run["signed"] = {"by": by, "at": self._now()} if by else None
            self._changed(run)
            return self._pub(run)

    # -- what Spyhop checks itself (0.119)
    def _cached(self, name: str, secs: float, fn):
        import time
        hit = self._cache.get(name)
        if hit and time.monotonic() - hit[0] < secs:
            return hit[1]
        val = fn()
        self._cache[name] = (time.monotonic(), val)
        return val

    def evaluate(self, check: str) -> tuple:
        """(ok: True/False/None, text) for one of CHECKS, now."""
        rec = self.rec
        try:
            if check == "gps":
                snap = rec.state.snapshot()
                if snap.get("lost"):
                    return False, "No position coming in" if snap.get("age") is None else f"No position for {int(snap['age'])} s"
                return True, f"Position {snap['age']:.0f} s old" + (f" · {snap['source']}" if snap.get("source") else "")
            if check == "template":
                from . import templates
                st = self._cached("template", 10, lambda: templates.current_status(rec.cfg))
                return (bool(st.get("saved")) and not st.get("modified")), (st.get("label") or st.get("name") or "Not saved as a template")
            if check == "internet":
                from . import net
                return None, f"Internet use: {net.LABELS.get(net.mode(rec.cfg.settings), net.mode(rec.cfg.settings))}"
            if check == "backups":
                b = (self.extra() if self.extra else {}).get("backups") or {}
                d = b.get("drive") or {}
                if not d.get("on") or not d.get("folder"):
                    return False, "Backups to a drive are off (Settings → Backups)"
                if d.get("error"):
                    return False, f"Backups failing: {d['error']}"
                return True, f"Every {d.get('every_min')} min to {d.get('folder')}" + (f" · last {str(d.get('last'))[11:16]}" if d.get("last") else "")
            if rec.survey is None:
                return False, "No survey open"
            if check == "errors":
                from . import qc
                rep = self._cached("qc:" + rec.survey["prefix"], 15, lambda: qc.run_qc(rec))
                n = sum(1 for x in rep["issues"] if x["level"] == "error")
                w = sum(1 for x in rep["issues"] if x["level"] == "warning")
                return n == 0, f"{n} error{'s' if n != 1 else ''}, {w} warning{'s' if w != 1 else ''}"
            if check == "notes":
                notes = str(rec.read_meta().get("survey_notes") or "").strip()
                return bool(notes), f"{len(notes)} characters" if notes else "No survey notes yet"
            if check == "ended":
                return bool(rec.survey_ended()), "Ended" if rec.survey_ended() else "Still going"
            if check in ("exported", "package"):
                at = self.saved.get(rec.survey["prefix"], {}).get(check)
                return bool(at), f"Saved at {at[11:16]}" if at else "Not saved yet"
        except Exception as e:  # noqa: BLE001 — a check never breaks the checklist
            return None, f"Couldn't check ({e})"
        return None, ""

    def auto(self, run: dict) -> bool:
        """Tick the run's items Spyhop can check that are true now; keep how each stands (run["live"]). True if any
        tick changed."""
        changed, live = False, {}
        for it in run["items"]:
            if it["kind"] != "check":
                continue
            ok, text = self.evaluate(it.get("check", ""))
            live[it["id"]] = {"ok": ok, "text": text}
            m = run["marks"].setdefault(it["id"], {"done": "", "by": "", "at": "", "note": ""})
            if ok and not m["done"]:
                m.update(done="yes", by="Spyhop", at=self._now(), note=text[:200])
                changed = True
        run["live"] = live
        return changed

    def refresh(self, key: str, n: int, pending: bool = False) -> dict:
        """An open checklist window asks how things stand."""
        with self.lock:
            run = self.find(key, n, pending)
            if self.auto(run):
                self._changed(run)
            return self._pub(run)

    def mark_saved(self, kind: str):
        """Export Data… or a survey package was saved or downloaded (the server says)."""
        if self.rec.survey is None:
            return
        self.saved.setdefault(self.rec.survey["prefix"], {})[kind] = self._now()
        with self.lock:
            hit = [r for r in self.runs if any(i["kind"] == "check" and i.get("check") == kind for i in r["items"]) and self.auto(r)]
            if hit:
                self.save()
                self._emit()

    def _changed(self, run):
        if run in self.runs:
            self.save()
        self._emit()

    def attach_pending(self):
        """A survey started: the runs done before it go into it."""
        with self.lock:
            if not self.pending or self.rec.survey is None:
                return
            for run in self.pending:
                run["run"] = max([r["run"] for r in self.runs if r["key"] == run["key"]] + [0]) + 1
                self.runs.append(run)
            self.pending = []
            self.save()
            self._emit()

    # -- triggers on rows
    def _row_defs(self):
        return [c for c in self.defs() if c["trigger"]["on"] in ("effort_on", "effort_off", "row", "value")]

    def _matches(self, c: dict) -> set:
        t = c["trigger"]
        tab = self.rec.tables.get(t["table"]) if hasattr(self.rec, "tables") else None
        if tab is None or self.rec.survey is None:
            return set()
        col = schema.column(t["table"], t["column"]) if t["table"] in schema.TABS else None
        want = t["value"].strip().lower()
        multi = (col or {}).get("type") == "multi"
        out = set()
        for r in tab.rows:
            v = str(r.get(t["column"], "") or "").strip()
            vals = [x.strip().lower() for x in v.split(";")] if multi else [v.lower()]
            if want in vals:
                out.add(r.get("RowID"))
        return out

    def baseline(self):
        self._match, self._seen = {}, {}
        if self.rec.survey is None:
            return
        for c in self._row_defs():
            on = c["trigger"]["on"]
            if on == "value":
                self._match[c["key"]] = self._matches(c)
            elif on == "row":
                tab = self.rec.tables.get(c["trigger"]["table"])
                self._seen[c["key"]] = {r.get("RowID") for r in tab.rows} if tab is not None else set()
        eff = self.rec.tables.get("effort")
        self._effort_ids = {r.get("RowID") for r in eff.rows} if eff is not None else set()

    def watch(self, tab: str):
        """Recorder.emit_tab: a table changed (by anyone). Start the checklists its new rows or values call for."""
        if self.rec.survey is None or self.rec.survey_ended():
            return
        defs = self._row_defs()
        if not defs:
            return
        due = []
        with self.lock:
            had = lambda k, row: any(r["key"] == k and r["row"] == row for r in self.runs)  # noqa: E731
            if tab == "effort":
                rows = self.rec.tables["effort"].rows
                new = [r for r in rows if r.get("RowID") not in getattr(self, "_effort_ids", set())]
                self._effort_ids = {r.get("RowID") for r in rows}
                for c in defs:
                    on = c["trigger"]["on"]
                    if on == "effort_on" and not any(r["key"] == c["key"] for r in self.runs):
                        hit = next((r for r in new if schema.is_on(r.get("Effort"))), None)
                        if hit:
                            due.append((c["key"], "effort_on", hit.get("RowID")))
                    elif on == "effort_off":
                        for r in new:
                            if not schema.is_on(r.get("Effort")) and r.get("Effort") not in ("Start", "End", "ERROR") and not had(c["key"], r.get("RowID")):
                                due.append((c["key"], "effort_off", r.get("RowID")))
            for c in defs:
                t = c["trigger"]
                if t.get("table") != tab:
                    continue
                if t["on"] == "row":
                    now = {r.get("RowID") for r in self.rec.tables[tab].rows}
                    for rid in [r.get("RowID") for r in self.rec.tables[tab].rows if r.get("RowID") not in self._seen.get(c["key"], set())]:
                        if not had(c["key"], rid):
                            due.append((c["key"], "row", rid))
                    self._seen[c["key"]] = now
                elif t["on"] == "value":
                    now = self._matches(c)
                    for rid in now - self._match.get(c["key"], set()):
                        if not had(c["key"], rid):
                            due.append((c["key"], "value", rid))
                    self._match[c["key"]] = now
        for key, reason, rid in due:
            try:
                self.start(key, reason, rid or "", new=True)
            except KeyError:
                pass
