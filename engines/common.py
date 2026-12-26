"""HTTP contract shared by every engine (copied into each engine image).

POST /transcribe  multipart: file (WAV, 16 kHz mono, <= MAX_PIECE_S), model, options (JSON string)
  -> {"model": id, "text": str, "words": [[word, start_s, end_s, confidence|null], ...], "model_seconds": float,
      "tokens": [[piece, start_s, end_s, confidence], ...] (optional: sub-word pieces; web turns them into words),
      "truncated": bool (optional: the model hit its output limit and the end of the text is missing; web cuts the piece shorter and retries),
      "notes": [str]}   # times are relative to the start of the piece; web adds the piece offset
GET  /health      -> {"status": "ok", "models": {id: "not_loaded"|"loading"|"ready"|"error: ..."|"not_converted"},
                      "peak_rss_gb": float, "max_piece_s": float}
GET  /models      -> [{"id": ..., "repo": ..., "revision": ..., "options": {...}}]
Engines never touch the database and never cut audio: web owns that.
"""

import io
import json
import os
import resource

import numpy as np
import soundfile as sf
from fastapi import HTTPException

MAX_PIECE_S = float(os.getenv("MAX_PIECE_S", "300"))  # raised only for the Phase 3 no-cut test (PLAN Rev 14)


def peak_rss_gb() -> float:
    """Peak RSS of this process since start (ru_maxrss is KB on Linux); resets when the container restarts."""
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024**2, 3)


def read_piece(data: bytes) -> np.ndarray:
    """float32 mono array from a WAV upload; 400 on anything that is not 16 kHz audio within the piece limit."""
    try:
        x, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
    except Exception as e:
        raise HTTPException(400, f"not readable audio: {e}")
    if sr != 16000:
        raise HTTPException(400, f"expected 16 kHz audio, got {sr} Hz")
    if x.ndim > 1:
        x = x.mean(1)
    if len(x) > MAX_PIECE_S * 16000:
        raise HTTPException(413, f"piece longer than {MAX_PIECE_S:.0f} s")
    return np.ascontiguousarray(x, dtype=np.float32)


def parse_options(raw: str) -> dict:
    try:
        o = json.loads(raw or "{}")
    except json.JSONDecodeError:
        raise HTTPException(422, "options must be a JSON object")
    if not isinstance(o, dict):
        raise HTTPException(422, "options must be a JSON object")
    return o
