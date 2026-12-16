"""Web app: upload -> background job -> transcript with timestamps -> read and export. Benchmark page reads results/*.json."""

import json
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from starlette.middleware.trustedhost import TrustedHostMiddleware

import audio
import jobs
import store

BASE = Path(__file__).parent
RESULTS = Path(os.getenv("RESULTS_DIR", "/results"))
MAX_BYTES = int(2.5 * 1024**3)
DATASETS = [("fleurs", "FLEURS (เสียงอ่าน)"), ("tvspeech", "TVSpeech (รายการทีวี)"), ("isan", "อีสาน")]
CLASSES = [("consonant", "พยัญชนะ"), ("leading_vowel", "สระหน้า"), ("above_below_vowel", "สระบน/ล่าง"), ("following_vowel", "สระหลัง"),
           ("tone_mark", "วรรณยุกต์"), ("thanthakhat", "การันต์")]
MODELS = [("openthai", "OpenThai Edge", "--model-openthai"), ("typhoon_edge", "Typhoon ASR Edge", "--model-typhoon")]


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


templates.env.globals.update(icon=icon, asset=asset)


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
    runs = {"fleurs": ("openthai_edge_nemo_tdt_fleurs", "typhoon_asr_edge_tdt_fleurs"),
            "tvspeech": ("openthai_onnx_tdt_fp32_tvspeech", "typhoon_asr_edge_tdt_tvspeech"),
            "isan": ("openthai_onnx_tdt_fp32_isan", "typhoon_asr_edge_tdt_isan")}
    rows = []
    for key, label in DATASETS:
        if key not in analysis:
            continue
        systems, paired = analysis[key]["systems"], analysis[key]["paired"]["all"]
        rows.append(dict(key=key, label=label, clips=systems["openthai"]["clips"],
                         openthai=systems["openthai"], typhoon=systems["typhoon_edge"], paired=paired,
                         speed=[speed.get(r) for r in runs[key]]))
    charts = []
    if rows:
        labels = [r["label"] for r in rows]

        def series(pick):
            return [dict(label=m[1], color=m[2], values=[pick(r, i) for r in rows]) for i, m in enumerate(MODELS)]

        charts.append(dict(id="chart-cer", labels=labels, unit="CER (%)",
                           series=series(lambda r, i: r["openthai" if i == 0 else "typhoon"]["cer"])))
        charts.append(dict(id="chart-speed", labels=labels, unit="เท่าของเวลาจริง", series=series(lambda r, i: r["speed"][i])))
        fleurs = analysis["fleurs"]["systems"]
        charts.append(dict(id="chart-chars", labels=[c[1] for c in CLASSES], unit="อัตราผิด (%) บน FLEURS",
                           series=[dict(label=m[1], color=m[2], values=[fleurs[m[0]]["char_classes"][c[0]]["error_rate"] for c in CLASSES])
                                   for m in MODELS]))
    robust = read("robustness.json")
    if robust:
        charts.append(dict(id="chart-robust", labels=[r["label"] for r in robust["rows"]], unit="CER (%)",
                           series=[dict(label=m[1], color=m[2], values=[r[m[0]] for r in robust["rows"]]) for m in MODELS]))
    return dict(rows=rows, charts=charts, robust=robust)


def page(request: Request, name: str, **context):
    return templates.TemplateResponse(request, f"{name}.html", {"page": name, **context})


@app.get("/", response_class=HTMLResponse)
def transcribe_page(request: Request):
    return page(request, "transcribe")


@app.get("/recordings/{rid}", response_class=HTMLResponse)
def viewer_page(request: Request, rid: str):
    r = store.recording(rid)
    if not r:
        raise HTTPException(404, "ไม่พบรายการนี้")
    return page(request, "viewer", rid=rid, title=r["title"])


@app.get("/benchmark", response_class=HTMLResponse)
def benchmark_page(request: Request):
    return page(request, "benchmark", **benchmark_data())


@app.post("/api/recordings", status_code=202)
def create_recording(
    file: UploadFile = File(...),
    title: str = Form(""),
    model: Literal["openthai-edge"] = Form("openthai-edge"),
    head: Literal["tdt", "ctc"] = Form("tdt"),
    int8: bool = Form(False),
):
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
        store.wav_path(rid).write_bytes(audio.wav_bytes(x))
        name = (file.filename or "audio")[:200]
        note = f"ข้ามข้อมูลในไฟล์ที่อ่านไม่ได้ {skipped} ช่วง" if skipped else None
        jid = store.add_recording(rid, title.strip()[:200] or name, name, len(x) / audio.SR, audio.peaks(x), model,
                                  {"head": head, "int8": int8}, note)
    except Exception:
        store.audio_path(rid).unlink(missing_ok=True)
        store.wav_path(rid).unlink(missing_ok=True)
        raise
    finally:
        upload.unlink(missing_ok=True)
    jobs.wake.set()
    return {"recording_id": rid, "job_ids": [jid]}


@app.get("/api/recordings")
def list_recordings(limit: int = 50):
    return store.recordings(min(max(limit, 1), 200))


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
    title = store.recording(t["recording_id"])["title"].rsplit(".", 1)[0]
    kind = {"srt": "application/x-subrip", "vtt": "text/vtt", "txt": "text/plain", "json": "application/json"}[format]
    return Response(
        store.export(t, format, timestamps), media_type=f"{kind}; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=\"transcript.{format}\"; filename*=UTF-8''{quote(title)}.{format}"},
    )


@app.get("/api/results")
def api_results():
    return benchmark_data()


@app.get("/health")
def health():
    return {"status": "ok"}
