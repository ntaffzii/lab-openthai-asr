# แผน Lab ทดสอบ OpenThai2.1-ASR-Edge-20261205 (+ คู่เทียบ Typhoon)

> สถานะ: ลงมือแล้ว — เว็บชิ้น 1–4 และ benchmark หลักเสร็จ (ดูตารางความคืบหน้า) · เริ่ม 2026-12-15 · ล่าสุด Rev 14 (2026-12-17)

## บันทึกการแก้แผน
- **Rev 1:** แผนทดสอบ 5 phase (smoke test, scorer, ความแม่นยำ, ความยาวไฟล์, ความเร็ว)
- **Rev 2:** เพิ่ม Web UI, tech stack, API
- **Rev 3:** backend เป็น Flask (ภายหลังยกเลิก)
- **Rev 4:** กลับมาใช้ FastAPI (ต้องการ `/docs`) + Jinja + Tailwind v4 + Basecoat + Lucide + Chart.js
- **Rev 5:** ยืนยัน Basecoat, อัปโหลดเสียงยาวสูงสุด 2 ชั่วโมง, Phase D เอกสารชุดเต็ม
- **Rev 6:** timestamp รายประโยค + รายคำ, benchmark ภาษาไทยเชิงลึก, หน้าประวัติ/ดูข้อความที่แก้ได้, SQLite + เสียง Opus
- **Rev 7 (ฉบับนี้ — เรียบเรียงใหม่ทั้งไฟล์ เนื้อหา Rev 1–6 ที่ยังใช้อยู่คงไว้ครบ):**
  - **Docker Compose ทุกอย่าง แยก service** (แทน "ไม่ใช้ Docker" ของ Rev 5)
  - **หลายโมเดล เลือกใช้ได้ในเว็บและเทียบกันได้:** OpenThai Edge, Typhoon ASR Edge, Typhoon Whisper Turbo / Large-v3 / Isan, Typhoon API (cloud ฟรี)
  - Typhoon ASR Edge repo id ยืนยันแล้ว = `typhoon-ai/typhoon-asr-edge`
  - Whisper รันด้วย **faster-whisper int8 บน CPU** · ไม่ใช้ GPU · ไม่ใช้ iApp API (เสียเงิน — OpenThai รันในเครื่องเท่านั้น)
  - การถอดเสียงเปลี่ยนจาก "stream ในคำขอเดียว" เป็น **คิวงานเบื้องหลัง + SSE** (Whisper ใหญ่ช้า, หลายโมเดลต่อไฟล์)
  - ฐานข้อมูลแยก `recordings` (ไฟล์เสียง + เฉลย) กับ `transcripts` (ผลของแต่ละโมเดล)

- **Rev 8 (2026-12-16):** (ก) **เลื่อนการ benchmark Whisper** ตามที่ผู้ใช้เลือก — engine-whisper พร้อมใช้ (int8 3 ตัว) แต่ยังไม่รันเมทริกซ์ (CPU: Turbo 6.6 s/คลิป, Isan 16, Large-v3 25) · (ข) scorer ชุดอีสานเปลี่ยนเป็น **เลือกสะกดที่ใกล้สุดรายคำ** จากคอลัมน์ `raw` (เดิมรายคลิป) เพราะตรงกับตัวเลขต้นฉบับ

- **Rev 9 (2026-12-16, อนุมัติและสร้างแล้ว):** ลำดับการสร้างเว็บ (ดูหัวข้อ "ร่างแผนสร้างเว็บ") + mockup ที่ `design/mockup.html`

## แผน Rev 23 — ให้การอัดไมค์พร้อมใช้กับไมค์จริง แล้ววัดด้วยเสียงผู้ใช้ (2026-12-25)

**เป้าหมาย:** ผู้ใช้อัดเสียงจากไมค์จริงผ่านหน้าเว็บได้โดยเสียงไม่หาย และได้ CER จากบทอ่านที่รู้เฉลยล่วงหน้า (เฉลยไม่เอนเข้าหาโมเดลใด)

**สิ่งที่อ่านเจอใน `web/static/js/transcribe.js` (ไมค์จำลองที่เคยทดสอบจับไม่ได้):**
1. อัดจนครบ 2 ชั่วโมงแล้วไฟล์หาย: หยุดเมื่อ `s >= 7200` ความยาวจึงเกิน 7200 เสมอ แล้ว `pick()` ปฏิเสธไฟล์
2. กดปุ่มซ้ำระหว่างรอหน้าต่างขออนุญาต ได้ตัวอัดสองตัว ตัวแรกหยุดไม่ได้และไมค์เปิดค้าง
3. ไมค์ปิดเสียงหรือเลือกผิดตัว ไม่มีอะไรบอก รู้ตอนถอดเสร็จ
4. ปิดแท็บหรือกดลิงก์อื่นระหว่างอัด (หรืออัดแล้วยังไม่ได้ส่ง) เสียงหายโดยไม่เตือน
5. อัดเสร็จระหว่างที่ไฟล์ก่อนหน้ากำลังอัปโหลด: `pick(null)` ตอนอัปโหลดเสร็จลบเสียงที่เพิ่งอัด
6. ถอดปลั๊กไมค์ระหว่างอัด: หยุดเงียบ ๆ ไม่บอกว่าได้เสียงไม่ครบ
7. ไมค์ถูกโปรแกรมอื่นใช้อยู่ (`NotReadableError`) ได้ข้อความว่าไม่พบไมค์

**ทางเลือก:** (ก) แก้ในไฟล์เดิมด้วย Web Audio/MediaRecorder ที่เบราว์เซอร์มีอยู่ — เล็ก · (ข) ส่งเสียงขึ้นเซิร์ฟเวอร์เป็นช่วงระหว่างอัด กันเบราว์เซอร์พังได้ด้วย แต่ต้องเพิ่ม API และการล้างไฟล์ค้าง — กลาง · **เลือก (ก)** เพราะปิดได้ครบทั้ง 7 ข้อ

**ขั้นตอน:**
1. แก้ 7 ข้อข้างบนใน `transcribe.js` และเพิ่มแถบระดับเสียงกับชื่อไมค์ใน `transcribe.html`
2. บทอ่าน `bench/mic_script.txt` (เขียนใหม่ ตัวเลขเป็นคำอ่าน)
3. ทดสอบด้วยไมค์จำลองที่ป้อนเสียงพูดจริงจาก FLEURS: ปกติ, เงียบ, กดซ้ำ, ถูกปฏิเสธ, ไมค์หลุด, ชนเพดานเวลา, อัดระหว่างอัปโหลด
4. ผู้ใช้อ่านบทผ่านไมค์จริง แล้วคิด CER ด้วย `bench/score.py`

**ไม่ทำ:** ตัวเลือกไมค์ในหน้าเว็บ (เบราว์เซอร์มีให้), ปรับ noise suppression (ไม่มีผลวัดรองรับ), สคริปต์วัดแยก (`score.py` พอ)

**เสร็จเมื่อ:** ruff, เทส, self-test ผ่าน · หน้าเว็บ 1440/390 px light/dark ไม่มี error · ผู้ใช้อัดจริงแล้วได้ข้อความและ CER

## แผน Rev 20 — Whisper ข้อความหายท้ายชิ้น และงานที่เหลือ (2026-12-24)

### Goal
Whisper ผ่านเว็บต้องไม่ทิ้งข้อความท้ายชิ้นเมื่อผู้พูดพูดเร็ว แล้วเอกสารต้องบอกสาเหตุที่ถูกต้อง

### หลักฐาน
- Whisper หยุดที่ 224 โทเคนต่อหนึ่งหน้าต่าง: Turbo บน TVSpeech หยุดที่ 224 พอดี 311 จาก 570 คลิป และคลิปที่ข้อความหายเกิน 20% ทั้ง 153 คลิปอยู่ที่ 223–225 โทเคน (นับซ้ำจากข้อความ)
- คลิปที่หายเกิน 20% เทียบ OpenThai: <20 s 0/146 · 20–25 s 3/92 · 25–28 s 12/80 · 28–30 s 138/252 · บน FLEURS (พูดช้ากว่า) แทบไม่พบ
- รอบวัดซ้ำ 2026-12-20 (ไม่ขอ timestamp) ได้ข้อความตรงกับรอบแรก 600/600 คลิป: Rev 19 แก้การหลอนท้ายชิ้น ไม่ได้แก้เรื่องนี้

### Assumptions
- faster-whisper 1.2.1 ตั้ง `max_length` 448 และไม่ยอมให้เกิน ข้อความจริงหยุดที่ 224 จึงถือว่าเพิ่มเพดานผ่านไลบรารีไม่ได้
- "งานที่เหลือ" = ข้อ 1–5 ที่รายงานผู้ใช้ ไม่รวมกลุ่ม "ทำทีหลังได้" (Phase 4, Typhoon API, GigaSpeech2/LOTUSDIS, ความแม่นของ timestamp, สองงานพร้อมกัน, ไมค์จริง)
- commit และ push รอผู้ใช้ยืนยันหลังเห็นผล

### Options considered
1. **ชิ้น 20 s ตายตัวสำหรับ Whisper** — ง่ายสุด, tradeoff: ช้าลงทุกไฟล์ และยังหายได้เมื่อพูดเร็วมาก (3/92 ที่ 20–25 s), cost: small
2. **engine แจ้ง `truncated`, เว็บตัดชิ้นนั้นครึ่งหนึ่งแล้วถอดใหม่** — ครอบคลุมทุกความเร็วพูดและเสียเวลาเฉพาะชิ้นที่ชนเพดาน, tradeoff: ชิ้นที่ชนถูกถอดเกินหนึ่งรอบ, cost: small–medium
3. **ถอดต่อด้วย `prefix`** — ไม่ต้องตัดเสียง, tradeoff: เวลารายคำของส่วนต่อเพี้ยน เพราะจัดแนวเฉพาะโทเคนใหม่กับเสียงทั้งชิ้น, cost: medium

### Chosen approach
ข้อ 2 — แก้ที่ต้นเหตุโดยไม่ผิดสัญญา "engine ไม่ตัดเสียง เว็บเป็นคนตัด" (`engines/common.py`) และไม่ทำให้ไฟล์ที่ปกติช้าลง

### Steps
1. `engines/whisper/server.py`: หลังถอดข้อความ ถ้า segment ใดชนเพดานโทเคน ให้คืน `truncated: true` และข้ามการถอดเอาเวลารายคำ (ผลจะถูกทิ้ง) · ตรวจจำนวนโทเคนจริงของ `segment.tokens` ก่อนตั้งค่าเทียบ · ระบุฟิลด์ (optional) ใน `engines/common.py`
2. `web/jobs.py`: แยกฟังก์ชันถอดหนึ่งช่วง ถ้าได้ `truncated` และช่วงยาวเกิน 8 s ให้ตัดด้วย `audio.pieces(x[a:b], max_s=0.65 * ความยาว)` (ได้สองส่วน) แล้วเรียกซ้ำ ถ้าสั้นถึงขั้นต่ำแล้วยังชน ให้ใช้ข้อความนั้น · รอยตัด (`cuts`) ต้องมาจากช่วงจริงหลังตัดซ้ำ · ต้องยกเลิกงานระหว่างตัดซ้ำได้
3. `tests/test_api.py`: engine ปลอมที่ `truncated` เมื่อยาวเกิน 12 s → ช่วงต่อกันครบไม่ซ้อน และกรณี `truncated` ตลอดต้องจบ
4. สคริปต์ bench เล็กที่ใช้ฟังก์ชันของเว็บตัวเดียวกันถอด manifest (ทำต่อจากเดิมได้) → นำร่อง 20 คลิป TVSpeech ที่หายมากสุด แล้วจึงรันทั้ง 424 คลิป
5. วัดซ้ำผ่านเว็บ: ไฟล์ FLEURS 5 นาทีด้วย Turbo (กันถดถอย เดิม 12.36)
6. เอกสาร: REPORT, PLAN, หน้า Benchmark (ถ้าข้อความเดิมไม่ตรง), `whisper_summary.py`, AGENTS/docs ที่อ้างสัญญา engine, สถานะเก่าใน PLAN (license)

### Risks / edge cases
- ข้อความวนซ้ำก็ชนเพดานเช่นกัน: ตัดซ้ำได้ไม่เกินขั้นต่ำ 8 s จึงจบเสมอ
- ไม่มีช่วงเงียบ: `split_at_pauses` ตัดที่จุดเบาสุด อาจผ่ากลางคำ
- engine อื่นไม่ส่ง `truncated`: พฤติกรรมต้องเหมือนเดิมทุกอย่าง
- Whisper ใช้ CPU 8 จาก 16 threads: รันทีละงานเท่านั้น

### Verification
- ruff, API tests, self-test ผ่าน · นำร่อง: ความยาวข้อความเทียบ OpenThai ต้องกลับมาใกล้ 1.0 (เดิมมัธยฐาน 0.78 ที่ 28–30 s) ถ้าไม่ ให้หยุดและรายงาน
- CER ของ TVSpeech คลิปยาวรายงานตามที่วัดได้ (เดิม Turbo 21.72, OpenThai 7.85)
- ตรวจ diff, รันทดสอบซ้ำ และสุ่มเทียบตัวเลขในเอกสารกับ `results/*.json`

## ร่างแผนสร้างเว็บ (Rev 9 — อนุมัติและสร้างแล้ว)

**เป้า:** เว็บที่ `127.0.0.1:8100` อัปโหลดเสียง → ถอดหลายโมเดล → อ่านพร้อม timestamp → แก้ / เทียบ / ดู benchmark (ฟีเจอร์ตาม Phase 6 เดิม ไม่เพิ่มไม่ตัด)

**ทางเลือกลำดับการสร้าง**
1. **ทีละชิ้นแนวตั้ง (เลือก)** — ทุกชิ้นจบแล้วใช้งานได้จริง ผู้ใช้ลองและติได้เร็ว · ข้อเสีย: แก้ schema/API ระหว่างทางได้บ้าง · cost: medium
2. ทำ backend/API ครบก่อนแล้วค่อยทำหน้า — สัญญา API นิ่ง · ข้อเสีย: ใช้งานอะไรไม่ได้จนช่วงท้าย · cost: medium

