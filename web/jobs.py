"""One background worker: takes queued jobs in order, cuts the audio, calls the engine piece by piece.

One job at a time on purpose: the engines share the same CPU, and a cancelled or deleted job stops at the next piece.
"""

import json
import logging
import threading
import time
import wave

import httpx
import numpy as np

import audio
import models
import segment
import store

wake = threading.Event()
log = logging.getLogger("jobs")


def engine_transcribe(model: str, wav: bytes, options: dict) -> dict:
    """POST one piece to the model's engine (contract: engines/common.py). Waits a little while an engine starts."""
    url = models.ENGINES[models.MODELS[model]["engine"]]
    for attempt in range(10):
        try:
            r = httpx.post(
                f"{url}/transcribe", files={"file": ("piece.wav", wav, "audio/wav")},
                data={"model": model, "options": json.dumps(options)}, timeout=1800,
            )
        except httpx.ConnectError as e:
            if attempt == 9:
                raise RuntimeError(f"ติดต่อ engine ของ {models.MODELS[model]['label']} ไม่ได้ (ยังไม่ได้เปิด?)") from e
            time.sleep(2)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"engine ตอบ {r.status_code}: {r.text[:200]}")
        return r.json()
    raise RuntimeError("engine ไม่ตอบ")


def read_audio(rid: str) -> np.ndarray:
    """The full-quality copy if a job still keeps it, otherwise the stored Opus (re-runs added later)."""
    path = store.wav_path(rid)
    if not path.exists():
        return audio.decode(str(store.audio_path(rid)))[0]
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32767


def running(jid: str) -> bool:
    job = store.job(jid)
    return bool(job) and job["status"] == "running"


def run(job: dict):
    t0 = time.perf_counter()
    options = json.loads(job["options_json"] or "{}")
    x = read_audio(job["recording_id"])
    spans = audio.pieces(x)
    store.set_job(job["id"], pieces_total=len(spans))
    results, model_s = [], 0.0
    for i, (a, b) in enumerate(spans):
        if not running(job["id"]):  # cancelled, or the recording was deleted
            return
        j = engine_transcribe(job["model"], audio.wav_bytes(x[a:b]), options)
        model_s += j["model_seconds"]
        tokens = j.get("tokens") or j.get("words") or []  # faster-whisper's Thai "words" are sub-word pieces too
        results.append((a / audio.SR, (b - a) / audio.SR, j["text"], tokens, audio.quiet_frames(x[a:b])))
        store.set_job(job["id"], pieces_done=i + 1)
    cuts = [round(a / audio.SR, 2) for a, _ in spans[1:]]
    sentences = segment.build(results, models.MODELS[job["model"]]["lag_s"])
    store.save_transcript(job, cuts, sentences, round(model_s, 3), round(time.perf_counter() - t0, 3))


def release(rid: str):
    """Drop the full-quality copy once nothing is waiting for it."""
    if not store.pending_jobs(rid):
        store.wav_path(rid).unlink(missing_ok=True)


def worker():
    while True:
        job = store.next_job()
        if job is None:
            wake.wait(timeout=2)
            wake.clear()
            continue
        try:
            run(job)
        except Exception as e:  # any failure must end up on the job, not kill the worker
            log.exception("job %s failed", job["id"])
            store.fail_job(job["id"], str(e)[:500])
        release(job["recording_id"])


def start():
    threading.Thread(target=worker, daemon=True, name="jobs").start()
