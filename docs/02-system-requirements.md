# System Requirements — lab-openthai-asr

## Functional Requirements

### FR-A อัปโหลดและเสียง
- **FR-A1** รับไฟล์เสียง/วิดีโอทุกฟอร์แมตที่ PyAV อ่านได้ (wav, mp3, m4a, aac, flac, ogg, opus, webm, mp4, mkv ที่มีเสียง) ผ่านปุ่มเลือกไฟล์และลากวาง
- **FR-A2** อัดเสียงจากไมค์ในเบราว์เซอร์ (`MediaRecorder`) — ใช้ได้เมื่อเปิดผ่าน `localhost`
- **FR-A3** ความยาวเสียงสูงสุด **2 ชั่วโมง (7,200 s)**, ขนาดไฟล์สูงสุด 2.5 GB: เบราว์เซอร์เตือนก่อนส่ง; server ตรวจ duration จาก container → เกินตอบ 413 ก่อนถอดรหัส; ถอดรหัสจริงแล้วนับ sample ซ้ำ; ไม่ใช่เสียง/ไม่มี audio stream → 400
- **FR-A4** แปลงเป็นสำเนา Opus 32 kbps mono เก็บใน volume (ไฟล์ต้นฉบับลบหลังแปลงสำเร็จ); เสิร์ฟด้วย HTTP Range (206)
- **FR-A5** แสดง progress ระหว่างอัปโหลด แยกจาก progress การถอด

### FR-B โมเดลและงานถอดเสียง
- **FR-B1** ผู้ใช้ติ๊กได้หลายโมเดลต่อไฟล์: OpenThai Edge, Typhoon ASR Edge, Typhoon Whisper Turbo, Typhoon Whisper Large-v3, Typhoon Isan Whisper, Typhoon API (`typhoon-asr-realtime`)
- **FR-B2** แต่ละโมเดล = หนึ่ง job ในคิว ทำทีละ job ทั้งระบบ (ยกเว้น Typhoon API ส่งขนาน ≤ 4 ชิ้น เคารพ 100 req/นาที และ backoff เมื่อ 429)
- **FR-B3** ตัวเลือกต่อโมเดล: OpenThai head TDT/CTC, fp32/int8 (เลือกขนาดชิ้นเอง: ยังไม่ได้ทำ); Whisper beam size — ค่าเริ่มต้นพับไว้
- **FR-B4** ก่อนกดเริ่มแสดงเวลาที่คาดว่าจะใช้ต่อโมเดล (จาก x-realtime ที่วัดไว้ใน `results/`); ถ้ายังไม่เคยวัดแสดง "ยังไม่ได้วัด"
- **FR-B5** ความคืบหน้าราย job ผ่าน SSE (ลำดับในคิว, ชิ้น x/y, ประโยคที่ได้แล้ว), ยกเลิกได้ที่ขอบชิ้น, ปิดหน้าแล้วกลับมาดูได้, เก็บผลทุกชิ้นที่ถอดเสร็จ: web restart แล้วงานที่ค้างทำต่อจากชิ้นที่ยังไม่เสร็จ, งานที่ผิดพลาดกด "ถอดต่อ" ได้ หรือ "ทิ้ง" ชิ้นที่เก็บไว้; การเชื่อมต่อกับ engine หลุดกลางคำขอให้ส่งชิ้นเดิมอีกไม่เกิน 2 ครั้ง
- **FR-B6** ถอดเพิ่มด้วยโมเดลอื่นจาก recording เดิมโดยไม่ต้องอัปโหลดซ้ำ
- **FR-B7** Typhoon API: เปิดใช้เมื่อมี `TYPHOON_API_KEY`; มีป้ายเตือน "เสียงถูกส่งออกจากเครื่อง"; ไม่มี key → ตัวเลือกปิดพร้อมเหตุผล

### FR-C Timestamp และข้อมูลข้อความ
- **FR-C1** ทุก transcript เก็บประโยค (start, end, text) และ — ถ้า engine ให้ได้ — คำพร้อมเวลาและความมั่นใจ; Typhoon API ได้เวลาระดับชิ้นเท่านั้น
- **FR-C2** OpenThai ใช้ decode loop ของเราที่จด frame (ข้อความต้องเหมือน `EdgeASR.transcribe` ทุกตัวอักษร); Typhoon ASR Edge ใช้ timestamp ของ NeMo; Whisper จับคู่ข้อความที่ถอดแล้วกับเสียงด้วยตัวจับคู่ของ faster-whisper โดยไม่ถอดซ้ำ (PLAN Rev 28)
- **FR-C3** export: SRT, WebVTT, TXT (มี/ไม่มีเวลา), JSON — ของแต่ละโมเดลและของเฉลย
- **FR-C4** ข้อความเก็บเป็น NFC เสมอ

