"""Voice recording (0.64): the microphone stream, clips with a pre-roll, and the continuous backup.

One input stream on the chosen device. Its callback only queues the blocks; a worker thread keeps the
pre-roll, measures the level (and a simple voice-activity estimate for "stop after N s of quiet"), and
writes the open clip and the continuous backup. Nothing here knows about surveys or tables
(voice_service.py does).

Audio is always written as 16-bit WAV while it records (flushed every second, so a crash keeps what was
said); a FLAC clip or backup chunk is converted when it closes, and a WAV left by a crash is converted at
the next start (``finish_leftovers``).

Packages: sounddevice (PortAudio) for the microphone, soundfile (libsndfile) and numpy for the files.
``SPYHOP_FAKE_MIC=<file.wav>`` (tests) plays a file as the microphone, in real time, looped.
"""

from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import time
from collections import deque
from pathlib import Path

log = logging.getLogger("spyhop.voice")

BLOCK_S = 0.1                       # one block = 100 ms
FORMATS = {                         # setting value → (file extension, sample rate)
    "wav16": ("wav", 16000),
    "flac16": ("flac", 16000),
    "wav48": ("wav", 48000),
}
FAKE_DEVICE = "Fake microphone (test file)"
CHUNK_S = 600                       # continuous backup: a new file every 10 minutes


def fake_mic() -> str:
    return os.environ.get("SPYHOP_FAKE_MIC", "")


def libraries() -> tuple[bool, str]:
    """Whether recording can work here, and if not, what to do about it."""
    try:
        import numpy  # noqa: F401
        import soundfile  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return False, (f"The packages for audio files aren't installed ({e}). Run the start file again, "
                       "or Settings → About → Reinstall the packages.")
    if fake_mic():
        return True, ""
    try:
        import sounddevice  # noqa: F401
    except OSError:
        if sys.platform.startswith("linux"):
            return False, ("PortAudio, which Spyhop uses for the microphone, isn't installed. On Ubuntu or Debian: "
                           "sudo apt install libportaudio2 (Fedora: sudo dnf install portaudio), then restart Spyhop.")
        return False, "PortAudio, which Spyhop uses for the microphone, couldn't be loaded. Reinstall the packages (Settings → About)."
    except ImportError as e:
        return False, f"The sounddevice package isn't installed ({e}). Run the start file again to install it."
    return True, ""


def _label(d: dict, hostapis) -> str:
    api = hostapis[d["hostapi"]]["name"] if 0 <= d.get("hostapi", -1) < len(hostapis) else ""
    return f"{d['name']} ({api})" if api else d["name"]


def list_devices() -> list[dict]:
    """Input devices: {label, index, rate, default}. label (name and host API) is what the setting keeps."""
    if fake_mic():
        return [{"label": FAKE_DEVICE, "index": 0, "rate": 16000, "default": True}]
    try:
        import sounddevice as sd
        devs, apis = sd.query_devices(), sd.query_hostapis()
        try:
            default_in = sd.default.device[0]
        except Exception:  # noqa: BLE001
            default_in = -1
        out = []
        for i, d in enumerate(devs):
            if d.get("max_input_channels", 0) > 0:
                out.append({"label": _label(d, apis), "index": i, "rate": int(d.get("default_samplerate") or 44100),
                            "default": i == default_in})
        out.sort(key=lambda x: not x["default"])
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("listing audio devices failed: %s", e)
        return []


def refresh_devices():
    """PortAudio lists devices once; start it again to see a device plugged in since (no stream may be open)."""
    if fake_mic():
        return
    try:
        import sounddevice as sd
        sd._terminate()
        sd._initialize()
    except Exception as e:  # noqa: BLE001
        log.warning("restarting PortAudio failed: %s", e)


class Resampler:
    """Device rate → file rate (e.g. 48 000 → 16 000): a moving-average low-pass, then linear interpolation,
    carried across blocks. Good enough for speech."""

    def __init__(self, rin: int, rout: int):
        import numpy as np
        self.np = np
        self.step = rin / rout
        self.k = max(1, round(rin / rout)) if rin > rout else 1
        self.tail = np.zeros(self.k - 1, dtype=np.float32)
        self.prev = np.zeros(1, dtype=np.float32)
        self.t = 0.0

    def __call__(self, x):
        np = self.np
        if self.step == 1:
            return x
        x = x.astype(np.float32)
        if self.k > 1:
            y = np.concatenate([self.tail, x])
            self.tail = y[-(self.k - 1):]
            x = np.convolve(y, np.ones(self.k, dtype=np.float32) / self.k, mode="valid")
        buf = np.concatenate([self.prev, x])
        n = len(buf) - 1
        pos = np.arange(self.t, n, self.step)
        out = np.interp(pos, np.arange(len(buf)), buf)
        self.t = (pos[-1] + self.step - n) if len(pos) else self.t - n
        self.prev = buf[-1:]
        return np.clip(np.round(out), -32768, 32767).astype(np.int16)