| ชิ้น | เนื้อหา | ใช้งานได้เมื่อจบ |
|---|---|---|
| S1 | `asr.py` (timestamp ของ OpenThai, ข้อความต้องตรง `EdgeASR` ทุกตัวอักษร), service `web`: อัปโหลด → PyAV → Opus + ตัดชิ้น → คิว → engine-onnx → SQLite, หน้า "ถอดเสียง" และ "ดูข้อความ" (เล่นเสียง, คลิกคำ, export SRT/VTT/TXT/JSON) | ถอดไฟล์จริงด้วย OpenThai อ่านพร้อมเวลาได้ |
| S2 | เลือกหลายโมเดล (Typhoon Edge, Whisper 3 ตัว), ความคืบหน้าแบบสด (SSE), ยกเลิก, หน้า "ประวัติ", ถอดเพิ่มด้วยโมเดลอื่น, อัดไมค์ | ถอดหลายโมเดลและดูย้อนหลังได้ |
| S3 | แก้ข้อความเป็นเฉลย, CER ต่อโมเดล, หน้า "เทียบ" | ตรวจงานและวัดบนไฟล์ของตัวเองได้ |
| S4 | หน้า "Benchmark" (อ่าน `results/*.json`), Typhoon API (ถ้ามี key), ธีมมืด, มือถือ, ตรวจ accessibility | ครบตามแผน |

**สิ่งที่ต้องดาวน์โหลดตอน build (ขออนุมัติพร้อมแผน):** Tailwind standalone CLI (github.com/tailwindlabs/tailwindcss releases, ~100 MB โดยประมาณ), `basecoat-css` (npm registry, โปรเจกต์ `hunvreus/basecoat`, < 1 MB), Chart.js (< 0.5 MB), ไอคอน Lucide เฉพาะที่ใช้, ฟอนต์ IBM Plex Sans Thai / Mono (~1 MB) · image `web` ติดตั้ง fastapi, uvicorn, python-multipart, jinja2, av, pythainlp จาก PyPI

**ความเสี่ยง:** `asr.py` ข้อความไม่ตรงของเดิม (กันด้วย assert 100 คลิป) · PyAV ไม่มี libopus → ใช้ AAC · Whisper ไฟล์ยาวใช้หลายชั่วโมง (แสดงเวลาที่คาด + ยกเลิกได้) · Typhoon Edge "word" ของ NeMo เป็นวลี → ใช้ระดับ char แล้วตัดคำเอง

**ตรวจรับแต่ละชิ้น:** `ruff check .`, self-test, `tests/test_api.py` (engine ปลอม), เปิดเบราว์เซอร์ 1440 px และ 390 px light/dark ไม่มี console error, ถอดไฟล์จริง 1 ไฟล์

- **Rev 10 (2026-12-16):** ชิ้นที่ 1 ของเว็บ — เปลี่ยนจากแผนเดิม 3 ข้อ: (ก) ตัดชิ้นยาวไม่เกิน **28 วินาที** (เดิม 300) เพราะวัดแล้วแม่นและเร็วกว่า · (ข) ชดเชยเวลา **-0.4 วินาที** + เลื่อนคำที่ตกในช่วงเงียบ (`web/segment.py`) · (ค) หน้าเว็บใช้การถามสถานะทุก 1.5 วินาที ส่วน SSE และปุ่มยกเลิกอยู่ชิ้นที่ 2

- **Rev 11 (2026-12-16):** ชิ้นที่ 2 — SSE เป็น stream เดียว `GET /api/events` ส่งรายการทั้งหมดเมื่อมีอะไรเปลี่ยน (แทน `/api/jobs/{id}/events` ตามแผนเดิม) · เวลาของคำชดเชยแยกตามโมเดล (`web/models.py`) · ถอดเพิ่มใช้สำเนา Opus ที่เก็บไว้

- **Rev 12 (2026-12-16):** ชิ้นที่ 3 — CER คิด**เฉพาะประโยคที่ตรวจแล้ว** (แก้หรือกด "ถูกแล้ว") แทนการรอ "ตรวจครบ" เพื่อให้แก้แค่บางช่วงก็วัดได้ · จัดแนวด้วยการเทียบอักขระทั้งไฟล์ครั้งเดียว (ไม่พึ่งเวลา) · แก้เป็นข้อความว่าง = ช่วงนั้นไม่มีคำพูด · มีเฉลยแล้วแท็บโมเดลอ่านอย่างเดียว

- **Rev 13 (2026-12-16):** ชิ้นที่ 4 — Typhoon API เป็นตัวเลือกในเว็บ เปิดเมื่อมี `TYPHOON_API_KEY` เท่านั้น ส่งทีละชิ้น (ไม่ส่งพร้อมกัน 4 ตามแผนเดิม) ไม่แสดงเวลาที่คาดเพราะยังไม่เคยวัด · หน้า Benchmark: กราฟ RAM ไม่ทำ (ไม่ได้วัด RAM ครบทุกรุ่น) และคลังคลิปผิดมากสุดเป็นข้อความอย่างเดียว ยังฟังเสียงไม่ได้
- **Rev 18 (2026-12-19):** ปิด Phase 3 โดยตัดขอบเขต: ไม่รัน Whisper ผ่านเว็บที่ 60 และ 120 นาทีสำหรับ Large-v3 และ Isan กับ Turbo 120 นาทีบน CPU (ราว 15 ชั่วโมงบน CPU) เพราะ Turbo และ Isan พังที่ 5 และ 15 นาทีแล้ว และ Large-v3 ช้ากว่าเวลาจริงสองเท่า ผู้ใช้เห็นด้วยให้รันเฉพาะ Typhoon Edge 120 นาที · หลักฐานที่ทำให้เลือกรอบนี้: ผล Whisper ผ่านเว็บแย่ลงกว่าส่งทั้งไฟล์ 5 นาทีเข้า engine ตรง (Turbo 65.72 เทียบ 10.37) จึงสงสัยการตัดชิ้นร่วมกับ timestamp รายคำ ยังไม่ได้แยกสาเหตุ (เป็นงานต่อ) · รันที่เหลือภายหลังได้ด้วยคำสั่งเดิม ข้ามแถวที่วัดแล้วให้เอง
- **Rev 19 (2026-12-20):** แก้ engine-whisper ให้ใช้กับไฟล์ยาวผ่านเว็บได้ — สาเหตุที่ Whisper พังผ่านเว็บคือการขอ timestamp (token และเวลารายคำ) กับชิ้นเสียงที่จบด้วยช่วงเงียบ ทำให้หลอนต่อท้ายชิ้นทุกชิ้น (ไม่ใช่การตัดชิ้นเอง) แยกสาเหตุด้วย `bench/whisper_pieces.py` · ทางแก้: engine ถอดข้อความด้วย `without_timestamps` ก่อน แล้วถอดซ้ำเพื่อเอาเวลารายคำ ตัดคำให้ยาวเท่าข้อความสะอาด (ช้าลงเหลือ 0.7 เท่าของเวลาจริงบน CPU สำหรับ Turbo) · ลองแล้วไม่ช่วย: noise ท้ายชิ้น, `hallucination_silence_threshold`, fallback, ชิ้นยาว 60/120 วินาที · วัดซ้ำผ่านเว็บ Turbo 5/15 นาที CER 12.36/10.44, Large-v3 5 นาที 11.89, Isan 5 นาที 12.64 (เดิม 66–130) · ส่งทั้งไฟล์ตรงเข้า engine กลับแย่ลง (21–24) จึงไม่แนะนำ · แถว Whisper ก่อนแก้ย้ายไป `results/phase3_whisper_before_fix.json` · ยังไม่ได้วัด: GPU หลังแก้, 60/120 นาที, ตาราง Whisper CER ของ Phase 2 บนคลิป ≥ 20 วินาทีด้วย engine ใหม่
- **Rev 20 (2026-12-24):** Whisper ผ่านเว็บทิ้งข้อความท้ายชิ้นเมื่อพูดเร็ว สาเหตุคือเพดาน 224 โทเคนต่อหน้าต่าง (ไม่ใช่สาเหตุเดียวกับ Rev 19) · ทางแก้: engine แจ้ง `truncated` และข้ามการถอดเอาเวลารายคำ เว็บตัดชิ้นนั้นสั้นลง (ไม่เกิน 0.65 เท่าของเดิม) แล้วถอดใหม่ จนกว่าจะไม่ชนหรือยาวไม่เกิน 8 s · นำร่อง 20 คลิปที่แย่สุด: ความยาวข้อความเทียบ OpenThai มัธยฐาน 0.61 → 0.995 · TVSpeech คลิป ≥ 20 s (424 คลิป): Turbo CER 21.72 → 6.20 เทียบ OpenThai 7.85; ทั้ง 570 คลิป 19.71 → 6.27 เทียบ 7.92 ผลต่าง −1.65 (−2.09 ถึง −1.13) จึงกลับข้อสรุปเดิมของชุดนี้ · เวลาโมเดล 7,574 เทียบ 4,623 วินาที (เครื่องไม่ว่าง) · การคาดใน Rev 19 ว่าข้อความที่หายใน Phase 2 มีสาเหตุเดียวกับการหลอน ไม่เป็นจริง (ถอดซ้ำไม่ขอ timestamp ตรงกัน 600/600) · ผ่านเว็บ 5 นาที Turbo CER 12.36 → 8.45 ความเร็ว 0.7 → 0.6 เท่า (20 คลิป; ความเร็วใช้บอกคร่าว ๆ เพราะมีสคริปต์คิดคะแนนรันพร้อมกัน) แถวเดิมย้ายไป `results/phase3_whisper_before_fix.json` · ยังไม่ได้วัดแบบตัดซ้ำ: Large-v3, FLEURS คลิปยาว, อีสาน, ผ่านเว็บ 15 นาที
- **Rev 21 (2026-12-25):** วัด Phase 4 ตามที่ผู้ใช้สั่ง (`bench/speed.py`, `results/phase4_speed.json`) ตามข้อ 16–17 ของแผน · ใช้ FLEURS 200 คลิปสำหรับโมเดล Edge และ 20 คลิปสำหรับ Whisper แทนทั้งชุด เพื่อให้จบในราวสองชั่วโมง · ไม่หยุดโปรแกรมและ container อื่นของผู้ใช้ จึงบันทึก % CPU ก่อนวัดทุกค่า · ค่าเริ่มต้นคงเดิม (8 threads, TDT fp32) เพราะ 4 กับ 8 threads ต่างกันอยู่ในความแกว่ง · แก้เวลาที่คาดบนหน้าเว็บให้ตรงกับที่วัดผ่านเว็บ: Turbo 1.0 → 0.6, Large-v3 0.5 → 0.3 เท่า
- **Rev 22 (2026-12-25):** ล็อกเวอร์ชันแพ็กเกจของทุก image ตามที่ผู้ใช้สั่ง · `requirements.lock` ต่อ service ได้จาก `uv pip freeze` ของ image ที่ใช้วัดผลจริง (ไม่ได้อัปเกรดอะไร) ติดตั้งด้วย `--no-deps` · Python ล็อกที่ 3.12.14 ด้วย digest และ uv 0.13.16 · ไม่ล็อกแพ็กเกจ apt (`libsndfile1`, `git`, `build-essential`) เพราะ Debian ลบเวอร์ชันเก่าออกจากคลัง ล็อกแล้ว build จะพังเอง และไม่ล็อกเครื่องมือที่ใช้ build แพ็กเกจจากซอร์ส (เช่นตอน build NeMo)
- **Rev 23 (2026-12-25):** เตรียมการอัดไมค์ในเว็บให้พร้อมใช้กับไมค์จริงตามที่ผู้ใช้สั่ง (แผนอยู่ด้านบน) · แก้ 7 จุดที่ทำให้เสียงหายหรือไม่บอกปัญหา และเพิ่มข้อ 8 ตอนตรวจ: ถามก่อนทิ้งเสียงที่อัดไว้แต่ยังไม่ได้ส่ง · ไม่กันกรณีเบราว์เซอร์พังระหว่างอัด
- **Rev 24 (2026-12-25):** แก้ issue 2 ตามที่ผู้ใช้สั่ง — thread ของคิวไม่ตายเมื่อฐานข้อมูลผิดพลาด พัก 5 วินาทีแล้วส่งงานที่ค้างสถานะกำลังรันกลับเข้าคิว และลบไฟล์ `.upload` ที่ค้างตอนเริ่มเว็บ · เขียน README ใหม่โดยเริ่มจากจุดประสงค์ของระบบและใส่คำสั่งติดตั้งครบ (issue 3 ยังเปิดอยู่: ยังไม่ได้ลองบนเครื่องเปล่า, หน้าเว็บยังแสดง Whisper ที่ยังไม่แปลงว่าเลือกได้, สคริปต์ดาวน์โหลดยังไม่ล็อก revision)
- **Rev 17 (2026-12-19):** เผยแพร่ lab ขึ้น GitHub แบบ public ตามที่ผู้ใช้สั่ง · โค้ดใช้ MIT (`LICENSE`) ยกเว้น `engines/onnx/asr.py` ที่เป็นสำเนาแก้ไขจากโค้ด iApp จึงอยู่ใต้ OpenThai Community License 1.1 พร้อมข้อความ Based on/Modified by และแนบ LICENSE-OpenThai.txt กับ NOTICE-OpenThai.txt (คัดจาก cache ของโมเดลในเครื่อง ไม่ได้ดาวน์โหลดใหม่) · ผู้ใช้เลือกให้ **ไม่ขึ้นข้อมูลของไฟล์เสียงส่วนตัว** (ไฟล์ผลและส่วนที่อ้างถึงในรายงาน/แผน) และเขียนประวัติ git ใหม่โดยเปลี่ยนอีเมลเป็นแบบ noreply ของ GitHub (ทำในสำเนาแยก ไม่แก้ประวัติของโฟลเดอร์นี้) · แก้คำอธิบาย license ของ OpenThai ที่เคยเขียนว่าส่วนตัว/วิจัยฟรี ตามไฟล์ LICENSE จริง: ใช้เชิงพาณิชย์ฟรีได้ถ้าไม่ใช่องค์กรที่รายได้เกิน 10 ล้านดอลลาร์สหรัฐต่อปี
- **Rev 16 (2026-12-19):** ผู้ใช้ขอลอง GPU (GTX 1060 3 GB) หลังเห็น CPU เต็มจาก Whisper ยาวหลายชั่วโมง · ผล: Docker เห็น GPU, Turbo int8 โหลดและถอดได้ — คลิป 5 นาที 13.8 เท่าของเวลาจริง (CPU 3.5 เท่า) CER 11.2 (CPU 10.37) · Large-v3 CUDA out of memory เพราะเดสก์ท็อป Windows ใช้ VRAM ราว 2.9 จาก 3 GB · ไม่ได้ตรวจ Isan · ตัดสินใจ: CPU ยังเป็นค่าเริ่มต้นและตัวเลขหลักของ lab · `engine-whisper` เพิ่ม env `DEVICE` (ค่าเริ่มต้น cpu) ไว้ทดลองเท่านั้น ไม่ใส่ GPU ใน compose · image ยังไม่มีไลบรารี CUDA (ทดลองด้วย container ชั่วคราวที่ติดตั้ง nvidia-cublas-cu12 และ nvidia-cudnn-cu12 ตอนเริ่ม)
- **Rev 15 (2026-12-17):** วิธีรายงาน Whisper เปลี่ยน หลังพบว่าการถอดคลิปที่ใกล้ 30 วินาทีไม่ได้ผลในการตั้งค่าเดิม (temperature 0 ไม่มี fallback): ไม่ขอ timestamp แล้วหยุดถอดกลางคลิป, ขอ timestamp รายคำแล้วพูดวน, fallback ช่วยเรื่องวนแต่ไม่ช่วยเรื่องหาย (ลอง 12 คลิป) ผู้ใช้เลือกถอดใหม่เฉพาะคลิป 20 วินาทีขึ้นไป (ไม่ถอดทั้ง 5 ชุดซ้ำราว 17 ชั่วโมง) ผลคลิปยาวจึงยังใช้ไม่ได้ ตัดสินใจรายงาน CER บนคลิปสั้นกว่า 20 วินาที (จับคู่กับ OpenThai) เป็นตัวเลขหลักของ Whisper และแยกคลิปยาวเป็นข้อจำกัดของการตั้งค่า · `engine-whisper` เพิ่ม `options.fallback` (ไม่เปิดเป็นค่าเริ่มต้น) · `decode_http.py` ทำต่อจากเดิมได้และมี `--min-s`
- **Rev 14 (2026-12-17):** เตรียมโค้ด Phase 3 ให้พร้อมรัน (ยังไม่รันวัด — รอเมทริกซ์ Whisper ที่รันผ่าน Claude Code จบก่อน เพราะแย่ง CPU กันแล้วตัวเลขเวลาจะเพี้ยนทั้งสองฝั่ง): (ก) บันไดความยาววัดผ่าน**เส้นทางเว็บจริง** `long_audio.py run` → `results/phase3_length.json` (ข้ามแถวที่วัดแล้ว = resume ได้, ลบ recording หลังวัดเว้นแต่ `--keep`, ไฟล์ seed เดียวกันยาวเป็น prefix ของสั้น) · (ข) ทดสอบไม่ตัดชิ้น `long_audio.py direct` ส่งทั้งไฟล์เข้า engine ตรง ๆ — ปลด `MAX_PIECE_S` ผ่าน env (default 300 เท่าเดิม) เฉพาะ engine-onnx, บันทึกจุดพัง (413/500/OOM) เป็นแถวผลไม่ล้มสคริปต์ · (ค) `/health` ทุก engine ส่ง `peak_rss_gb` (ru_maxrss, stdlib) + `max_piece_s` แทนการจด docker stats มือ · (ง) เทียบ long-form ของ faster-whisper เองที่ 5 นาที (≤ cap 300 s ส่งตรงได้) · (จ) `run_phase3.sh` เมทริกซ์เริ่มต้น: OpenThai 0.5/1/5/15/30/60/120 นาที, โมเดลอื่น 5/15/60/120 (~21 ชม. — Isan 120 นาทีตัวเดียว ~7 ชม.), ปรับด้วย FULL/LENGTHS/MODELS/NOTE · หมายเหตุ: common.py ถูก copy เข้า image → ต้อง rebuild engine หลังแก้ — **ห้าม rebuild/restart ขณะเมทริกซ์ Whisper รันอยู่**

