"""Dataset -> manifest JSONL. `python prep_data.py fleurs`  (more sets are added in later phases).

Manifest row: {"id": <file name, joins with hyps>, "audio_filepath", "text" (raw reference), "text_norm", "gender"}
Datasets are public and used under their own licences (FLEURS: CC-BY-4.0). Revisions are pinned.
"""
import csv, json, os, sys, tarfile

FLEURS_REV = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"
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
    rows = [dict(id=n, audio_filepath=os.path.join(out, n), text=m["raw"], text_norm=m["norm"], gender=m["gender"])
            for n, m in meta.items() if os.path.exists(os.path.join(out, n))]
    with open(os.path.join(out, "manifest.jsonl"), "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"fleurs_th_test: {len(rows)} of {len(meta)} clips -> {out}/manifest.jsonl")


if __name__ == "__main__":
    {"fleurs": fleurs}[sys.argv[1] if len(sys.argv) > 1 else "fleurs"]()
