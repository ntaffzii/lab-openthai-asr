"""Web app: upload -> background jobs (one per chosen model) -> transcripts with timestamps -> read, compare by tab, export."""

import asyncio
import json
import logging
import os
import shutil
import unicodedata
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import audio
import jobs
import models
import review
import store

BASE = Path(__file__).parent
RESULTS = Path(os.getenv("RESULTS_DIR", "/results"))
MAX_BYTES = int(2.5 * 1024**3)
DATASETS = [("fleurs", "FLEURS (เสียงอ่าน)"), ("tvspeech", "TVSpeech (รายการทีวี)"), ("isan", "อีสาน")]
CLASSES = [
    ("consonant", "พยัญชนะ"),
    ("leading_vowel", "สระหน้า"),
    ("above_below_vowel", "สระบน/ล่าง"),
    ("following_vowel", "สระหลัง"),
    ("tone_mark", "วรรณยุกต์"),
    ("thanthakhat", "การันต์"),
]
BENCH_MODELS = [("openthai", "OpenThai Edge", "--model-openthai"), ("typhoon_edge", "Typhoon ASR Edge", "--model-typhoon")]
VARIANTS = [
    ("openthai", "OpenThai · NeMo TDT", "openthai_edge_nemo_tdt_fleurs"),
    ("openthai_onnx", "OpenThai · ONNX TDT (ตัวที่เว็บใช้)", "openthai_onnx_tdt_fp32_fleurs"),
    ("openthai_int8", "OpenThai · ONNX TDT int8", "openthai_onnx_tdt_int8_fleurs"),
    ("openthai_ctc", "OpenThai · ONNX CTC", "openthai_onnx_ctc_fp32_fleurs"),
    ("typhoon_edge", "Typhoon ASR Edge · NeMo TDT", "typhoon_asr_edge_tdt_fleurs"),
]
CATEGORIES = [
    ("with_digits", "มีตัวเลข"),
    ("without_digits", "ไม่มีตัวเลข"),
    ("with_latin_words", "มีคำอังกฤษ"),
    ("without_latin_words", "ไม่มีคำอังกฤษ"),
    ("shorter_than_5s", "สั้นกว่า 5 วินาที"),
    ("5_to_15s", "5–15 วินาที"),
    ("longer_than_15s", "ยาวกว่า 15 วินาที"),
    ("slow_speech", "พูดช้า"),
    ("medium_speech", "พูดปานกลาง"),
    ("fast_speech", "พูดเร็ว"),
]
WORST = 8


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.init()
    jobs.start()
    yield


logging.basicConfig(level=logging.INFO)
app = FastAPI(title="lab-openthai-asr", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


def icon(name: str) -> Markup:
    svg = (BASE / "static" / "vendor" / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    return Markup(svg.replace("<svg", '<svg aria-hidden="true"', 1))  # trusted, pinned package file


def asset(path: str) -> str:
    """/static URL that changes when the file does, so a rebuilt app is never shown with a stale cached script or style."""
    return f"/static/{path}?v={int((BASE / 'static' / path).stat().st_mtime)}"


templates.env.globals.update(icon=icon, asset=asset, MODELS=models.MODELS)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Localhost app, but any website the browser visits can POST to it: refuse foreign origins and oversize bodies early."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            return JSONResponse({"detail": "คำขอจากเว็บอื่นถูกปฏิเสธ"}, status_code=403)
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > MAX_BYTES + 1024 * 1024:
            return JSONResponse({"detail": "ไฟล์ใหญ่เกิน 2.5 GB"}, status_code=413)
    return await call_next(request)


# added after `guard` so it runs first: blocks DNS-rebinding Host headers
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "web", "testserver"])