class _Writer:
    """A WAV file written as it records; turned into FLAC when closed if asked."""

    def __init__(self, path: Path, rate: int, flac: bool):
        import soundfile as sf
        self.final = path
        self.flac = flac
        self.path = path.with_suffix(".wav") if flac else path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.rate = rate
        self.f = sf.SoundFile(str(self.path), "w", rate, 1, "PCM_16", format="WAV")
        self.frames = 0
        self._flushed = time.monotonic()

    def write(self, a):
        self.f.write(a)
        self.frames += len(a)
        if time.monotonic() - self._flushed >= 1.0:
            self.f.flush()
            self._flushed = time.monotonic()

    @property
    def seconds(self) -> float:
        return self.frames / self.rate

    def close(self) -> Path:
        self.f.close()
        if self.flac:
            to_flac(self.path, self.final)
        return self.final


def to_flac(wav: Path, flac: Path):
    """Convert a WAV to FLAC (and remove the WAV) block by block; the WAV stays if it fails."""
    import soundfile as sf
    tmp = flac.with_name(flac.name + ".tmp")
    try:
        with sf.SoundFile(str(wav)) as src, sf.SoundFile(str(tmp), "w", src.samplerate, 1, "PCM_16", format="FLAC") as dst:
            while True:
                d = src.read(65536, dtype="int16")
                if not len(d):
                    break
                dst.write(d)
        os.replace(tmp, flac)
        wav.unlink()
    except Exception as e:  # noqa: BLE001
        log.warning("converting %s to FLAC failed (the WAV is kept): %s", wav.name, e)
        try:
            tmp.unlink()
        except OSError:
            pass


def finish_leftovers(folder: Path, flac_names: set[str]):
    """After a crash: a WAV whose FLAC was expected (named in flac_names) is converted now."""
    for name in flac_names:
        wav = folder / Path(name).with_suffix(".wav").name
        flac = folder / name
        if wav.exists() and not flac.exists():
            to_flac(wav, flac)


class _FakeSource:
    """SPYHOP_FAKE_MIC: a WAV file played as the microphone, in real time, looped."""
    rate = 16000

    def __init__(self, path: str, push):
        import numpy as np
        import soundfile as sf
        d, r = sf.read(path, dtype="int16", always_2d=True)
        self.data = d[:, 0] if len(d) else np.zeros(1600, dtype=np.int16)
        self.rate = int(r)
        self.push = push
        self.stop_flag = threading.Event()
        self.thread = threading.Thread(target=self._run, name="fake-mic", daemon=True)
        self.thread.start()

    def _run(self):
        n = int(self.rate * BLOCK_S)
        i, t0, k = 0, time.monotonic(), 0
        while not self.stop_flag.is_set():
            blk = self.data[i:i + n]
            if len(blk) < n:
                i = n - len(blk)
                blk = __import__("numpy").concatenate([blk, self.data[:i]])
            else:
                i += n
            self.push(blk.tobytes())
            k += 1
            delay = t0 + k * BLOCK_S - time.monotonic()
            if delay > 0:
                time.sleep(delay)

    @property
    def active(self) -> bool:
        return self.thread.is_alive()

    def close(self):
        self.stop_flag.set()


class _SdSource:
    def __init__(self, index: int, rate: int, push, on_status):
        import sounddevice as sd
        self.rate = rate
        self.push, self.on_status = push, on_status

        def cb(indata, frames, time_info, status):
            if status:
                self.on_status(str(status))
            self.push(bytes(indata))

        self.stream = sd.RawInputStream(device=index, channels=1, samplerate=rate, dtype="int16",
                                        blocksize=int(rate * BLOCK_S), callback=cb)
        self.stream.start()

    @property
    def active(self) -> bool:
        try:
            return bool(self.stream.active)
        except Exception:  # noqa: BLE001
            return False

    def close(self):
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:  # noqa: BLE001
            pass


