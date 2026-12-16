"""Download the three Typhoon Whisper checkpoints at pinned revisions into the hf-cache volume.
Only weights + config + tokenizer files; pickle artefacts (training_args.bin) are excluded on purpose."""

from huggingface_hub import HfApi, snapshot_download

REPOS = ["typhoon-ai/typhoon-whisper-turbo", "typhoon-ai/typhoon-whisper-large-v3", "typhoon-ai/typhoon-isan-asr-whisper"]
ALLOW = ["*.safetensors", "*.json", "*.txt", "README.md", "LICENSE*"]
for repo in REPOS:
    sha = HfApi().model_info(repo).sha
    print(repo, sha, flush=True)
    print(
        "  ->",
        snapshot_download(repo, revision=sha, allow_patterns=ALLOW, ignore_patterns=["training_args.bin", "*.bin", "*.pt"]),
        flush=True,
    )
