"""Backups (0.86): Settings → Backups.

1. To a drive: while a survey is open, a copy of it (a survey package, <survey>.spyhop-survey.zip, the same file as
   Survey → Current → Save Survey Package…, which opens with Open Survey Package…) is saved every so many minutes to
   a folder of this computer's choosing, normally on an external drive or a USB stick, keeping the latest few. A copy
   is also made when the survey ends. Nothing is saved when nothing has changed since the last copy.

2. Pulled by other devices: a trusted device (Settings → Sharing) that the laptop allows to pull backups gets the
   open survey's package from the viewer port: GET /api/backup/info (what there is, and a stamp that changes when the
   survey's files do) and GET /api/backup/pull (the package). It may be:
   - another computer running Spyhop (Settings → Backups → Pull backups from another Spyhop): it connects once as a
     trusted device (asking the laptop, which approves it), then pulls every so many minutes, or when asked, into a
     folder of its own, keeping the latest few;
   - a browser (a laptop or tablet on the bridge, Settings → Backups there): Download a backup, or (Chrome and Edge)
     save one to a folder every so many minutes while the page is open.

The settings are this computer's own (never in a template): backup_drive {on, folder, every_min, keep, audio} and
backup_pull {address, token, folder, every_min (0: only when asked), keep, audio}. The pull token is the device
cookie the laptop gave this computer (it keeps only its hash).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger("spyhop.backups")

EXT = ".spyhop-survey.zip"
DRIVE_DEFAULT = {"on": False, "folder": "", "every_min": 15, "keep": 20, "audio": True, "images": True}
PULL_DEFAULT = {"address": "", "token": "", "name": "", "folder": "", "every_min": 30, "keep": 20, "audio": True, "images": True}
EVERY = (0, 5, 10, 15, 30, 60, 120)          # minutes (0: only when asked; drive backups: not 0)
DEVICE_COOKIE = "spyhop_device"


def clean_drive(d) -> dict:
    d = d if isinstance(d, dict) else {}
    out = dict(DRIVE_DEFAULT)
    out["on"] = bool(d.get("on"))
    out["folder"] = str(d.get("folder") or "").strip()
    out["every_min"] = _every(d.get("every_min"), DRIVE_DEFAULT["every_min"], zero=False)
    out["keep"] = _keep(d.get("keep"))
    out["audio"] = d.get("audio") is not False
    out["images"] = d.get("images") is not False      # 0.101
    return out


def clean_pull(d) -> dict:
    d = d if isinstance(d, dict) else {}
    out = dict(PULL_DEFAULT)
    addr = str(d.get("address") or "").strip().rstrip("/")
    if addr and not re.match(r"^https?://", addr, re.I):
        addr = "http://" + addr
    out["address"] = addr
    out["token"] = str(d.get("token") or "")[:100]
    out["name"] = " ".join(str(d.get("name") or "").split())[:40]
    out["folder"] = str(d.get("folder") or "").strip()
    out["every_min"] = _every(d.get("every_min"), PULL_DEFAULT["every_min"], zero=True)
    out["keep"] = _keep(d.get("keep"))
    out["audio"] = d.get("audio") is not False
    out["images"] = d.get("images") is not False      # 0.101
    return out


def _every(v, default, zero: bool) -> int:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return default
    return n if n in EVERY and (n or zero) else default


def _keep(v) -> int:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return 20
    return max(1, min(500, n))


def stamp_name(prefix: str, when: datetime | None = None) -> str:
    return f"{prefix}_{(when or datetime.now()).strftime('%Y%m%d-%H%M%S')}{EXT}"


def prune(folder: Path, prefix: str, keep: int) -> list[str]:
    """Remove all but the newest `keep` backups of a survey in a folder (only files this module names)."""
    pat = re.compile(rf"^{re.escape(prefix)}_\d{{8}}-\d{{6}}{re.escape(EXT)}$")
    mine = sorted((p for p in folder.iterdir() if p.is_file() and pat.match(p.name)), key=lambda p: p.name)
    gone = []
    for p in mine[:-keep] if keep < len(mine) else []:
        try:
            p.unlink()
            gone.append(p.name)
        except OSError:
            pass
    return gone


def check_folder(folder: str) -> Path:
    if not folder:
        raise ValueError("Choose the folder to save the backups in.")
    p = Path(folder).expanduser()
    if not p.is_dir():
        raise ValueError(f"There's no folder {p}: is the drive plugged in?")
    if not os.access(p, os.W_OK):
        raise ValueError(f"Spyhop can't write to {p}.")
    return p


class Backups:
    def __init__(self, app):
        self.app = app
        self.rec = app.rec
        self.drive_state = {"last": "", "last_file": "", "error": "", "busy": False, "stamp": None, "survey": ""}
        self.pull_state = {"last": "", "last_file": "", "error": "", "busy": False, "checked": "", "stamp": None,
                           "survey": "", "trusted": None, "pending": None, "backup": None}
        self._drive_due = 0.0
        self._pull_due = 0.0
        self.pulls: dict[str, str] = {}          # device id → when it last pulled (the laptop's side)
        self._was_active = False

    # -- settings
    def drive(self) -> dict:
        return clean_drive(self.rec.cfg.settings.get("backup_drive"))

    def pull(self) -> dict:
        return clean_pull(self.rec.cfg.settings.get("backup_pull"))

    def status(self) -> dict:
        p = self.pull()
        return {"drive": {**self.drive(), **self.drive_state},
                "pull": {**{k: v for k, v in p.items() if k != "token"}, "connected": bool(p["token"]), **self.pull_state},
                "pulls": self.pulls, "every": list(EVERY)}

    def emit(self):
        self.app._broadcast_soon({"type": "backups", "backups": self.status()})

    # -- the survey's stamp: changes whenever one of its files does
    def survey_stamp(self) -> str | None:
        sv = self.rec.survey
        if sv is None:
            return None
        try:
            files = self.rec._package_files(sv["prefix"], False)
        except OSError:
            return None
        m = max((f.stat().st_mtime_ns for f in files), default=0)
        return f"{sv['prefix']}:{len(files)}:{m}"

    def snapshot(self, audio: bool = True, images: bool = True) -> dict:
        """0.108: what the backup will hold, taken now (on the event loop); package() writes it in a worker."""
        return self.rec.package_snapshot(False, audio=audio, name=stamp_name(self.rec.survey["prefix"]), images=images)

    def package(self, snap: dict) -> Path:
        """A fresh package of the open survey from snapshot(), in the export staging folder (the caller moves or sends
        it). Raises ValueError if it fails its check."""
        return self.rec.write_package(snap)

    # -- 1. to a drive
    async def backup_to_drive(self, why: str = "") -> dict:
        d = self.drive()
        st = self.drive_state
        if st["busy"]:
            raise ValueError("A backup is being saved already.")
        if self.rec.survey is None:
            raise ValueError("No survey is open: there's nothing to back up.")
        st["busy"] = True
        self.emit()
        loop = asyncio.get_running_loop()
        try:
            folder = check_folder(d["folder"])
            stamp = self.survey_stamp()
            snap = self.snapshot(d["audio"], d.get("images", True))

            def work():
                src = self.package(snap)
                dest = folder / src.name
                tmp = dest.with_name(dest.name + ".part")
                import shutil
                shutil.copyfile(src, tmp)
                os.replace(tmp, dest)
                src.unlink(missing_ok=True)
                prune(folder, self.rec.survey["prefix"], d["keep"])
                return dest
            dest = await loop.run_in_executor(None, work)
            st.update(last=datetime.now().astimezone().isoformat(timespec="seconds"), last_file=str(dest), error="",
                      stamp=stamp, survey=self.rec.survey["prefix"])
            log.info("backup saved%s: %s", f" ({why})" if why else "", dest)
            return {"path": str(dest)}
        except (ValueError, OSError) as e:
            msg = str(e) if isinstance(e, ValueError) else f"The backup couldn't be saved: {e}"
            if msg != st["error"]:
                self.app._broadcast_soon({"type": "notice", "level": "warn", "text": f"Backup to the drive: {msg}"})
            st["error"] = msg
            log.warning("backup to the drive failed: %s", msg)
            raise ValueError(msg) from None
        finally:
            st["busy"] = False
            self.emit()

    # -- 2. pulled by others (the laptop's side): what there is, and the package
    def info(self) -> dict:
        sv = self.rec.survey
        if sv is None:
            return {"survey": "", "stamp": None}
        return {"survey": sv["prefix"], "name": sv.get("name") or sv["prefix"], "active": self.rec.survey_active(),
                "stamp": self.survey_stamp()}

    def pulled(self, device: dict | None):
        if device:
            self.pulls[device.get("id", "")] = datetime.now().astimezone().isoformat(timespec="seconds")
            self.app.sharing.changed()

    # -- 2. pulling from another Spyhop (this computer's side)
    def _cookies(self, p: dict) -> dict:
        return {DEVICE_COOKIE: p["token"]} if p["token"] else {}

    async def connect(self, address: str, name: str, pin: str = "") -> dict:
        """Ask the other Spyhop to trust this computer for backups (it approves in Settings → Sharing)."""
        import aiohttp
        p = clean_pull({**self.pull(), "address": address, "name": name})
        if not p["address"]:
            raise ValueError("Type the other Spyhop's address, as its Settings → Sharing shows it (e.g. http://192.168.1.20:8766).")
        jar = aiohttp.CookieJar(unsafe=True)
        timeout = aiohttp.ClientTimeout(total=20)
        try:
            async with aiohttp.ClientSession(cookie_jar=jar, timeout=timeout, headers=_ua()) as s:
                if pin:
                    async with s.post(p["address"] + "/viewer/pin", data={"pin": pin}, allow_redirects=False) as r:
                        if r.status == 401:
                            raise ValueError("That PIN isn't right.")
                async with s.post(p["address"] + "/viewer/request", json={"name": p["name"] or "Spyhop backups", "purpose": "backup"},
                                  cookies=self._cookies(p)) as r:
                    d = await r.json(content_type=None)
                    if r.status == 401 or d.get("pin"):
                        raise ValueError("The other Spyhop has a PIN: type it here too.")
                    if not d.get("ok"):
                        raise ValueError(d.get("error") or f"The other Spyhop answered with error {r.status}.")
                    tok = next((c.value for c in jar if c.key == DEVICE_COOKIE), "") or p["token"]
        except aiohttp.ClientError as e:
            raise ValueError(f"Couldn't reach {p['address']}: is sharing on there, and is this computer on the same network? ({e})") from None
        except asyncio.TimeoutError:
            raise ValueError(f"{p['address']} didn't answer.") from None
        p["token"] = tok
        self.rec.cfg.save_settings({"backup_pull": p})
        self.pull_state.update(pending=bool(d.get("pending")), trusted=not d.get("pending"), error="")
        self.emit()
        return self.status()

    async def _get(self, path: str, p: dict, raw: bool = False):
        import aiohttp
        timeout = aiohttp.ClientTimeout(total=600 if raw else 20)
        async with aiohttp.ClientSession(timeout=timeout, headers=_ua()) as s:
            async with s.get(p["address"] + path, cookies=self._cookies(p)) as r:
                if raw and r.status == 200:
                    return await r.read()
                d = await r.json(content_type=None)
                if not d.get("ok"):
                    raise ValueError(d.get("error") or f"error {r.status}")
                return d

    async def check_access(self) -> dict:
        p = self.pull()
        if not p["address"] or not p["token"]:
            return self.status()
        try:
            d = await self._get("/viewer/access", p)
            self.pull_state.update(trusted=bool(d.get("trusted")), pending=bool(d.get("pending")), backup=bool(d.get("backup")), error="")
        except Exception as e:  # noqa: BLE001
            self.pull_state["error"] = _net_error(e, p)
        self.emit()
        return self.status()

    async def pull_now(self, force: bool = False) -> dict:
        p = self.pull()
        st = self.pull_state
        if st["busy"]:
            raise ValueError("A backup is being pulled already.")
        if not p["address"] or not p["token"]:
            raise ValueError("Connect to the other Spyhop first.")
        st["busy"] = True
        self.emit()
        try:
            folder = check_folder(p["folder"])
            info = await self._get("/api/backup/info", p)
            st["checked"] = datetime.now().astimezone().isoformat(timespec="seconds")
            if not info.get("survey"):
                st.update(error="", survey="")
                return {"skipped": "No survey is open on the other Spyhop."}
            if not force and info.get("stamp") and info.get("stamp") == st.get("stamp"):
                st["error"] = ""
                return {"skipped": "Nothing has changed since the last backup."}
            data = await self._get(f"/api/backup/pull?audio={'1' if p['audio'] else '0'}&images={'1' if p.get('images', True) else '0'}", p, raw=True)
            if not isinstance(data, (bytes, bytearray)) or not data.startswith(b"PK"):
                raise ValueError("The other Spyhop didn't send a backup.")
            prefix = re.sub(r"[^\w.-]", "_", info["survey"])
            sub = folder / prefix
            sub.mkdir(exist_ok=True)
            dest = sub / stamp_name(prefix)
            tmp = dest.with_name(dest.name + ".part")
            tmp.write_bytes(data)
            os.replace(tmp, dest)
            prune(sub, prefix, p["keep"])
            st.update(last=st["checked"], last_file=str(dest), error="", stamp=info.get("stamp"), survey=info["survey"],
                      trusted=True, backup=True)
            log.info("backup pulled: %s (%d bytes)", dest, len(data))
            return {"path": str(dest)}
        except Exception as e:  # noqa: BLE001
            msg = _net_error(e, p)
            st["error"] = msg
            log.warning("backup pull failed: %s", msg)
            raise ValueError(msg) from None
        finally:
            st["busy"] = False
            self.emit()

    def disconnect(self):
        p = self.pull()
        self.rec.cfg.save_settings({"backup_pull": {**p, "token": ""}})
        self.pull_state.update(trusted=None, pending=None, backup=None, stamp=None, error="")
        self.emit()

    # -- the loop: drive backups while a survey is active (and one at its end); pulls on their schedule
    async def watch(self):
        while True:
            await asyncio.sleep(15)
            try:
                await self.tick()
            except Exception as e:  # noqa: BLE001
                log.warning("backups: %s", e)

    async def tick(self):
        now = time.time()
        d = self.drive()
        active = self.rec.survey_active()
        if d["on"] and d["folder"] and self.rec.survey is not None and not self.drive_state["busy"]:
            ended_now = self._was_active and not active
            if (active and now >= self._drive_due) or ended_now:
                if self.survey_stamp() != self.drive_state.get("stamp"):
                    try:
                        await self.backup_to_drive("the survey ended" if ended_now else "")
                    except ValueError:
                        pass
                self._drive_due = now + d["every_min"] * 60
        self._was_active = active
        p = self.pull()
        if p["address"] and p["token"] and p["every_min"] and p["folder"] and now >= self._pull_due and not self.pull_state["busy"]:
            self._pull_due = now + p["every_min"] * 60
            try:
                await self.pull_now()
            except ValueError:
                pass


def _ua() -> dict:
    from . import __version__
    return {"User-Agent": f"Spyhop/{__version__} (backups)"}


def _net_error(e, p) -> str:
    import aiohttp
    if isinstance(e, ValueError):
        return str(e)
    if isinstance(e, asyncio.TimeoutError):
        return f"{p['address']} didn't answer in time."
    if isinstance(e, aiohttp.ClientError):
        return f"Couldn't reach {p['address']} ({e}). Is the laptop on, with sharing on?"
    if isinstance(e, OSError):
        return f"The backup couldn't be saved: {e}"
    return str(e)
