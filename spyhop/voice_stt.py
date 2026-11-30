"""Offline speech to text (0.66), the parts in the main process: installing the engine (faster-whisper,
from requirements-voice.lock, only when someone presses Install), downloading Whisper models into
<Spyhop folder>/models, and running jobs in one worker process (stt_worker.py) so nothing else waits.

Nothing here is installed or downloaded by default; each needs the internet once (at the dock).
Tests: SPYHOP_FAKE_STT=<json> makes the engine "installed" and the worker return canned text;
SPYHOP_HF_BASE points model downloads at another server.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import hashlib
import importlib.metadata
import importlib.util
import json
import logging
import multiprocessing
import os
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, stt_worker

log = logging.getLogger("spyhop.voice")

PROGRAM_DIR = Path(__file__).resolve().parent.parent
LOCK = PROGRAM_DIR / "requirements-voice.lock"
HF_BASE = os.environ.get("SPYHOP_HF_BASE", "https://huggingface.co").rstrip("/")
FAKE = os.environ.get("SPYHOP_FAKE_STT", "")
MODEL_FILE = "spyhop-model.json"

# The Whisper models offered (English-only CTranslate2 conversions by SYSTRAN, MIT licence). Sizes in MB.
MODELS = [
    {"key": "tiny.en", "repo": "Systran/faster-whisper-tiny.en", "mb": 75, "label": "Tiny",
     "note": "Fastest and smallest, least accurate. For slow or old computers."},
    {"key": "base.en", "repo": "Systran/faster-whisper-base.en", "mb": 145, "label": "Base",
     "note": "Fast and small, for slower or older computers. Less accurate than Small."},
    {"key": "distil-small.en", "repo": "Systran/faster-distil-whisper-small.en", "mb": 335, "label": "Distil small",
     "note": "Nearly as accurate as Small, about twice as fast."},
    {"key": "small.en", "repo": "Systran/faster-whisper-small.en", "mb": 485, "label": "Small",
     "note": "The recommended model, if there's room: much more accurate than Base, also in wind and engine noise. A few seconds for a 30 s clip on a recent laptop."},
    {"key": "medium.en", "repo": "Systran/faster-whisper-medium.en", "mb": 1530, "label": "Medium",
     "note": "Most accurate; slow unless the computer is fast."},
]
MODEL_KEYS = [m["key"] for m in MODELS]
SKIP_FILES = {"README.md", ".gitattributes"}


def model_info(key: str) -> dict | None:
    return next((m for m in MODELS if m["key"] == key), None)


def lock_packages() -> list[tuple[str, str]]:
    """(name, version) of every package in requirements-voice.lock (all markers)."""
    out = []
    try:
        for line in LOCK.read_text(encoding="utf-8").splitlines():
            if line and line[0].isalpha() and "==" in line:
                name, ver = line.split(";")[0].split("\\")[0].strip().split("==")
                out.append((name.strip(), ver.strip()))
    except OSError:
        pass
    return out


def main_packages() -> set[str]:
    p = PROGRAM_DIR / "requirements.lock"
    try:
        return {line.split("==")[0].strip().lower() for line in p.read_text(encoding="utf-8").splitlines()
                if line and line[0].isalpha() and "==" in line}
    except OSError:
        return set()


def _norm(n: str) -> str:
    return n.lower().replace("_", "-")


class SpeechToText:
    def __init__(self, root: Path, on_change):
        self.root = Path(root)
        self.on_change = on_change              # called (from any thread) when something here changes
        self.models_dir = self.root / "models"
        self.busy = ""                           # "install" | "uninstall" | ""
        self.log: list[str] = []
        self.error = ""
        self.downloads: dict[str, dict] = {}     # key → {done, total, error, cancel}
        self._pool = None
        self._lock = threading.Lock()
        self.speed: dict[str, dict] = {}

    # -- the engine ---------------------------------------------------------------------
    def installed(self) -> bool:
        if FAKE:
            return True
        importlib.invalidate_caches()
        return all(importlib.util.find_spec(m) is not None for m in ("faster_whisper", "ctranslate2", "soundfile"))

    def installed_version(self) -> str:
        if FAKE:
            return "fake"
        try:
            return importlib.metadata.version("faster-whisper")
        except importlib.metadata.PackageNotFoundError:
            return ""

    def wanted_version(self) -> str:
        return next((v for n, v in lock_packages() if _norm(n) == "faster-whisper"), "")

    def engine(self) -> dict:
        inst = self.installed()
        ver = self.installed_version() if inst else ""
        want = self.wanted_version()
        return {"installed": inst, "version": ver, "wanted": want,
                "outdated": bool(inst and want and ver and ver != want and not FAKE),
                "busy": self.busy, "log": self.log[-12:], "error": self.error,
                "python": ".".join(map(str, sys.version_info[:2])), "fake": bool(FAKE)}

    async def install(self) -> dict:
        """pip install the pinned packages into this Python (Spyhop's .venv). --no-deps: the lock lists every
        package (faster-whisper's onnxruntime is left out on purpose)."""
        if self.busy:
            raise RuntimeError("Already busy: wait for it to finish.")
        if not LOCK.exists():
            raise RuntimeError("requirements-voice.lock is missing from Spyhop's folder: reinstall Spyhop.")
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--no-deps",
               "--only-binary=:all:", "-r", str(LOCK)]
        ok = await self._run(cmd, "install")
        if ok and not self.installed():
            self.error = "The packages were installed but can't be loaded. Restart Spyhop and try again."
            ok = False
        self._restart_pool()
        return {"ok": ok, "engine": self.engine()}

    async def uninstall(self) -> dict:
        if self.busy:
            raise RuntimeError("Already busy: wait for it to finish.")
        keep = main_packages() | {"pip", "setuptools"}
        names = [n for n, _ in lock_packages() if _norm(n) not in {_norm(k) for k in keep}]
        names = list(dict.fromkeys(names))
        self._restart_pool(stop_only=True)
        ok = await self._run([sys.executable, "-m", "pip", "uninstall", "-y", *names], "uninstall")
        return {"ok": ok, "engine": self.engine()}

    async def _run(self, cmd, what) -> bool:
        self.busy, self.error, self.log = what, "", [f"Running: pip {' '.join(cmd[3:7])} …"]
        self.on_change()
        try:
            p = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            last = 0.0
            while True:
                line = await p.stdout.readline()
                if not line:
                    break
                s = line.decode("utf-8", "replace").rstrip()
                if s:
                    self.log.append(s[:300])
                    self.log = self.log[-60:]
                    if time.time() - last > 0.5:
                        last = time.time()
                        self.on_change()
            code = await p.wait()
            if code:
                tail = " ".join(x for x in self.log[-4:] if "ERROR" in x or "error" in x) or self.log[-1]
                self.error = (f"pip stopped with an error ({tail[:300]}). Check the internet connection. If it says no "
                              f"matching distribution, offline speech to text isn't available for Python "
                              f"{sys.version_info[0]}.{sys.version_info[1]} on this computer.")
            else:
                self.log.append("Done.")
            return code == 0
        except OSError as e:
            self.error = f"Couldn't run pip: {e}"
            return False
        finally:
            self.busy = ""
            self.on_change()

    # -- models ---------------------------------------------------------------------------
    def model_dir(self, key: str) -> Path:
        return self.models_dir / key

    def has_model(self, key: str) -> bool:
        return (self.model_dir(key) / MODEL_FILE).exists()

    def models(self) -> list[dict]:
        out = []
        for m in MODELS:
            d = self.downloads.get(m["key"])
            info = {}
            try:
                info = json.loads((self.model_dir(m["key"]) / MODEL_FILE).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            out.append({**m, "downloaded": self.has_model(m["key"]),
                        "bytes": info.get("bytes"), "speed": info.get("speed") or self.speed.get(m["key"]),
                        "downloading": None if not d else {k: d[k] for k in ("done", "total", "error")}})
        return out

    def download(self, key: str):
        """Fetch a model's files (in a thread) into models/<key>.partial, then move it into place."""
        m = model_info(key)
        if not m:
            raise RuntimeError("Unknown model.")
        if key in self.downloads and not self.downloads[key].get("error"):
            return
        self.downloads[key] = {"done": 0, "total": m["mb"] * 1024 * 1024, "error": "", "cancel": False}
        threading.Thread(target=self._download, args=(m,), daemon=True, name=f"model-{key}").start()
        self.on_change()

    def cancel(self, key: str):
        d = self.downloads.get(key)
        if d:
            d["cancel"] = True
            if d.get("error"):
                self.downloads.pop(key, None)
                self.on_change()

    def _download(self, m):
        key, d = m["key"], self.downloads[m["key"]]
        part = self.models_dir / f"{key}.partial"
        try:
            listing = json.loads(self._get(f"{HF_BASE}/api/models/{m['repo']}/tree/main"))
            files = [f for f in listing if f.get("type") == "file" and f["path"] not in SKIP_FILES]
            if not any(f["path"] == "model.bin" for f in files):
                raise RuntimeError("the model has no model.bin")
            d["total"] = sum(int(f.get("size") or 0) for f in files) or d["total"]
            part.mkdir(parents=True, exist_ok=True)
            done = 0
            for f in files:
                url = f"{HF_BASE}/{m['repo']}/resolve/main/{f['path']}"
                sha = ((f.get("lfs") or {}).get("oid") or "").lower()
                h = hashlib.sha256()
                dest = part / f["path"]
                req = urllib.request.Request(url, headers={"User-Agent": f"Spyhop/{__version__}"})
                with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as out:
                    while True:
                        if d["cancel"]:
                            raise InterruptedError
                        chunk = r.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                        h.update(chunk)
                        done += len(chunk)
                        d["done"] = done
                        self._tick()
                if sha and len(sha) == 64 and h.hexdigest() != sha:
                    raise RuntimeError(f"{f['path']} didn't download correctly (checksum)")
            (part / MODEL_FILE).write_text(json.dumps({"key": key, "repo": m["repo"], "bytes": done,
                                                       "files": [f["path"] for f in files],
                                                       "downloaded": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
            final = self.model_dir(key)
            if final.exists():
                shutil.rmtree(final, ignore_errors=True)
            os.replace(part, final)
            self.downloads.pop(key, None)
        except InterruptedError:
            shutil.rmtree(part, ignore_errors=True)
            self.downloads.pop(key, None)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as e:
            shutil.rmtree(part, ignore_errors=True)
            why = str(e)
            if isinstance(e, (urllib.error.URLError, TimeoutError)) and not isinstance(e, urllib.error.HTTPError):
                why = "no internet connection (or huggingface.co is blocked on this network)"
            d["error"] = f"Download failed: {why}"
            log.warning("model %s: %s", key, why)
        self.on_change()

    _last_tick = 0.0

    def _tick(self):
        if time.time() - self._last_tick > 0.4:
            self._last_tick = time.time()
            self.on_change()

    @staticmethod
    def _get(url: str) -> bytes:
        req = urllib.request.Request(url, headers={"User-Agent": f"Spyhop/{__version__}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()

    def delete_model(self, key: str):
        if model_info(key) is None:
            raise RuntimeError("Unknown model.")
        shutil.rmtree(self.model_dir(key), ignore_errors=True)
        self._restart_pool(stop_only=True)
        self.on_change()

    def save_speed(self, key: str, speed: dict):
        self.speed[key] = speed
        p = self.model_dir(key) / MODEL_FILE
        try:
            info = json.loads(p.read_text(encoding="utf-8"))
            info["speed"] = speed
            p.write_text(json.dumps(info), encoding="utf-8")
        except (OSError, ValueError):
            pass

    # -- the worker -----------------------------------------------------------------------------
    def _get_pool(self):
        with self._lock:
            if self._pool is None:
                ctx = multiprocessing.get_context("spawn")
                self._pool = concurrent.futures.ProcessPoolExecutor(max_workers=1, mp_context=ctx,
                                                                    initializer=stt_worker.init_worker)
            return self._pool

    def _restart_pool(self, stop_only: bool = False):
        with self._lock:
            p, self._pool = self._pool, None
        if p is not None:
            p.shutdown(wait=False, cancel_futures=True)

    async def run(self, fn: str, job: dict) -> dict:
        """Run stt_worker.<fn>(job) in the worker process; a crashed worker is started again next time."""
        loop = asyncio.get_running_loop()
        target = {"transcribe": stt_worker.transcribe, "speed_test": stt_worker.speed_test}[fn]
        try:
            return await loop.run_in_executor(self._get_pool(), target, job)
        except concurrent.futures.process.BrokenProcessPool:
            self._restart_pool()
            raise RuntimeError("The speech-to-text worker stopped unexpectedly (out of memory?). Try a smaller model.") from None

    def shutdown(self):
        self._restart_pool(stop_only=True)
        for d in self.downloads.values():
            d["cancel"] = True
