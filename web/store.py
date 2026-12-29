"""SQLite storage (stdlib sqlite3, no ORM) and transcript export. The DB lives on a Docker named volume."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

DATA = Path(os.getenv("DATA_DIR", "/data"))

SCHEMA = """
CREATE TABLE recordings(
  id TEXT PRIMARY KEY, title TEXT NOT NULL, source_name TEXT, duration_s REAL NOT NULL,
  peaks_json TEXT, created_at TEXT NOT NULL);
CREATE TABLE transcripts(
  id TEXT PRIMARY KEY, recording_id TEXT NOT NULL REFERENCES recordings ON DELETE CASCADE,
  model TEXT NOT NULL, options_json TEXT, cuts_json TEXT,
  elapsed_model_s REAL, elapsed_total_s REAL, created_at TEXT NOT NULL);
CREATE TABLE segments(
  transcript_id TEXT NOT NULL REFERENCES transcripts ON DELETE CASCADE, idx INTEGER NOT NULL,
  start_s REAL NOT NULL, end_s REAL NOT NULL, text TEXT NOT NULL, words_json TEXT,
  PRIMARY KEY (transcript_id, idx));
CREATE TABLE jobs(
  id TEXT PRIMARY KEY, recording_id TEXT NOT NULL REFERENCES recordings ON DELETE CASCADE,
  model TEXT NOT NULL, options_json TEXT,
  status TEXT NOT NULL, pieces_done INTEGER DEFAULT 0, pieces_total INTEGER DEFAULT 0,
  error TEXT, transcript_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""

REFERENCE_SCHEMA = """
CREATE TABLE reference_segments(
  recording_id TEXT NOT NULL REFERENCES recordings ON DELETE CASCADE, idx INTEGER NOT NULL,
  start_s REAL NOT NULL, end_s REAL NOT NULL, text TEXT NOT NULL, words_json TEXT,
  base_transcript_id TEXT, checked INTEGER NOT NULL DEFAULT 0, edited INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (recording_id, idx));
"""

# one finished piece of an unfinished job; a and b are the sample offsets of its span from audio.pieces
PIECE_SCHEMA = """
CREATE TABLE job_pieces(
  job_id TEXT NOT NULL REFERENCES jobs ON DELETE CASCADE, a INTEGER NOT NULL, b INTEGER NOT NULL,
  results_json TEXT NOT NULL, model_s REAL NOT NULL, wall_s REAL NOT NULL,
  PRIMARY KEY (job_id, a, b));
UPDATE jobs SET pieces_done=0 WHERE status != 'done';  -- older versions kept no pieces
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def db():
    """One short-lived connection per operation; commits on success, rolls back on error."""
    con = sqlite3.connect(DATA / "lab.db", timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def init():
    (DATA / "audio").mkdir(parents=True, exist_ok=True)
    (DATA / "tmp").mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("PRAGMA journal_mode=WAL")
        if con.execute("PRAGMA user_version").fetchone()[0] == 0:
            con.executescript(SCHEMA + "PRAGMA user_version=1;")
        if con.execute("PRAGMA user_version").fetchone()[0] == 1:  # v2: what was wrong with the uploaded file, if anything
            con.executescript("ALTER TABLE recordings ADD COLUMN note TEXT; PRAGMA user_version=2;")
        if con.execute("PRAGMA user_version").fetchone()[0] == 2:  # v3: the user's corrected reference
            con.executescript(REFERENCE_SCHEMA + "PRAGMA user_version=3;")
        if con.execute("PRAGMA user_version").fetchone()[0] == 3:  # v4: finished pieces, to resume a job
            con.executescript("BEGIN;" + PIECE_SCHEMA + "PRAGMA user_version=4; COMMIT;")
    requeue_running()  # a restart interrupted the running job
    for stale in (DATA / "tmp").glob("*.upload"):  # the web stopped in the middle of an upload
        stale.unlink(missing_ok=True)
    for wav in (DATA / "tmp").glob("*.wav"):  # the web stopped before it could drop a copy no job needs any more
        if not pending_jobs(wav.stem):
            wav.unlink(missing_ok=True)


def requeue_running():
    """Queue an interrupted job again; its finished pieces are kept. Only safe while the single worker is not inside a job."""
    with db() as con:
        con.execute("UPDATE jobs SET status='queued' WHERE status='running'")


def audio_path(rid: str) -> Path:
    return DATA / "audio" / f"{rid}.ogg"


def wav_path(rid: str) -> Path:
    """Full-quality 16 kHz copy kept only while a job needs it."""
    return DATA / "tmp" / f"{rid}.wav"


def sync(path: Path):
    """Make a new file and its name survive a power cut. The database syncs its own writes; audio files do not."""
    for p in (path, path.parent):
        fd = os.open(p, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def add_recording(rid: str, title: str, source_name: str, duration_s: float, peaks: list, note: str | None = None):
    with db() as con:
        con.execute(
            "INSERT INTO recordings(id, title, source_name, duration_s, peaks_json, created_at, note) VALUES (?,?,?,?,?,?,?)",
            (rid, title, source_name, duration_s, json.dumps(peaks), now(), note),
        )


def add_job(rid: str, model: str, options: dict) -> str:
    jid = new_id()
    with db() as con:
        con.execute(
            "INSERT INTO jobs(id, recording_id, model, options_json, status, created_at, updated_at) VALUES (?,?,?,?,'queued',?,?)",
            (jid, rid, model, json.dumps(options), now(), now()),
        )
    return jid


def pending_jobs(rid: str) -> int:
    """Jobs that still need the full-quality copy: waiting, running, or failed with finished pieces to resume from."""
    with db() as con:
        sql = (
            "SELECT COUNT(*) FROM jobs WHERE recording_id=? AND (status IN ('queued','running') "
            "OR (status='error' AND id IN (SELECT job_id FROM job_pieces)))"
        )
        return con.execute(sql, (rid,)).fetchone()[0]


def cancel_job(jid: str) -> bool:
    """Also how the user discards a failed job: its finished pieces go."""
    with db() as con:
        sql = "UPDATE jobs SET status='cancelled', updated_at=? WHERE id=? AND status IN ('queued','running','error')"
        if con.execute(sql, (now(), jid)).rowcount == 0:
            return False
        con.execute("DELETE FROM job_pieces WHERE job_id=?", (jid,))
    return True


def retry_job(jid: str) -> bool:
    with db() as con:
        sql = "UPDATE jobs SET status='queued', error=NULL, updated_at=? WHERE id=? AND status='error'"
        return con.execute(sql, (now(), jid)).rowcount > 0


def save_piece(jid: str, done: int, a: int, b: int, results: list, model_s: float, wall_s: float) -> bool:
    """One finished piece and the progress count together. False, and nothing kept, once the job is no longer running.
    results: (start_s, length_s, text, tokens) tuples; the quiet frames are recomputed from the audio."""
    with db() as con:
        sql = "UPDATE jobs SET pieces_done=?, updated_at=? WHERE id=? AND status='running'"
        if con.execute(sql, (done, now(), jid)).rowcount == 0:
            return False
        con.execute(
            "INSERT OR REPLACE INTO job_pieces VALUES (?,?,?,?,?,?)",
            (jid, a, b, json.dumps(results, ensure_ascii=False), model_s, wall_s),
        )
    return True


def job_pieces(jid: str) -> dict:
    """{(a, b): (results, model_s, wall_s)} of the pieces already finished."""
    with db() as con:
        rows = con.execute("SELECT * FROM job_pieces WHERE job_id=?", (jid,)).fetchall()
    return {(r["a"], r["b"]): (json.loads(r["results_json"]), r["model_s"], r["wall_s"]) for r in rows}


def fail_job(jid: str, error: str):
    """Only a running job can fail: a cancelled one stays cancelled."""
    with db() as con:
        con.execute("UPDATE jobs SET status='error', error=?, updated_at=? WHERE id=? AND status='running'", (error, now(), jid))


def next_job() -> dict | None:
    with db() as con:
        row = con.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY created_at, rowid LIMIT 1").fetchone()
        if row:  # it may have been cancelled since the SELECT
            sql = "UPDATE jobs SET status='running', updated_at=? WHERE id=? AND status='queued'"
            if con.execute(sql, (now(), row["id"])).rowcount == 0:
                return None
    return dict(row) if row else None


def set_job(jid: str, **fields):
    keys = ", ".join(f"{k}=?" for k in fields)  # keys come from this code, never from a request
    with db() as con:
        con.execute(f"UPDATE jobs SET {keys}, updated_at=? WHERE id=?", (*fields.values(), now(), jid))


def job(jid: str) -> dict | None:
    with db() as con:
        row = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        if not row:
            return None
        out = dict(row)
        if out["status"] == "queued":
            out["position"] = con.execute(
                "SELECT COUNT(*) FROM jobs WHERE status='queued' AND created_at <= ?", (out["created_at"],)
            ).fetchone()[0]
    return out


def save_transcript(job_row: dict, cuts: list, sentences: list, model_s: float, total_s: float) -> str | None:
    """Transcript, segments and job status in one transaction. None if the job was cancelled or deleted meanwhile."""
    tid = new_id()
    with db() as con:
        sql = "UPDATE jobs SET status='done', transcript_id=?, updated_at=? WHERE id=? AND status='running'"
        if con.execute(sql, (tid, now(), job_row["id"])).rowcount == 0:
            return None
        con.execute("DELETE FROM job_pieces WHERE job_id=?", (job_row["id"],))
        con.execute(
            "INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?)",
            (tid, job_row["recording_id"], job_row["model"], job_row["options_json"], json.dumps(cuts), model_s, total_s, now()),
        )
        con.executemany(
            "INSERT INTO segments VALUES (?,?,?,?,?,?)",
            [(tid, i, s["start"], s["end"], s["text"], json.dumps(s["words"], ensure_ascii=False)) for i, s in enumerate(sentences)],
        )
    return tid


def recordings(limit: int = 50, q: str = "") -> list:
    """Newest first. q matches the title or any transcript text (LIKE: SQLite's full-text search cannot split Thai)."""
    where, args = "", []
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where = (
            "WHERE title LIKE ? ESCAPE '\\' OR id IN (SELECT t.recording_id FROM transcripts t "
            "JOIN segments s ON s.transcript_id = t.id WHERE s.text LIKE ? ESCAPE '\\') "
        )
        args = [like, like]
    with db() as con:
        rows = [
            dict(r)
            for r in con.execute(
                f"SELECT id, title, duration_s, created_at, note FROM recordings {where}ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (*args, limit),
            )
        ]
        for r in rows:
            r["jobs"] = [
                dict(j)
                for j in con.execute(
                    "SELECT id, model, status, pieces_done, pieces_total, error, transcript_id FROM jobs "
                    "WHERE recording_id=? ORDER BY created_at, rowid",
                    (r["id"],),
                )
            ]
            done, total = con.execute(
                "SELECT COALESCE(SUM(checked), 0), COUNT(*) FROM reference_segments WHERE recording_id=?", (r["id"],)
            ).fetchone()
            r["reference"] = dict(checked=done, total=total) if total else None
    return rows


def disk_bytes() -> int:
    return sum(f.stat().st_size for f in DATA.rglob("*") if f.is_file())


def recording(rid: str) -> dict | None:
    with db() as con:
        row = con.execute("SELECT * FROM recordings WHERE id=?", (rid,)).fetchone()
        if not row:
            return None
        out = dict(row)
        out["peaks"] = json.loads(out.pop("peaks_json") or "[]")
        out["jobs"] = [dict(j) for j in con.execute("SELECT * FROM jobs WHERE recording_id=? ORDER BY created_at, rowid", (rid,))]
        out["transcripts"] = [
            transcript(t["id"], con)
            for t in con.execute("SELECT id FROM transcripts WHERE recording_id=? ORDER BY created_at, rowid", (rid,)).fetchall()
        ]
    return out


def transcript(tid: str, con=None) -> dict | None:
    if con is None:
        with db() as own:
            return transcript(tid, own)
    row = con.execute("SELECT * FROM transcripts WHERE id=?", (tid,)).fetchone()
    if not row:
        return None
    out = dict(row)
    out["options"] = json.loads(out.pop("options_json") or "{}")
    out["cuts"] = json.loads(out.pop("cuts_json") or "[]")
    out["segments"] = [
        dict(idx=s["idx"], start=s["start_s"], end=s["end_s"], text=s["text"], words=json.loads(s["words_json"] or "[]"))
        for s in con.execute("SELECT * FROM segments WHERE transcript_id=? ORDER BY idx", (tid,))
    ]
    return out


def delete_recording(rid: str) -> bool:
    with db() as con:
        found = con.execute("DELETE FROM recordings WHERE id=?", (rid,)).rowcount > 0
    if found:
        audio_path(rid).unlink(missing_ok=True)
        wav_path(rid).unlink(missing_ok=True)
    return found


def stamp(seconds: float, sep: str = ",") -> str:
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def export(t: dict, fmt: str, timestamps: bool = True) -> str:
    segs = t["segments"]
    if fmt == "srt":
        return "".join(f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}\n\n" for i, s in enumerate(segs, 1))
    if fmt == "vtt":
        return "WEBVTT\n\n" + "".join(f"{stamp(s['start'], '.')} --> {stamp(s['end'], '.')}\n{s['text']}\n\n" for s in segs)
    if fmt == "txt":
        return "".join((f"[{stamp(s['start'])[:8]}] " if timestamps else "") + s["text"] + "\n" for s in segs)
    return json.dumps(dict(model=t["model"], segments=segs), ensure_ascii=False, indent=1)


# ---- the user's corrected reference ----
def reference(rid: str) -> dict | None:
    with db() as con:
        rows = con.execute("SELECT * FROM reference_segments WHERE recording_id=? ORDER BY idx", (rid,)).fetchall()
    if not rows:
        return None
    return dict(
        base_transcript_id=rows[0]["base_transcript_id"],
        segments=[
            dict(
                idx=r["idx"],
                start=r["start_s"],
                end=r["end_s"],
                text=r["text"],
                checked=bool(r["checked"]),
                edited=bool(r["edited"]),
                words=json.loads(r["words_json"] or "[]"),
            )
            for r in rows
        ],
    )


def start_reference(rid: str, transcript_id: str):
    """Copy one transcript as the starting point of the reference; does nothing if there already is one."""
    with db() as con:
        if con.execute("SELECT 1 FROM reference_segments WHERE recording_id=? LIMIT 1", (rid,)).fetchone():
            return
        con.execute(
            "INSERT INTO reference_segments(recording_id, idx, start_s, end_s, text, words_json, base_transcript_id) "
            "SELECT ?, s.idx, s.start_s, s.end_s, s.text, s.words_json, t.id FROM segments s JOIN transcripts t ON t.id = s.transcript_id "
            "WHERE t.id=? AND t.recording_id=?",
            (rid, transcript_id, rid),
        )


def check_reference(rid: str, idx: int, text: str | None) -> bool:
    """Mark one sentence as checked, with new text if given. Word times are dropped once the words change."""
    with db() as con:
        row = con.execute("SELECT text FROM reference_segments WHERE recording_id=? AND idx=?", (rid, idx)).fetchone()
        if not row:
            return False
        if text is None or text == row["text"]:
            con.execute("UPDATE reference_segments SET checked=1 WHERE recording_id=? AND idx=?", (rid, idx))
        else:
            con.execute(
                "UPDATE reference_segments SET checked=1, edited=1, text=?, words_json='[]' WHERE recording_id=? AND idx=?",
                (text, rid, idx),
            )
    return True


def check_all_reference(rid: str):
    with db() as con:
        con.execute("UPDATE reference_segments SET checked=1 WHERE recording_id=?", (rid,))


def delete_reference(rid: str):
    with db() as con:
        con.execute("DELETE FROM reference_segments WHERE recording_id=?", (rid,))
