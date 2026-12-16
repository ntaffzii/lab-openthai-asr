"""Paired bootstrap of the CER difference between two systems on the same clips (A minus B; negative = A better).

  python paired.py <a.hyps.jsonl> <b.hyps.jsonl> <manifest.jsonl> [--bootstrap 2000]

Resamples whole clips (FLEURS: one clip = one unit, as in iApp's README). Uses score.py's normalisation.
"""

import argparse
import json

import numpy as np

import score


def per_clip(hyps, manifest, ref_field="text"):
    # score.load_pairs applies the same normalisation and the closer-of-two-spellings rule as score.py
    return {i: (sum(score.edits(r, h)), len(r)) for i, r, h in score.load_pairs(hyps, manifest, ref_field)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"), ap.add_argument("b"), ap.add_argument("manifest")
    ap.add_argument("--bootstrap", type=int, default=2000)
    a = ap.parse_args()
    A, B = per_clip(a.a, a.manifest), per_clip(a.b, a.manifest)
    ids = sorted(set(A) & set(B))
    ea, eb = np.array([A[i][0] for i in ids]), np.array([B[i][0] for i in ids])
    n = np.array([A[i][1] for i in ids])
    rng = np.random.default_rng(0)
    idx = rng.integers(0, len(ids), size=(a.bootstrap, len(ids)))
    d = (ea[idx].sum(1) - eb[idx].sum(1)) / n[idx].sum(1) * 100
    print(
        json.dumps(
            dict(
                clips=len(ids),
                cer_a=round(ea.sum() / n.sum() * 100, 3),
                cer_b=round(eb.sum() / n.sum() * 100, 3),
                diff=round((ea.sum() - eb.sum()) / n.sum() * 100, 3),
                diff_ci95=[round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)],
                excludes_zero=bool(np.percentile(d, 2.5) > 0 or np.percentile(d, 97.5) < 0),
            )
        )
    )
