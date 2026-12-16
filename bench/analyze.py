"""Phase 2b: Thai-specific error analysis of saved hypotheses (no model is run here).

  python analyze.py [--raw /results/raw] [--out /results/thai_analysis.json]
  python analyze.py --selftest

Everything uses score.py's spoken form and reference choice, so totals agree with score.py. Character-class rates come
from the minimum-edit alignment: substitutions and deletions count against the class of the reference character,
insertions against the class of the inserted character. WER uses PyThaiNLP newmm, SyER its dictionary syllable tokenizer
(both are tokenizer-dependent and only comparable within this file).
"""

import argparse
import collections
import json
import os
import re

import numpy as np
from rapidfuzz.distance import Levenshtein

import score

CLASSES = {
    "consonant": [(0x0E01, 0x0E2E)],
    "leading_vowel": [(0x0E40, 0x0E44)],
    "above_below_vowel": [(0x0E31, 0x0E31), (0x0E34, 0x0E3A), (0x0E47, 0x0E47)],
    "following_vowel": [(0x0E30, 0x0E30), (0x0E32, 0x0E33), (0x0E45, 0x0E45)],
    "tone_mark": [(0x0E48, 0x0E4B)],
    "thanthakhat": [(0x0E4C, 0x0E4C)],
    "latin": [(ord("a"), ord("z"))],
}
_TONES = re.compile("[่-๋]")
DATASETS = {
    "fleurs": (
        "/datasets/fleurs_th_test/manifest.jsonl",
        {
            "openthai": "openthai_edge_nemo_tdt_fleurs",
            "openthai_onnx": "openthai_onnx_tdt_fp32_fleurs",
            "openthai_int8": "openthai_onnx_tdt_int8_fleurs",
            "openthai_ctc": "openthai_onnx_ctc_fp32_fleurs",
            "typhoon_edge": "typhoon_asr_edge_tdt_fleurs",
        },
    ),
    "tvspeech": (
        "/datasets/tvspeech_test/manifest.jsonl",
        {
            "openthai": "openthai_onnx_tdt_fp32_tvspeech",
            "typhoon_edge": "typhoon_asr_edge_tdt_tvspeech",
        },
    ),
    "isan": (
        "/datasets/isan_test/manifest.jsonl",
        {
            "openthai": "openthai_onnx_tdt_fp32_isan",
            "typhoon_edge": "typhoon_asr_edge_tdt_isan",
        },
    ),
}


def cls(c: str) -> str:
    o = ord(c)
    for name, ranges in CLASSES.items():
        if any(a <= o <= b for a, b in ranges):
            return name
    return "other"


def tokens(text: str, unit: str) -> list:
    from pythainlp.tokenize import syllable_tokenize, word_tokenize

    if unit == "word":
        return word_tokenize(text, engine="newmm", keep_whitespace=False)
    return syllable_tokenize(text, engine="dict", keep_whitespace=False)


def rate(err, n) -> float:
    return round(float(err) / max(float(n), 1) * 100, 3)


def boot_ci(err, n, b=2000):
    rng = np.random.default_rng(0)
    idx = rng.integers(0, len(err), size=(b, len(err)))
    d = err[idx].sum(1) / np.maximum(n[idx].sum(1), 1) * 100
    return [round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)]


def clip_meta(manifest: str) -> dict:
    import soundfile as sf

    meta = {}
    for line in open(manifest, encoding="utf-8"):
        r = json.loads(line)
        raw = r["text"]
        meta[r["id"]] = dict(
            duration=r.get("duration_s") or sf.info(r["audio_filepath"]).duration,
            digits=bool(re.search(r"[0-9๐-๙]", raw)),
            latin=bool(re.search(r"[A-Za-z]", raw)),
            gender=r.get("gender"),
        )
    return meta


