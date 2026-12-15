"""Images (0.101): photos from a device's camera, or image files added, one row each in the Images table.

The page (web/js/images.js) reads the image's EXIF, makes the stored JPEG (2560 or 1600 px long edge, or the
original file) and a 320 px thumbnail, and sends them with POST /api/images/add (multipart: image, thumb, meta).
Here they are checked and written to the survey folder:

    <survey>/images/<survey>_image<NNN>_<HHMMSS>.jpg   the image
    <survey>/images/<…>.json                          its sidecar: the EXIF and what the page sent
    <survey>/images/thumbs/<…>_t.jpg                  the thumbnail
    <survey>/images/deleted/                          the files of deleted rows (Spyhop never removes them)

then a row is added to the Images table (Recorder.new_row: one undo step). The files follow the table: after any
change to it (undo, redo, delete) `sync_files` moves the files of rows that are gone to deleted/ and brings back
those of rows that are back. `sync_links` keeps each row's Row, Sighting and Status in step with the row it shows.

Time: an image from a camera takes the laptop's clock when it arrives, and the position then; one sent later
(the device's queue) takes the time it was taken (taken_at, corrected by the device clock's offset from the
laptop's: sent_at, the device's clock when it was sent, against the laptop's on arrival) and the position on the trackline at that time. A file added takes its EXIF capture time (with its
offset, else the survey's clock zone), or the file's date (Status: time from file date).
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import schema
from .recorder import ValueErrorMsg

TAB = "images"
FOLDER = "images"
MAX_BYTES = 40 * 1024 ** 2          # an original file at most (the stored size "original")
MAX_THUMB = 2 * 1024 ** 2
MIN_FREE = 500 * 1024 ** 2          # uploads are refused below this much free disk
WARN_FREE = 2 * 1024 ** 3           # Settings → Images warns below this
SLACK_S = 120                       # a camera image's time differs from its arrival by more: it was sent later
NAME_RE = re.compile(r"^[^/\\]+\.jpg$")
OFF_MSG = "Images are off (Settings → General → Images)."


def folder(rec, prefix: str | None = None) -> Path | None:
    p = prefix or (rec.survey or {}).get("prefix")
    return rec.cfg.survey_dir(p) / FOLDER if p else None


def is_jpeg(b: bytes) -> bool:
    return len(b) > 3 and b[:3] == b"\xff\xd8\xff"


def free_bytes(path: Path) -> int | None:
    try:
        return shutil.disk_usage(path if path.exists() else path.parent).free
    except OSError:
        return None


def dir_bytes(path: Path | None) -> int:
    if path is None or not path.is_dir():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and "deleted" not in p.relative_to(path).parts)


def thumb_name(name: str) -> str:
    return name[:-4] + "_t.jpg"


def _write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _parse_exif_time(s: str, offset: str, tz) -> datetime | None:
    """EXIF "2026:06:08 09:41:12" (+ OffsetTimeOriginal "-04:00"): aware; without an offset, in the survey's zone."""
    m = re.match(r"^(\d{4})[:\-](\d\d)[:\-](\d\d)[ T](\d\d):(\d\d):(\d\d)", str(s or "").strip())
    if not m:
        return None
    try:
        naive = datetime(*map(int, m.groups()))
    except ValueError:
        return None
    o = re.match(r"^([+-])(\d\d):?(\d\d)$", str(offset or "").strip())
    if o:
        d = timedelta(hours=int(o.group(2)), minutes=int(o.group(3)))
        return naive.replace(tzinfo=timezone(d if o.group(1) == "+" else -d))
    return naive.replace(tzinfo=tz)


def capture_time(row: dict) -> datetime | None:
    """A row's CaptureTime ("2026:06:08 09:41:12 -04:00") when it has its offset, else None."""
    parts = str(row.get("CaptureTime") or "").split()
    if len(parts) != 3:
        return None
    return _parse_exif_time(" ".join(parts[:2]), parts[2], None)