### FR-D ประวัติ ดูข้อความ แก้ไข เทียบ
- **FR-D1** หน้าประวัติ: รายการ recording (ชื่อ, ความยาว, วันที่ไทย พ.ศ., โมเดลที่ถอดแล้ว/สถานะ, มีเฉลยไหม, CER ต่อโมเดล), ค้นด้วยชื่อ/ข้อความ (`LIKE`), ลบพร้อม dialog ยืนยัน, แสดงพื้นที่ดิสก์ที่ใช้
- **FR-D2** หน้าดูข้อความ: เครื่องเล่น + ข้อความรายประโยคพร้อมเวลา, ไฮไลต์ตามเสียง, คลิกคำ/เวลากระโดด, ค้นหาในหน้า, แท็บเลือกแทร็ก (โมเดล | เฉลย)
- **FR-D3** แก้ข้อความทีละประโยคเพื่อสร้าง/แก้ "เฉลย" (เริ่มจากการคัดลอกแทร็กที่เลือก); ประโยคที่แก้แล้วมีป้าย; ติ๊ก "ตรวจครบแล้ว" → คิด CER ทุกโมเดลเทียบเฉลย
- **FR-D4** หน้าเทียบ: เลือก 2 แทร็ก จัดแนวตามเวลา ไฮไลต์ตัวแทน/หาย/เกินแบบพิสูจน์อักษร ปุ่มไปจุดที่ต่างถัดไป
- **FR-D5** เริ่มสร้าง `myset` จาก recording ที่ตรวจครบแล้ว เพื่อเข้า benchmark (ยังไม่ได้ทำ)

### FR-E Benchmark และรายงาน
- **FR-E1** `score.py`: normalise แบบ leaderboard (+ โหมดแบบ Typhoon), CER pooled + รายคลิป + 95% CI bootstrap 2,000 ครั้ง, WER (pythainlp newmm), SyER; scorer ต้องผ่านเกณฑ์ FLEURS 7.21 ± 0.1 ก่อนใช้
- **FR-E2** เมทริกซ์ผล: ทุกโมเดล × ชุดข้อมูล (FLEURS, Typhoon Isan, GigaSpeech2, TVSpeech, gigaspeech2-typhoon, LOTUSDIS subset) บนคลิปชุดเดียวกัน
- **FR-E3** `analyze.py`: หมวดข้อผิดของอักขระไทย (วรรณยุกต์, สระบน/ล่าง/หน้า, ะ า ำ, ตัวสะกด, การันต์, ๆ ฯ), CER แบบตัดวรรณยุกต์, confusion, หมวดเนื้อหา (ตัวเลข, อังกฤษ, ชื่อเฉพาะ, ความยาวประโยค), หมวดสภาพเสียง (อ่าน/ธรรมชาติ, อีสาน, ไมค์ใกล้/ไกล, เพศ, ความเร็วพูด, noise SNR, 8 kHz, MP3), อาการแต่งเพิ่ม/ซ้ำวน/ว่าง, คลัง 20 คลิปที่ผิดมากสุดต่อโมเดล
- **FR-E4** ความยาวไฟล์: ต่อคลิปเป็น 30 s ถึง 120 นาที; วัด CER/เวลา/RAM แบบไม่ตัดและแบบตัดชิ้น; ความแม่น timestamp (มัธยฐาน/p90)
- **FR-E5** ความเร็ว: x-realtime, median/p90 ต่อคลิป, peak RAM ตาม threads/head/precision; Docker vs native
- **FR-E6** ผลทุกชุดเขียน `results/*.json` รูปแบบเดียว → `REPORT.md` และหน้า Benchmark อ่านจากไฟล์เดียวกัน

## Non-Functional Requirements

