"""engine-onnx: OpenThai2.1 ASR Edge on onnxruntime (CPU), through iApp's own EdgeASR class (onnx/edge_onnx.py).

edge_onnx.py is third-party code: it was read in full on 2026-12-16 (local file I/O + onnxruntime only) and is loaded only
when its sha256 equals the reviewed one below. int8 graphs are not shipped by iApp: they are produced once with iApp's
own `quantize` into a derived directory of the hf-cache volume.
"""

import hashlib
import importlib.util
import os
import threading
import time
import types
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from huggingface_hub import snapshot_download

from asr import transcribe_timed
from common import MAX_PIECE_S, parse_options, peak_rss_gb, read_piece

REPO = "iapp/OpenThai2.1-ASR-Edge-20261205"
REVISION = "3791e157165e9f72d1c7010858de5228203be860"
REVIEWED_SHA256 = "0a488a017a038a6f45a40e1bcb0d5ce9dc7ac7d9f0051e29fa5f414bcb976078"  # onnx/edge_onnx.py at REVISION
MODEL_ID = "openthai-edge"
DEFAULT_THREADS = int(os.getenv("THREADS", "8"))

app = FastAPI(title="engine-onnx")
_lock = threading.Lock()  # one request at a time: CPU cores are shared and timings must stay meaningful
_asr: dict = {}
_state = {"module": "not_loaded", "sessions": []}
_edge = None
_dirs: dict = {}


def _module_and_dir():
    global _edge
    if _edge is None:
        root = snapshot_download(REPO, revision=REVISION, allow_patterns=["onnx/*"])
        d = os.path.join(root, "onnx")
        src = os.path.join(d, "edge_onnx.py")
        got = hashlib.sha256(open(src, "rb").read()).hexdigest()
        if got != REVIEWED_SHA256:
            raise RuntimeError(f"edge_onnx.py changed since it was reviewed (sha256 {got}); read it again before running")
        spec = importlib.util.spec_from_file_location("edge_onnx", src)
        _edge = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_edge)
        _dirs["fp32"] = d
        _state["module"] = "ready"
    return _edge, _dirs["fp32"]


def _int8_dir(edge, fp32_dir):
    """A directory with the fp32 graphs plus *.int8.onnx made by iApp's quantize(); created once, kept in the volume."""
    d = f"/cache/derived/openthai-onnx-{REVISION[:8]}"
    if not os.path.exists(os.path.join(d, "encoder.int8.onnx")):
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(fp32_dir):
            if f not in ("edge_onnx.py", "__pycache__") and not os.path.exists(os.path.join(d, f)):
                os.symlink(os.path.realpath(os.path.join(fp32_dir, f)), os.path.join(d, f))
        edge.quantize(types.SimpleNamespace(dir=d, ops="MatMul"))
        # quantize wrote next to symlinks' directory (d), so the graphs live in the volume, not in the HF snapshot
    return d


def _get(head: str, int8: bool, threads: int):
    edge, fp32_dir = _module_and_dir()
    key = (head, int8, threads)
    if key not in _asr:
        d = _int8_dir(edge, fp32_dir) if int8 else fp32_dir
        _asr[key] = edge.EdgeASR(d, head=head, int8=int8, threads=threads)
        _state["sessions"] = [f"{h}/{'int8' if i else 'fp32'}/{t}t" for h, i, t in _asr]
    return _asr[key]


@app.get("/health")
def health():
    return {
        "status": "ok",
        "models": {MODEL_ID: _state["module"]},
        "sessions": _state["sessions"],
        "peak_rss_gb": peak_rss_gb(),
        "max_piece_s": MAX_PIECE_S,
    }


@app.get("/models")
def models():
    return [
        dict(
            id=MODEL_ID,
            repo=REPO,
            revision=REVISION,
            options={"head": ["tdt", "ctc"], "int8": [False, True], "threads": f"1-16 (default {DEFAULT_THREADS})"},
        )
    ]


@app.post("/transcribe")
def transcribe(file: UploadFile = File(...), model: Literal["openthai-edge"] = Form(...), options: str = Form("{}")):
    opts = parse_options(options)
    head = opts.get("head", "tdt")
    int8 = bool(opts.get("int8", False))
    threads = int(opts.get("threads", DEFAULT_THREADS))
    if head not in ("tdt", "ctc") or not 1 <= threads <= 32:
        raise HTTPException(422, "options.head must be 'tdt' or 'ctc' and options.threads 1-32")
    audio = read_piece(file.file.read())
    with _lock:
        try:
            asr = _get(head, int8, threads)
        except Exception as e:
            raise HTTPException(503, f"model failed to load: {e}")
        t0 = time.perf_counter()
        text, tokens = transcribe_timed(asr, audio) if opts.get("timestamps", True) else (asr.transcribe(audio), [])
        dt = time.perf_counter() - t0
    return dict(model=MODEL_ID, text=text, words=[], tokens=tokens, model_seconds=round(dt, 4), notes=[])
