"""Robustness variants of a seeded FLEURS subset: white noise, babble, 8 kHz telephone band, low volume.

  python perturb.py [--n 300] [--seed 0]     -> /datasets/fleurs_robust/<condition>/manifest.jsonl

Noise is mixed at an SNR measured over the whole clip. Babble = 5 other clips of the same set summed.
"""

import argparse
import json
import os

import numpy as np
import soundfile as sf
import soxr

SRC = "/datasets/fleurs_th_test/manifest.jsonl"
OUT = "/datasets/fleurs_robust"
CONDITIONS = ["clean", "white_snr20", "white_snr10", "white_snr5", "babble_snr10", "phone_8k", "volume_minus20db"]


def mix(x, noise, snr_db):
    p_x, p_n = np.mean(x**2), np.mean(noise**2) + 1e-12
    y = x + noise * np.sqrt(p_x / (p_n * 10 ** (snr_db / 10)))
    peak = np.max(np.abs(y))
    return y / peak * 0.99 if peak > 0.99 else y


def apply(cond, x, rng, others):
    if cond.startswith("white_snr"):
        return mix(x, rng.standard_normal(len(x)).astype("float32"), int(cond.removeprefix("white_snr")))
    if cond == "babble_snr10":
        babble = np.zeros(len(x), dtype="float32")
        for o in others:
            babble += np.resize(o, len(x))
        return mix(x, babble, 10)
    if cond == "phone_8k":
        return soxr.resample(soxr.resample(x, 16000, 8000), 8000, 16000)[: len(x)]
    if cond == "volume_minus20db":
        return x * 0.1
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(SRC, encoding="utf-8")]
    rng = np.random.default_rng(a.seed)
    pick = [rows[i] for i in sorted(rng.choice(len(rows), size=a.n, replace=False))]
    audio = [sf.read(r["audio_filepath"], dtype="float32")[0] for r in pick]
    for cond in CONDITIONS:
        d = f"{OUT}/{cond}"
        os.makedirs(d, exist_ok=True)
        rng = np.random.default_rng(a.seed)  # same noise draws for every run
        with open(f"{d}/manifest.jsonl", "w", encoding="utf-8") as man:
            for k, (r, x) in enumerate(zip(pick, audio)):
                others = [audio[j] for j in rng.choice([j for j in range(len(audio)) if j != k], size=5, replace=False)]
                path = f"{d}/{r['id']}"
                sf.write(path, apply(cond, x, rng, others).astype("float32"), 16000, subtype="PCM_16")
                man.write(json.dumps(dict(r, audio_filepath=path), ensure_ascii=False) + "\n")
        print(cond, len(pick))


if __name__ == "__main__":
    main()
