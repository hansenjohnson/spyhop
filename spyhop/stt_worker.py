"""Speech to text in a separate process (0.66): one job at a time, so the server, the NMEA inputs and the
microphone never wait for Whisper. Only this module is imported in the worker; it loads faster-whisper and
the model the first time and keeps them for the next job.

transcribe(job) → {text, words: [[word, start, end, p]], avg_logprob, no_speech_prob, duration, seconds, speech}

job: {path, model_dir, prompt, highpass, threads, beam, fake, skip_silence}
SPYHOP_FAKE_STT (tests): job["fake"] is the path of a JSON file {"<file name or *>": "text" | {text, words}}.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

_model = None
_model_key = None
SAMPLE_RATE = 16000


def init_worker():
    """Run once in the worker: a lower priority, so recording and the app stay smooth."""
    try:
        os.nice(10)
    except (AttributeError, OSError):
        pass
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)   # below normal
        except Exception:  # noqa: BLE001
            pass


def load_audio(path: str, highpass: bool = True):
    """The clip as float32 mono 16 kHz, optionally high-passed at ~120 Hz (wind and engines)."""
    import numpy as np
    import soundfile as sf
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    x = data.mean(axis=1)
    if sr != SAMPLE_RATE and len(x):
        n = int(round(len(x) * SAMPLE_RATE / sr))
        if sr > SAMPLE_RATE:                       # a moving average first, against aliasing
            k = max(1, int(round(sr / SAMPLE_RATE)))
            x = np.convolve(x, np.ones(k, dtype="float32") / k, mode="same")
        x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("float32")
    if highpass and len(x) > 64:                   # minus a ~4 ms moving average: a gentle high-pass (~110 Hz)
        k = 60
        x = (x - np.convolve(x, np.ones(k, dtype="float32") / k, mode="same")).astype("float32")
    return x


def speech_seconds(x) -> float:
    """Roughly how much of the clip is louder than its own quiet parts (50 ms frames): 0 = nothing said."""
    import numpy as np
    if not len(x):
        return 0.0
    f = SAMPLE_RATE // 20
    n = len(x) // f
    if n < 2:
        return 0.0
    frames = x[: n * f].reshape(n, f)
    db = 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-12)
    floor = float(np.percentile(db, 15))
    loud = db > max(floor + 12, -50)
    return float(loud.sum()) / 20


def transcribe(job: dict) -> dict:
    t0 = time.time()
    if job.get("fake"):
        return _fake(job, t0)
    x = load_audio(job["path"], job.get("highpass", True))
    dur = len(x) / SAMPLE_RATE
    sp = speech_seconds(x)
    if job.get("skip_silence", True) and sp < 0.3:
        return {"text": "", "words": [], "avg_logprob": None, "no_speech_prob": 1.0, "duration": round(dur, 2),
                "seconds": round(time.time() - t0, 2), "speech": round(sp, 2)}
    model = _load(job["model_dir"], int(job.get("threads") or 0))
    segs, info = model.transcribe(
        x, language="en", beam_size=int(job.get("beam") or 5), word_timestamps=True, vad_filter=False,
        initial_prompt=job.get("prompt") or None, condition_on_previous_text=False,
        no_speech_threshold=0.6, log_prob_threshold=-1.0)
    text, words, lps, nsp = [], [], [], []
    for s in segs:
        if s.no_speech_prob > 0.8 and s.avg_logprob < -1.0:
            continue                               # probably made up from noise
        text.append(s.text.strip())
        lps.append(s.avg_logprob)
        nsp.append(s.no_speech_prob)
        for w in s.words or []:
            words.append([w.word.strip(), round(w.start, 2), round(w.end, 2), round(w.probability, 3)])
    return {"text": " ".join(t for t in text if t).strip(), "words": words,
            "avg_logprob": round(sum(lps) / len(lps), 3) if lps else None,
            "no_speech_prob": round(max(nsp), 3) if nsp else 1.0,
            "duration": round(dur, 2), "seconds": round(time.time() - t0, 2), "speech": round(sp, 2)}


def _load(model_dir: str, threads: int):
    global _model, _model_key
    key = (model_dir, threads)
    if _model is None or _model_key != key:
        from faster_whisper import WhisperModel
        _model = WhisperModel(model_dir, device="cpu", compute_type="int8", cpu_threads=threads or 0)
        _model_key = key
    return _model


def speed_test(job: dict) -> dict:
    """Time the model on 10 s of quiet noise (no silence skipping): how long a 10 s clip takes here."""
    t0 = time.time()
    if job.get("fake"):
        return {"seconds": 0.5, "clip": 10.0}
    import numpy as np
    model = _load(job["model_dir"], int(job.get("threads") or 0))
    load = time.time() - t0
    x = (np.random.default_rng(1).standard_normal(SAMPLE_RATE * 10) * 0.01).astype("float32")
    t1 = time.time()
    list(model.transcribe(x, language="en", beam_size=int(job.get("beam") or 5), vad_filter=False,
                          condition_on_previous_text=False, without_timestamps=True)[0])
    return {"seconds": round(time.time() - t1, 2), "clip": 10.0, "load": round(load, 2)}


def _fake(job, t0):
    try:
        canned = json.loads(Path(job["fake"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        canned = {}
    name = Path(job["path"]).name
    v = next((canned[k] for k in canned if k != "*" and k in name), canned.get("*", ""))
    if isinstance(v, str):
        v = {"text": v}
    text = v.get("text", "")
    words = v.get("words") or [[w, round(i * 0.4, 2), round(i * 0.4 + 0.35, 2), 0.9] for i, w in enumerate(text.split())]
    if v.get("sleep"):
        time.sleep(float(v["sleep"]))
    return {"text": text, "words": words, "avg_logprob": v.get("avg_logprob", -0.3), "no_speech_prob": 0.01 if text else 1.0,
            "duration": v.get("duration", 2.0), "seconds": round(time.time() - t0, 2), "speech": 1.0 if text else 0.0}
