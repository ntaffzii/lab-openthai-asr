# System Modeling — lab-openthai-asr

## Entity-Relationship Diagram

```mermaid
erDiagram
  recordings ||--o{ transcripts : "ถอดด้วยหลายโมเดล"
  recordings ||--o{ reference_segments : "เฉลย"
  recordings ||--o{ jobs : ""
  jobs ||--o{ job_pieces : "ชิ้นที่ถอดเสร็จของงานที่ยังไม่จบ"
  transcripts ||--o{ segments : ""
  jobs |o--o| transcripts : "ผลลัพธ์"
```

## Data Models

เวลาเก็บเป็น ISO-8601 UTC; ข้อความเก็บเป็น NFC; `PRAGMA user_version` = เวอร์ชัน schema.

```sql
recordings(
  id TEXT PRIMARY KEY, title TEXT, source_name TEXT, audio_path TEXT,
  duration_s REAL, reviewed INTEGER DEFAULT 0, created_at TEXT)

transcripts(
  id TEXT PRIMARY KEY,
  recording_id TEXT REFERENCES recordings ON DELETE CASCADE,
  model TEXT,              -- openthai-edge | typhoon-asr-edge | typhoon-whisper-turbo | typhoon-whisper-large-v3 | typhoon-isan-whisper | typhoon-api
  options_json TEXT, model_version TEXT,   -- revision ที่ pin ไว้ / วันที่รัน (cloud)
  elapsed_model_s REAL, elapsed_total_s REAL, cer REAL NULL, created_at TEXT)

segments(
  transcript_id TEXT REFERENCES transcripts ON DELETE CASCADE, idx INTEGER,
  start_s REAL, end_s REAL, text TEXT,
  words_json TEXT,         -- [[คำ, start_s, end_s, ความมั่นใจ|null], ...]; typhoon-api = null
  PRIMARY KEY (transcript_id, idx))

reference_segments(
  recording_id TEXT REFERENCES recordings ON DELETE CASCADE, idx INTEGER,
  start_s REAL, end_s REAL, text TEXT,
  base_transcript_id TEXT NULL, edited INTEGER DEFAULT 0,
  PRIMARY KEY (recording_id, idx))

jobs(
  id TEXT PRIMARY KEY, recording_id TEXT REFERENCES recordings ON DELETE CASCADE,
  model TEXT, options_json TEXT,
  status TEXT,             -- queued | running | done | error | cancelled
  pieces_done INTEGER, pieces_total INTEGER, error TEXT,
  transcript_id TEXT NULL, created_at TEXT, updated_at TEXT)

job_pieces(                -- schema v4
  job_id TEXT REFERENCES jobs ON DELETE CASCADE,
  a INTEGER, b INTEGER,    -- ช่วงของชิ้นเป็นตำแหน่ง sample จาก audio.pieces
  results_json TEXT,       -- [[start_s, length_s, ข้อความ, tokens], ...] หลายแถวถ้าชิ้นถูกตัดใหม่
  model_s REAL, wall_s REAL,
  PRIMARY KEY (job_id, a, b))
```

กฎ: transcript + segments เขียนใน transaction เดียวตอน job เสร็จ (ยกเลิก/error กลางทางไม่มี transcript ค้าง) · `job_pieces` เขียนพร้อม `pieces_done` ทีละชิ้น ลบเมื่อ job เสร็จ ถูกยกเลิก หรือถูกทิ้ง · สำเนา WAV เก็บไว้ระหว่างมี job ที่ `queued`, `running` หรือ `error` ที่ยังมีชิ้นเก็บอยู่ · CER ของ transcript = เทียบเฉลยหลัง normalise แบบเดียวกับ benchmark คิดเมื่อ `recordings.reviewed = 1` (ก่อนหน้านั้นแสดง "CER เฉพาะประโยคที่แก้") · ลบ recording ลบแถวลูกทั้งหมดและไฟล์เสียง · ไฟล์เสียงทั้งสองไฟล์ (Opus และ WAV) ต้อง `fsync` ก่อนเขียนแถวใน `recordings` ไม่อย่างนั้นไฟดับหลังอัปโหลดจะเหลือรายการที่เสียงว่างเปล่า

