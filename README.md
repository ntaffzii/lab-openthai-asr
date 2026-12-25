# lab-openthai-asr

Lab สำหรับตอบคำถามว่า โมเดลถอดเสียงภาษาไทย [OpenThai2.1-ASR-Edge-20261205](https://huggingface.co/iapp/OpenThai2.1-ASR-Edge-20261205) ใช้งานจริงบนเครื่องตัวเองได้แค่ไหน พร้อมเว็บถอดเสียงที่ใช้งานได้จริง รันด้วย CPU ทั้งหมด

> สถานะ: งานหลักเสร็จแล้ว ผลทั้งหมดอยู่ใน [REPORT.md](./REPORT.md) งานที่เหลืออยู่ใน [issue 1](https://github.com/ntaffzii/lab-openthai-asr/issues/1)

## จุดประสงค์ของระบบ

ผู้พัฒนาโมเดลเผยแพร่ตัวเลขความแม่นและความเร็วของตัวเอง แต่ก่อนจะเอาไปใช้ ต้องรู้คำตอบจากเครื่องและเสียงที่เราใช้เองก่อน lab นี้จึงตั้งคำถามห้าข้อ

1. ใช้งานได้จริงไหม
2. แม่นแค่ไหน และทำซ้ำตัวเลขที่ผู้พัฒนาอ้างได้ไหม
3. รับไฟล์ยาวได้แค่ไหน
4. เร็วแค่ไหน ใช้ RAM เท่าไร
5. ภาษาไทยผิดแบบไหน เมื่อเทียบกับตระกูล Typhoon (ASR Edge, Whisper Turbo / Large-v3 / Isan)

เพื่อให้คำตอบเชื่อถือได้ ทุกโมเดลถูกคิดคะแนนด้วยตัววัดตัวเดียวกัน ([bench/score.py](./bench/score.py)) บนคลิปชุดเดียวกัน และตัวเลขทุกตัวต้องย้อนกลับไปหาไฟล์ใน `results/` ได้

ส่วนเว็บมีไว้ใช้กับงานจริง คือถอดไฟล์เสียงยาว อ่านคู่กับเสียง แก้คำผิด และเทียบผลหลายโมเดลในที่เดียว

ออกแบบให้ใช้คนเดียวบนเครื่องตัวเอง ไม่มีระบบล็อกอิน จึงไม่ควรเปิดให้คนอื่นเข้าผ่านเครือข่าย

## ผลโดยย่อ

วัดบน Ryzen 7 5700X, RAM 32 GB, รันใน Docker ค่า CER คือสัดส่วนตัวอักษรที่ผิด ยิ่งน้อยยิ่งดี

| ชุดทดสอบ | OpenThai Edge | Typhoon ASR Edge |
|---|---:|---:|
| FLEURS (เสียงอ่าน) | 7.69 | 8.71 |
| TVSpeech (รายการทีวี) | 7.92 | 8.31 |
| อีสาน | 5.61 | 16.55 |

- OpenThai ถอดได้ราว 67 เท่าของเวลาจริงที่ 8 threads ใช้ RAM ราว 0.8 GB
- OpenThai ถอดไฟล์ยาว 2 ชั่วโมงได้
- Whisper บางรุ่นแม่นกว่าในบางชุด แต่ช้ากว่าหลายสิบเท่า

ตัวเลขเหล่านี้มาจากชุดทดสอบสาธารณะ เสียงของคุณอาจได้ผลต่างออกไป รายละเอียดและข้อจำกัดอยู่ใน [REPORT.md](./REPORT.md)

## ใช้ทำอะไรได้บนเว็บ

| หน้า | ทำอะไรได้ |
|---|---|
| ถอดเสียง | อัปโหลดไฟล์เสียงหรือวิดีโอ หรืออัดจากไมค์ ไม่เกิน 2 ชั่วโมง เลือกได้หลายโมเดล |
| ประวัติ | ค้นหา เปิดดู ถอดเพิ่มด้วยโมเดลอื่น หรือลบ |
| ดูข้อความ | ฟังเสียงคู่ข้อความ กดคำเพื่อข้ามไปฟัง แก้ทีละประโยคเป็นเฉลย ส่งออก SRT, VTT, TXT, JSON |
| เทียบ | วางผลสองโมเดล หรือโมเดลกับเฉลย ดูจุดที่ต่างกัน |
| Benchmark | ตารางและกราฟจากผลวัดใน `results/` |

เวลารายคำของ OpenThai โมเดลไม่ได้ให้มาเอง lab สร้างจากจังหวะที่โมเดลปล่อยคำ จึงใช้อ้างอิงคร่าว ๆ

## ระบบประกอบด้วยอะไร

```text
เบราว์เซอร์ -> web (127.0.0.1:8100) -> engine-onnx     OpenThai Edge
                                  -> engine-nemo     Typhoon ASR Edge
                                  -> engine-whisper  Typhoon Whisper (int8)
                                  -> Typhoon API     เฉพาะเมื่อใส่ key และติ๊กเลือก
```

`web` รับไฟล์ ตัดเสียงเป็นชิ้นตามช่วงเงียบ เข้าคิวทีละงาน และเก็บข้อความลง SQLite ส่วน engine ทำหน้าที่ถอดอย่างเดียว โครงสร้างละเอียดอยู่ใน [docs/03](./docs/03-tech-stack-architecture.md)

**ความเป็นส่วนตัว:** เสียงและข้อความอยู่ในเครื่อง ยกเว้นเมื่อคุณเลือก Typhoon API เสียงของงานนั้นจะถูกส่งออกไปที่ผู้ให้บริการ

## ติดตั้ง

ต้องมี Docker Desktop (WSL2), git, พื้นที่ดิสก์ของ Docker ว่างราว 25 GB และอินเทอร์เน็ตสำหรับดาวน์โหลด image กับโมเดล คำสั่งทั้งหมดรันใน PowerShell ที่โฟลเดอร์ของโปรเจกต์

### 1. สร้างที่เก็บโมเดลและชุดข้อมูล

```powershell
docker volume create hf-cache
```

```powershell
docker volume create datasets
```

### 2. เปิดเว็บกับ OpenThai

```powershell
docker compose up --build -d web
```

เปิด http://127.0.0.1:8100 โมเดล OpenThai จะดาวน์โหลดเองตอนถอดครั้งแรก งานแรกจึงนานกว่าปกติ

### 3. เพิ่ม Typhoon ASR Edge (ไม่บังคับ)

```powershell
docker compose up --build -d engine-nemo
```

image นี้ใหญ่และ build นาน โมเดลดาวน์โหลดเองตอนใช้ครั้งแรกเช่นกัน

### 4. เพิ่ม Typhoon Whisper (ไม่บังคับ)

Whisper ต้องดาวน์โหลดแล้วแปลงเป็น int8 ก่อน ทำครั้งเดียว มีสามโมเดลและใช้พื้นที่หลาย GB

```powershell
docker compose --profile bench run --rm --build bench python download_whisper.py
```

```powershell
docker build -t lab-whisper-convert -f engines/whisper/Dockerfile.convert engines
```

```powershell
docker run --rm -v hf-cache:/cache lab-whisper-convert
```

```powershell
docker compose up --build -d engine-whisper
```

หน้าเว็บจะแสดงว่าเลือก Whisper ได้แม้ยังไม่ได้แปลง ถ้าข้ามขั้นตอนแปลง งานจะจบด้วย error ([issue 3](https://github.com/ntaffzii/lab-openthai-asr/issues/3))

### 5. ใช้ Typhoon API (ไม่บังคับ)

คัดลอก `.env.example` เป็น `.env` ใส่ `TYPHOON_API_KEY` แล้วรันคำสั่งในข้อ 2 อีกครั้ง

## ใช้งานประจำวัน

```powershell
.\run.ps1 up
```

```powershell
.\run.ps1 logs web
```

หยุดทั้งหมดโดยข้อมูลยังอยู่:

```powershell
docker compose stop
```

## สำรองและกู้คืนข้อมูล

```powershell
.\run.ps1 backup
```

ได้ไฟล์ `data\backup\lab-<เวลา UTC>.tar` (ฐานข้อมูลและเสียง) ทำได้ขณะเว็บรันอยู่

```powershell
.\run.ps1 restore data\backup\<ชื่อไฟล์>.tar
```

ต้องพิมพ์ `RESTORE` ยืนยัน ระบบสำรองของปัจจุบันก่อน แล้วแทนที่ฐานข้อมูลด้วยไฟล์ที่เลือก ไฟล์สำรองมีเสียงและข้อความแบบไม่เข้ารหัส และอยู่ดิสก์เดียวกับโปรเจกต์ ควรคัดลอกไปเก็บที่อื่นด้วย ถ้า PowerShell ไม่ยอมรันสคริปต์ให้ใช้ `powershell -ExecutionPolicy Bypass -File .\run.ps1 backup`

## ทดสอบและวัดผลซ้ำ

เทสของเว็บใช้ engine จำลอง ไม่ต้องมีโมเดล:

```powershell
docker compose run --rm --no-deps -v ./tests:/tests:ro web sh -c "pip install -q pytest httpx && pytest -q -p no:cacheprovider /tests/test_api.py"
```

ขั้นตอนวัดความแม่น ความยาว และความเร็วอยู่ในหัวข้อ "รันซ้ำ" ของ [REPORT.md](./REPORT.md) การวัดบางชุดใช้เวลาหลายชั่วโมง

## ข้อจำกัดที่ควรรู้

- งานถอดที่พังกลางทางต้องเริ่มใหม่ทั้งหมด ([issue 4](https://github.com/ntaffzii/lab-openthai-asr/issues/4))
- ถ้าเบราว์เซอร์พังระหว่างอัดไมค์ เสียงที่ยังไม่ได้ส่งจะหาย
- Whisper ผ่านเว็บบน CPU ช้ากว่าเวลาจริงบนไฟล์ยาว
- ขั้นตอนติดตั้งด้านบนยังไม่ได้ลองบนเครื่องเปล่าครบทุกขั้น

## เอกสาร

- [ภาพรวม](./docs/01-project-overview.md) · [ความต้องการ](./docs/02-system-requirements.md) · [สถาปัตยกรรม](./docs/03-tech-stack-architecture.md) · [โมเดลข้อมูลและ API](./docs/04-system-modeling.md) · [UX/UI](./docs/05-ux-ui-design.md)
- [PLAN.md](./PLAN.md) บันทึกการตัดสินใจ · [AGENTS.md](./AGENTS.md) คำสั่งและกติกาสำหรับ AI agent · [DESIGN.md](./DESIGN.md) มาตรฐานหน้าตาเว็บ · [CLAUDE.md](./CLAUDE.md) ไฟล์ชี้เป้าสำหรับ Claude Code

## License

โค้ดของโปรเจกต์นี้: **MIT** ([LICENSE](./LICENSE)) ยกเว้น `engines/onnx/asr.py` ซึ่งเป็นสำเนาที่แก้ไขจากโค้ดของ iApp จึงอยู่ใต้ OpenThai Community License 1.1 ([สัญญา](./engines/onnx/LICENSE-OpenThai.txt), [NOTICE](./engines/onnx/NOTICE-OpenThai.txt)) — Based on OpenThai2.1-ASR-Edge-20261205 made available by iApp Technology Co., Ltd. under the OpenThai Community License 1.1. Modified by ntaffzii.

โมเดลและข้อมูลที่ใช้มีเงื่อนไขของตัวเอง: OpenThai Community License 1.1 (ใช้ฟรีถ้าไม่ใช่องค์กรรายได้เกิน 10 ล้านดอลลาร์สหรัฐต่อปี; โมเดลไม่ได้อยู่ใน repo นี้), Typhoon ASR Edge CC-BY-SA-4.0, Typhoon Whisper MIT (+ OpenTyphoon T&C), Typhoon Isan Whisper Apache-2.0, ชุดข้อมูลทดสอบตามใบอนุญาตของแต่ละชุด