def _ms_time(v) -> datetime | None:
    try:
        ms = float(v)
    except (TypeError, ValueError):
        return None
    if not ms or ms != ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)


def link_target(rec, tab: str, row_id: str) -> tuple[str, str] | None:
    """The table and row an image is linked to (a Log row: its own table's row), or None."""
    tab, row_id = str(tab or ""), str(row_id or "")
    if not tab or not row_id:
        return None
    if tab == "events":
        try:
            tab, row_id, _ = rec._event_source(row_id)
        except (ValueErrorMsg, KeyError, ValueError):
            return None
    if tab not in schema.row_tabs() or tab not in rec.tables:
        return None
    try:
        rec.tables[tab].get(row_id)
    except KeyError:
        return None
    return tab, row_id


def add(rec, meta: dict, image: bytes, thumb: bytes, device: str = "laptop") -> dict:
    """Check and store an uploaded image, and add its row. Returns {row, warnings, repeat}."""
    if not rec.cfg.settings.get("images"):
        raise ValueErrorMsg(OFF_MSG)
    if rec.survey is None:
        raise ValueErrorMsg(rec.NO_SURVEY)
    t = rec.table(TAB)
    cid = str(meta.get("client_id") or "")[:64]
    if cid:                                          # a retry after a lost reply: the row it made
        for r in t.rows:
            if r.get("ClientID") == cid:
                return {"row": r, "warnings": [], "repeat": True}
    if rec.survey_ended():
        raise ValueErrorMsg("This survey has ended, so no images can be added. To continue it, delete its End row in the Effort tab (or Undo).")
    if not is_jpeg(image) or not is_jpeg(thumb):
        raise ValueErrorMsg("That isn't a JPEG image. (Spyhop's page sends images as JPEG: a HEIC file must be exported as JPEG first.)")
    if len(image) > MAX_BYTES:
        raise ValueErrorMsg(f"That image is larger than {MAX_BYTES // 1024 ** 2} MB.")
    if len(thumb) > MAX_THUMB:
        raise ValueErrorMsg("The thumbnail is too large.")
    d = folder(rec)
    free = free_bytes(d)
    if free is not None and free < MIN_FREE:
        raise ValueErrorMsg("The laptop's disk is nearly full (less than 500 MB free): images can't be saved. Free some space first.")
    exif = meta.get("exif") if isinstance(meta.get("exif"), dict) else {}
    now = rec.now()
    tz = now.tzinfo
    warnings = []
    lat = lon = None
    time_from = "laptop"
    status = "ok"
    if meta.get("from_camera"):
        taken = _ms_time(meta.get("taken_at"))
        sent = _ms_time(meta.get("sent_at"))
        if taken is not None and sent is not None:         # the device's clock, corrected by its offset from the laptop's
            taken = taken + (now - sent)
        if taken is not None and abs((now - taken).total_seconds()) > SLACK_S:
            when, time_from = taken.astimezone(tz), "device"       # sent later: when it was taken
        else:
            when = now
            v = rec.vessel()
            if v.get("has_fix"):
                lat, lon = v["lat"], v["lon"]
    else:
        when = _parse_exif_time(exif.get("DateTimeOriginal") or exif.get("DateTime"), exif.get("OffsetTimeOriginal") or exif.get("OffsetTime"), tz)
        time_from = "exif"
        if when is None:
            when, time_from, status = (_ms_time(meta.get("file_time")) or now).astimezone(tz), "file", "time from file date"
        when = when.astimezone(tz)
    if lat is None:
        pos = rec.position_at(when, slack=300)
        if pos:
            lat, lon = pos
        elif exif.get("GPSLatitude") not in (None, "") and exif.get("GPSLongitude") not in (None, ""):
            try:
                lat, lon = float(exif["GPSLatitude"]), float(exif["GPSLongitude"])
                warnings.append("Its position is the image's own GPS position (the trackline doesn't reach its time).")
            except (TypeError, ValueError):
                pass
        if lat is None:
            warnings.append("No position: the trackline doesn't reach the image's time.")
    link = link_target(rec, meta.get("link_tab"), meta.get("link_row"))
    no = t.next_seq("ImageNo")
    prefix = rec.survey["prefix"]
    name = f"{prefix}_image{no:03d}_{when.strftime('%H%M%S')}.jpg"
    n = 2
    while (d / name).exists() or (d / "deleted" / name).exists():
        name = f"{prefix}_image{no:03d}_{when.strftime('%H%M%S')}_{n}.jpg"
        n += 1
    _write(d / "thumbs" / thumb_name(name), thumb)
    _write(d / name, image)
    side = {"file": name, "received": now.isoformat(timespec="seconds"), "device": device,
            "meta": {k: v for k, v in meta.items() if k != "exif"}, "exif": exif}
    _write(d / (name[:-4] + ".json"), json.dumps(side, indent=2, ensure_ascii=False, default=str).encode("utf-8"))
    cam = " ".join(x for x in (str(exif.get("Make") or "").strip(), str(exif.get("Model") or "").strip()) if x)
    cap = re.sub(r"^(\d{4}):(\d\d):(\d\d)", r"\1-\2-\3", str(exif.get("DateTimeOriginal") or "").strip())
    if cap and exif.get("OffsetTimeOriginal"):
        cap += f" {exif['OffsetTimeOriginal']}"
    if not cap and meta.get("from_camera"):
        # 0.113: a photo taken in the page often has no EXIF time (phones' browsers leave it out): the camera time
        # is then the phone's own clock when the shutter was pressed, in its time zone (so a clock that's off shows)
        dev = _ms_time(meta.get("taken_at"))
        try:
            off = int(meta.get("tz_offset_min"))
        except (TypeError, ValueError):
            off = None
        if dev is not None and off is not None and abs(off) <= 14 * 60:
            from datetime import timedelta
            loc = dev.astimezone(timezone(timedelta(minutes=off)))
            cap = loc.strftime("%Y-%m-%d %H:%M:%S ") + f"{'-' if off < 0 else '+'}{abs(off) // 60:02d}:{abs(off) % 60:02d}"

    def num(v):
        try:
            return str(int(float(v)))
        except (TypeError, ValueError):
            return ""
    extra = {
        "DateTime": when.isoformat(timespec="seconds"), "File": name,
        "PlatformLat": f"{lat:.6f}" if lat is not None else "", "PlatformLon": f"{lon:.6f}" if lon is not None else "",
        "Caption": str(meta.get("caption") or "")[:500], "Device": str(device or "")[:60],
        "CaptureTime": cap, "Width": num(meta.get("width")), "Height": num(meta.get("height")),
        "SizeKB": str(max(1, round(len(image) / 1024))), "Camera": cam[:80], "Status": status,
        "LinkedTab": link[0] if link else "", "LinkedRowID": link[1] if link else "",
        "ClientID": cid, "OrigName": str(meta.get("orig_name") or "")[:200], "TimeFrom": time_from,
    }
    taken_by = str(meta.get("taken_by") or "").strip()
    res = rec.new_row(TAB, {"TakenBy": taken_by} if taken_by else None, _extra=extra)
    res["warnings"] = warnings + res.get("warnings", [])
    res["repeat"] = False
    return res


