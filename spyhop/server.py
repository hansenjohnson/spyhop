"""Local web server: REST API, websocket for live updates, tiles and static files."""
from __future__ import annotations

import asyncio
import mimetypes
import json
from datetime import datetime, timezone
from urllib.parse import quote
import logging
import os
import platform
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from aiohttp import web, WSMsgType

# typed keys for values kept on the aiohttp Application (0.61: aiohttp warns about plain string keys)
VIEWER_KEY = web.AppKey("viewer", bool)
PERF_KEY = web.AppKey("perf", object)

from .recorder import Recorder, ValueErrorMsg
from . import awake, battery, net, __version__, diag, feeds, images, reports, routes, schema, templates, uninstall, updater
from .browser import find_chrome, html_to_pdf, PdfError
from .sources import SourceManager, list_serial_ports, clean_path
from . import store
from .store import safe_name
mimetypes.add_type("text/javascript", ".mjs")   # the MapLibre modules
from . import tiles as tiles_mod
from .tiles import TileService
from . import sharing as sharing_mod
from . import backups as backups_mod
from . import trackers as trackers_mod
from . import ais as ais_mod
from . import nav as nav_mod

log = logging.getLogger(__name__)
perf_log = logging.getLogger("spyhop.slow")


action_log = logging.getLogger("spyhop.action")
QUIET_POSTS = {"/api/client-log"}


@web.middleware
async def timing(request, handler):
    """Time every request; log slow ones and every action (POST) with its outcome, never its data."""
    t = time.perf_counter()
    status, note = 500, ""
    try:
        resp = await handler(request)
        status = resp.status
        if status >= 400 and isinstance(resp, web.Response) and resp.body:
            try:
                note = json.loads(resp.body).get("error", "")
            except (ValueError, TypeError, AttributeError):
                pass
        return resp
    except web.HTTPException as e:
        status = e.status
        raise
    finally:
        ms = (time.perf_counter() - t) * 1000
        perf = request.app.get(PERF_KEY)
        if perf is not None and request.path != "/ws":
            perf.request(request.path, ms)
        if ms > App.SLOW_REQ_MS and request.path != "/ws":
            what = ("map tile from the internet" if request.path.startswith("/tiles/s/")
                    else "chart tile (MBTiles)" if request.path.startswith("/tiles/mb/") else request.path)
            perf_log.warning("slow request: %s took %.0f ms", what, ms)
        if request.method == "POST" and request.path not in QUIET_POSTS:
            outcome = "ok" if status < 400 else f"refused ({status}): {note}" if status < 500 else f"FAILED ({status}): {note}"
            (action_log.info if status < 500 else action_log.error)("%s %s in %.0f ms", request.path, outcome, ms)
WEB = Path(__file__).parent / "web"


def open_path(p: Path):
    p = Path(p)
    system = platform.system()
    if system == "Windows":
        os.startfile(str(p))  # type: ignore[attr-defined]
    elif system == "Darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


def _as_q(s: str) -> str:
    """A string for inside AppleScript double quotes."""
    return str(s).replace("\\", "\\\\").replace('"', '\\"')


def _ps_q(s: str) -> str:
    """A string for inside PowerShell single quotes."""
    return str(s).replace("'", "''")


def choose_file_dialog(start: str, prompt: str = "Choose a file") -> str | None:
    """Native file chooser via the operating system (no GUI toolkit needed). `start` is a folder."""
    system = platform.system()
    try:
        if system == "Darwin":
            script = (f'POSIX path of (choose file with prompt "{_as_q(prompt)}" '
                      f'default location (POSIX file "{_as_q(start)}"))')
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
            return r.stdout.strip() or None if r.returncode == 0 else None
        if system == "Windows":
            ps = ("Add-Type -AssemblyName System.Windows.Forms;" + _PS_OWNER +
                  "$f=New-Object System.Windows.Forms.OpenFileDialog;"
                  f"$f.Title='{_ps_q(prompt)}';"
                  f"$f.InitialDirectory='{_ps_q(start)}';"
                  "$f.Filter='NMEA logs (*.nmea;*.txt;*.log)|*.nmea;*.txt;*.log|All files (*.*)|*.*';"
                  "if($f.ShowDialog($o) -eq 'OK'){$f.FileName}")
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps],
                               capture_output=True, text=True, timeout=600)
            return r.stdout.strip() or None
        for cmd in (["zenity", "--file-selection", f"--title={prompt}", f"--filename={start}/"],
                    ["kdialog", "--getopenfilename", start]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            except FileNotFoundError:
                continue
            return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise ValueErrorMsg("Couldn't show a file chooser on this computer — type or paste the file's path instead.")


def choose_folder_dialog(start: str, prompt: str = "Choose a folder") -> str | None:
    """0.86: native folder chooser via the operating system (like choose_file_dialog)."""
    system = platform.system()
    try:
        if system == "Darwin":
            script = (f'POSIX path of (choose folder with prompt "{_as_q(prompt)}" '
                      f'default location (POSIX file "{_as_q(start)}"))')
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
            return (r.stdout.strip().rstrip("/") or None) if r.returncode == 0 else None
        if system == "Windows":
            ps = ("Add-Type -AssemblyName System.Windows.Forms;" + _PS_OWNER +
                  "$f=New-Object System.Windows.Forms.FolderBrowserDialog;"
                  f"$f.Description='{_ps_q(prompt)}';"
                  f"$f.SelectedPath='{_ps_q(start)}';"
                  "if($f.ShowDialog($o) -eq 'OK'){$f.SelectedPath}")
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True, timeout=600)
            return r.stdout.strip() or None
        for cmd in (["zenity", "--file-selection", "--directory", f"--title={prompt}", f"--filename={start}/"],
                    ["kdialog", "--getexistingdirectory", start]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            except FileNotFoundError:
                continue
            return (r.stdout.strip() or None) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise ValueErrorMsg("Couldn't show a folder chooser on this computer — type or paste the folder's path instead.")


# 0.98: Windows' dialogs are given a topmost owner so they open in front of the browser window
_PS_OWNER = "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"


def choose_save_dialog(start: str, name: str, prompt: str = "Save a copy as") -> str | None:
    """0.98: the computer's own "Save as" dialog (a copy of an export, wherever you like); the path, or None."""
    system = platform.system()
    ext = Path(name).suffix.lstrip(".")
    try:
        if system == "Darwin":
            script = (f'POSIX path of (choose file name with prompt "{_as_q(prompt)}" default name "{_as_q(name)}" '
                      f'default location (POSIX file "{_as_q(start)}"))')
            r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=600)
            return r.stdout.strip() or None if r.returncode == 0 else None
        if system == "Windows":
            flt = f"{ext.upper()} file (*.{ext})|*.{ext}|All files (*.*)|*.*" if ext else "All files (*.*)|*.*"
            ps = ("Add-Type -AssemblyName System.Windows.Forms;" + _PS_OWNER +
                  "$f=New-Object System.Windows.Forms.SaveFileDialog;"
                  f"$f.Title='{_ps_q(prompt)}';"
                  f"$f.InitialDirectory='{_ps_q(start)}';"
                  f"$f.FileName='{_ps_q(name)}';"
                  f"$f.Filter='{_ps_q(flt)}';"
                  "$f.OverwritePrompt=$true;"
                  "if($f.ShowDialog($o) -eq 'OK'){$f.FileName}")
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, text=True, timeout=600)
            return r.stdout.strip() or None
        for cmd in (["zenity", "--file-selection", "--save", "--confirm-overwrite", f"--title={prompt}", f"--filename={start}/{name}"],
                    ["kdialog", "--getsavefilename", f"{start}/{name}"]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            except FileNotFoundError:
                continue
            return (r.stdout.strip() or None) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        pass
    raise ValueErrorMsg("Couldn't show a Save dialog on this computer: the browser downloads the file instead.")


def json_ok(data=None, **kw):
    out = {"ok": True}
    if data is not None:
        out.update(data)
    out.update(kw)
    return web.json_response(out, dumps=lambda o: json.dumps(o, default=str))


def json_err(msg, status=400):
    return web.json_response({"ok": False, "error": msg}, status=status)


def window_closed(e: BaseException) -> bool:
    """0.111 (code review L9): a send to a window (or viewer) that closed meanwhile: normal, not logged."""
    if isinstance(e, (ConnectionResetError, BrokenPipeError, asyncio.CancelledError)):
        return True
    if isinstance(e, (RuntimeError, ConnectionError)):
        m = str(e).lower()
        return any(w in m for w in ("closing", "closed", "transport", "websocket"))
    return False


@web.middleware
async def errors(request, handler):
    try:
        return await handler(request)
    except ValueErrorMsg as e:
        return json_err(str(e))
    except ValueError as e:
        return json_err(str(e))
    except web.HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        log.exception("request failed")
        return json_err(f"Internal error: {e}", 500)


# 0.107: the laptop's own app answers only this computer's pages. Another website open in a browser on the
# laptop can send it requests (a form or fetch with text/plain needs no permission), and a site whose name points at
# 127.0.0.1 (DNS rebinding) could read its answers. So the Host must be this computer, an Origin (when the browser
# sends one) must be this computer, and anything that changes something must carry the X-Spyhop header, which a page
# from another site can't add without asking first (and Spyhop never agrees). The phone/tablet port has its own gate.
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]", "::1"}
WRITE_HEADER = "X-Spyhop"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _host_name(host: str) -> str:
    host = (host or "").strip().lower()
    if host.startswith("["):
        return host[: host.find("]") + 1] if "]" in host else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def local_request_problem(request) -> str:
    """Why a request to the laptop's own app is refused ("" if it isn't)."""
    if _host_name(request.headers.get("Host", "")) not in LOCAL_HOSTS:
        return f"the Host {request.headers.get('Host', '')!r} isn't this computer"
    origin = request.headers.get("Origin")
    if origin is not None:
        o = origin.strip().lower()
        if not o.startswith("http://") or _host_name(o[len("http://"):].split("/", 1)[0]) not in LOCAL_HOSTS:
            return f"it came from another website ({origin})"
    if request.method not in SAFE_METHODS and request.headers.get(WRITE_HEADER) != "1":
        return f"it has no {WRITE_HEADER} header (Spyhop's own pages send it)"
    return ""


@web.middleware
async def local_only(request, handler):
    why = local_request_problem(request)
    if why:
        log.warning("refused %s %s: %s", request.method, request.path, why)
        return json_err("Refused: Spyhop's laptop window only takes requests from this computer's Spyhop pages.", 403)
    return await handler(request)