### Performance
> TODO: confirm target NFR — ผู้ใช้ยังไม่กำหนดเกณฑ์; ต่อไปนี้เป็นค่าที่ต้นฉบับอ้าง (ยังไม่ผ่านการวัดบนเครื่องนี้) ใช้เป็นจุดอ้างอิงเท่านั้น
- OpenThai บน Xeon 8468 8 threads: TDT 110×, CTC 185× realtime; M3 Max ONNX 8 threads: ไฟล์ 60 นาที ~21 s (TDT) / ~15 s (CTC); RAM ~0.5 GB
- Typhoon ASR Edge: 6.5 ms ต่อคลิป 3.7 s บน 8 threads (Rust engine ตามการ์ด; เราใช้ NeMo จึงไม่เทียบตรง)
- เกณฑ์ภายในของ UI: หน้าดูข้อความ (ไฟล์ 1 ชั่วโมง) เลื่อนลื่น ไม่ render ประโยคทั้งหมดพร้อมกัน; waveform ไฟล์ > 30 นาทีใช้ peak envelope จาก server

### Security & Privacy
- web bind `127.0.0.1` เท่านั้น; engine อยู่ในเครือข่ายภายใน compose ไม่เปิดพอร์ตออกนอก
- ข้อมูลผู้ใช้ไม่ออกจากเครื่อง **ยกเว้น** เมื่อผู้ใช้ติ๊ก Typhoon API ต่อ job (เขาแจ้งว่าเก็บ usage data; ไม่ระบุการเก็บ/ใช้เสียงฝึกโมเดล); benchmark ส่งเฉพาะข้อมูลสาธารณะ
- `TYPHOON_API_KEY` อยู่ใน `.env` เท่านั้น ไม่เข้า git/log/DB/HTML/ข้อความ error
- ตรวจขนาด/ความยาว/ฟอร์แมตไฟล์ฝั่ง server; ชื่อไฟล์ที่อัปโหลดไม่ถูกใช้เป็น path (ใช้ id ที่สร้างเอง); ไม่โหลด pickle จาก repo ภายนอก
- โค้ดที่ดาวน์โหลดจาก Hugging Face ต้องอ่านก่อนรัน

### Availability & Scalability
- ผู้ใช้เดียว ทำทีละ job; engine ล่ม → job เป็น `error` พร้อมข้อความ และ compose `restart: unless-stopped`
- ข้อมูลอยู่ใน named volume `appdata` (SQLite + Opus) พร้อมคำสั่ง `run.ps1 backup`
- ไม่มีเป้าหมาย scale ออก (ดู Out of Scope)

## Constraints & Assumptions

### Constraints
- CPU เท่านั้น (Ryzen 7 5700X, RAM 32 GB; GTX 1060 3GB ไม่ใช้); Windows 11 + Docker Desktop 29 + WSL2; พื้นที่ว่าง H: ~78 GB ณ 2026-12-16
- เสียง ≤ 2 ชั่วโมง; โมเดลโหลดแบบ lazy (Whisper int8 ทั้งสามรวม ~3.5 GB RAM)
- License: OpenThai Community License 1.1 (ใช้ฟรีถ้าไม่ใช่องค์กรรายได้เกิน 10 ล้านดอลลาร์สหรัฐต่อปี); Typhoon ASR Edge CC-BY-SA-4.0; Whisper MIT/Apache-2.0 + OpenTyphoon T&C; ชุดข้อมูลตามใบอนุญาตแต่ละชุด
- เทียบ CER ได้เฉพาะผลที่ผ่าน scorer เดียวกันบนคลิปชุดเดียวกัน

### Assumptions
- repo/dataset id ของ Typhoon Isan, TVSpeech, GigaSpeech2, gigaspeech2-typhoon, LOTUSDIS ต้องค้นยืนยันตอนลงมือ (การ์ด iApp ไม่ระบุ)
- Typhoon API ใช้ `POST /v1/audio/transcriptions` แบบ OpenAI-compatible (อนุมานจากตัวอย่าง SDK ในเอกสาร ไม่ได้ระบุ path ตรงๆ) และคืนแค่ `text`
- faster-whisper int8 ให้ CER ใกล้ transformers fp32 (ต่าง ≤ 0.3) — ต้องตรวจ 200 คลิป
- Docker overhead บน WSL2 เล็กพอ — ต้องวัด

## User Roles & Permissions

| บทบาท | สิทธิ์ |
|---|---|
| เจ้าของ lab (ผู้ใช้เดียว) | ทุกอย่าง; ไม่มี login; เข้าถึงได้จากเครื่องนี้เท่านั้น |
