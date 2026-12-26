"""engine-whisper: Typhoon Whisper Turbo / Large-v3 / Isan through faster-whisper (CTranslate2 int8, CPU).

The checkpoints are converted once by convert.py into /cache/derived/ct2/<id>-int8 (source.json records the revision
and is written last: without it the model counts as not converted).
Decoding mirrors the model cards' Hugging Face pipeline as closely as faster-whisper allows: language th, greedy
(beam 1) unless options.beam, temperature 0 (no fallback), no previous-text conditioning, no VAD.
A piece whose text hits Whisper's token cap is reported as "truncated" (its ending is missing); web cuts it shorter.
Timestamp tokens are never generated: with them (and with word times) a piece that ends in silence loops on filler
(PLAN Rev 19). Text comes from a plain decode; word times from a second decode, cut at the length of that text.
"""

import json
import os
import threading
import time
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from common import MAX_PIECE_S, parse_options, peak_rss_gb, read_piece

IDS = ("typhoon-whisper-turbo", "typhoon-whisper-large-v3", "typhoon-isan-whisper")
DERIVED = os.getenv("HF_HOME", "/cache") + "/derived/ct2"
THREADS = int(os.getenv("THREADS", "8"))
DEVICE = os.getenv("DEVICE", "cpu")  # "cuda" only for the GPU experiment, see PLAN Rev 16

app = FastAPI(title="engine-whisper")
_models: dict = {}
_state = {k: "not_loaded" for k in IDS}
_lock = threading.Lock()


def _converted(mid: str) -> bool:
    return os.path.exists(f"{DERIVED}/{mid}-int8/source.json")


def _load(mid: str):
    if mid not in _models:
        from faster_whisper import WhisperModel

        path = f"{DERIVED}/{mid}-int8"
        if not _converted(mid):
            raise RuntimeError(f"{path} missing: run the convert image first")
        _state[mid] = "loading"
        try:
            _models[mid] = WhisperModel(path, device=DEVICE, compute_type="int8", cpu_threads=THREADS, num_workers=1)
            _state[mid] = "ready"
        except Exception as e:
            _state[mid] = f"error: {e}"
            raise
    return _models[mid]


def _source(mid: str) -> dict:
    p = f"{DERIVED}/{mid}-int8/source.json"
    return json.load(open(p)) if os.path.exists(p) else {}


@app.get("/health")
def health():
    models = {k: _state[k] if _converted(k) else "not_converted" for k in IDS}  # checked now: no restart after converting
    return {"status": "ok", "models": models, "peak_rss_gb": peak_rss_gb(), "max_piece_s": MAX_PIECE_S}


@app.get("/models")
def models():
    return [
        dict(
            id=m,
            **{k: _source(m).get(k) for k in ("repo", "revision", "quantization")},
            options={"beam": "1-10 (default 1)", "timestamps": [True, False], "fallback": [True, False]},
        )
        for m in IDS
    ]


@app.post("/transcribe")
def transcribe(
    file: UploadFile = File(...),
    model: Literal["typhoon-whisper-turbo", "typhoon-whisper-large-v3", "typhoon-isan-whisper"] = Form(...),
    options: str = Form("{}"),
):
    opts = parse_options(options)
    beam = int(opts.get("beam", 1))
    want_ts = bool(opts.get("timestamps", False))
    if not 1 <= beam <= 10:
        raise HTTPException(422, "options.beam must be 1-10")
    audio = read_piece(file.file.read())
    with _lock:
        try:
            m = _load(model)
        except Exception as e:
            raise HTTPException(503, f"model failed to load: {e}")
        t0 = time.perf_counter()

        def decode(words: bool):
            segs, _ = m.transcribe(
                audio,
                language="th",
                task="transcribe",
                beam_size=beam,
                temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0] if opts.get("fallback") else 0.0,  # faster-whisper's own guard against loops
                condition_on_previous_text=False,
                vad_filter=False,
                without_timestamps=True,
                word_timestamps=words,
            )
            return list(segs)  # the generator does the decoding: consume it inside the timed block

        text_segs = decode(False)
        text = "".join(s.text for s in text_segs).strip()
        # CTranslate2 stops generating at half of max_length (224 tokens): the rest of the piece is silently missing.
        truncated = any(len(s.tokens) >= m.max_length // 2 for s in text_segs)
        words = []
        if want_ts and not truncated:  # web decodes a truncated piece again in shorter parts
            # The word-timestamp decode of the same audio spells the same text plus a made-up tail after the speech ends
            # ("สวัสดีครับ", "อ่ะ", or one word repeated to the token limit): keep only as many words as the clean text has.
            keep, n = [], len(text.replace(" ", ""))
            for s in decode(True):
                keep += s.words or []
            for w in keep:
                if n <= 0:
                    break
                words.append([w.word, round(w.start, 3), round(w.end, 3), round(w.probability, 3)])
                n -= len(w.word.replace(" ", ""))
        dt = time.perf_counter() - t0
    return dict(
        model=model,
        text=text,
        words=words,
        truncated=truncated,
        model_seconds=round(dt, 4),
        notes=[] if want_ts else ["no timestamps requested"],
    )
