"""Web API tests with a fake engine (no model needed). Run inside the web image:

  docker compose run --rm --no-deps -v ./tests:/tests:ro web sh -c "pip install -q pytest httpx && pytest -q -p no:cacheprovider /tests/test_api.py"
"""

import io
import os
import sys
import tempfile
import time
import wave

import av
import numpy as np
import pytest

DATA = tempfile.mkdtemp()
os.environ["DATA_DIR"] = DATA
sys.path.insert(0, os.getenv("APP_DIR", "/app"))

from fastapi.testclient import TestClient  # noqa: E402

import app as web  # noqa: E402
import audio  # noqa: E402
import jobs  # noqa: E402
import segment  # noqa: E402
import store  # noqa: E402


def fake_engine(model, wav, options):
    tokens = [["สวัสดี", 0.1, 0.5, 0.9], ["ครับ", 0.5, 0.8, 0.9], ["วันนี้", 2.0, 2.4, 0.9]]
    return dict(text="สวัสดีครับวันนี้", tokens=tokens, model_seconds=0.01)


def wav(seconds: float) -> bytes:
    t = np.arange(int(seconds * 16000)) / 16000
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.sin(2 * np.pi * 440 * t) * 8000).astype("<i2").tobytes())
    return buf.getvalue()


@pytest.fixture(scope="module")
def client():
    jobs.engine_transcribe = fake_engine
    segment.OFFSET_S = 0.0  # timing calibration has its own self-test; here the fake token times must come through
    with TestClient(web.app, base_url="http://localhost") as c:
        yield c


def upload(client, data=None, name="a.wav", **form):
    return client.post("/api/recordings", files={"file": (name, data or wav(4), "audio/wav")}, data=form)


def finish(client, job_id):
    for _ in range(100):
        j = client.get(f"/api/jobs/{job_id}").json()
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_upload_to_transcript_export_and_delete(client):
    r = upload(client, name="ประชุม.wav")
    assert r.status_code == 202, r.text
    rid, jid = r.json()["recording_id"], r.json()["job_ids"][0]
    assert finish(client, jid)["status"] == "done"

    rec = client.get(f"/api/recordings/{rid}").json()
    assert rec["title"] == "ประชุม.wav" and abs(rec["duration_s"] - 4) < 0.01 and rec["peaks"]
    t = rec["transcripts"][0]
    assert [s["text"] for s in t["segments"]] == ["สวัสดีครับ", "วันนี้"]
    assert t["segments"][1]["start"] == 2.0

    srt = client.get(f"/api/transcripts/{t['id']}/export?format=srt")
    assert "00:00:00,100 --> 00:00:00,800\nสวัสดีครับ" in srt.text and "filename*=UTF-8''" in srt.headers["content-disposition"]
    assert client.get(f"/api/transcripts/{t['id']}/export?format=vtt").text.startswith("WEBVTT")
    assert client.get(f"/api/transcripts/{t['id']}/export?format=txt&timestamps=false").text == "สวัสดีครับ\nวันนี้\n"
    assert client.get(f"/api/transcripts/{t['id']}/export?format=json").json()["model"] == "openthai-edge"
    assert client.get(f"/api/transcripts/{t['id']}/export?format=exe").status_code == 422

    part = client.get(f"/api/recordings/{rid}/audio", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.content) == 100 and part.content[:4] == b"OggS"
    assert client.get(f"/recordings/{rid}").status_code == 200

    assert not store.wav_path(rid).exists()  # the full-quality copy is removed once transcribed
    assert client.delete(f"/api/recordings/{rid}").status_code == 204
    assert not store.audio_path(rid).exists() and client.get(f"/api/recordings/{rid}").status_code == 404


def test_rejections_leave_nothing_behind(client, monkeypatch):
    before = len(client.get("/api/recordings").json())
    assert upload(client, b"this is not audio", "x.mp3").status_code == 400
    assert upload(client, model="other").status_code == 422
    assert upload(client, head="xyz").status_code == 422
    assert client.post("/api/recordings", files={"file": ("a.wav", wav(1))}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    monkeypatch.setattr(audio, "MAX_SECONDS", 2)
    r = upload(client)
    assert r.status_code == 413 and "2 ชั่วโมง" in r.json()["detail"]
    assert len(client.get("/api/recordings").json()) == before
    assert list((store.DATA / "tmp").iterdir()) == []


def mp3_with_junk_tail(seconds: float = 6) -> bytes:
    """A good MP3 followed by non-audio text, as some recorder apps write it."""
    t = np.arange(int(seconds * 16000)) / 16000
    x = (np.sin(2 * np.pi * 440 * t) * 0.3).astype("float32")
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp3") as out:
        stream = out.add_stream("libmp3lame", rate=16000, layout="mono")
        frame = av.AudioFrame.from_ndarray(x[None], format="flt", layout="mono")
        frame.sample_rate = 16000
        out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return buf.getvalue() + b",".join(str(i).encode() for i in range(4000))


def test_unreadable_data_is_skipped_and_reported(client, monkeypatch):
    r = upload(client, mp3_with_junk_tail(), "junk.mp3")
    assert r.status_code == 202, r.text
    assert finish(client, r.json()["job_ids"][0])["status"] == "done"
    rec = client.get(f"/api/recordings/{r.json()['recording_id']}").json()
    assert "ข้ามข้อมูล" in rec["note"] and 5.5 < rec["duration_s"] < 6.6, rec["note"]
    monkeypatch.setattr(audio, "MIN_DECODED", 2.0)  # the same file counts as badly damaged under an impossible threshold
    bad = upload(client, mp3_with_junk_tail(), "junk.mp3")
    assert bad.status_code == 400 and "เสียหายมาก" in bad.json()["detail"], bad.text


def test_engine_failure_is_reported_on_the_job(client, monkeypatch):
    def broken(*_):
        raise RuntimeError("engine พัง")

    monkeypatch.setattr(jobs, "engine_transcribe", broken)
    r = upload(client)
    j = finish(client, r.json()["job_ids"][0])
    assert j["status"] == "error" and "engine พัง" in j["error"]
    assert client.get(f"/api/recordings/{r.json()['recording_id']}").json()["transcripts"] == []


def test_long_audio_is_cut_into_pieces():
    x = np.random.default_rng(0).normal(0, 0.1, 16000 * 700).astype("float32")
    spans = audio.pieces(x)
    assert len(spans) >= 3 and spans[0][0] == 0 and spans[-1][1] == len(x)
    assert all(b - a <= 300 * 16000 for a, b in spans) and all(p[1] == q[0] for p, q in zip(spans, spans[1:]))