def analyse(pairs, meta, rate_edges):
    """pairs: [(id, ref, hyp)] in spoken form. Returns (summary dict, per-clip error array, per-clip ref-length array)."""
    n = np.array([len(r) for _, r, _ in pairs])
    e = np.zeros(len(pairs), dtype=int)
    cls_n, cls_err = collections.Counter(), {k: collections.Counter() for k in ("sub", "del", "ins")}
    conf_sub, conf_del, conf_ins, word_sub = (collections.Counter() for _ in range(4))
    sdi = collections.Counter()
    unit_err = {u: [0, 0] for u in ("word", "syllable")}
    tone_err = tone_n = empty = runaway = 0
    for k, (_, ref, hyp) in enumerate(pairs):
        for c in ref:
            cls_n[cls(c)] += 1
        ops = Levenshtein.editops(ref, hyp)
        e[k] = len(ops)
        for op in ops:
            if op.tag == "replace":
                cls_err["sub"][cls(ref[op.src_pos])] += 1
                conf_sub[(ref[op.src_pos], hyp[op.dest_pos])] += 1
                sdi["substitutions"] += 1
            elif op.tag == "delete":
                cls_err["del"][cls(ref[op.src_pos])] += 1
                conf_del[ref[op.src_pos]] += 1
                sdi["deletions"] += 1
            else:
                cls_err["ins"][cls(hyp[op.dest_pos])] += 1
                conf_ins[hyp[op.dest_pos]] += 1
                sdi["insertions"] += 1
        a, b = _TONES.sub("", ref), _TONES.sub("", hyp)
        tone_err += Levenshtein.distance(a, b)
        tone_n += len(a)
        for unit in unit_err:
            r, h = tokens(ref, unit), tokens(hyp, unit)
            unit_err[unit][0] += Levenshtein.distance(r, h)
            unit_err[unit][1] += len(r)
            if unit == "word":
                for op in Levenshtein.editops(r, h):
                    if op.tag == "replace":
                        word_sub[(r[op.src_pos], h[op.dest_pos])] += 1
        empty += not hyp
        runaway += len(hyp) > 1.5 * len(ref) + 10

    def group(mask):
        mask = np.array(mask)
        return None if mask.sum() == 0 else dict(clips=int(mask.sum()), cer=rate(e[mask].sum(), n[mask].sum()))

    ids = [i for i, _, _ in pairs]
    dur = np.array([meta[i]["duration"] for i in ids])
    speed = n / np.maximum(dur, 0.1)
    categories = {
        "with_digits": group([meta[i]["digits"] for i in ids]),
        "without_digits": group([not meta[i]["digits"] for i in ids]),
        "with_latin_words": group([meta[i]["latin"] for i in ids]),
        "without_latin_words": group([not meta[i]["latin"] for i in ids]),
        "shorter_than_5s": group(dur < 5),
        "5_to_15s": group((dur >= 5) & (dur <= 15)),
        "longer_than_15s": group(dur > 15),
        "slow_speech": group(speed < rate_edges[0]),
        "medium_speech": group((speed >= rate_edges[0]) & (speed <= rate_edges[1])),
        "fast_speech": group(speed > rate_edges[1]),
    }
    for g in sorted({meta[i]["gender"] for i in ids if meta[i]["gender"]}):
        categories[f"gender_{g}"] = group([meta[i]["gender"] == g for i in ids])
    summary = dict(
        clips=len(pairs),
        cer=rate(e.sum(), n.sum()),
        cer_ci95=boot_ci(e, n),
        wer=rate(*unit_err["word"]),
        syer=rate(*unit_err["syllable"]),
        cer_ignoring_tone_marks=rate(tone_err, tone_n),
        **sdi,
        char_classes={
            c: dict(
                ref_chars=cls_n[c], error_rate=rate(sum(cls_err[t][c] for t in cls_err), cls_n[c]), **{t: cls_err[t][c] for t in cls_err}
            )
            for c in list(CLASSES) + ["other"]
        },
        top_substitutions=[[r, h, k] for (r, h), k in conf_sub.most_common(15)],
        top_deleted_chars=conf_del.most_common(10),
        top_inserted_chars=conf_ins.most_common(10),
        top_word_substitutions=[[r, h, k] for (r, h), k in word_sub.most_common(20)],
        empty_outputs=empty,
        runaway_outputs=runaway,
        categories=categories,
        worst=[
            dict(id=pairs[k][0], cer=rate(e[k], n[k]), ref=pairs[k][1], hyp=pairs[k][2]) for k in np.argsort(-(e / np.maximum(n, 1)))[:20]
        ],
    )
    return summary, e, n


