"""Scoring a transcript against the user's corrected reference, and lining two transcripts up side by side.

  python review.py      # self-check (needs score.py beside it, as in the web image)

Both work from ONE character alignment of the whole text, so sentence boundaries and timestamps cannot skew them.
CER uses the benchmark's scorer (bench/score.py, copied into the image): same spoken form, same edit operations.
"""

import unicodedata

from rapidfuzz.distance import Levenshtein

import score  # bench/score.py


def measure(reference: list, hypothesis: str) -> dict | None:
    """reference: [(sentence, checked)] in order. CER over the checked sentences only (all checked = plain CER).
    Unchecked sentences still take part in the alignment, so the checked ones line up with the right words."""
    ref, mask = "", []
    for text, checked in reference:
        spoken = score.spoken(text)
        ref += spoken
        mask += [checked] * len(spoken)
    hyp = score.spoken(hypothesis)
    chars = sum(mask)
    counts = dict(substitutions=0, deletions=0, insertions=0)
    for op in Levenshtein.editops(ref, hyp):
        if op.tag == "insert":
            # an inserted character belongs to the sentence it follows (the first one if it precedes everything)
            at = max(op.src_pos - 1, 0)
            if at < len(mask) and mask[at]:
                counts["insertions"] += 1
        elif mask[op.src_pos]:
            counts["substitutions" if op.tag == "replace" else "deletions"] += 1
    if not chars:
        return None
    errors = sum(counts.values())
    return dict(cer=round(errors / chars * 100, 2), ref_chars=chars, **counts)


def _bare(text: str):
    """(text without whitespace, case folded; index in the original of every kept character)."""
    where = [i for i, c in enumerate(text) if not c.isspace()]
    return "".join(text[i].lower() for i in where), where


def _whole_clusters(text: str, tags: list) -> list:
    """A Thai mark cannot be drawn apart from its consonant: tag the whole cluster if any part of it differs."""
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or unicodedata.category(text[i]) != "Mn":
            tag = next((t for t in tags[start:i] if t), None)
            tags[start:i] = [tag] * (i - start)
            start = i
    return tags


def _chunks(text: str, tags: list) -> list:
    out = []
    for c, tag in zip(text, tags):
        if out and out[-1][1] == tag:
            out[-1][0] += c
        else:
            out.append([c, tag])
    return out


def line_up(left: list, right: str) -> dict:
    """left: [sentence, ...]; right: the other transcript's full text.
    Returns rows matched to the left sentences: {"rows": [{"left": [[text, tag]], "right": [[text, tag]]}], "difference": %}.
    tags: "sub" (spelled differently), "del" (only on the left), "ins" (only on the right), null (same)."""
    whole = "".join(left)
    a, a_at = _bare(whole)
    b, b_at = _bare(right)
    a_tags, b_tags = [None] * len(whole), [None] * len(right)
    ops = Levenshtein.editops(a, b)
    for op in ops:
        if op.tag == "replace":
            a_tags[a_at[op.src_pos]] = "sub"
            b_tags[b_at[op.dest_pos]] = "sub"
        elif op.tag == "delete":
            a_tags[a_at[op.src_pos]] = "del"
        else:
            b_tags[b_at[op.dest_pos]] = "ins"
    a_tags, b_tags = _whole_clusters(whole, a_tags), _whole_clusters(right, b_tags)

    # where does each left position fall on the right? (insertions at a boundary go to the sentence before it)
    ends, total = [], 0
    for sentence in left:
        total += len(_bare(sentence)[0])
        ends.append(total)
    consumed, position, opcodes = {}, 0, Levenshtein.opcodes(a, b)
    for end in ends:
        while position < len(opcodes) and opcodes[position].src_end < end:
            position += 1
        j, k = 0, position
        while k < len(opcodes) and opcodes[k].src_start <= end:
            o = opcodes[k]
            if o.tag == "insert":
                j = o.dest_end
            elif o.tag == "delete":
                j = o.dest_start
            else:
                j = o.dest_start + min(end - o.src_start, o.dest_end - o.dest_start)
            k += 1
        consumed[end] = j
    rows, a0, b0 = [], 0, 0
    for n, sentence in enumerate(left):
        b1 = len(b) if n == len(left) - 1 else max(consumed[ends[n]], b0)
        r0 = b_at[b0] if b0 < len(b) else len(right)
        r1 = b_at[b1] if b1 < len(b) else len(right)
        rows.append(dict(left=_chunks(sentence, a_tags[a0 : a0 + len(sentence)]), right=_chunks(right[r0:r1].rstrip(), b_tags[r0:r1])))
        a0 += len(sentence)
        b0 = b1
    difference = round(len(ops) / max(len(a), 1) * 100, 1)
    return dict(rows=rows, difference=difference)


def selftest():
    whole = [("สวัสดีครับ", True), ("วันนี้อากาศดี", True)]
    assert measure(whole, "สวัสดีครับวันนี้อากาศดี")["cer"] == 0.0
    r = measure(whole, "สวัสดีคับวันนี้อากาศดีนะ")
    assert (r["deletions"], r["insertions"], r["substitutions"]) == (1, 2, 0), r
    assert measure([("สวัสดีครับ", False), ("วันนี้", True)], "ผิดหมดเลยวันนี้")["cer"] == 0.0  # only checked sentences count
    assert measure([("ก", False)], "ข") is None
    out = line_up(["สวัสดีครับ", "วันนี้ดี"], "สวัสดีคับ วันนี้ ดีมาก")
    text = lambda cells: "".join(c[0] for c in cells)  # noqa: E731
    assert [text(x["left"]) for x in out["rows"]] == ["สวัสดีครับ", "วันนี้ดี"], out
    assert [text(x["right"]) for x in out["rows"]] == ["สวัสดีคับ", "วันนี้ ดีมาก"], out
    assert ["มาก", "ins"] in out["rows"][1]["right"], out
    marked = line_up(["น้ำ"], "นำ")["rows"][0]["left"]
    assert marked == [["น้", "del"], ["ำ", None]], marked  # the tone mark takes its consonant with it
    assert line_up(["ก", "ข"], "")["rows"][1]["right"] == []
    print("review.py selftest ok")


if __name__ == "__main__":
    selftest()
