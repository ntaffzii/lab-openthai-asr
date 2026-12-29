"""engine-whisper: Typhoon Whisper Turbo / Large-v3 / Isan through faster-whisper (CTranslate2 int8, CPU).

The checkpoints are converted once by convert.py into /cache/derived/ct2/<id>-int8 (source.json records the revision
and is written last: without it the model counts as not converted).
Decoding mirrors the model cards' Hugging Face pipeline as closely as faster-whisper allows: language th, greedy
(beam 1) unless options.beam, temperature 0 (no fallback), no previous-text conditioning, no VAD.
A piece whose text hits Whisper's token cap is reported as "truncated" (its ending is missing); web cuts it shorter.
Timestamp tokens are never generated: with them (and with word times) a piece that ends in silence loops on filler
(PLAN Rev 19). Text comes from a plain decode; word times from aligning that text to the audio (PLAN Rev 28). Audio
longer than one 30 s window (never sent by web) still gets a second decode, cut at the length of the text.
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
WINDOW_S = 30  # Whisper always hears one window of this length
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

        class Model(WhisperModel):
            def encode(self, features):  # keep the last encoder output: aligning needs it, and encoding is the slow part
                self.encoded = super().encode(features)
                return self.encoded

        path = f"{DERIVED}/{mid}-int8"
        if not _converted(mid):
            raise RuntimeError(f"{path} missing: run the convert image first")
        _state[mid] = "loading"
        try:
            _models[mid] = Model(path, device=DEVICE, compute_type="int8", cpu_threads=THREADS, num_workers=1)
            _state[mid] = "ready"
        except Exception as e:
            _state[mid] = f"error: {e}"
            raise
    return _models[mid]


def _align(m, segs: list, samples: int) -> list:
    """(word, start, end, probability) for text just decoded from one window, without decoding again. Same post-processing
    as faster-whisper's own word_timestamps. Uses its internals: the version is pinned in requirements.lock."""
    from faster_whisper.tokenizer import Tokenizer

    if not segs:
        return []
    window = [dict(seek=0, start=0.0, end=samples / 16000, tokens=s.tokens) for s in segs]
    tokenizer = Tokenizer(m.hf_tokenizer, True, task="transcribe", language="th")
    m.add_word_timestamps([window], tokenizer, m.encoded, samples // 160, "\"'“¿([{-", "\"'.。,，!！?？:：”)]}、", 0.0)
    return [(w["word"], w["start"], w["end"], w["probability"]) for s in window for w in s["words"]]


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
            if len(audio) <= WINDOW_S * 16000:
                keep = _align(m, text_segs, len(audio))
            else:
                # The word-timestamp decode of the same audio spells the same text plus a made-up tail after the speech ends
                # ("สวัสดีครับ", "อ่ะ", or one word repeated to the token limit): keep only as many words as the clean text has.
                keep, n = [], len(text.replace(" ", ""))
                for w in (w for s in decode(True) for w in s.words or []):
                    if n <= 0:
                        break
                    keep.append((w.word, w.start, w.end, w.probability))
                    n -= len(w.word.replace(" ", ""))
            words = [[w, *(round(float(v), 3) for v in times)] for w, *times in keep]
        dt = time.perf_counter() - t0
    return dict(
        model=model,
        text=text,
        words=words,
        truncated=truncated,
        model_seconds=round(dt, 4),
        notes=[] if want_ts else ["no timestamps requested"],
    )


def _selftest():
    """No speech needed: a stub aligner, one text token per 0.1 s. Fails if a faster-whisper update breaks what _align relies on."""
    import inspect
    from types import SimpleNamespace as NS

    from faster_whisper import WhisperModel
    from faster_whisper.tokenizer import Tokenizer
    from tokenizers import Tokenizer as HfTokenizer

    assert "self.encode(" in inspect.getsource(WhisperModel.generate_segments)  # Model.encode must see the output
    m = WhisperModel.__new__(WhisperModel)
    m.hf_tokenizer = HfTokenizer.from_file(f"{DERIVED}/{IDS[0]}-int8/tokenizer.json")
    m.frames_per_second, m.tokens_per_second, m.encoded = 100, 50, None
    m.model = NS(
        align=lambda _enc, _sot, texts, _frames, **_: [
            NS(text_token_probs=[0.9] * len(t), alignments=[(i, i * 5) for i in range(len(t) + 1)]) for t in texts
        ]
    )
    text = "สวัสดีครับ วันนี้ทดสอบ hello"
    tokens = Tokenizer(m.hf_tokenizer, True, task="transcribe", language="th").encode(text)
    words = _align(m, [NS(tokens=tokens)], 20 * 16000)
    assert "".join(w[0] for w in words) == text, words
    assert all(a[1] <= a[2] <= b[1] + 1e-6 for a, b in zip(words, words[1:])) and words[-1][2] <= len(tokens) * 0.1 + 1e-6, words
    assert _align(m, [], 16000) == []
    print("server.py selftest ok")


if __name__ == "__main__":
    _selftest()
