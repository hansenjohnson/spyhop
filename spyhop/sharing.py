"""View-only sharing (0.53): other devices on the vessel's network follow Spyhop live in a browser.

The laptop keeps the full-access server on 127.0.0.1 (only it can reach that). When sharing is on, a second
listener on 0.0.0.0:<viewer_port> serves a *viewer* copy of the app (App.build(viewer=True)): the same
handlers and state, behind `gate`, which allows only the requests in ALLOWED (deny by default). A request is
a viewer request because of the listener (the aiohttp Application) it arrived on, never because of anything
the client sends. Viewers get the page, the data and the websocket, with private and machine details left
out (viewer_bootstrap, viewer_settings, viewer_message); a viewer never makes the laptop use the internet
(NO_NETWORK, read by tiles._download); messages a viewer sends on the websocket are ignored.

An optional PIN (setting viewer_pin, blank = none): the PIN page sets a cookie token; wrong PINs are slowed
down (per address).

0.70: trusted devices. A device asks for data entry (POST /viewer/request, with a name); the laptop approves it
(Settings → Sharing, or the prompt that appears) with an access level: view (view only), events (rows of the
template's own tables: Events, Drones, Casts, samples…) or full (every data table, waypoints, and running
the survey: start, end, details, effort, Error check fixes). The device keeps a random token in a cookie; the
laptop keeps only its SHA-256 (setting trusted_devices, never sent to devices). Settings, templates, inputs,
voice, sharing, survey files and folders stay the laptop's. Approving, changing or removing a device tells its
windows to reload.
"""
from __future__ import annotations

import asyncio
import contextvars
import hashlib
import html
import ipaddress
import logging
import secrets
import socket
import time

from aiohttp import web

log = logging.getLogger("spyhop.sharing")

# set while a viewer request is handled: map tiles come from the cache and MBTiles files only
NO_NETWORK: contextvars.ContextVar[bool] = contextvars.ContextVar("spyhop_no_network", default=False)

DEFAULT_PORT = 8766
COOKIE = "spyhop_view"

# (method, route) a viewer may use; routes as registered (aiohttp's canonical form). Everything else: 403.
ALLOWED = {
    ("GET", "/"), ("GET", "/ws"), ("GET", "/static"),
    ("GET", "/api/bootstrap"), ("GET", "/api/changelog"), ("GET", "/api/guide"),
    ("GET", "/api/instruments/history"), ("GET", "/api/reports"), ("GET", "/api/externals"), ("GET", "/api/ais/local"),
    ("GET", "/api/routes"), ("GET", "/api/routes/file"), ("GET", "/api/tiles"), ("GET", "/api/clock"),
    ("GET", "/overlays/{name}"),
    ("GET", "/tiles/s/{i}/{z}/{x}/{y}"), ("GET", "/tiles/mb/{name}/{z}/{x}/{y}"),
    ("GET", "/tiles/gl/{i}/style.json"), ("GET", "/tiles/gl/{i}/tilejson"), ("GET", "/tiles/gl/{i}/t/{z}/{x}/{y}"),
    ("GET", "/tiles/gl/{i}/glyphs/{fontstack}/{range}"), ("GET", "/tiles/gl/{i}/sprite/{rest}"),
    ("GET", "/tiles/off/{name}/style.json"), ("GET", "/tiles/off/{name}/t/{set}/{z}/{x}/{y}"),
    ("GET", "/tiles/off/{name}/glyphs/{fontstack}/{range}"),
    # read-only work: running a report, the Error check, testing a rule (nothing is saved or changed)
    ("POST", "/api/reports/run"), ("POST", "/api/qc"), ("POST", "/api/rules/test"),
    # 0.106: a phone's or tablet's page errors, and the changes it blocked, to the laptop's log
    ("POST", "/api/client-log"),
    # 0.101: the images and their thumbnails (read only)
    ("GET", "/api/images/{kind}/{name}"),
}
PIN_ROUTES = {("GET", "/viewer/pin"), ("POST", "/viewer/pin")}

