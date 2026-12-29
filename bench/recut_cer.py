"""Decode a manifest the way the web does, including re-cutting pieces Whisper truncated (PLAN Rev 20).

Cuts with audio.pieces, decodes each piece with jobs.transcribe_span and writes {"id", "pred_text", "seconds", "pieces"}
per clip for score.py (pieces = parts actually joined; more than audio.pieces alone gives means a re-cut happened).
Clips already in <out.jsonl> are skipped. Run inside the web image:

  docker compose run --rm --no-deps -v ./bench:/b:ro -v datasets:/datasets:ro -v ./results:/res -e PYTHONPATH=/app web \
      python /b/recut_cer.py typhoon-whisper-turbo /datasets/tvspeech_test/manifest.jsonl /res/raw/<out>.hyps.jsonl \
      [--min-s 20] [--ids 1.wav,2.wav] [--options '{"timestamps": true}'] [--max-s 60]

Typhoon API (public test sets only, the audio leaves this machine; needs the key in .env): model typhoon-api with --max-s 60.
"""

import argparse
import json
import os

import audio
import jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model"), ap.add_argument("manifest"), ap.add_argument("out")
    ap.add_argument("--options", default="{}")
    ap.add_argument("--min-s", type=float, default=0, help="only clips at least this long (seconds)")
    ap.add_argument("--ids", default="", help="only these clip ids, comma separated")
    ap.add_argument(
        "--max-s", type=float, default=audio.PIECE_S, help="longest piece; 60 sends every clip whole, as the first CER runs did"
    )
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.manifest, encoding="utf-8")]
    ids = set(filter(None, a.ids.split(",")))
    seen = set()
    if os.path.exists(a.out):
        done = []
        for line in open(a.out, encoding="utf-8"):
            try:
                done.append(json.loads(line))
            except json.JSONDecodeError:  # cut off by a kill: decode that clip again
                pass
        with open(a.out, "w", encoding="utf-8") as out:
            out.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in done)
        seen = {d["id"] for d in done}
    rows = [r for r in rows if (not a.min_s or r["duration_s"] >= a.min_s) and (not ids or r["id"] in ids) and r["id"] not in seen]
    with open(a.out, "a", encoding="utf-8", buffering=1) as out:
        for n, r in enumerate(rows, 1):
            x = audio.decode(r["audio_filepath"])[0]
            results, seconds = [], 0.0
            spans = audio.pieces(x, max_s=a.max_s)
            for start, end in spans:
                part, s = jobs.transcribe_span(a.model, json.loads(a.options), x, start, end)
                results += part
                seconds += s
            text = " ".join(t[2].strip() for t in results)
            out.write(
                json.dumps(dict(id=r["id"], pred_text=text, seconds=round(seconds, 4), pieces=len(results)), ensure_ascii=False) + "\n"
            )
            print(
                f"{n}/{len(rows)} {r['id']} {len(x) / audio.SR:.1f}s cut {len(spans)} -> {len(results)} pieces, {seconds:.1f}s", flush=True
            )


if __name__ == "__main__":
    main()
