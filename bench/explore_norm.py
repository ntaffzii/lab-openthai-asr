"""Throwaway exploration: which spoken-form conventions bring iApp's published FLEURS hyps to their reported 7.21?
Not part of the benchmark; the winning conventions are copied into score.py with a note on how they were found."""
import collections
import json
import sys
import unicodedata

import score

HYPS, MAN = sys.argv[1], sys.argv[2]
man = {}
for l in open(MAN, encoding="utf-8"):
    r = json.loads(l)
    man[r["id"]] = r
hyp = {}
for l in open(HYPS, encoding="utf-8"):
    h = json.loads(l)
    hyp[h["id"]] = h["pred_text"]

# 1. which symbols / digit patterns occur in the references?
sym = collections.Counter()
nums = collections.Counter()
for r in man.values():
    for c in unicodedata.normalize("NFC", r["text"]):
        if unicodedata.category(c)[0] in "PS":
            sym[c] += 1
    for m in score._NUM.finditer(r["text"].translate(score._THAI_DIGITS)):
        nums[m.group()] += 1
print("symbols in refs:", sym.most_common(25))
print("numbers in refs:", len(nums), "distinct;", sum(nums.values()), "total; sample:", nums.most_common(25))


def run(label):
    pairs = [(i, score.spoken(man[i]["text"]), score.spoken(hyp[i])) for i in hyp if i in man]
    res, _ = score.score(pairs, bootstrap=0)
    print(f"{label:55s} CER {res['cer']:.3f}  S {res['substitutions']} D {res['deletions']} I {res['insertions']}")


run("baseline")

orig_num = score._thai_number


def digits_for_long(tok):
    plain = tok.replace(",", "")
    if plain.isdigit() and len(plain) >= 4 and "," not in tok:
        from pythainlp.util import num_to_thaiword
        return "".join(num_to_thaiword(int(d)) for d in plain)
    return orig_num(tok)


score._thai_number = digits_for_long
run("numbers >= 4 digits (no comma) read digit by digit")
score._thai_number = orig_num

orig_spoken = score.spoken


def pct(t):
    return orig_spoken(t.replace("%", " เปอร์เซ็นต์ "))


score.spoken = pct
run("'%' -> เปอร์เซ็นต์")
score.spoken = orig_spoken