# 0.70: trusted devices
DEVICE_COOKIE = "spyhop_device"
ACCESS = ("view", "events", "full")
DEVICE_ROUTES = {("GET", "/viewer/access"), ("POST", "/viewer/request")}
# a table's rows (for the tables the access allows)
TAB_ROUTES = {("POST", "/api/tab/{tab}/add"), ("POST", "/api/tab/{tab}/insert"), ("POST", "/api/tab/{tab}/edit"),
              ("POST", "/api/tab/{tab}/delete"), ("POST", "/api/tab/{tab}/undo"), ("POST", "/api/tab/{tab}/redo"),
              ("POST", "/api/tab/{tab}/validate"), ("GET", "/api/tab/{tab}/partner")}
# 0.86: backups pulled by a trusted device the laptop allows to (Settings → Backups), whatever its access
BACKUP_ROUTES = {("GET", "/api/backup/info"), ("GET", "/api/backup/pull")}
# 0.101: adding images and changing the row one shows (Full and Events access; the handler checks the row's table)
IMAGE_ROUTES = {("POST", "/api/images/add"), ("POST", "/api/images/link")}
# 0.118: checklists: devices with Events or Full access go through them too
CHECKLIST_ROUTES = {("POST", "/api/checklists/run"), ("POST", "/api/checklists/tick"), ("POST", "/api/checklists/signoff"),
                    ("POST", "/api/checklists/refresh"), ("POST", "/api/checklists/pass")}
# running the survey (full only)
FULL_ROUTES = {("POST", "/api/survey/start"), ("POST", "/api/survey/end"), ("POST", "/api/survey/meta"),
               ("POST", "/api/toggle-effort"), ("POST", "/api/qc/fix"),
               ("POST", "/api/checklists/delete")}          # 0.123: deleting a checklist's run: Full only


def tabs_for(access: str) -> list[str]:
    """The tables a device with this access may add rows to and edit."""
    from . import schema
    if access == "full":
        return [*schema.row_tabs(), "events", "marks", "images"]
    if access == "events":
        return [*schema.CUSTOM, "events", "images"]   # "events": new events go to Events; edits to their own rows
    return []


def allows(access: str, key: tuple, tab: str | None) -> bool:
    if key in ALLOWED:
        return True
    if key in TAB_ROUTES:
        return bool(tab) and tab in tabs_for(access)
    if key in IMAGE_ROUTES or key in CHECKLIST_ROUTES:
        return access in ("events", "full")
    return access == "full" and key in FULL_ROUTES


def allowed_list(access: str) -> list[str]:
    """What the page may ask for, as "METHOD path" (tables written out), for the client's own check."""
    out = {f"{m} {p}" for m, p in ALLOWED}
    for t in tabs_for(access):
        out |= {f"{m} {p.replace('{tab}', t)}" for m, p in TAB_ROUTES}
    if access in ("events", "full"):
        out |= {f"{m} {p}" for m, p in IMAGE_ROUTES | CHECKLIST_ROUTES}
    if access == "full":
        out |= {f"{m} {p}" for m, p in FULL_ROUTES}
    return sorted(out)


def token_hash(token: str) -> str:
    return hashlib.sha256(str(token or "").encode()).hexdigest()

# settings a viewer never gets (names, emails, inputs, web addresses, the PIN itself, this computer's folders)
PRIVATE_SETTINGS = {"last_meta", "nmea_sources", "template_url", "template_last", "template_author", "template_current",
                    "template_fingerprints", "template_added", "viewer_pin", "online_feeds", "clock_zone_last",
                    "last_version", "voice_device", "voice_on",
                    "voice_stt", "voice_model", "voice_stt_power", "voice_stt_min_pct", "trusted_devices",
                    "backup_drive", "backup_pull"}