def relink(rec, row_id: str, tab: str, link_row: str) -> dict:
    """Change the row an image shows (blank: none). Kept with the row (not an undo step)."""
    t = rec.table(TAB)
    try:
        r = t.get(str(row_id))
    except KeyError:
        raise ValueErrorMsg("That image isn't in the table.") from None
    link = link_target(rec, tab, link_row) if tab else None
    if tab and link is None:
        raise ValueErrorMsg("That row isn't there any more.")
    r["LinkedTab"], r["LinkedRowID"] = (link if link else ("", ""))
    rec._write(t.save)
    rec.emit_tab(TAB)
    return r


def sighting_of(rec, tab: str, row: dict, depth: int = 0) -> str:
    """The sighting a row leads to: the row itself, or through its link columns (a biopsy's SigNo, a drone
    flight's Animals…), up to three steps."""
    if tab == "sightings":
        return f"Sighting {row.get('SightNo', '')}"
    if depth > 2 or tab not in schema.TABS:
        return ""
    for c in schema.TABS[tab]["columns"]:
        if (c.get("custom_type") or c["type"]) not in ("link", "links"):
            continue
        tg = c.get("target") or "sightings"
        for v in re.split(r"[;,\s]+", str(row.get(c["key"]) or "")):
            if not v:
                continue
            if tg == "sightings":
                return f"Sighting {v}"
            seq = schema.TABS.get(tg, {}).get("seq")
            for r2 in (rec.tables[tg].rows if tg in rec.tables and seq else []):
                if str(r2.get(seq)) == v:
                    s = sighting_of(rec, tg, r2, depth + 1)
                    if s:
                        return s
    return ""


