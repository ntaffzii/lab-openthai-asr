"""Phase 4: speed and peak RAM per model setting. Runs on the HOST (needs docker), on a machine that is otherwise idle.

  python bench/speed.py [edge|whisper|native|summary ...]   (default: all, in that order)

Every setting gets its own fresh engine container, so peak RSS belongs to that setting alone; the clips go through
decode_http.py. Each finished run is appended to results/raw/phase4_speed.jsonl and skipped next time, so a run that
was cut off (or a power cut) continues where it stopped. `summary` writes results/phase4_speed.json.
`native` compares iApp's own `edge_onnx.py decode` inside Docker and directly on Windows, same clips and versions.
"""

import json
import os
import re
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "results", "raw", "phase4_speed.jsonl")
OUT = os.path.join(ROOT, "results", "phase4_speed.json")
NATIVE = os.path.join(ROOT, "data", "phase4_native")  # gitignored: model files and clips copied out of the volumes
NAME = "lab-speed"
WARMUP = 3
CLIPS = {"edge": 203, "whisper": 23}  # the first N FLEURS clips; WARMUP of them are not timed
PORT = {"onnx": 8001, "nemo": 8002, "whisper": 8003}
MANIFEST = "/datasets/fleurs_th_test/manifest.jsonl"


def configs():
    """(group, engine, model, threads, options, rounds)"""
    c = [
        ("edge", "onnx", "openthai-edge", t, dict(head=h, int8=q, threads=t), 2)
        for h in ("tdt", "ctc")
        for q in (False, True)
        for t in (1, 4, 8, 16)
    ]
    c += [("edge", "nemo", "typhoon-asr-edge", 8, dict(head="tdt", timestamps=ts), 2) for ts in (False, True)]
    w = [("typhoon-whisper-turbo", t, dict(beam=b)) for t in (8, 16) for b in (1, 5)]
    for m in ("typhoon-whisper-turbo", "typhoon-whisper-large-v3", "typhoon-isan-whisper"):
        w += [(m, 8, dict(beam=1, timestamps=ts)) for ts in ((True,) if "turbo" in m else (False, True))]
    # the plain 8-thread rows are cheap enough for a second round; the others cost up to 15 minutes each
    return c + [("whisper", "whisper", m, t, o, 2 if (t, o["beam"], o.get("timestamps", False)) == (8, 1, False) else 1) for m, t, o in w]