@web.middleware
async def no_cache(request, handler):
    resp = await handler(request)
    if request.path == "/" or request.path.startswith("/static/") and not request.path.startswith("/static/vendor/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp




def clean_pane_layout(v) -> dict:
    """The three panes' sizes and states (this computer only): fx (the map's share of the top), fy (the
    top's share of the height), min {map, util, data}, max (one pane filling the window, or none)."""
    v = v if isinstance(v, dict) else {}
    out = {}
    for k in ("fx", "fy"):
        try:
            out[k] = round(max(0.15, min(0.85, float(v[k]))), 4)
        except (KeyError, TypeError, ValueError):
            pass
    m = v.get("min") if isinstance(v.get("min"), dict) else {}
    out["min"] = {k: bool(m.get(k)) for k in ("map", "util", "data")}
    out["max"] = v.get("max") if v.get("max") in ("map", "util", "data") else None
    return out

def clean_column_layout(v) -> dict:
    """{tab: {order: [column keys], widths: {key: px}, hidden: [column keys], shown: [column keys]}}: only known tabs
    and columns, widths 30–800 px. hidden (0.51): columns left out of the table on this computer (still in the data);
    shown (0.97): columns the template hides to start with, shown on this computer."""
    out = {}
    for tab, lay in (v or {}).items() if isinstance(v, dict) else []:
        if tab not in schema.TABS or not isinstance(lay, dict):
            continue
        keys = {c["key"] for c in schema.TABS[tab]["columns"]}
        order = [k for k in lay.get("order") or [] if k in keys]
        widths = {}
        for k, w in (lay.get("widths") or {}).items():
            try:
                if k in keys:
                    widths[k] = max(30, min(800, int(float(w))))
            except (TypeError, ValueError):
                pass
        hidden = list(dict.fromkeys(k for k in lay.get("hidden") or [] if k in keys))
        if len(hidden) >= len([c for c in schema.TABS[tab]["columns"] if not c.get("hidden")]):
            hidden = hidden[:-1]                 # never every column
        shown = list(dict.fromkeys(k for k in lay.get("shown") or [] if k in keys and k not in hidden))
        if order or widths or hidden or shown:
            out[tab] = {"order": list(dict.fromkeys(order)), "widths": widths, **({"hidden": hidden} if hidden else {}),
                        **({"shown": shown} if shown else {})}
    return out

def plain_file(folder: Path, name: str) -> Path | None:
    """0.61: folder/name if name is just a file name (no folders, not . or .., not hidden) of a file that's there."""
    name = str(name or "")
    if folder is None or not name or name != Path(name).name or name.startswith(".") or "\\" in name or "/" in name:
        return None
    p = Path(folder) / name
    return p if p.is_file() else None


class App:
    def __init__(self, data_dir: Path, extra_sources: list[dict] | None = None):
        self.rec = Recorder(data_dir)
        self.last_reports_dir: Path | None = None      # where Run Reports last saved
        self._viewer_logs: dict[str, list[float]] = {}  # 0.106: reports from phones and tablets, a minute's worth each
        self.sources = SourceManager(self.rec.decoder)
        self.sync_ais()
        self.nav = nav_mod.Navigator(self.rec.cfg)        # 0.57: navigation to a waypoint or along a route
        self.tiles = TileService(self.rec.cfg)
        self.tiles.on_charts_changed = lambda: self._broadcast_soon({"type": "charts", "mbtiles": self.tiles.mbtiles_info()})
        self.clients: set[web.WebSocketResponse] = set()
        self._tasks: set[asyncio.Task] = set()          # background tasks, kept until done (0.61)
        self.extra_sources = extra_sources or []
        self.rec.listeners.append(self._broadcast_soon)
        self._loop_task = None
        self.perf = diag.PerfMonitor()
        self.awake = awake.KeepAwake()
        self.battery = None                     # 0.63: {percent, plugged} or None (battery.py)
        self._nmea_lines0 = 0
        self.sharing = sharing_mod.Sharing(self)       # 0.53: view-only devices on the network
        self.backups = backups_mod.Backups(self)       # 0.86: Settings → Backups
        self._made: dict[str, str] = {}                # 0.119: files made by Export Data / Save Survey Package
        self.rec.checks.extra = lambda: {"backups": self.backups.status()}
        from .voice_service import VoiceService
        self.voice = VoiceService(self)                 # 0.64: voice recording
        # 0.55: SPOT / inReach feeds, polled in the background; their devices are "other" sources
        self.trackers = trackers_mod.TrackerPoller(self._tracker_fixes, self.rec.ext_last_time,
                                                   on_devices=lambda: self._broadcast_soon({"type": "externals"}))
        self.trackers.allowed = lambda: net.allows(self.rec.cfg.settings, "trackers")      # 0.74

    # -- websocket --------------------------------------------------------------
    def _broadcast_soon(self, msg: dict):
        data = json.dumps(msg, default=str)
        viewers = self.sharing.viewers
        vdata = None
        if viewers:
            vm = sharing_mod.viewer_message(msg)
            vdata = None if vm is None else (data if vm is msg else json.dumps(vm, default=str))
        for ws in list(self.clients):
            if ws.closed:
                continue
            if ws in viewers:
                if vdata is not None:
                    self.spawn(ws.send_str(vdata))
            else:
                self.spawn(ws.send_str(data))

    def spawn(self, coro) -> asyncio.Task:
        """Run a coroutine in the background (0.61). asyncio keeps only a weak reference to a task, so one nobody
        holds can be garbage-collected before it finishes; this keeps it until it's done, and logs an error in it
        (a window that closed mid-send is normal and not logged)."""
        t = asyncio.ensure_future(coro)
        self._tasks.add(t)

        def done(t):
            self._tasks.discard(t)
            if not t.cancelled():
                e = t.exception()
                if e is not None and not window_closed(e):
                    # 0.111 (code review L9): every other failure is logged (backups, trackers, feeds…), with
                    # where it happened; before, any RuntimeError or ConnectionError was hidden
                    log.warning("background task failed: %r", e, exc_info=(type(e), e, e.__traceback__))
        t.add_done_callback(done)
        return t

    async def ws_handler(self, request):
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        viewer = bool(request.app.get(VIEWER_KEY))
        if viewer:
            self.sharing.add_viewer(ws, request)
        self.clients.add(ws)
        try:
            async for msg in ws:          # nothing a window sends is used (a viewer's messages are ignored too)
                if msg.type == WSMsgType.ERROR:
                    break
        finally:
            self.clients.discard(ws)
            if viewer:
                self.sharing.remove_viewer(ws)
        return ws

    @staticmethod
    def is_viewer(request) -> bool:
        return bool(request.app.get(VIEWER_KEY))

    async def ticker(self):
        n = 0
        while True:
            await asyncio.sleep(1)
            n += 1
            try:
                self.rec.tick_tracker()
                self.rec.tick_externals(self.rec.decoder, getattr(self, "running_inputs", []))
                self.rec.clock.feed(self.rec.decoder.state)
                vessel = self.rec.vessel()
                before = self.nav.target
                msg = {"type": "vessel", "vessel": vessel, "t": time.time(), "clock": self.rec.clock.status(),
                       "inst": self.rec.decoder.instruments(),
                       "others": self.others_on_map(),
                       "failover": self.rec.decoder.failover_state(),
                       "nav": self.nav.tick(vessel)}
                ev = self.nav.take_events()
                if ev:
                    msg["nav_events"] = ev
                if self.nav.target != before:          # arrived: the next waypoint, or the end
                    self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
                if n % 3 == 0:
                    msg["nmea"] = self.nmea_status(raw=False)
                    if self.tiles.prefetch_state["running"] or self.tiles.prefetch_state["total"]:
                        msg["prefetch"] = self.tiles.prefetch_state
                self._broadcast_soon(msg)
                if n % self.rec.INST_SAMPLE_S == 0:
                    self.rec.sample_instruments()
                if n % 2 == 0:
                    self.sync_awake()
                if n % diag.PerfMonitor.PERIOD_S == 0:
                    self.log_perf()
            except Exception:  # noqa: BLE001
                log.exception("ticker")

    def log_perf(self):
        total = sum(self.rec.decoder.counts.values())
        self.perf.lines, self._nmea_lines0 = total - self._nmea_lines0, total
        sv = self.rec.survey
        extra = {"windows": len(self.clients) - len(self.sharing.viewers), "viewers": len(self.sharing.viewers), "survey": sv["prefix"] if sv else "none",
                 "rows": "/".join(str(len(self.rec.tables[t].rows)) for t in ("sightings", "effort", "events", "marks")),
                 "track points": len(self.rec.track.points) if self.rec.track else 0,
                 "tracking": "on" if self.rec.tracking_on() else "off"}
        logging.getLogger("spyhop.perf").info(self.perf.snapshot(extra))

    def wanted_awake(self) -> str | None:
        s = self.rec.cfg.settings
        when = s.get("keep_awake", "survey")
        if when == "always" or (when == "survey" and self.rec.survey_active()):
            return "display" if s.get("keep_screen_on") else "system"
        return None

    def sync_awake(self):
        """Hold or release the keep-awake request to match the setting and the survey."""
        before = self.awake.status()
        self.awake.set(self.wanted_awake())
        now = self.awake.status()
        if now != before:
            self._broadcast_soon({"type": "awake", "awake": now})

    def sync_ais(self):
        """0.56: decode AIS from the NMEA inputs while settings ais_nmea is on (this computer's choice)."""
        d = self.rec.decoder
        on = bool(self.rec.cfg.settings.get("ais_nmea", True))
        if on and d.ais is None:
            d.ais = ais_mod.AisTargets()
        elif not on:
            d.ais = None

    async def ais_local(self, request):
        """AIS targets heard on the NMEA inputs, shaped like /api/ais (no internet involved)."""
        a = self.rec.decoder.ais
        if a is None:
            return json_ok(on=False, features=[], status=None)
        return json_ok(on=True, features=a.features(), status=a.status())

    # -- navigation (0.57) ------------------------------------------------------------
    def _nav_reply(self):
        self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
        return json_ok(nav=self.nav.tick(self.rec.vessel(), record=False), target=self.nav.target)

    # -- 0.64: voice recording (voice_service.py) -----------------------------------------------
    async def voice_status(self, request):
        return json_ok(voice=self.voice.status())

    async def voice_level(self, request):
        return json_ok(level=self.voice.level(), current=self.voice.status()["current"])

    async def voice_devices(self, request):
        from . import voice as _voice
        if not self.voice.engine.running:
            await asyncio.get_running_loop().run_in_executor(None, _voice.refresh_devices)
        return json_ok(devices=_voice.list_devices(), voice=self.voice.status())

    async def voice_start(self, request):
        b = await request.json()
        return json_ok(voice=self.voice.start(str(b.get("table") or ""), str(b.get("observer") or "")))

    async def voice_stop(self, request):
        b = await request.json() if request.can_read_body else {}
        return json_ok(voice=self.voice.stop(discard=bool(b.get("discard")), delete_row=b.get("delete_row", True) is not False,
                                             why=str(b.get("why") or "press")))

    async def voice_restart(self, request):          # 0.70.2: start over (a slip)
        return json_ok(voice=self.voice.restart())

    async def voice_again(self, request):            # 0.70.2: delete a recording and record its row again
        b = await request.json()
        return json_ok(voice=self.voice.record_again(str(b.get("id") or "")))

    async def voice_switch(self, request):
        b = await request.json()
        return json_ok(voice=self.voice.switch(str(b.get("table") or "")))

    async def voice_observer(self, request):
        b = await request.json()
        return json_ok(voice=self.voice.set_observer(str(b.get("observer") or "")))

    async def voice_make_row(self, request):
        b = await request.json()
        return json_ok(self.voice.make_row(str(b.get("id") or ""), str(b.get("table") or "")))

    async def voice_delete(self, request):
        b = await request.json()
        self.voice.delete_recording(str(b.get("id") or ""))
        return json_ok()

    async def voice_test(self, request):
        return json_ok(test=await self.voice.test())

    async def voice_test_audio(self, request):
        p = self.voice.test_path
        if not p.exists():
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Cache-Control": "no-store"})

    async def voice_audio(self, request):
        p = self.voice.audio_path(request.match_info["name"], continuous=request.match_info.get("kind") == "continuous")
        if p is None:
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Cache-Control": "no-store"})

    # 0.74: Internet use (net.py): refuse a request this computer's setting doesn't allow
    def net_check(self, kind: str):
        if not net.allows(self.rec.cfg.settings, kind):
            raise ValueErrorMsg(net.message(self.rec.cfg.settings, kind))

    # 0.66: speech to text
    async def stt_install(self, request):
        self.net_check("install")
        try:
            res = await self.voice.stt.install()
        except RuntimeError as e:
            raise ValueErrorMsg(str(e)) from None
        self.voice.kick()
        self.voice.broadcast()
        return json_ok(**res)

    async def stt_uninstall(self, request):
        try:
            res = await self.voice.stt.uninstall()
        except RuntimeError as e:
            raise ValueErrorMsg(str(e)) from None
        self.voice.broadcast()
        return json_ok(**res)

    async def stt_model(self, request):
        b = await request.json()
        key, what = str(b.get("model") or ""), request.match_info["what"]
        try:
            if what == "download":
                self.net_check("install")
                self.voice.stt.download(key)
            elif what == "cancel":
                self.voice.stt.cancel(key)
            elif what == "delete":
                self.voice.stt.delete_model(key)
            elif what == "speed":
                return json_ok(speed=await self.voice.speed_test(key))
            else:
                raise web.HTTPNotFound()
        except RuntimeError as e:
            raise ValueErrorMsg(str(e)) from None
        self.voice.broadcast()
        return json_ok(voice=self.voice.status())

    async def voice_transcribe(self, request):
        b = await request.json()
        n = self.voice.transcribe_again(str(b.get("id") or "") or None, everything=bool(b.get("all")))
        self.voice.broadcast()
        return json_ok(queued=n)

    async def voice_details(self, request):
        return json_ok(details=self.voice.details(request.query.get("id", "")))

    async def voice_leftover(self, request):
        b = await request.json()
        return json_ok(self.voice.leftover_to_notes(str(b.get("id") or "")))

    async def voice_around(self, request):
        return json_ok(around=self.voice.around(request.query.get("time", "")))

    async def nav_start(self, request):
        """{kind: waypoint|route, name, points: [{name, lat, lon}], index (a number, or "ahead": the waypoint ahead)}"""
        b = await request.json()
        v = self.rec.vessel()
        try:
            self.nav.start(b, v.get("lat"), v.get("lon"))
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        return self._nav_reply()

    async def nav_stop(self, request):
        self.nav.stop()
        return self._nav_reply()

    async def nav_step(self, request):
        b = await request.json() if request.can_read_body else {}
        if not self.nav.target:
            raise ValueErrorMsg("Spyhop isn't navigating.")
        self.nav.step(-1 if int(b.get("by", 1)) < 0 else 1)
        return self._nav_reply()

    def nmea_status(self, raw=True) -> dict:
        d = self.rec.decoder
        out = {"ais": d.ais.status() if d.ais is not None else None, "sources": list(self.sources.status.values()) + list(self.trackers.status.values()), "counts": d.counts,
               "errors": d.errors, "log": self.rec.raw_log_status(),
               "position_source": d.state.source if d.state.updated and time.time() - d.state.updated < 10 else ""}
        if raw:
            out["raw"] = list(d.raw)[-60:]
        return out

    # -- lifecycle ------------------------------------------------------------------
    async def on_startup(self, app):
        n = self.rec.cfg.clear_export_staging()           # 0.117: exports never saved or downloaded
        if n:
            log.info("removed %d unsaved export file(s)", n)
        await self.start_inputs()
        self._loop_task = asyncio.create_task(self.ticker())
        self._watch_task = asyncio.create_task(self.stall_watch())
        app[PERF_KEY] = self.perf
        loop = asyncio.get_running_loop()

        def on_loop_error(loop, ctx):
            exc = ctx.get("exception")
            logging.getLogger("spyhop.crash").error("unhandled error in the server: %s", ctx.get("message"),
                                                    exc_info=(type(exc), exc, exc.__traceback__) if exc else None)
        loop.set_exception_handler(on_loop_error)
        self.sync_awake()
        self.spawn(self.sharing.sync())        # 0.53: the viewer port, when sharing is on
        self.spawn(self.battery_watch())       # 0.63: the low-battery warning
        self.voice.attach(loop)                 # 0.64: the microphone (when on) and the whole-survey backup
        self.spawn(self.voice.watch())
        self.spawn(self.backups.watch())        # 0.86: backups to a drive, and pulled from another Spyhop

    async def battery_watch(self):
        """0.63: read this computer's battery every 30 s; the windows warn (Tools → Reminders → Battery)."""
        loop = asyncio.get_running_loop()
        while True:
            try:
                b = await loop.run_in_executor(None, battery.read)
            except Exception:
                b = None
            if b != self.battery:
                self.battery = b
                self.voice.kick()               # 0.66: speech to text may wait for the charger
                self._broadcast_soon({"type": "battery", "battery": b})
            await asyncio.sleep(30 if not os.environ.get("SPYHOP_FAKE_BATTERY") else 2)

    # -- slowness diagnostics: only prints when something is slow ----------------
    STALL_MS = 250       # the server was busy and couldn't answer anything for this long
    SLOW_REQ_MS = 1500   # one request took this long

    async def stall_watch(self):
        """Log when the event loop is blocked (everything waits while it is)."""
        while True:
            t = time.perf_counter()
            await asyncio.sleep(0.1)
            late = (time.perf_counter() - t - 0.1) * 1000
            self.perf.loop_lag(max(late, 0))
            if late > self.STALL_MS:
                perf_log.warning("server busy for %.0f ms (nothing could be answered meanwhile)", late)

    async def client_log(self, request):
        """Slow moments, errors and performance snapshots reported by the Spyhop window. 0.106: a phone's or tablet's
        errors and blocked changes too (named by its device or address; at most 20 reports a minute each)."""
        b = await request.json()
        if self.is_viewer(request):
            who = request.remote or "?"
            now = time.monotonic()
            seen = [t for t in self._viewer_logs.get(who, []) if now - t < 60]
            if len(seen) >= 20:
                return json_ok()
            self._viewer_logs[who] = seen + [now]
            dev = self.sharing.device_of(request) or {}
            name = f"{dev.get('name') or 'viewer'} ({sharing_mod.browser_name(request.headers.get('User-Agent', ''))}, {who})"
            win = logging.getLogger("spyhop.viewer")
            for e in (b.get("errors") or [])[:20]:
                win.warning("%s: %s%s", name, str(e.get("message", ""))[:500], ("\n" + str(e["stack"])[:2000]) if e.get("stack") else "")
            return json_ok()
        for e in (b.get("events") or [])[:50]:
            perf_log.warning("window busy for %s ms%s", e.get("ms"), f" ({e['what']})" if e.get("what") else "")
        win = logging.getLogger("spyhop.window")
        for e in (b.get("errors") or [])[:20]:
            win.error("window error: %s%s", str(e.get("message", ""))[:500],
                      ("\n" + str(e["stack"])[:3000]) if e.get("stack") else "")
        if b.get("perf"):
            win.info("window perf: %s", str(b["perf"])[:500])
        if b.get("summary"):
            perf_log.warning("window: %s", b["summary"])
        return json_ok()

    async def diagnostics(self, request):
        cfg = self.rec.cfg
        extra = {"survey": self.rec.survey["prefix"] if self.rec.survey else "none",
                 "windows": len(self.clients),
                 "nmea_inputs": ", ".join(f"{s.get('name')}: {s.get('state')}" for s in self.sources.status.values()) or "none"}
        self.log_perf()
        z = await asyncio.get_running_loop().run_in_executor(
            None, diag.make_bundle, cfg, extra, diag.log_dir(cfg.root))
        log.info("diagnostics bundle saved: %s", z)
        return json_ok(name=z.name, path=str(z), url=f"/api/diagnostics/{quote(z.name)}")

    async def diagnostics_file(self, request):
        name = request.match_info["name"]
        p = plain_file(diag.log_dir(self.rec.cfg.root), name)
        if p is None:
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})

    async def inst_history(self, request):
        return json_ok(self.rec.instrument_history(request.query.get("key", "")))

    async def changelog(self, request):
        return self._markdown(Path(__file__).parent.parent / "CHANGELOG.md", "the changelog")

    async def guide(self, request):
        # 0.49: the tutorial and the user guide are one document; its Quick start is the old tutorial
        return self._markdown(Path(__file__).parent.parent / "docs" / "USER_GUIDE.md", "the user guide")

    @staticmethod
    def _markdown(p: Path, what: str):
        """A document kept beside the spyhop folder (Spyhop runs from its own folder, never installed with pip).
        0.109: if it can't be read, the page says so (it was blank)."""
        try:
            return web.Response(text=p.read_text(encoding="utf-8"), content_type="text/markdown")
        except OSError as e:
            log.warning("can't read %s: %s", p, e)
            return web.Response(text=f"This copy of Spyhop is missing {what} (`{p}`). "
                                     "Reinstall Spyhop (Settings → About) to get it back.", content_type="text/markdown")

    async def on_shutdown(self, app):
        """0.53: close the windows' websockets first, so quitting doesn't wait for them (it took up to 30 s)."""
        try:
            self.voice.shutdown()               # 0.64: finish the recording and the backup file
        except Exception:  # noqa: BLE001
            log.exception("stopping the voice recorder")
        await self.sharing.stop()
        for ws in list(self.clients):
            try:
                await ws.close(code=1001, message=b"Spyhop is stopping")
            except Exception:  # noqa: BLE001
                pass

    def _tracker_fixes(self, src: dict, name: str, fixes: list[dict]):
        src = next((x for x in getattr(self, "running_inputs", []) if x.get("name") == src.get("name")), src)   # its Record track now
        self.rec.add_external_fixes(name, src, fixes)
        log.info("tracker %s: %d new fix%s for %s", src.get("name"), len(fixes), "" if len(fixes) == 1 else "es", name)
        self._broadcast_soon({"type": "externals", "names": [name]})

    MAP_KEYS = ("name", "type", "role", "enabled", "show_on_map", "color", "line", "width", "trail", "label", "record", "icon")

    def map_inputs(self) -> list[dict]:
        """The "other" sources as the map draws them (0.55): each tracker feed stands for its devices, which
        take its style; connection details and passwords left out."""
        out = []
        for x in getattr(self, "running_inputs", []):
            base = {k: x[k] for k in self.MAP_KEYS if k in x}
            if trackers_mod.is_tracker(x):
                for dev, info in sorted(self.trackers.devices.items()):
                    if info["feed"] == x.get("name"):
                        out.append({**base, "name": dev, "feed": x["name"], "tracker": x["type"]})
            else:
                out.append(base)
        return out

    async def on_cleanup(self, app):
        await self.trackers.close()
        await self.sharing.stop()
        if self._loop_task:
            self._loop_task.cancel()
        if getattr(self, "_watch_task", None):
            self._watch_task.cancel()
        self.awake.release()
        await self.sources.stop()
        await self.tiles.close()
        if self.rec.rawlog:
            self.rec.rawlog.close()

    # -- handlers ---------------------------------------------------------------------
    async def index(self, request):
        return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})

    async def bootstrap(self, request):
        data = self.rec.bootstrap()
        data["mbtiles"] = self.tiles.mbtiles_info()
        data["nmea"] = self.nmea_status()
        data["awake"] = self.awake.status()
        data["battery"] = self.battery
        data["net"] = net.policy_public()                # 0.74: Internet use (what each mode allows)
        cfg = self.rec.cfg
        data["about"] = diag.system_info(cfg.root, cfg.data_dir) | {"log_folder": str(diag.log_dir(cfg.root))}
        last = cfg.settings.get("last_version")
        data["about"]["updated_from"] = last if last and last != __version__ else ""
        if self.is_viewer(request):
            dev = self.sharing.device_of(request)
            return json_ok(sharing_mod.viewer_bootstrap(data, self.sharing.access_of(request), dev))
        data["sharing"] = self.sharing.status()
        data["voice"] = self.voice.status()             # 0.64 (not for viewers)
        if last != __version__:
            cfg.save_settings({"last_version": __version__})
        return json_ok(data)

    # -- sharing (0.53): Settings → Sharing on the laptop
    async def sharing_status(self, request):
        return json_ok(sharing=self.sharing.status())

    async def sharing_disconnect(self, request):
        await self.sharing.disconnect_all()
        return json_ok(sharing=self.sharing.status())

    async def sharing_device(self, request):
        """0.70: approve or deny a device's request; change a trusted device's access or name; remove it."""
        b = await request.json()
        try:
            st = await self.sharing.device_action(str(b.get("action") or ""), str(b.get("id") or ""),
                                                  str(b.get("access") or ""), str(b.get("name") or ""),
                                                  None if b.get("backup") is None else bool(b.get("backup")))
        except ValueError as e:
            raise ValueErrorMsg(str(e)) from None
        return json_ok(sharing=st)

    async def tab_add(self, request):
        tab = request.match_info["tab"]
        if tab == "recordings":
            raise ValueErrorMsg("Audio rows are made with the record keys or Entry → Audio.")
        if tab == "images":
            raise ValueErrorMsg("Images rows are made by taking a photo (📷) or adding image files.")
        body = await request.json() if request.can_read_body else {}
        return json_ok(self.rec.new_row(tab, body.get("prefill"), body.get("lat"), body.get("lon")))

    async def tab_insert(self, request):
        tab = request.match_info["tab"]
        if tab not in schema.TABS or tab in ("recordings", "images"):
            raise ValueErrorMsg("Unknown table.")
        if schema.TABS[tab].get("derived"):
            raise ValueErrorMsg("Events are made from the event tables: insert the row in its own table.")
        body = await request.json()
        return json_ok(self.rec.insert_row(tab, str(body.get("id") or ""), str(body.get("method") or ""),
                                           "before" if body.get("where") == "before" else "after",
                                           str(body.get("time") or "")))

    async def add_resight(self, request):
        body = await request.json()
        return json_ok(self.rec.add_resight(str(body.get("id") or "")))

    async def tab_edit(self, request):
        tab = request.match_info["tab"]
        body = await request.json()
        ups = body.get("updates") or {}
        if tab in ("recordings", "images") and "Row" in ups:          # 0.122: a device links only to rows it may edit
            _, tabs = self._image_device(request)
            link = self.rec.resolve_link(ups["Row"])
            if link and tabs is not None and link[0] not in tabs:
                title = schema.TABS.get(link[0], {}).get("title", link[0])
                raise ValueErrorMsg(f"This device can't link to {title} rows (its access is set in Settings → Sharing on the laptop).")
        return json_ok(self.rec.edit(tab, body["id"], body.get("updates", {}), relink=bool(body.get("relink"))))

    async def tab_delete(self, request):
        body = await request.json()
        if request.match_info["tab"] == "recordings":
            raise ValueErrorMsg("Delete a recording from its panel (Delete recording), which removes its audio too.")
        self.rec.delete(request.match_info["tab"], body["id"])
        return json_ok()

    async def tab_validate(self, request):
        """0.66: a row's voice values (or some columns') are checked: their flags are cleared."""
        body = await request.json()
        cols = body.get("columns")
        return json_ok(self.rec.validate(request.match_info["tab"], str(body.get("id") or ""),
                                         [str(c) for c in cols] if isinstance(cols, list) else None))

    async def tab_partner(self, request):
        """0.65: an owned event's row or an owning row's event, and the cells linking to a row (for the questions
        before deleting or renumbering it)."""
        tab = request.match_info["tab"]
        if tab not in self.rec.tables:
            raise web.HTTPNotFound()
        rid = request.query.get("id", "")
        refs = []
        seq = schema.TABS[tab].get("seq")
        if (tab == "sightings" or schema.is_custom(tab)) and seq:        # 0.68: any table can be linked to
            try:
                n = request.query.get("no") or self.rec.table(tab).get(rid).get(seq, "")
                refs = self.rec.link_refs(tab, n) if n else []
            except KeyError:
                refs = []
        return json_ok(partner=None, refs=refs)            # 0.68: nothing is paired any more

    async def tab_undo(self, request):
        return self._undo_reply(request, "undo")

    async def tab_redo(self, request):
        return self._undo_reply(request, "redo")

    def _undo_reply(self, request, fn: str):
        """0.110: undo/redo reach only the caller's own changes; when there are only other people's, say so."""
        tab = request.match_info["tab"]
        done = getattr(self.rec, fn)(tab)
        if done:
            return json_ok(done=True)
        t = self.rec.tables.get(tab)
        others = bool(t is not None and (t.undo_stack if fn == "undo" else t.redo_stack))
        return json_ok(done=False, message=f"Nothing of yours to {fn} in this table: its latest changes were made "
                                           "by someone else." if others else "")

    async def qc(self, request):
        from .qc import run_qc, snapshot
        loop = asyncio.get_running_loop()
        if self.rec.survey is None:
            raise ValueErrorMsg("Open a survey to check it.")
        data = snapshot(self.rec)              # 0.61: copies, so edits during the check can't disturb it
        return json_ok(report=await loop.run_in_executor(None, run_qc, self.rec, data))

    async def toggle_effort(self, request):
        return json_ok(self.rec.toggle_effort())

    async def survey_start(self, request):
        body = await request.json()
        self.rec.start_survey(body.get("name", ""), meta=body.get("meta"))
        return json_ok(survey=self.rec.survey_info())

    async def clock_status(self, request):
        """0.48: the computer's clock against the primary GPS ({known, offset_s, ok, limit_s, source}),
        and whether it may be synced now (only with no active survey)."""
        return json_ok(clock=self.rec.clock.status(), can_sync=not self.rec.survey_active(), platform=sys.platform)

    async def clock_sync(self, request):
        """0.48: set the computer's clock to the GPS (the operating system asks for administrator rights)."""
        from . import clock as _clock
        if self.rec.survey_active():
            raise ValueErrorMsg("A survey is under way: the clock can only be synced between surveys (so its records never jump in time).")
        st = self.rec.clock.status()
        if not st["known"]:
            raise ValueErrorMsg("There's no GPS time to sync to (the primary GPS input needs a fix and RMC sentences).")
        ok, msg = await asyncio.get_running_loop().run_in_executor(None, _clock.sync, st["offset_s"])
        after = None
        if ok:
            self.rec.clock.reset()
            for _ in range(16):                       # fresh comparisons with the new time (about 4 s)
                await asyncio.sleep(0.5)
                after = self.rec.clock.status()
                if after["known"]:
                    break
            if after and after["known"]:
                msg += f" It's now within {abs(after['offset_s']):.1f} s of the GPS." if after["ok"] else f" It's still {after['offset_s']:+.1f} s from the GPS."
        logging.getLogger("spyhop.clock").info("sync %s: %s", "ok" if ok else "failed", msg)
        return json_ok(synced=ok, message=msg, before=st, after=after)

    async def save_summary(self, request):
        """Store a summary HTML page (built in the browser) in the survey's exports folder."""
        body = await request.json()
        html = body.get("html") or ""
        if not self.rec.survey or not html.startswith("<!DOCTYPE html>"):
            raise ValueErrorMsg("Nothing to save.")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"{self.rec.survey['prefix']}_summary_{stamp}.html"
        p = self.rec.cfg.export_dir / name
        p.write_text(html, encoding="utf-8")
        return json_ok(name=name, path=str(p), url=f"/api/download/{quote(name)}")

    async def survey_meta(self, request):
        body = await request.json()
        return json_ok(meta=self.rec.set_meta(body.get("updates", {})))

    async def survey_end(self, request):
        self.rec.end_survey()
        return json_ok(survey=self.rec.survey_info())

    async def survey_close(self, request):
        self.rec.close_survey()
        return json_ok()

    async def survey_open(self, request):
        body = await request.json()
        self.rec.open_survey(body.get("prefix", ""))
        return json_ok(survey=self.rec.survey_info())

    async def survey_resume(self, request):
        body = await request.json()
        self.rec.answer_resume(body.get("action", "later"))
        return json_ok(survey=self.rec.survey_info())

    async def survey_clear(self, request):
        body = await request.json()
        if not self.rec.survey or body.get("confirm") != self.rec.survey["prefix"]:
            raise ValueErrorMsg("Confirmation didn't match the survey name; nothing was deleted.")
        self.rec.clear_survey()
        return json_ok()

    # ---- survey packages (0.36): <survey>.spyhop-survey.zip
    async def survey_package_save(self, request):
        body = await request.json() if request.can_read_body else {}
        snap = self.rec.package_snapshot(bool(body.get("logs")), images=body.get("images") is not False)   # 0.108: taken here
        dest = await asyncio.get_running_loop().run_in_executor(None, self.rec.write_package, snap)
        self._made[dest.name] = "package"                            # 0.119: for the checklists, once it's saved
        return json_ok(name=dest.name, path=str(dest), size=dest.stat().st_size, url=f"/api/download/{quote(dest.name)}")

    async def survey_package_open(self, request):
        """Open a survey package sent as a file upload (multipart: file, and name for a new name)."""
        reader = await request.multipart()
        data, name = None, ""
        async for part in reader:
            if part.name == "name":
                name = (await part.text()).strip()
            elif part.filename:
                data = await part.read(decode=False)
        if not data:
            raise ValueErrorMsg("Choose a survey package (.spyhop-survey.zip) to open.")
        res = await asyncio.get_running_loop().run_in_executor(None, self.rec.open_package, data, name)
        if res.get("opened"):
            self._broadcast_soon({"type": "reload"})
        return json_ok(**res)

    # ---------------------------------------------------------------- 0.86: Settings → Backups (spyhop/backups.py)
    async def backups_status(self, request):
        return json_ok(backups=self.backups.status())

    async def backups_settings(self, request):
        b = await request.json()
        up = {}
        if isinstance(b.get("drive"), dict):
            up["backup_drive"] = backups_mod.clean_drive({**self.backups.drive(), **b["drive"]})
        if isinstance(b.get("pull"), dict):
            keep = {k: v for k, v in b["pull"].items() if k != "token"}           # the token only comes from connecting
            up["backup_pull"] = backups_mod.clean_pull({**self.backups.pull(), **keep})
        if up:
            self.rec.cfg.save_settings(up)
            self.backups._drive_due = 0 if "backup_drive" in up else self.backups._drive_due
        self.backups.emit()
        return json_ok(backups=self.backups.status())

    async def backups_drive_now(self, request):
        try:
            r = await self.backups.backup_to_drive("asked for")
        except ValueError as e:
            raise ValueErrorMsg(str(e)) from None
        return json_ok(**r, backups=self.backups.status())

    async def backups_pull_action(self, request):
        b = await request.json() if request.can_read_body else {}
        what = request.match_info["what"]
        try:
            if what == "connect":
                st = await self.backups.connect(str(b.get("address") or ""), str(b.get("name") or ""), str(b.get("pin") or "").strip())
                return json_ok(backups=st)
            if what == "check":
                return json_ok(backups=await self.backups.check_access())
            if what == "now":
                r = await self.backups.pull_now(force=bool(b.get("force", True)))
                return json_ok(**r, backups=self.backups.status())
            if what == "disconnect":
                self.backups.disconnect()
                return json_ok(backups=self.backups.status())
        except ValueError as e:
            raise ValueErrorMsg(str(e)) from None
        raise ValueErrorMsg("Unknown action.")

    async def backup_info(self, request):
        """What a backup would hold now (the laptop's side; a device allowed to pull backups, or this computer)."""
        return json_ok(**self.backups.info())

    async def backup_pull(self, request):
        """The open survey as a survey package, for a device allowed to pull backups (or this computer's browser)."""
        if self.rec.survey is None:
            raise ValueErrorMsg("No survey is open: there's nothing to back up.")
        audio = request.query.get("audio", "1") != "0"
        imgs = request.query.get("images", "1") != "0"               # 0.101
        snap = self.backups.snapshot(audio, imgs)                    # 0.108: taken here, written in a worker
        try:
            p = await asyncio.get_running_loop().run_in_executor(None, self.backups.package, snap)
        except ValueError as e:
            self._broadcast_soon({"type": "notice", "level": "warn", "text": f"Backup: {e}"})
            raise
        data = p.read_bytes()
        p.unlink(missing_ok=True)
        if self.is_viewer(request):
            self.backups.pulled(self.sharing.device_of(request))
        return web.Response(body=data, content_type="application/zip",
                            headers={"Content-Disposition": f'attachment; filename="{p.name}"', "X-Spyhop-Backup": p.name})

    async def pick_folder(self, request):
        """0.86: the computer's own folder chooser (Settings → Backups) — returns the path, or null."""
        b = await request.json() if request.can_read_body else {}
        cur = clean_path(str(b.get("current") or ""))
        start = cur if cur and Path(cur).is_dir() else str(Path.home())
        path = await asyncio.get_running_loop().run_in_executor(None, choose_folder_dialog, start, str(b.get("prompt") or "Choose a folder"))
        return json_ok(path=path)

    async def save_as(self, request):
        """0.98: a copy of a file just made in the open survey's exports folder (Export Data, a survey package, the
        Summary, a report), wherever the user chooses with the computer's own Save dialog. The browser's download put
        it in Downloads without asking."""
        b = await request.json() if request.can_read_body else {}
        src = plain_file(self.rec.cfg.export_dir, str(b.get("name") or ""))
        if src is None:
            raise ValueErrorMsg("That file isn't in the open survey's exports folder.")
        last = clean_path(str(self.rec.cfg.settings.get("last_save_folder") or ""))
        start = last if last and Path(last).is_dir() else str(Path.home())
        path = await asyncio.get_running_loop().run_in_executor(
            None, choose_save_dialog, start, src.name, str(b.get("prompt") or "Save as"))
        if not path:
            src.unlink(missing_ok=True)                  # 0.117: cancelled: nothing is kept
            return json_ok(path=None)
        dest = Path(clean_path(path))
        try:
            if dest.resolve() != src.resolve():
                await asyncio.get_running_loop().run_in_executor(None, shutil.copy2, src, dest)
        except OSError as e:
            raise ValueErrorMsg(f"Couldn't save it there ({e.strerror or e}). Choose another place.") from None
        src.unlink(missing_ok=True)                      # 0.117: saved where the user chose; no copy kept
        self._saved_made(src.name)
        self.rec.cfg.save_settings({"last_save_folder": str(dest.parent)})
        return json_ok(path=str(dest))

    async def pick_file(self, request):
        """Show the computer's own file chooser (for a FILE input's NMEA log) and return the path (or null)."""
        b = await request.json() if request.can_read_body else {}
        cur = clean_path(str(b.get("current") or ""))
        start = str(Path(cur).parent) if cur and Path(cur).parent.is_dir() else str(self.rec.cfg.nmea_log_dir or "")
        if not start or not Path(start).is_dir():
            start = str(self.rec.cfg.root)
        path = await asyncio.get_running_loop().run_in_executor(
            None, choose_file_dialog, start, str(b.get("prompt") or "Choose an NMEA log to replay"))
        return json_ok(path=path)

    async def export(self, request):
        body = await request.json() if request.can_read_body else {}
        frozen = self.rec.frozen()          # 0.108: the rows as they are now; the worker writes from these
        f = await asyncio.get_running_loop().run_in_executor(
            None, lambda: frozen.export(body.get("formats"), body.get("html"), body.get("report_as"), body.get("html_pdf")))
        self._made[f.name] = "exported"                              # 0.119: for the checklists, once it's saved
        return json_ok(name=f.name, path=str(f), folder=str(f.parent), zip=f.suffix == ".zip",
                       url=f"/api/download/{quote(f.name)}")

    # ---------------------------------------------------------------- Template → NARWC (spyhop/narwc; 0.96: the file comes from Export Data)
    async def narwc_info(self, request):
        from .narwc import fields
        fm = {f: {"table": t, "default": k, "label": lab, "kind": kind} for f, (t, k, lab, kind) in fields.MAPPABLE.items()}
        return json_ok(formats=fields.FORMATS, columns=fields.COLUMNS, required={k: sorted(v) for k, v in fields.REQUIRED.items()},
                       mappable=fm, mappable_for=fields.MAPPABLE_FOR, derived=fields.DERIVED, constant=fields.CONSTANT,
                       blank=fields.BLANK, defaults=fields.DEFAULTS, guide=fields.GUIDE, suggested=self._narwc_suggest(),
                       settings=fields.clean_settings(self.rec.cfg.settings.get("narwc_export") or {}))

    def _narwc_suggest(self):
        """0.88: the format the open survey's data suggest, and why (None without a survey)."""
        from .narwc import convert, source
        if self.rec.survey is None:
            return None
        pre = self.rec.survey["prefix"]
        try:
            fmt, why = convert.suggest_format(source.load(self.rec.cfg.survey_dir(pre), pre))
        except Exception:  # noqa: BLE001 — shown as no suggestion
            return None
        return {"format": fmt, "why": why}

    async def resights_combined(self, request):
        """0.89: Template → Resights → Combining resights: each sighting with resights, combined by the template's rules."""
        if self.rec.survey is None:
            return json_ok(groups=[])
        out = []
        for row, grp, how in self.rec.combined_sightings():
            if len(grp) > 1:
                out.append({"sightno": row.get("SightNo", ""), "rows": [g.get("SightNo", "") for g in grp],
                            "how": [{"what": k, "value": v, "from": f, "why": w} for k, (v, f, w) in how.items()]})
        return json_ok(groups=out)

    # ---------------------------------------------------------------- 0.101: images (spyhop/images.py)
    def _image_device(self, request) -> tuple[str, list[str] | None]:
        """Who sends an image: ("laptop", None), or a shared device's name and the tables it may edit."""
        if not self.is_viewer(request):
            return "laptop", None
        dev = self.sharing.device_of(request) or {}
        return (dev.get("name") or "a device"), sharing_mod.tabs_for(self.sharing.access_of(request))

    def _image_link_allowed(self, tabs: list[str] | None, tab: str, row: str):
        if tabs is None or not tab:
            return
        link = images.link_target(self.rec, tab, row)
        if link and link[0] not in tabs:
            title = schema.TABS.get(link[0], {}).get("title", link[0])
            raise ValueErrorMsg(f"This device can't add images to {title} rows (its access is set in Settings → Sharing on the laptop).")

    async def images_add(self, request):
        """Multipart: image (JPEG), thumb (JPEG), meta (JSON). Read as a stream, at most images.MAX_BYTES."""
        if not self.rec.cfg.settings.get("images"):
            raise ValueErrorMsg(images.OFF_MSG)
        parts: dict[str, bytes] = {}
        reader = await request.multipart()
        limit = {"image": images.MAX_BYTES, "thumb": images.MAX_THUMB, "meta": 256 * 1024}
        while True:
            part = await reader.next()
            if part is None:
                break
            name = part.name or ""
            if name not in limit:
                await part.release()
                continue
            buf = bytearray()
            while True:
                chunk = await part.read_chunk(256 * 1024)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > limit[name]:
                    raise ValueErrorMsg(f"That image is larger than {images.MAX_BYTES // 1024 ** 2} MB." if name == "image" else "Too large.")
            parts[name] = bytes(buf)
        if "image" not in parts or "thumb" not in parts:
            raise ValueErrorMsg("The image or its thumbnail is missing.")
        try:
            meta = json.loads((parts.get("meta") or b"{}").decode("utf-8"))
        except ValueError:
            raise ValueErrorMsg("The image's details can't be read.") from None
        if not isinstance(meta, dict):
            meta = {}
        device, tabs = self._image_device(request)
        if tabs is not None and "images" not in tabs:
            raise ValueErrorMsg("This device can't add images (its access is set in Settings → Sharing on the laptop).")
        self._image_link_allowed(tabs, str(meta.get("link_tab") or ""), str(meta.get("link_row") or ""))
        return json_ok(images.add(self.rec, meta, parts["image"], parts["thumb"], device))

    async def images_link(self, request):
        b = await request.json()
        _, tabs = self._image_device(request)
        self._image_link_allowed(tabs, str(b.get("tab") or ""), str(b.get("row") or ""))
        return json_ok(row=images.relink(self.rec, str(b.get("id") or ""), str(b.get("tab") or ""), str(b.get("row") or "")))

    async def images_file(self, request):
        p = images.file_path(self.rec, request.match_info["name"], thumb=request.match_info.get("kind") == "thumb")
        if p is None:
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Cache-Control": "private, max-age=86400"})

    async def images_status(self, request):
        return json_ok(images.status(self.rec))

    async def download(self, request):
        name = request.match_info["name"]
        p = plain_file(self.rec.cfg.export_dir, name)
        if p is None:
            raise web.HTTPNotFound()
        ascii_name = name.encode("ascii", "replace").decode().replace("?", "_").replace('"', "_")
        # 0.117: sent, then removed (no copy is kept); a download cut off midway is made again by exporting again
        import mimetypes
        resp = web.StreamResponse(headers={
            "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}",
            "Content-Type": mimetypes.guess_type(name)[0] or "application/octet-stream"})
        resp.content_length = p.stat().st_size
        try:
            await resp.prepare(request)
            with open(p, "rb") as fh:
                while chunk := await asyncio.get_running_loop().run_in_executor(None, fh.read, 1 << 20):
                    await resp.write(chunk)
            await resp.write_eof()
            self._saved_made(name)
        finally:
            p.unlink(missing_ok=True)
        return resp

    def _saved_made(self, name: str):
        """0.119: an export or a survey package was saved or downloaded: tick the checklists' items for it."""
        kind = self._made.pop(name, None)
        if kind:
            self.rec.checks.mark_saved(kind)

    async def settings(self, request):
        body = await request.json()
        updates = body.get("updates", {})
        updates.pop("tracking_enabled", None)        # 0.45: follows the survey (on while it's active), never set
        updates.pop("nav_active", None)              # 0.57: only through /api/nav/…
        restart = "nmea_sources" in updates
        try:
            from .config import LOCKED_SETTINGS
            locked = [LOCKED_SETTINGS[k] for k in updates if k in LOCKED_SETTINGS and updates[k] != self.rec.cfg.settings.get(k)]
            if locked and self.rec.survey is not None:              # 0.92: while a survey is open (was: active)
                raise ValueErrorMsg(self._template_lock_msg(f"{', '.join(locked)} can't be changed",
                                                            "(it changes how the data are recorded or worked out)"))
            if updates.get("map_distance_unit") not in (None, "nm", "km", "m", "mi", "yd"):
                raise ValueError("The map distance unit is nm, km, m, mi or yd.")
            if updates.get("bearing_reference") not in (None, *schema.FIXED_LISTS["brgref"]):
                raise ValueError("The bearing reference is M, T, R or C.")
            if "column_layout" in updates:
                updates["column_layout"] = clean_column_layout(updates["column_layout"])
            if "ais_nmea" in updates and not isinstance(updates["ais_nmea"], bool):
                raise ValueError("AIS from the NMEA inputs is on or off (true or false).")
            if "smooth_vessel" in updates and not isinstance(updates["smooth_vessel"], bool):
                raise ValueError("Smooth vessel movement is on or off (true or false).")
            if "pane_layout" in updates:
                updates["pane_layout"] = clean_pane_layout(updates["pane_layout"])
            if "viewer_port" in updates:
                p = int(updates["viewer_port"])
                if not 1024 <= p <= 65535 or p == request.url.port:
                    raise ValueError("The viewer port is a number from 1024 to 65535, not Spyhop's own port.")
                updates["viewer_port"] = p
            if "sharing_enabled" in updates:
                updates["sharing_enabled"] = bool(updates["sharing_enabled"])
            if "viewer_pin" in updates:
                pin = str(updates["viewer_pin"] or "").strip()
                if pin and not (4 <= len(pin) <= 12 and pin.isalnum()):
                    raise ValueError("The PIN is 4 to 12 letters or digits (or blank for none).")
                updates["viewer_pin"] = pin
        except (TypeError, ValueError) as e:
            raise ValueErrorMsg(str(e) if str(e) and not str(e).startswith("could not convert") else "That isn't a number.")
        pin_before = self.rec.cfg.settings.get("viewer_pin")
        try:
            self.rec.cfg.save_settings(updates)
        except ValueError as e:                      # Config's own checks (altitude, navigation…)
            raise ValueErrorMsg(str(e))
        if "viewer_pin" in updates and updates["viewer_pin"] != pin_before:
            self.sharing.pin_changed()
        if {"sharing_enabled", "viewer_port", "viewer_pin"} & set(updates):
            await self.sharing.sync()
            self.sharing.changed()
        if "keep_awake" in updates or "keep_screen_on" in updates:
            self.sync_awake()
        if "ais_nmea" in updates:
            self.sync_ais()
        if restart or "nmea_failover" in updates:
            await self.start_inputs()
        if any(k.startswith("voice_") for k in updates):
            self.voice.sync()
            self.voice.kick()                   # 0.66: speech to text switched on, another model…
            self.voice.broadcast()
        self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
        return json_ok(settings=self.rec.cfg.settings)

    async def display(self, request):
        body = await request.json()
        self.rec.cfg.save_display(body.get("updates", {}))
        self._broadcast_soon({"type": "display", "display": self.rec.cfg.display})
        return json_ok(display=self.rec.cfg.display)

    TEMPLATE_LOCKED = "The template is locked while a survey is open: close the survey (Survey → Close Survey…) to change it."

    def _template_lock_msg(self, what: str = "", why: str = "") -> str:
        """0.92: the template's data part (tables, lists, Data collection, export settings, templates) is locked while
        a survey is open, active or ended (the open survey keeps the template it was recorded with). 0.94: one
        message for both (0.92–0.93 had one for each); what / why are no longer used."""
        return self.TEMPLATE_LOCKED

    async def save_list(self, request):
        b = await request.json()
        name = str(b.get("list", ""))
        if self.rec.survey is not None and not (name in self.rec.cfg.lists and self.rec.cfg.colors_only_change(name, b.get("rows") or [])):
            raise ValueErrorMsg(self._template_lock_msg("only the colors, groups and Shown ticks in the drop-down lists can be changed",
                                                        "Use Other for anything missing, and fill it in afterwards."))
        try:
            self.rec.cfg.save_list(name, b.get("rows") or [])
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        log.info("list %s saved from Template → Dropdowns (%d rows)", b.get("list"), len(self.rec.cfg.lists.get(b.get("list"), [])))
        self._broadcast_soon({"type": "reload"})
        return json_ok()

    async def save_shortcuts(self, request):
        b = await request.json()
        tabs = {k: {c["key"] for c in v["columns"]} for k, v in schema.TABS.items() if k not in ("recordings", "images")}
        try:
            self.rec.cfg.save_shortcuts(b.get("rows") or [], tabs)
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        self._broadcast_soon({"type": "reload"})
        return json_ok()

    async def save_tables(self, request):
        """0.65: Template → Tables (the custom tables): part of the template's data part, so not during a survey."""
        if self.rec.survey is not None:
            raise ValueErrorMsg(self._template_lock_msg("the tables can't change", "(they're part of the data it records)"))
        b = await request.json()
        try:
            self.rec.cfg.save_tables(b.get("tables") or [])
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        self.rec.sync_tables()
        log.info("custom tables saved from Template → Tables (%d tables)", len(self.rec.cfg.tables))
        self._broadcast_soon({"type": "reload"})
        return json_ok(tables=self.rec.cfg.tables)

    async def save_own_lists(self, request):
        """0.73: Template → Dropdowns → + New list: the team's own lists (all of them at once), for the template's tables."""
        if self.rec.survey is not None:
            raise ValueErrorMsg(self._template_lock_msg("the lists can't change", ""))
        b = await request.json()
        try:
            self.rec.cfg.save_custom_lists(b.get("lists") or [])
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        self.rec.sync_tables()
        log.info("own lists saved from Template → Dropdowns (%d lists)", len(self.rec.cfg.custom_lists))
        self._broadcast_soon({"type": "reload"})
        return json_ok(lists=self.rec.cfg.public()["custom_lists"])

    async def save_rules(self, request):
        """0.52: Template → Rules. 0.56: they only change what the Error check reports, so they can change during a survey."""
        b = await request.json()
        try:
            self.rec.cfg.save_rules(b.get("rules") or [])
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        log.info("rules saved from Template → Rules (%d rules)", len(self.rec.cfg.rules))
        self._broadcast_soon({"type": "reload"})
        return json_ok(rules=self.rec.cfg.rules)

    async def save_checklists(self, request):
        """0.118: Template → Checklists (the template's protocol part: they can change during a survey)."""
        b = await request.json()
        try:
            self.rec.cfg.save_checklists(b.get("checklists") or [])
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        self.rec.checks.baseline()
        log.info("checklists saved from Template → Checklists (%d)", len(self.rec.cfg.checklists))
        self._broadcast_soon({"type": "reload"})
        return json_ok(checklists=self.rec.cfg.checklists)

    async def checklist_run(self, request):
        """0.118: go through a checklist (Start New Survey…, End Survey, Close Survey, Export Data…, Tools → Checklists):
        the unfinished time there is, or a new one."""
        b = await request.json()
        reason = str(b.get("reason") or "manual")
        try:
            run = self.rec.checks.start(str(b.get("key") or ""), reason if reason in ("open", "start", "end", "export", "close", "manual") else "manual",
                                        new=bool(b.get("new")))
        except KeyError as e:
            raise ValueErrorMsg(e.args[0]) from None
        return json_ok(run=run)

    async def checklist_tick(self, request):
        b = await request.json()
        try:
            run = self.rec.checks.tick(str(b.get("key") or ""), int(b.get("run") or 0), str(b.get("item") or ""),
                                       str(b.get("done") or ""), b.get("note"), bool(b.get("pending")))
        except (KeyError, ValueError) as e:
            raise ValueErrorMsg(e.args[0]) from None
        return json_ok(run=run)

    async def checklist_signoff(self, request):
        b = await request.json()
        try:
            run = self.rec.checks.signoff(str(b.get("key") or ""), int(b.get("run") or 0), str(b.get("by") or ""), bool(b.get("pending")))
        except (KeyError, ValueError) as e:
            raise ValueErrorMsg(e.args[0]) from None
        return json_ok(run=run)

    async def checklist_pass(self, request):
        """0.119.1: Continue anyway on a soft checklist: Start New Survey… (etc.) goes on without it from now on."""
        b = await request.json()
        try:
            run = self.rec.checks.pass_run(str(b.get("key") or ""), int(b.get("run") or 0), bool(b.get("pending")))
        except (KeyError, ValueError) as e:
            raise ValueErrorMsg(e.args[0]) from None
        return json_ok(run=run)

    async def checklist_delete(self, request):
        """0.123: Tools → Checklists → Delete (the laptop, or a device with Full access)."""
        b = await request.json()
        key, n = str(b.get("key") or ""), int(b.get("run") or 0)
        try:
            self.rec.checks.delete(key, n, bool(b.get("pending")))
        except (KeyError, ValueError) as e:
            raise ValueErrorMsg(e.args[0]) from None
        log.info("checklist %s run %d deleted", key, n)
        return json_ok()

    async def checklist_refresh(self, request):
        """0.119: an open checklist window: how Spyhop's own checks stand (it ticks the ones that are true)."""
        b = await request.json()
        try:
            run = await asyncio.get_running_loop().run_in_executor(
                None, self.rec.checks.refresh, str(b.get("key") or ""), int(b.get("run") or 0), bool(b.get("pending")))
        except KeyError as e:
            raise ValueErrorMsg(e.args[0]) from None
        return json_ok(run=run)

    async def checklists_opened(self, request):
        """0.118: the laptop's window opened: the checklists shown when Spyhop opens, once each time it starts."""
        ch = self.rec.checks
        if ch.opened:
            return json_ok(runs=[])
        ch.opened = True
        return json_ok(runs=[ch.start(c["key"], "open") for c in ch.defs() if c["trigger"]["on"] == "open"])

    async def test_rule(self, request):
        """0.52: the rows of the open survey that break one rule (from Template → Rules, saved or not)."""
        from . import rules as R
        from .qc import run_rules
        b = await request.json()
        problems = []
        rule = R.clean_rule(b.get("rule") or {}, int(b.get("n") or 1), problems)
        if problems:
            raise ValueErrorMsg("\n".join(problems))
        if self.rec.survey is None:
            raise ValueErrorMsg("Open a survey to test a rule on it.")
        rule["on"] = True
        tables = {t: self.rec.tables[t].rows for t in R.tables() if t in self.rec.tables}
        found = []

        class _Cfg:
            rules, rule_problems = [rule], []
            settings = self.rec.cfg.settings
        rec = type("R", (), {"cfg": _Cfg, "list_values": self.rec.list_values})()

        def add(level, check, message, tab="", row=None, column="", label="", fix=None):
            found.append({"level": level, "message": message, "tab": tab, "row_id": (row or {}).get("RowID", ""),
                          "column": column, "label": label})
        def lab(tab, r, i):
            if tab == "sightings":
                return f"Sighting {r.get('SightNo') or '?'}"
            if tab == "events":
                return (r.get('EventNo') if schema.TABS.get(r.get('SrcTab'), {}).get('prefix') and r.get('EventNo') else f"{r.get('Table') or 'Event'} {r.get('EventNo') or '?'}")   # 0.94: drones_3
            if tab in schema.CUSTOM:            # 0.71
                sp = schema.TABS[tab]
                return f"{sp['prefix']}{r.get(sp['seq'])}" if sp.get('prefix') and r.get(sp['seq']) else f"{sp['title']} {r.get(sp['seq']) or '?'}"
            return f"Effort row {i + 1}"
        run_rules(rec, add, lab, tables)
        rows = [x for x in found if x["row_id"]]
        notes = [x["message"] for x in found if not x["row_id"]]
        counter = R.LinkCounter(tables, bool(self.rec.cfg.settings.get("link_resights")))
        kinds = {k["key"]: k["kind"] for k in R.columns(rule["table"])}
        applies = sum(1 for r in tables[rule["table"]] if all(R.holds(c, R.with_counts(rule, r, counter), kinds) for c in rule["if"]))
        return json_ok(count=len(rows), rows=rows[:500], notes=notes, applies=applies, total=len(tables[rule["table"]]))

    async def reload_config(self, request):
        """Read templates/current (lists, shortcuts, spyhop-config.json) and spyhop-local.json again,
        e.g. after editing them by hand."""
        snap = self.rec.cfg.locked_snapshot() if self.rec.survey is not None else None
        self.rec.cfg.load()
        self.rec.cfg.reload()
        back = self.rec.cfg.restore_locked(snap) if snap else []
        if back:
            self.rec.cfg.reload()
        self.rec.sync_tables()                  # 0.65: a tables.json edited by hand
        self._broadcast_soon({"type": "reload"})
        return json_ok(kept=back, message=(f"A survey is under way, so these weren't changed (the files were put back): {', '.join(back)}." if back else ""))

    async def open(self, request):
        body = await request.json()
        what = body.get("what", "")
        cfg = self.rec.cfg
        targets = {"data": cfg.root, "app": cfg.root, "program": updater.PROGRAM_DIR, "charts": cfg.charts_dir,
                   "overlays": cfg.overlays_dir, "datafolder": cfg.data_dir,
                   "survey": cfg.survey_dir(self.rec.survey["prefix"]) if self.rec.survey else cfg.data_dir,
                   "nmealogs": cfg.nmea_log_dir, "logs": diag.log_dir(cfg.root),
                   "routes": cfg.routes_dir, "backups": cfg.backups_dir, "templates": cfg.saved_dir,
                   "current": cfg.current_dir}
        if what in targets:
            p = targets[what]
            if p is None:                                  # 0.97: raw NMEA logs are the open survey's
                raise ValueErrorMsg("Open a survey first: its NMEA logs are in its own folder.")
            if what in ("backups", "templates", "current", "nmealogs", "logs"):
                p.mkdir(parents=True, exist_ok=True)
        elif what.startswith("config:"):
            name = what.split(":", 1)[1]
            from .config import DEFAULT_LISTS
            if name not in (*DEFAULT_LISTS, "shortcuts", "rules", *(x["key"] for x in cfg.custom_lists)):     # 0.103: own lists too
                raise ValueErrorMsg("Unknown config file")
            p = cfg.current_dir / f"{name}.csv"
        elif what == "reportsout":                       # the folder Run Reports last saved to
            if not self.last_reports_dir:
                raise ValueErrorMsg("No reports have been saved yet.")
            p = self.last_reports_dir
        else:
            raise ValueErrorMsg("Unknown target")
        try:
            open_path(p)
        except Exception as e:  # noqa: BLE001
            raise ValueErrorMsg(f"Couldn't open {p}: {e}")
        return json_ok(path=str(p))

    async def nmea(self, request):
        # listing serial ports can take a while on macOS, so keep it off the event loop
        ports = await asyncio.get_running_loop().run_in_executor(None, list_serial_ports)
        return json_ok(self.nmea_status(), ports=ports, all_sources=self.all_sources())

    async def nmea_sources(self, request):
        """Replace the GPS inputs. Entries marked session=True (e.g. from --sim) are
        used for this run only; the rest are saved in Settings."""
        b = await request.json()
        srcs = b.get("sources") or []
        for x in srcs:
            if x.get("type") == "file" and x.get("enabled", True):
                x["path"] = clean_path(str(x.get("path") or ""))
                if not x["path"]:
                    raise ValueErrorMsg("A FILE input needs the path of an NMEA log: click Choose… or paste it.")
                if not Path(x["path"]).is_file():
                    raise ValueErrorMsg(f"There's no file at {x['path']}. Check the path, or click Choose… to find it.")
        names = [str(x.get("name") or "").strip().lower() for x in srcs if str(x.get("name") or "").strip()]
        dup = next((n for n in names if names.count(n) > 1), None)
        if dup:
            raise ValueErrorMsg(f"Two inputs are called “{dup}”: give each its own name.")
        saved = [{k: v for k, v in x.items() if k != "session"} for x in srcs if not x.get("session")]
        self.extra_sources = [x for x in srcs if x.get("session")]
        self.rec.cfg.save_settings({"nmea_sources": saved})
        if "failover" in b:
            self.rec.cfg.save_settings({"nmea_failover": bool(b["failover"])})
        await self.start_inputs()
        self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
        return json_ok(sources=self.all_sources())

    async def nmea_map(self, request):
        """0.45: Settings → Inputs → Mapping 'Other' inputs: how one input in use (an other or a secondary)
        is drawn, and whether an other's track is recorded. Saved at once, without restarting the inputs
        (so outside the inputs' Apply / Revert)."""
        from .config import EXTERNAL_STYLE, clean_inputs
        b = await request.json()
        name = str(b.get("name") or "").strip().lower()
        ch = {k: v for k, v in (b.get("style") or {}).items() if k in EXTERNAL_STYLE or k == "show_on_map"}
        if not name or not ch:
            raise ValueErrorMsg("Say which input, and what to change.")
        saved = [dict(x) for x in self.rec.cfg.settings.get("nmea_sources") or []]
        hit = None
        for lst in (saved, self.extra_sources):
            for x in lst:
                if str(x.get("name") or "").strip().lower() == name:
                    hit = x
        if hit is None:
            raise ValueErrorMsg("There's no input of that name: click Apply in GPS / NMEA inputs first.")
        if any(k != "show_on_map" for k in ch) and hit.get("role") != "other":
            raise ValueErrorMsg("Only an “other” input has a color, line, trail and icon.")
        hit.update({k: (bool(v) if k in ("show_on_map", "label", "record") else v) for k, v in ch.items()})
        cleaned = clean_inputs([hit])[0]                  # check the values
        hit.update({k: cleaned[k] for k in ch if k in cleaned})
        self.rec.cfg.save_settings({"nmea_sources": saved})
        self.running_inputs = self.all_sources()
        prim = next((x for x in self.running_inputs if x.get("role") == "primary" and x.get("enabled", True) is not False), None)
        self.sources.on_map = {x["name"] for x in self.running_inputs
                               if x.get("enabled", True) is not False and x is not prim and x.get("show_on_map")}
        self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
        return json_ok(sources=self.running_inputs)

    async def nmea_log(self, request):
        b = await request.json()
        st = self.rec.set_raw_logging(b.get("enabled"), b.get("timestamps"))
        self._broadcast_soon({"type": "settings", "settings": self.rec.cfg.settings})
        return json_ok(log=st)

    def all_sources(self) -> list[dict]:
        """The saved inputs and this session's (e.g. --sim), as they run: names, in use, primary."""
        from .config import clean_inputs
        saved = [dict(x) for x in self.rec.cfg.settings.get("nmea_sources") or []]
        extra = [{**x, "session": True} for x in self.extra_sources]
        on = [x for x in extra if x.get("enabled", True) is not False and x.get("role") != "other"]
        chosen = [x for x in on if x.get("role") == "primary"]
        if on and (chosen or not any("role" in x for x in self.extra_sources)):
            # an input from the command line (e.g. --sim) is the primary for this session, until another is chosen
            for x in saved + extra:
                if x.get("role") != "other":
                    x["role"] = "secondary"
            (chosen or on)[0]["role"] = "primary"
        return clean_inputs(saved + extra)

    async def start_inputs(self):
        self.running_inputs = self.all_sources()
        await self.sources.start(self.running_inputs, failover=bool(self.rec.cfg.settings.get("nmea_failover")))
        await self.trackers.start(self.running_inputs)

    def others_on_map(self) -> list[dict]:
        """The secondaries and externals to draw, with each external's style (0.43), and the trackers' devices'
        latest fixes, however old (0.55; the map greys out a stale one)."""
        style = {x["name"]: {k: x.get(k) for k in ("color", "line", "width", "trail", "label", "icon")}
                 for x in getattr(self, "running_inputs", []) if x.get("role") == "other"}
        out = [{**o, **style.get(o["name"], {})} for o in self.rec.decoder.secondaries(self.sources.on_map)] if self.sources.on_map else []
        shown = {x["name"] for x in getattr(self, "running_inputs", []) if trackers_mod.is_tracker(x) and x.get("show_on_map", True)}
        out += [{**o, **style.get(o["feed"], {})} for o in self.trackers.latest() if o["feed"] in shown]
        return out

    async def externals(self, request):
        """The externals' trails so far: {name: [[epoch ms, lat, lon], …]} (0.43), and (0.55) the sources the map
        draws, trackers' devices included (also for viewers: no connection details)."""
        inputs = self.map_inputs()
        return json_ok(tracks=self.rec.external_tracks(inputs), inputs=inputs)

    # -- tiles ------------------------------------------------------------------------
    async def tile_online(self, request):
        m = request.match_info
        r = await self.tiles.get_online(int(m["i"]), int(m["z"]), int(m["x"]), int(m["y"]))
        if r is None:
            raise web.HTTPNotFound()
        return web.Response(body=r[0], content_type=r[1],
                            headers={"Cache-Control": "max-age=86400"})

    # ---- MapLibre styles (Seascape) through the tile cache
    def _origin(self, request) -> str:
        return f"{request.scheme}://{request.host}"

    async def gl_style(self, request):
        style = await self.tiles.gl_style(int(request.match_info["i"]), self._origin(request))
        if style is None:
            raise web.HTTPNotFound(text="This map's style couldn't be loaded (no internet, and no saved copy).")
        return web.json_response(style, headers={"Cache-Control": "no-cache"})

    async def gl_tilejson(self, request):
        doc = await self.tiles.gl_tilejson(int(request.match_info["i"]), request.query.get("u", ""), self._origin(request))
        if doc is None:
            raise web.HTTPNotFound()
        return web.json_response(doc, headers={"Cache-Control": "no-cache"})

    async def gl_tile(self, request):
        m = request.match_info
        data, ctype, status = await self.tiles.gl_tile(int(m["i"]), request.query.get("u", ""), int(m["z"]), int(m["x"]), int(m["y"]))
        if data is None:
            # an empty or missing tile: MapLibre draws nothing there; 204 keeps its console quiet
            return web.Response(status=204 if status in (404, 204) else (403 if status == 403 else 504))
        headers = {"Cache-Control": "max-age=86400"}
        if ctype == "application/octet-stream":
            ctype = "application/x-protobuf"
            if data[:2] == b"\x1f\x8b":
                headers["Content-Encoding"] = "gzip"
        return web.Response(body=data, content_type=ctype, headers=headers)

    async def gl_glyphs(self, request):
        m = request.match_info
        url = self.tiles.fill_glyphs(request.query.get("u", ""), m["fontstack"], m["range"])
        data = await self.tiles.gl_file(int(m["i"]), url, "_glyphs")
        if data is None:
            raise web.HTTPNotFound()
        headers = {"Cache-Control": "max-age=604800"}
        if data[:2] == b"\x1f\x8b":
            headers["Content-Encoding"] = "gzip"
        return web.Response(body=data, content_type="application/x-protobuf", headers=headers)

    async def gl_sprite(self, request):
        m = request.match_info
        rest = m["rest"]
        cut = min([i for i in (rest.find("@"), rest.find(".")) if i >= 0] or [len(rest)])
        try:
            base = tiles_mod._unb64(rest[:cut])
        except ValueError:
            raise web.HTTPNotFound()
        data = await self.tiles.gl_file(int(m["i"]), base + rest[cut:], "_sprite")
        if data is None:
            raise web.HTTPNotFound()
        ctype = "application/json" if rest.endswith(".json") else "image/png"
        return web.Response(body=data, content_type=ctype, headers={"Cache-Control": "max-age=86400"})

    async def tile_mb(self, request):
        m = request.match_info
        r = self.tiles.get_mbtile(m["name"], int(m["z"]), int(m["x"]), int(m["y"]))
        if r is None:
            raise web.HTTPNotFound()
        return web.Response(body=r[0], content_type=r[1],
                            headers={"Cache-Control": "max-age=86400"})

    async def charts_rescan(self, request):
        self.tiles.rescan_charts()
        info = self.tiles.mbtiles_info()
        self._broadcast_soon({"type": "charts", "mbtiles": info})
        return json_ok(mbtiles=info)

    async def charts_delete(self, request):
        b = await request.json() if request.can_read_body else {}
        try:
            self.tiles.delete_chart(str(b.get("file") or ""))
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        log.info("chart deleted: %s", b.get("file"))
        info = self.tiles.mbtiles_info()
        self._broadcast_soon({"type": "charts", "mbtiles": info})
        return json_ok(mbtiles=info)

    # ---- a downloaded style area on its own (charts folder), for previews and as an offline layer
    async def off_style(self, request):
        style = self.tiles.offline_style(request.match_info["name"], self._origin(request))
        if style is None:
            raise web.HTTPNotFound()
        return web.json_response(style, headers={"Cache-Control": "no-cache"})

    async def off_tile(self, request):
        m = request.match_info
        data = self.tiles.offline_style_tile(m["name"], m["set"], int(m["z"]), int(m["x"]), int(m["y"]))
        if data is None:
            return web.Response(status=204)
        ctype, headers = tiles_mod.sniff_type(data), {"Cache-Control": "max-age=86400"}
        if ctype == "application/octet-stream":
            ctype = "application/x-protobuf"
            if data[:2] == b"\x1f\x8b":
                headers["Content-Encoding"] = "gzip"
        return web.Response(body=data, content_type=ctype, headers=headers)

    async def off_glyphs(self, request):
        m = request.match_info
        data = self.tiles.offline_glyphs(m["name"], m["fontstack"], m["range"])
        if data is None:
            raise web.HTTPNotFound()
        headers = {"Cache-Control": "max-age=604800"}
        if data[:2] == b"\x1f\x8b":
            headers["Content-Encoding"] = "gzip"
        return web.Response(body=data, content_type="application/x-protobuf", headers=headers)

    async def tiles_info(self, request):
        return json_ok(cache=self.tiles.cache_stats(), prefetch=self.tiles.prefetch_state,
                       mbtiles=self.tiles.mbtiles_info())

    async def tiles_prefetch(self, request):
        b = await request.json()
        if b.get("cancel"):
            self.tiles.cancel_prefetch()
            return json_ok()
        try:
            if b.get("dry_run"):
                plan = await self.tiles.plan_prefetch(int(b["source"]), b["bounds"], int(b["zmin"]), int(b["zmax"]))
                plan.pop("jobs")
                return json_ok(**plan)
            self.net_check("area")
            tok = net.NET_KIND.set("area")         # 0.74: the download job (a task made now) counts as an area download
            try:
                plan = await self.tiles.start_prefetch(int(b["source"]), b["bounds"], int(b["zmin"]), int(b["zmax"]),
                                                       name=str(b.get("name") or ""))
            finally:
                net.NET_KIND.reset(tok)
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(**plan)

    # -- overlays ---------------------------------------------------------------------
    async def overlay_get(self, request):
        p = plain_file(self.rec.cfg.overlays_dir, request.match_info["name"])
        if p is None:
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def overlay_upload(self, request):
        reader = await request.multipart()
        saved = []
        async for part in reader:
            if part.filename:
                name = Path(part.filename.replace("\\", "/")).name
                if not name or name.startswith(".") or Path(name).suffix.lower() not in (".geojson", ".json", ".gpx", ".kml"):
                    raise ValueErrorMsg("Overlays must be GeoJSON, GPX or KML files.")
                data = await part.read(decode=False)
                (self.rec.cfg.overlays_dir / name).write_bytes(data)
                saved.append(name)
        self._broadcast_soon({"type": "overlays"})
        return json_ok(saved=saved)

    # ---- online overlays (map.js / online.js): AIS from Open Waters, RainViewer radar frames
    AIS_URL = os.environ.get("SPYHOP_AIS_URL", "https://ais.openwaters.io/v1/vessels")          # env: for tests
    RAINVIEWER_URL = os.environ.get("SPYHOP_RAINVIEWER_URL", "https://api.rainviewer.com/public/weather-maps.json")

    async def ais_vessels(self, request):
        """Vessels in a box from Open Waters AIS (GeoJSON), fetched by Spyhop so the window gets a
        plain answer offline. Answers for the same box are reused for 15 s."""
        try:
            parts = [float(x) for x in str(request.query.get("bbox", "")).split(",")]
            s_, w_, n_, e_ = parts
        except ValueError:
            raise ValueErrorMsg("bbox must be minLat,minLon,maxLat,maxLon")
        if not (-90 <= s_ < n_ <= 90 and -180 <= w_ <= 180 and -180 <= e_ <= 180):
            raise ValueErrorMsg("That box isn't on the map.")
        if (n_ - s_) * ((e_ - w_) % 360 or 360) > 100:
            return json_ok(features=[], too_big=True)
        key = ",".join(f"{v:.3f}" for v in (s_, w_, n_, e_))
        cache = getattr(self, "_ais_cache", None)
        if cache is None:
            cache = self._ais_cache = {}
        now = time.monotonic()
        hit = cache.get(key)
        if hit and now - hit[0] < 15:
            return json_ok(**hit[1])
        self.net_check("ais")
        tok = net.NET_KIND.set("ais")
        try:
            status, body, why = await self.tiles._download(f"{self.AIS_URL}?bbox={key}")
        finally:
            net.NET_KIND.reset(tok)
        if status != 200:
            raise ValueErrorMsg("Couldn't get AIS vessels: " + (f"Open Waters AIS answered {status}" if status else why or "no internet connection"))
        try:
            data = json.loads(body)
        except ValueError:
            raise ValueErrorMsg("Open Waters AIS sent something that isn't GeoJSON.")
        out = {"features": data.get("features", []) if isinstance(data, dict) else []}
        for k in [k for k, v in cache.items() if now - v[0] > 60]:
            cache.pop(k, None)
        cache[key] = (now, out)
        return json_ok(**out)

    async def rainviewer_frames(self, request):
        """RainViewer's list of radar frames (the last 2 hours, every 10 minutes)."""
        hit = getattr(self, "_rv_cache", None)
        now = time.monotonic()
        if hit and now - hit[0] < 120:
            return json_ok(**hit[1])
        self.net_check("radar")
        tok = net.NET_KIND.set("radar")
        try:
            status, body, _ = await self.tiles._download(self.RAINVIEWER_URL)
        finally:
            net.NET_KIND.reset(tok)
        if status != 200:
            raise ValueErrorMsg("Couldn't get the radar frames: " + (f"RainViewer answered {status}" if status else "no internet connection"))
        try:
            d = json.loads(body)
            frames = [{"time": f["time"], "path": f["path"]} for f in d["radar"]["past"]]
            out = {"host": d["host"], "frames": frames}
        except (ValueError, KeyError, TypeError):
            raise ValueErrorMsg("RainViewer sent something unexpected.")
        self._rv_cache = (now, out)
        return json_ok(**out)

    # ---- online map feeds (Tools → Overlays → Online overlays; feeds.py)
    def _feeds(self) -> list[dict]:
        return [f for f in (self.rec.cfg.settings.get("online_feeds") or []) if isinstance(f, dict) and f.get("id")]

    def _feed_status(self, f: dict) -> dict:
        c = feeds.load_cache(self.rec.cfg, f["id"])
        return {**f, "fetched": c.get("fetched") if c else None, "count": len(c["features"]) if c else None}

    async def feeds_list(self, request):
        return json_ok(feeds=[self._feed_status(f) for f in self._feeds()], presets=feeds.PRESETS,
                       folder=str(feeds.feeds_dir(self.rec.cfg)))

    async def _fetch_feed(self, f: dict) -> list[dict]:
        tok = net.NET_KIND.set("feeds")
        try:
            feats = await feeds.fetch(self.tiles._download, f["url"])
        except feeds.FeedError as e:
            raise ValueErrorMsg(f"{f['name']}: {e}")
        finally:
            net.NET_KIND.reset(tok)
        feeds.save_cache(self.rec.cfg, f["id"], feats)
        return feats

    def _save_feeds(self, lst):
        self.rec.cfg.save_settings({"online_feeds": lst})
        self._broadcast_soon({"type": "feeds"})

    async def feed_add(self, request):
        b = await request.json()
        lst = self._feeds()
        try:
            f = feeds.clean({**(b.get("feed") or {}), "id": None}, lst)
        except feeds.FeedError as e:
            raise ValueErrorMsg(str(e))
        warning = None
        try:
            feats = await self._fetch_feed(f)
        except ValueErrorMsg as e:
            if "no internet connection" not in str(e):
                raise
            feats, warning = None, "Added, but there's no internet connection now: it will load when there is."
        lst.append(f)
        self._save_feeds(lst)
        return json_ok(feed=self._feed_status(f), count=None if feats is None else len(feats), warning=warning)

    async def feed_update(self, request):
        b = await request.json()
        lst = self._feeds()
        new = b.get("feed") or {}
        old = next((f for f in lst if f["id"] == new.get("id")), None)
        if not old:
            raise ValueErrorMsg("There's no feed like that.")
        try:
            f = feeds.clean({**old, **new}, lst)
        except feeds.FeedError as e:
            raise ValueErrorMsg(str(e))
        if f["url"] != old["url"]:
            feeds.drop_cache(self.rec.cfg, f["id"])
        self._save_feeds([f if x["id"] == f["id"] else x for x in lst])
        return json_ok(feed=self._feed_status(f))

    async def feed_delete(self, request):
        b = await request.json()
        lst = self._feeds()
        fid = str(b.get("id") or "")
        if not any(f["id"] == fid for f in lst):
            raise ValueErrorMsg("There's no feed like that.")
        feeds.drop_cache(self.rec.cfg, fid)
        self._save_feeds([f for f in lst if f["id"] != fid])
        return json_ok()

    async def feed_data(self, request):
        """A feed's features: the saved copy while it's fresh, else fetched again; the saved copy
        (marked stale) if that fails."""
        fid = request.query.get("id", "")
        f = next((x for x in self._feeds() if x["id"] == fid), None)
        if not f:
            raise ValueErrorMsg("There's no feed like that.")
        cache = feeds.load_cache(self.rec.cfg, fid)
        force = request.query.get("force") == "1"
        every = f["refresh_min"]
        if net.mode(self.rec.cfg.settings) == "low":           # 0.74: Low data: at most hourly
            every = max(every, net.LOW_FEED_MIN)
        if not net.allows(self.rec.cfg.settings, "feeds") and cache:   # No data: the saved copy
            return json_ok(features=cache["features"], fetched=cache.get("fetched"), stale=True,
                           error=net.message(self.rec.cfg.settings, "feeds"))
        if cache and not force and time.time() - (cache.get("fetched") or 0) < every * 60:
            return json_ok(features=cache["features"], fetched=cache.get("fetched"))
        try:
            feats = await self._fetch_feed(f)
            return json_ok(features=feats, fetched=time.time())
        except ValueErrorMsg as e:
            if cache:
                return json_ok(features=cache["features"], fetched=cache.get("fetched"), stale=True, error=str(e))
            raise

    # ---- saved routes (Tools → Routes; routes.py)
    async def routes_list(self, request):
        return json_ok(routes=routes.list_routes(self.rec.cfg), folder="" if self.is_viewer(request) else str(routes.routes_dir(self.rec.cfg)))

    async def route_file(self, request):
        try:
            return json_ok(gpx=routes.read(self.rec.cfg, request.query.get("file", "")))
        except routes.RouteError as e:
            raise ValueErrorMsg(str(e))

    async def route_save(self, request):
        b = await request.json()
        try:
            r = routes.save(self.rec.cfg, str(b.get("name") or ""), b.get("gpx") or "", b.get("replace") or None,
                            bool(b.get("overwrite")))
        except routes.RouteError as e:
            msg = str(e)
            if msg.startswith("exists:"):
                return json_ok(exists=msg.split(":", 1)[1])
            raise ValueErrorMsg(msg)
        self._broadcast_soon({"type": "routes"})
        return json_ok(route=r)

    async def route_delete(self, request):
        b = await request.json()
        try:
            routes.delete(self.rec.cfg, str(b.get("file") or ""))
        except routes.RouteError as e:
            raise ValueErrorMsg(str(e))
        self._broadcast_soon({"type": "routes"})
        return json_ok()

    # ---- the summary as a PDF (Tools → Summary; the page is built by the window)
    async def summary_pdf(self, request):
        b = await request.json()
        page = str(b.get("html") or "")
        if not page.startswith("<!DOCTYPE html>"):
            raise ValueErrorMsg("The summary page is missing.")
        if self.rec.survey is None:
            raise ValueErrorMsg("Open a survey first.")
        prefix = safe_name(self.rec.survey.get("prefix") or "survey")
        dest = self.rec.cfg.export_dir / f"{prefix}_summary_{time.strftime('%Y%m%d-%H%M%S')}.pdf"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            await asyncio.get_running_loop().run_in_executor(None, html_to_pdf, page, dest, 6000)
        except PdfError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(name=dest.name, path=str(dest), url=f"/api/download/{quote(dest.name)}")

    # ---- reports (Template → Reports; reports.py)
    async def reports_list(self, request):
        cfg = self.rec.cfg
        saved, errors = reports.load(cfg)
        return json_ok(reports=saved, errors=errors,
                       last_folder=str(self.last_reports_dir or ""),
                       columns={t: reports.columns(t) for t in reports.TABLES}, ops=reports.OPS,
                       pdf=find_chrome() is not None)

    @staticmethod
    def _report_spec(b) -> dict:
        try:
            return reports.clean(b.get("spec"))
        except reports.ReportError as e:
            raise ValueErrorMsg(str(e))

    async def report_run(self, request):
        b = await request.json()
        spec = self._report_spec(b)
        return json_ok(result=reports.run(self.rec, spec), counts=reports.counts(self.rec, spec["table"]))

    async def report_save(self, request):
        b = await request.json()
        try:
            f = reports.save(self.rec.cfg, b.get("spec") or {}, b.get("replace") or None)
        except reports.ReportError as e:
            raise ValueErrorMsg(str(e))
        self._broadcast_soon({"type": "reports"})
        return json_ok(report=f)

    async def report_delete(self, request):
        b = await request.json()
        try:
            reports.delete(self.rec.cfg, str(b.get("file", "")))
        except reports.ReportError as e:
            raise ValueErrorMsg(str(e))
        self._broadcast_soon({"type": "reports"})
        return json_ok()

    def _write_report(self, res: dict, fmt: str, dest: Path):
        if fmt == "pdf":
            html_to_pdf(reports.to_html(self.rec, res), dest, 3000)
            return
        text = reports.to_csv(res) if fmt == "csv" else reports.to_html(self.rec, res)
        tmp = dest.with_name(dest.name + ".tmp")
        tmp.write_text(text, encoding="utf-8", newline="")
        os.replace(tmp, dest)

    async def report_export(self, request):
        """Save one report (the one on screen) as CSV, HTML or PDF in the exports folder."""
        b = await request.json()
        spec, fmt = self._report_spec(b), b.get("format", "csv")
        if fmt not in ("csv", "html", "pdf"):
            raise ValueErrorMsg("Save as csv, html or pdf.")
        if self.rec.survey is None:
            raise ValueErrorMsg("Open a survey first.")
        res = reports.run(self.rec, spec)
        prefix = safe_name(self.rec.survey.get("prefix") or "no-survey")
        stem = reports.file_name(spec["name"] or "report")[:-5]
        dest = self.rec.cfg.export_dir / f"{prefix}_{stem}_{time.strftime('%Y%m%d-%H%M%S')}.{fmt}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            await asyncio.get_running_loop().run_in_executor(None, self._write_report, res, fmt, dest)
        except PdfError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(name=dest.name, path=str(dest), url=f"/api/download/{quote(dest.name)}", count=res["count"])

    async def reports_batch(self, request):
        """Run Reports: save the chosen saved reports, in the chosen formats, into a folder
        (the exports folder if none is given)."""
        b = await request.json()
        if self.rec.survey is None:
            raise ValueErrorMsg("Open a survey first.")
        cfg = self.rec.cfg
        files = [str(x) for x in (b.get("files") or [])]
        formats = [f for f in ("csv", "html", "pdf") if f in (b.get("formats") or [])]
        if not files:
            raise ValueErrorMsg("Choose at least one report.")
        if not formats:
            raise ValueErrorMsg("Choose at least one format.")
        if "pdf" in formats and find_chrome() is None:
            raise ValueErrorMsg("PDFs need Google Chrome or Microsoft Edge.")
        by_file = {f["file"]: f for f in reports.load(cfg)[0]}
        missing = [f for f in files if f not in by_file]
        if missing:
            raise ValueErrorMsg(f"There's no saved report {', '.join(missing)}.")
        raw = str(b.get("folder") or "").strip()
        if not raw:                                      # 0.117: no exports folder in the survey any more
            raise ValueErrorMsg("Choose the folder to save the reports in.")
        folder = Path(raw).expanduser()
        if raw and not folder.is_absolute():
            raise ValueErrorMsg("Give the full path of the folder.")
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ValueErrorMsg(f"Can't save in {folder}: {e}")
        prefix = safe_name(self.rec.survey.get("prefix") or "no-survey")
        stamp = time.strftime('%Y%m%d-%H%M%S')
        loop = asyncio.get_running_loop()
        saved = []
        for fn in files:
            spec = by_file[fn]
            res = reports.run(self.rec, spec)
            for fmt in formats:
                dest = folder / f"{prefix}_{fn[:-5]}_{stamp}.{fmt}"
                try:
                    await loop.run_in_executor(None, self._write_report, res, fmt, dest)
                except PdfError as e:
                    raise ValueErrorMsg(f"{spec['name']}: {e}")
                except OSError as e:
                    raise ValueErrorMsg(f"Can't write {dest}: {e}")
                saved.append({"report": spec["name"], "format": fmt, "name": dest.name, "count": res["count"]})
        self.last_reports_dir = folder
        return json_ok(folder=str(folder), files=saved)

    # ---- templates (Template → Current; templates.py)
    async def templates_check(self, request):
        """Check a template before using it: from a web address ({url}), a template in the templates
        folder ({template: file name}) or a backup ({backup: file name})."""
        b = await request.json() if request.can_read_body else {}
        cfg = self.rec.cfg
        if b.get("survey"):                # the template copy saved with a survey (0.36)
            p = self.rec.template_copy_path(Path(str(b["survey"])).name)
            if not p or not p.is_file():
                raise ValueErrorMsg("That survey has no copy of its template (it was started before Spyhop 0.36).")
            url, kind = str(p), "survey"
        elif b.get("template") or b.get("backup"):
            try:
                if b.get("template"):
                    url, kind = str(templates._template_file(cfg, b["template"])), "folder"
                else:
                    name = str(b["backup"])
                    if "/" in name or "\\" in name or not templates.is_template_name(name):
                        raise templates.TemplateError("That isn't the name of a backup.")
                    url, kind = str(templates.backups_dir(cfg) / name), "backup"
            except templates.TemplateError as e:
                raise ValueErrorMsg(str(e))
        else:
            url, kind = str(b.get("url", "")).strip(), "web"
            cfg.save_settings({"template_url": url})

        if kind == "web":
            try:
                if templates.resolve(url)[0] != "file":
                    self.net_check("template")
            except templates.TemplateError:
                pass                           # fetch_named says what's wrong with it

        def work():
            files, source, name = templates.fetch_named(url)
            t = templates.read_template(files)
            if kind == "backup":       # restoring it also takes away what the template used after it added
                t["_undo"] = (cfg.settings.get("template_added") or {}).get(Path(url).name)
            return source, name, t, templates.compare(cfg, t)
        try:
            source, name, t, plan = await asyncio.get_running_loop().run_in_executor(None, work)
        except templates.TemplateError as e:
            raise ValueErrorMsg(str(e))
        if kind == "web" and templates.resolve(url)[0] == "file":
            kind = "folder" if templates.in_templates_dir(cfg, url) else "file"
        if kind == "survey":           # name it after the saved template it matched when the survey started
            rec_name = self.rec.read_meta_system(Path(str(b["survey"])).name).get("template_created", "")
            t["_current_name"] = rec_name or None
            name = rec_name or f"the template saved with {Path(str(b['survey'])).name}"
        t["_kind"], t["_name"] = kind, name
        return json_ok(token=templates.remember(url, t), source=source, files=plan, kind=kind, name=name,
                       history=t["history"][:8], ignored=t["ignored"], problems=t["problems"],
                       info=t.get("info"), online=templates.online_summary(t),
                       survey_active=self.rec.survey_active())

    async def templates_use(self, request):
        b = await request.json() if request.can_read_body else {}
        got = templates.recall(b.get("token", ""))
        if not got:
            raise ValueErrorMsg("That check is too old. Check the template again.")
        url, t = got
        cfg = self.rec.cfg
        if self.rec.survey is not None:         # 0.57: none during a survey; 0.92: none while one is open
            raise ValueErrorMsg(self._template_lock_msg("templates can't be used, saved or updated", ""))
        during = False
        backup = bool(b.get("backup"))
        cfg.save_settings({"template_backup": backup})
        kind = t.get("_kind", "web")

        def work():
            saved = templates.save_backup(cfg) if backup else None
            changed, done = templates.apply_all(cfg, t, data=not during)
            self.rec.sync_tables()             # 0.65: the template's custom tables
            copy = None
            if kind in ("web", "file"):          # keep a copy in the templates folder, for use offline
                try:
                    copy = templates.keep_copy(cfg, t, t.get("_name") or "")
                except OSError as e:
                    log.warning("couldn't keep a copy of the template: %s", e)
            return saved, changed, done, copy
        try:
            saved, changed, done, copy = await asyncio.get_running_loop().run_in_executor(None, work)
        except templates.TemplateError as e:
            raise ValueErrorMsg(str(e))
        added_ids = self.rec.template_waypoints(done["waypoints"], done["remove_waypoints"])
        if done["inputs"]:
            await self.start_inputs()
        if done["settings"]:
            self.rec.set_raw_logging()
            self.sync_awake()
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        current = copy.name if copy else (Path(url).name if kind == "folder" else t.get("_current_name") if kind == "survey" else None)
        upd = {"template_fingerprints": {"from": "use", "when": now, "files": templates.fingerprints(cfg)},
               "template_current": {"name": current, "how": "backup" if kind == "backup" else "loaded", "when": now}}
        record = {k: v for k, v in (("waypoints", added_ids), ("routes", done["routes"]),
                                    ("overlays", done["overlays"]), ("feeds", done["feeds"])) if v}
        added = dict(cfg.settings.get("template_added") or {})
        if kind == "backup":
            added.pop(Path(url).name, None)
        if saved and record:
            added[saved.name] = {**record, "when": now}
        upd["template_added"] = dict(sorted(added.items(), key=lambda kv: kv[1].get("when", ""))[-20:])
        if kind in ("web", "file"):
            upd["template_last"] = {"url": url, "pulled": now, "latest": t["history"][0] if t["history"] else None,
                                    "changed": changed}
        cfg.save_settings(upd)
        log.info("template used from %s: %s", url, ", ".join(changed) or "no changes")
        for kind_ in ("feeds", "routes", "overlays"):
            self._broadcast_soon({"type": kind_})
        self._broadcast_soon({"type": "reload"})
        return json_ok(changed=changed, backup=str(saved) if saved else None, copy=copy.name if copy else None,
                       added={"waypoints": len(added_ids), "routes": len(done["routes"]),
                              "overlays": len(done["overlays"]), "feeds": len(done["feeds"])},
                       removed_waypoints=len(done["remove_waypoints"]), data_kept=done["data_kept"])

    async def templates_backup(self, request):
        try:
            p = await asyncio.get_running_loop().run_in_executor(None, templates.save_backup, self.rec.cfg)
        except templates.TemplateError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(path=str(p), folder=str(p.parent))

    async def templates_list(self, request):
        cfg = self.rec.cfg
        try:
            items, backups = await asyncio.get_running_loop().run_in_executor(
                None, lambda: (templates.list_templates(cfg), templates.list_backups(cfg)))
        except OSError as e:
            raise ValueErrorMsg(f"Couldn't read the templates folder: {e}")
        return json_ok(folder=str(templates.templates_dir(cfg)), templates=items, backups=backups,
                       backups_folder=str(templates.backups_dir(cfg)), current_folder=str(cfg.current_dir),
                       current=cfg.settings.get("template_current") or None,
                       status=templates.current_status(cfg))

    async def templates_official(self, request):
        """0.85: Template → Current → Official templates (the spyhop-templates repository's index.json)."""
        self.net_check("template")
        try:
            d = await asyncio.get_running_loop().run_in_executor(None, templates.official_templates)
        except templates.TemplateError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(**d)

    async def templates_status(self, request):
        """Is the current template saved as a template? (templates.current_status; asked before a survey starts)"""
        st = await asyncio.get_running_loop().run_in_executor(None, templates.current_status, self.rec.cfg)
        return json_ok(status=st)

    async def templates_changes(self, request):
        """What the record of changes' "What changed" should say: for a new template, the parts changed since
        the last time one was used or saved here; for updating a template ({name}), the parts that differ from it."""
        cfg = self.rec.cfg
        name = request.query.get("name", "")
        info = {"by": cfg.settings.get("template_author", ""), **templates.local_counts(cfg),
                "version": __version__, "min_default": templates.FORMAT_MIN, "identity": templates.identity(cfg)}
        if name:
            try:
                t = templates.read_template_file(cfg, name)
                ti = t.get("info") or {}
                return json_ok(files=templates.changed_from_template(cfg, name), since="template_file",
                               includes=ti.get("includes"), min_spyhop=ti.get("min_spyhop"), **info)
            except templates.TemplateError as e:
                raise ValueErrorMsg(str(e))
        base = cfg.settings.get("template_fingerprints") or {}
        return json_ok(files=templates.changed_since(cfg, base.get("files")), since=base.get("from"),
                       when=base.get("when"), **info)

    async def templates_save(self, request):
        b = await request.json() if request.can_read_body else {}
        if self.rec.survey is not None:         # 0.57: locked during a survey; 0.92: while one is open
            raise ValueErrorMsg(self._template_lock_msg("templates can't be used, saved or updated", ""))
        by, notes, changed, name = (str(b.get(k, "") or "").strip() for k in ("by", "notes", "changed", "name"))
        overwrite = bool(b.get("overwrite"))
        if not by or not notes:
            raise ValueErrorMsg("Give your name and what changed, for the template's record of changes.")
        cfg = self.rec.cfg
        include = [k for k in templates.OPTIONAL if k in (b.get("include") or [])]
        min_v, online = b.get("min_spyhop"), b.get("online")
        ident = b.get("identity") if isinstance(b.get("identity"), dict) else None      # 0.75: {name, version}
        try:
            p = await asyncio.get_running_loop().run_in_executor(
                None, lambda: templates.save_template(cfg, name, by, changed, notes, overwrite, include, min_v, online, ident))
        except templates.TemplateError as e:
            raise ValueErrorMsg(str(e))
        except OSError as e:
            raise ValueErrorMsg(f"Couldn't save the template: {e}")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cfg.save_settings({"template_author": by,
                           "template_fingerprints": {"from": "save", "when": now, "files": templates.fingerprints(cfg)},
                           "template_current": {"name": p.name, "how": "saved", "when": now}})
        log.info("template %s by %s: %s (%s)", "updated" if overwrite else "saved", by, notes, changed or "all")
        return json_ok(name=p.name, path=str(p), url=f"/api/templates/file/{quote(p.name)}")

    async def templates_file(self, request):
        """Download a template from the templates folder (to upload it for the team)."""
        try:
            p = templates._template_file(self.rec.cfg, request.match_info["name"])
        except templates.TemplateError as e:
            raise web.HTTPNotFound(text=str(e))
        if not p.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.name)}"})

    # ---- updates (Settings → About; updater.py)
    async def update_check(self, request):
        self.net_check("update")
        try:
            info = await asyncio.get_running_loop().run_in_executor(None, updater.check)
        except updater.UpdateError as e:
            raise ValueErrorMsg(str(e))
        return json_ok(update=info)

    async def update_install(self, request):
        """0.107: what to install is found here (updater.check), never taken from the request: the window may send
        the version it showed, which must still be the one on offer."""
        b = await request.json() if request.can_read_body else {}
        self.net_check("update")
        try:
            loop = asyncio.get_running_loop()
            info = None if updater.git_checkout() else await loop.run_in_executor(None, updater.check)
            updater.confirm_version(info, str(b.get("version") or ""))
            res = await loop.run_in_executor(None, updater.install, self.rec.cfg, info)
        except updater.UpdateError as e:
            raise ValueErrorMsg(str(e))
        res["can_restart"] = updater.can_restart_in_place()
        return json_ok(result=res)

    async def update_restart(self, request):
        if not updater.can_restart_in_place():
            raise ValueErrorMsg("Close Spyhop's console window and start Spyhop again from its icon.")

        async def later():
            await asyncio.sleep(0.6)
            await self.sources.stop()
            self.awake.release()
            if self.rec.rawlog:
                self.rec.rawlog.close()
            updater.restart()
        self.spawn(later())
        return json_ok(restarting=True)

    # ---- uninstall / reinstall (Settings → About; uninstall.py)
    def _uninstall_args(self, b):
        return (str(b.get("mode") or "uninstall"), bool(b.get("delete_settings")), bool(b.get("delete_data")))

    async def uninstall_plan(self, request):
        b = await request.json() if request.can_read_body else {}
        mode, ds, dd = self._uninstall_args(b)
        p = await asyncio.get_running_loop().run_in_executor(None, uninstall.plan, self.rec.cfg, mode, ds, dd)
        p["survey_active"] = bool(self.rec.survey_active())
        p["token"] = self._uninstall_token = secrets.token_urlsafe(16)       # 0.107: one use, at most 10 minutes old
        self._uninstall_token_at = time.monotonic()
        return json_ok(plan=p)

    async def uninstall_start(self, request):
        b = await request.json() if request.can_read_body else {}
        mode, ds, dd = self._uninstall_args(b)
        # 0.107: the code the window got with the plan it showed (one use, at most 10 minutes old)
        tok, at = getattr(self, "_uninstall_token", None), getattr(self, "_uninstall_token_at", 0.0)
        self._uninstall_token = None
        if not tok or not secrets.compare_digest(str(b.get("token") or ""), tok) or time.monotonic() - at > 600:
            raise ValueErrorMsg("Open Uninstall (or Reinstall) again and confirm there: nothing was changed.")
        if self.rec.survey_active():
            raise ValueErrorMsg("A survey is under way. End it (Survey tab) before you uninstall or reinstall Spyhop.")
        try:
            # 0.107: a reinstall's download is found here (uninstall.start → updater.check), never taken from the request
            res = await asyncio.get_running_loop().run_in_executor(
                None, lambda: uninstall.start(self.rec.cfg, mode, ds, dd, str(b.get("confirm") or "")))
        except (uninstall.UninstallError, updater.UpdateError) as e:
            raise ValueErrorMsg(str(e))
        log.warning("%s: %s", mode, res["message"])
        self._broadcast_soon({"type": "closing", "message": res["message"]})

        def _exit():
            raise web.GracefulExit()            # stops run_app; on_cleanup closes the inputs and files

        async def later():
            await asyncio.sleep(1.0)
            await self.sources.stop()
            if self.rec.rawlog:
                self.rec.rawlog.close()
            asyncio.get_running_loop().call_soon(_exit)
        self.spawn(later())
        return json_ok(result=res)

    async def qc_fix(self, request):
        """Error check → Fix: mark a trackline jump or GPS gap with an ERROR Effort row."""
        b = await request.json()
        fix = b.get("fix") or {}
        if fix.get("kind") != "track_break":
            raise ValueErrorMsg("Spyhop doesn't know how to fix that.")
        return json_ok(**self.rec.insert_track_break(str(fix.get("t0", "")), str(fix.get("t1", ""))))

    async def overlay_from_survey(self, request):
        """Draw another survey in the data folder as a map overlay."""
        b = await request.json()
        prefix = str(b.get("prefix") or "")
        try:
            name, gj = self.rec.survey_overlay(prefix)
        except ValueError as e:
            raise ValueErrorMsg(str(e))
        (self.rec.cfg.overlays_dir / name).write_text(json.dumps(gj), encoding="utf-8")
        self._broadcast_soon({"type": "overlays"})
        return json_ok(name=name, features=len(gj["features"]))

    async def overlay_delete(self, request):
        p = plain_file(self.rec.cfg.overlays_dir, request.match_info["name"])
        if p is not None:
            p.unlink()
        self._broadcast_soon({"type": "overlays"})
        return json_ok()

    def author_mw(self):
        """0.110 (code review H5): changes made through the phone/tablet port are a device's (its name in messages);
        the laptop's are store.LAPTOP, the default."""
        @web.middleware
        async def author(request, handler):
            d = self.sharing.device_of(request)
            if d is None:
                return await handler(request)
            tok = store.AUTHOR.set((f"device:{d['hash'][:16]}", str(d.get("name") or "another device")))
            try:
                return await handler(request)
            finally:
                store.AUTHOR.reset(tok)
        return author

    def build(self, viewer: bool = False) -> web.Application:
        """The app: full access (the laptop, on 127.0.0.1), or with viewer=True the view-only copy served to other
        devices when sharing is on (0.53; same handlers, behind sharing.gate, no start-up or clean-up of its own)."""
        mw = [timing, self.sharing.gate(), self.author_mw(), errors, no_cache] if viewer else [timing, local_only, errors, no_cache]
        app = web.Application(middlewares=mw, client_max_size=(1024 ** 2 if viewer else 1024 ** 3))     # survey packages with raw NMEA logs can be large
        app[VIEWER_KEY] = viewer
        r = app.router
        r.add_get("/", self.index)
        if viewer:
            r.add_get("/viewer/pin", self.sharing.pin_page)
            r.add_post("/viewer/pin", self.sharing.pin_post)
            r.add_get("/viewer/access", self.sharing.device_access)          # 0.70: trusted devices
            r.add_post("/viewer/request", self.sharing.device_request)
        r.add_get("/api/sharing", self.sharing_status)
        r.add_post("/api/sharing/disconnect", self.sharing_disconnect)
        r.add_post("/api/sharing/device", self.sharing_device)
        r.add_get("/ws", self.ws_handler)
        r.add_get("/api/bootstrap", self.bootstrap)
        r.add_get("/api/backup/info", self.backup_info)          # 0.86: pulled backups (sharing.BACKUP_ROUTES on the viewer port)
        r.add_get("/api/backup/pull", self.backup_pull)
        r.add_post("/api/tab/{tab}/add", self.tab_add)
        r.add_post("/api/sightings/resight", self.add_resight)
        r.add_post("/api/tab/{tab}/insert", self.tab_insert)
        r.add_post("/api/tab/{tab}/edit", self.tab_edit)
        r.add_post("/api/tab/{tab}/delete", self.tab_delete)
        r.add_get("/api/tab/{tab}/partner", self.tab_partner)
        r.add_post("/api/tab/{tab}/validate", self.tab_validate)       # 0.66: voice values checked       # 0.65: owned event / linking cells
        r.add_post("/api/tab/{tab}/undo", self.tab_undo)
        r.add_post("/api/tab/{tab}/redo", self.tab_redo)
        r.add_post("/api/toggle-effort", self.toggle_effort)
        r.add_post("/api/diagnostics", self.diagnostics)
        r.add_get("/api/diagnostics/{name}", self.diagnostics_file)
        r.add_get("/api/changelog", self.changelog)
        r.add_get("/api/guide", self.guide)
        r.add_get("/api/instruments/history", self.inst_history)
        r.add_post("/api/client-log", self.client_log)
        r.add_post("/api/qc", self.qc)
        r.add_post("/api/qc/fix", self.qc_fix)
        r.add_post("/api/update/check", self.update_check)
        r.add_post("/api/update/install", self.update_install)
        r.add_post("/api/update/restart", self.update_restart)
        r.add_post("/api/uninstall/plan", self.uninstall_plan)
        r.add_post("/api/uninstall/start", self.uninstall_start)
        r.add_post("/api/summary/pdf", self.summary_pdf)
        r.add_get("/api/reports", self.reports_list)
        r.add_post("/api/reports/run", self.report_run)
        r.add_post("/api/reports/save", self.report_save)
        r.add_post("/api/reports/delete", self.report_delete)
        r.add_post("/api/reports/export", self.report_export)
        r.add_post("/api/reports/batch", self.reports_batch)
        r.add_post("/api/survey/start", self.survey_start)
        r.add_post("/api/survey/end", self.survey_end)
        r.add_post("/api/survey/meta", self.survey_meta)
        r.add_post("/api/summary/save", self.save_summary)
        r.add_post("/api/survey/close", self.survey_close)
        r.add_post("/api/survey/open", self.survey_open)
        r.add_post("/api/survey/resume", self.survey_resume)
        r.add_post("/api/survey/clear", self.survey_clear)
        r.add_post("/api/survey/package/save", self.survey_package_save)
        r.add_post("/api/survey/package/open", self.survey_package_open)
        r.add_post("/api/pick-file", self.pick_file)
        r.add_post("/api/pick-folder", self.pick_folder)
        r.add_post("/api/save-as", self.save_as)
        r.add_get("/api/backups", self.backups_status)
        r.add_post("/api/backups/settings", self.backups_settings)
        r.add_post("/api/backups/drive-now", self.backups_drive_now)
        r.add_post("/api/backups/pull/{what}", self.backups_pull_action)
        r.add_post("/api/export", self.export)
        r.add_get("/api/download/{name}", self.download)
        r.add_post("/api/images/add", self.images_add)                 # 0.101
        r.add_post("/api/images/link", self.images_link)
        r.add_get("/api/images/{kind:file|thumb}/{name}", self.images_file)
        r.add_get("/api/images/status", self.images_status)
        r.add_get("/api/narwc/info", self.narwc_info)                # Template → NARWC (0.96; not for viewers: sharing.ALLOWED)
        r.add_get("/api/resights/combined", self.resights_combined)
        r.add_post("/api/settings", self.settings)
        r.add_post("/api/display", self.display)
        r.add_post("/api/config/reload", self.reload_config)
        r.add_post("/api/config/list", self.save_list)
        r.add_post("/api/config/shortcuts", self.save_shortcuts)
        r.add_post("/api/config/rules", self.save_rules)
        r.add_post("/api/config/checklists", self.save_checklists)        # 0.118
        r.add_post("/api/checklists/run", self.checklist_run)
        r.add_post("/api/checklists/tick", self.checklist_tick)
        r.add_post("/api/checklists/signoff", self.checklist_signoff)
        r.add_post("/api/checklists/refresh", self.checklist_refresh)      # 0.119
        r.add_post("/api/checklists/pass", self.checklist_pass)            # 0.119.1
        r.add_post("/api/checklists/delete", self.checklist_delete)        # 0.123
        r.add_post("/api/checklists/opened", self.checklists_opened)
        r.add_post("/api/config/tables", self.save_tables)          # 0.65: Template → Tables
        r.add_post("/api/config/own-lists", self.save_own_lists)    # 0.73: Template → Dropdowns → + New list
        r.add_post("/api/rules/test", self.test_rule)
        r.add_get("/api/templates", self.templates_list)
        r.add_get("/api/templates/status", self.templates_status)
        r.add_get("/api/templates/official", self.templates_official)
        r.add_post("/api/templates/check", self.templates_check)
        r.add_post("/api/templates/use", self.templates_use)
        r.add_post("/api/templates/backup", self.templates_backup)
        r.add_post("/api/templates/save", self.templates_save)
        r.add_get("/api/templates/file/{name}", self.templates_file)
        r.add_get("/api/templates/changes", self.templates_changes)
        r.add_post("/api/open", self.open)
        r.add_get("/api/nmea", self.nmea)
        r.add_post("/api/nmea/sources", self.nmea_sources)
        r.add_post("/api/nmea/map", self.nmea_map)
        r.add_get("/api/clock", self.clock_status)
        r.add_post("/api/clock/sync", self.clock_sync)
        r.add_get("/api/externals", self.externals)
        r.add_post("/api/nmea/log", self.nmea_log)
        r.add_get("/tiles/s/{i}/{z}/{x}/{y}", self.tile_online)
        r.add_get("/tiles/mb/{name}/{z}/{x}/{y}", self.tile_mb)
        r.add_get("/tiles/gl/{i}/style.json", self.gl_style)
        r.add_get("/tiles/gl/{i}/tilejson", self.gl_tilejson)
        r.add_get("/tiles/gl/{i}/t/{z}/{x}/{y}", self.gl_tile)
        r.add_get("/tiles/gl/{i}/glyphs/{fontstack}/{range}", self.gl_glyphs)
        r.add_get("/tiles/gl/{i}/sprite/{rest}", self.gl_sprite)
        r.add_get("/api/tiles", self.tiles_info)
        r.add_post("/api/tiles/prefetch", self.tiles_prefetch)
        r.add_post("/api/tiles/rescan", self.charts_rescan)
        r.add_post("/api/tiles/delete", self.charts_delete)
        r.add_get("/tiles/off/{name}/style.json", self.off_style)
        r.add_get("/tiles/off/{name}/t/{set}/{z}/{x}/{y}", self.off_tile)
        r.add_get("/tiles/off/{name}/glyphs/{fontstack}/{range}", self.off_glyphs)
        r.add_get("/overlays/{name}", self.overlay_get)
        r.add_post("/api/overlays", self.overlay_upload)
        r.add_delete("/api/overlays/{name}", self.overlay_delete)
        r.add_get("/api/ais", self.ais_vessels)
        r.add_get("/api/ais/local", self.ais_local)
        r.add_post("/api/nav/start", self.nav_start)
        # 0.64: voice recording (none of these are open to viewers)
        r.add_get("/api/voice/status", self.voice_status)
        r.add_get("/api/voice/level", self.voice_level)
        r.add_get("/api/voice/devices", self.voice_devices)
        r.add_post("/api/voice/start", self.voice_start)
        r.add_post("/api/voice/stop", self.voice_stop)
        r.add_post("/api/voice/restart", self.voice_restart)
        r.add_post("/api/voice/again", self.voice_again)
        r.add_post("/api/voice/switch", self.voice_switch)
        r.add_post("/api/voice/observer", self.voice_observer)
        r.add_post("/api/voice/make-row", self.voice_make_row)
        r.add_post("/api/voice/delete", self.voice_delete)
        r.add_post("/api/voice/test", self.voice_test)
        r.add_get("/api/voice/test-audio", self.voice_test_audio)
        r.add_get("/api/voice/around", self.voice_around)
        r.add_post("/api/voice/stt/install", self.stt_install)          # 0.66: speech to text
        r.add_post("/api/voice/stt/uninstall", self.stt_uninstall)
        r.add_post("/api/voice/stt/{what}", self.stt_model)
        r.add_post("/api/voice/transcribe", self.voice_transcribe)
        r.add_get("/api/voice/details", self.voice_details)
        r.add_post("/api/voice/leftover", self.voice_leftover)
        r.add_get("/api/voice/audio/{name}", self.voice_audio)
        r.add_get("/api/voice/audio/{kind:continuous}/{name}", self.voice_audio)
        r.add_post("/api/nav/stop", self.nav_stop)
        r.add_post("/api/nav/step", self.nav_step)
        r.add_get("/api/feeds", self.feeds_list)
        r.add_get("/api/feeds/data", self.feed_data)
        r.add_post("/api/feeds/add", self.feed_add)
        r.add_post("/api/feeds/update", self.feed_update)
        r.add_post("/api/feeds/delete", self.feed_delete)
        r.add_get("/api/radar/rainviewer", self.rainviewer_frames)
        r.add_get("/api/routes", self.routes_list)
        r.add_get("/api/routes/file", self.route_file)
        r.add_post("/api/routes/save", self.route_save)
        r.add_post("/api/routes/delete", self.route_delete)
        r.add_post("/api/overlays/survey", self.overlay_from_survey)
        r.add_static("/static/", WEB)
        if viewer:
            app[PERF_KEY] = self.perf
            return app
        app.on_startup.append(self.on_startup)
        app.on_shutdown.append(self.on_shutdown)
        app.on_cleanup.append(self.on_cleanup)
        return app
