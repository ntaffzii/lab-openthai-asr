"""Why does Whisper break through the web but not when the engine gets the whole file? (PLAN Rev 19)

Cuts the same long_<minutes>.wav the way the web does, but with a chosen piece length, posts every piece to
engine-whisper and scores the joined text. Run inside the web image (it has web/audio.py):

  docker compose run --rm --no-deps -v ./bench:/b:ro -v ./results:/res -e RES=/res -e PYTHONPATH=/app web \
      python /b/whisper_pieces.py 5 typhoon-whisper-turbo 28:ts 28:text 20:ts 10:ts

Each case is <piece seconds>:<ts|text|tsfb|textfb> (ts = word timestamps on, as the web asks; fb = temperature fallback on). Output rows go to
{RES}/whisper_pieces.json; texts per piece to {RES}/raw/whisper_pieces/.
"""

import json
import os
import sys
import time
import wave

import httpx
import numpy as np

import audio
import score

URL = os.getenv("ENGINE_WHISPER_URL", "http://engine-whisper:8003")
RES = os.getenv("RES", "/results")
LONG = f"{RES}/raw/long"
OUT = f"{RES}/whisper_pieces.json"


def run(minutes: float, model: str, max_s: float, kind: str) -> dict:
    opts = {"timestamps": kind != "text", "fallback": kind.endswith("fb")}
    with wave.open(f"{LONG}/long_{minutes:g}.wav") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768
    bounds = json.load(open(f"{LONG}/long_{minutes:g}.json", encoding="utf-8"))
    ref = score.spoken(" ".join(c["text"] for c in bounds))
    spans = audio.pieces(x, max_s)
    texts, mism, t0 = [], 0, time.perf_counter()
    with httpx.Client(base_url=URL, timeout=httpx.Timeout(3600.0, connect=30.0)) as c:
        for a, b in spans:
            r = c.post(
                "/transcribe",
                files={"file": ("p.wav", audio.wav_bytes(x[a:b]), "audio/wav")},
                data={"model": model, "options": json.dumps(opts)},
            )
            r.raise_for_status()
            j = r.json()
            texts.append(j["text"])
            if opts["timestamps"]:
                mism += "".join(w[0] for w in j["words"]).replace(" ", "") != j["text"].replace(" ", "")  # web then keeps the piece untimed
    hyp = score.spoken(" ".join(texts))
    e = sum(score.edits(ref, hyp))
    lens = sorted(len(t) for t in texts)
    row = dict(
        minutes=minutes,
        model=model,
        piece_s=max_s,
        kind=kind,
        pieces=len(spans),
        words_not_spelling_text=mism,
        cer=round(e / len(ref) * 100, 2),
        seconds=round(time.perf_counter() - t0, 1),
        longest_piece_text_chars=lens[-1],
        median_piece_text_chars=lens[len(lens) // 2],
    )
    os.makedirs(f"{LONG}/../whisper_pieces", exist_ok=True)
    name = f"{LONG}/../whisper_pieces/{model}_{minutes:g}_{max_s:g}_{kind}.json"
    json.dump(
        [dict(span=[a / 16000, b / 16000], text=t) for (a, b), t in zip(spans, texts)],
        open(name, "w", encoding="utf-8"),
        ensure_ascii=False,
    )
    return row


if __name__ == "__main__":
    minutes, model, *cases = sys.argv[1:]
    rows = json.load(open(OUT)) if os.path.exists(OUT) else []
    for case in cases:
        s, kind = case.split(":")
        row = run(float(minutes), model, float(s), kind)
        rows.append(row)
        json.dump(rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(json.dumps(row, ensure_ascii=False), flush=True)
