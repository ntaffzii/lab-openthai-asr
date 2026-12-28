# Tech Stack & Architecture — lab-openthai-asr

## Tech Stack

| ชั้น | ใช้ | เหตุผล |
|---|---|---|
| Container | Docker Compose (Docker Desktop + WSL2), base `python:3.12-slim`, ติดตั้งด้วย `uv`, multi-stage | แยก dependency ราย runtime, รันซ้ำได้, แก้ปัญหา NeMo บน Windows |
| Web | FastAPI + uvicorn + python-multipart + Jinja2 | `/docs` อัตโนมัติ, validate ด้วย type, SSE ด้วย `StreamingResponse` |
| คิวงาน | thread worker 1 ตัวใน web + ตาราง `jobs` | ผู้ใช้เดียว ไม่ต้องมี Redis/Celery; ชิ้นที่เสร็จเก็บในตาราง `job_pieces`; restart แล้ว job ค้างตั้งเป็น `queued` ใหม่และทำต่อจากชิ้นที่ยังไม่เสร็จ |
| ความคืบหน้า | SSE (`EventSource`) | ทางเดียว server→browser พอ reconnect เอง |
| เสียง | PyAV (`av`, ffmpeg ในตัว) | อ่านทุกฟอร์แมต resample 16 kHz mono encode Opus ไม่ต้องลง ffmpeg บน Windows |
| engine-onnx | onnxruntime + sentencepiece + numpy + `EdgeASR`/`asr.py` ของ OpenThai | ตรงกับที่ iApp วัด; `asr.py` เพิ่มแค่ greedy loop ที่จดเวลา |
| engine-nemo | torch (CPU) + `nemo_toolkit[asr]` pin ตาม model card OpenThai (torch 2.13, NeMo commit `cf724ac`) | รัน Typhoon ASR Edge และ OpenThai `.nemo` (parity) |
| engine-whisper | faster-whisper (CTranslate2 int8); transformers ใช้เฉพาะ profile bench สำหรับ parity | เร็วบน CPU, word timestamp ในตัว |
| Typhoon API | `httpx` → `https://api.opentyphoon.ai/v1/audio/transcriptions` | OpenAI-compatible; ไม่ต้องลง SDK `openai` |
| ประเมินผล | jiwer, pythainlp, datasets, numpy | มาตรฐาน รองรับไทย |
| DB | SQLite (`sqlite3`, WAL, `foreign_keys=ON`, `PRAGMA user_version`) ใน named volume | ไฟล์เดียว ไม่ต้องมี DB server/ORM |
| UI | Tailwind v4 standalone CLI (build ใน Dockerfile, ตรวจ checksum) + Basecoat (vendored, pin, repo `hunvreus/basecoat`) | หน้าตา shadcn โดยไม่ต้องมี Node |
| Icons / กราฟ | Lucide SVG เฉพาะที่ใช้ · Chart.js (vendored) | เบา ใช้ offline |
| เครื่องเล่น | `<audio>` + canvas waveform (peak envelope จาก server) | ไม่ต้องมี library |
| ฟอนต์ | IBM Plex Sans Thai + IBM Plex Mono (self-host woff2) | อ่านไทยง่าย ตัวเลข tabular |

ตั้งใจไม่ใช้: Node/npm/React, Redis/Celery/ARQ, Nginx, ORM/Alembic, SQLite FTS5 (ตัดคำไทยไม่ได้ → `LIKE`), GPU image, iApp cloud API, SDK `openai`, keyword boosting, Kubernetes

## Architecture Overview

```mermaid
flowchart LR
  B[เบราว์เซอร์ 127.0.0.1:8100] -- HTTP / SSE --> W[web: FastAPI + Jinja + SQLite + คิว]
  W -- ถอดรหัส ตัดชิ้น WAV 16k --> W
  W -- POST /transcribe --> E1[engine-onnx :8001<br/>OpenThai Edge]
  W -- POST /transcribe --> E2[engine-nemo :8002<br/>Typhoon ASR Edge]
  W -- POST /transcribe --> E3[engine-whisper :8003<br/>Whisper Turbo / Large-v3 / Isan]
  W -- HTTPS ผู้ใช้ติ๊กเท่านั้น --> T[(Typhoon API cloud)]
  BN[bench profile] -- POST /transcribe --> E1 & E2 & E3
  BN --> R[(results/*.json)]
  W --- V[(appdata volume<br/>lab.db + audio/*.ogg)]
  E1 & E2 & E3 --- H[(hf-cache volume)]
```

**หลักการ**
- `web` เป็นผู้เดียวที่ถอดรหัส/ตัดเสียงและเขียน DB; engine ไม่มี state นอกจากโมเดลที่โหลดไว้
- **สัญญา engine เดียวกันทุกตัว:** `POST /transcribe` (multipart: WAV 16 kHz mono ≤ 300 s + `model` + `options`) → `{text, words: [[คำ, start, end, conf|null]], model_seconds, truncated (ไม่บังคับ)}`; `GET /health` (`not_loaded|loading|ready|error`; Whisper ตอบ `not_converted` เมื่อยังไม่ได้แปลงโมเดล และ web ปิดไม่ให้เลือกโมเดลนั้น); `GET /models`
- ตัดชิ้นตามช่วงเงียบ (`split_at_pauses` ของ iApp: หน้าต่าง 25 ms, hop 10 ms, เงียบ ≥ 0.25 s): ≤ 28 s ทุก engine (OpenThai วัดแล้วแม่นและเร็วกว่าชิ้นยาว; engine รับได้ถึง 300 s)
- engine ไม่ตัดเสียง: ถ้าตอบ `truncated: true` (Whisper ชนเพดาน 224 โทเคน ข้อความท้ายชิ้นหาย) web ตัดชิ้นนั้นให้สั้นลงแล้วถอดใหม่ จนกว่าจะไม่ชนหรือชิ้นยาวไม่เกิน 8 s
- ทำทีละ job ทั้งระบบเพื่อไม่ให้ CPU แย่งกัน (ความเร็วที่วัดจึงเชื่อถือได้); Typhoon API ขนาน ≤ 4 ชิ้นและเคารพ 100 req/นาที
- โมเดลโหลด lazy ใน engine แล้วค้างไว้; `/health` บอก `loading` ให้ UI แสดงสถานะ
- เฉพาะ `web` เปิดพอร์ต (`127.0.0.1:8100`); engine อยู่ในเครือข่ายภายใน