PRIVATE_CONFIG = {"root", "data_dir", "default_data_dir", "current_dir", "rule_problems"}


def route_key(request) -> tuple[str, str | None]:
    route = request.match_info.route
    res = getattr(route, "resource", None)
    method = "GET" if request.method == "HEAD" else request.method
    return method, (res.canonical if res is not None else None)


def viewer_settings(s: dict) -> dict:
    return {k: v for k, v in (s or {}).items() if k not in PRIVATE_SETTINGS}


def viewer_bootstrap(data: dict, access: str = "view", device: dict | None = None) -> dict:
    """The bootstrap for a viewer: no private or machine details. 0.70: with its access (a trusted device's)."""
    out = dict(data)
    cfg = dict(out.get("config") or {})
    for k in PRIVATE_CONFIG:
        cfg.pop(k, None)
    cfg["settings"] = viewer_settings(cfg.get("settings"))
    out["config"] = cfg
    about = out.get("about") or {}
    out["about"] = {k: about.get(k) for k in ("spyhop", "spyhop_date")} | {"updated_from": ""}
    out["nmea"] = {"sources": [], "counts": {}, "errors": {}, "log": {}, "position_source": ""}
    out["notices"] = []
    out["resume_prompt"] = None
    out["surveys"] = [{k: s.get(k) for k in ("prefix", "sightings", "start_time", "end_time")} for s in out.get("surveys") or []]
    sv = out.get("survey")
    if sv:
        out["survey"] = {k: v for k, v in sv.items() if k not in ("data_dir", "template")}
    out["viewer"] = True
    out["access"] = access
    out["device"] = {"name": device.get("name", ""), "access": access, "backup": bool(device.get("backup"))} if device else None
    out["viewer_allowed"] = allowed_list(access)
    return out


def viewer_message(msg: dict) -> dict | None:
    """A websocket message as a viewer gets it (None: not sent to viewers)."""
    t = msg.get("type")
    if t in ("update", "prefetch", "sharing", "closing_laptop", "voice", "backups"):     # backups: 0.86, this computer's     # voice: 0.64, the laptop's recorder
        return None
    if t == "settings":
        return {**msg, "settings": viewer_settings(msg.get("settings"))}
    if t == "vessel" and "nmea" in msg:
        return {k: v for k, v in msg.items() if k not in ("nmea", "prefetch")}
    if t == "notice":
        return None
    return msg


def addresses() -> list[str]:
    """This computer's IPv4 addresses that other devices can use (not loopback or link-local)."""
    found: list[str] = []

    def add(a):
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            return
        if ip.version == 4 and not ip.is_loopback and not ip.is_link_local and not ip.is_unspecified and a not in found:
            found.append(a)
    try:
        import psutil  # type: ignore  # optional: every interface
        for addrs in psutil.net_if_addrs().values():
            for a in addrs:
                if a.family == socket.AF_INET:
                    add(a.address)
    except Exception:  # noqa: BLE001
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    for probe in ("10.255.255.255", "192.168.255.255", "172.31.255.255"):   # the address used for that network (nothing is sent)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 1))
                add(s.getsockname()[0])
        except OSError:
            pass
    return found


