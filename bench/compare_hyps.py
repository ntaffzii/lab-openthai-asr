"""Clip-by-clip comparison of two hypothesis files (joined on id): how many are byte-identical, and the character
distance between them. Independent of any reference text, so it does not depend on the scorer's normalisation.

  python compare_hyps.py <a.jsonl> <b.jsonl> [--show 5]
"""

import argparse
import json
import unicodedata

from rapidfuzz.distance import Levenshtein


def load(p):
    return {json.loads(line)["id"]: unicodedata.normalize("NFC", json.loads(line)["pred_text"]) for line in open(p, encoding="utf-8")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"), ap.add_argument("b")
    ap.add_argument("--show", type=int, default=5)
    a = ap.parse_args()
    A, B = load(a.a), load(a.b)
    ids = [i for i in A if i in B]
    same = [i for i in ids if A[i] == B[i]]
    diff = [i for i in ids if A[i] != B[i]]
    dist = sum(Levenshtein.distance(A[i], B[i]) for i in diff)
    chars = sum(len(B[i]) for i in ids)
    print(
        json.dumps(
            dict(
                common=len(ids),
                only_a=len(A) - len(ids),
                only_b=len(B) - len(ids),
                identical=len(same),
                identical_pct=round(len(same) / len(ids) * 100, 2),
                differing=len(diff),
                char_distance=dist,
                distance_pct_of_b_chars=round(dist / chars * 100, 4),
            )
        )
    )
    for i in sorted(diff, key=lambda i: -Levenshtein.distance(A[i], B[i]))[: a.show]:
        print(f"{i}\n  A {A[i]}\n  B {B[i]}")