def sh(*a, check=True):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    r = subprocess.run(a, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise RuntimeError(f"{' '.join(a)}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r.stdout


def host_load():
    """Mean % of all 16 logical CPUs in use over 5 seconds, before our own work starts."""
    v = re.findall(r'^"[^"]+","([\d.]+)"', sh("typeperf", r"\Processor(_Total)\% Processor Time", "-sc", "5"), re.M)
    return round(statistics.mean(map(float, v)), 1)


def done():
    if not os.path.exists(RAW):
        return []
    return [json.loads(x) for x in open(RAW, encoding="utf-8") if x.strip().endswith("}")]


def save(row):
    with open(RAW, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(
        time.strftime("%H:%M:%S"),
        row["key"],
        f"{row['x_realtime']}x",
        f"rss {row.get('peak_rss_gb')}",
        f"load {row['load_before']}%",
        flush=True,
    )


def bench(*cmd):
    return sh("docker", "compose", "--profile", "bench", "run", "--rm", "--no-deps", "-T", "bench", "python", *cmd)


def run_http(group):
    todo = [(c, r) for r in (1, 2) for c in (configs() if r == 1 else configs()[::-1]) if c[0] == group and r <= c[5]]
    seen = {d["key"] for d in done()}
    for (_, engine, model, threads, options, _), rnd in todo:
        key = f"{model}|{threads}t|{json.dumps(options, sort_keys=True)}|r{rnd}"
        if key in seen:
            continue
        sh("docker", "rm", "-f", NAME, check=False)
        sh("docker", "compose", "run", "-d", "--no-deps", "--name", NAME, "-e", f"THREADS={threads}", f"engine-{engine}")
        try:
            url = f"http://{NAME}:{PORT[engine]}"
            bench(
                "-c", f"import time,httpx\nfor _ in range(60):\n  try: httpx.get('{url}/health'); break\n  except Exception: time.sleep(1)"
            )
            load = host_load()
            t0 = time.time()
            out = bench("decode_http.py", url, model, MANIFEST, "/tmp/o.jsonl", "--limit", str(CLIPS[group]),
                        "--warmup", str(WARMUP), "--options", json.dumps(options))  # fmt: skip
            s = json.loads(out.strip().splitlines()[-1])
            h = json.loads(bench("-c", f"import httpx; print(httpx.get('{url}/health').text)").strip().splitlines()[-1])
        finally:
            sh("docker", "rm", "-f", NAME, check=False)
        save(dict(key=key, kind="http", model=model, threads=threads, options=options, round=rnd, load_before=load,
                  x_realtime=s["x_realtime_model"], median_s=s["median_s"], p90_s=s["p90_s"], clips=s["timed_clips"],
                  audio_s=s["audio_s"], empty=s["empty"], peak_rss_gb=h["peak_rss_gb"], wall_s=round(time.time() - t0)))  # fmt: skip


def run_native():
    """Same vendor script, clips, onnxruntime and thread count; only the operating system layer differs."""
    seen = {d["key"] for d in done()}
    src = "/cache/hub/models--iapp--OpenThai2.1-ASR-Edge-20261205/snapshots/3791e157165e9f72d1c7010858de5228203be860/onnx"
    n = CLIPS["edge"]
    if not os.path.exists(os.path.join(NATIVE, "win.jsonl")):
        os.makedirs(NATIVE, exist_ok=True)
        py = (
            "import json,os,shutil\n"
            f"os.makedirs('/n/wav',exist_ok=True); shutil.copytree('{src}','/n/onnx',dirs_exist_ok=True)\n"
            f"rows=[json.loads(x) for x in open('{MANIFEST}',encoding='utf-8')][:{n}]\n"
            "for r in rows: shutil.copy(r['audio_filepath'],'/n/wav/'+r['id'])\n"
            f"for f,b in (('linux','/tmp/n/wav/'),('win','{NATIVE.replace(os.sep, '/')}/wav/')):\n"
            "  open(f'/n/{f}.jsonl','w',encoding='utf-8').writelines(json.dumps(dict(audio_filepath=b+r['id']))+'\\n' for r in rows)\n"
        )
        sh("docker", "compose", "--profile", "bench", "run", "--rm", "--no-deps", "-T", "-v", f"{NATIVE}:/n", "bench", "python", "-c", py)
    want = json.loads(re.search(r"\{.*\}", sh("docker", "compose", "exec", "-T", "engine-onnx", "python", "-c",
        "import json,numpy,onnxruntime as o,sentencepiece as s,soundfile as f;"
        "print(json.dumps({'numpy':numpy.__version__,'onnxruntime':o.__version__,'sentencepiece':s.__version__,'soundfile':f.__version__}))")).group())  # fmt: skip
    pins = [f"{k}=={v}" for k, v in want.items()]
    uv = ["uv", "run", "--no-project", "--python", "3.12"] + [x for p in pins for x in ("--with", p)] + ["python", "-I"]
    for rnd in (1, 2, 3):
        for head in ("tdt", "ctc"):
            for where in ("docker", "native"):
                key = f"{where}|{head}|8t|r{rnd}"
                if key in seen:
                    continue
                args = ["--head", head, "--threads", "8"]
                load = host_load()
                if where == "native":
                    d = NATIVE
                    out = sh(*uv, f"{d}/onnx/edge_onnx.py", "decode", f"{d}/onnx", f"{d}/win.jsonl", f"{d}/out_{head}_win.jsonl", *args)
                else:  # copy to the container's own disk first: the Windows bind mount is slow
                    out = sh("docker", "compose", "run", "--rm", "--no-deps", "-T", "-v", f"{NATIVE}:/n", "engine-onnx", "sh", "-c",
                             "cp -r /n /tmp/n && python /tmp/n/onnx/edge_onnx.py decode /tmp/n/onnx /tmp/n/linux.jsonl "
                             f"/n/out_{head}_docker.jsonl {' '.join(args)}")  # fmt: skip
                s = json.loads(out.strip().splitlines()[-1])
                save(dict(key=key, kind="native", where=where, head=head, threads=8, round=rnd, load_before=load, versions=want,
                          x_realtime=s["x_real_time"], median_s=s["median_s_per_clip"], p90_s=s["p90_s_per_clip"], clips=s["clips"],
                          audio_s=s["audio_s"], empty=s["empty"]))  # fmt: skip


def summary():
    groups = {}
    for d in done():
        groups.setdefault(d["key"].rsplit("|", 1)[0], []).append(d)
    rows = []
    for runs in groups.values():
        a = runs[0]
        xs = [r["x_realtime"] for r in runs]
        row = {k: a[k] for k in ("kind", "model", "where", "head", "threads", "options", "clips", "audio_s") if k in a}
        row.update(x_realtime=round(statistics.median(xs), 1), x_runs=xs, median_s=round(statistics.median(r["median_s"] for r in runs), 4),
                   p90_s=round(statistics.median(r["p90_s"] for r in runs), 4), empty=max(r["empty"] for r in runs),
                   load_before_max=max(r["load_before"] for r in runs))  # fmt: skip
        if "peak_rss_gb" in a:
            row["peak_rss_gb"] = max(r["peak_rss_gb"] for r in runs)
        rows.append(row)
    res = dict(
        run_date=time.strftime("%Y-%m-%d"),
        machine="Ryzen 7 5700X (8 cores / 16 threads), 32 GB RAM, Docker on WSL2, CPU only",
        dataset="google/fleurs th_th test: first 203 clips (edge models) or first 23 (Whisper), 3 warm-up clips not timed (native rows time all 203)",
        note="x_realtime = audio seconds / model seconds, one clip at a time; median of x_runs. peak_rss_gb = engine process, fresh container per run. "
        "load_before_max = host CPU % just before each run (other programs and containers of the user stayed running).",
        rows=rows,
    )
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(res, ensure_ascii=False, indent=2) + "\n")
    print(OUT, len(rows), "rows")


if __name__ == "__main__":
    for step in sys.argv[1:] or ["edge", "whisper", "native", "summary"]:
        {"edge": lambda: run_http("edge"), "whisper": lambda: run_http("whisper"), "native": run_native, "summary": summary}[step]()
