"""Score the Typhoon API runs into results/typhoon_api.json (inside the bench image, after recut_cer.py with model typhoon-api).

python typhoon_api_summary.py <run date>

The service can change without notice, so the numbers hold for the run date only. Differences are paired bootstraps
(paired.py): API minus the other system on the same clips, negative = the API is better.
"""

import json
import statistics
import subprocess
import sys

RAW = "/results/raw"
SETS = {"fleurs": "fleurs_th_test", "tvspeech": "tvspeech_test", "isan": "isan_test"}
OTHERS = {"openthai": "openthai_onnx_tdt_fp32", "typhoon_edge": "typhoon_asr_edge_tdt"}


def last_json(*args):
    return json.loads(subprocess.run([sys.executable, *args], check=True, capture_output=True, text=True).stdout.splitlines()[-1])


out = dict(
    run_date=sys.argv[1],
    model="typhoon-asr-realtime at api.opentyphoon.ai",
    note="whole clips, one request at a time; round trip includes the network, it is not model speed",
    sets={},
)
for name, folder in SETS.items():
    run, manifest = f"{RAW}/typhoon_api_{name}.hyps.jsonl", f"/datasets/{folder}/manifest.jsonl"
    seconds = [json.loads(line)["seconds"] for line in open(run, encoding="utf-8")]
    subprocess.run([sys.executable, "score.py", run, manifest, "--out", "/tmp/s.json"], check=True, stdout=subprocess.DEVNULL)
    s = json.load(open("/tmp/s.json"))
    assert s["n_clips"] == len(open(manifest, encoding="utf-8").readlines()), f"{name}: run is not complete"
    out["sets"][name] = {k: s[k] for k in ("n_clips", "cer", "cer_ci95", "substitutions", "deletions", "insertions")} | dict(
        median_round_trip_s=round(statistics.median(seconds), 2),
        **{f"vs_{k}": last_json("paired.py", run, f"{RAW}/{other}_{name}.hyps.jsonl", manifest) for k, other in OTHERS.items()},
    )
json.dump(out, open("/results/typhoon_api.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False))