PIN_PAGE = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Spyhop — view only</title><style>
body{{font:16px system-ui,sans-serif;display:flex;align-items:center;justify-content:center;min-height:90vh;background:#eef1f4;margin:0}}
form{{background:#fff;padding:1.6em 2em;border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.12);max-width:20em}}
input{{font-size:1.4em;width:100%;box-sizing:border-box;padding:.3em;letter-spacing:.2em;margin:.6em 0}}
button{{font-size:1.1em;padding:.4em 1.2em;background:#0b5c8a;color:#fff;border:0;border-radius:5px}}
.err{{color:#a1271c}}</style></head><body><form method="post" action="/viewer/pin">
<h2>Spyhop</h2><p>View only. Type the PIN shown on the laptop under Settings → Sharing.</p>
{error}<input name="pin" type="password" inputmode="numeric" autocomplete="off" autofocus aria-label="PIN">
<button type="submit">Watch</button></form></body></html>"""


class Sharing:
    """The viewer listener and its state, owned by server.App."""

    def __init__(self, app_obj):
        self.owner = app_obj                   # server.App
        self.runner: web.AppRunner | None = None
        self.port: int | None = None
        self.error = ""
        self.viewers: dict = {}                # ws → {address, browser, since}
        self.tokens: set[str] = set()
        self.failures: dict[str, tuple[int, float]] = {}
        self.session_port: int | None = None   # --viewers PORT: on for this session
        self.pending: dict[str, dict] = {}     # 0.70: devices asking for data entry, by id

    # -- settings
    def settings(self) -> dict:
        s = self.owner.rec.cfg.settings
        return {"enabled": bool(s.get("sharing_enabled")) or self.session_port is not None,
                "port": self.session_port or int(s.get("viewer_port") or DEFAULT_PORT),
                "pin": str(s.get("viewer_pin") or "")}

    def status(self) -> dict:
        st = self.settings()
        return {"enabled": st["enabled"], "port": st["port"], "listening": self.runner is not None, "listening_port": self.port,
                "error": self.error, "pin_set": bool(st["pin"]), "session": self.session_port is not None,
                "addresses": [f"http://{a}:{self.port or st['port']}/" for a in addresses()],
                "viewers": [{"address": v["address"], "browser": v["browser"], "since": v["since"], "device": v.get("device", "")}
                            for v in self.viewers.values()],
                # 0.70: trusted devices (never their token hashes) and devices asking
                "devices": [{k: d.get(k, "") for k in ("id", "name", "access", "browser", "added", "seen")}
                            | {"online": self.online(d["hash"]), "backup": bool(d.get("backup"))}     # 0.86: may pull backups
                            for d in self.devices()],
                "pending": [{k: p.get(k, "") for k in ("id", "name", "browser", "address", "since", "purpose")} for p in self.pending.values()]}

    # -- the listener
    async def sync(self):
        """Open or close the viewer port to match the settings (no restart needed)."""
        st = self.settings()
        if st["enabled"] and self.runner is not None and self.port == st["port"]:
            return
        await self.stop()
        if not st["enabled"]:
            return
        app = self.owner.build(viewer=True)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "0.0.0.0", st["port"]).start()
        except OSError as e:
            await runner.cleanup()
            self.error = f"Port {st['port']} can't be used ({e.strerror or e}). Choose another port."
            log.warning("sharing: %s", self.error)
            return
        self.runner, self.port, self.error = runner, st["port"], ""
        log.info("sharing on: viewers can connect on port %s (%s)", self.port, ", ".join(addresses()) or "no network address")
        self.changed()

    async def stop(self):
        if self.runner is None:
            return
        await self.disconnect_all(rotate=False)
        runner, self.runner, self.port = self.runner, None, None
        await runner.cleanup()
        log.info("sharing off")
        self.changed()

    async def disconnect_all(self, rotate=True):
        if rotate:
            self.tokens.clear()            # with a PIN, viewers have to type it again
        for ws in list(self.viewers):
            try:
                await ws.close(code=4001, message=b"disconnected by the laptop")
            except Exception:  # noqa: BLE001
                pass
        self.viewers.clear()
        self.changed()

    def pin_changed(self):
        self.tokens.clear()

    def changed(self):
        """Tell the laptop's windows (not viewers) how many viewers there are."""
        self.owner._broadcast_soon({"type": "sharing", "sharing": self.status()})

    # -- 0.70: trusted devices
    def devices(self) -> list[dict]:
        return [d for d in self.owner.rec.cfg.settings.get("trusted_devices") or [] if isinstance(d, dict) and d.get("hash")]

    def _save_devices(self, devs: list[dict]):
        self.owner.rec.cfg.save_settings({"trusted_devices": devs})

    def device_of(self, request) -> dict | None:
        tok = request.cookies.get(DEVICE_COOKIE)
        if not tok:
            return None
        h = token_hash(tok)
        return next((d for d in self.devices() if d["hash"] == h), None)

    def access_of(self, request) -> str:
        d = self.device_of(request)
        return d.get("access") if d and d.get("access") in ACCESS else "view"

    def online(self, h: str) -> bool:
        return any(v.get("hash") == h for v in self.viewers.values())

    async def tell_device(self, h: str, msg: dict):
        """Send a message to a device's open windows (e.g. its access changed: they reload)."""
        import json as _json
        for ws, v in list(self.viewers.items()):
            if v.get("hash") == h:
                try:
                    await ws.send_str(_json.dumps(msg))
                except Exception:  # noqa: BLE001
                    pass

    async def device_action(self, action: str, did: str, access: str = "", name: str = "", backup: bool | None = None) -> dict:
        """The laptop: approve or deny a request; change a device's access or name; remove it. 0.86: backup, whether it
        may pull backups (a request made for backups is approved with it)."""
        given_access = access in ACCESS
        access = access if given_access else "view"
        name = " ".join(str(name or "").split())[:40]
        devs = self.devices()
        if action in ("approve", "deny"):
            p = self.pending.pop(did, None)
            if p is None:
                raise ValueError("That request is no longer waiting (the device may have asked again).")
            if action == "approve":
                devs = [d for d in devs if d["hash"] != p["hash"]]
                devs.append({"id": p["id"], "name": name or p["name"] or p["browser"], "access": access, "hash": p["hash"],
                             "browser": p["browser"], "added": time.strftime("%Y-%m-%d %H:%M"), "seen": time.strftime("%Y-%m-%d %H:%M"),
                             "backup": bool(backup) if backup is not None else p.get("purpose") == "backup"})
                self._save_devices(devs)
                log.info("device trusted: %s (%s), %s", name or p["name"], p["browser"], access)
            else:
                log.info("device request denied: %s (%s)", p["name"], p["address"])
            await self.tell_device(p["hash"], {"type": "access", "access": access if action == "approve" else "view",
                                               "denied": action == "deny"})
        else:
            d = next((x for x in devs if x["id"] == did), None)
            if d is None:
                raise ValueError("There's no such device.")
            if action == "remove":
                devs = [x for x in devs if x is not d]
                log.info("device removed: %s", d["name"])
                await self.tell_device(d["hash"], {"type": "access", "access": "view", "removed": True})
            elif action == "set":
                if name:
                    d["name"] = name
                if backup is not None:
                    if bool(d.get("backup")) != bool(backup):
                        await self.tell_device(d["hash"], {"type": "access", "access": d.get("access", "view")})    # its windows reload
                    d["backup"] = bool(backup)
                    log.info("device %s: backups %s", d["name"], "allowed" if backup else "not allowed")
                    if not given_access:
                        access = d.get("access", "view")
                if access != d.get("access"):
                    d["access"] = access
                    await self.tell_device(d["hash"], {"type": "access", "access": access})
                log.info("device %s: %s", d["name"], access)
            else:
                raise ValueError(f"Unknown action {action}.")
            self._save_devices(devs)
        self.changed()
        return self.status()

    async def device_request(self, request):
        """A device asks the laptop for data entry (after the PIN, when there is one)."""
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        tok = request.cookies.get(DEVICE_COOKIE) or secrets.token_urlsafe(24)
        h = token_hash(tok)
        name = " ".join(str(body.get("name") or "").split())[:40]
        d = next((x for x in self.devices() if x["hash"] == h), None)
        if d is None:
            for k in [k for k, p in self.pending.items() if p["hash"] == h]:
                self.pending.pop(k)
            if len(self.pending) >= 10:
                return web.json_response({"ok": False, "error": "Too many devices are waiting: ask at the laptop."}, status=429)
            pid = secrets.token_hex(4)
            self.pending[pid] = {"id": pid, "hash": h, "name": name, "address": request.remote or "?",
                                 "purpose": "backup" if body.get("purpose") == "backup" else "",
                                 "browser": browser_name(request.headers.get("User-Agent", "")), "since": time.strftime("%H:%M:%S")}
            log.info("device asks for data entry: %s (%s, %s)", name or "?", self.pending[pid]["browser"], request.remote)
            self.changed()
        resp = web.json_response({"ok": True, "pending": d is None, "access": d["access"] if d else "view"})
        resp.set_cookie(DEVICE_COOKIE, tok, httponly=True, samesite="Lax", max_age=365 * 86400)
        return resp

    async def device_access(self, request):
        d = self.device_of(request)
        tok = request.cookies.get(DEVICE_COOKIE)
        waiting = bool(tok) and any(p["hash"] == token_hash(tok) for p in self.pending.values())
        return web.json_response({"ok": True, "access": d["access"] if d else "view", "name": d["name"] if d else "",
                                  "trusted": d is not None, "pending": waiting, "backup": bool(d and d.get("backup"))})

    # -- the websocket
    def add_viewer(self, ws, request):
        d = self.device_of(request)
        self.viewers[ws] = {"address": request.remote or "?", "browser": browser_name(request.headers.get("User-Agent", "")),
                            "since": time.strftime("%H:%M:%S"), "device": d["name"] if d else "",
                            # its token's hash, trusted or still waiting (so an approval reaches it)
                            "hash": token_hash(request.cookies[DEVICE_COOKIE]) if request.cookies.get(DEVICE_COOKIE) else ""}
        if d:                                  # last seen
            devs = self.devices()
            for x in devs:
                if x["hash"] == d["hash"]:
                    x["seen"] = time.strftime("%Y-%m-%d %H:%M")
            self._save_devices(devs)
        log.info("viewer connected: %s (%s); %d watching", self.viewers[ws]["address"], self.viewers[ws]["browser"], len(self.viewers))
        self.changed()

    def remove_viewer(self, ws):
        v = self.viewers.pop(ws, None)
        if v:
            log.info("viewer left: %s; %d watching", v["address"], len(self.viewers))
            self.changed()

    # -- the gate (middleware of the viewer app)
    def gate(self):
        @web.middleware
        async def gate(request, handler):
            key = route_key(request)
            pin = self.settings()["pin"]
            if key in PIN_ROUTES:
                return await handler(request)
            device = self.device_of(request)              # 0.70: a trusted device needs no PIN
            if pin and device is None and request.cookies.get(COOKIE) not in self.tokens:
                if key == ("GET", "/"):
                    raise web.HTTPFound("/viewer/pin")
                return web.json_response({"ok": False, "error": "View only: type the PIN first.", "pin": True}, status=401)
            if key in DEVICE_ROUTES:
                return await handler(request)
            if key in BACKUP_ROUTES:                    # 0.86: only a device allowed to pull backups
                if not (device and device.get("backup")):
                    return web.json_response({"ok": False, "error": "This device isn't allowed to pull backups: allow it on the laptop, "
                                              "in Settings → Backups (or Settings → Sharing).", "viewer": True}, status=403)
                return await handler(request)
            access = device.get("access") if device and device.get("access") in ACCESS else "view"
            if not allows(access, key, request.match_info.get("tab")):
                log.info("viewer request refused: %s %s (%s)", request.method, key[1] or request.path, access)
                msg = ("View only: this can only be done on the laptop running Spyhop." if access == "view" else
                       f"{device.get('name') or 'This device'} has Events access: it adds and edits rows of the template's tables "
                       "(Events, Drones…) only. Its access is changed in Settings → Sharing on the laptop." if access == "events" else
                       f"{device.get('name') or 'This device'} has Full access, which covers the data and the survey: settings, templates, "
                       "inputs, voice and survey files are changed on the laptop running Spyhop.")
                return web.json_response({"ok": False, "error": msg, "viewer": True}, status=403)
            if key not in ALLOWED:
                log.info("device %s: %s %s", device.get("name"), request.method, request.path)
            tok = NO_NETWORK.set(True)
            try:
                return await handler(request)
            finally:
                NO_NETWORK.reset(tok)
        return gate

    async def pin_page(self, request):
        if not self.settings()["pin"]:
            raise web.HTTPFound("/")
        return web.Response(text=PIN_PAGE.format(error=""), content_type="text/html")

    _wait = staticmethod(asyncio.sleep)     # (tests replace it)
    LOCK_AFTER = 10          # 0.110: wrong PINs from one address before it's locked out
    LOCK_S = 15 * 60         # for this long
    FORGET_S = 60 * 60       # wrong PINs older than this are forgotten

    def prune_failures(self, now: float | None = None):
        """0.110 (code review H4): forget addresses whose last wrong PIN is old (the dict grew for ever)."""
        now = time.time() if now is None else now
        for who, (n, t) in list(self.failures.items()):
            if now - t > max(self.FORGET_S, self.LOCK_S):
                del self.failures[who]

    async def pin_post(self, request):
        pin = self.settings()["pin"]
        if not pin:
            raise web.HTTPFound("/")
        who = request.remote or "?"
        now = time.time()
        self.prune_failures(now)
        n, last = self.failures.get(who, (0, 0.0))
        if n >= self.LOCK_AFTER:
            if now - last < self.LOCK_S:                 # 0.110 (code review H4): locked out for a while
                left = max(1, round((self.LOCK_S - (now - last)) / 60))
                log.warning("viewer PIN: %s is locked out (%d wrong PINs)", who, n)
                return web.Response(text=PIN_PAGE.format(
                    error=f'<p class="err">Too many wrong PINs from this device. Try again in {left} minute{"s" if left != 1 else ""}.</p>'),
                    content_type="text/html", status=429)
            n = 0                                        # the lockout has passed: start again
        # 0.110 (code review H4): counted before waiting, so guesses sent at the same time each wait longer
        self.failures[who] = (n + 1, now)
        form = await request.post()
        given = str(form.get("pin", "")).strip()
        if n:
            await self._wait(min(2 ** (n - 1), 30))             # slower after each wrong PIN
        if not secrets.compare_digest(given, pin):
            log.info("viewer PIN wrong from %s (%d)", who, n + 1)
            return web.Response(text=PIN_PAGE.format(error='<p class="err">That PIN isn’t right.</p>'),
                                content_type="text/html", status=401)
        self.failures.pop(who, None)
        token = secrets.token_urlsafe(24)
        self.tokens.add(token)
        resp = web.HTTPFound("/")
        resp.set_cookie(COOKIE, token, httponly=True, samesite="Lax", max_age=30 * 86400)
        raise resp


def browser_name(ua: str) -> str:
    u = ua or ""
    if u.startswith("Spyhop/"):                 # 0.86: another Spyhop pulling backups
        return "Spyhop " + u.split("/", 1)[1].split()[0]
    dev = ("iPhone" if "iPhone" in u else "iPad" if "iPad" in u else "Android" if "Android" in u
           else "Mac" if "Macintosh" in u else "Windows" if "Windows" in u else "Linux" if "Linux" in u else "")
    br = ("Edge" if "Edg/" in u else "Chrome" if "Chrome/" in u or "CriOS" in u else "Firefox" if "Firefox/" in u
          else "Safari" if "Safari/" in u else "browser")
    return f"{br} on {dev}" if dev else br


def escape(s) -> str:
    return html.escape(str(s))
