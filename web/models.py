"""The models the web offers: which engine serves each, its options, and what was measured about it on this machine.

lag_s: how late the model times its tokens (see segment.py). speed: seconds of audio per second of work, used only for
the time estimate shown before starting (measured 2026-12-16 with other containers running, so it is pessimistic).
"""

import os

ENGINES = {
    "onnx": os.getenv("ENGINE_ONNX_URL", "http://engine-onnx:8001"),
    "nemo": os.getenv("ENGINE_NEMO_URL", "http://engine-nemo:8002"),
    "whisper": os.getenv("ENGINE_WHISPER_URL", "http://engine-whisper:8003"),
}
# Cloud model: audio leaves this machine, so it is only offered when a key is set and only runs when the user ticks it.
TYPHOON_URL = "https://api.opentyphoon.ai/v1/audio/transcriptions"


def typhoon_key() -> str:
    return os.getenv("TYPHOON_API_KEY", "").strip()


MODELS = {
    "openthai-edge": dict(label="OpenThai Edge", engine="onnx", lag_s=0.4, speed=60.0, color="--model-openthai", tag="แนะนำ"),
    "typhoon-asr-edge": dict(label="Typhoon ASR Edge", engine="nemo", lag_s=0.4, speed=40.0, color="--model-typhoon", tag=""),
    "typhoon-whisper-turbo": dict(label="Typhoon Whisper Turbo", engine="whisper", lag_s=0.0, speed=0.6, color="", tag=""),
    # Whisper speeds below include word timestamps, which the web always asks for (results/phase3_length.json, 5-minute row)
    "typhoon-whisper-large-v3": dict(label="Typhoon Whisper Large-v3", engine="whisper", lag_s=0.0, speed=0.3, color="", tag=""),
    "typhoon-isan-whisper": dict(label="Typhoon Isan Whisper", engine="whisper", lag_s=0.0, speed=0.3, color="", tag="อีสาน"),
    # no speed: never measured here, so no time estimate is shown
    "typhoon-api": dict(label="Typhoon API (cloud)", engine="typhoon-api", lag_s=0.0, speed=None, color="", tag="เสียงออกนอกเครื่อง"),
}


def options(model: str, head: str, int8: bool) -> dict:
    """Engine options for one job (contract: engines/common.py)."""
    engine = MODELS[model]["engine"]
    if engine == "typhoon-api":
        return {}
    if engine == "onnx":
        return {"head": head, "int8": int8, "timestamps": True}
    if engine == "nemo":
        return {"head": head, "timestamps": True}
    return {"beam": 1, "timestamps": True}