def read(name: str):
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def benchmark_data() -> dict:
    """Table rows and chart specs from the result files; anything not measured is simply absent."""
    analysis = read("thai_analysis.json") or {}
    speed = {}
    for name in ("phase1_fleurs_th_test.json", "phase2_tvspeech_isan.json"):
        for row in (read(name) or {}).get("rows", []):
            if row.get("speed"):
                speed[row["run"]] = row["speed"]["x_realtime_model"]
    runs = {
        "fleurs": ("openthai_edge_nemo_tdt_fleurs", "typhoon_asr_edge_tdt_fleurs"),
        "tvspeech": ("openthai_onnx_tdt_fp32_tvspeech", "typhoon_asr_edge_tdt_tvspeech"),
        "isan": ("openthai_onnx_tdt_fp32_isan", "typhoon_asr_edge_tdt_isan"),
    }
    rows = []
    for key, label in DATASETS:
        if key not in analysis:
            continue
        systems, paired = analysis[key]["systems"], analysis[key]["paired"]["all"]
        rows.append(
            dict(
                key=key,
                label=label,
                clips=systems["openthai"]["clips"],
                openthai=systems["openthai"],
                typhoon=systems["typhoon_edge"],
                paired=paired,
                speed=[speed.get(r) for r in runs[key]],
            )
        )
    charts = []
    if rows:
        labels = [r["label"] for r in rows]

        def series(pick):
            return [dict(label=m[1], color=m[2], values=[pick(r, i) for r in rows]) for i, m in enumerate(BENCH_MODELS)]

        charts.append(
            dict(id="chart-cer", labels=labels, unit="CER (%)", series=series(lambda r, i: r["openthai" if i == 0 else "typhoon"]["cer"]))
        )
        charts.append(dict(id="chart-speed", labels=labels, unit="เท่าของเวลาจริง", series=series(lambda r, i: r["speed"][i])))
        fleurs = analysis["fleurs"]["systems"]
        charts.append(
            dict(
                id="chart-chars",
                labels=[c[1] for c in CLASSES],
                unit="อัตราผิด (%) บน FLEURS",
                series=[
                    dict(label=m[1], color=m[2], values=[fleurs[m[0]]["char_classes"][c[0]]["error_rate"] for c in CLASSES])
                    for m in BENCH_MODELS
                ],
            )
        )
    robust = read("robustness.json")
    if robust:
        charts.append(
            dict(
                id="chart-robust",
                labels=[r["label"] for r in robust["rows"]],
                unit="CER (%)",
                series=[dict(label=m[1], color=m[2], values=[r[m[0]] for r in robust["rows"]]) for m in BENCH_MODELS],
            )
        )
    return dict(rows=rows, charts=charts, robust=robust, **benchmark_details(analysis, speed, rows))


LADDER = [
    ("openthai-edge", False, "OpenThai"),
    ("typhoon-asr-edge", False, "Typhoon Edge"),
    ("typhoon-whisper-turbo", False, "Whisper Turbo"),
    ("typhoon-whisper-turbo", True, "Turbo บน GPU"),
    ("typhoon-whisper-large-v3", False, "Whisper Large-v3"),
    ("typhoon-isan-whisper", False, "Whisper Isan"),
]


def length_ladder(doc: dict) -> dict:
    """phase3_length.json as a minutes x system grid (web path) plus the whole-file direct rows."""
    rows = doc["rows"]
    web = {
        (r["model"], r.get("options", {}).get("device") == "gpu", r["minutes"]): r
        for r in rows
        if r["mode"] == "web" and r["status"] == "done"
    }
    labels = {m: label for m, gpu, label in LADDER if not gpu}
    direct = [
        dict(r, system=labels[r["model"]] + (" (GPU)" if r.get("options", {}).get("device") == "gpu" else ""))
        for r in rows
        if r["mode"] == "direct"
    ]
    return dict(
        head=[c[2] for c in LADDER],
        machine=doc.get("machine"),
        grid=[(m, [web.get((model, gpu, m)) for model, gpu, _ in LADDER]) for m in sorted({k[2] for k in web})],
        direct=sorted(direct, key=lambda r: (r["minutes"], r["system"])),
    )


