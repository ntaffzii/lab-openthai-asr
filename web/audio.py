"""Decode any upload to 16 kHz mono, keep a compressed copy, cut long audio at pauses."""

import io
import wave

import av
import numpy as np

SR = 16000
MAX_SECONDS = 7200  # 2 hours (AGENTS.md hard constraint 7)
PIECE_S = 28.0  # measured on a 12 min file: 28 s gave CER 7.23 at 75x, 295 s gave 8.80 at 28x and 3.5 GB in the engine


class NotAudio(Exception):
    pass


class TooLong(Exception):
    pass


def decode(path: str) -> np.ndarray:
    """float32 mono 16 kHz. Length is checked from the container first, then recounted while decoding."""
    try:
        container = av.open(path)
    except Exception as e:
        raise NotAudio(f"เปิดไฟล์ไม่ได้: {e}") from e
    with container:
        if not container.streams.audio:
            raise NotAudio("ไฟล์นี้ไม่มีเสียง")
        if container.duration and container.duration / av.time_base > MAX_SECONDS + 1:
            raise TooLong
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
        chunks, n = [], 0
        try:
            for frame in container.decode(container.streams.audio[0]):
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
                    n += len(chunks[-1])
                if n > MAX_SECONDS * SR:
                    raise TooLong
            chunks.extend(out.to_ndarray().reshape(-1) for out in resampler.resample(None))
        except TooLong:
            raise
        except Exception as e:
            raise NotAudio(f"ถอดรหัสเสียงไม่สำเร็จ: {e}") from e
    if not chunks:
        raise NotAudio("ไฟล์นี้ไม่มีเสียง")
    return np.concatenate(chunks).astype("float32")


def save_opus(x: np.ndarray, path: str):
    """Opus 32 kbps mono in Ogg: about 15 MB per hour, playable and seekable in browsers."""
    with av.open(path, "w", format="ogg") as out:
        stream = out.add_stream("libopus", rate=SR, layout="mono")
        stream.codec_context.bit_rate = 32000
        for i in range(0, len(x), SR):
            frame = av.AudioFrame.from_ndarray(np.ascontiguousarray(x[i : i + SR][None]), format="flt", layout="mono")
            frame.sample_rate = SR
            frame.pts = i
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))


def wav_bytes(x: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def peaks(x: np.ndarray, n: int = 600) -> list:
    """Loudness envelope for the waveform strip, scaled 0..1."""
    step = max(len(x) // n, 1)
    p = np.array([np.abs(x[i : i + step]).max() for i in range(0, len(x), step)][:n])
    top = p.max() or 1.0
    return [round(float(v / top), 2) for v in p]


def quiet_frames(x, sr=SR) -> np.ndarray:
    """True for every 10 ms frame that is silence, by the same energy rule split_at_pauses uses."""
    hop, win = int(0.01 * sr), int(0.025 * sr)
    n = max(1 + (len(x) - win) // hop, 1)
    e = np.array([np.sqrt(np.mean(x[i * hop : i * hop + win] ** 2) + 1e-12) for i in range(n)])
    db = 20 * np.log10(e + 1e-9)
    return db < max(np.percentile(db, 10) + 8.0, np.percentile(db, 95) - 35.0)


def split_at_pauses(x, sr=SR, max_s=PIECE_S, min_s=None, pause_s=0.25):
    """Cut points (samples) so that every piece is at most about max_s long.

    Copied from iApp's onnx/edge_onnx.py (OpenThai Community License 1.1): the cut falls in the middle of the longest
    pause in the last 40% of the window, or at its quietest 0.2 s when there is no pause.
    """
    min_s = max_s * 0.6 if min_s is None else min_s
    hop, win = int(0.01 * sr), int(0.025 * sr)
    n = max(1 + (len(x) - win) // hop, 1)
    e = np.array([np.sqrt(np.mean(x[i * hop : i * hop + win] ** 2) + 1e-12) for i in range(n)])
    db = 20 * np.log10(e + 1e-9)
    quiet = db < max(np.percentile(db, 10) + 8.0, np.percentile(db, 95) - 35.0)
    cuts, t0 = [], 0
    while (n - t0) * 0.01 > max_s:
        lo, hi = t0 + int(min_s * 100), t0 + int(max_s * 100)
        best, best_len, run = None, 0, 0
        for i in range(lo, hi):
            if quiet[i]:
                run += 1
                if run > best_len:
                    best_len, best = run, i - run // 2
            else:
                run = 0
        if best is None or best_len < int(pause_s * 100):
            sm = np.convolve(db[lo:hi], np.ones(20) / 20, mode="valid")
            best = lo + int(sm.argmin()) + 10
        cuts.append(best * hop)
        t0 = best
    return cuts


def pieces(x: np.ndarray, max_s: float = PIECE_S) -> list:
    """[(start_sample, end_sample), ...] covering x."""
    cuts = [0] + (split_at_pauses(x, max_s=max_s) if len(x) > max_s * SR else []) + [len(x)]
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]
