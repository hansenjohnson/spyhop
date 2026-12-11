"""Voice recording (0.64) as the rest of Spyhop sees it: a press makes a draft row at once and a recording
(the Recordings table and an audio file in the survey's audio folder); the whole survey can be recorded
as a backup in 10-minute files (audio/continuous, listed in continuous.csv). The microphone itself is
voice.py. Speech to text (0.66): after each recording, when it's on, the clip waits its turn ("waiting"),
is transcribed in the worker process (voice_stt.py, stt_worker.py), read into its row (voice_parse.py), and the
filled cells are flagged in the row's Voice column until someone checks them.
"""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import os
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import schema, voice, voice_parse, voice_stt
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
        # 0.66: speech to text
        self.stt = voice_stt.SpeechToText(self.rec.cfg.root, self._stt_changed)
        self._kick: asyncio.Event | None = None
        self.stt_now: dict | None = None
        self.stt_why = ""

    # -- plumbing ---------------------------------------------------------------------
    @property
    def st(self) -> dict:
        return self.rec.cfg.settings

    def attach(self, loop):
        self.loop = loop
        self._kick = asyncio.Event()
        self._check_disk()
        self.sync()
        self.app.spawn(self.stt_pump())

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
        return self.audio_on() and bool(self.st.get("voice_backup")) and self.rec.survey_active() and not self.backup_error

    def audio_on(self) -> bool:
        """0.80: audio recording switched on (Settings → General); off, nothing is recorded."""
        return self.st.get("audio", True) is not False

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
        want = (self.audio_on() and bool(self.st.get("voice_on"))) or self.current is not None or self.backup_wanted() or self._testing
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
        self.kick()                     # 0.66: the battery or a download may let waiting recordings go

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
                                 "Voice recordings (record keys) still work. Free some space, then switch the backup off and on.")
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
            if r.get("Status") == "transcribing":          # 0.66: Spyhop stopped while transcribing it
                self.rec.system_update("recordings", r["RowID"], {"Status": "waiting"}, emit=False)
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
            raise ValueErrorMsg("There's no whole-survey backup for this survey (Settings → Audio → Record the whole survey).")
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
        if not self.audio_on():
            raise ValueErrorMsg("Audio recording is off (Settings → General → Audio).")
        if self.rec.survey is None or not self.rec.survey_active():
            raise ValueErrorMsg("Start a survey to record (recordings belong to an active survey)."
                                if self.rec.survey is None or not self.rec.survey_ended() else
                                "This survey has ended, so nothing more can be recorded.")
        ok, msg = voice.libraries()
        if not ok:
            raise ValueErrorMsg(msg)

    def start(self, table: str, observer: str = "", row_id: str = "", clear: list | None = None) -> dict:
        """A new recording. row_id (0.70.2, Record again): for that row instead of a new one; its values in clear
        (those the last recording filled in and nobody checked) are emptied for this one to fill."""
        if table == "events":
            table = self.rec._events_target()          # 0.68: an event with no table of its own → Events
        if table not in (*schema.voice_tabs(), "note"):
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
        if row_id and table != "note":
            row = self.rec.voice_rebind(table, row_id, recno, clear or [])
        elif table != "note":
            prefill = {"Observer": observer} if table == "sightings" and observer else None
            row = self.rec.new_row(table, prefill, _extra={"DateTime": iso, "Voice": f"rec={recno}"})["row"]
        cont = self.engine.cont_where()
        rr = self.rec.system_add("recordings", {
            "RecNo": recno, "DateTime": iso, "PlatformLat": row.get("PlatformLat") if row else (f"{v['lat']:.6f}" if v.get("has_fix") else ""),
            "PlatformLon": row.get("PlatformLon") if row else (f"{v['lon']:.6f}" if v.get("has_fix") else ""),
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
                        "lat": rr["PlatformLat"], "lon": rr["PlatformLon"], "hdg": row.get("VesHdg", "") if row else "",
                        "effort": self.rec.effort_at(now) if self.rec.tables["effort"].rows else "",
                        "preroll_s": info["preroll_s"], "draft": {} if row_id else self._draft(row), "again": bool(row_id)}
        self.broadcast(event="start")
        return self.status()

    def restart(self) -> dict:
        """0.70.2: start the recording in progress over (a slip): its audio so far is dropped; the same recording,
        row, time and position go on, without the pre-roll (it had the slip in it)."""
        c = self.current
        if not c:
            raise ValueErrorMsg("Nothing is being recorded.")
        self.engine.stop_clip(discard=True)
        a = self.audio_dir()
        for name in (c["file"], Path(c["file"]).with_suffix(".wav").name, Path(c["file"]).with_suffix(".json").name):
            try:
                (a / name).unlink()
            except (OSError, TypeError):
                pass
        try:
            info = self.engine.start_clip(c["rec_id"], a / c["file"], self.st.get("voice_format", "wav16"),
                                          quiet_s=float(self.st.get("voice_quiet_s", 4) or 0),
                                          max_s=float(self.st.get("voice_max_s", 120) or 0), preroll=False)
        except Exception as e:  # noqa: BLE001
            self.current = None
            self.rec.system_update("recordings", c["rec_id"], {"Status": "failed", "Notes": f"Couldn't record: {e}"})
            raise ValueErrorMsg(f"Couldn't record: {e}") from None
        c["t0"], c["preroll_s"] = time.time(), info["preroll_s"]
        c["restarts"] = c.get("restarts", 0) + 1
        self.broadcast(event="restart")
        return self.status()

    def record_again(self, rec_id: str) -> dict:
        """0.70.2: a recording with a mistake in it: delete it and record its row again. The values it filled in that
        nobody has checked (still marked from speech) are emptied for the new recording to fill; checked or typed
        values stay."""
        try:
            r = dict(self.rec.table("recordings").get(rec_id))
        except KeyError:
            raise ValueErrorMsg("That recording no longer exists.") from None
        tab, rid = r.get("LinkedTab"), r.get("LinkedRowID")
        if self.current:
            raise ValueErrorMsg("Something is being recorded: stop it first.")
        if r.get("Status") in ("recording", "transcribing"):
            raise ValueErrorMsg("Wait until it has been transcribed.")
        try:
            row = self.rec.table(tab).get(rid) if tab in schema.voice_tabs() and rid else None
        except KeyError:
            row = None
        if row is None:
            raise ValueErrorMsg("It has no row to record again: make a row from it, or record a new one.")
        f = voice_parse.flags(row.get("Voice"))
        clear = [k for k in f["u"] + f["q"]] if f.get("rec") == str(r.get("RecNo")) else []
        self._check_can_record()
        st = self.start(tab, r.get("Obs", ""), row_id=rid, clear=clear)        # a new number, then the old one goes
        self.delete_recording(rec_id)
        return self.status() if st else st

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
            if delete_row and c["tab"] in schema.voice_tabs() and c["row_id"]:
                try:
                    self.rec.delete(c["tab"], c["row_id"])
                except Exception:  # noqa: BLE001
                    pass
        else:
            secs = max(0.0, (res or {}).get("seconds", 0) - (res or {}).get("preroll_s", 0))
            st = "waiting" if self.st.get("voice_stt") else ("note" if c["tab"] == "note" else "saved")
            self.rec.system_update("recordings", c["rec_id"], {"Status": st, "Len": f"{secs:.1f}"})
            self.rec.voice_links()               # its row deleted while it recorded → no-row
            self._sidecar(c, res, secs)
        self.sync()
        self.broadcast(event="stop", stopped={"recno": c["recno"], "why": why, "discarded": discard, "tab": c["tab"]})
        self.kick()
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
               "transcript": None, "words": None, "engine": None, "parse": None, "draft": c.get("draft") or {}}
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
        if table == "events":
            table = self.rec._events_target()          # 0.68: an event with no table of its own → Events
        if table not in (*schema.voice_tabs(), "note"):
            raise ValueErrorMsg("Record for Sightings, Effort, Events or a note.")
        if c["tab"] in schema.voice_tabs() and c["row_id"]:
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
        c["draft"] = self._draft(row)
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
        if table == "events":
            table = self.rec._events_target()
        if table not in schema.voice_tabs():
            raise ValueErrorMsg("Make a Sighting, Effort or Event row.")
        self._check_can_record()
        try:
            r = dict(self.rec.table("recordings").get(rec_id))
        except KeyError:
            raise ValueErrorMsg("That recording no longer exists.") from None
        if r.get("Status") not in ("note", "no-row"):
            raise ValueErrorMsg("That recording already has a row.")
        prefill = {"Observer": r["Obs"]} if table == "sightings" and r.get("Obs") else None
        row = self.rec.new_row(table, prefill, r.get("PlatformLat") or None, r.get("PlatformLon") or None,
                               _extra={"DateTime": r["DateTime"], "Voice": f"rec={r['RecNo']}"})["row"]
        self.rec.system_update("recordings", rec_id, {"For": schema.REC_FOR[table], "Status": "saved",
                                                      "Row": self.rec.row_label(table, row), "LinkedTab": table,
                                                      "LinkedRowID": row["RowID"]})
        sc = self._read_sidecar(r)
        if sc is not None:
            sc["draft"] = self._draft(row)
            if sc.get("transcript"):                     # 0.66: a transcribed note fills its new row
                self._fill(table, row["RowID"], sc)
                self.rec.system_update("recordings", rec_id, {"Status": "filled"})
                self.rec.voice_links()
            self._write_sidecar(r, sc)
        return {"tab": table, "row": self.rec.table(table).get(row["RowID"])}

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
        self.rec.forget_recording(r.get("RecNo"))        # 0.67.1: its row no longer offers ▶

    def audio_path(self, name: str, continuous: bool = False) -> Path | None:
        from .server import plain_file
        folder = self.cont_dir() if continuous else self.audio_dir()
        if not folder:
            return None
        # a FLAC still being recorded is a WAV until it closes
        return plain_file(folder, name) or (plain_file(folder, str(Path(name).with_suffix(".wav"))) if name.endswith(".flac") else None)

    async def test(self, seconds: float = 5) -> dict:
        """Record a few seconds into Spyhop's logs folder, to play back in Settings → Audio."""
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

    # -- 0.66: speech to text -----------------------------------------------------------------
    @staticmethod
    def _draft(row: dict | None) -> dict:
        """The row as the press made it: cells still like this weren't typed by anyone, so speech may fill them."""
        return {k: v for k, v in (row or {}).items() if k not in ("RowID", "Voice")}

    def _stt_changed(self):
        if self.loop:
            self.loop.call_soon_threadsafe(self._stt_broadcast)

    def _stt_broadcast(self):
        self.app._broadcast_soon({"type": "voice", "voice": self.status()})

    def kick(self):
        if self._kick is not None:
            self._kick.set()

    def stt_ready(self) -> tuple[bool, str]:
        st = self.st
        if not st.get("voice_stt"):
            return False, "Speech to text is off on this computer."
        if not self.stt.installed():
            return False, "The speech-to-text engine isn't installed yet (Settings → Audio)."
        m = st.get("voice_model") or "small.en"
        if not self.stt.has_model(m):
            info = voice_stt.model_info(m) or {"label": m}
            return False, f"The {info['label']} model isn't downloaded yet (Settings → Audio)."
        b = getattr(self.app, "battery", None)
        power = st.get("voice_stt_power", "any")
        if b and not b.get("plugged") and power != "any":
            if power == "plugged":
                return False, "Waiting until the computer is plugged in."
            pct = int(st.get("voice_stt_min_pct") or 30)
            if (b.get("percent") or 0) < pct:
                return False, f"Waiting: the battery is below {pct} %."
        return True, ""

    def _rows_with(self, *statuses) -> list[dict]:
        t = self.rec.tables.get("recordings")
        return [r for r in (t.rows if t else []) if r.get("Status") in statuses]

    def stt_status(self) -> dict:
        ok, why = self.stt_ready()
        return {"engine": self.stt.engine(), "models": self.stt.models(), "ready": ok, "why": why,
                "now": self.stt_now, "waiting": len(self._rows_with("waiting")),
                "untranscribed": len([r for r in self._rows_with("saved", "note", "failed") if r.get("File") and not r.get("Transcript")])}

    async def stt_pump(self):
        """One recording at a time, in order, whenever there are waiting ones and speech to text can run."""
        while True:
            await self._kick.wait()
            self._kick.clear()
            try:
                while True:
                    ok, why = self.stt_ready()
                    if why != self.stt_why:
                        self.stt_why = why
                        self.broadcast_if_changed()
                    if not ok or self.rec.survey is None:
                        break
                    waiting = sorted(self._rows_with("waiting"), key=lambda r: int(r.get("RecNo") or 0))
                    if not waiting:
                        break
                    await self._transcribe(waiting[0])
            except Exception:  # noqa: BLE001
                log.exception("speech to text")
                await asyncio.sleep(5)

    def _audio_file(self, r: dict) -> Path | None:
        a = self.audio_dir()
        if not a or not r.get("File"):
            return None
        p = a / r["File"]
        if p.exists():
            return p
        w = p.with_suffix(".wav")
        return w if w.exists() else None

    def vocabulary(self, tab: str) -> str:
        """Whisper's prompt: the script's examples, the names it may hear, and the template's extra words."""
        sc = voice_scripts(self.st).get(tab) or []
        parts = [p["example"] for p in sc if p.get("example")]
        names = []
        for c in schema.TABS.get(tab, {}).get("columns", []):
            lst = c.get("list")
            if lst in ("species", "behaviors", "cues", "crew", "event_types", "weather", "effort"):
                names += [r["name"] for r in self.rec.cfg.lists.get(lst, []) if r.get("name") not in ("Other", "Start", "End", "ERROR")]
        text = ", ".join(parts)
        extra = str(self.st.get("voice_words") or "").strip()
        if extra:
            text = f"{text}. {extra}" if text else extra
        names_text = ", ".join(dict.fromkeys(names))
        if names_text:
            text = f"{text}. {names_text}" if text else names_text
        return text[:900]

    def parse_ctx(self, tab: str) -> voice_parse.Ctx:
        cols = schema.TABS[tab]["columns"]
        lists = {}
        for c in cols:
            ln = c.get("list")
            if not ln or ln in lists:
                continue
            if ln in self.rec.cfg.lists:
                lists[ln] = [dict(r) for r in self.rec.cfg.lists[ln]]
            else:
                lists[ln] = [{"name": v} for v in (self.rec.list_values(ln) or [])]
        lists.setdefault("crew", [dict(r) for r in self.rec.cfg.lists.get("crew", [])])
        lists.setdefault("glare", [dict(r) for r in self.rec.cfg.lists.get("glare", [])])
        ret = [r["name"] for r in self.rec.cfg.lists.get("reticles", [])]
        du = str(self.st.get("distance_unit") or "")
        default = du[len(schema.RETICLE_UNIT):] if du.startswith(schema.RETICLE_UNIT) else ""
        return voice_parse.Ctx(cols, lists, voice_scripts(self.st).get(tab) or [], ret, default)

    def _sidecar_path(self, r: dict) -> Path | None:
        a = self.audio_dir()
        return a / Path(r["File"]).with_suffix(".json").name if a and r.get("File") else None

    def _read_sidecar(self, r: dict) -> dict | None:
        p = self._sidecar_path(r)
        if not p:
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"spyhop_recording": 1, "recno": r.get("RecNo"), "file": r.get("File")}

    def _write_sidecar(self, r: dict, doc: dict):
        p = self._sidecar_path(r)
        if not p:
            return
        try:
            p.write_text(json.dumps(doc, indent=1), encoding="utf-8")
            if doc.get("transcript") is not None:          # a plain transcript beside the audio
                p.with_suffix(".txt").write_text((doc.get("transcript") or "") + "\n", encoding="utf-8")
        except OSError as e:
            log.warning("writing the recording's details failed: %s", e)

    async def _transcribe(self, r: dict):
        rid, prefix = r["RowID"], self.rec.survey["prefix"]
        path = self._audio_file(r)
        if path is None:
            self.rec.system_update("recordings", rid, {"Status": "failed", "Notes": "The audio file is missing."})
            return
        model = self.st.get("voice_model") or "small.en"
        tab = r.get("LinkedTab") if r.get("LinkedTab") in schema.voice_tabs() else ("sightings" if r.get("For") == "Note" else r.get("LinkedTab") or "sightings")
        job = {"path": str(path), "model_dir": str(self.stt.model_dir(model)), "prompt": self.vocabulary(tab),
               "highpass": bool(self.st.get("voice_highpass", True)), "threads": max(1, (os.cpu_count() or 2) // 2),
               "beam": 5, "fake": voice_stt.FAKE, "skip_silence": True}
        self.rec.system_update("recordings", rid, {"Status": "transcribing"})
        self.stt_now = {"recno": r.get("RecNo"), "since": time.time(), "model": model}
        self.broadcast()
        try:
            res = await self.stt.run("transcribe", job)
        except Exception as e:  # noqa: BLE001
            log.warning("transcribing %s failed: %s", r.get("File"), e)
            if self.rec.survey and self.rec.survey["prefix"] == prefix and self._exists(rid):
                self.rec.system_update("recordings", rid, {"Status": "failed", "Notes": f"Speech to text failed: {e}"})
            return
        finally:
            self.stt_now = None
            self.broadcast()
        if not self.rec.survey or self.rec.survey["prefix"] != prefix or not self._exists(rid):
            return                                       # the survey closed meanwhile: it waits again when reopened
        self.apply_transcript(rid, res, f"whisper {model}")

    def apply_transcript(self, rid: str, res: dict, engine: str):
        r = dict(self.rec.table("recordings").get(rid))
        sc = self._read_sidecar(r) or {}
        text = (res.get("text") or "").strip()
        sc.update({"transcript": text, "words": res.get("words") or [], "engine": engine,
                   "stt": {k: res.get(k) for k in ("avg_logprob", "no_speech_prob", "duration", "seconds", "speech")}})
        upd = {"Transcript": text[:200], "Engine": engine}
        if not text:
            upd["Status"] = "no-speech"
        else:
            tab, row_id = r.get("LinkedTab"), r.get("LinkedRowID")
            linked = tab in schema.voice_tabs() and row_id and any(x["RowID"] == row_id for x in self.rec.tables[tab].rows)
            if linked:
                sc["unsure_all"] = res.get("avg_logprob") is not None and res["avg_logprob"] < -0.9
                self._fill(tab, row_id, sc)
                upd["Status"] = "filled"
            else:
                upd["Status"] = "transcribed"
        self._write_sidecar(r, sc)
        self.rec.system_update("recordings", rid, upd)
        self.rec.voice_links()                           # filled → checked when nothing is left to check

    def _fill(self, tab: str, row_id: str, sc: dict):
        """Read the transcript into the row: only cells that are empty, still as the press left them, or still
        flagged; unsure ones as a guess (q) or left empty (m), as Settings → Audio says."""
        ctx = self.parse_ctx(tab)
        p = voice_parse.parse(sc.get("transcript") or "", tab, ctx)
        row = self.rec.table(tab).get(row_id)
        draft = sc.get("draft") or {}
        flagged = voice_parse.flagged(row.get("Voice"))
        blank = self.st.get("voice_unsure") == "blank"
        values, q, m, kept = {}, [], [], {}
        for col, v in p["values"].items():
            cur = str(row.get(col, "") or "")
            if cur and col not in flagged and cur != str(draft.get(col, "")):
                kept[col] = cur                              # someone typed it: speech never overwrites that
                continue
            sure = v["sure"] and not sc.get("unsure_all")
            if not sure and blank:
                m.append(col)
                continue
            values[col] = v["value"]
            if not sure:
                q.append(col)
        need = []
        for prompt in voice_scripts(self.st).get(tab) or []:
            for col in prompt.get("columns") or []:
                c = schema.column(tab, col)
                required = bool(c.get("required"))          # 0.69: each column's switch (Template → Tables)
                if c and not c.get("hidden") and required and col not in need:
                    need.append(col)
        for col in need:
            if col not in values and col not in m and not str(row.get(col, "") or ""):
                m.append(col)
        res = self.rec.voice_fill(tab, row_id, values, {"q": q, "m": m})
        sc["parse"] = {k: v for k, v in p["values"].items()}
        sc["leftover"] = p["leftover"]
        sc["applied"] = res["applied"]
        sc["skipped"] = res["skipped"]
        sc["kept"] = kept
        return res

    def transcribe_again(self, rec_id: str | None = None, everything: bool = False) -> int:
        """Queue one recording (again), or every one with audio and no transcript yet."""
        rows = self.rec.tables.get("recordings").rows if self.rec.tables.get("recordings") else []
        n = 0
        for r in rows:
            if r.get("Status") in ("recording", "transcribing", "waiting") or not r.get("File"):
                continue
            if (rec_id and r["RowID"] == rec_id) or (everything and not r.get("Transcript") and r.get("Status") in ("saved", "note", "failed")):
                self.rec.system_update("recordings", r["RowID"], {"Status": "waiting"})
                n += 1
        if rec_id and not n:
            raise ValueErrorMsg("That recording can't be transcribed now (it's recording, waiting already, or has no audio).")
        self.kick()
        return n

    def details(self, rec_id: str) -> dict:
        try:
            r = dict(self.rec.table("recordings").get(rec_id))
        except KeyError:
            raise ValueErrorMsg("That recording no longer exists.") from None
        sc = self._read_sidecar(r) or {}
        return {k: sc.get(k) for k in ("transcript", "words", "engine", "parse", "leftover", "applied", "skipped", "kept", "stt")}

    def leftover_to_notes(self, rec_id: str) -> dict:
        r = dict(self.rec.table("recordings").get(rec_id))
        sc = self._read_sidecar(r) or {}
        left = (sc.get("leftover") or "").strip()
        tab, row_id = r.get("LinkedTab"), r.get("LinkedRowID")
        if not left or tab not in schema.voice_tabs() or not row_id:
            raise ValueErrorMsg("There are no unused words, or the recording has no row.")
        row = self.rec.table(tab).get(row_id)
        notes = str(row.get("Notes") or "")
        res = self.rec.edit(tab, row_id, {"Notes": f"{notes}; {left}" if notes else left})
        sc["leftover"] = ""
        self._write_sidecar(r, sc)
        return res

    async def speed_test(self, key: str) -> dict:
        if not self.stt.installed() or not self.stt.has_model(key):
            raise ValueErrorMsg("Install the engine and download that model first.")
        job = {"model_dir": str(self.stt.model_dir(key)), "threads": max(1, (os.cpu_count() or 2) // 2), "beam": 5,
               "fake": voice_stt.FAKE}
        try:
            res = await self.stt.run("speed_test", job)
        except Exception as e:  # noqa: BLE001
            raise ValueErrorMsg(f"The test failed: {e}") from None
        self.stt.save_speed(key, res)
        self.broadcast()
        return res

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
            "stt": self.stt_status(),
        }

    def level(self) -> dict:
        return self.engine.level()

    def shutdown(self):
        try:
            if self.current:
                self.stop(why="quit")
        finally:
            self.engine.shutdown()
            self.stt.shutdown()
