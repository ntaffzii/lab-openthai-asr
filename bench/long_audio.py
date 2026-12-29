"""One long recording made of FLEURS clips, and how a transcript of it compares with the known clip texts and starts.

  python long_audio.py make 119.8                 -> /results/raw/long/long_119.8.wav and .json (same seed, same file)
  python long_audio.py run 15 openthai-edge typhoon-asr-edge [--keep] [--note "..."]
  python long_audio.py direct http://engine-onnx:8001 openthai-edge 5 [--options '{"head":"tdt"}']
  python long_audio.py score <export.json> <bounds.json> [clip-by-clip hyps.jsonl]
  python long_audio.py --selftest

`run` uploads through the web app (the product path: 28 s pieces, piece offsets, sentence building), waits for each job,
scores the JSON export and saves one row per model in /results/phase3_length.json. Rows already scored are skipped and a
failed row is replaced on retry, so an interrupted run continues where it stopped. The recording is deleted afterwards
unless --keep. `direct` posts the whole file to one engine: the no-cut break-point test (needs MAX_PIECE_S raised on
engine-onnx) or faster-whisper's own long-form windowing (<= 300 s). An HTTP or connection failure is saved as an error
row, not raised. `export.json` is the web's JSON export of that recording. Clips are trimmed of edge silence and joined
with 1 s of silence, so this is easier than natural continuous speech: read the numbers as a length test, not as
real-world accuracy. With the same seed a longer file is a prefix of a shorter one, so lengths compare directly.
"""

import argparse
import json
import os
import sys
import time
from datetime import date

import httpx
import numpy as np
from rapidfuzz.distance import Levenshtein

import score

SRC = "/datasets/fleurs_th_test/manifest.jsonl"
OUT = "/results/raw/long"
RESULTS = "/results/phase3_length.json"
MACHINE = "Ryzen 7 5700X, Docker Desktop (WSL2), 8 threads"
SR, GAP_S = 16000, 1.0