def sync_links(rec, emit: bool = True) -> bool:
    """Each image's Row, Sighting and Status from the row it shows (deleted → no row; back → ok)."""
    t = rec.tables.get(TAB)
    if not t or not t.rows:
        return False
    changed = False
    for r in t.rows:
        link = link_target(rec, r.get("LinkedTab"), r.get("LinkedRowID"))
        st = "time from file date" if r.get("TimeFrom") == "file" else "ok"
        if link:
            row = rec.tables[link[0]].get(link[1])
            want = {"Row": rec.row_label(link[0], row), "Sighting": sighting_of(rec, link[0], row), "Status": st}
        elif r.get("LinkedRowID"):                     # its row was deleted (Row keeps what it was)
            want = {"Status": "no row"}
        else:
            want = {"Row": "", "Sighting": "", "Status": st}
        for k, v in want.items():
            if r.get(k) != v:
                r[k], changed = v, True
    if changed:
        rec._write(t.save)
        if emit:
            rec.emit({"type": "tab", "tab": TAB, "rows": t.rows, "can_undo": bool(t.undo_stack), "can_redo": bool(t.redo_stack)})
    return changed


def _move(src_dir: Path, dst_dir: Path, name: str):
    for sub, fname in (("", name), ("", name[:-4] + ".json"), ("thumbs", thumb_name(name))):
        a, b = src_dir / sub / fname, dst_dir / sub / fname
        if a.is_file() and not b.exists():
            b.parent.mkdir(parents=True, exist_ok=True)
            os.replace(a, b)


def sync_files(rec):
    """The files follow the table: a row that's gone (deleted, undone) → its files to deleted/; back → back."""
    d = folder(rec)
    t = rec.tables.get(TAB)
    if d is None or t is None or not d.is_dir():
        return
    want = {r.get("File") for r in t.rows if r.get("File")}
    gone = d / "deleted"
    for name in want:
        if NAME_RE.match(name) and not (d / name).exists() and (gone / name).exists():
            _move(gone, d, name)
    for p in d.glob("*.jpg"):
        if p.name not in want:
            _move(d, gone, p.name)


def file_path(rec, name: str, thumb: bool = False) -> Path | None:
    d = folder(rec)
    if d is None or not NAME_RE.match(name or "") or name.startswith("."):
        return None
    p = (d / "thumbs" / thumb_name(name)) if thumb else (d / name)
    return p if p.is_file() else None


def status(rec) -> dict:
    """Settings → Images: the folder's size and the free disk."""
    d = folder(rec)
    free = free_bytes(d) if d is not None else free_bytes(rec.cfg.data_dir)
    return {"bytes": dir_bytes(d), "count": len((rec.tables.get(TAB).rows if rec.tables.get(TAB) else [])),
            "free": free, "low": free is not None and free < WARN_FREE, "full": free is not None and free < MIN_FREE}
