"""Voice recording (0.64) as the rest of Spyhop sees it: a press makes a draft row at once and a recording
(the Recordings table and an audio file in the survey's audio folder); the whole survey can be recorded
as a backup in 10-minute files (audio/continuous, listed in continuous.csv). The microphone itself is
voice.py. Speech to text comes in a later version (the recordings say "saved" until then).
"""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import schema, voice
from .config import voice_scripts
from .recorder import ValueErrorMsg

log = logging.getLogger("spyhop.voice")

DISK_WARN = 2 * 1024 ** 3          # under 2 GB free: a warning
DISK_STOP = 500 * 1024 ** 2        # under 500 MB free: the backup stops (clips still record)
CONT_COLUMNS = ["File", "Start", "End", "Device", "SampleRate"]
AROUND_BEFORE_S = 30               # "Play the backup from 30 s before"


class VoiceService:
    def __init__(self, app):
        self.app = app
        self.rec = app.rec
        self.engine = voice.VoiceEngine(self._from_thread)
        self.loop: asyncio.AbstractEventLoop | None = None
        self.current: dict | None = None
        self.message = ""            # why the microphone isn't working, if it isn't
        self.devices: list[dict] = []
        self.fallback = False
        self.backup_error = ""
        self.disk_free = None
        self.backup_bytes = 0
        self.clip_bytes = 0
        self._prefix = None
        self._last_key = None
        self._retry_t = 0.0
        self._testing = False
        self.test_path = Path(self.rec.cfg.root) / "logs" / "voice-test.wav"
        self.rec.listeners.append(self._on_rec_msg)

    # -- plumbing ---------------------------------------------------------------------
    @property
    def st(self) -> dict:
        return self.rec.cfg.settings

    def attach(self, loop):
        self.loop = loop
        self._check_disk()
        self.sync()

    def _from_thread(self, ev: dict):
        if self.loop:
            self.loop.call_soon_threadsafe(self._on_event, ev)

    def _on_event(self, ev: dict):
        if ev.get("event") == "autostop" and self.current and ev.get("id") == self.current["rec_id"]:
            try:
                self.stop(why=ev.get("why", ""))
            except Exception:  # noqa: BLE001
                log.exception("stopping a recording failed")

    def _on_rec_msg(self, msg: dict):
        if msg.get("type") == "reload" and self.loop:      # a survey started, ended, closed or opened
            self.loop.call_soon(self.sync)

    def broadcast(self, **extra):
        self.app._broadcast_soon({"type": "voice", "voice": self.status(), **extra})

    def audio_dir(self) -> Path | None:
        s = self.rec.survey
        return self.rec.cfg.survey_dir(s["prefix"]) / "audio" if s else None

    def cont_dir(self) -> Path | None:
        a = self.audio_dir()
        return a / "continuous" if a else None

    def stream_rate(self) -> int:
        return voice.FORMATS.get(self.st.get("voice_format"), voice.FORMATS["wav16"])[1]

    def backup_wanted(self) -> bool:
        return bool(self.st.get("voice_backup")) and self.rec.survey_active() and not self.backup_error

    # -- keeping the stream and the backup as the settings and the survey want ---------------------
    def sync(self):
        prefix = self.rec.survey["prefix"] if self.rec.survey else None
        if prefix != self._prefix:
            if self.current:
                self.stop(why="survey")
            self.engine.stop_cont()
            self._prefix = prefix
            self.backup_error = ""
            if prefix:
                self._tidy_survey()
        ok, msg = voice.libraries()
        if not ok:
            self.message = msg
            self.broadcast_if_changed()
            return
        want = bool(self.st.get("voice_on")) or self.current is not None or self.backup_wanted() or self._testing
        if want:
            try:
                wanted = self.st.get("voice_device") or ""
                if not self.engine.running or self.engine.rate != self.stream_rate():
                    self.engine.close()
                    self.engine.open(wanted, self.stream_rate())
                self.fallback = bool(wanted) and self.engine.device != wanted
                self.message = ""
            except RuntimeError as e:
                self.message = str(e)
        elif self.engine.running and not self.current:
            self.engine.stop_cont()
            self.engine.close()
            self.fallback = False
        self.engine.preroll_s = float(self.st.get("voice_preroll_s", 1.5) or 0)
        if self.backup_wanted() and self.engine.running:
            if not self.engine.cont_on:
                self._start_backup()
        elif self.engine.cont_on:
            self.engine.stop_cont()
        self.broadcast_if_changed()

    def broadcast_if_changed(self):
        s = self.status()
        key = json.dumps({k: v for k, v in s.items() if k not in ("backup",)}, sort_keys=True, default=str) + \
            json.dumps({k: s["backup"][k] for k in ("on", "error", "warning", "file")}, default=str)
        if key != self._last_key:
            self._last_key = key
            self.app._broadcast_soon({"type": "voice", "voice": s})

    async def watch(self):
        """Every 2 s: the stream (a device unplugged, a fallback that can go back), disk space."""
        while True:
            await asyncio.sleep(2)
            try:
                self._tick()
            except Exception:  # noqa: BLE001
                log.exception("voice watch")

    def _tick(self):
        if self.engine.source is not None and not self.engine.running and not self.current:
            # the device went away: open the default (or whatever is there) and say so
            self.engine.close()
            voice.refresh_devices()
        if self.fallback and not self.current and not self.engine.cont_on and time.monotonic() > self._retry_t:
            self._retry_t = time.monotonic() + 10
            wanted = self.st.get("voice_device") or ""
            self.engine.close()
            voice.refresh_devices()
            if any(d["label"] == wanted for d in voice.list_devices()):
                log.info("the microphone %s is back", wanted)
        self._check_disk()
        self.sync()

    def sizes(self) -> tuple[int, int]:
        """Bytes of the recordings (clips) and of the whole-survey backup of the open survey."""
        a, cd = self.audio_dir(), self.cont_dir()
        try:
            self.clip_bytes = sum(f.stat().st_size for f in a.iterdir() if f.is_file()) if a and a.exists() else 0
            self.backup_bytes = sum(f.stat().st_size for f in cd.iterdir() if f.is_file()) if cd and cd.exists() else 0
        except OSError:
            pass
        return self.clip_bytes, self.backup_bytes

    def _check_disk(self):
        folder = self.audio_dir() or Path(self.rec.cfg.data_dir)
        try:
            p = folder if folder.exists() else folder.parent
            self.disk_free = shutil.disk_usage(p).free
        except OSError:
            self.disk_free = None
        self.sizes()
        if self.disk_free is not None and self.disk_free < DISK_STOP and self.engine.cont_on:
            self.engine.stop_cont()
            self.backup_error = (f"The whole-survey backup stopped: only {self.disk_free / 1024 ** 2:.0f} MB free on the disk. "
                                 "Recordings of presses still work. Free some space, then switch the backup off and on.")
            self.app._broadcast_soon({"type": "notice", "level": "error", "text": self.backup_error})

    # -- after a restart: finish what a crash left ---------------------------------------
    def _tidy_survey(self):
        a = self.audio_dir()
        if not a:
            return
        t = self.rec.tables.get("recordings")
        for r in list(t.rows if t else []):
            f = r.get("File", "")
            if f.endswith(".flac"):
                voice.finish_leftovers(a, {f})
            if r.get("Status") == "recording":
                ok = (a / f).exists() if f else False
                self.rec.system_update("recordings", r["RowID"], {"Status": "saved" if ok else "failed",
                                       "Notes": r.get("Notes") if ok else "Spyhop stopped while recording and the audio file is missing."},
                                       emit=False)
        cd = a / "continuous"
        rows = self._cont_rows(cd)
        if rows:
            voice.finish_leftovers(cd, {r["File"] for r in rows if r.get("File", "").endswith(".flac")})
            for r in rows:
                if not r.get("End"):
                    p = cd / r["File"]
                    try:
                        import soundfile as sf
                        frames = sf.info(str(p if p.exists() else p.with_suffix(".wav"))).duration
                        r["End"] = (datetime.fromisoformat(r["Start"]) + timedelta(seconds=frames)).isoformat(timespec="seconds")
                    except Exception:  # noqa: BLE001
                        pass
            self._write_cont_rows(cd, rows)

    # -- the continuous backup ---------------------------------------------------------
    @staticmethod
    def _cont_rows(cd: Path) -> list[dict]:
        p = cd / "continuous.csv"
        if not p.exists():
            return []
        with open(p, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    @staticmethod
    def _write_cont_rows(cd: Path, rows: list[dict]):
        cd.mkdir(parents=True, exist_ok=True)
        p = cd / "continuous.csv"
        tmp = p.with_name(p.name + ".tmp")
        with open(tmp, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CONT_COLUMNS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        tmp.replace(p)

    def _start_backup(self):
        cd = self.cont_dir()
        if not cd:
            return
        cd.mkdir(parents=True, exist_ok=True)
        flac = self.st.get("voice_backup_format", "flac16") == "flac16"
        tz = self.rec.tz()

        def iso(t):
            return datetime.fromtimestamp(t, tz).isoformat(timespec="seconds")

        def on_chunk(ev):
            def apply():
                rows = self._cont_rows(cd)
                if "open" in ev:
                    rows.append({"File": ev["open"], "Start": iso(ev["start"]), "End": "", "Device": ev.get("device", ""),
                                 "SampleRate": ev.get("rate", "")})
                else:
                    for r in rows:
                        if r["File"] == ev["close"]:
                            r["End"] = iso(ev["end"])
                self._write_cont_rows(cd, rows)
                self.broadcast_if_changed()
            if self.loop:
                self.loop.call_soon_threadsafe(apply)
            else:
                apply()

        self.engine.start_cont(cd, self.rec.survey["prefix"], flac, on_chunk)
        log.info("whole-survey backup started in %s", cd)

    def around(self, when: str) -> dict:
        """The backup chunk and offset for AROUND_BEFORE_S before this time (any row's time)."""
        cd = self.cont_dir()
        rows = self._cont_rows(cd) if cd else []
        if not rows:
            raise ValueErrorMsg("There's no whole-survey backup for this survey (Settings → Voice → Record the whole survey).")
        try:
            t = datetime.fromisoformat(when)
        except (TypeError, ValueError):
            raise ValueErrorMsg("That time can't be read.") from None
        want = t - timedelta(seconds=AROUND_BEFORE_S)
        live = self.engine.cont_where()
        for r in rows:
            start = datetime.fromisoformat(r["Start"])
            end = datetime.fromisoformat(r["End"]) if r.get("End") else (
                start + timedelta(seconds=live[1]) if live and live[0] == r["File"] else None)
            if end is None:
                continue
            if start <= t and want < end:
                off = max(0.0, (want - start).total_seconds())
                return {"file": r["File"], "offset": round(off, 1), "start": r["Start"],
                        "url": f"/api/voice/audio/continuous/{r['File']}"}
        raise ValueErrorMsg("The backup doesn't cover that time (it wasn't recording then).")

    # -- recordings ----------------------------------------------------------------------
    def _check_can_record(self):
        if self.rec.survey is None or not self.rec.survey_active():
            raise ValueErrorMsg("Start a survey to record (recordings belong to an active survey)."
                                if self.rec.survey is None or not self.rec.survey_ended() else
                                "This survey has ended, so nothing more can be recorded.")
        ok, msg = voice.libraries()
        if not ok:
            raise ValueErrorMsg(msg)

    def start(self, table: str, observer: str = "") -> dict:
        if table not in (*schema.DATA_TABS, "note"):
            raise ValueErrorMsg("Record for Sightings, Effort, Events or a note.")
        self._check_can_record()
        if self.current:
            self.stop(why="next")                       # a new press ends the one being recorded
        if not self.engine.running:
            try:
                self.engine.open(self.st.get("voice_device") or "", self.stream_rate())
            except RuntimeError as e:
                self.message = str(e)
                self.broadcast()
                raise ValueErrorMsg(str(e)) from None
        now = self.rec.now()
        iso = now.isoformat(timespec="seconds")
        v = self.rec.vessel()
        rt = self.rec.table("recordings")
        recno = rt.next_seq("RecNo")
        ext = voice.FORMATS.get(self.st.get("voice_format"), voice.FORMATS["wav16"])[0]
        prefix = self.rec.survey["prefix"]
        name = f"{prefix}_rec{recno:03d}_{now.strftime('%H%M%S')}.{ext}"
        observer = str(observer or "")
        row = None
        if table != "note":
            prefill = {"Observer": observer} if table == "sightings" and observer else None
            row = self.rec.new_row(table, prefill, _extra={"DateTime": iso, "Voice": f"rec={recno}"})["row"]
        cont = self.engine.cont_where()
        rr = self.rec.system_add("recordings", {
            "RecNo": recno, "DateTime": iso, "Lat": row.get("Lat") if row else (f"{v['lat']:.6f}" if v.get("has_fix") else ""),
            "Lon": row.get("Lon") if row else (f"{v['lon']:.6f}" if v.get("has_fix") else ""),
            "Alt": self.rec.platform()[1], "Obs": observer, "For": schema.REC_FOR[table], "Status": "recording",
            "Row": self.rec.row_label(table, row) if row else "", "LinkedTab": table if row else "",
            "LinkedRowID": row["RowID"] if row else "", "File": name,
            "ContFile": cont[0] if cont else "", "ContOffset": f"{cont[1]:.1f}" if cont else "", "Map": "1"})
        mode = self.st.get("voice_mode", "press")
        try:
            info = self.engine.start_clip(rr["RowID"], self.audio_dir() / name, self.st.get("voice_format", "wav16"),
                                          quiet_s=float(self.st.get("voice_quiet_s", 4) or 0),
                                          max_s=float(self.st.get("voice_max_s", 120) or 0),
                                          preroll=float(self.st.get("voice_preroll_s", 1.5) or 0) > 0)
        except Exception as e:  # noqa: BLE001
            self.rec.system_update("recordings", rr["RowID"], {"Status": "failed", "Notes": f"Couldn't record: {e}"})
            raise ValueErrorMsg(f"Couldn't record: {e}") from None
        self.current = {"rec_id": rr["RowID"], "recno": recno, "tab": table, "row_id": row["RowID"] if row else "",
                        "press": iso, "t0": time.time(), "observer": observer, "file": name, "mode": mode,
                        "lat": rr["Lat"], "lon": rr["Lon"], "hdg": row.get("VesHdg", "") if row else "",
                        "effort": self.rec.effort_at(now) if self.rec.tables["effort"].rows else "",
                        "preroll_s": info["preroll_s"]}
        self.broadcast(event="start")
        return self.status()

    def stop(self, discard: bool = False, delete_row: bool = True, why: str = "") -> dict:
        c = self.current
        if not c:
            return self.status()
        self.current = None
        res = self.engine.stop_clip(discard=discard)
        if discard:
            a = self.audio_dir()
            for suffix in (".json", ".wav"):
                try:
                    (a / Path(c["file"]).with_suffix(suffix).name).unlink()
                except (OSError, TypeError):
                    pass
            self.rec.system_delete("recordings", c["rec_id"])
            if delete_row and c["tab"] in schema.DATA_TABS and c["row_id"]:
                try:
                    self.rec.delete(c["tab"], c["row_id"])
                except Exception:  # noqa: BLE001
                    pass
        else:
            secs = max(0.0, (res or {}).get("seconds", 0) - (res or {}).get("preroll_s", 0))
            self.rec.system_update("recordings", c["rec_id"], {"Status": "note" if c["tab"] == "note" else "saved",
                                                              "Len": f"{secs:.1f}"})
            self.rec.voice_links()               # its row deleted while it recorded → no-row
            self._sidecar(c, res, secs)
        self.sync()
        self.broadcast(event="stop", stopped={"recno": c["recno"], "why": why, "discarded": discard, "tab": c["tab"]})
        return self.status()

    def _exists(self, rec_id: str) -> bool:
        try:
            self.rec.table("recordings").get(rec_id)
            return True
        except KeyError:
            return False

    def _sidecar(self, c: dict, res: dict | None, secs: float):
        a = self.audio_dir()
        if not a:
            return
        doc = {"spyhop_recording": 1, "recno": c["recno"], "press": c["press"], "for": schema.REC_FOR[c["tab"]],
               "table": c["tab"] if c["tab"] != "note" else "", "observer": c["observer"], "file": c["file"],
               "seconds": round(secs, 2), "preroll_s": round((res or {}).get("preroll_s", 0), 2),
               "sample_rate": self.engine.rate, "device": self.engine.device, "stopped_by": (res or {}).get("ended") or "press",
               "lat": c["lat"], "lon": c["lon"], "heading": c["hdg"], "effort": c["effort"],
               "transcript": None, "words": None, "engine": None, "parse": None}
        try:
            p = a / Path(c["file"]).with_suffix(".json").name
            p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        except OSError as e:
            log.warning("writing the recording's details failed: %s", e)

    def switch(self, table: str) -> dict:
        """Change what the recording in progress is for: its draft row moves to that table (same time and position)."""
        c = self.current
        if not c:
            raise ValueErrorMsg("Nothing is being recorded.")
        if table == c["tab"]:
            return self.status()
        if table not in (*schema.DATA_TABS, "note"):
            raise ValueErrorMsg("Record for Sightings, Effort, Events or a note.")
        if c["tab"] in schema.DATA_TABS and c["row_id"]:
            try:
                self.rec.delete(c["tab"], c["row_id"])
            except Exception:  # noqa: BLE001
                pass
        row = None
        if table != "note":
            prefill = {"Observer": c["observer"]} if table == "sightings" and c["observer"] else None
            extra = {"DateTime": c["press"], "Voice": f"rec={c['recno']}"}
            if table == "sightings" and c["hdg"]:
                extra["VesHdg"] = c["hdg"]
            row = self.rec.new_row(table, prefill, c["lat"] or None, c["lon"] or None, _extra=extra)["row"]
        c["tab"], c["row_id"] = table, row["RowID"] if row else ""
        self.rec.system_update("recordings", c["rec_id"], {
            "For": schema.REC_FOR[table], "Row": self.rec.row_label(table, row) if row else "",
            "LinkedTab": table if row else "", "LinkedRowID": row["RowID"] if row else ""})
        self.broadcast(event="switch")
        return self.status()

    def set_observer(self, observer: str) -> dict:
        c = self.current
        if not c:
            raise ValueErrorMsg("Nothing is being recorded.")
        c["observer"] = str(observer or "")
        self.rec.system_update("recordings", c["rec_id"], {"Obs": c["observer"]})
        if c["tab"] == "sightings" and c["row_id"]:
            try:
                self.rec.edit("sightings", c["row_id"], {"Observer": c["observer"]})
            except Exception:  # noqa: BLE001
                pass
        self.broadcast()
        return self.status()

    def make_row(self, rec_id: str, table: str) -> dict:
        """A Note only (or a recording whose row was deleted) becomes a row, at the recording's time and position."""
        if table not in schema.DATA_TABS:
            raise ValueErrorMsg("Make a Sighting, Effort or Event row.")
        self._check_can_record()
        try:
            r = dict(self.rec.table("recordings").get(rec_id))
        except KeyError:
            raise ValueErrorMsg("That recording no longer exists.") from None
        if r.get("Status") not in ("note", "no-row"):
            raise ValueErrorMsg("That recording already has a row.")
        prefill = {"Observer": r["Obs"]} if table == "sightings" and r.get("Obs") else None
        row = self.rec.new_row(table, prefill, r.get("Lat") or None, r.get("Lon") or None,
                               _extra={"DateTime": r["DateTime"], "Voice": f"rec={r['RecNo']}"})["row"]
        self.rec.system_update("recordings", rec_id, {"For": schema.REC_FOR[table], "Status": "saved",
                                                      "Row": self.rec.row_label(table, row), "LinkedTab": table,
                                                      "LinkedRowID": row["RowID"]})
        return {"tab": table, "row": row}

    def delete_recording(self, rec_id: str):
        if self.current and self.current["rec_id"] == rec_id:
            raise ValueErrorMsg("It's still recording: Discard it instead.")
        try:
            r = self.rec.table("recordings").get(rec_id)
        except KeyError:
            return
        a = self.audio_dir()
        if a and r.get("File"):
            for p in (a / r["File"], a / Path(r["File"]).with_suffix(".json").name, a / Path(r["File"]).with_suffix(".txt").name):
                try:
                    p.unlink()
                except OSError:
                    pass
        self.rec.system_delete("recordings", rec_id)

    def audio_path(self, name: str, continuous: bool = False) -> Path | None:
        from .server import plain_file
        folder = self.cont_dir() if continuous else self.audio_dir()
        if not folder:
            return None
        # a FLAC still being recorded is a WAV until it closes
        return plain_file(folder, name) or (plain_file(folder, str(Path(name).with_suffix(".wav"))) if name.endswith(".flac") else None)

    async def test(self, seconds: float = 5) -> dict:
        """Record a few seconds into Spyhop's logs folder, to play back in Settings → Voice."""
        if self.current:
            raise ValueErrorMsg("A recording is in progress.")
        ok, msg = voice.libraries()
        if not ok:
            raise ValueErrorMsg(msg)
        opened_here = not self.engine.running
        self._testing = True
        try:
            if opened_here:
                self.engine.open(self.st.get("voice_device") or "", self.stream_rate())
            self.engine.start_clip("test", self.test_path, "wav16", preroll=False)
        except Exception as e:  # noqa: BLE001
            self._testing = False
            raise ValueErrorMsg(f"The microphone couldn't record: {e}") from None
        self.broadcast()
        peaks = []
        try:
            for _ in range(int(seconds * 10)):
                await asyncio.sleep(0.1)
                peaks.append(float(self.engine.peak_db))
                if self.current:                    # a real press wins
                    break
            res = self.engine.stop_clip() if (self.engine.clip or {}).get("id") == "test" else None
        finally:
            self._testing = False
        if opened_here:
            self.sync()
        loudest = max(peaks) if peaks else -120.0
        return {"url": "/api/voice/test-audio", "seconds": round((res or {}).get("seconds", 0), 1),
                "peak_db": round(loudest, 1), "silent": bool(self.engine.zero_s >= 3 or loudest <= -90),
                "hint": voice.permission_hint() if loudest <= -90 else ""}

    # -- what the windows show ---------------------------------------------------------
    def status(self) -> dict:
        ok, msg = voice.libraries()
        c = self.current
        k = self.engine.cont_where()
        free = self.disk_free
        warn = ""
        if free is not None and free < DISK_WARN and (self.st.get("voice_backup") or c):
            warn = f"Only {free / 1024 ** 3:.1f} GB free on the disk."
        return {
            "available": ok, "message": self.message or msg, "running": self.engine.running,
            "device": self.engine.device, "wanted": self.st.get("voice_device") or "", "fallback": self.fallback,
            "silent_input": self.engine.silent_input, "permission_hint": voice.permission_hint() if self.engine.silent_input else "",
            "can_record": ok and self.rec.survey is not None and self.rec.survey_active(),
            "current": None if not c else {k2: c[k2] for k2 in ("recno", "tab", "row_id", "press", "observer", "mode",
                                                                   "lat", "lon", "hdg", "effort", "t0", "file")},
            "backup": {"on": self.engine.cont_on, "wanted": bool(self.st.get("voice_backup")), "file": k[0] if k else "",
                       "error": self.backup_error, "warning": warn, "bytes": self.backup_bytes, "clip_bytes": self.clip_bytes,
                       "free": free},
            "scripts": voice_scripts(self.st),
            "rate": self.engine.rate,
        }

    def level(self) -> dict:
        return self.engine.level()

    def shutdown(self):
        try:
            if self.current:
                self.stop(why="quit")
        finally:
            self.engine.shutdown()
