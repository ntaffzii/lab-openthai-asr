"""Decode a manifest through one engine over HTTP, one clip at a time, in manifest order.

  python decode_http.py <base_url> <model> <manifest.jsonl> <out.jsonl> [--options '{"head":"tdt"}'] [--limit N]

Writes {"id", "pred_text", "seconds"} per clip (seconds = model time reported by the engine, file I/O and HTTP excluded)
and prints a JSON summary of the clips decoded in this run. Output feeds score.py unchanged.
Clips already in <out.jsonl> are skipped, so an interrupted run continues where it stopped.
"""

import argparse
import json
import os
import statistics
import sys
import time

import httpx
import soundfile as sf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base"), ap.add_argument("model"), ap.add_argument("manifest"), ap.add_argument("out")
    ap.add_argument("--options", default="{}")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--min-s", type=float, default=0, help="only clips at least this long (seconds)")
    ap.add_argument("--warmup", type=int, default=3, help="clips decoded first and not timed (first call loads the model)")
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.manifest, encoding="utf-8")]
    if a.limit:
        rows = rows[: a.limit]
    if a.min_s:
        rows = [r for r in rows if sf.info(r["audio_filepath"]).duration >= a.min_s]
    done = []
    if os.path.exists(a.out):
        for line in open(a.out, encoding="utf-8"):
            try:
                done.append(json.loads(line))
            except json.JSONDecodeError:  # cut off by a kill: decode that clip again
                pass
        with open(a.out, "w", encoding="utf-8") as out:
            out.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in done)
    seen = {d["id"] for d in done}
    rows = [r for r in rows if r["id"] not in seen]
    secs, dur, empty, notes = [], 0.0, 0, set()
    wall0 = None
    with httpx.Client(base_url=a.base, timeout=1800) as c, open(a.out, "a", encoding="utf-8", buffering=1) as out:
        for i, r in enumerate(rows):
            if i == a.warmup:
                wall0 = time.perf_counter()
            with open(r["audio_filepath"], "rb") as f:
                resp = c.post("/transcribe", files={"file": (r["id"], f, "audio/wav")}, data={"model": a.model, "options": a.options})
            resp.raise_for_status()
            j = resp.json()
            out.write(json.dumps(dict(id=r["id"], pred_text=j["text"], seconds=j["model_seconds"]), ensure_ascii=False) + "\n")
            notes.update(j.get("notes", []))
            if i >= a.warmup:
                secs.append(j["model_seconds"])
                dur += sf.info(r["audio_filepath"]).duration
                empty += not j["text"].strip()
    if not secs:
        print(f"{len(seen)} clips already done, {len(rows)} decoded now (too few to time)", file=sys.stderr)
        return
    wall = time.perf_counter() - wall0
    print(
        json.dumps(
            dict(
                model=a.model,
                options=json.loads(a.options),
                clips=len(rows),
                timed_clips=len(secs),
                audio_s=round(dur, 1),
                model_s=round(sum(secs), 2),
                x_realtime_model=round(dur / sum(secs), 1),
                x_realtime_wall=round(dur / wall, 1),
                median_s=round(statistics.median(secs), 4),
                p90_s=round(sorted(secs)[int(0.9 * len(secs))], 4),
                empty=empty,
                notes=sorted(notes),
            )
        )
    )


if __name__ == "__main__":
    main()
