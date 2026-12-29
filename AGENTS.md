# Operational Guide for AI Agents — lab-openthai-asr

Status: web slices 1-4 and the main benchmarks are done (`PLAN.md` progress table). Keep the commands below in sync with the code.

## Stack & Repository Layout

- `web/` — Python 3.12, FastAPI + Jinja2, SQLite (`sqlite3` stdlib, no ORM), in-process job queue, SSE. UI: Tailwind v4 (standalone CLI, no Node) + Basecoat (shadcn in plain HTML) + Lucide SVG + Chart.js
- `engines/{onnx,nemo,whisper}/` — one HTTP service per runtime, identical contract (`POST /transcribe`, `GET /health`, `GET /models`). onnx = OpenThai (onnxruntime); nemo = Typhoon ASR Edge (+ OpenThai `.nemo` for parity); whisper = Typhoon Whisper Turbo / Large-v3 / Isan (faster-whisper int8)
- `bench/` — dataset prep, model matrix runner, `score.py`, `analyze.py`, long-audio tests (run via compose profile `bench`); `speed.py` runs on the host (Phase 4 speed/RAM, needs docker and `uv`)
- `results/` — benchmark JSON (bind mount, source of truth for every number in `REPORT.md` and the Benchmark page)
- `docs/` — specs `01`–`05`; `PLAN.md` — decision log (do not rewrite history, append a Rev)

## Build, Test & Lint Commands

```powershell
# Everything (Docker Desktop + WSL2)
docker compose up --build -d                  # web + engine-onnx + engine-nemo + engine-whisper
.\run.ps1 up                                  # same without rebuilding; also: logs [service]
.\run.ps1 bench python analyze.py             # any command in the bench container (profile bench)
.\run.ps1 bench sh run_phase3.sh              # Phase 3 length ladder + no-cut + Whisper long-form (idle machine only; see script header)
.\run.ps1 backup                              # data\backup\lab-<UTC>.tar (database + audio), safe while running
.\run.ps1 restore data\backup\<file>.tar      # asks to type RESTORE; backs up the current data first

# Inside a service image (web/ example)
ruff check . ; ruff format --check .            # GitHub Actions runs this, pytest and the model-free self-tests on every push (.github/workflows/check.yml)
pytest                                        # see tests/test_api.py header: runs inside the web image with a fake engine
python segment.py                             # web/: word and sentence timing self-test
python review.py                              # web/: reference scoring self-test
python backup.py --selftest                   # web/
python server.py --selftest                   # engines/whisper, inside its image with hf-cache mounted read-only; run it after any faster-whisper update
python score.py --selftest                    # also: analyze.py / asr.py / long_audio.py --selftest
```

## Conventions

- Python files are flat modules per service (`app.py`, `store.py`, `jobs.py`, `audio.py`, `models.py`); no package hierarchy until a file passes ~400 lines. Self-checks live in the module (`--selftest` with `assert`), not in a test framework, except `tests/test_api.py`.
- `web` is the only component that decodes/cuts audio (PyAV). Engines receive WAV 16 kHz mono pieces and never touch the DB. An engine may answer `"truncated": true` (Whisper hit its 224-token cap, the ending is missing); `web` then cuts that piece shorter and decodes again, down to 8 s (`web/jobs.py`).
- Timestamps: engines return `[[text, start_s, end_s, confidence|null], ...]` relative to the piece; `web` adds the piece offset. Times are seconds (float); DB stores ISO-8601 UTC, UI renders Thai time (`th-TH`, Buddhist calendar via `Intl`).
- All Thai text is NFC-normalised on the way in and out. Never `str.split(" ")` Thai; use `pythainlp` for segmentation.
- Pin every dependency (each Dockerfile installs its `requirements.lock` with `--no-deps`: a new package needs its own dependencies added to the lock too) and every Hugging Face revision; model repos are downloaded into the `hf-cache` volume, never into the image.

## Hard Constraints

1. **Read before run:** code downloaded from Hugging Face (`edge_onnx.py`, `transcribe.py`, any `.py`) must be read before execution and kept in its own folder. Never load pickle artefacts (`training_args.bin`, `.pt` from untrusted repos) except where a model card requires it and the user approves.
2. **One scorer:** every CER/WER number comes from `bench/score.py` with the same normalisation on the same clip set for all models. Never compare against a published number produced by another scorer without saying so. Gate status (2026-12-16): iApp's published hyps under `bench/score.py` give Isan 5.50 (iApp 5.58, within 0.1, per-word `[isan]<thai>` spelling rule), TVSpeech 7.91 (8.06, 0.15 off), FLEURS 7.69 (7.21, not met) — the board's normaliser is not public. Compare only numbers produced by `score.py`; never mix in iApp's or Typhoon's published CER without labelling them as other scorers.
3. **No invented numbers:** performance/accuracy figures in docs, UI, or `REPORT.md` must trace to `results/*.json` or to a cited source. Unknown target = `TODO: confirm`.
4. **Text parity for timestamps:** `engines/onnx/asr.py` (our timing decode loop) must output text identical to `EdgeASR.transcribe` on 100 FLEURS clips (TDT and CTC) or the change is rejected.
5. **Privacy:** `web` binds `127.0.0.1` only. The Typhoon API adapter sends audio to a third party: benchmarks use public datasets only; user audio is sent only when the user ticks that model for that job. `TYPHOON_API_KEY` lives in `.env`, never in logs, DB, HTML, or error messages.
6. **SQLite on a Docker named volume only** — never on a Windows bind mount. Write a transcript + segments in a single transaction at job completion.
7. **Limits are server-side:** audio ≤ 7,200 s (`MAX_SECONDS`) and ≤ 2.5 GB (`MAX_BYTES`) enforced in `web` (duration from container metadata, then recounted while decoding). Browser checks are only a hint.
8. **No GPU in compose (Whisper `DEVICE=cuda` is an experiment only, PLAN Rev 16), no Node, no Redis/Celery, no ORM** — out of scope; do not add them without a new PLAN Rev.
9. **No Emoji in UI:** never in templates, `DESIGN.md`, or `docs/05-ux-ui-design.md`. Use Lucide icons by name; model/state are always labelled in text, never colour alone.
10. **Git hygiene:** commits and PR text contain no AI attribution lines (no `Co-Authored-By`, no "Generated with"). Do not commit `.env`, `data/`, `results/` raw dumps, downloaded models, or `tools/*.exe`.