**Volumes:** `appdata` (named — `lab.db`, `audio/`) ห้ามใช้ bind mount ของ Windows · `hf-cache` (named) · `datasets` (named) · `./results` (bind, ให้เปิดดูจาก Windows) · `run.ps1 backup` = tar `appdata` ออก H:
**ทรัพยากร:** `.wslconfig` RAM 24 GB / 16 threads; `mem_limit` web 2 GB, engine-onnx 2 GB, engine-nemo 6 GB, engine-whisper 8 GB
**Profiles:** ปกติ = web + 3 engine · `bench` เพิ่ม service `bench` · `dev` เพิ่ม tailwind --watch + uvicorn --reload (bind mount โค้ด)

## Directory Structure

```text
lab-openthai-asr/
  README.md AGENTS.md CLAUDE.md DESIGN.md PLAN.md REPORT.md docs/01–05
  compose.yaml  .env.example  .wslconfig.example  run.ps1
  web/
    Dockerfile pyproject.toml
    app.py store.py jobs.py audio.py engines.py
    templates/  base transcribe recordings viewer compare benchmark _icons
    static/  css/input.css  js/{transcribe,viewer,compare,benchmark}.js  vendor/{basecoat,chart,fonts}
  engines/
    common.py                       # สัญญา HTTP เดียวกัน (copy เข้าแต่ละ image)
    onnx/  Dockerfile server.py asr.py
    nemo/  Dockerfile server.py
    whisper/ Dockerfile Dockerfile.convert server.py convert.py   # convert.py ดาวน์โหลดตาม revision ที่ล็อกแล้วแปลงเป็น CTranslate2 int8
  bench/
    Dockerfile prep_data.py run_matrix.py score.py analyze.py long_audio.py parity_whisper.py
  tests/test_api.py
  results/                          # bind mount
```

## Key Dependencies

| Package / รายการ | ใช้ที่ | หมายเหตุ |
|---|---|---|
| onnxruntime, sentencepiece, numpy, soundfile | engine-onnx | ตามที่ `edge_onnx.py` ต้องการ |
| torch 2.13 (CPU), nemo_toolkit[asr] @ commit `cf724ac`, Cython | engine-nemo | pin ตาม model card OpenThai |
| faster-whisper, ctranslate2 | engine-whisper | แปลงโมเดลด้วย `ct2-transformers-converter --quantization int8` |
| transformers, torch | bench (parity เท่านั้น) | ไม่อยู่ใน image ปกติ |
| fastapi, uvicorn, python-multipart, jinja2, httpx, av | web | |
| jiwer, pythainlp, datasets | bench / web (score) | pythainlp ใช้ตัดคำ/พยางค์/ตัวเลข→คำอ่าน |
| psutil | engines, bench | peak RAM |
| ruff, pytest | dev | |

โมเดล (revision ต้อง pin ตอนดาวน์โหลด): `iapp/OpenThai2.1-ASR-Edge-20261205`, `typhoon-ai/typhoon-asr-edge`, `typhoon-ai/typhoon-whisper-turbo`, `typhoon-ai/typhoon-whisper-large-v3`, `typhoon-ai/typhoon-isan-asr-whisper`

## Dev Environment Setup

```powershell
# Prerequisites: Docker Desktop (WSL2), git, uv (optional, for local lint/test)
# .wslconfig (ใน %USERPROFILE%): [wsl2] memory=24GB processors=16   แล้ว wsl --shutdown

copy .env.example .env                  # TYPHOON_API_KEY=... (ไม่บังคับ)
docker compose build                    # ครั้งแรกนาน: NeMo + torch ~8–10 GB
docker compose up -d
docker compose run --rm bench smoke     # ทุก engine ถอด 1 คลิป
start http://127.0.0.1:8100
```

ก่อน build ตรวจพื้นที่ดิสก์ของ Docker Desktop (ปกติอยู่ไดรฟ์ C:) ว่างพอ ~25 GB หรือย้ายตำแหน่ง disk image ไป H:

## Deployment Strategy

ไม่มี deploy: รันบนเครื่องนี้เท่านั้นผ่าน Compose; อัปเดตด้วย `docker compose up --build -d`; สำรองข้อมูลด้วย `run.ps1 backup` กู้คืนด้วย `run.ps1 restore <ไฟล์>`; เมื่อ iApp/Typhoon ปล่อยรุ่นใหม่ ให้ pin revision ใหม่และรัน `bench` ซ้ำ แล้วบันทึกเป็น Rev ใหม่ใน PLAN.md
