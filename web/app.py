"""Web UI preview: pages rendered with Jinja; the Benchmark page reads the real results/*.json.

The transcribe and viewer pages are layout previews only (no upload or playback yet: slice S1 of PLAN.md Rev 9).
"""

import json
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

BASE = Path(__file__).parent
RESULTS = Path(os.getenv("RESULTS_DIR", "/results"))
DATASETS = [("fleurs", "FLEURS (เสียงอ่าน)"), ("tvspeech", "TVSpeech (รายการทีวี)"), ("isan", "อีสาน")]
CLASSES = [("consonant", "พยัญชนะ"), ("leading_vowel", "สระหน้า"), ("above_below_vowel", "สระบน/ล่าง"), ("following_vowel", "สระหลัง"),
           ("tone_mark", "วรรณยุกต์"), ("thanthakhat", "การันต์")]
MODELS = [("openthai", "OpenThai Edge", "--model-openthai"), ("typhoon_edge", "Typhoon ASR Edge", "--model-typhoon")]

app = FastAPI(title="lab-openthai-asr")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


def icon(name: str) -> Markup:
    svg = (BASE / "static" / "vendor" / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    return Markup(svg.replace("<svg", '<svg aria-hidden="true"', 1))  # trusted, pinned package file


templates.env.globals["icon"] = icon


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
        series = lambda pick: [dict(label=m[1], color=m[2], values=[pick(r, i) for r in rows]) for i, m in enumerate(MODELS)]  # noqa: E731
        charts.append(dict(id="chart-cer", labels=labels, unit="CER (%)", series=series(lambda r, i: r["openthai" if i == 0 else "typhoon"]["cer"])))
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


@app.get("/", response_class=HTMLResponse)
def transcribe_page(request: Request):
    return templates.TemplateResponse(request, "transcribe.html", {"page": "transcribe"})


@app.get("/viewer", response_class=HTMLResponse)
def viewer_page(request: Request):
    return templates.TemplateResponse(request, "viewer.html", {"page": "viewer"})


@app.get("/benchmark", response_class=HTMLResponse)
def benchmark_page(request: Request):
    return templates.TemplateResponse(request, "benchmark.html", {"page": "benchmark", **benchmark_data()})


@app.get("/api/results")
def api_results():
    return benchmark_data()


@app.get("/health")
def health():
    return {"status": "ok"}
