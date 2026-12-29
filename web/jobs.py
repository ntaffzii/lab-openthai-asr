"""One background worker: takes queued jobs in order, cuts the audio, calls the engine piece by piece.

One job at a time on purpose: the engines share the same CPU, and a cancelled or deleted job stops at the next piece.
Every finished piece is saved, so a failed or interrupted job goes on from the first unfinished one.
"""

import json
import logging
import re
import threading
import time
import wave

import httpx
import numpy as np

import audio
import models
import segment
import store

MIN_RECUT_S = 8.0  # a truncated piece this short is kept as it is (the model is most likely looping)
ENGINE_WAIT_S = 120.0  # how long an engine that does not answer may take to start (after a crash or a reboot)
RETRY_S = 5.0  # pause after an error of the queue itself (locked database, full disk) before going on

wake = threading.Event()
log = logging.getLogger("jobs")
# The API sends sara am as two characters (nikhahit + aa, a tone mark in between or before). It looks the same on screen,
# but NFC does not join them, so search misses the word and the scorer counts two errors.
SPLIT_AM = re.compile("\u0e4d([\u0e48-\u0e4b]?)\u0e32")


def typhoon_transcribe(wav: bytes) -> dict:
    """One piece (<= 28 s) to the Typhoon API (OpenAI-compatible). It returns text only, so there are no word times.
    model_seconds is the network round trip, not model speed. 100 requests/minute: back off on 429."""
    key = models.typhoon_key()
    if not key:
        raise RuntimeError("ยังไม่ใส่ TYPHOON_API_KEY ใน .env")
    for attempt in range(7):
        t0 = time.perf_counter()
        try:
            r = httpx.post(
                models.TYPHOON_URL,
                headers={"Authorization": f"Bearer {key}"},
                timeout=120,
                files={"file": ("piece.wav", wav, "audio/wav")},
                data={"model": "typhoon-asr-realtime"},
            )
        except httpx.TransportError as e:
            if attempt == 6:
                raise RuntimeError("ติดต่อ Typhoon API ไม่ได้") from e
            time.sleep(2**attempt)
            continue
        if r.status_code == 200:
            return dict(text=SPLIT_AM.sub("\\1\u0e33", r.json()["text"]), model_seconds=time.perf_counter() - t0)
        if r.status_code in (401, 403):  # never pass their message on: it may quote the key
            raise RuntimeError("Typhoon API ไม่รับ key นี้")
        if r.status_code != 429 and r.status_code < 500:
            raise RuntimeError(f"Typhoon API ตอบ {r.status_code}: {r.text.replace(key, '***')[:200]}")
        time.sleep(2**attempt)
    raise RuntimeError("Typhoon API ไม่ว่าง (ลองครบแล้ว)")


def engine_transcribe(model: str, wav: bytes, options: dict) -> dict:
    """POST one piece to the model's engine (contract: engines/common.py). Waits while an engine starts.
    A connection lost mid-request gets the same piece again (twice at most); a timeout does not."""
    if models.MODELS[model]["engine"] == "typhoon-api":
        return typhoon_transcribe(wav)
    url = models.ENGINES[models.MODELS[model]["engine"]]
    label = models.MODELS[model]["label"]
    drops, deadline = 0, time.monotonic() + ENGINE_WAIT_S
    while True:
        try:
            r = httpx.post(
                f"{url}/transcribe",
                files={"file": ("piece.wav", wav, "audio/wav")},
                data={"model": model, "options": json.dumps(options)},
                timeout=1800,
            )
        except httpx.ConnectError as e:
            if time.monotonic() >= deadline:  # by the clock: looking up a stopped container takes seconds by itself
                raise RuntimeError(f"ติดต่อ engine ของ {label} ไม่ได้ (ยังไม่ได้เปิด?)") from e
        except (httpx.ReadError, httpx.WriteError, httpx.CloseError, httpx.RemoteProtocolError) as e:
            drops += 1
            if drops == 3:
                raise RuntimeError(f"การเชื่อมต่อกับ engine ของ {label} หลุด (ส่งชิ้นเดิมแล้ว 3 ครั้ง)") from e
            deadline = time.monotonic() + ENGINE_WAIT_S
        except httpx.TimeoutException as e:
            raise RuntimeError(f"engine ของ {label} ไม่ตอบภายใน 30 นาที") from e
        else:
            if r.status_code != 200:
                raise RuntimeError(f"engine ตอบ {r.status_code}: {r.text[:200]}")
            return r.json()
        time.sleep(2)


