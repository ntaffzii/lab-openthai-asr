"""Token timestamps -> words -> sentences, the same way for every engine.

  python segment.py      # self-check
A token is [piece, start_s, end_s, confidence]; pieces concatenate to the text of one audio piece.
A word is [word, start_s, end_s, confidence] (spaces are kept as words so the sentence text can be rebuilt exactly).
"""

GAP_S = 0.5  # silence that starts a new sentence
MAX_S = 15.0  # a longer sentence is split at its widest gap
SNAP_S = 1.5  # furthest a word start is moved out of silence (calibration knob)
# How late the model emits a token after its sound, subtracted from every time (calibration knob). Measured 2026-12-16 on
# concatenated FLEURS: clip-start median error 0.47 s -> 0.32 s on a held-out 12 min file.
OFFSET_S = 0.4


def _bare(s: str) -> str:
    return "".join(s.split())


def words_from_tokens(text: str, tokens: list) -> list:
    """[] when the pieces do not spell the text (then the caller keeps the piece as one untimed-word sentence).
    Whitespace is ignored when matching: engines differ in whether pieces carry it (NeMo's do not)."""
    from pythainlp.tokenize import word_tokenize

    full = text.strip()
    if not full or _bare("".join(t[0] for t in tokens)) != _bare(full):
        return []
    chars = [t for t in tokens for c in t[0] if not c.isspace()]  # the token behind every visible character
    pos, last_end, out = 0, chars[0][1], []
    for w in word_tokenize(full, engine="newmm", keep_whitespace=True):
        n = len(_bare(w))
        if not n:
            out.append([w, last_end, last_end, None])
            continue
        span = chars[pos : pos + n]
        pos += n
        confs = [t[3] for t in span if t[3] is not None]
        last_end = span[-1][2]
        out.append([w, span[0][1], last_end, min(confs) if confs else None])
    return out


def snap(words: list, quiet) -> list:
    """Transducers often place the first word after a pause early, inside the silence: move such starts to where sound begins.
    quiet: one boolean per 10 ms of this audio piece. A start never moves more than SNAP_S."""
    out = []
    for w, s, e, c in words:
        i = int(s * 100)
        if w.strip() and i < len(quiet) and quiet[i]:
            loud = next((j for j in range(i, min(len(quiet), i + int(SNAP_S * 100))) if not quiet[j]), None)
            if loud is not None:
                s = round(loud / 100, 3)
                e = max(e, round(s + 0.08, 3))
        out.append([w, s, e, c])
    return out


def sentences(words: list) -> list:
    """[{"start": s, "end": e, "text": str, "words": [...]}] from the timed words of one audio piece."""
    done, cur = [], []

    def flush(part):
        text = "".join(w[0] for w in part).strip()
        if text:
            spoken = [w for w in part if w[0].strip()]
            done.append(dict(start=spoken[0][1], end=spoken[-1][2], text=text, words=part))

    for w in words:
        if w[0].strip() and cur:
            previous = next((x for x in reversed(cur) if x[0].strip()), None)
            if previous and w[1] - previous[2] >= GAP_S:
                flush(cur)
                cur = []
        cur.append(w)
        first = next((x for x in cur if x[0].strip()), None)
        if first and len(cur) > 1 and w[2] - first[1] > MAX_S:
            # split where the silence is widest (not in the first third, so sentences do not become fragments)
            lo = max(1, len(cur) // 3)
            cut = max(range(lo, len(cur)), key=lambda i: (cur[i][1] - cur[i - 1][2], i))
            flush(cur[:cut])
            cur = cur[cut:]
    flush(cur)
    return done


def build(pieces: list, lag_s: float | None = None) -> list:
    """pieces: [(offset_s, duration_s, text, tokens[, quiet_frames])] in order -> sentences with absolute times.
    lag_s: how late this model times its tokens (default OFFSET_S, measured for the OpenThai transducer)."""
    lag = OFFSET_S if lag_s is None else lag_s
    out = []
    for offset, duration, text, tokens, *quiet in pieces:
        words = words_from_tokens(text, tokens)
        words = [[w, max(round(s - lag, 3), 0.0), max(round(e - lag, 3), 0.0), c] for w, s, e, c in words]
        if words and quiet:
            words = snap(words, quiet[0])
        if words:
            shifted = [[w, round(s + offset, 3), round(e + offset, 3), c] for w, s, e, c in words]
            out.extend(sentences(shifted))
        elif text.strip():
            out.append(dict(start=round(offset, 3), end=round(offset + duration, 3), text=text.strip(), words=[]))
    return out


def selftest():
    global OFFSET_S
    real, OFFSET_S = OFFSET_S, 0.0  # check the rules on exact times first
    tok = [["สวัสดี", 0.0, 0.4, 0.9], ["ครับ", 0.4, 0.7, 0.8], ["วันนี้", 2.0, 2.5, 0.95]]
    s = build([(10.0, 3.0, "สวัสดีครับวันนี้", tok)])
    assert [x["text"] for x in s] == ["สวัสดีครับ", "วันนี้"], s
    assert s[0]["start"] == 10.0 and s[1]["start"] == 12.0
    assert "".join(w[0] for w in s[0]["words"]) == "สวัสดีครับ"
    spaced = [[" ค่า", 0.0, 0.2, 1.0], [" pH", 0.2, 0.4, 1.0]]
    assert build([(0, 1, "ค่า pH", spaced)])[0]["text"] == "ค่า pH"
    assert build([(5, 2, "ไม่ตรง", [["อื่น", 0, 1, 1]])]) == [dict(start=5, end=7, text="ไม่ตรง", words=[])]
    long = [["คำ", i * 1.0, i * 1.0 + 0.8, 1.0] for i in range(40)]
    out = build([(0, 40, "คำ" * 40, long)])
    assert all(x["end"] - x["start"] <= MAX_S for x in out) and "".join(x["text"] for x in out) == "คำ" * 40, out
    silent_then_loud = [True] * 100 + [False] * 100  # sound starts at 1.0 s
    s = build([(0, 2, "คำ", [["คำ", 0.2, 0.4, 1.0]], silent_then_loud)])
    assert s[0]["start"] == 1.0 and s[0]["end"] >= 1.08, s
    assert build([(0, 2, "คำ", [["คำ", 1.2, 1.4, 1.0]], silent_then_loud)])[0]["start"] == 1.2  # already in sound
    OFFSET_S = real
    assert build([(10, 3, "คำ", [["คำ", 1.0, 1.2, 1.0]])])[0]["start"] == round(11.0 - real, 3)
    assert build([(10, 3, "คำ", [["คำ", 0.1, 0.2, 1.0]])])[0]["start"] == 10.0  # never before the piece
    nospace = [["ค่า", 0.0, 0.2, None], ["pH", 0.3, 0.5, None], ["ครับ", 0.5, 0.7, None]]  # NeMo: no spaces, no confidence
    s = build([(0, 1, "ค่า pH ครับ", nospace)], lag_s=0.0)
    assert s[0]["text"] == "ค่า pH ครับ" and s[0]["words"][2][1] == 0.3 and s[0]["words"][0][3] is None, s
    print("segment.py selftest ok")


if __name__ == "__main__":
    selftest()