def paths(minutes: float) -> tuple[str, str]:
    stem = f"{OUT}/long_{minutes:g}"
    return stem + ".wav", stem + ".json"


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
    wav, bounds_path = paths(minutes)
    sf.write(wav, np.concatenate(parts), SR, subtype="PCM_16")
    json.dump(bounds, open(bounds_path, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{wav}: {len(bounds)} clips, {t / 60:.1f} min")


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


def summarize(bounds: list, segments: list, alone: dict | None = None) -> dict:
    """CER and start-time errors of one transcript against the known clips. alone: clip-by-clip hyps (optional)."""
    words = [(w[0], w[1]) for s in segments for w in s.get("words") or [] if w[0].strip()]
    errors = start_errors(bounds, words)
    ab = sorted(abs(e) for e in errors)
    by_part = []
    for a, b in [(0, 30), (30, 60), (60, 90), (90, 121)]:  # does quality or timing drift along the file?
        ref = " ".join(c["text"] for c in bounds if a * 60 <= c["start"] < b * 60)
        hyp = " ".join(s["text"] for s in segments if a * 60 <= s["start"] < b * 60)
        if ref:
            by_part.append(dict(minutes=f"{a}-{b}", cer=round(cer(ref, hyp), 2)))
    ref = " ".join(c["text"] for c in bounds)
    out = dict(
        clips=len(bounds),
        sentences=len(segments),
        cer_long=round(cer(ref, " ".join(s["text"] for s in segments)), 2),
        start_matched=len(errors),
    )
    if alone is not None:
        out["cer_same_clips_one_at_a_time"] = round(cer(ref, " ".join(alone[c["id"]] for c in bounds)), 2)
    if ab:
        out |= dict(
            start_median_s=round(float(np.median(ab)), 3),
            start_p90_s=round(ab[int(0.9 * len(ab))], 3),
            start_median_signed_s=round(float(np.median(errors)), 3),
        )
    out["by_part"] = by_part
    return out


def row_key(r: dict) -> tuple:
    return (r.get("mode"), float(r.get("minutes", -1)), r.get("model"), json.dumps(r.get("options", {}), sort_keys=True))


def load_rows() -> list:
    if os.path.exists(RESULTS):
        return json.load(open(RESULTS, encoding="utf-8"))["rows"]
    return []


def already(rows: list, mode: str, minutes: float, model: str, options: dict) -> bool:
    key = (mode, float(minutes), model, json.dumps(options, sort_keys=True))
    return any(row_key(r) == key and r.get("status") in ("ok", "done") for r in rows)  # web rows say "done", direct rows "ok"


def save_row(row: dict):
    rows = [r for r in load_rows() if row_key(r) != row_key(row)]
    rows.append(row)
    rows.sort(key=lambda r: (float(r.get("minutes", 0)), str(r.get("model")), str(r.get("mode"))))
    doc = dict(
        run_date=date.today().isoformat(),
        machine=MACHINE,
        source="bench/long_audio.py: FLEURS th_th test clips joined with 1 s of silence; web rows use the app's 28 s pieces",
        rows=rows,
    )
    json.dump(doc, open(RESULTS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def wait_job(c: httpx.Client, jid: str, rid: str, model: str, minutes: float, options: dict, note: str) -> dict:
    t0, last = time.perf_counter(), -1
    while True:
        j = c.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "error", "cancelled"):
            break
        if j["pieces_done"] != last:
            last = j["pieces_done"]
            print(f"  {model}: {j['status']} {j['pieces_done']}/{j['pieces_total']}", flush=True)
        time.sleep(10)
    row = dict(
        mode="web", minutes=minutes, model=model, options=options, status=j["status"], poll_s=round(time.perf_counter() - t0, 1), note=note
    )
    if j["status"] != "done":
        row["error"] = (j.get("error") or j["status"])[:300]
        return row
    segments = c.get(f"/api/transcripts/{j['transcript_id']}/export", params={"format": "json"}).json()["segments"]
    bounds = json.load(open(paths(minutes)[1], encoding="utf-8"))
    row |= summarize(bounds, segments)
    rec = c.get(f"/api/recordings/{rid}").json()
    t = next(t for t in rec["transcripts"] if t["id"] == j["transcript_id"])
    row["model_s"] = t["elapsed_model_s"]
    row["job_s"] = t["elapsed_total_s"]
    row["x_realtime"] = round(minutes * 60 / t["elapsed_total_s"], 1) if t["elapsed_total_s"] else None
    return row


def run(minutes: float, models: list[str], web: str, keep: bool, head: str, int8: bool, note: str):
    wav, _ = paths(minutes)
    if not os.path.exists(wav):
        make(minutes)
    options = {"head": head, "int8": int8} | (
        {"device": os.environ["DEVICE_TAG"]} if os.environ.get("DEVICE_TAG") else {}
    )  # keeps GPU rows apart from CPU rows
    todo = [m for m in models if not already(load_rows(), "web", minutes, m, options)]
    if not todo:
        print(f"{minutes:g} min: already scored for {', '.join(models)}")
        return
    with httpx.Client(base_url=web, timeout=httpx.Timeout(1800.0, connect=30.0)) as c:
        with open(wav, "rb") as f:
            r = c.post(
                "/api/recordings",
                files={"file": (os.path.basename(wav), f, "audio/wav")},
                data={"title": f"phase3 long {minutes:g} min", "models": todo, "head": head, "int8": str(int8).lower()},
            )
        r.raise_for_status()
        rid, jids = r.json()["recording_id"], r.json()["job_ids"]
        print(f"{minutes:g} min: uploaded {rid}, {len(jids)} jobs", flush=True)
        try:
            for m, jid in zip(todo, jids):
                row = wait_job(c, jid, rid, m, minutes, options, note)
                save_row(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
        finally:
            if not keep:
                c.delete(f"/api/recordings/{rid}")


def direct(base: str, model: str, minutes: float, options: dict, note: str):
    if already(load_rows(), "direct", minutes, model, options):
        print(f"{minutes:g} min {model}: already scored")
        return
    wav, bounds_path = paths(minutes)
    if not os.path.exists(wav):
        make(minutes)
    bounds = json.load(open(bounds_path, encoding="utf-8"))
    row = dict(mode="direct", minutes=minutes, model=model, options=options, note=note)
    try:
        with httpx.Client(base_url=base, timeout=httpx.Timeout(7200.0, connect=30.0)) as c:
            before = c.get("/health").json().get("peak_rss_gb")
            with open(wav, "rb") as f:
                r = c.post(
                    "/transcribe",
                    files={"file": (os.path.basename(wav), f, "audio/wav")},
                    data={"model": model, "options": json.dumps(options)},
                )
            r.raise_for_status()
            j = r.json()
            after = c.get("/health").json().get("peak_rss_gb")
    except httpx.HTTPError as e:  # a 413 (cap), a 500 or a dead container (OOM) is the break-point data, not a crash
        row |= dict(status="error", error=f"{type(e).__name__}: {e}"[:300])
        save_row(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        return
    tokens = j.get("tokens") or j.get("words") or []
    # one pseudo-sentence per timed piece so by_part and the start errors use the engine's own times
    segments = [dict(text=t[0], start=t[1], words=[t]) for t in tokens] or [dict(text=j["text"], start=0.0, words=[])]
    row |= summarize(bounds, segments)
    row |= dict(
        status="ok",
        model_s=j["model_seconds"],
        x_realtime=round(minutes * 60 / j["model_seconds"], 1) if j["model_seconds"] else None,
        engine_peak_rss_gb=after,
        engine_rss_before_gb=before,
    )
    save_row(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)


def report(export_path: str, bounds_path: str, hyps_path: str | None = None):
    bounds = json.load(open(bounds_path, encoding="utf-8"))
    segments = json.load(open(export_path, encoding="utf-8"))["segments"]
    alone = {r["id"]: r["pred_text"] for r in map(json.loads, open(hyps_path, encoding="utf-8"))} if hyps_path else None
    print(json.dumps(summarize(bounds, segments, alone), ensure_ascii=False))


def selftest():
    bounds = [dict(start=0.0, text="สวัสดี ครับ"), dict(start=5.0, text="วันนี้อากาศดี")]
    words = [("สวัสดี", 0.2), ("ครับ", 0.9), ("วันนี้", 5.5), ("อากาศดี", 6.0)]
    assert [round(e, 2) for e in start_errors(bounds, words)] == [0.2, 0.5]
    assert round(cer("กขคง", "กขค"), 2) == 25.0
    assert paths(0.5)[0].endswith("long_0.5.wav") and paths(119.8)[0].endswith("long_119.8.wav")
    bounds2 = [dict(id="a", **bounds[0]), dict(id="b", **bounds[1])]
    segs = [
        dict(text="สวัสดีครับ", start=0.0, words=[["สวัสดี", 0.2, 0.8, None], ["ครับ", 0.9, 1.2, None]]),
        dict(text="วันนี้อากาศดี", start=5.0, words=[["วันนี้", 5.5, 6.0, None], ["อากาศดี", 6.0, 6.8, None]]),
    ]
    s = summarize(bounds2, segs)
    assert s["cer_long"] == 0.0 and s["start_matched"] == 2 and "cer_same_clips_one_at_a_time" not in s
    assert s["start_median_s"] == 0.35
    s2 = summarize(bounds2, [dict(text="สวัสดีครับวันนี้อากาศดี", start=0.0, words=[])])
    assert s2["start_matched"] == 0 and "start_median_s" not in s2
    s3 = summarize(bounds2, segs, alone={"a": "สวัสดี ครับ", "b": "วันนี้อากาศดี"})
    assert s3["cer_same_clips_one_at_a_time"] == 0.0
    ok = dict(mode="web", minutes=15, model="m", options={}, status="ok")
    err = dict(mode="web", minutes=15, model="m", options={}, status="error")
    assert row_key(ok) == row_key(err)
    assert already([ok], "web", 15, "m", {}) and not already([err], "web", 15, "m", {})
    assert not already([ok], "direct", 15, "m", {})
    print("long_audio.py selftest ok")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        selftest()
        sys.exit(0)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("make")
    p.add_argument("minutes", type=float)
    p = sub.add_parser("score")
    p.add_argument("export"), p.add_argument("bounds"), p.add_argument("hyps", nargs="?")
    p = sub.add_parser("run")
    p.add_argument("minutes", type=float)
    p.add_argument("models", nargs="+")
    p.add_argument("--web", default="http://web:8000")
    p.add_argument("--keep", action="store_true")
    p.add_argument("--head", default="tdt", choices=["tdt", "ctc"])
    p.add_argument("--int8", action="store_true")
    p.add_argument("--note", default="")
    p = sub.add_parser("direct")
    p.add_argument("base"), p.add_argument("model"), p.add_argument("minutes", type=float)
    p.add_argument("--options", default="{}")
    p.add_argument("--note", default="")
    a = ap.parse_args()
    if a.cmd == "make":
        make(a.minutes)
    elif a.cmd == "score":
        report(a.export, a.bounds, a.hyps)
    elif a.cmd == "run":
        run(a.minutes, a.models, a.web, a.keep, a.head, a.int8, a.note)
    else:
        direct(a.base, a.model, a.minutes, json.loads(a.options), a.note)