def speed_tables(res: dict) -> dict:
    """phase4_speed.json as the OpenThai threads grid, one row per other setting, and Docker against native."""
    http = [r for r in res["rows"] if r["kind"] == "http"]
    edge = [r for r in http if r["model"] == "openthai-edge"]
    threads = sorted({r["threads"] for r in edge})
    grid = []
    for head in ("tdt", "ctc"):
        for int8 in (False, True):
            cells = {r["threads"]: r for r in edge if (r["options"]["head"], r["options"]["int8"]) == (head, int8)}
            if cells:
                grid.append(
                    dict(
                        label=f"{head.upper()}, {'int8' if int8 else 'fp32'}",
                        cells=[cells.get(t) for t in threads],
                        ram=max(r["peak_rss_gb"] for r in cells.values()),
                    )
                )
    others = [
        dict(r, label=models.MODELS[r["model"]]["label"], beam=r["options"].get("beam"), words=r["options"].get("timestamps", False))
        for r in http
        if r["model"] != "openthai-edge"
    ]
    native = {}
    for r in res["rows"]:
        if r["kind"] == "native":
            native.setdefault(r["head"].upper(), {})[r["where"]] = r
    return dict(threads=threads, grid=grid, others=others, native=native, machine=res["machine"])


def benchmark_details(analysis: dict, speed: dict, rows: list) -> dict:
    """The tables under the charts; each one is empty when its result file is missing."""
    reported = {
        "fleurs": (read("phase1_fleurs_th_test.json") or {}).get("reported_by_iapp", {}),
        **(read("phase2_tvspeech_isan.json") or {}).get("reported_by_iapp", {}),
    }
    claims = [
        dict(
            label=r["label"],
            values=[
                (reported.get(r["key"], {}).get(m[0]), r["openthai" if i == 0 else "typhoon"]["cer"]) for i, m in enumerate(BENCH_MODELS)
            ],
        )
        for r in rows
    ]
    fleurs = analysis.get("fleurs", {}).get("systems", {})
    variants = [dict(label=label, speed=speed.get(run), **fleurs[key]) for key, label, run in VARIANTS if key in fleurs]
    categories, worst = [], []
    for key, label in DATASETS:
        if key not in analysis:
            continue
        systems = [analysis[key]["systems"][m[0]] for m in BENCH_MODELS]
        groups = [(name, [s["categories"].get(k) for s in systems]) for k, name in CATEGORIES]
        categories.append(dict(label=label, rows=[(name, v) for name, v in groups if all(v) and v[0]["clips"]]))
        for model, system in zip(BENCH_MODELS, systems):
            clips = [dict(id=c["id"], cer=c["cer"], **review.line_up([c["ref"]], c["hyp"])["rows"][0]) for c in system["worst"][:WORST]]
            worst.append(dict(dataset=label, model=model[1], clips=clips))
    meta = read("phase2_tvspeech_isan.json") or {}
    whisper = read("phase2_whisper.json")
    if whisper:  # same order as DATASETS, with the page's labels
        whisper = [dict(label=label, **whisper["sets"][key]) for key, label in DATASETS if key in whisper["sets"]]
    api = read("typhoon_api.json")
    if api:
        api["rows"] = [dict(label=label, **api["sets"][key]) for key, label in DATASETS if key in api["sets"]]
    ladder = read("phase3_length.json")
    phase4 = read("phase4_speed.json")
    return dict(
        claims=claims,
        variants=variants,
        categories=categories,
        worst=worst,
        pieces=read("piece_length.json"),
        whisper=whisper,
        api=api,
        ladder=length_ladder(ladder) if ladder else None,
        speeds=speed_tables(phase4) if phase4 else None,
        machine=meta.get("machine"),
        datasets=meta.get("datasets"),
    )


def page(request: Request, name: str, **context):
    return templates.TemplateResponse(request, f"{name}.html", {"page": name, **context})


@app.get("/", response_class=HTMLResponse)
def transcribe_page(request: Request):
    return page(request, "transcribe")


@app.get("/recordings", response_class=HTMLResponse)
def history_page(request: Request):
    return page(request, "history")


