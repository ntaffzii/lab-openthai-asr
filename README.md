# lab-openthai-asr

Lab ส่วนตัวสำหรับทดสอบโมเดลถอดเสียงภาษาไทย `iapp/OpenThai2.1-ASR-Edge-20261205` — ใช้งานได้จริงไหม แม่นแค่ไหน รับไฟล์ยาวได้เท่าไร เร็วแค่ไหน และเก่ง/อ่อนภาษาไทยด้านไหนเมื่อเทียบกับตระกูล Typhoon (ASR Edge, Whisper Turbo / Large-v3 / Isan, Typhoon API) พร้อมเว็บสำหรับถอดไฟล์เสียงจริง ดู timestamp อ่าน เทียบโมเดล แก้ข้อความ และเก็บประวัติ

> สถานะ: **ใช้งานได้บางส่วน** — ถอดเสียงด้วย OpenThai พร้อม timestamp, อ่าน, ส่งออก และหน้า Benchmark ใช้ได้แล้ว เลือกหลายโมเดล, อัดไมค์ และประวัติใช้ได้แล้ว แก้ข้อความเป็นเฉลย, คิด CER ต่อโมเดล และหน้าเทียบใช้ได้แล้ว (งานที่เหลือดูใน PLAN.md) ผลทดสอบอยู่ใน [REPORT.md](./REPORT.md)

## Overview

- **ใช้คนเดียว บนเครื่องนี้** (`127.0.0.1:8100`) รันทั้งหมดด้วย Docker Compose บน CPU
- **หน้าเว็บ:** ถอดเสียง (อัปโหลด/อัดไมค์ ≤ 2 ชั่วโมง เลือกหลายโมเดล) · ประวัติ · ดูข้อความ (เล่นเสียงคู่ข้อความ แก้ได้ ใช้เป็นเฉลย) · เทียบโมเดล · Benchmark
- **Benchmark ภาษาไทยเชิงลึก:** CER/WER/พยางค์, ตัวแทน/หาย/เกิน, วรรณยุกต์ สระ ตัวเลข คำอังกฤษ อีสาน เสียงรบกวน ความเร็ว RAM — ทุกโมเดลผ่าน scorer และคลิปชุดเดียวกัน
- **Timestamp รายประโยคและรายคำ** (OpenThai ไม่มีให้ ต้นฉบับยังไม่ทดสอบ — เราสร้างเองและวัดความแม่น)

## Quick Start (target)

```powershell
copy .env.example .env          # ใส่ TYPHOON_API_KEY ถ้าจะใช้ Typhoon API (ไม่บังคับ)
docker compose up --build -d web      # เว็บ + engine-onnx (โมเดลต้องถูกดาวน์โหลดเข้า volume hf-cache แล้ว)
docker compose up -d engine-nemo engine-whisper   # ถ้าจะใช้ Typhoon (Whisper ต้องแปลงเป็น int8 ก่อน: engines/whisper/convert.py)
start http://127.0.0.1:8100
```

ต้องมี Docker Desktop (WSL2) และพื้นที่ดิสก์ที่เก็บ image ของ Docker ว่างอย่างน้อย ~25 GB (NeMo + PyTorch + โมเดล Whisper) — ดู `docs/03-tech-stack-architecture.md`

## สำรองและกู้คืนข้อมูล

```powershell
.\run.ps1 backup
```

ได้ไฟล์ `data\backup\lab-<เวลา UTC>.tar` (ฐานข้อมูล + เสียง) ทำได้ขณะเว็บรันอยู่

```powershell
.\run.ps1 restore data\backup\<ชื่อไฟล์>.tar
```

ต้องพิมพ์ `RESTORE` ยืนยัน ระบบสำรองของปัจจุบันก่อน แล้วแทนที่ฐานข้อมูลด้วยไฟล์ที่เลือก ไฟล์สำรองมีเสียงและข้อความของคุณแบบไม่เข้ารหัส และอยู่ดิสก์เดียวกับโปรเจกต์ ควรคัดลอกไปเก็บที่อื่นด้วย ถ้า PowerShell ไม่ยอมรันสคริปต์ให้ใช้ `powershell -ExecutionPolicy Bypass -File .\run.ps1 backup`

## Documentation

1. [Project Overview](./docs/01-project-overview.md)
2. [System Requirements](./docs/02-system-requirements.md)
3. [Tech Stack & Architecture](./docs/03-tech-stack-architecture.md)
4. [System Modeling](./docs/04-system-modeling.md)
5. [UX/UI Design](./docs/05-ux-ui-design.md)

## Operational Guides

- [AGENTS.md](./AGENTS.md) — คำสั่ง build/test และ hard constraints สำหรับ AI agent
- [DESIGN.md](./DESIGN.md) — design tokens และมาตรฐาน component
- [CLAUDE.md](./CLAUDE.md) — ไฟล์ชี้เป้าสำหรับ Claude Code
- [PLAN.md](./PLAN.md) — บันทึกการตัดสินใจและแผน phase (Rev 1–7)

## License

โค้ดของโปรเจกต์นี้: **MIT** ([LICENSE](./LICENSE)) ยกเว้น `engines/onnx/asr.py` ซึ่งเป็นสำเนาที่แก้ไขจากโค้ดของ iApp จึงอยู่ใต้ OpenThai Community License 1.1 ([สัญญา](./engines/onnx/LICENSE-OpenThai.txt), [NOTICE](./engines/onnx/NOTICE-OpenThai.txt)) — Based on OpenThai2.1-ASR-Edge-20261205 made available by iApp Technology Co., Ltd. under the OpenThai Community License 1.1. Modified by ntaffzii.

โมเดลและข้อมูลที่ใช้มีเงื่อนไขของตัวเอง: OpenThai Community License 1.1 (ใช้ฟรีถ้าไม่ใช่องค์กรรายได้เกิน 10 ล้านดอลลาร์สหรัฐต่อปี; โมเดลไม่ได้อยู่ใน repo นี้), Typhoon ASR Edge CC-BY-SA-4.0, Typhoon Whisper MIT (+ OpenTyphoon T&C), Typhoon Isan Whisper Apache-2.0, ชุดข้อมูลทดสอบตามใบอนุญาตของแต่ละชุด