## ความคืบหน้า (ลงมือแล้ว)
| วันที่ | สิ่งที่ทำ | ผล |
|---|---|---|
| 2026-12-16 | **Phase D** เอกสารชุดเต็ม: README, AGENTS, CLAUDE, DESIGN, docs/01–05 (ตรวจแล้วไม่มี emoji ใน DESIGN/05) | เสร็จ |
| 2026-12-16 | `git init` (ยังไม่มี commit, ยังไม่กำหนด license), `.gitignore`, `.env.example` | เสร็จ |
| 2026-12-16 | **Phase 0 (บางส่วน)** — ผู้ใช้เลือก: ใช้ RAM Docker 16 GB ไปก่อน (ไม่แตะ `.wslconfig`), ดาวน์โหลดชุดเล็กก่อน | |
| | ดาวน์โหลดเข้า volume `hf-cache` ที่ revision ที่ pin: OpenThai `3791e157165e9f72d1c7010858de5228203be860` (399 MB), Typhoon ASR Edge `da33d5b3ddb219e9151baf2b4429dfe50cfdc0f8` (152 MB) | เสร็จ |
| | อ่าน `onnx/edge_onnx.py` แล้วก่อนรัน (ไม่มี network/exec แปลกปลอม; `int8` ต้องรัน `quantize` เองเพราะ repo ไม่มีไฟล์ int8) | เสร็จ |
| | FLEURS th_th test สตรีมแค่ 40 คลิปแรกลง volume `datasets` (revision `70bb2e84…`, CC-BY-4.0, ไม่ดาวน์โหลด tar 593 MB เต็ม) | เสร็จ |
| | **Smoke test OpenThai ONNX ใน Docker** (python:3.12-slim, onnxruntime 1.32.0, 8 threads, 16 CPUs): ถอดไทยได้ถูกต้องอ่านรู้เรื่อง, `empty = 0`; 40 คลิป 454.9 s: TDT 74.4× (median 0.146 s/คลิป), CTC 93.7× (0.107 s) | ผ่าน |
| | CER คร่าวๆ บน 40 คลิป (normalise หยาบ ไม่ใช่ scorer ของ leaderboard): TDT 11.08, CTC 11.56 — **ห้ามอ้างเป็นผล benchmark** (ชื่อฝรั่ง/คำอังกฤษ/ตัวเลขยังไม่ถูกแปลง) แต่ทิศทาง CTC แย่กว่า TDT ตรงกับที่ต้นฉบับอ้าง | ข้อมูลประกอบ |
| 2026-12-16 | **engine-nemo** (`engines/nemo`, `compose.yaml`, `engines/common.py`, `tests/smoke_engine.py`): image 3.21 GB build ผ่านครั้งแรก (torch 2.13.0+cpu, NeMo `cf724ac`), `engines/nemo/requirements.lock` บันทึกเวอร์ชันที่ติดตั้งจริง | ผ่าน |
| | Smoke test ผ่าน HTTP 40 คลิปเดิม (454.9 s, 8 threads, NeMo): **Typhoon ASR Edge** TDT 65.4× (median 0.173 s) · CTC 128.9× (0.080 s) · rough CER 12.30 / 13.74 · **OpenThai ผ่าน NeMo** TDT 69.7× · rough CER **11.08 = เท่ากับ ONNX TDT** (parity เบื้องต้น; ยังต้องเทียบข้อความทุกตัวอักษรใน Phase 1) | ผ่าน |
| | **timestamp ของ NeMo ใช้ได้** แต่ "word" ของ NeMo = ตัดที่ช่องว่างของข้อความ ซึ่งภาษาไทยแทบไม่มีช่องว่าง → ได้ช่วงยาวเป็นวลี/ประโยค ไม่ใช่คำ (เช่น 1 "คำ" ยาว 5 วินาที) → **ต้องใช้ timestamp ระดับ token/char ของ NeMo แล้วตัดคำด้วย pythainlp** เหมือนที่วางไว้กับ OpenThai ONNX (แก้ใน Phase 6c) | ข้อค้นพบ |
| 2026-12-16 | **Phase 1** — `bench/prep_data.py` (FLEURS th_th test เต็ม 1,021 คลิป, rev pin), `bench/score.py` (+selftest), `bench/decode_http.py`, `compare_hyps.py`, `paired.py`, **engine-onnx** (โหลด `edge_onnx.py` เมื่อ sha256 ตรงกับที่อ่านตรวจแล้ว; int8 สร้างด้วย `quantize` ของ iApp ลง volume); สรุปผลใน `results/phase1_fleurs_th_test.json` | เสร็จ |
| | **Gate scorer ไม่ผ่าน:** hyps ที่ iApp เผยแพร่ ให้ CER **7.69** (CI 6.99–8.48) กับ scorer ของเรา แต่ iApp รายงาน 7.21 → ต้องการ ±0.1 ไม่ถึง · ใช้ `text` กับ `text_norm` ได้เท่ากัน · เหตุที่ตรวจพบ: 9 คลิปที่ผู้พูดอ่านประโยคซ้ำสองรอบทำให้ CER คลิปนั้น > 100% (กิน ~12% ของข้อผิดทั้งหมด); ถ้าจำกัดความผิดต่อคลิปไม่เกินความยาวเฉลยได้ 7.46 · อ่านปีทีละหลักแย่ลง (8.28) · "%" → เปอร์เซ็นต์ 7.66 · ตัวทำ normalise ของ leaderboard ไม่เผยแพร่ (เว็บ thai-asr-leaderboard.visai.ai บอกหลักการ + ตัวอย่างปี 2568 อ่านแบบหน่วยหลัก ซึ่งตรงกับที่เราใช้) · **ตัวเลขเทียบข้ามโมเดลยังใช้ได้** (scorer เดียวกัน) แต่ห้ามอ้างว่า "ตรงกับ 7.21" | ข้อค้นพบ |
| | **Parity ไม่ขึ้นกับ scorer:** OpenThai ผ่าน NeMo เหมือน hyps ของ iApp **1,021/1,021 คลิปทุกตัวอักษร** (CER 7.69 เท่ากัน) · ONNX TDT fp32 เหมือน 963/1,021 (94.3%), ต่างกัน 270 ตัวอักษรหรือ 0.21% ของทั้งหมด, CER 7.712 (ต่างจาก NeMo +0.022, CI −0.017…+0.060 รวม 0) | ผ่าน |
| | **ผล FLEURS เต็ม** (scorer ของเรา, 8 threads, ถอดทีละคลิปผ่าน HTTP; x-realtime = เวลาโมเดล): OpenThai NeMo TDT 7.69 (69.1×) · ONNX TDT fp32 7.712 (75.2×) · ONNX TDT int8 7.802 (87.6×) · ONNX CTC fp32 8.358 (96.3×) · **Typhoon ASR Edge NeMo TDT 8.706 (68.1×)** | |
| | **ความต่างแบบจับคู่** (95% CI, bootstrap 2,000): Typhoon − OpenThai = **+1.016** (0.803…1.225); int8 − fp32 = +0.090 (0.009…0.176) แทบอยู่ขอบศูนย์; CTC − TDT = +0.645 (0.478…0.793) · ทิศทาง "OpenThai ดีกว่า Typhoon Edge บน FLEURS" ตรงกับที่ iApp อ้าง (7.21 vs 8.49 ด้วย scorer ของเขา ต่าง 1.28) แต่ขนาดต่างเล็กน้อย | |
| | ข้อผิดพลาดที่แก้ระหว่างทาง: engine-onnx ขาดแพ็กเกจ `onnx` (int8 ตอบ 503) · สคริปต์ shell ติด CRLF จากการแก้ไฟล์ด้วย Python บน Windows (เพิ่ม `.gitattributes`) · รันเร็วเกินก่อน engine พร้อม (เพิ่มการรอ health) | แก้แล้ว |
| 2026-12-16 | **engine-whisper** (faster-whisper CT2 int8, CPU): ดาวน์โหลด 3 โมเดลเฉพาะ safetensors/config (ไม่โหลด pickle) แปลงด้วย `engines/whisper/convert.py` (ctranslate2 4.9.3) revision: turbo `3c03fa84…`, large-v3 `748e8a41…`, isan `e85580d4…` | พร้อมใช้ |
| | ความเร็ววัดจาก 8 คลิป (มีคอนเทนเนอร์โปรเจกต์อื่นรันอยู่): Turbo 2.4× (6.6 s/คลิป) · Isan 0.9× (16 s) · Large-v3 0.6× (25 s) · ข้อความ 3 คลิปตรวจด้วยตาอ่านรู้เรื่อง · **ยังไม่มี CER ของ Whisper** | เลื่อน (Rev 8) |
| | **Phase 2 ชุด TVSpeech (570) และ Isan test (500)** — สรุปที่ `results/phase2_tvspeech_isan.json` · ค่า (scorer ของเรา): TVSpeech: OpenThai ONNX 7.923, Typhoon Edge 8.306 (ต่าง +0.383, CI 0.08…0.70) · Isan: OpenThai 5.607, Typhoon Edge 16.553 (ต่าง +10.945, CI 10.22…11.66) | เสร็จ |
| | **ความน่าเชื่อถือของ scorer ดีขึ้น:** hyps ของ iApp ผ่าน scorer เรา: Isan **5.504 (อ้าง 5.58)**, TVSpeech **7.913 (อ้าง 8.06)**, FLEURS 7.69 (อ้าง 7.21 — ยังต่าง) · เงื่อนไข Isan: ตัวคู่ `[อีสาน]<กลาง>` เลือกที่ใกล้สุดรายคำ (คำนวณแบบ DP ตรงๆ) — เป็นการสร้างกลับ (reconstruction) ไม่ใช่โค้ดของ leaderboard | ข้อค้นพบ |
| | **Parity:** Typhoon Edge ที่เรารัน vs ไฟล์ของ Typhoon บน TVSpeech: **567/570 เหมือนทุกตัวอักษร** (ตรงกับ 567/570 ที่ iApp รายงานไว้) · OpenThai ONNX vs iApp: TVSpeech 431/570 (0.52% ของตัวอักษร), Isan 487/499 (0.11%) | ผ่าน |
| | ยังไม่ได้ทำใน Phase 2: GigaSpeech2 (8,823) และ gigaspeech2-typhoon (ต้องดึงเสียงจาก `speechcolab/gigaspeech2`), LOTUSDIS (13.2 GB), robustness (noise/8 kHz), `myset`, Phase 2b วิเคราะห์ภาษาไทยเชิงลึก | รอทำ |
| 2026-12-16 | **Phase 2b** `bench/analyze.py` → `results/thai_analysis.json` (CER/WER/พยางค์, ชนิดอักขระ, confusion, หมวด, 20 คลิปผิดสุด) · **เสียงรบกวน** `perturb.py` + `run_robust.sh` → `results/robustness.json` (7 สภาพ × 300 คลิป) · สรุปใน `REPORT.md` | เสร็จ |
| | **ตัวอย่างเว็บ** (`web/`): Tailwind 4.3.5 standalone + Basecoat 1.4.6 + Chart.js 4.6.3 + IBM Plex (pin + ตรวจ hash ใน Docker build), พอร์ต **8100** (8000 ถูกโปรเจกต์อื่นใช้) · หน้า Benchmark ใช้ผลจริง, ถอดเสียง/ดูข้อความยังเป็นตัวอย่าง · ตรวจ 1440/390 px light/dark ไม่มี console error · ยังไม่ตรวจ keyboard/contrast | รอผู้ใช้ดูหน้าตา |
| 2026-12-16 | **เว็บชิ้นที่ 1:** อัปโหลด → PyAV → Opus → คิว → engine-onnx → SQLite → หน้าดูข้อความ (เล่นเสียง, ไฮไลต์ประโยค/คำ, คลิกคำ, ค้นหา, ขนาดตัวอักษร) + export SRT/VTT/TXT/JSON + ลบ · `tests/test_api.py` 4/4 | เสร็จ |
| | **`engines/onnx/asr.py`**: ข้อความเหมือน `EdgeASR.transcribe` **1,021/1,021 คลิป** ทั้ง TDT และ CTC | ผ่าน |
| | **ความยาวชิ้น** (ไฟล์ 12 นาทีจาก FLEURS ต่อกัน): 28 s → CER 7.23, 75× · 60 s → 8.24, 83× · 120 s → 8.30, 60× · 295 s → 8.80, 28× และ engine ใช้ RAM 3.5 GB | ข้อค้นพบ |
| | **ความแม่นของเวลา** (เวลาเริ่มคลิปเทียบคำแรก, ไฟล์ 12 นาทีที่ไม่ได้ใช้ปรับค่า): มัธยฐาน 0.47 → **0.32 s**, p90 0.94 → 0.73 หลังชดเชย 0.4 s · เป้า < 0.3 s พลาดเล็กน้อย · เฉลยเวลาเป็นขอบคลิปที่ตัดเงียบแบบหยาบ จึงเป็นค่าประมาณ | ใกล้เป้า |
| | ไฟล์ 12 นาทีผ่านเว็บ: ถอดใช้ 13 วินาที, engine ~0.5 GB, web ~0.2 GB · ยังไม่ทดสอบไฟล์ 2 ชั่วโมง | |
| 2026-12-16 | **บั๊กจากการใช้จริง:** mp3 ที่มีข้อความ ~200 KB ต่อท้ายถูกปฏิเสธทั้งไฟล์ (แพ็กเก็ตเสียแพ็กเก็ตเดียว) → `web/audio.py` ข้ามแพ็กเก็ตที่อ่านไม่ได้ ปฏิเสธเฉพาะเมื่อเสียงหาย > 5% ของช่วงเวลาที่อ่านได้ (ไม่เทียบกับความยาวที่ประเมินจากขนาดไฟล์ เพราะขยะทำให้ยาวเกินจริง), เก็บ `recordings.note` (schema v2) และแสดงบนหน้าเว็บ · test 5/5 | แก้แล้ว |
| 2026-12-16 | **เว็บชิ้นที่ 2:** เลือกหลายโมเดล (OpenThai, Typhoon Edge, Whisper 3 ตัว) พร้อมเวลาที่คาด, คิวทีละงาน, ความคืบหน้าสด (SSE), ยกเลิก, อัดไมค์, หน้าประวัติ (ค้นชื่อ/ข้อความ, พื้นที่ดิสก์), ถอดเพิ่มด้วยโมเดลอื่น, แท็บสลับโมเดลในหน้าอ่าน · engine-nemo คืน timestamp ระดับชิ้นคำ · `tests/test_api.py` 7/7 | เสร็จ |
| | ตรวจในเบราว์เซอร์: อัดไมค์จำลอง → 2 โมเดล → สลับแท็บ → ถอดเพิ่ม → ยกเลิก → ค้นในประวัติ; 390 px ไม่มีเลื่อนแนวนอน · **ยังไม่ได้ลองไมค์จริง** | |
| | **เวลาของคำบนไฟล์ 12 นาทีที่ไม่ได้ใช้ปรับ** (มัธยฐานคลาด): Typhoon Edge 0.29 s (ชดเชย 0.4) · Whisper Turbo 0.66 s (ไม่ต้องชดเชย: ค่าเฉลี่ยเอนเอียง ~0 แต่แกว่งกว่า) · OpenThai 0.32 s | |
| | **ความเร็วเมื่อขอเวลารายคำ** (ใช้บนเว็บ): Whisper Turbo ~1.0× (12 นาทีใช้ 12 นาที), Large-v3 0.48×, Isan 0.27× — ช้ากว่าตอนไม่ขอเวลามาก; ไฟล์ 1 ชั่วโมงด้วย Isan ≈ 3.7 ชั่วโมง | ข้อจำกัด |
| 2026-12-16 | **เว็บชิ้นที่ 3:** แก้ทีละประโยคเป็นเฉลย (ฟังประโยคนั้นอัตโนมัติ, Ctrl+Enter/Esc), ตาราง CER/ผิด/หาย/เกิน ต่อโมเดลด้วย `bench/score.py` ตัวเดียวกับ benchmark, หน้าเทียบสองผลแบบเครื่องหมายพิสูจน์อักษร, export เฉลย · ฐานข้อมูล schema v3 (สำรองก่อนอัปเกรดที่ `data/backup/`) · `review.py` self-test, `tests/test_api.py` 8/8 | เสร็จ |
| | ข้อจำกัด: โมเดลที่ใช้เป็นจุดเริ่มของเฉลยได้คะแนนดีกว่าจริง (ติดป้าย * ในหน้าเว็บ); หน้าเทียบจัดแถวตามประโยคของฝั่งซ้าย | |
| 2026-12-16 | **เว็บชิ้นที่ 4:** หน้า Benchmark (อ้าง vs วัดได้, รุ่นย่อย, ประเภทคลิป, ขนาดชิ้น, คลิปผิดมากสุด), Typhoon API, ตรวจคอนทราสต์ light/dark ทุกหน้า, มือถือ 390 px, ลำดับ Tab · `tests/test_api.py` 10/10 | เสร็จ ยกเว้น Typhoon API ยังไม่ได้ลองกับบริการจริง (ยังไม่มี key) |
| 2026-12-16 | **ไฟล์ 2 ชั่วโมงผ่านเว็บ** (`bench/long_audio.py`, `results/long_file.json`): OpenThai 108 s CER 7.66, Typhoon Edge 161 s CER 8.60, 121 นาทีได้ 413 · ลด RAM ขั้นรับไฟล์ของเว็บ 1.97 → 1.04 GB · Typhoon API ใช้กับบริการจริงได้ (ผู้ใช้ลองเอง) · REPORT.md อัปเดต | เสร็จ |
| 2026-12-16 | **สำรอง/กู้คืนข้อมูล** (`run.ps1`, `web/backup.py`): tar ของฐานข้อมูล (SQLite backup API) + เสียง ลง `data/backup/` · ทดสอบกู้ในโปรเจกต์ compose แยก ได้ข้อมูลตรงกับของจริง รวมกรณีฐานข้อมูลเสีย · `run.ps1 dev` และ `bench <ชื่อ>` แบบในแผนเดิมไม่ทำ (`bench` รับคำสั่งตรง) | เสร็จ |
| 2026-12-17 | **เตรียมโค้ด Phase 3** (Rev 14): `long_audio.py run/direct` (บันไดผ่านเว็บ + ส่งตรงเข้า engine, resume ได้), `run_phase3.sh`, `MAX_PIECE_S` env, `peak_rss_gb`/`max_piece_s` ใน `/health` · ruff check/format + self-test ผ่าน, `make 0.5` สร้างไฟล์จริงได้ · ยังไม่รันวัดจริงและยังไม่ rebuild engine (รอเมทริกซ์ Whisper จบ) | พร้อมรัน |
| 2026-12-19 | **Phase 3 บางส่วน** (`results/phase3_length.json`, ผ่านเว็บตัดชิ้นละ 28 s): OpenThai 0.5–120 นาที CER 7.4–10.2 เร็ว 58–66 เท่า · Typhoon Edge 5/15/60 นาที CER 10.55/8.82/8.72 · ไม่ตัดชิ้น OpenThai ส่งทั้งไฟล์ได้ 5 นาที (RAM 2.7 GB) แต่ 10 และ 12 นาทีพัง (หน่วยความจำ) · Whisper ส่งตรง 5 นาที Turbo 10.37 / Large-v3 10.87 · ผ่านเว็บ Turbo พังเมื่อไฟล์ยาว (CER 65.7 ที่ 5 นาที, 98.1 ที่ 15, 84.8 ที่ 60 บน CPU) · Turbo บน GPU (Rev 16) 60/120 นาที CER 84.1/90.3 เร็ว 4.5/4.2 เท่า — เร็วขึ้นแต่ยังพังเท่าเดิม · Typhoon Edge 120 นาที CER 8.60 (48 เท่า) · สรุปแล้วใน REPORT ข้อ 5 และหน้า Benchmark (ตาราง "บันไดความยาว") · ไม่ได้วัด: Large-v3 และ Isan ที่ 60/120, Turbo ที่ 120 บน CPU (Rev 18) | เสร็จ (ตัดขอบเขต) |
| 2026-12-20 | **แก้ Whisper ผ่านเว็บ** (Rev 19, `engines/whisper/server.py`, `bench/whisper_pieces.py`): สาเหตุคือ timestamp ท้ายชิ้นเงียบ → ถอดข้อความก่อนแล้วถอดซ้ำเอาเวลารายคำ · CER ผ่านเว็บ 5 นาที Turbo 65.7 → 12.36, Large-v3 11.89, Isan 12.64 · ช้าลง (Turbo 0.7 เท่า, Large-v3/Isan 0.3 เท่าบน CPU) | เสร็จ (รอวัดซ้ำที่เหลือ) |
| 2026-12-24 | **ตัดชิ้นซ้ำเมื่อ Whisper ชนเพดานโทเคน** (Rev 20, `engines/whisper/server.py`, `web/jobs.py`, `bench/recut_cer.py`): TVSpeech ทั้ง 570 คลิป Turbo CER 19.71 → 6.27 · ผ่านเว็บ 5 นาที 12.36 → 8.45 (0.6 เท่า, 20 คลิป) | เสร็จ |
| 2026-12-25 | **Phase 4 ความเร็วและ RAM** (Rev 21): OpenThai TDT fp32 61 / 69 / 67 / 51 เท่าที่ 1 / 4 / 8 / 16 threads, RAM 0.8 GB · Typhoon Edge 50–56 เท่า, 1.2 GB · Whisper แค่ข้อความ Turbo 2.2, Large-v3 1.3, Isan 2.2 เท่า; พร้อมเวลารายคำ 0.4 / 0.3 / 0.5 เท่า · Windows ตรงเร็วกว่า Docker ราว 1.5–1.6 เท่า · ตารางใหม่ในหน้า Benchmark | เสร็จ |
| 2026-12-17 | **CER ของ Whisper ครบ 5 ชุด** (`bench/run_whisper.sh`, `run_whisper_long.sh`, `results/phase2_whisper.json`, Rev 15): คลิปสั้น (<20 s) เทียบ OpenThai แบบจับคู่ — FLEURS: Large-v3 5.91 vs 6.82 (ดีกว่า), Turbo 6.65 (เท่ากัน) · TVSpeech: Turbo 6.75 vs 8.40 · อีสาน: Isan 6.83 vs OpenThai 5.23 (OpenThai ดีกว่า) · คลิปยาวใช้ไม่ได้ (หาย/วน) · แสดงบนหน้า Benchmark แล้ว (ตาราง "Typhoon Whisper เทียบ OpenThai") | เสร็จ |
| 2026-12-25 | **ล็อกเวอร์ชันแพ็กเกจ** (Rev 22): Dockerfile ทั้ง 6 ไฟล์ใช้ไฟล์ lock · build ใหม่แล้วเวอร์ชันตรงกับ image เดิมทุกแพ็กเกจ (NeMo 154 ตัว) · ข้อความที่ถอดได้เหมือนเดิมทุกคลิป: OpenThai 200, Typhoon Edge 200, Whisper Turbo 12 | เสร็จ |
| ถัดไป | การวัดเสริมที่ไม่จำเป็นต่อการใช้งาน รวมไว้ใน [issue 1](https://github.com/ntaffzii/lab-openthai-asr/issues/1) | ไม่มีกำหนด |
| 2026-12-25 | **อัดไมค์ในเว็บ** (Rev 23): แถบระดับเสียง ชื่อไมค์ คำเตือนเมื่อเงียบ และกันเสียงหาย · ทดสอบด้วยไมค์จำลองที่ป้อนเสียงพูด FLEURS หนึ่งคลิป ได้ข้อความตรงเฉลย · บทอ่าน `bench/mic_script.txt` · ผู้ใช้อัดด้วยไมค์จริงแล้ว อัด ส่ง และถอดได้ครบ (ผลความแม่นไม่บันทึกใน repo เพราะเป็นเสียงผู้ใช้) | เสร็จ |
| 2026-12-25 | **คิวไม่หยุดถาวร + README ใหม่** (Rev 24): เทสใหม่ 3 ข้อล้มกับโค้ดเดิมและผ่านหลังแก้ (รวม 15 ข้อ) | เสร็จ |

**สังเกตจากการรัน:** ตัวเลข x-realtime ใน Docker (TDT 74×) ต่ำกว่าที่การ์ดอ้างบน Xeon 8 core (110×) — เทียบตรงไม่ได้ (คนละ CPU, คลิปสั้น 11 s เฉลี่ย, ยังไม่ได้ปรับ threads) วัดแล้วใน Phase 4 (Rev 21): native TDT 104×, CTC 131×

## Decisions (ยืนยันกับผู้ใช้)
| เรื่อง | เลือก | ผลต่อระบบ | Rev |
|---|---|---|---|
| ผู้ใช้ / ที่รัน | ผู้ใช้คนเดียว บนเครื่องนี้ | bind `127.0.0.1`, ไม่มี login | 5 |
| การรัน | **Docker Compose ทุก service** (Docker Desktop 29 + WSL2 มีแล้ว) | web + engine แยกตาม runtime, benchmark ผ่าน profile | 7 |
| โมเดลในเว็บ | **เลือกได้หลายโมเดลต่อไฟล์ แล้วเทียบกัน** | คิวงาน, หน้าเทียบผล | 7 |
| โมเดลที่รองรับ | OpenThai Edge · Typhoon ASR Edge · Typhoon Whisper Turbo / Large-v3 / Isan · Typhoon API (`typhoon-asr-realtime`) | 3 engine + 1 adapter cloud | 7 |
| Hardware | **CPU เท่านั้น** | ไม่มี GPU ใน compose | 7 |
| Cloud API | **Typhoon API (ฟรี, beta)** ใช้ได้ · iApp API ไม่ใช้ | API key ใน `.env`, เตือนว่าเสียงออกนอกเครื่อง | 7 |
| Whisper runtime | **faster-whisper (CTranslate2) int8** | ต้องแปลงโมเดล + ตรวจ CER เทียบ transformers | 7 |
| เก็บประวัติ | SQLite | `sqlite3` stdlib, ไม่ใช้ ORM | 6 |
| เก็บเสียง | Opus 32 kbps mono (2 ชั่วโมง ≈ 30 MB) | ไฟล์ต้นฉบับลบหลังแปลง | 6 |
| Timestamp | รายประโยค + รายคำ | วิธีต่างกันตาม engine | 6 |
| แก้ข้อความ | แก้ได้ + ใช้เป็นเฉลย | เฉลยผูกกับ recording → คิด CER ได้ทุกโมเดล | 6/7 |
| UI kit | Basecoat (shadcn แบบ HTML) | ไม่มี Node/React | 5 |
| อัปโหลด | ทุกฟอร์แมตที่ PyAV อ่านได้ + อัดไมค์, ≤ 2 ชั่วโมง | ดู "ข้อจำกัดไฟล์" | 5 |
| เอกสาร | ชุดเต็มแบบ `lab-jp-en-th` | Phase D ก่อนเขียนโค้ด | 5 |

## Goal
ตรวจสอบบนเครื่องนี้ว่า `iapp/OpenThai2.1-ASR-Edge-20261205` (1) ใช้งานได้จริง (2) แม่นยำเท่าที่อ้างไหม (3) รับไฟล์ยาวได้แค่ไหน (4) เร็วแค่ไหน และ (5) เก่ง/อ่อนภาษาไทยด้านไหนเมื่อเทียบกับโมเดลตระกูล Typhoon ทั้งตัวเล็กและตัวใหญ่ — สรุปเป็นรายงานที่รันซ้ำได้ พร้อมเว็บ lab สำหรับถอดเสียงไฟล์จริงด้วยหลายโมเดล ดู timestamp อ่าน เทียบ แก้ และเก็บประวัติ

## ข้อเท็จจริงจากต้นฉบับ

### OpenThai2.1-ASR-Edge (iApp)
| หัวข้อ | ค่า |
|---|---|
| สถาปัตยกรรม | FastConformer 16 ชั้น กว้าง 256, หัว TDT + CTC, ไม่ใช่ streaming |
| ขนาด | 33.14M พารามิเตอร์, `.nemo` 133 MB, ONNX fp32 ~259 MB |
| อินพุต/เอาต์พุต | 16 kHz mono → ไทยไม่มีวรรคตอน, ตัวเลขเป็นคำอ่าน, **ไม่มี timestamp (ยังไม่ทดสอบ)** |
| ความยาวต่อครั้ง | NeMo ~30 s/ไฟล์ · `transcribe.py` / `edge_onnx.py file` ตัดตามช่วงเงียบ (energy-based) ชิ้นละ ≤ 300 s |
| ความเร็วที่อ้าง | Xeon 8468 8 threads: TDT 110×, CTC 185× · M3 Max ONNX: TDT 175×, CTC 246× · RAM ~0.5 GB |
| CER ที่อ้าง (TDT, leaderboard normalization) | FLEURS 7.21 · Isan 5.58 · TVSpeech 8.06 · GigaSpeech2 12.60 · LOTUSDIS ใกล้ 21.17 / ไกล 56.19 · ถ่วงน้ำหนัก **16.45** (Typhoon ASR Edge 22.70) |
| ด้วย scorer แบบ Typhoon | TVSpeech 7.45 · gigaspeech2-typhoon 4.45 · LOTUSDIS ใกล้ 21.73 / ไกล 56.75 |
| CTC vs TDT | CTC เร็วกว่า ~1.7× แต่ผิดเพิ่ม ~1 ตัว/100 (dev 10.40 vs 9.41) |
| ข้อจำกัด | ไมค์ไกลแย่, อังกฤษปนสะกดพลาด, คลิปสั้นอาจได้ค่าว่าง, ไม่มี VAD, ภาษาถิ่นมีแค่กลาง + อีสาน |
| License | OpenThai Community License 1.1 — ใช้ฟรีถ้าไม่ใช่องค์กรรายได้เกิน 10 ล้านดอลลาร์สหรัฐต่อปี (ตรวจจากไฟล์ LICENSE ของ repo 2026-12-19) |
| repo ให้มา | `benchmark/hyps/*.jsonl` ผลถอดทุกคลิป (ไม่มี reference/scorer/dataset id), `onnx/edge_onnx.py`, `transcribe.py` |

### คู่เทียบตระกูล Typhoon
| โมเดล | repo | ขนาด / ฐาน | runtime ที่ใช้ | License | ตัวเลขที่เผยแพร่ |
|---|---|---|---|---|---|
| Typhoon ASR Edge | `typhoon-ai/typhoon-asr-edge` | 33.1M FastConformer TDT+CTC (`.nemo` 133 MB) — ขนาดเท่า OpenThai | NeMo (CPU) | CC-BY-SA-4.0 (weights), Apache-2.0 (code) | gigaspeech2-typhoon 6.63 · TVSpeech 7.38 · LOTUSDIS ใกล้ 31.58 |
| Typhoon Whisper Turbo | `typhoon-ai/typhoon-whisper-turbo` | ~0.8B, Whisper large-v3-turbo (decoder 4 ชั้น), 1.62 GB | faster-whisper int8 | MIT + OpenTyphoon T&C | กราฟในการ์ดเท่านั้น (ไม่มีตัวเลขเป็นข้อความ) |
| Typhoon Whisper Large-v3 | `typhoon-ai/typhoon-whisper-large-v3` | ~1.55B, Whisper large-v3, 6.18 GB | faster-whisper int8 | MIT + OpenTyphoon T&C | ตาราง Edge: gigaspeech2-typhoon 4.51 · TVSpeech 4.74 · LOTUSDIS ใกล้ 26.41 |
| Typhoon Isan Whisper | `typhoon-ai/typhoon-isan-asr-whisper` | 769M, Whisper **medium** (ต่อจาก biodatlab whisper-th-medium), 3.06 GB | faster-whisper int8 | Apache-2.0 + OpenTyphoon T&C | CER อีสาน 0.0885 (ไม่ระบุชุดข้อมูลในข้อความ) |
| Typhoon API | `https://api.opentyphoon.ai/v1` model `typhoon-asr-realtime` (114M) | cloud, OpenAI-compatible `audio.transcriptions` | HTTP | ฟรี beta "as-is", **เก็บ usage data** | 100 requests/นาที · ไม่ระบุขนาด/ความยาวไฟล์สูงสุด · คืนแค่ `text` (ไม่มี timestamp) |

**ข้อควรระวังเรื่องตัวเลข:** CER ต่างกันมากตาม normalization (Typhoon ASR Edge บน GigaSpeech2 = 6.63 ในเปเปอร์หนึ่ง, 13.39 ในอีกเปเปอร์) → **เทียบเฉพาะตัวเลขที่ผ่าน scorer เดียวกันบนคลิปชุดเดียวกัน**

## เครื่องที่ใช้ทดสอบ
Ryzen 7 5700X (8C/16T) · RAM 32 GB · GTX 1060 3GB (ไม่ใช้) · Windows 11 · Docker Desktop 29.10 + Compose v5.8 (WSL2) · Python 3.12 · H: ว่าง ~78 GB

## Assumptions
- ใช้ส่วนตัว/วิจัย → อยู่ในเงื่อนไข license ทุกโมเดล (CC-BY-SA ของ Typhoon ASR Edge มีผลเมื่อแจกจ่ายต่อเท่านั้น)
- วัด **CER** เป็นหลัก; WER (ตัดคำ pythainlp) และ SyER เป็นตัวเสริม
- LOTUSDIS ใช้ subset (~500 คลิป/ไมค์)
- Whisper Large-v3 บน CPU ช้า → ใน benchmark ใช้ subset แบบสุ่มแบ่งชั้นถ้าชุดใหญ่ (เช่น GigaSpeech2 2,000 จาก 8,823 คลิป) และระบุไว้ในรายงาน
- Typhoon API ส่งเฉพาะ **ข้อมูลสาธารณะ** ใน benchmark; ไฟล์ของผู้ใช้ส่งเมื่อผู้ใช้ติ๊กเลือกเองในเว็บเท่านั้น

## Options considered
**A. Runtime OpenThai** — ONNX (เลือก: เบา, เส้นทาง Edge จริง) vs NeMo (ใช้ตรวจ parity ใน engine-nemo)
**B. ตรวจความแม่นยำ** — ตรวจ scorer กับ hyps ของเขาก่อน (เลือก) vs ถอดเองเลย
**C. Whisper บน CPU** — faster-whisper int8 (เลือกโดยผู้ใช้: เร็วกว่าหลายเท่า, มี word timestamp) vs transformers ตามการ์ด (ใช้เป็นตัวตรวจ parity 200 คลิป)
**D. จัด service ใน Docker**
1. **web + engine แยกตาม runtime, สัญญา HTTP เดียวกัน** ✅ — แต่ละ runtime มี dependency ของตัวเอง (onnxruntime / torch+NeMo / CTranslate2) ไม่ชนกัน, จำกัด RAM/CPU ราย service ได้, benchmark กับเว็บเรียก engine ทางเดียวกัน · ข้อเสีย: มี HTTP hop (เล็กมากเทียบเวลาถอด) · cost: medium
2. image เดียวรวมทุกอย่าง — ง่ายกว่าแต่ image ใหญ่ ~10 GB, dependency ชน (numpy/torch), rebuild ช้า · cost: small แต่เสี่ยง
3. web native + Docker เฉพาะ engine หนัก — ผู้ใช้ไม่เลือก
**E. รูปแบบงานถอดเสียง**
1. **คิวงานใน process ของ web + SQLite + SSE** ✅ — ไม่ต้องมี Redis/Celery, งานยาวไม่ผูกกับหน้าเว็บ (ปิดแล้วกลับมาดูได้) · cost: small–medium
2. Redis + ARQ แบบ `lab-jp-en-th` — เกินจำเป็นสำหรับผู้ใช้คนเดียว
3. stream ในคำขอเดียว (Rev 4–6) — ใช้ไม่ได้แล้วเมื่อหนึ่งไฟล์มีหลายโมเดลและ Whisper Large ใช้เวลาเป็นชั่วโมง

## Chosen approach
ONNX สำหรับ OpenThai + ตรวจ scorer กับ hyps ก่อน + engine แยกตาม runtime ใน Compose + คิวงานใน web — ได้ทั้ง benchmark ที่เชื่อถือได้และเว็บหลายโมเดลโดยไม่เพิ่มโครงสร้างพื้นฐานเกินผู้ใช้คนเดียว

## สถาปัตยกรรม (Docker Compose)
```
เบราว์เซอร์ ──HTTP/SSE──▶ web (FastAPI + Jinja + SQLite + คิวงาน 1 worker)
                             │  ถอดรหัสเสียง (PyAV) → ตัดชิ้นตามช่วงเงียบ → ส่งทีละชิ้น
                             ├──▶ engine-onnx    : OpenThai Edge (onnxruntime)        :8001
                             ├──▶ engine-nemo    : Typhoon ASR Edge (+ OpenThai .nemo) :8002
                             ├──▶ engine-whisper : Typhoon Whisper Turbo/Large-v3/Isan :8003
                             └──▶ Typhoon API (cloud, adapter ใน web, ต้องมี TYPHOON_API_KEY)
bench (profile "bench") ──▶ engine-* ตัวเดียวกัน (ผ่าน HTTP)  → results/*.json
```
- **สัญญา engine เดียวกันทุกตัว:** `POST /transcribe` (WAV 16 kHz mono ≤ 300 s, `model`, `options`) → `{text, tokens|words: [[ข้อความ, start, end, ความมั่นใจ?]], model_seconds}` · `GET /health` · `GET /models`
- **web เป็นคนตัดชิ้นเสมอ** → progress ราย ชิ้น, ยกเลิกได้ที่ขอบชิ้น, timestamp ต่อกันด้วย offset ของชิ้น · ขนาดชิ้นตาม engine: OpenThai/Typhoon Edge ≤ 300 s (ค่าเริ่มต้น), Whisper ≤ 28 s (หน้าต่าง Whisper 30 s), Typhoon API ≤ 28 s (ไม่รู้เพดานของเขา — ปลอดภัยไว้ก่อน)
- **ทำทีละงานทั้งระบบ** (1 worker) → CPU ไม่แย่งกัน ความเร็วที่วัดเชื่อถือได้ · Typhoon API ยกเว้น: ส่งพร้อมกัน ≤ 4 ชิ้น, เคารพ 100 req/นาที, backoff เมื่อได้ 429
- **โหลดโมเดลแบบ lazy** ใน engine แล้วค้างไว้ (Whisper ทั้ง 3 int8 รวม ~3.5 GB RAM)
- **Ports:** เปิดออกนอกแค่ `web` ที่ `127.0.0.1:8100`; engine คุยกันในเครือข่ายภายในของ compose เท่านั้น
- **Volumes:**
  - `appdata` (named volume): `lab.db` + `audio/` — **ห้ามวาง SQLite บน bind mount ของไดรฟ์ Windows** (ล็อกไฟล์ผ่าน WSL2 ไม่น่าเชื่อถือ)
  - `hf-cache` (named): โมเดลจาก Hugging Face + โมเดล CTranslate2 ที่แปลงแล้ว
  - `datasets` (named): ชุดทดสอบ (อ่านเร็วกว่า bind mount มาก)
  - `./results` (bind): ผล benchmark JSON ให้เปิดดูจาก Windows ได้
  - คำสั่ง `run.ps1 backup` คัดลอก `appdata` ออกมาเป็นไฟล์ `.tar` บน H:
- **ทรัพยากร:** `.wslconfig` ให้ WSL2 ใช้ RAM 24 GB, 16 threads · `mem_limit` ราย service (web 2 GB, engine-onnx 2 GB, engine-nemo 6 GB, engine-whisper 8 GB)
- **Profiles:** ปกติ `docker compose up` = web + engine ทั้ง 3 · `--profile bench` เพิ่ม service `bench` · `--profile dev` เพิ่ม `tailwind --watch` + uvicorn `--reload` ผ่าน bind mount โค้ด
- **Secrets:** `.env` (ไม่เข้า git, มี `.env.example`) — `TYPHOON_API_KEY` ไม่บันทึกลง log/DB/HTML; ถ้าไม่มี key ตัวเลือก Typhoon API ในเว็บเป็นสีเทาพร้อมเหตุผล

## Steps

### Phase D — เอกสารโปรเจกต์ชุดเต็ม (ก่อนเขียนโค้ด, skill project-docs-prep, รูปแบบ `lab-jp-en-th`)
- `README.md`, `AGENTS.md` (คำสั่ง compose/test + hard constraints), `CLAUDE.md` (ชี้ไป AGENTS.md), `DESIGN.md` (token ธีม, ฟอนต์ไทย, กฎ component, ห้าม emoji ใน UI)
- `docs/01-project-overview.md` · `02-system-requirements.md` (FR/NFR, เพดาน 2 ชั่วโมง, โมเดลที่รองรับ) · `03-tech-stack-architecture.md` (compose, engine contract) · `04-system-modeling.md` (ERD, API, SSE events, sequence: อัปโหลด → คิว → engine → เทียบ) · `05-ux-ui-design.md` (หน้าจอ, flow, สถานะ, breakpoint)
- PLAN.md คงไว้เป็นบันทึกการตัดสินใจ

### Phase 0 — Setup + smoke test
1. `.wslconfig`, `.env.example`, `compose.yaml`, Dockerfile ราย service (base `python:3.12-slim`, ติดตั้งด้วย `uv`, pin เวอร์ชันทุก package + revision ของ HF repo)
2. ดาวน์โหลดโมเดลเข้า `hf-cache`: OpenThai (`onnx/*`, `benchmark/*`, `.nemo`), Typhoon ASR Edge, Whisper 3 ตัว → แปลง Whisper เป็น CTranslate2 int8 (`ct2-transformers-converter --quantization int8`) — **อ่าน `edge_onnx.py`, `transcribe.py`, และไฟล์ `.py`/pickle ที่มากับ repo ก่อนรัน** (`training_args.bin` ของ Whisper เป็น pickle → ไม่โหลด)
3. ทุก engine ถอด 1 ไฟล์ (wav 16k, mp3 44.1k stereo, wav 8k) ได้ข้อความไทย = ผ่าน · Typhoon API ถอด 1 คลิป FLEURS ได้
4. `edge_onnx.py speed` ใน container เทียบกับรัน native 1 ครั้ง → รู้ overhead ของ Docker/WSL2

### Phase 1 — Scorer + ตรวจกับตัวเลขต้นฉบับ
5. `prep_data.py`: manifest JSONL (`audio_filepath`, `text`, `id`, metadata) สำหรับ FLEURS th_th test (1,021), Typhoon Isan test (499), GigaSpeech2 th test (8,823), TVSpeech (570), gigaspeech2-typhoon (1,000), LOTUSDIS subset · *(dataset id ต้องค้นยืนยันตอนลงมือ)*
6. `score.py`: NFC + normalization แบบ leaderboard (ตัวเลขเป็นคำอ่าน, ขยาย ๆ, ตัดวรรคตอน/ช่องว่าง, lowercase) → CER pooled + per-clip + 95% CI bootstrap 2,000 ครั้ง · และโหมด scorer แบบ Typhoon (mean per-clip, cap 100%)
7. คิดคะแนน `benchmark/hyps/fleurs.jsonl` ของ iApp → ต้องได้ **7.21 ± 0.1** ก่อนไปต่อ

### Phase 2 — ความแม่นยำ (เมทริกซ์โมเดล)
8. รันทุกชุด × ทุก config ผ่าน `bench`:
   | โมเดล | config |
   |---|---|
   | OpenThai Edge | ONNX TDT/CTC × fp32/int8 · NeMo TDT (parity) |
   | Typhoon ASR Edge | NeMo TDT / CTC |
   | Typhoon Whisper Turbo | faster-whisper int8 (+ transformers fp32 200 คลิป เพื่อ parity) |
   | Typhoon Whisper Large-v3 | faster-whisper int8 (subset ชุดใหญ่) (+ parity 200 คลิป) |
   | Typhoon Isan Whisper | faster-whisper int8 — ชุด Isan เป็นหลัก + FLEURS เพื่อดูภาษากลาง |
   | Typhoon API | FLEURS + Isan + TVSpeech เท่านั้น (ข้อมูลสาธารณะ) |
9. ตรวจ: OpenThai TDT fp32 ≈ hyps ของ iApp (CER ต่าง < 0.2) · Typhoon ASR Edge ที่เรารัน ≈ 7.38 TVSpeech / 6.63 gigaspeech2-typhoon (scorer แบบ Typhoon, ห่างไม่เกิน 0.5)
10. `myset`: งานในประวัติที่ "ตรวจครบแล้ว" → ตัดตามเวลาประโยคของเฉลย → เข้า benchmark (ไม่ส่งเข้า Typhoon API เว้นแต่ผู้ใช้สั่ง `--allow-cloud`)
11. Robustness: noise SNR 20/10/5/0 dB, 8 kHz, MP3 64 kbps, speed 0.9×/1.1×, คลิป < 1 s, เงียบล้วน, ไทยปนอังกฤษ

### Phase 2b — Benchmark ภาษาไทยเชิงลึก (`analyze.py`)
ใช้ผล decode จาก Phase 2 ทั้งหมด (ไม่รันโมเดลซ้ำ) · ทุกตัวเลขมี 95% CI · ทุกโมเดลผ่าน scorer และคลิปชุดเดียวกัน · เทียบคู่แบบ paired bootstrap (OpenThai vs แต่ละตัว)

**ก. ตัวชี้วัด**
| ตัวชี้วัด | วิธี | ทำไมสำคัญกับภาษาไทย |
|---|---|---|
| CER | หลัก, normalization + NFC | ไทยไม่มีเว้นวรรคคำ จึงเสถียรที่สุด |
| WER | ตัดคำ `pythainlp` newmm ทั้งสองฝั่ง | เทียบงานที่รายงาน WER — ระบุตัวตัดคำเสมอ |
| SyER | `pythainlp` syllable tokenize | ใกล้สิ่งที่หูได้ยิน |
| S / D / I | ตัวแทน / ตัวหาย / ตัวเกิน | OpenThai อ้างว่า "ทิ้งคำสั้นตอนพูดเร็ว"; Whisper ขึ้นชื่อเรื่อง "แต่งเพิ่ม" (hallucination) → ดู I บนเสียงเงียบ |
| คลิปว่าง / พูดเกิน / พูดซ้ำวน | % ว่าง, ตัวอักษรบนเสียงเงียบ, n-gram ซ้ำ ≥ 3 รอบ | จุดอ่อนต่างกันระหว่าง transducer กับ Whisper |

**ข. หมวดข้อผิดของอักขระไทย** (จาก alignment ระดับตัวอักษร)
- วรรณยุกต์ ่ ้ ๊ ๋ · สระบน/ล่าง ิ ี ึ ื ุ ู ั ็ · สระหน้า เ แ โ ใ ไ · ะ า ำ · ตัวสะกด · การันต์ ์ · ๆ ฯ
- **CER แบบตัดวรรณยุกต์ vs ปกติ** → สัดส่วนความผิดที่มาจากวรรณยุกต์
- ตาราง confusion อันดับต้น (ตัวอักษร/คำ) เช่น ค↔ข, ์ หาย, ไ↔ใ, คำพ้องเสียง

**ค. หมวดเนื้อหา:** ตัวเลข/วันที่/เงิน · คำอังกฤษปน (สะกดอังกฤษถูกไหม หรือเขียนเป็นอักษรไทย) · ชื่อเฉพาะ (ถ้ามี tag) · ประโยคสั้น < 2 s / ยาว > 20 s
**ง. หมวดสภาพเสียง/ผู้พูด:** อ่าน vs พูดธรรมชาติ/ทีวี · อีสาน (OpenThai vs Typhoon Isan Whisper) · ไมค์ใกล้/ไกล · เพศ (FLEURS) · ความเร็วพูด 3 ช่วง · เสียงดัดแปลงจาก Phase 2 ข้อ 11
**จ. ความคุ้ม:** กราฟ CER vs ความเร็ว (x-realtime) vs RAM ทุกโมเดล — ตอบว่า "แลกความแม่นเท่าไรกับความเร็วเท่าไร"
**ฉ. ผลลัพธ์:** `results/thai_analysis.json`, ส่วนใน REPORT.md, หน้า Benchmark, **คลัง 20 คลิปที่ผิดมากสุดต่อโมเดล** (ฟังได้, ไฮไลต์จุดผิด)

### Phase 3 — ข้อจำกัดความยาวไฟล์ + ความแม่นของ timestamp
12. `long_audio.py`: ต่อคลิป FLEURS เป็น 30 s / 1 / 5 / 15 / 30 / 60 / 120 นาที (รู้ขอบคลิปจริง)
13. OpenThai: ไม่ตัด (หาจุดที่ RAM/CER พัง) vs ตัดตามช่วงเงียบ 28/60/120/300 s · โมเดลอื่น: ใช้ขนาดชิ้นมาตรฐานของ engine
14. Timestamp: |เวลาเริ่มประโยคที่ทำนาย − ขอบจริง| median/p90 ต่อโมเดล · เป้า OpenThai median < 0.3 s · หา offset คงที่ไว้ชดเชย
15. สรุปความยาวสูงสุดที่ส่งตรงได้, ขนาดชิ้นที่แนะนำ, เวลาที่ต้องใช้กับไฟล์ 2 ชั่วโมงของแต่ละโมเดล

### Phase 4 — ความเร็ว
16. x-realtime, median/p90 ต่อคลิป, peak RAM: OpenThai ONNX threads 1/4/8/16 × TDT/CTC × fp32/int8 · Typhoon ASR Edge NeMo 8 threads · Whisper int8 threads 8/16 (beam 1 และ 5)
17. Docker vs native (OpenThai ONNX) เพื่อบอก overhead
18. OpenThai NeMo vs ONNX (parity ข้อความ + ความเร็ว) — Typhoon ASR Edge เทียบความเร็วกับ OpenThai แบบ NeMo เท่านั้น (runtime เดียวกัน)
19. Typhoon API: เวลา round-trip ต่อชิ้น (รายงานแยก ไม่นับเป็นความเร็วของโมเดล)

### Phase 5 — รายงาน
20. `REPORT.md`: ตอบ 5 คำถามใน Goal, ตาราง "อ้าง vs วัดได้", เมทริกซ์โมเดล, คำแนะนำ (โมเดลไหนเหมาะงานแบบไหน, config ที่แนะนำ), ข้อจำกัด/license ของแต่ละโมเดล
21. ทุก phase เขียน `results/*.json` รูปแบบเดียว → REPORT.md + หน้า Benchmark

### Phase 6 — Web
22. **6a หน้า "ถอดเสียง" (`/`)**
    - อัปโหลด (เลือกไฟล์ + ลากวาง: wav, mp3, m4a, aac, flac, ogg, opus, webm, mp4/mkv ที่มีเสียง) หรืออัดจากไมค์ · ≤ 2 ชั่วโมง (เตือนในเบราว์เซอร์ก่อนส่ง + server ตรวจซ้ำ) · progress อัปโหลด
    - **เลือกโมเดล (ติ๊กได้หลายตัว):** แต่ละตัวแสดง ขนาด, **เวลาที่คาดว่าจะใช้กับไฟล์นี้** (จาก x-realtime ที่วัดใน Phase 4), ป้าย "ส่งเสียงออกนอกเครื่อง" สำหรับ Typhoon API, ป้าย "สำหรับภาษาอีสาน" สำหรับ Isan Whisper · ตัวเลือกขั้นสูงพับไว้ (head TDT/CTC, fp32/int8, ขนาดชิ้น, beam)
    - กดเริ่ม → สร้าง recording + งานต่อโมเดลเข้าคิว → แสดงรายการงานพร้อม progress (ชิ้นที่เสร็จ/ทั้งหมด, เวลาที่เหลือ) ผ่าน SSE, ยกเลิกรายงานได้, **ปิดหน้าแล้วกลับมาดูได้**
    - เสร็จแต่ละโมเดล → แสดงข้อความ + ตัวเลข (เวลาโมเดล, เวลารวม, x-realtime) + ปุ่มเปิดหน้าดูข้อความ / หน้าเทียบ
23. **6b หน้า "Benchmark" (`/benchmark`)** — ตาราง CER อ้าง vs วัดได้ + CI, เมทริกซ์โมเดล × ชุดข้อมูล, หมวดข้อผิดภาษาไทย, กราฟ CER vs ความเร็ว vs RAM, ความยาวไฟล์ vs เวลา/RAM, คลังคลิปที่ผิดมากสุด, ข้อมูลเครื่อง/เวอร์ชัน
24. **6c Timestamp ราย engine**
    | engine | รายประโยค | รายคำ | วิธี |
    |---|---|---|---|
    | OpenThai (ONNX) | ✓ | ✓ | `asr.py` ใช้ frontend/sessions ของ `EdgeASR` + greedy loop ของเราที่จด frame (คัดลอก ~40 บรรทัด, `ponytail:` comment) · เวลา = offset ชิ้น + frame × 0.08 s · ข้อความต้องตรง `EdgeASR.transcribe` ทุกตัวอักษร |
    | Typhoon ASR Edge (NeMo) | ✓ | ✓ | `transcribe(..., timestamps=True)` ของ NeMo — **ใช้ระดับ `char`/token ไม่ใช่ `word`** (word ของ NeMo ตัดที่ช่องว่าง = วลียาวสำหรับไทย; ยืนยันจากการรันจริง 2026-12-16) แล้วตัดคำด้วย pythainlp |
    | Whisper (faster-whisper) | ✓ | ✓ | `word_timestamps=True` (Whisper แยกไทยเป็นหน่วย token ตาม unicode) |
    | Typhoon API | ✓ (ระดับชิ้น ≤ 28 s) | ✗ | API คืนแค่ `text` → เวลาจากขอบชิ้นที่เราตัดเอง |
    - รวมเป็นรูปแบบเดียว: token/คำพร้อมเวลา → ตัดคำด้วย `pythainlp` → ประโยคใหม่เมื่อเงียบ ≥ 0.5 s หรือยาว > 15 s หรือขอบชิ้น · ความมั่นใจรายคำเท่าที่ engine ให้ได้ (OpenThai/NeMo จาก softmax, Whisper จาก word probability)
    - Export: SRT, WebVTT, TXT (มี/ไม่มีเวลา), JSON — เลือกโมเดลหรือเฉลย
25. **6d หน้า "ประวัติ" (`/recordings`)** — ตาราง recording (ชื่อ, ความยาว, วันที่ไทย พ.ศ. ผ่าน `Intl.DateTimeFormat("th-TH")`, โมเดลที่ถอดแล้ว + สถานะ, มีเฉลยไหม, CER ต่อโมเดลถ้ามีเฉลย), ค้นชื่อ/ข้อความ, ลบ (dialog ยืนยัน), พื้นที่ดิสก์รวม, ปุ่ม "ถอดเพิ่มด้วยโมเดลอื่น" (ไม่ต้องอัปโหลดใหม่)
26. **6e หน้า "ดูข้อความ" (`/recordings/{id}`)** — แท็บเลือกแทร็ก: แต่ละโมเดล | เฉลย · เครื่องเล่น + ข้อความรายประโยค + เวลา, ไฮไลต์ตามเสียง, คลิกคำ/เวลาเพื่อกระโดด, ค้นหา, แก้ไข (สร้าง/แก้เฉลย), ติ๊ก "ตรวจครบแล้ว", export
27. **6f หน้า "เทียบ" (`/recordings/{id}/compare`)** — เลือก 2 แทร็ก (โมเดล A vs B หรือ โมเดล vs เฉลย) แสดงสองคอลัมน์จัดแนวตามเวลา (ใช้ประโยคของแทร็กซ้ายเป็นหน้าต่างเวลา คำของแทร็กขวาวางตามเวลา; Typhoon API วางตามชิ้น) · ไฮไลต์ตัวที่ต่างแบบพิสูจน์อักษร · ปุ่ม "ข้ามไปจุดที่ต่างถัดไป" · CER ของแต่ละแทร็กเทียบเฉลยที่หัวหน้า (ถ้ามีเฉลย)

## Tech stack
| ชั้น | ใช้ | เหตุผล |
|---|---|---|
| Container | **Docker Compose** (Docker Desktop + WSL2), image `python:3.12-slim` + `uv`, multi-stage | แยก dependency ราย runtime, รันซ้ำได้ทุกเครื่อง, แก้ปัญหา NeMo บน Windows |
| Web | `fastapi` + `uvicorn` + `python-multipart` + `jinja2` | `/docs` อัตโนมัติ, validate ด้วย type, SSE ด้วย `StreamingResponse` |
| คิวงาน | thread worker 1 ตัวใน web + ตาราง `jobs` ใน SQLite | ไม่ต้องมี Redis/Celery; งานค้างตอน restart → ตั้งเป็น `queued` ใหม่ตอนเริ่ม |
| ความคืบหน้า | **SSE** (`EventSource` ของเบราว์เซอร์) | ทางเดียว server→browser พอ, reconnect เอง |
| ถอดรหัส/แปลงเสียง | `av` (PyAV, ffmpeg ในตัว) | อ่านทุกฟอร์แมต, resample 16 kHz, encode Opus |
| engine-onnx | `onnxruntime` + `sentencepiece` + `numpy` + `EdgeASR`/`asr.py` | ตรงกับที่ iApp วัด |
| engine-nemo | `torch` CPU + `nemo_toolkit[asr]` (pin ตาม model card OpenThai: torch 2.13 + NeMo commit `cf724ac`) | รัน Typhoon ASR Edge และ OpenThai `.nemo` |
| engine-whisper | `faster-whisper` (CTranslate2 int8) · `transformers` ใน profile bench สำหรับ parity เท่านั้น | เร็วบน CPU, word timestamp ในตัว |
| Typhoon API | `httpx` เรียก `POST /v1/audio/transcriptions` แบบ OpenAI-compatible | ไม่ต้องลง SDK `openai` ทั้งก้อน |
| ประเมินผล | `jiwer`, `pythainlp`, `datasets`, `numpy` (bootstrap) | มาตรฐาน, รองรับไทย |
| วัดทรัพยากร | `psutil` ใน engine + `docker stats` | peak RAM ราย service |
| DB | SQLite (`sqlite3` stdlib, WAL, `foreign_keys=ON`, `PRAGMA user_version`) | ไฟล์เดียวใน named volume |
| CSS / UI | Tailwind v4 standalone CLI (build ใน Dockerfile, ตรวจ checksum) + **Basecoat** (vendored, pin, `hunvreus/basecoat` MIT) | หน้าตา shadcn ไม่ต้องมี Node |
| Icons / กราฟ | Lucide SVG (เฉพาะที่ใช้) · Chart.js (vendored) | เบา, offline |
| เครื่องเล่น | `<audio>` + canvas waveform + Web Audio | ไม่ต้องมี library |
| ฟอนต์ | IBM Plex Sans Thai + IBM Plex Mono (self-host), `tabular-nums` | อ่านไทยง่าย, ตัวเลขไม่กระโดด |
| ทดสอบ | assert self-check ใน `score.py`/`analyze.py`/`asr.py` · `test_api.py` (TestClient + engine ปลอม) · `compose run bench smoke` · ตรวจในเบราว์เซอร์ | พอสำหรับ lab |

**ตั้งใจไม่ใช้:** Node/npm/React, Redis/Celery/ARQ, Nginx (เว็บเปิดแค่ localhost), ORM/Alembic, SQLite FTS5 (ตัดคำไทยไม่ได้ → `LIKE`), GPU/CUDA image, iApp cloud API, SDK `openai`, keyword boosting ของ Typhoon ASR Edge (นอกขอบเขต), Kubernetes

## ทิศทางการออกแบบ (ui-design-engineering — Shape)
- **ผู้ใช้/งาน:** ผู้ทดสอบโมเดลคนเดียว ใช้บ่อย → เปิดมาเข้าหน้าถอดเสียงทันที ไม่มี landing page
- **โทน:** เครื่องมือวัดในห้องแล็บ — เรียบ, ธีม neutral ของ shadcn (zinc), accent สีเดียว · **สีประจำโมเดล** ชุดเล็กที่ผ่านเกณฑ์ตาบอดสี ใช้กับกราฟ/ป้ายเท่านั้น และมีชื่อกำกับเสมอ (ไม่พึ่งสีอย่างเดียว)
- **Signature:** waveform ที่มีเส้นแบ่งจุดตัดชิ้น + ข้อความของแต่ละชิ้นเรียงตรงกัน · ไฮไลต์ความต่างแบบเครื่องหมายพิสูจน์อักษร (ตัวแทน/ตัวหาย/ตัวเกิน ใช้ทั้งสีและขีดเส้น)
- **เมนูบน:** `ถอดเสียง | ประวัติ | Benchmark` + ลิงก์ `API docs`
- **หน้าดูข้อความ / หน้าเทียบ — "อ่านง่าย ไม่ลายตา"**
  - คอลัมน์เดียวกว้าง ≤ ~42em (หน้าเทียบ 2 คอลัมน์ แต่ละคอลัมน์ ≥ 28em; จอแคบสลับเป็นแท็บ) · เวลาอยู่ซ้าย mono สีจาง คลิกได้ · ใช้ช่องว่างแยกประโยค ไม่ใช้การ์ด/เส้นต่อประโยค
  - ข้อความ 18 px (S/M/L จำใน `localStorage`), `line-height` 1.8–1.9, `lang="th"`, ห้าม `word-break: break-all`, **ไม่แทรกช่องว่างระหว่างคำไทย**
  - พื้นไม่ขาวจัด/ดำสนิท, ข้อความหลักคอนทราสต์ ≥ 7:1, รอง ≥ 4.5:1 · ประโยคที่เล่น = พื้นอ่อน 1 ระดับ, คำที่เล่น = ขีดเส้นใต้ (ไม่กระพริบสี)
  - เครื่องเล่นติดล่าง: เล่น/หยุด, ±5 s, ความเร็ว 0.75–2×, เวลา, waveform เล็ก · คีย์ลัด Space, J/L, ↑/↓ (บอกใน tooltip)
  - เลื่อนตามเสียง (หยุดเมื่อผู้ใช้เลื่อนเอง + ปุ่มกลับ), `prefers-reduced-motion` → กระโดดแทนเลื่อนนุ่ม
  - ค้นหาในหน้า + `<mark>` · แก้ไขในที่ (Ctrl+Enter / Esc) · ป้าย "แก้แล้ว" · คำไม่มั่นใจ: ปิดเป็นค่าเริ่มต้น เปิดแล้วเป็นเส้นประจาง + ปุ่มไปคำถัดไป
  - มือถือ: เวลาอยู่บรรทัดบนของประโยค, เครื่องเล่นติดล่าง, ปุ่มแตะ ≥ 44 px
- **สถานะ:** ว่าง (ไม่มีไฟล์/ประวัติ/ค้นไม่เจอ/ยังไม่มีผล benchmark), อัปโหลด, อยู่ในคิว (ลำดับที่), กำลังถอด (ชิ้น x/y + เวลาที่เหลือ + ยกเลิก), เสร็จ, ข้อความว่าง, error (ไฟล์เสีย/ยาวเกิน/ไมค์ถูกปฏิเสธ/engine ล่ม/Typhoon API ไม่มี key หรือติด rate limit), engine ยังโหลดโมเดลอยู่
- **หลีกเลี่ยง:** gradient ม่วง, glow, emoji, การ์ดซ้อนการ์ด, hero, animation วนไม่หยุด, uppercase ห่างๆ · ผ่าน anti-slop gate ก่อนส่งมอบ

## API (web)
| Method | Path | ทำอะไร |
|---|---|---|
| `POST` | `/api/recordings` | multipart `file`, `title?`, `models[]` (+ options ราย model) → ตรวจ/แปลงเสียง → สร้าง recording + jobs → **202** `{recording_id, job_ids}` |
| `POST` | `/api/recordings/{id}/jobs` | ถอดเพิ่มด้วยโมเดลอื่นจากเสียงที่เก็บไว้ |
| `GET` | `/api/jobs/{id}` · `/api/jobs/{id}/events` | สถานะ · SSE: `queued` (ลำดับ) → `progress` (ชิ้น, segment ใหม่) → `done` / `error` / `cancelled` |
| `DELETE` | `/api/jobs/{id}` | ยกเลิก (หยุดที่ขอบชิ้น, ลบ transcript ที่ไม่ครบ) |
| `GET` | `/api/recordings` | รายการ (`q`, `limit`, `offset`) |
| `GET` | `/api/recordings/{id}` | recording + transcripts ทุกโมเดล + เฉลย |
| `PATCH` | `/api/recordings/{id}` | ชื่อ, `reviewed` (คำนวณ CER ทุกโมเดลใหม่) |
| `PUT` | `/api/recordings/{id}/reference/{idx}` | แก้ประโยคเฉลย (ครั้งแรกคัดลอกจากแทร็กที่เลือกเป็นจุดเริ่ม) |
| `DELETE` | `/api/recordings/{id}` | ลบทั้งหมด + ไฟล์เสียง |
| `GET` | `/api/recordings/{id}/audio` | Opus รองรับ HTTP Range (206) |
| `GET` | `/api/transcripts/{id}/export` | `format=srt\|vtt\|txt\|json`, `timestamps=bool` (เฉลย: `/api/recordings/{id}/reference/export`) |
| `GET` | `/api/models` | โมเดลที่ใช้ได้ + สถานะ engine + x-realtime ที่วัดไว้ (ใช้ประเมินเวลา) |
| `GET` | `/api/results` · `/api/info` | ผล benchmark · ข้อมูลเครื่อง/เวอร์ชัน/พื้นที่ดิสก์ |
| `GET` | `/`, `/recordings`, `/recordings/{id}`, `/recordings/{id}/compare`, `/benchmark` | หน้าเว็บ |
| `GET` | `/docs`, `/redoc` | เอกสาร API |

**ข้อจำกัดไฟล์ (ตัวจริงคือความยาว 2 ชั่วโมง):** ขนาด ≤ 2.5 GB (413) → PyAV อ่าน duration จาก container เกิน 7,200 s → 413 ทันที → ถอดรหัสจริงนับ sample ซ้ำ (เกินก็หยุด) → ไม่ใช่เสียง/ไม่มี audio stream → 400 · ค่าคงที่ `MAX_SECONDS = 7200`, `MAX_BYTES` บนหัว `app.py` · พารามิเตอร์ผิด → 422 อัตโนมัติ · หน่วยความจำ: เสียง 2 ชั่วโมง 16 kHz float32 ≈ 460 MB

## ข้อมูลใน SQLite (`store.py`)
```sql
recordings(id TEXT PK, title, source_name, audio_path, duration_s REAL,
           reviewed INT DEFAULT 0, created_at TEXT)          -- เวลาเก็บ ISO UTC แสดงเป็นเวลาไทย
transcripts(id TEXT PK, recording_id REFERENCES recordings ON DELETE CASCADE,
            model TEXT, options_json TEXT, model_version TEXT,
            elapsed_model_s REAL, elapsed_total_s REAL, cer REAL NULL, created_at TEXT)
segments(transcript_id REFERENCES transcripts ON DELETE CASCADE, idx INT,
         start_s REAL, end_s REAL, text TEXT, words_json TEXT,  -- [[คำ, start, end, ความมั่นใจ|null], ...]
         PRIMARY KEY (transcript_id, idx))
reference_segments(recording_id REFERENCES recordings ON DELETE CASCADE, idx INT,
         start_s REAL, end_s REAL, text TEXT, base_transcript_id TEXT, edited INT,
         PRIMARY KEY (recording_id, idx))
jobs(id TEXT PK, recording_id, model, options_json, status TEXT,  -- queued|running|done|error|cancelled
     pieces_done INT, pieces_total INT, error TEXT, transcript_id TEXT NULL, created_at, updated_at)
```
- เขียน transcript + segments ใน transaction เดียวตอนงานเสร็จ · ข้อความเก็บเป็น NFC
- CER ต่อโมเดลคิดเมื่อมีเฉลยที่ "ตรวจครบแล้ว" (ผ่าน normalization เดียวกับ benchmark)

## โครงไฟล์
```
lab-openthai-asr/
  PLAN.md  REPORT.md  README.md  AGENTS.md  CLAUDE.md  DESIGN.md  docs/01–05
  compose.yaml  .env.example  .wslconfig.example  run.ps1   # up | dev | bench <ชื่อ> | backup | logs
  web/
    Dockerfile  pyproject.toml
    app.py  store.py  jobs.py  audio.py  engines.py   # engines.py = client ของ engine + adapter Typhoon API
    templates/  base transcribe recordings viewer compare benchmark _icons
    static/  css/input.css  js/{transcribe,viewer,compare,benchmark}.js  vendor/{basecoat,chart,fonts}
  engines/
    common.py                      # สัญญา HTTP เดียวกัน (FastAPI เล็กๆ) — copy เข้าแต่ละ image
    onnx/    Dockerfile  server.py  asr.py
    nemo/    Dockerfile  server.py
    whisper/ Dockerfile  server.py  convert.py
  bench/
    Dockerfile  prep_data.py  run_matrix.py  score.py  analyze.py  long_audio.py  parity_whisper.py
  tests/  test_api.py
  results/                         # bind mount: JSON ผล benchmark
```

## Risks / edge cases
**ความถูกต้องของการวัด**
- Normalization ไม่ตรง → กันด้วยข้อ 7 · Dataset id/ชื่อไฟล์ไม่ตรงกับ hyps → ยังคิด pooled CER ได้ · บางชุด (GigaSpeech2) อาจ gated / จำกัดเชิงพาณิชย์
- **faster-whisper int8 ≠ transformers fp32** → parity 200 คลิป ต่างได้ไม่เกิน 0.3 CER ไม่งั้นรายงานทั้งสองค่า
- **ตัวเลขใน Docker ≠ native** (WSL2 VM) → วัด overhead ข้อ 17 และระบุใน REPORT
- **การตัดชิ้นของเรา ≠ วิธีของแต่ละเจ้า** (Whisper ปกติใช้หน้าต่าง 30 s ของตัวเอง) → รายงานด้วยว่า Whisper แบบ long-form ของ faster-whisper เองได้ CER เท่าไรบนไฟล์ยาว 1 ชุด
- **Typhoon API**: ไม่ระบุเพดานขนาด/ความยาว, ไม่มี timestamp, beta "as-is", **เก็บ usage data** → ใช้กับข้อมูลสาธารณะใน benchmark, ไฟล์ผู้ใช้ต้องติ๊กเอง + ป้ายเตือน · ผลอาจเปลี่ยนตามเวลา (โมเดลฝั่งเขาอัปเดตได้) → บันทึกวันที่รัน
- Typhoon Isan Whisper เป็นฐาน medium ไม่ใช่ large → อย่าสรุปว่า "Whisper ใหญ่ทำอีสานได้แค่นี้"
- ตัวเลขที่การ์ด Whisper ให้เป็นภาพกราฟ ไม่มีตัวเลขข้อความ → ใช้ตัวเลขที่เราวัดเอง

**Docker / ระบบ**
- **SQLite บน bind mount ของ Windows** ล็อกไม่น่าเชื่อถือ → named volume + คำสั่ง backup
- Image ใหญ่ (NeMo+torch ~8–10 GB) อยู่ใน disk ของ Docker Desktop (ปกติไดรฟ์ C:) → ตรวจพื้นที่ C: ก่อน build หรือย้าย disk image ไป H:
- Docker Desktop ให้ RAM WSL2 ค่าเริ่มต้นครึ่งหนึ่ง (16 GB) → ตั้ง `.wslconfig` 24 GB
- NeMo pin ที่ git commit ต้องการ build tools (Cython) → ทำใน build stage, cache layer
- Engine โหลดโมเดลช้าครั้งแรก (Whisper Large ~10–30 s) → `/health` บอกสถานะ "กำลังโหลด" ให้เว็บแสดง
- Engine ล่มกลางงาน → job เป็น `error` พร้อมข้อความ, compose `restart: unless-stopped`
- งานค้างตอน web restart → เริ่มใหม่ตั้งแต่ชิ้นแรก (ไม่ทำ resume — `ponytail:` เพิ่มเมื่อไฟล์ยาวถี่)
- โค้ดจาก HF (`edge_onnx.py`, `transcribe.py`) อ่านก่อนรัน · ไม่โหลด `training_args.bin` (pickle)

**Timestamp / ภาษาไทย**
- OpenThai timestamp ยังไม่มีใครตรวจ → วัดใน Phase 3, ค่าชดเชย `TIME_OFFSET_S` ราย engine (ปุ่มปรับเทียบที่ตั้งใจเหลือไว้)
- คัดลอก decode loop ของ iApp → pin revision + assert ข้อความตรงกันบน 100 คลิป
- Whisper word timestamp ภาษาไทยมาจาก cross-attention ซึ่งคลาดได้มากกว่า transducer → วัดแยกต่อโมเดลในข้อ 14
- คำไทยกับ token ไม่ตรงขอบ → เวลาใช้ token ของตัวอักษรแรก
- ฟอนต์ไทยโดน line-height แน่นตัด → ≥ 1.8 ในหน้าข้อความ
- ฉบับแก้ที่ผู้ใช้พิมพ์มีวรรคตอน/เลขอารบิก → normalization เดียวกันก่อนคิด CER

**เว็บ**
- ไฟล์ไมค์ webm/opus (Chrome) หรือ mp4/aac (Safari) → PyAV · ไมค์ใช้ได้แค่ `localhost`
- 2 ชั่วโมงด้วย Whisper Large บน CPU อาจใช้หลายชั่วโมง → แสดงเวลาที่คาดก่อนกดเริ่ม, งานอยู่ในคิวแม้ปิดหน้า
- Opus ใน Safari รุ่นเก่า → ถ้าต้องรองรับเปลี่ยนเป็น AAC · กระโดดในไฟล์ยาวต้องได้ 206 Range
- Waveform ไฟล์ยาว → server ส่ง peak envelope ที่ย่อแล้ว (ไม่ decode ทั้งไฟล์ในเบราว์เซอร์)
- หน้าเทียบไฟล์ 2 ชั่วโมงมี ~500+ ประโยค → render ทีละช่วงตามการเลื่อน (content-visibility) ไม่ใช่ทั้งหมดทีเดียว
- ดิสก์โต ~15 MB/ชั่วโมงเสียง → แสดงพื้นที่ใช้, ลบเอง

## Verification
- Phase 0: ทุก engine + Typhoon API ถอดไฟล์ตัวอย่างได้ข้อความไทยที่อ่านรู้เรื่อง; `docker compose up` ครั้งเดียวขึ้นครบ, `/health` ทุก engine เป็น ready
- `score.py` self-check (ตัวเลข→คำ, ๆ, วรรคตอน, NFC, CER สตริงที่รู้ค่า) · hyps ของ iApp บน FLEURS ได้ 7.21 ± 0.1
- OpenThai TDT fp32 ที่รันเอง ≈ hyps (ต่าง < 0.2) · Typhoon ASR Edge ≈ ตัวเลขที่เผยแพร่ (ต่าง ≤ 0.5) · faster-whisper vs transformers ต่าง ≤ 0.3
- `analyze.py` self-check (ตัวอย่างที่รู้หมวด เช่น ่ หาย → วรรณยุกต์) · ผลรวม S/D/I = จำนวน edit · ทุกโมเดลใช้คลิปชุดเดียวกันทุกคลิป
- Timestamp: `asr.py` = `EdgeASR.transcribe` ทุกตัวอักษร (100 คลิป, TDT/CTC) · median error OpenThai < 0.3 s · SRT/VTT เปิดใน VLC ตรงเสียง
- `test_api.py` (engine ปลอม): 202 + jobs ถูกสร้าง, SSE ส่ง progress→done, ยกเลิกแล้วไม่มี transcript ค้าง, ไฟล์ไม่ใช่เสียง → 400, 2:00:10 → 413, 1:59:50 ผ่าน, `models=xyz` → 422, ไม่มี `TYPHOON_API_KEY` → ตัวเลือกปิดพร้อมเหตุผล, key ไม่โผล่ใน log/response
- ประวัติ: อัปโหลดครั้งเดียวถอด 3 โมเดล → เห็นครบในประวัติ · ถอดเพิ่มไม่ต้องอัปโหลดใหม่ · แก้เฉลย + ตรวจครบ → CER ทุกโมเดล · ลบแล้วเสียงหายจาก volume · restart web แล้วงานในคิวยังอยู่
- UI (ไฟล์ 1 ชั่วโมงจริง, 1440 px และ 390 px, light/dark): เลื่อนลื่น, ไฮไลต์ตรงเสียง, กระโดดได้ (Network 206), วรรณยุกต์ไม่ถูกตัด, ไม่มีช่องว่างแปลกระหว่างคำไทย, หน้าเทียบจัดแนวตามเวลาถูก, keyboard ครบ, คอนทราสต์ผ่าน, ไม่มี console error, ผ่าน anti-slop gate
- หน้า Benchmark แสดงตัวเลขเดียวกับ REPORT.md · ทุกตัวเลขใน REPORT รันซ้ำได้จาก `run.ps1 bench`

## แหล่งอ้างอิง
- OpenThai2.1-ASR-Edge: https://huggingface.co/iapp/OpenThai2.1-ASR-Edge-20261205
- Typhoon ASR Edge: https://huggingface.co/typhoon-ai/typhoon-asr-edge · paper https://arxiv.org/abs/2611.39339
- Typhoon Whisper Turbo: https://huggingface.co/typhoon-ai/typhoon-whisper-turbo
- Typhoon Whisper Large-v3: https://huggingface.co/typhoon-ai/typhoon-whisper-large-v3
- Typhoon Isan Whisper: https://huggingface.co/typhoon-ai/typhoon-isan-asr-whisper
- Typhoon API: https://docs.opentyphoon.ai/en/api-reference/ · https://docs.opentyphoon.ai/en/asr/ · https://docs.opentyphoon.ai/en/rate-limits/ · https://docs.opentyphoon.ai/en/faq/
- Typhoon ASR Real-time paper: https://arxiv.org/html/2601.13044v1
- VISAI OpenSpeech: https://arxiv.org/pdf/2611.41102 · Paxa PoopeyASR: https://arxiv.org/pdf/2612.05198 · yesdoo-TH: https://huggingface.co/yesdoo/yesdoo-TH
- Basecoat: https://github.com/hunvreus/basecoat · Tailwind standalone CLI: https://tailwindcss.com/blog/standalone-cli
