"""Web API tests with a fake engine (no model needed). Run inside the web image:

docker compose run --rm --no-deps -v ./tests:/tests:ro web sh -c "pip install -q pytest httpx && pytest -q -p no:cacheprovider /tests/test_api.py"
"""

import io
import os
import sqlite3
import sys
import tempfile
import threading
import time
import wave
import zlib
from types import SimpleNamespace

import av
import httpx
import numpy as np
import pytest

DATA = tempfile.mkdtemp()
os.environ["DATA_DIR"] = DATA
sys.path.insert(0, os.getenv("APP_DIR", "/app"))

from fastapi.testclient import TestClient  # noqa: E402

import app as web  # noqa: E402
import audio  # noqa: E402
import jobs  # noqa: E402
import models  # noqa: E402
import store  # noqa: E402

REAL_ENGINE = jobs.engine_transcribe  # the client fixture puts a fake in its place


def fake_engine(model, wav, options):
    polite = "คับ" if model == "typhoon-asr-edge" else "ครับ"  # the second model mishears one letter
    tokens = [["สวัสดี", 0.1, 0.5, 0.9], [polite, 0.5, 0.8, 0.9], ["วันนี้", 2.0, 2.4, 0.9]]
    return dict(text=f"สวัสดี{polite}วันนี้", tokens=tokens, model_seconds=0.01)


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
    for m in models.MODELS.values():
        m["lag_s"] = 0.0  # timing calibration has its own self-test; here the fake token times must come through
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
    assert upload(client, models="other").status_code == 422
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


@pytest.mark.parametrize("limit_s", [12, 0])  # 0: every piece reports truncated, so the re-cutting must stop by itself
def test_truncated_pieces_are_cut_shorter(monkeypatch, limit_s):
    sent = []

    def capped(model, wav_, options):
        seconds = (len(wav_) - 44) / 2 / 16000
        sent.append(seconds)
        return dict(text="คำ", truncated=seconds > limit_s, model_seconds=1.0)

    monkeypatch.setattr(jobs, "engine_transcribe", capped)
    x = np.random.default_rng(0).normal(0, 0.1, 16000 * 28).astype("float32")
    results, model_s = jobs.transcribe_span("typhoon-whisper-turbo", {}, x, 0, len(x))
    ends = [start + length for start, length, *_ in results]
    assert results[0][0] == 0 and ends[-1] == pytest.approx(28)
    assert [r[0] for r in results[1:]] == pytest.approx(ends[:-1])  # contiguous
    assert all(length <= (limit_s or jobs.MIN_RECUT_S) for _, length, *_ in results)
    assert model_s == len(sent) > len(results)  # discarded decodes are counted


def test_several_models_add_more_search_and_events(client):
    r = upload(client, models=["openthai-edge", "typhoon-asr-edge"])
    assert r.status_code == 202 and len(r.json()["job_ids"]) == 2
    rid = r.json()["recording_id"]
    for jid in r.json()["job_ids"]:
        assert finish(client, jid)["status"] == "done"
    assert [t["model"] for t in client.get(f"/api/recordings/{rid}").json()["transcripts"]] == ["openthai-edge", "typhoon-asr-edge"]
    assert not store.wav_path(rid).exists()

    more = client.post(f"/api/recordings/{rid}/jobs", data={"models": ["typhoon-whisper-turbo"]})  # decoded from the Opus copy
    assert more.status_code == 202 and finish(client, more.json()["job_ids"][0])["status"] == "done"
    assert client.post(f"/api/recordings/{rid}/jobs", data={"models": ["nope"]}).status_code == 422
    assert client.post("/api/recordings/unknown/jobs", data={"models": ["openthai-edge"]}).status_code == 404

    assert rid in [x["id"] for x in client.get("/api/recordings", params={"q": "วันนี้"}).json()]  # transcript text
    assert client.get("/api/recordings", params={"q": "100%_no"}).json() == []  # LIKE wildcards are escaped
    events = client.get("/api/events?once=true")
    assert events.headers["content-type"].startswith("text/event-stream") and events.text.startswith("data: [") and rid in events.text
    assert {m["id"] for m in client.get("/api/models").json()} == set(models.MODELS)
    for path in ("/", "/recordings", f"/recordings/{rid}", "/benchmark"):
        assert client.get(path).status_code == 200, path