def read_audio(rid: str) -> np.ndarray:
    """The full-quality copy if a job still keeps it, otherwise the stored Opus (re-runs added later)."""
    path = store.wav_path(rid)
    if not path.exists():
        return audio.decode(str(store.audio_path(rid)))[0]
    with wave.open(str(path), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32")
    x /= 32767
    return x


def running(jid: str) -> bool:
    job = store.job(jid)
    return bool(job) and job["status"] == "running"


def transcribe_span(model: str, options: dict, x: np.ndarray, a: int, b: int, alive=lambda: True):
    """x[a:b] -> (result tuples for segment.build, model seconds), or None once alive() says the job is cancelled.
    A piece the engine reports as truncated is cut shorter and decoded again; the discarded decode still counts as time."""
    if not alive():
        return None
    j = engine_transcribe(model, audio.wav_bytes(x[a:b]), options)
    length = (b - a) / audio.SR
    if j.get("truncated") and length > MIN_RECUT_S:
        results, model_s = [], j["model_seconds"]
        for c, d in audio.pieces(x[a:b], max_s=0.65 * length):
            part = transcribe_span(model, options, x, a + c, a + d, alive)
            if part is None:
                return None
            results += part[0]
            model_s += part[1]
        return results, model_s
    tokens = j.get("tokens") or j.get("words") or []  # faster-whisper's Thai "words" are sub-word pieces too
    return [(a / audio.SR, length, j["text"], tokens, audio.quiet_frames(x[a:b]))], j["model_seconds"]


def run(job: dict):
    t0 = time.perf_counter()
    options = json.loads(job["options_json"] or "{}")
    x = read_audio(job["recording_id"])
    spans = audio.pieces(x)
    saved = store.job_pieces(job["id"])  # from an earlier, unfinished run
    store.set_job(job["id"], pieces_total=len(spans))
    results, model_s, earlier_s = [], 0.0, 0.0
    for i, (a, b) in enumerate(spans):
        if (a, b) in saved:
            rows, piece_model_s, wall_s = saved[a, b]
            earlier_s += wall_s
            for start, length, text, tokens in rows:  # several rows if the piece was re-cut
                c = round(start * audio.SR)
                quiet = audio.quiet_frames(x[c : c + round(length * audio.SR)])
                results.append((start, length, text, tokens, quiet))
        else:
            piece_t0 = time.perf_counter()
            part = transcribe_span(job["model"], options, x, a, b, lambda: running(job["id"]))
            if part is None:  # cancelled, or the recording was deleted
                return
            rows, piece_model_s = part
            wall_s = time.perf_counter() - piece_t0
            if not store.save_piece(job["id"], i + 1, a, b, [r[:4] for r in rows], piece_model_s, wall_s):
                return
            results += rows
        model_s += piece_model_s
    cuts = [round(r[0], 2) for r in results[1:]]  # the spans actually decoded, re-cuts included
    sentences = segment.build(results, models.MODELS[job["model"]]["lag_s"])
    store.save_transcript(job, cuts, sentences, round(model_s, 3), round(time.perf_counter() - t0 + earlier_s, 3))


def release(rid: str):
    """Drop the full-quality copy once nothing is waiting for it."""
    if not store.pending_jobs(rid):
        store.wav_path(rid).unlink(missing_ok=True)


def step():
    """Run the next queued job, or wait a little when there is none."""
    job = store.next_job()
    if job is None:
        wake.wait(timeout=2)
        wake.clear()
        return
    try:
        run(job)
    except Exception as e:  # any failure must end up on the job
        log.exception("job %s failed", job["id"])
        store.fail_job(job["id"], str(e)[:500])
    release(job["recording_id"])


def worker():
    interrupted = False
    while True:
        try:
            if interrupted:  # the error may have left a job marked running with nobody working on it
                store.requeue_running()
                interrupted = False
            step()
        except Exception:  # the only worker thread must never die: nothing would be transcribed until a restart
            log.exception("job queue error, retrying in %s s", RETRY_S)
            interrupted = True
            time.sleep(RETRY_S)


def start():
    threading.Thread(target=worker, daemon=True, name="jobs").start()