class VoiceEngine:
    """The microphone and what it writes. notify(event) is called from the worker thread."""

    def __init__(self, notify=None):
        self.notify = notify or (lambda e: None)
        self.lock = threading.RLock()
        self.q: queue.Queue = queue.Queue(maxsize=300)
        self.source = None
        self.device = ""                 # the label of the device in use ("" = none)
        self.rate = 16000                # the rate of what's written
        self.resample = None
        self.preroll_s = 1.5
        self.preroll: deque = deque()
        self.clip: dict | None = None
        self.cont: dict | None = None
        self.level_db = self.peak_db = -120.0
        self.noise_db = -60.0
        self.speech = False
        self.zero_s = 0.0
        self.error = ""
        self.dropped = 0
        self.blocks = 0
        self._stop = threading.Event()
        self.worker = threading.Thread(target=self._work, name="voice", daemon=True)
        self.worker.start()

    # -- the stream ----------------------------------------------------------------
    @property
    def running(self) -> bool:
        return self.source is not None and self.source.active

    @property
    def silent_input(self) -> bool:
        """3 s of exact zeros: usually the microphone permission was refused."""
        return self.running and self.zero_s >= 3.0

    def open(self, device_label: str, rate: int) -> str:
        """Open the stream on this device ("" = the system default); returns the label actually used.
        Falls back to the default when the device isn't there. Raises RuntimeError if nothing opens."""
        with self.lock:
            if self.running and self.device and (device_label in ("", self.device)) and rate == self.rate:
                return self.device
            self.close()
            self.rate = rate
            if fake_mic():
                self.source = _FakeSource(fake_mic(), self._push)
                self.device = FAKE_DEVICE
                self._set_resampler(self.source.rate)
                return self.device
            devs = list_devices()
            if not devs:
                raise RuntimeError("No microphone was found. Plug one in, or check the computer's sound settings.")
            want = next((d for d in devs if d["label"] == device_label), None) if device_label else None
            order = ([want] if want else []) + [d for d in devs if d is not want]
            last = None
            for d in order:
                for r in (d["rate"], 48000, 44100, 16000):
                    try:
                        self.source = _SdSource(d["index"], r, self._push, self._status)
                        self.device = d["label"]
                        self._set_resampler(r)
                        self.error = ""
                        return self.device
                    except Exception as e:  # noqa: BLE001
                        last = e
            self.source = None
            self.device = ""
            raise RuntimeError(f"The microphone couldn't be opened ({last}). " + permission_hint())

    def _set_resampler(self, rin: int):
        self.resample = Resampler(rin, self.rate) if rin != self.rate else None
        self.preroll.clear()
        self.zero_s = 0.0

    def close(self):
        with self.lock:
            if self.source:
                self.source.close()
            self.source = None
            self.device = ""
            self.level_db = self.peak_db = -120.0

    def _status(self, s: str):
        if "overflow" in s:
            self.dropped += 1

    def _push(self, data: bytes):
        try:
            self.q.put_nowait((data, time.time()))
        except queue.Full:
            self.dropped += 1

    def shutdown(self):
        self._stop.set()
        with self.lock:
            if self.clip:
                self.stop_clip()
            if self.cont:
                self.stop_cont()
            self.close()

    # -- the worker -------------------------------------------------------------------
    def _work(self):
        import numpy as np
        while not self._stop.is_set():
            try:
                data, t = self.q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                a = np.frombuffer(data, dtype=np.int16)
                with self.lock:
                    if self.resample is not None:
                        a = self.resample(a)
                    self._block(a, t, np)
            except Exception as e:  # noqa: BLE001
                log.exception("voice block failed")
                self.error = str(e)

    def _block(self, a, t: float, np):
        self.blocks += 1
        if not len(a):
            return
        f = a.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(f * f)))
        peak = float(np.max(np.abs(f)))
        self.level_db = 20 * np.log10(max(rms, 1e-6))
        self.peak_db = 20 * np.log10(max(peak, 1e-6))
        self.zero_s = self.zero_s + BLOCK_S if peak == 0 else 0.0
        # the noise floor follows quiet stretches quickly and loud ones slowly; speech is well above it
        if self.level_db < self.noise_db:
            self.noise_db = 0.5 * (self.noise_db + self.level_db)
        else:
            self.noise_db += 0.005 * (self.level_db - self.noise_db)
        self.speech = self.level_db > max(self.noise_db + 10.0, -55.0)
        self.preroll.append(a)
        keep = max(0, round(self.preroll_s / BLOCK_S))
        while len(self.preroll) > keep:
            self.preroll.popleft()
        c = self.clip
        if c:
            c["w"].write(a)
            el = c["w"].seconds - c["pre"]
            if self.speech:
                c["last_voice"] = el
            if not c.get("ended"):
                why = ""
                if c["max_s"] and el >= c["max_s"]:
                    why = "longest"
                elif c["quiet_s"] and el >= c["quiet_s"] and el - c["last_voice"] >= c["quiet_s"]:
                    why = "quiet"
                if why:
                    c["ended"] = why
                    self.notify({"event": "autostop", "id": c["id"], "why": why})
        k = self.cont
        if k:
            if k["w"] is None or k["w"].seconds >= k["chunk_s"]:
                self._cont_roll(t)
            k["w"].write(a)

    # -- clips -----------------------------------------------------------------------
    def start_clip(self, cid: str, path: Path, fmt: str, quiet_s: float = 0, max_s: float = 0,
                   preroll: bool = True) -> dict:
        ext, rate = FORMATS.get(fmt, FORMATS["wav16"])
        with self.lock:
            if not self.running:
                raise RuntimeError("The microphone isn't on.")
            if self.clip:
                self.stop_clip()
            w = _Writer(path, self.rate, flac=ext == "flac")
            pre = 0
            if preroll:
                for b in self.preroll:
                    w.write(b)
                pre = w.seconds
            self.clip = {"id": cid, "w": w, "pre": pre, "quiet_s": quiet_s, "max_s": max_s, "last_voice": 0.0,
                         "started": time.time()}
            return {"preroll_s": pre, "rate": self.rate}

    def stop_clip(self, discard: bool = False) -> dict | None:
        with self.lock:
            c, self.clip = self.clip, None
        if not c:
            return None
        n = c["w"].seconds
        if discard:
            c["w"].flac = False                 # no FLAC for a clip that's thrown away
        path = c["w"].close()
        if discard:
            for p in {path, c["w"].path}:
                try:
                    p.unlink()
                except OSError:
                    pass
        return {"id": c["id"], "path": path, "seconds": n, "preroll_s": c["pre"], "ended": c.get("ended", "")}

    @property
    def clip_seconds(self) -> float:
        c = self.clip
        return (c["w"].seconds - c["pre"]) if c else 0.0

    # -- the continuous backup ----------------------------------------------------------
    def start_cont(self, folder: Path, stem: str, flac: bool, on_chunk, chunk_s: float = CHUNK_S):
        """on_chunk(event) when a chunk opens ({"open": name, "start": epoch}) or closes ({"close": name, "end": epoch})."""
        with self.lock:
            if self.cont:
                return
            self.cont = {"folder": folder, "stem": stem, "flac": flac, "on_chunk": on_chunk, "w": None,
                         "chunk_s": chunk_s, "name": "", "start": 0.0}

    def _cont_roll(self, t: float):
        k = self.cont
        if k["w"] is not None:
            self._cont_close(t)
        stamp = time.strftime("%Y%m%dT%H%M%S", time.localtime(t))
        name = f"{k['stem']}_cont_{stamp}.{'flac' if k['flac'] else 'wav'}"
        k["w"] = _Writer(k["folder"] / name, self.rate, flac=k["flac"])
        k["name"], k["start"] = name, t
        k["on_chunk"]({"open": name, "start": t, "rate": self.rate, "device": self.device})

    def _cont_close(self, t: float):
        k = self.cont
        w, name, start = k["w"], k["name"], k["start"]
        k["w"] = None
        end = start + w.seconds

        def finish():
            w.close()
            k["on_chunk"]({"close": name, "start": start, "end": end})

        threading.Thread(target=finish, name="voice-chunk", daemon=True).start() if w.flac else finish()

    def stop_cont(self):
        with self.lock:
            k = self.cont
            if not k:
                return
            if k["w"] is not None:
                self._cont_close(time.time())
            self.cont = None

    def cont_where(self) -> tuple[str, float] | None:
        """The backup chunk being written and how far into it we are (s)."""
        k = self.cont
        if not k or k["w"] is None:
            return None
        return k["name"], k["w"].seconds

    @property
    def cont_on(self) -> bool:
        return self.cont is not None

    def level(self) -> dict:
        return {"db": round(float(self.level_db), 1), "peak": round(float(self.peak_db), 1), "speech": bool(self.speech),
                "clip_s": round(self.clip_seconds, 1), "running": self.running}


def permission_hint() -> str:
    if sys.platform == "darwin":
        return ("On a Mac: System Settings → Privacy & Security → Microphone, and switch on Terminal "
                "(or Spyhop), then restart Spyhop.")
    if sys.platform.startswith("win"):
        return ("On Windows: Settings → Privacy & security → Microphone: switch on Microphone access and "
                "“Let desktop apps access your microphone”.")
    return "Check that the microphone isn't muted (e.g. in pavucontrol) and that your user may record audio."