@app.get("/recordings/{rid}", response_class=HTMLResponse)
def viewer_page(request: Request, rid: str):
    r = store.recording(rid)
    if not r:
        raise HTTPException(404, "ไม่พบรายการนี้")
    return page(request, "viewer", rid=rid, title=r["title"])


@app.get("/recordings/{rid}/compare", response_class=HTMLResponse)
def compare_page(request: Request, rid: str):
    r = store.recording(rid)
    if not r:
        raise HTTPException(404, "ไม่พบรายการนี้")
    return page(request, "compare", rid=rid, title=r["title"])


@app.get("/benchmark", response_class=HTMLResponse)
def benchmark_page(request: Request):
    return page(request, "benchmark", **benchmark_data())


def chosen(names: list[str]) -> list[str]:
    """The requested models, without repeats; 422 for an unknown one."""
    out = list(dict.fromkeys(names))
    unknown = [n for n in out if n not in models.MODELS]
    if unknown or not out:
        raise HTTPException(422, f"ไม่รู้จักโมเดล: {', '.join(unknown)}" if unknown else "เลือกโมเดลอย่างน้อยหนึ่งตัว")
    if "typhoon-api" in out and not models.typhoon_key():
        raise HTTPException(422, "Typhoon API ต้องใส่ TYPHOON_API_KEY ใน .env ก่อน")
    return out


def queue(rid: str, names: list[str], head: str, int8: bool) -> list[str]:
    ids = [store.add_job(rid, n, models.options(n, head, int8)) for n in names]
    jobs.wake.set()
    return ids


@app.post("/api/recordings", status_code=202)
def create_recording(
    file: UploadFile = File(...),
    title: str = Form(""),
    model: list[str] = Form(["openthai-edge"], alias="models"),
    head: Literal["tdt", "ctc"] = Form("tdt"),
    int8: bool = Form(False),
):
    names = chosen(model)
    rid = store.new_id()  # the client's file name is only a label, never a path
    upload = store.DATA / "tmp" / f"{rid}.upload"
    try:
        with open(upload, "wb") as out:
            shutil.copyfileobj(file.file, out, 1024 * 1024)
        if upload.stat().st_size > MAX_BYTES:
            raise HTTPException(413, "ไฟล์ใหญ่เกิน 2.5 GB")
        try:
            x, skipped = audio.decode(str(upload))
        except audio.TooLong:
            raise HTTPException(413, "เสียงยาวเกิน 2 ชั่วโมง") from None
        except audio.NotAudio as e:
            raise HTTPException(400, str(e)) from None
        audio.save_opus(x, str(store.audio_path(rid)))
        audio.write_wav(store.wav_path(rid), x)
        for path in (store.audio_path(rid), store.wav_path(rid)):
            store.sync(path)  # before the row, or a power cut leaves a recording with empty audio
        name = (file.filename or "audio")[:200]
        note = f"ข้ามข้อมูลในไฟล์ที่อ่านไม่ได้ {skipped} ช่วง" if skipped else None
        store.add_recording(rid, title.strip()[:200] or name, name, len(x) / audio.SR, audio.peaks(x), note)
    except Exception:
        store.audio_path(rid).unlink(missing_ok=True)
        store.wav_path(rid).unlink(missing_ok=True)
        raise
    finally:
        upload.unlink(missing_ok=True)
    return {"recording_id": rid, "job_ids": queue(rid, names, head, int8)}


@app.post("/api/recordings/{rid}/jobs", status_code=202)
def add_jobs(rid: str, model: list[str] = Form(..., alias="models"), head: Literal["tdt", "ctc"] = Form("tdt"), int8: bool = Form(False)):
    """Transcribe a stored recording with more models, without uploading again (decoded from the stored Opus copy)."""
    names = chosen(model)
    if not store.recording(rid):
        raise HTTPException(404, "ไม่พบรายการนี้")
    return {"recording_id": rid, "job_ids": queue(rid, names, head, int8)}


@app.get("/api/recordings")
def list_recordings(limit: int = 50, q: str = ""):
    return store.recordings(min(max(limit, 1), 200), q.strip()[:100])