def selftest():
    assert cls("น") == "consonant" and cls("เ") == "leading_vowel" and cls("ั") == "above_below_vowel"
    assert cls("า") == "following_vowel" and cls("้") == "tone_mark" and cls("์") == "thanthakhat" and cls("a") == "latin"
    meta = {"x": dict(duration=2.0, digits=False, latin=False, gender=None)}
    s, _, _ = analyse([("x", "น้ำ", "นำ")], meta, (5, 10))
    assert s["char_classes"]["tone_mark"]["del"] == 1 and s["cer_ignoring_tone_marks"] == 0.0, s
    assert s["deletions"] == 1 and s["categories"]["shorter_than_5s"]["clips"] == 1
    assert sum(v["sub"] + v["del"] + v["ins"] for v in s["char_classes"].values()) == 1
    print("analyze.py selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="/results/raw")
    ap.add_argument("--out", default="/results/thai_analysis.json")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return
    result = {}
    for ds, (manifest, systems) in DATASETS.items():
        meta = clip_meta(manifest)
        loaded = {}
        for name, run in systems.items():
            path = f"{a.raw}/{run}.hyps.jsonl"
            if os.path.exists(path):
                loaded[name] = sorted(score.load_pairs(path, manifest))
        # speaking-rate terciles from the reference of the first system, so every system is cut at the same points
        first = next(iter(loaded.values()))
        edges = np.percentile([len(r) / max(meta[i]["duration"], 0.1) for i, r, _ in first], [33.3, 66.7])
        result[ds] = dict(speech_rate_edges_chars_per_s=[round(float(x), 2) for x in edges], systems={}, paired={})
        per_clip = {}
        for name, pairs in loaded.items():
            summary, e, n = analyse(pairs, meta, edges)
            result[ds]["systems"][name] = summary
            per_clip[name] = {i: (e[k], n[k]) for k, (i, _, _) in enumerate(pairs)}
        if "openthai" in per_clip and "typhoon_edge" in per_clip:
            a_, b_ = per_clip["typhoon_edge"], per_clip["openthai"]
            ids = sorted(set(a_) & set(b_))
            groups = dict(all=ids, with_digits=[i for i in ids if meta[i]["digits"]], with_latin_words=[i for i in ids if meta[i]["latin"]])
            rng = np.random.default_rng(0)
            for gname, gids in groups.items():
                if not gids:
                    continue
                ea, eb = np.array([a_[i][0] for i in gids]), np.array([b_[i][0] for i in gids])
                na = np.array([b_[i][1] for i in gids])
                idx = rng.integers(0, len(gids), size=(2000, len(gids)))
                d = (ea[idx].sum(1) - eb[idx].sum(1)) / na[idx].sum(1) * 100
                result[ds]["paired"][gname] = dict(
                    clips=len(gids),
                    typhoon_minus_openthai=rate(ea.sum() - eb.sum(), na.sum()),
                    ci95=[round(float(np.percentile(d, 2.5)), 3), round(float(np.percentile(d, 97.5)), 3)],
                )
        for name, s in result[ds]["systems"].items():
            print(
                ds,
                name,
                {
                    k: s[k]
                    for k in (
                        "cer",
                        "wer",
                        "syer",
                        "cer_ignoring_tone_marks",
                        "substitutions",
                        "deletions",
                        "insertions",
                        "empty_outputs",
                        "runaway_outputs",
                    )
                },
            )
    json.dump(result, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
