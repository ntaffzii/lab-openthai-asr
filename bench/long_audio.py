"""One long recording made of FLEURS clips, and how a transcript of it compares with the known clip texts and starts.

  python long_audio.py make 119.8                        -> /results/raw/long/long_119.wav and .json (same seed, same file)
  python long_audio.py score <export.json> <bounds.json> <clip-by-clip hyps.jsonl>
  python long_audio.py --selftest

`export.json` is the web's JSON export of that recording. Clips are trimmed of edge silence and joined with 1 s of silence,
so this is easier than natural continuous speech: read the numbers as a length test, not as real-world accuracy.
"""

import json
import os
import sys

import numpy as np
from rapidfuzz.distance import Levenshtein

import score

SRC = "/datasets/fleurs_th_test/manifest.jsonl"
OUT = "/results/raw/long"
SR, GAP_S = 16000, 1.0


def make(minutes: float, seed: int = 1):
    import soundfile as sf

    rows = [json.loads(line) for line in open(SRC, encoding="utf-8")]
    parts, bounds, t = [], [], 0.0
    # sentences repeat across speakers; all 1021 clips are needed to reach two hours
    for i in np.random.default_rng(seed).permutation(len(rows)):
        r = rows[i]
        x, _ = sf.read(r["audio_filepath"], dtype="float32")
        loud = np.flatnonzero(np.abs(x) > 0.02 * np.abs(x).max())
        x = x[loud[0] : loud[-1] + 1]  # so the boundary is where sound starts
        if len(x) / SR > 30:
            continue
        if t + len(x) / SR + GAP_S > minutes * 60:
            break
        bounds.append(dict(id=r["id"], start=round(t, 3), text=r["text"]))
        parts += [x, np.zeros(int(GAP_S * SR), dtype="float32")]
        t += len(x) / SR + GAP_S
    os.makedirs(OUT, exist_ok=True)
    name = f"{OUT}/long_{int(minutes)}"
    sf.write(name + ".wav", np.concatenate(parts), SR, subtype="PCM_16")
    json.dump(bounds, open(name + ".json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{name}.wav: {len(bounds)} clips, {t / 60:.1f} min")


def cer(ref: str, hyp: str) -> float:
    ref, hyp = score.spoken(ref), score.spoken(hyp)
    return sum(score.edits(ref, hyp)) / len(ref) * 100


def start_errors(bounds: list, words: list) -> list:
    """words: [(text, start_s)]. For each clip: time of the word matched to one of its first 4 characters - clip start."""
    hyp, at = "", []
    for w, s in words:
        w = "".join(w.split())
        hyp += w
        at += [s] * len(w)
    ref, first = "", []
    for c in bounds:
        first.append(len(ref))
        ref += "".join(c["text"].split())
    to_hyp = {}
    for op in Levenshtein.opcodes(ref, hyp):
        if op.tag == "equal":
            to_hyp.update(zip(range(op.src_start, op.src_end), range(op.dest_start, op.dest_end)))
    out = []
    for c, pos in zip(bounds, first):
        near = [to_hyp[pos + k] for k in range(4) if pos + k in to_hyp]
        if near:
            out.append(at[near[0]] - c["start"])
    return out


def report(export_path: str, bounds_path: str, hyps_path: str):
    bounds = json.load(open(bounds_path, encoding="utf-8"))
    segments = json.load(open(export_path, encoding="utf-8"))["segments"]
    alone = {r["id"]: r["pred_text"] for r in map(json.loads, open(hyps_path, encoding="utf-8"))}
    words = [(w[0], w[1]) for s in segments for w in s["words"] if w[0].strip()]
    errors = start_errors(bounds, words)
    ab = sorted(abs(e) for e in errors)
    minutes = [(0, 30), (30, 60), (60, 90), (90, 121)]  # does quality or timing drift along the file?
    by_part = []
    for a, b in minutes:
        ref = " ".join(c["text"] for c in bounds if a * 60 <= c["start"] < b * 60)
        hyp = " ".join(s["text"] for s in segments if a * 60 <= s["start"] < b * 60)
        if ref:
            by_part.append(dict(minutes=f"{a}-{b}", cer=round(cer(ref, hyp), 2)))
    ref = " ".join(c["text"] for c in bounds)
    print(json.dumps(dict(
        clips=len(bounds), sentences=len(segments),
        cer_long=round(cer(ref, " ".join(s["text"] for s in segments)), 2),
        cer_same_clips_one_at_a_time=round(cer(ref, " ".join(alone[c["id"]] for c in bounds)), 2),
        start_matched=len(errors), start_median_s=round(float(np.median(ab)), 3), start_p90_s=round(ab[int(0.9 * len(ab))], 3),
        start_median_signed_s=round(float(np.median(errors)), 3), by_part=by_part,
    ), ensure_ascii=False))


def selftest():
    bounds = [dict(start=0.0, text="สวัสดี ครับ"), dict(start=5.0, text="วันนี้อากาศดี")]
    words = [("สวัสดี", 0.2), ("ครับ", 0.9), ("วันนี้", 5.5), ("อากาศดี", 6.0)]
    assert [round(e, 2) for e in start_errors(bounds, words)] == [0.2, 0.5]
    assert round(cer("กขคง", "กขค"), 2) == 25.0
    print("long_audio.py selftest ok")


if __name__ == "__main__":
    if sys.argv[1] == "--selftest":
        selftest()
    elif sys.argv[1] == "make":
        make(float(sys.argv[2]))
    else:
        report(*sys.argv[2:5])
