"""Smoke test for one engine over HTTP: python smoke_engine.py <base_url> <model> <manifest.jsonl> [--n 40] [--heads tdt,ctc]

Sends the first N manifest clips to POST /transcribe, prints the first results, timestamps found, speed, and a ROUGH CER
(whitespace/punctuation stripped only - NOT the benchmark scorer; never quote it as a benchmark number).
Needs: pip install httpx jiwer
"""

import argparse
import json
import re
import statistics
import sys
import time

import httpx
import jiwer


def rough(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s.lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base"), ap.add_argument("model"), ap.add_argument("manifest")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--heads", default="tdt,ctc")
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.manifest, encoding="utf-8")][: a.n]
    with httpx.Client(base_url=a.base, timeout=600) as c:
        print("health:", c.get("/health").json())
        for head in a.heads.split(","):
            refs, hyps, secs, dur, n_words, notes = [], [], [], 0.0, 0, set()
            wall0 = time.perf_counter()
            for i, r in enumerate(rows):
                with open(r["audio_filepath"], "rb") as f:
                    resp = c.post(
                        "/transcribe",
                        files={"file": (r["file_name"], f, "audio/wav")},
                        data={"model": a.model, "options": json.dumps({"head": head, "timestamps": True})},
                    )
                if resp.status_code != 200:
                    sys.exit(f"{head} clip {i}: HTTP {resp.status_code} {resp.text[:300]}")
                j = resp.json()
                refs.append(rough(r["text_norm"]))
                hyps.append(rough(j["text"]))
                secs.append(j["model_seconds"])
                n_words += len(j["words"])
                notes.update(j["notes"])
                import soundfile as sf

                dur += sf.info(r["audio_filepath"]).duration
                if i < 2:
                    print(f"[{head}] REF: {r['text']}\n[{head}] HYP: {j['text']}\n[{head}] words[:4]: {j['words'][:4]}")
            wall = time.perf_counter() - wall0
            print(
                json.dumps(
                    dict(
                        model=a.model,
                        head=head,
                        clips=len(rows),
                        audio_s=round(dur, 1),
                        model_s=round(sum(secs), 2),
                        x_realtime_model=round(dur / sum(secs), 1),
                        x_realtime_wall=round(dur / wall, 1),
                        median_s=round(statistics.median(secs), 4),
                        words_total=n_words,
                        notes=sorted(notes),
                        rough_cer_pct=round(jiwer.cer(refs, hyps) * 100, 2),
                    )
                )
            )


if __name__ == "__main__":
    main()