def test_cancel_stops_at_the_next_piece(client, monkeypatch):
    release = threading.Event()
    calls = []

    def slow(model, wav_, options):
        calls.append(1)
        release.wait(5)
        return fake_engine(model, wav_, options)

    monkeypatch.setattr(jobs, "engine_transcribe", slow)
    monkeypatch.setattr(audio, "pieces", lambda x: [(0, len(x) // 2), (len(x) // 2, len(x))])
    r = upload(client, models=["openthai-edge", "typhoon-asr-edge"])
    rid, (first, second) = r.json()["recording_id"], r.json()["job_ids"]
    for _ in range(100):
        if calls:
            break
        time.sleep(0.05)
    assert client.delete(f"/api/jobs/{second}").status_code == 204  # still queued: never starts
    assert client.delete(f"/api/jobs/{first}").status_code == 204  # running: stops after the current piece
    release.set()
    time.sleep(0.5)
    assert len(calls) == 1
    assert [client.get(f"/api/jobs/{j}").json()["status"] for j in (first, second)] == ["cancelled", "cancelled"]
    assert client.get(f"/api/recordings/{rid}").json()["transcripts"] == [] and not store.wav_path(rid).exists()
    assert client.delete(f"/api/jobs/{first}").status_code == 409


def test_correct_into_a_reference_score_and_compare(client):
    r = upload(client, models=["openthai-edge", "typhoon-asr-edge"])
    rid = r.json()["recording_id"]
    for jid in r.json()["job_ids"]:
        finish(client, jid)
    openthai, typhoon = [t["id"] for t in client.get(f"/api/recordings/{rid}").json()["transcripts"]]
    base = f"/api/recordings/{rid}/reference"
    assert client.get(base).json() == {"reference": None, "scores": []}
    assert client.put(f"{base}/0", json={"text": "x"}).status_code == 422  # nothing to start from
    assert client.put(f"{base}/9", json={"text": "x", "base": openthai}).status_code == 404

    out = client.put(f"{base}/0", json={"text": "  สวัสดีครับ  ", "base": openthai}).json()  # first sentence confirmed as it is
    assert (out["reference"]["checked"], out["reference"]["total"]) == (1, 2)
    assert {s["model"]: s["cer"] for s in out["scores"]} == {"openthai-edge": 0.0, "typhoon-asr-edge": 10.0}  # ร lost: 1 of 10

    out = client.put(f"{base}/1", json={"text": "วันนี้ดี"}).json()  # both models missed the last word
    cer = {s["model"]: (s["cer"], s["deletions"]) for s in out["scores"]}
    assert cer["openthai-edge"][1] == 2 and cer["typhoon-asr-edge"][1] == 3, cer
    segs = out["reference"]["segments"]
    assert segs[1]["edited"] and segs[1]["words"] == [] and segs[0]["words"], segs
    assert out["scores"][0]["base"] is True

    assert client.post(base, json={}).json()["reference"]["checked"] == 2
    assert client.get(f"{base}/export?format=txt&timestamps=false").text == "สวัสดีครับ\nวันนี้ดี\n"
    rows = client.get(f"/api/recordings/{rid}/compare?a=reference&b={typhoon}").json()
    assert rows["difference"] > 0 and len(rows["rows"]) == 2
    assert any(tag == "del" for row in rows["rows"] for _, tag in row["left"])
    assert client.get(f"/api/recordings/{rid}/compare?a={openthai}&b=nope").status_code == 404
    assert client.get(f"/recordings/{rid}/compare").status_code == 200
    listed = next(x for x in client.get("/api/recordings").json() if x["id"] == rid)
    assert listed["reference"] == {"checked": 2, "total": 2}

    assert client.put(f"{base}/0", json={"text": "x"}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.delete(base).status_code == 204 and client.get(base).json()["reference"] is None
    assert client.get(f"{base}/export").status_code == 404


def test_model_without_converted_files_is_not_offered(client, monkeypatch):
    import httpx

    states = {"typhoon-whisper-turbo": "not_loaded", "typhoon-whisper-large-v3": "not_converted"}
    monkeypatch.setattr(web.httpx, "get", lambda url, **kw: httpx.Response(200, json={"status": "ok", "models": states}))
    rows = {m["id"]: m for m in client.get("/api/models").json()}
    assert rows["typhoon-whisper-turbo"]["available"] is True
    assert rows["typhoon-whisper-large-v3"]["available"] is False and "ยังไม่ได้แปลงโมเดล" in rows["typhoon-whisper-large-v3"]["why"]

    for body in ({"text": "ok"}, {"json": []}, {"json": {"models": None}}):  # an unexpected body keeps the engine available
        monkeypatch.setattr(web.httpx, "get", lambda url, **kw: httpx.Response(200, **body))
        assert client.get("/api/models").json()[0]["available"] is True


def test_typhoon_api_is_opt_in_and_never_leaks_the_key(client, monkeypatch):
    import httpx
    import jobs

    monkeypatch.delenv("TYPHOON_API_KEY", raising=False)
    row = next(m for m in client.get("/api/models").json() if m["id"] == "typhoon-api")
    assert row["available"] is False and row["why"] == "ยังไม่ใส่ API key"
    refused = client.post("/api/recordings", files={"file": ("a.wav", b"x", "audio/wav")}, data={"models": "typhoon-api"})
    assert refused.status_code == 422

    monkeypatch.setenv("TYPHOON_API_KEY", "sk-secret-123")
    monkeypatch.setattr(jobs.time, "sleep", lambda s: None)
    answers = [httpx.Response(429), httpx.Response(200, json={"text": "สวัสดี"})]
    sent = {}

    def post(url, **kw):
        sent.update(url=url, **kw)
        return answers.pop(0)

    monkeypatch.setattr(jobs.httpx, "post", post)
    assert jobs.typhoon_transcribe(b"wav")["text"] == "สวัสดี"
    assert sent["url"].startswith("https://api.opentyphoon.ai/") and sent["data"] == {"model": "typhoon-asr-realtime"}
    assert sent["headers"]["Authorization"] == "Bearer sk-secret-123"
    answers[:] = [
        httpx.Response(200, json={"text": "ค\u0e4d\u0e32 น\u0e4d\u0e49\u0e32 น\u0e49\u0e4d\u0e32"})
    ]  # sara am sent as two characters
    assert jobs.typhoon_transcribe(b"wav")["text"] == "ค\u0e33 น\u0e49\u0e33 น\u0e49\u0e33"
    for status in (401, 400):
        answers[:] = [httpx.Response(status, text="bad key sk-secret-123")]
        with pytest.raises(RuntimeError) as failed:
            jobs.typhoon_transcribe(b"wav")
        assert "secret" not in str(failed.value)


def test_benchmark_page_with_and_without_results(client, monkeypatch, tmp_path):
    import app

    if (app.RESULTS / "thai_analysis.json").exists():
        assert "คลิปที่ผิดมากที่สุด" in client.get("/benchmark").text
        assert "Typhoon Whisper เทียบ OpenThai" in client.get("/benchmark").text
        assert "ไฟล์ยาว: บันไดความยาว" in client.get("/benchmark").text
        assert "OpenThai Edge ตามจำนวน threads" in client.get("/benchmark").text
    monkeypatch.setattr(app, "RESULTS", tmp_path)
    assert "ยังไม่มีผล" in client.get("/benchmark").text


def fail_once(monkeypatch, target, name, error):
    """Replace target.name so that its first call raises and later calls work."""
    real, calls = getattr(target, name), []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise error
        return real(*args, **kwargs)

    monkeypatch.setattr(target, name, flaky)
    return calls


def test_queue_survives_a_database_error(client, monkeypatch):
    monkeypatch.setattr(jobs, "RETRY_S", 0.05, raising=False)
    fail_once(monkeypatch, store, "next_job", sqlite3.OperationalError("database is locked"))
    assert finish(client, upload(client).json()["job_ids"][0])["status"] == "done"


def test_job_is_retried_when_its_failure_cannot_be_saved(client, monkeypatch):
    monkeypatch.setattr(jobs, "RETRY_S", 0.05, raising=False)
    fail_once(monkeypatch, jobs, "engine_transcribe", RuntimeError("engine พัง"))
    calls = fail_once(monkeypatch, store, "fail_job", sqlite3.OperationalError("database is locked"))
    assert finish(client, upload(client).json()["job_ids"][0])["status"] == "done"  # not left "running" for ever
    assert len(calls) == 1


def test_startup_removes_a_half_written_upload(client):
    stale = store.DATA / "tmp" / "0123.upload"
    stale.write_bytes(b"x")
    store.init()
    assert not stale.exists()


def test_audio_is_on_disk_before_the_row_is_written(client, monkeypatch):
    """The row survives a power cut (SQLite syncs), so both audio files must be synced before it is written."""
    synced, at_row = {}, {}
    real_fsync, real_add = os.fsync, store.add_recording

    def fsync(fd):
        path = os.readlink(f"/proc/self/fd/{fd}")
        synced[path] = os.path.getsize(path)
        real_fsync(fd)

    def add(rid, *args):
        at_row.update(synced=dict(synced), files=[str(store.audio_path(rid)), str(store.wav_path(rid))])
        at_row["sizes"] = [os.path.getsize(p) for p in at_row["files"]]
        real_add(rid, *args)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(store, "add_recording", add)
    assert finish(client, upload(client).json()["job_ids"][0])["status"] == "done"
    assert [at_row["synced"].get(p) for p in at_row["files"]] == at_row["sizes"]
    assert all(os.path.dirname(p) in at_row["synced"] for p in at_row["files"])  # the new names too


def talk(seconds: int = 100) -> bytes:
    """Noise with a 1 s pause every 10 s, so it is cut into several pieces and most of them start in silence."""
    x = np.random.default_rng(1).normal(0, 0.1, 16000 * seconds).astype("float32")
    for s in range(9, seconds, 10):
        x[s * 16000 : (s + 1) * 16000] = 0
    return audio.wav_bytes(x)


def piece_engine(monkeypatch, limit_s=60.0, fail_at=None):
    """A fake engine whose text depends on the audio it gets, so mixed-up pieces show. Returns what was sent to it."""
    sent = []

    def engine(model, wav_, options):
        sent.append(zlib.crc32(wav_))
        if len(sent) == fail_at:
            raise RuntimeError("engine พัง")
        tokens = [["คำ", 0.1, 0.5, 0.9], [str(sent[-1]), 2.0, 2.4, 0.9]]
        return dict(text=f"คำ{sent[-1]}", tokens=tokens, truncated=(len(wav_) - 44) / 32000 > limit_s, model_seconds=1.0)

    monkeypatch.setattr(jobs, "engine_transcribe", engine)
    return sent


def kept_pieces(jid: str) -> list:
    with store.db() as con:
        return con.execute("SELECT wall_s FROM job_pieces WHERE job_id=?", (jid,)).fetchall()


def failed_job(client, monkeypatch, fail_at=3):
    piece_engine(monkeypatch, fail_at=fail_at)
    r = upload(client, talk()).json()
    assert finish(client, r["job_ids"][0])["status"] == "error"
    return r["recording_id"], r["job_ids"][0]


@pytest.mark.parametrize("limit_s, how", [(60, "retry"), (12, "retry"), (60, "restart")])  # 12: saved pieces were re-cut
def test_job_resumes_from_the_unfinished_piece(client, monkeypatch, limit_s, how):
    whole = piece_engine(monkeypatch, limit_s)
    r = upload(client, talk()).json()
    assert finish(client, r["job_ids"][0])["status"] == "done"
    want = client.get(f"/api/recordings/{r['recording_id']}").json()["transcripts"][0]

    piece_engine(monkeypatch, limit_s, fail_at=len(whole))  # breaks on the very last request
    r = upload(client, talk()).json()
    rid, jid = r["recording_id"], r["job_ids"][0]
    j = finish(client, jid)
    assert j["status"] == "error" and j["pieces_done"] == j["pieces_total"] - 1 >= 3, j
    assert store.wav_path(rid).exists()
    with store.db() as con:
        con.execute("UPDATE job_pieces SET wall_s=1000 WHERE job_id=?", (jid,))

    again = piece_engine(monkeypatch, limit_s)
    if how == "retry":
        assert client.post(f"/api/jobs/{jid}/retry").status_code == 202
    else:  # as if the web had stopped while this job was running
        store.set_job(jid, status="running", error=None)
        store.init()
        assert store.job(jid)["pieces_done"] == j["pieces_done"]
    assert finish(client, jid)["status"] == "done"
    assert 0 < len(again) < len(whole) and again == whole[-len(again) :]  # only what was missing
    got = client.get(f"/api/recordings/{rid}").json()["transcripts"][0]
    assert got["segments"] == want["segments"] and got["cuts"] == want["cuts"]
    assert got["elapsed_model_s"] == want["elapsed_model_s"] == len(whole)
    assert got["elapsed_total_s"] >= 1000 * j["pieces_done"]  # includes the time the reused pieces took
    assert kept_pieces(jid) == [] and not store.wav_path(rid).exists()


def test_discarding_a_failed_job_leaves_nothing(client, monkeypatch):
    rid, jid = failed_job(client, monkeypatch)
    assert len(kept_pieces(jid)) == 2 and store.wav_path(rid).exists()
    assert client.post(f"/api/jobs/{jid}/retry", headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.delete(f"/api/jobs/{jid}").status_code == 204
    assert store.job(jid)["status"] == "cancelled" and kept_pieces(jid) == [] and not store.wav_path(rid).exists()
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 409
    assert client.post("/api/jobs/unknown/retry").status_code == 404

    rid, jid = failed_job(client, monkeypatch)
    assert client.delete(f"/api/recordings/{rid}").status_code == 204
    assert kept_pieces(jid) == [] and not store.wav_path(rid).exists()

    rid, jid = failed_job(client, monkeypatch, fail_at=1)  # nothing to resume from, so no copy is kept
    assert not store.wav_path(rid).exists()


def test_startup_keeps_only_the_audio_a_job_still_needs(client, monkeypatch):
    rid, jid = failed_job(client, monkeypatch)
    leaked = store.wav_path("0123")
    leaked.write_bytes(b"x")
    store.init()
    assert store.wav_path(rid).exists() and not leaked.exists()
    piece_engine(monkeypatch)
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 202 and store.job(jid)["error"] is None
    assert finish(client, jid)["status"] == "done"


def test_a_job_cancelled_while_it_is_picked_stays_cancelled(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA", tmp_path)
    store.init()
    store.add_recording("r", "t", "t.wav", 1.0, [])
    jid = store.add_job("r", "openthai-edge", {})
    real = store.now
    monkeypatch.setattr(store, "now", lambda: (monkeypatch.setattr(store, "now", real), store.cancel_job(jid), real())[2])
    assert store.next_job() is None and store.job(jid)["status"] == "cancelled"


def test_cancelling_a_running_job_leaves_no_pieces(client, monkeypatch):
    blocked, release, calls = threading.Event(), threading.Event(), []

    def slow(model, wav_, options):
        calls.append(1)
        if len(calls) == 2:
            blocked.set()
            release.wait(5)
        return fake_engine(model, wav_, options)

    monkeypatch.setattr(jobs, "engine_transcribe", slow)
    r = upload(client, talk()).json()
    rid, jid = r["recording_id"], r["job_ids"][0]
    assert blocked.wait(5)
    assert len(kept_pieces(jid)) == 1
    assert client.delete(f"/api/jobs/{jid}").status_code == 204
    release.set()
    time.sleep(0.5)
    assert len(calls) == 2 and kept_pieces(jid) == [] and not store.wav_path(rid).exists()
    assert client.post(f"/api/jobs/{jid}/retry").status_code == 409

    monkeypatch.setattr(jobs, "engine_transcribe", fake_engine)
    done = upload(client).json()["job_ids"][0]
    assert finish(client, done)["status"] == "done"
    assert client.post(f"/api/jobs/{done}/retry").status_code == 409


def engine_line(monkeypatch, *script):
    """The real engine_transcribe on a scripted connection: each item is an exception to raise, or None for an answer.
    The last item repeats. Every send takes 4 s, like looking up a stopped container. Returns (sends, sleeps)."""
    sends, sleeps = [], []

    def post(url, **kw):
        step = script[min(len(sends), len(script) - 1)]
        sends.append(url)
        if step is not None:
            raise step
        return httpx.Response(200, json=fake_engine("openthai-edge", b"", {}))

    monkeypatch.setattr(jobs, "engine_transcribe", REAL_ENGINE)
    monkeypatch.setattr(jobs.httpx, "post", post)
    clock = SimpleNamespace(sleep=sleeps.append, perf_counter=time.perf_counter, monotonic=lambda: sum(sleeps) + 4 * len(sends))
    monkeypatch.setattr(jobs, "time", clock)
    return sends, sleeps


@pytest.mark.parametrize("error", [httpx.ReadError, httpx.WriteError, httpx.CloseError, httpx.RemoteProtocolError])
def test_a_dropped_connection_sends_the_piece_again(client, monkeypatch, error):
    sends, _ = engine_line(monkeypatch, error("gone"), None)
    assert finish(client, upload(client).json()["job_ids"][0])["status"] == "done" and len(sends) == 2

    sends, _ = engine_line(monkeypatch, error("gone"))
    j = finish(client, upload(client).json()["job_ids"][0])
    assert j["status"] == "error" and "หลุด" in j["error"] and len(sends) == 3, j


def test_engine_waits_and_timeouts(monkeypatch):
    def send():
        return jobs.engine_transcribe("openthai-edge", b"", {})

    off = httpx.ConnectError("refused")
    sends, sleeps = engine_line(monkeypatch, httpx.ReadTimeout("slow"))  # a timeout is not retried
    with pytest.raises(RuntimeError, match="30 นาที"):
        send()
    assert len(sends) == 1
    for before in ([], [httpx.ReadError("gone")]):  # off from the start (a reboot), or restarting after a drop
        sends, sleeps = engine_line(monkeypatch, *before, *[off] * 15, None)
        assert send()["text"] and len(sends) == len(before) + 16
        sends, sleeps = engine_line(monkeypatch, *before, off)
        with pytest.raises(RuntimeError, match="ติดต่อ engine"):
            send()
        assert 120 <= sum(sleeps) + 4 * len(sends) <= 132  # by the clock, not by the number of tries


def test_a_version_3_database_is_migrated_with_its_data(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA", tmp_path)
    con = sqlite3.connect(tmp_path / "lab.db")
    con.executescript(
        store.SCHEMA
        + "ALTER TABLE recordings ADD COLUMN note TEXT;"
        + store.REFERENCE_SCHEMA
        + """
        INSERT INTO recordings VALUES ('r', 'ชื่อ', 'a.wav', 4.0, '[]', 'now', NULL);
        INSERT INTO transcripts VALUES ('t', 'r', 'openthai-edge', '{}', '[]', 1.0, 2.0, 'now');
        INSERT INTO segments VALUES ('t', 0, 0.0, 1.0, 'สวัสดี', '[]');
        INSERT INTO reference_segments VALUES ('r', 0, 0.0, 1.0, 'สวัสดี', '[]', 't', 1, 0);
        INSERT INTO jobs VALUES ('ok', 'r', 'openthai-edge', '{}', 'done', 3, 3, NULL, 't', 'now', 'now');
        INSERT INTO jobs VALUES ('bad', 'r', 'openthai-edge', '{}', 'error', 19, 32, 'x', NULL, 'now', 'now');
        PRAGMA user_version=3;"""
    )
    con.commit()
    con.close()
    store.init()
    store.init()  # a second start changes nothing
    with store.db() as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 4
        assert con.execute("SELECT COUNT(*) FROM job_pieces").fetchone()[0] == 0
    rec = store.recording("r")
    assert rec["title"] == "ชื่อ" and rec["transcripts"][0]["segments"][0]["text"] == "สวัสดี"
    assert {j["id"]: (j["status"], j["pieces_done"], j["pieces_total"]) for j in rec["jobs"]} == {
        "ok": ("done", 3, 3),
        "bad": ("error", 0, 32),
    }
    assert store.reference("r")["segments"][0]["checked"]
