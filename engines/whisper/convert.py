"""Download Typhoon Whisper checkpoints at pinned revisions and convert them to CTranslate2 int8 for faster-whisper (CPU).

  python convert.py                          # all three
  python convert.py typhoon-whisper-turbo    # only the ids given
Output: /cache/derived/ct2/<id>-int8/  (+ source.json with repo and revision, written last: it marks a finished conversion)
A finished model is skipped without any download, so running again after an interruption is safe.
Run in the convert image (torch + transformers + ctranslate2). Never loads pickle: weights are safetensors only.
"""

import json
import os
import shutil
import sys

import ctranslate2
from ctranslate2.converters import TransformersConverter
from huggingface_hub import snapshot_download

MODELS = {
    "typhoon-whisper-turbo": ("typhoon-ai/typhoon-whisper-turbo", "3c03fa84c26f172944422ceb8a4e88a2dbc08b10"),
    "typhoon-whisper-large-v3": ("typhoon-ai/typhoon-whisper-large-v3", "748e8a418697d5920e62bced10590072dce90da5"),
    "typhoon-isan-whisper": ("typhoon-ai/typhoon-isan-asr-whisper", "e85580d4824d69cab069ec88008ded9e19ae06cd"),
}
CACHE = os.getenv("HF_HOME", "/cache")
# only weights, config and tokenizer files; pickle artefacts (training_args.bin) are excluded on purpose
ALLOW = ["*.safetensors", "*.json", "*.txt", "README.md", "LICENSE*"]
IGNORE = ["training_args.bin", "*.bin", "*.pt"]

ids = sys.argv[1:] or list(MODELS)
unknown = [i for i in ids if i not in MODELS]
if unknown:
    sys.exit(f"unknown model id: {', '.join(unknown)} (choose from: {', '.join(MODELS)})")

for mid in ids:
    repo, revision = MODELS[mid]
    out = f"{CACHE}/derived/ct2/{mid}-int8"
    if os.path.exists(os.path.join(out, "source.json")):
        print(mid, "already converted")
        continue
    print(mid, "downloading", repo, revision, flush=True)
    snap = snapshot_download(repo, revision=revision, allow_patterns=ALLOW, ignore_patterns=IGNORE)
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
