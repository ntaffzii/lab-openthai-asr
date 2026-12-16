"""One scorer for every model (AGENTS.md hard constraint 2).

  python score.py <hyps.jsonl> <manifest.jsonl> [--ref text|text_norm] [--bootstrap 2000] [--out result.json] [--worst 10]
  python score.py --selftest

Leaderboard method (as described in iApp's benchmark/README.md): both sides in "spoken form" -- numbers read out in Thai,
the repeat mark ๆ written out, punctuation and spaces removed, Latin letters lower-cased -- then
CER = total character edits / total reference characters (pooled). 95% CI: bootstrap over clips.
hyps rows: {"id": <file name>, "pred_text": ...}; manifest rows: {"id", "text", "text_norm", ...}.
The Typhoon scorer (mean of per-clip CER, its own normalisation) is NOT implemented yet: read its repository first.
"""
import argparse
import json
import re
import unicodedata

import numpy as np
from rapidfuzz.distance import Levenshtein

_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_NUM = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_DROP = ("P", "S", "Z", "C")   # punctuation, symbols, separators, control; keep L (letters), M (Thai vowels/tone marks), N


def _thai_number(tok: str) -> str:
    from pythainlp.util import num_to_thaiword
    tok = tok.replace(",", "")
    if "." in tok:
        i, f = tok.split(".", 1)
        return num_to_thaiword(int(i)) + "จุด" + "".join(num_to_thaiword(int(d)) for d in f)
    return num_to_thaiword(int(tok))


def _expand_maiyamok(t: str) -> str:
    """'เด็กๆ' -> 'เด็กเด็ก': repeat the last word before ๆ (word = last newmm token of the letters before the mark)."""
    from pythainlp.tokenize import word_tokenize
    while "ๆ" in t:
        i = t.index("ๆ")
        j = i
        while j > 0 and unicodedata.category(t[j - 1])[0] in "LMN" and t[j - 1] != "ๆ":
            j -= 1
        toks = word_tokenize(t[j:i], engine="newmm", keep_whitespace=False) if i > j else []
        t = t[:i] + (toks[-1] if toks else "") + t[i + 1:]
    return t


def spoken(text: str) -> str:
    t = unicodedata.normalize("NFC", text).translate(_THAI_DIGITS)
    t = _NUM.sub(lambda m: _thai_number(m.group()), t)
    t = _expand_maiyamok(t)
    t = t.lower()
    return "".join(c for c in t if unicodedata.category(c)[0] not in _DROP)


def edits(ref: str, hyp: str):
    """(substitutions, deletions, insertions) of the best character alignment."""
    s = d = i = 0
    for op in Levenshtein.editops(ref, hyp):
        if op.tag == "replace":
            s += 1
        elif op.tag == "delete":
            d += 1
        else:
            i += 1
    return s, d, i


def score(pairs, bootstrap=2000, seed=0):
    """pairs: [(id, ref_spoken, hyp_spoken)] -> dict with pooled CER, S/D/I, 95% CI."""
    sdi = np.array([edits(r, h) for _, r, h in pairs])
    n = np.array([len(r) for _, r, _ in pairs])
    e = sdi.sum(1)
    cer = e.sum() / n.sum() * 100
    out = dict(n_clips=len(pairs), ref_chars=int(n.sum()), cer=round(float(cer), 3),
               substitutions=int(sdi[:, 0].sum()), deletions=int(sdi[:, 1].sum()), insertions=int(sdi[:, 2].sum()))
    if bootstrap:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, len(pairs), size=(bootstrap, len(pairs)))
        d = e[idx].sum(1) / n[idx].sum(1) * 100
        out["cer_ci95"] = [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]
    return out, e / np.maximum(n, 1)


def load_pairs(hyps_path, manifest_path, ref_field="text"):
    ref = {}
    for l in open(manifest_path, encoding="utf-8"):
        r = json.loads(l)
        ref[r["id"]] = r[ref_field]
    pairs, missing = [], 0
    for l in open(hyps_path, encoding="utf-8"):
        h = json.loads(l)
        if h["id"] not in ref:
            missing += 1
            continue
        pairs.append((h["id"], spoken(ref[h["id"]]), spoken(h["pred_text"])))
    if missing:
        print(f"warning: {missing} hyp ids not in manifest")
    return pairs


def selftest():
    assert spoken("ราคา 1,250 บาท") == "ราคาหนึ่งพันสองร้อยห้าสิบบาท", spoken("ราคา 1,250 บาท")
    assert spoken("๓.๕ เปอร์เซ็นต์") == "สามจุดห้าเปอร์เซ็นต์", spoken("๓.๕ เปอร์เซ็นต์")
    assert spoken("เด็กๆ ชอบ pH ค่า") == "เด็กเด็กชอบphค่า", spoken("เด็กๆ ชอบ pH ค่า")
    assert spoken("สิ่งนี้เรียกว่า: “ค่า”!") == "สิ่งนี้เรียกว่าค่า"
    assert "้" in spoken("น้ำ") and "ำ" in spoken("น้ำ")            # tone marks and vowels must survive
    assert unicodedata.normalize("NFC", spoken("นํ้า")) == unicodedata.normalize("NFC", spoken("นํ้า"))
    assert edits("กขค", "กขค") == (0, 0, 0) and edits("กขค", "กค") == (0, 1, 0) and edits("กค", "กขค") == (0, 0, 1)
    res, _ = score([("a", "กขคง", "กขคง"), ("b", "กขคง", "กขจง")], bootstrap=0)
    assert res["cer"] == 12.5 and res["substitutions"] == 1, res        # 1 edit / 8 reference characters
    print("score.py selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("hyps", nargs="?"); ap.add_argument("manifest", nargs="?")
    ap.add_argument("--ref", default="text", choices=["text", "text_norm"])
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--out"); ap.add_argument("--worst", type=int, default=0)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        raise SystemExit
    pairs = load_pairs(a.hyps, a.manifest, a.ref)
    if not pairs:
        raise SystemExit(f"no hypotheses matched the manifest ids: {a.hyps} is empty or from another dataset")
    res, per_clip = score(pairs, a.bootstrap)
    res.update(ref_field=a.ref, scorer="leaderboard-spoken-pooled")
    print(json.dumps(res, ensure_ascii=False))
    for k in np.argsort(-per_clip)[: a.worst]:
        print(f"{per_clip[k] * 100:5.1f}%  {pairs[k][0]}\n   REF {pairs[k][1]}\n   HYP {pairs[k][2]}")
    if a.out:
        json.dump(res, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
