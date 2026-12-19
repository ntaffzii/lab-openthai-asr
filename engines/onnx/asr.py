"""OpenThai decoding that also records WHEN each token was emitted (iApp's runtime returns text only).

The two decode loops below are copied from `EdgeASR.transcribe` in iApp's onnx/edge_onnx.py
(https://huggingface.co/iapp/OpenThai2.1-ASR-Edge-20261205, OpenThai Community License 1.1) and only add bookkeeping.

This file is a modified copy, so it stays under the OpenThai Community License 1.1 (engines/onnx/LICENSE-OpenThai.txt,
NOTICE-OpenThai.txt), not the MIT licence of the rest of the repository. I changed the code of EdgeASR.transcribe:
it now also returns when each token was emitted. Based on OpenThai2.1-ASR-Edge-20261205 made available by iApp Technology
Co., Ltd. under the OpenThai Community License 1.1. Modified by ntaffzii.
The text must stay identical to EdgeASR.transcribe; verify with bench/compare_hyps.py after any change.
ponytail: duplicated loop, because upstream exposes no frame indices; drop this file if it ever does.

One encoder frame = 8 x 10 ms = 80 ms.
"""

import numpy as np

FRAME_S = 0.08


def _prob(logits, k) -> float:
    z = logits - logits.max()
    return float(np.exp(z[k]) / np.exp(z).sum())


def transcribe_timed(m, audio):
    """m: an EdgeASR instance. Returns (text, [[piece, start_s, end_s, confidence], ...]); piece keeps the leading-space mark as ' '."""
    feats = m.fe(audio)
    length = np.array([feats.shape[2]], dtype=np.int64)
    emitted = []  # (token id, first frame, end frame, probability)
    if m.head == "ctc":
        logits = m.ctc.run(None, {"audio_signal": feats, "length": length})[0][0]
        ids = logits.argmax(-1)
        start = 0
        for t in range(1, len(ids) + 1):
            if t == len(ids) or ids[t] != ids[start]:
                k = int(ids[start])
                if k != m.blank:
                    emitted.append((k, start, t, _prob(logits[start], k)))
                start = t
    else:
        enc, enc_len = m.enc.run(None, {"audio_signal": feats, "length": length})
        T = int(enc_len[0])
        H = m.meta["pred_hidden"]
        nd = len(m.durations)
        h = np.zeros((m.meta["pred_layers"], 1, H), dtype=np.float32)
        c = np.zeros_like(h)
        tok = np.array([[m.blank]], dtype=np.int32)
        one = np.array([1], dtype=np.int32)
        t = 0
        while t < T:
            f = enc[:, :, t : t + 1]
            added = 0
            skip = 1
            while added < m.max_symbols:
                logits, _, h2, c2 = m.dec.run(
                    None, {"encoder_outputs": f, "targets": tok, "target_length": one, "input_states_1": h, "input_states_2": c}
                )
                v = logits[0, 0, 0]
                k = int(v[:-nd].argmax())
                skip = m.durations[int(v[-nd:].argmax())]
                if k != m.blank:
                    emitted.append((k, t, t + max(skip, 1), _prob(v[:-nd], k)))
                    h, c = h2, c2
                    tok = np.array([[k]], dtype=np.int32)
                elif skip == 0:
                    added = m.max_symbols
                    break
                added += 1
                t += skip
                if skip != 0:
                    break
            if added == m.max_symbols:
                t += 1
    text = m.sp.decode([e[0] for e in emitted])
    tokens = [
        [m.sp.id_to_piece(k).replace("▁", " "), round(a * FRAME_S, 3), round(min(b, len(audio) / 1280) * FRAME_S, 3), round(p, 3)]
        for k, a, b, p in emitted
    ]
    return text, tokens