@app.delete("/api/jobs/{jid}", status_code=204)
def cancel_job(jid: str):
    job = store.job(jid)
    if not job:
        raise HTTPException(404, "ไม่พบงานนี้")
    if not store.cancel_job(jid):
        raise HTTPException(409, "งานนี้จบไปแล้ว")
    jobs.release(job["recording_id"])
    return Response(status_code=204)


@app.post("/api/jobs/{jid}/retry", status_code=202)
def retry_job(jid: str):
    """Queue a failed job again; it goes on from the first piece it had not finished."""
    if not store.job(jid):
        raise HTTPException(404, "ไม่พบงานนี้")
    if not store.retry_job(jid):
        raise HTTPException(409, "ถอดต่อได้เฉพาะงานที่ผิดพลาด")
    jobs.wake.set()
    return {"job_id": jid}


@app.get("/api/events")
async def events(once: bool = False):
    """Server-sent events: the recording list (with job progress) whenever it changes. once=true sends one and closes."""

    async def stream():
        last, idle = None, 0
        while True:
            data = json.dumps(await asyncio.to_thread(store.recordings, 200), ensure_ascii=False)
            if data != last:
                last, idle = data, 0
                yield f"data: {data}\n\n"
            elif (idle := idle + 1) >= 15:  # keep the connection alive
                idle = 0
                yield ": ping\n\n"
            if once:
                return
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


@app.get("/api/models")
def list_models():
    """Every model with whether it can run right now, and why not."""
    up = {"typhoon-api": bool(models.typhoon_key())}
    unconverted = set()  # the engine answers but has no files for these models
    for name, url in models.ENGINES.items():
        try:
            r = httpx.get(f"{url}/health", timeout=1.5)
            up[name] = r.status_code == 200
            unconverted.update(k for k, v in r.json()["models"].items() if v == "not_converted")
        except httpx.HTTPError:
            up[name] = False
        except (ValueError, KeyError, TypeError, AttributeError):
            pass  # an unexpected body says nothing about single models
    out = []
    for k, m in models.MODELS.items():
        if not up[m["engine"]]:
            why = "ยังไม่ใส่ API key" if m["engine"] == "typhoon-api" else "engine ยังไม่เปิด"
        else:
            why = "ยังไม่ได้แปลงโมเดล (ดู README)" if k in unconverted else None
        out.append(dict(id=k, label=m["label"], speed=m["speed"], available=why is None, why=why))
    return out


@app.get("/api/info")
def info():
    return {"disk_bytes": store.disk_bytes()}


@app.get("/api/recordings/{rid}")
def get_recording(rid: str):
    r = store.recording(rid)
    if not r:
        raise HTTPException(404, "ไม่พบรายการนี้")
    return r


@app.delete("/api/recordings/{rid}", status_code=204)
def delete_recording(rid: str):
    if not store.delete_recording(rid):
        raise HTTPException(404, "ไม่พบรายการนี้")
    return Response(status_code=204)


@app.get("/api/recordings/{rid}/audio")
def get_audio(rid: str):
    if not store.recording(rid):
        raise HTTPException(404, "ไม่พบรายการนี้")
    return FileResponse(store.audio_path(rid), media_type="audio/ogg")  # Starlette serves Range requests (206)


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    j = store.job(jid)
    if not j:
        raise HTTPException(404, "ไม่พบงานนี้")
    return j


@app.get("/api/transcripts/{tid}/export")
def export_transcript(tid: str, format: Literal["srt", "vtt", "txt", "json"] = "srt", timestamps: bool = True):
    t = store.transcript(tid)
    if not t:
        raise HTTPException(404, "ไม่พบข้อความนี้")
    return attachment(t, store.recording(t["recording_id"])["title"], format, timestamps)


def attachment(transcript: dict, title: str, fmt: str, timestamps: bool) -> Response:
    stem = title.rsplit(".", 1)[0]
    kind = {"srt": "application/x-subrip", "vtt": "text/vtt", "txt": "text/plain", "json": "application/json"}[fmt]
    return Response(
        store.export(transcript, fmt, timestamps),
        media_type=f"{kind}; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"transcript.{fmt}\"; filename*=UTF-8''{quote(stem)}.{fmt}"},
    )


