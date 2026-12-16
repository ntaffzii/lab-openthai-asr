"""Dataset -> manifest JSONL. `python prep_data.py fleurs|tvspeech|isan`  (more sets are added in later phases).

Manifest row: {"id": <file name, joins with hyps>, "audio_filepath", "text" (raw reference), ["text_alt" second spelling], ...}
Datasets are public and used under their own licences (FLEURS CC-BY-4.0; TVSpeech and Isan per their cards). Revisions are pinned.
"""

import csv
import io
import json
import os
import sys
import tarfile

FLEURS_REV = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"
TV_REV = "b5cca17eb2933e96badabb96531545ed1f1bc318"  # typhoon-ai/TVSpeech
ISAN_REV = "dfc7e495b3069940880d184f0acfcc6b3cd4f364"  # typhoon-ai/thai-dialect-isan-dataset
DATA = os.getenv("DATASETS_DIR", "/datasets")


def fleurs():
    from huggingface_hub import hf_hub_download

    out = f"{DATA}/fleurs_th_test"
    os.makedirs(out, exist_ok=True)
    kw = dict(repo_id="google/fleurs", repo_type="dataset", revision=FLEURS_REV)
    tsv = hf_hub_download(filename="data/th_th/test.tsv", **kw)
    meta = {}
    for r in csv.reader(open(tsv, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
        meta[r[1]] = dict(raw=r[2], norm=r[3], gender=r[6])
    if len([f for f in os.listdir(out) if f.endswith(".wav")]) < len(meta):
        tar = hf_hub_download(filename="data/th_th/audio/test.tar.gz", **kw)
        with tarfile.open(tar, "r:gz") as tf:
            for m in tf:
                name = os.path.basename(m.name)
                if m.isfile() and name in meta:
                    with open(os.path.join(out, name), "wb") as f:
                        f.write(tf.extractfile(m).read())
    rows = [
        dict(id=n, audio_filepath=os.path.join(out, n), text=m["raw"], text_norm=m["norm"], gender=m["gender"])
        for n, m in meta.items()
        if os.path.exists(os.path.join(out, n))
    ]
    with open(os.path.join(out, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"fleurs_th_test: {len(rows)} of {len(meta)} clips -> {out}/manifest.jsonl")


def _to_wav16k(audio: dict, path: str):
    """audio: Hugging Face Audio value from parquet: encoded bytes, or a raw float array + sampling_rate (Isan)."""
    import numpy as np
    import soundfile as sf

    if audio.get("bytes"):
        x, sr = sf.read(io.BytesIO(audio["bytes"]), dtype="float32", always_2d=False)
    else:
        x, sr = np.asarray(audio["array"], dtype="float32"), int(audio["sampling_rate"])
    if x.ndim > 1:
        x = x.mean(1)
    if sr != 16000:
        import soxr

        x = soxr.resample(x, sr, 16000)
    sf.write(path, np.asarray(x, dtype="float32"), 16000, subtype="PCM_16")
    return len(x) / 16000


def _parquet_set(name, repo, rev, pattern, make_row):
    """Test-split parquet shards of a Hugging Face dataset -> 16 kHz mono wav files + manifest.jsonl (streamed per row group)."""
    import fnmatch
    import pyarrow.parquet as pq
    from huggingface_hub import HfApi, hf_hub_download

    out = f"{DATA}/{name}"
    os.makedirs(out, exist_ok=True)
    files = sorted(f for f in HfApi().list_repo_files(repo, repo_type="dataset", revision=rev) if fnmatch.fnmatch(f, pattern))
    rows = []
    for f in files:
        pf = pq.ParquetFile(hf_hub_download(repo, f, repo_type="dataset", revision=rev))
        for batch in pf.iter_batches(batch_size=32):
            for r in batch.to_pylist():
                row = make_row(r, len(rows))
                wav = os.path.join(out, row["id"])
                row["duration_s"] = round(_to_wav16k(r["audio"], wav), 2)
                row["audio_filepath"] = wav
                rows.append(row)
    with open(os.path.join(out, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {len(rows)} clips, {sum(r['duration_s'] for r in rows) / 3600:.2f} h -> {out}/manifest.jsonl")


def tvspeech():
    # iApp's tv.jsonl names clips by their row number in this parquet ("0.wav", ...); audio_id joins Typhoon's eval files
    _parquet_set(
        "tvspeech_test",
        "typhoon-ai/TVSpeech",
        TV_REV,
        "data/test-*.parquet",
        lambda r, i: dict(id=f"{i}.wav", audio_id=r["audio_id"], text=r["sentence"]),
    )


def isan():
    # two reference spellings: standard Thai (text) and Isan (text_alt); score.py counts the closer one per clip
    _parquet_set(
        "isan_test",
        "typhoon-ai/thai-dialect-isan-dataset",
        ISAN_REV,
        "data/test-*.parquet",
        lambda r, i: dict(
            id=f"{r['id']}.wav",
            text=r["thai_spelling"],
            text_alt=r["isan_spelling"],
            raw=r["raw"],
            province=r.get("province"),
            gender=r.get("gender"),
        ),
    )


if __name__ == "__main__":
    {"fleurs": fleurs, "tvspeech": tvspeech, "isan": isan}[sys.argv[1] if len(sys.argv) > 1 else "fleurs"]()