**รูปแบบผล benchmark** (`results/*.json`): `{run_id, date, machine, runtime, model, model_revision, dataset, scorer, n_clips, metrics: {cer, cer_ci95, wer, syer, s, d, i, ...}, categories: {...}, speed: {x_realtime, median_s, p90_s, peak_ram_mb}}`

## State Diagrams

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running : worker หยิบงาน
  running --> done : ครบทุกชิ้น + เขียน DB สำเร็จ
  running --> error : engine ล่ม / การเชื่อมต่อหลุดเกิน retry / ตอบผิด / 429 เกิน retry
  running --> cancelled : ผู้ใช้ยกเลิก (หยุดที่ขอบชิ้น)
  queued --> cancelled : ผู้ใช้ยกเลิก
  running --> queued : web restart (ทำต่อจากชิ้นที่ยังไม่เสร็จ)
  done --> [*]
  error --> queued : ผู้ใช้กดถอดต่อ (ยังไม่มีชิ้นที่เก็บไว้ = ลองใหม่)
  error --> cancelled : ผู้ใช้กดทิ้ง
```

`elapsed_total_s` ("ถอดใช้ N วินาที") ของงานที่ถูกขัดกลางทาง รวมเวลาของชิ้นที่เก็บไว้กับเวลาของรอบสุดท้าย ไม่รวมช่วงที่งานหยุดอยู่และชิ้นที่ทำค้าง จึงไม่ใช่เวลาจริงตั้งแต่อัปโหลดจนเสร็จ และไม่ใช้เทียบความเร็วโมเดล

## API Contract Summary

### web (ภายนอก, `127.0.0.1:8100`)

| Method | Path | ทำอะไร |
|---|---|---|
| POST | `/api/recordings` | multipart `file`, `title?`, `models[]` (+ options) → ตรวจ/แปลงเสียง → 202 `{recording_id, job_ids}` |
| POST | `/api/recordings/{id}/jobs` | ถอดเพิ่มด้วยโมเดลอื่น |
| GET | `/api/jobs/{id}` · `/api/events` | สถานะ job · SSE: รายการ recording + job ทั้งหมดเมื่อมีการเปลี่ยนแปลง |
| DELETE | `/api/jobs/{id}` | ยกเลิก หรือทิ้งงานที่ผิดพลาด (ลบชิ้นที่เก็บไว้) |
| POST | `/api/jobs/{id}/retry` | ถอดต่องานที่ผิดพลาด → 202 · 404 ไม่พบ · 409 งานไม่ได้อยู่ใน `error` |
| GET | `/api/recordings` | `q`, `limit`, `offset` |
| GET | `/api/recordings/{id}` | recording + transcripts + เฉลย |
| GET | `/api/recordings/{id}/reference` | เฉลย (หรือ null) + CER ของทุกโมเดลบนประโยคที่ตรวจแล้ว |
| PUT | `/api/recordings/{id}/reference/{idx}` | `{text, base}` ตรวจหนึ่งประโยค (`text` null = ถูกอยู่แล้ว, ว่าง = ไม่มีคำพูด); ครั้งแรกคัดลอกจาก transcript `base` |
| POST / DELETE | `/api/recordings/{id}/reference` | ถือว่าที่เหลือถูกทั้งหมด / ล้างเฉลย |
| GET | `/api/recordings/{id}/compare?a=&b=` | สองผล (transcript id หรือ `reference`) จัดแถวตามประโยคของ a พร้อมจุดต่าง |
| DELETE | `/api/recordings/{id}` | ลบทั้งหมด |
| GET | `/api/recordings/{id}/audio` | Opus, HTTP Range → 206 |
| GET | `/api/recordings/{id}/waveform` | peak envelope ย่อแล้ว |
| GET | `/api/transcripts/{id}/export` | `format=srt|vtt|txt|json`, `timestamps=bool` (เฉลย: `/api/recordings/{id}/reference/export`) |
| GET | `/api/models` | ทุกโมเดล + `available`, `why` (ใช้ไม่ได้เพราะอะไร) + x-realtime ที่วัดไว้ (Typhoon API = null) |
| GET | `/api/results` · `/api/info` | ผล benchmark · เครื่อง/เวอร์ชัน/พื้นที่ดิสก์ |
| GET | `/`, `/recordings`, `/recordings/{id}`, `/recordings/{id}/compare`, `/benchmark`, `/docs`, `/redoc` | หน้าเว็บ/เอกสาร |

**รหัสผิดพลาด:** 400 ไม่ใช่เสียง/ไม่มี audio stream · 413 เกิน 7,200 s หรือ 2.5 GB · 422 พารามิเตอร์ผิด (FastAPI) · 409 โมเดล cloud ไม่มี key · 503 engine ยังโหลด/ล่ม

### Request/Response Shapes

**SSE `/api/events`**: `data:` = ผลเดียวกับ `GET /api/recordings` (แต่ละ job มี `status`, `pieces_done`, `pieces_total`, `error`); `?once=true` ส่งครั้งเดียวแล้วปิด

**engine-onnx** ส่ง `tokens` (ชิ้นคำพร้อมเวลา) แล้ว web รวมเป็นคำ/ประโยคใน `web/segment.py`

**engine `POST /transcribe`** → `{"text": "...", "words": [["สวัสดี", 0.32, 0.88, 0.97], ...], "model_seconds": 1.8}` (Typhoon API adapter: `words = []`) · ฟิลด์ไม่บังคับ `truncated: true` = โมเดลชนเพดานผลลัพธ์ ข้อความท้ายชิ้นหาย web จะตัดชิ้นนั้นสั้นลงแล้วถอดใหม่

**export JSON** `{recording, model|"reference", segments: [{start_s, end_s, text, words: [[...]]}]}`

## Sequence Diagrams

### อัปโหลด → ถอดหลายโมเดล → ดูผล

```mermaid
sequenceDiagram
  actor U as ผู้ใช้
  participant W as web
  participant Q as คิว (worker)
  participant E as engine-*
  participant D as SQLite/volume
  U->>W: POST /api/recordings (ไฟล์ + models[])
  W->>W: PyAV อ่าน duration (เกิน 7200 s → 413)
  W->>D: บันทึก Opus + แถว recordings + jobs
  W-->>U: 202 {recording_id, job_ids}
  U->>W: GET /api/jobs/{id}/events (SSE)
  loop ทีละ job
    Q->>W: ถอดรหัส ตัดชิ้นตามช่วงเงียบ
    loop ทีละชิ้น
      Q->>E: POST /transcribe (WAV ชิ้น)
      E-->>Q: text + words + model_seconds
      opt truncated และชิ้นยาวกว่า 8 s
        Q->>E: ตัดชิ้นนั้นให้สั้นลง แล้ว POST /transcribe ใหม่
      end
      Q->>D: transaction: job_pieces + pieces_done
      Q-->>U: SSE progress (segment ใหม่)
    end
    Q->>D: transaction: transcripts + segments, job = done
    Q-->>U: SSE done
  end
```

### แก้เฉลยและคิด CER

```mermaid
sequenceDiagram
  actor U as ผู้ใช้
  participant W as web
  participant D as SQLite
  U->>W: PUT /reference/{idx} (ข้อความที่แก้)
  W->>D: upsert reference_segments (edited = 1)
  U->>W: PATCH /recordings/{id} {reviewed: true}
  W->>W: score.py: normalise + CER ทุก transcript เทียบเฉลย
  W->>D: อัปเดต transcripts.cer
  W-->>U: 200 + CER ต่อโมเดล
```