class Correction(BaseModel):
    text: str | None = Field(None, max_length=20_000)  # None: the sentence is right as it is
    base: str | None = None  # transcript to start the reference from, if there is none yet


def existing(rid: str) -> dict:
    rec = store.recording(rid)
    if not rec:
        raise HTTPException(404, "ไม่พบรายการนี้")
    return rec


def reference_or_404(rid: str) -> dict:
    ref = store.reference(rid)
    if not ref:
        raise HTTPException(404, "ยังไม่มีเฉลย")
    return ref


def ensure_reference(rec: dict, base: str | None):
    if store.reference(rec["id"]):
        return
    if base not in [t["id"] for t in rec["transcripts"]]:
        raise HTTPException(422, "ต้องระบุข้อความของโมเดลที่จะใช้เป็นจุดเริ่มของเฉลย")
    store.start_reference(rec["id"], base)


def full_text(segments: list) -> str:
    return " ".join(s["text"] for s in segments)


@app.get("/api/recordings/{rid}/reference")
def get_reference(rid: str):
    """The reference (null if none) and every transcript's CER over the sentences checked so far."""
    rec = existing(rid)
    ref = store.reference(rid)
    scores = []
    if ref:
        pairs = [(s["text"], s["checked"]) for s in ref["segments"]]
        checked = [s for s in ref["segments"] if s["checked"]]
        for t in rec["transcripts"]:
            result = review.measure(pairs, full_text(t["segments"]))
            if result:
                scores.append(dict(transcript_id=t["id"], model=t["model"], base=t["id"] == ref["base_transcript_id"], **result))
        ref |= dict(checked=len(checked), total=len(ref["segments"]), checked_seconds=round(sum(s["end"] - s["start"] for s in checked), 1))
    return dict(reference=ref, scores=scores)


@app.put("/api/recordings/{rid}/reference/{idx}")
def correct_sentence(rid: str, idx: int, body: Correction):
    ensure_reference(existing(rid), body.base)
    text = None if body.text is None else unicodedata.normalize("NFC", " ".join(body.text.split()))
    if not store.check_reference(rid, idx, text):
        raise HTTPException(404, "ไม่พบประโยคนี้")
    return get_reference(rid)


@app.post("/api/recordings/{rid}/reference")
def check_all(rid: str, body: Correction):
    """Every sentence that was not corrected is declared right."""
    ensure_reference(existing(rid), body.base)
    store.check_all_reference(rid)
    return get_reference(rid)


@app.delete("/api/recordings/{rid}/reference", status_code=204)
def remove_reference(rid: str):
    existing(rid)
    store.delete_reference(rid)
    return Response(status_code=204)


@app.get("/api/recordings/{rid}/reference/export")
def export_reference(rid: str, format: Literal["srt", "vtt", "txt", "json"] = "srt", timestamps: bool = True):
    rec = existing(rid)
    ref = reference_or_404(rid)
    return attachment(dict(model="reference", segments=ref["segments"]), rec["title"], format, timestamps)


@app.get("/api/recordings/{rid}/compare")
def compare(rid: str, a: str, b: str):
    """a and b: a transcript id, or "reference". Rows follow the sentences of a."""
    rec = existing(rid)

    def side(which: str) -> list:
        if which == "reference":
            return reference_or_404(rid)["segments"]
        for t in rec["transcripts"]:
            if t["id"] == which:
                return t["segments"]
        raise HTTPException(404, "ไม่พบข้อความนี้")

    left, right = side(a), side(b)
    # a space between sentences keeps the last word of one from fusing with the first of the next on screen
    out = review.line_up([s["text"] + " " for s in left], full_text(right))
    for row, seg in zip(out["rows"], left):
        row["start"], row["end"] = seg["start"], seg["end"]
    return out


@app.get("/api/results")
def api_results():
    return benchmark_data()


@app.get("/health")
def health():
    return {"status": "ok"}
