"""Summarise the Whisper CER runs into results/phase2_whisper.json (run inside the bench image after run_whisper*.sh).

  python whisper_summary.py [--out /results/phase2_whisper.json]

Whisper (faster-whisper int8, greedy, temperature 0) stops at 224 tokens per 30 s window, so a long clip of fast speech
loses its ending when the whole clip is sent in one piece. Every system is therefore scored on the same clips three ways:
all clips, only clips shorter than SHORT_S, and only the rest. Differences against OpenThai are paired bootstraps
(paired.py). Where <run with _int8recut_>.hyps.jsonl exists (long clips decoded again the way the web does, re-cutting
truncated pieces), it is scored on the long clips and on all clips too. Everything goes through score.py.
"""

import argparse
import json
import os
import subprocess
import sys

import soundfile as sf

SHORT_S = 20
RAW = "/results/raw"
SETS = {  # set -> (dataset folder, [(system label, run prefix), ...]); the first run is the reference for paired differences
    "fleurs": (
        "fleurs_th_test",
        [
            ("OpenThai Edge", "openthai_onnx_tdt_fp32_fleurs"),
            ("Typhoon ASR Edge", "typhoon_asr_edge_tdt_fleurs"),
            ("Typhoon Whisper Turbo", "whisper_turbo_int8_fleurs"),
            ("Typhoon Whisper Large-v3", "whisper_large_v3_int8_fleurs"),
        ],
    ),
    "tvspeech": (
        "tvspeech_test",
        [
            ("OpenThai Edge", "openthai_onnx_tdt_fp32_tvspeech"),
            ("Typhoon ASR Edge", "typhoon_asr_edge_tdt_tvspeech"),
            ("Typhoon Whisper Turbo", "whisper_turbo_int8_tvspeech"),
        ],
    ),
    "isan": (
        "isan_test",
        [
            ("OpenThai Edge", "openthai_onnx_tdt_fp32_isan"),
            ("Typhoon ASR Edge", "typhoon_asr_edge_tdt_isan"),
            ("Typhoon Whisper Turbo", "whisper_turbo_int8_isan"),
            ("Typhoon Isan Whisper", "whisper_isan_int8_isan"),
        ],
    ),
}


def py(*args):
    return subprocess.run([sys.executable, *args], check=True, capture_output=True, text=True).stdout


def cut_manifest(src, dst, keep):
    rows = [json.loads(line) for line in open(src, encoding="utf-8")]
    rows = [r for r in rows if keep(sf.info(r["audio_filepath"]).duration)]
    open(dst, "w", encoding="utf-8").writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return len(rows)


def score(run, manifest):
    py("score.py", f"{RAW}/{run}.hyps.jsonl", manifest, "--out", "/tmp/s.json")
    d = json.load(open("/tmp/s.json"))
    return {k: d[k] for k in ("n_clips", "cer", "cer_ci95", "substitutions", "deletions", "insertions", "ref_chars")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="/results/phase2_whisper.json")
    out = {"run_date": "2026-12-29", "short_clip_s": SHORT_S, "sets": {}}
    for name, (folder, systems) in SETS.items():
        full = f"/datasets/{folder}/manifest.jsonl"
        parts = {"all": full, "short": f"/tmp/{name}_short.jsonl", "long": f"/tmp/{name}_long.jsonl"}
        counts = {
            "all": len(open(full, encoding="utf-8").readlines()),
            "short": cut_manifest(full, parts["short"], lambda s: s < SHORT_S),
            "long": cut_manifest(full, parts["long"], lambda s: s >= SHORT_S),
        }
        rows = []
        for label, run in systems:
            row = {"system": label, "run": run, **{part: score(run, parts[part]) for part in ("all", "short", "long")}}
            try:
                speed = json.load(open(f"{RAW}/{run}.speed.json"))
                row["speed"] = {k: speed[k] for k in ("x_realtime_model", "median_s", "p90_s")}
            except (OSError, json.JSONDecodeError):
                row["speed"] = None
            if run.startswith("whisper"):  # the second pass: clips >= SHORT_S again with timestamps on
                merged = run.replace("_int8_", "_int8ts20_")
                row["long_with_timestamps"] = score(merged, parts["long"])
                row["paired_short_vs_openthai"] = json.loads(
                    py("paired.py", f"{RAW}/{run}.hyps.jsonl", f"{RAW}/{systems[0][1]}.hyps.jsonl", parts["short"]).splitlines()[-1]
                )
                recut = run.replace("_int8_", "_int8recut_")
                if os.path.exists(f"{RAW}/{recut}.hyps.jsonl"):
                    row["long_recut"] = score(recut, parts["long"])
                    row["paired_long_recut_vs_openthai"] = json.loads(
                        py("paired.py", f"{RAW}/{recut}.hyps.jsonl", f"{RAW}/{systems[0][1]}.hyps.jsonl", parts["long"]).splitlines()[-1]
                    )
                    row["all_recut"] = score(recut, parts["all"])
                    row["paired_all_recut_vs_openthai"] = json.loads(
                        py("paired.py", f"{RAW}/{recut}.hyps.jsonl", f"{RAW}/{systems[0][1]}.hyps.jsonl", parts["all"]).splitlines()[-1]
                    )
            rows.append(row)
        out["sets"][name] = {"clips": counts, "rows": rows}
    json.dump(out, open(ap.parse_args().out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("written")


if __name__ == "__main__":
    main()
