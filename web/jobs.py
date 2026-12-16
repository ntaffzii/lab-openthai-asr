"""One background worker: takes queued jobs in order, cuts the audio, calls the engine piece by piece."""

import logging
import os
import threading
import time
import wave

import httpx
import numpy as np

import audio
import segment
import store

ENGINES = {"openthai-edge": os.getenv("ENGINE_ONNX_URL", "http://engine-onnx:8001")}
wake = threading.Event()
log = logging.getLogger("jobs")


def engine_transcribe(model: str, wav: bytes, options: dict) -> dict:
    """POST one piece to the engine (contract: engines/common.py). Retries while the engine is still starting."""
    import json

    for attempt in range(30):
        try:
            r = httpx.post(
                f"{ENGINES[model]}/transcribe", files={"file": ("piece.wav", wav, "audio/wav")},
                data={"model": model, "options": json.dumps(options)}, timeout=1800,
            )
        except httpx.ConnectError:
            if attempt == 29:
                raise
            time.sleep(2)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"engine ตอบ {r.status_code}: {r.text[:200]}")
        return r.json()
    raise RuntimeError("engine ไม่ตอบ")


def read_audio(rid: str) -> np.ndarray:
    path = store.wav_path(rid)
    if not path.exists():
        return audio.decode(str(store.audio_path(rid)))[0]
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32767


def run(job: dict):
    import json

    t0 = time.perf_counter()
    options = dict(json.loads(job["options_json"] or "{}"), timestamps=True)
    x = read_audio(job["recording_id"])
    spans = audio.pieces(x)
    store.set_job(job["id"], pieces_total=len(spans))
    results, model_s = [], 0.0
    for i, (a, b) in enumerate(spans):
        if store.job(job["id"]) is None:  # the recording was deleted while running
            return
        j = engine_transcribe(job["model"], audio.wav_bytes(x[a:b]), options)
        model_s += j["model_seconds"]
        results.append((a / audio.SR, (b - a) / audio.SR, j["text"], j.get("tokens") or [], audio.quiet_frames(x[a:b])))
        store.set_job(job["id"], pieces_done=i + 1)
    if store.job(job["id"]) is None:
        return
    cuts = [round(a / audio.SR, 2) for a, _ in spans[1:]]
    store.save_transcript(job, cuts, segment.build(results), round(model_s, 3), round(time.perf_counter() - t0, 3))
    store.wav_path(job["recording_id"]).unlink(missing_ok=True)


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
            store.set_job(job["id"], status="error", error=str(e)[:500])


def start():
    threading.Thread(target=worker, daemon=True, name="jobs").start()
