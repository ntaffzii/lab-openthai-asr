"""engine-nemo: Typhoon ASR Edge (and OpenThai via its .nemo, for parity with the ONNX engine) through NVIDIA NeMo on CPU."""

import os
import threading
import time
from typing import Literal

import torch
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from huggingface_hub import hf_hub_download

from common import MAX_PIECE_S, parse_options, peak_rss_gb, read_piece

# Pinned revisions (the Hugging Face commit that was read and tested). Change only with a new PLAN.md Rev.
MODELS = {
    "typhoon-asr-edge": dict(
        repo="typhoon-ai/typhoon-asr-edge", revision="da33d5b3ddb219e9151baf2b4429dfe50cfdc0f8", file="typhoon_asr_edge.nemo"
    ),
    "openthai-edge-nemo": dict(
        repo="iapp/OpenThai2.1-ASR-Edge-20261205",
        revision="3791e157165e9f72d1c7010858de5228203be860",
        file="OpenThai2.1-ASR-Edge-20261205.nemo",
    ),
}
FRAME_S = 0.08  # encoder frame = 8 x 10 ms (both models: 8x subsampling, 10 ms hop)

torch.set_num_threads(int(os.getenv("THREADS", "8")))
app = FastAPI(title="engine-nemo")
_models: dict = {}
_state = {k: "not_loaded" for k in MODELS}
_lock = threading.Lock()  # one request at a time: NeMo decoding state is global per model and CPU cores are shared


def _load(mid: str):
    if mid in _models:
        return _models[mid]
    _state[mid] = "loading"
    try:
        from nemo.utils import logging as nemo_logging

        nemo_logging.setLevel(nemo_logging.ERROR)
        from nemo.collections.asr.models import ASRModel

        m = MODELS[mid]
        path = hf_hub_download(m["repo"], m["file"], revision=m["revision"])
        model = ASRModel.restore_from(path, map_location="cpu").eval()
        _models[mid] = model
        _state[mid] = "ready"
        return model
    except Exception as e:
        _state[mid] = f"error: {e}"
        raise


def _tokens(hyp) -> list:
    """[[piece, start_s, end_s, None], ...] from NeMo's "char" timestamps, which are sub-word pieces for this BPE model.
    NeMo's "word" timestamps split on whitespace, which in Thai gives whole phrases, so they are not used."""
    ts = getattr(hyp, "timestamp", None)
    if not isinstance(ts, dict) or not ts.get("char"):
        return []
    out = []
    for c in ts["char"]:
        piece = "".join(c["char"]) if isinstance(c["char"], list) else c["char"]
        s = c["start"] if c.get("start") is not None else c["start_offset"] * FRAME_S
        e = c["end"] if c.get("end") is not None else c["end_offset"] * FRAME_S
        out.append([piece, round(float(s), 3), round(float(e), 3), None])
    return out


@app.get("/health")
def health():
    return {"status": "ok", "models": _state, "peak_rss_gb": peak_rss_gb(), "max_piece_s": MAX_PIECE_S}


@app.get("/models")
def models():
    return [
        dict(id=k, repo=v["repo"], revision=v["revision"], options={"head": ["tdt", "ctc"], "timestamps": [True, False]})
        for k, v in MODELS.items()
    ]


@app.post("/transcribe")
def transcribe(
    file: UploadFile = File(...), model: Literal["typhoon-asr-edge", "openthai-edge-nemo"] = Form(...), options: str = Form("{}")
):
    opts = parse_options(options)
    head = opts.get("head", "tdt")
    if head not in ("tdt", "ctc"):
        raise HTTPException(422, "options.head must be 'tdt' or 'ctc'")
    want_ts = bool(opts.get("timestamps", True))
    audio = read_piece(file.file.read())
    notes = []
    with _lock:
        try:
            m = _load(model)
        except Exception as e:
            raise HTTPException(503, f"model failed to load: {e}")
        # the decoding strategy is a property of the loaded model: set it for every request, not only for ctc
        m.change_decoding_strategy(decoder_type="ctc" if head == "ctc" else "rnnt")
        t0 = time.perf_counter()
        with torch.inference_mode():
            try:
                out = m.transcribe([audio], batch_size=1, timestamps=want_ts, verbose=False)
            except Exception as e:
                if not want_ts:
                    raise HTTPException(500, f"transcribe failed: {e}")
                notes.append(f"timestamps unavailable ({type(e).__name__}: {e}); decoded without")
                out = m.transcribe([audio], batch_size=1, verbose=False)
        dt = time.perf_counter() - t0
    out = out[0] if isinstance(out, tuple) else out
    hyp = out[0]
    tokens = _tokens(hyp) if want_ts else []
    if want_ts and not tokens and not notes:
        notes.append("model returned no timestamps")
    return dict(
        model=model, text=hyp.text if hasattr(hyp, "text") else str(hyp), words=[], tokens=tokens, model_seconds=round(dt, 4), notes=notes
    )
