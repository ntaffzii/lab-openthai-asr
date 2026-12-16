"""Convert the downloaded Typhoon Whisper checkpoints to CTranslate2 int8 for faster-whisper (CPU).

  python convert.py            # all three; skips ones already converted
Output: /cache/derived/ct2/<id>-int8/  (+ source.json with repo and the Hugging Face revision that was converted)
Run in the convert image (torch + transformers + ctranslate2). Never loads pickle: weights are safetensors only.
"""

import glob
import json
import os
import shutil

import ctranslate2
from ctranslate2.converters import TransformersConverter

MODELS = {
    "typhoon-whisper-turbo": "typhoon-ai/typhoon-whisper-turbo",
    "typhoon-whisper-large-v3": "typhoon-ai/typhoon-whisper-large-v3",
    "typhoon-isan-whisper": "typhoon-ai/typhoon-isan-asr-whisper",
}
CACHE = os.getenv("HF_HOME", "/cache")

for mid, repo in MODELS.items():
    snap = glob.glob(f"{CACHE}/hub/models--{repo.replace('/', '--')}/snapshots/*")
    assert len(snap) == 1, f"{repo}: expected exactly one snapshot, found {snap}"
    snap = snap[0]
    revision = os.path.basename(snap)
    out = f"{CACHE}/derived/ct2/{mid}-int8"
    if os.path.exists(os.path.join(out, "model.bin")):
        print(mid, "already converted")
        continue
    if not os.path.exists(os.path.join(snap, "tokenizer.json")):
        # some repos ship only vocab.json + merges.txt: build tokenizer.json (faster-whisper needs it) in a writable copy
        from transformers import WhisperTokenizerFast

        work = f"{CACHE}/derived/ct2/_src_{mid}"
        shutil.rmtree(work, ignore_errors=True)
        shutil.copytree(snap, work, symlinks=False)
        WhisperTokenizerFast.from_pretrained(work).backend_tokenizer.save(os.path.join(work, "tokenizer.json"))
        src = work
    else:
        src = snap
    copy = [f for f in ("tokenizer.json", "preprocessor_config.json") if os.path.exists(os.path.join(src, f))]
    print(mid, "converting from", src, "copy", copy, flush=True)
    TransformersConverter(src, copy_files=copy, low_cpu_mem_usage=True).convert(out, quantization="int8", force=True)
    json.dump(
        dict(id=mid, repo=repo, revision=revision, quantization="int8", ctranslate2=ctranslate2.__version__),
        open(os.path.join(out, "source.json"), "w"),
        indent=1,
    )
    shutil.rmtree(f"{CACHE}/derived/ct2/_src_{mid}", ignore_errors=True)
    print(mid, "done:", sorted(os.listdir(out)), flush=True)
