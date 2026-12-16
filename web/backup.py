"""Back up and restore the web's data: the SQLite database and the stored audio.

  python backup.py save <dir>           -> <dir>/lab-<UTC time>.tar, safe while the web is running
  python backup.py restore <file.tar>   stop the web first; audio already there is kept, the database is replaced
                                        (the old one stays as lab.db.replaced)
  python backup.py --selftest
"""

import os
import re
import sqlite3
import sys
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path

DATA = Path(os.getenv("DATA_DIR", "/data"))
MEMBER = re.compile(r"lab\.db|audio/[0-9a-f]{32}\.ogg")  # everything a backup may contain


def check(db: Path) -> tuple[list, str]:
    """(recording ids, one-line summary) of a database file; raises if it is damaged."""
    con = sqlite3.connect(db)
    try:
        if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("the database is damaged")
        ids = [r[0] for r in con.execute("SELECT id FROM recordings")]
        transcripts = con.execute("SELECT count(*) FROM transcripts").fetchone()[0]
        checked = con.execute("SELECT count(*) FROM reference_segments WHERE checked").fetchone()[0]
    finally:
        con.close()
    return ids, f"{len(ids)} recordings, {transcripts} transcripts, {checked} corrected sentences"


def save(folder: str) -> Path | None:
    if not (DATA / "lab.db").exists():
        print("nothing to back up: there is no database yet")
        return None
    out = Path(folder) / f"lab-{datetime.now(UTC):%Y%m%d-%H%M%S}Z.tar"
    part = out.with_suffix(".partial")
    with tempfile.TemporaryDirectory() as tmp:
        snapshot = Path(tmp) / "lab.db"
        src, dst = sqlite3.connect(DATA / "lab.db", timeout=30), sqlite3.connect(snapshot)
        try:
            src.backup(dst)  # consistent even while the web writes
        finally:
            src.close()
            dst.close()
        ids, summary = check(snapshot)
        missing = 0
        with tarfile.open(part, "w") as tar:  # not compressed: the audio is Opus already
            tar.add(snapshot, "lab.db")
            for rid in ids:
                audio = DATA / "audio" / f"{rid}.ogg"
                if audio.exists():
                    tar.add(audio, f"audio/{rid}.ogg")
                else:
                    missing += 1
    part.replace(out)
    print(f"saved {out.name}: {summary}, {out.stat().st_size / 1e6:.1f} MB" + (f", {missing} WITHOUT AUDIO" if missing else ""))
    return out


def restore(file: str):
    with tarfile.open(file) as tar:
        members = tar.getmembers()
        bad = [m.name for m in members if not (m.isfile() and MEMBER.fullmatch(m.name))]
        if bad or "lab.db" not in [m.name for m in members]:
            raise SystemExit(f"not a backup of this app: {bad[:3]}")
        (DATA / "audio").mkdir(parents=True, exist_ok=True)
        (DATA / "tmp").mkdir(parents=True, exist_ok=True)
        new = DATA / "lab.db.restoring"
        new.write_bytes(tar.extractfile("lab.db").read())
        _, summary = check(new)  # refuse a damaged database before touching anything
        for m in members:
            if m.name != "lab.db":
                (DATA / m.name).write_bytes(tar.extractfile(m).read())
    for suffix in ("", "-wal", "-shm"):  # keep what is being replaced, in case it could not be backed up
        kept = DATA / f"lab.db.replaced{suffix}"
        kept.unlink(missing_ok=True)
        if (DATA / f"lab.db{suffix}").exists():
            (DATA / f"lab.db{suffix}").replace(kept)
    new.replace(DATA / "lab.db")
    print(f"restored: {summary}")


def selftest():
    global DATA
    import io

    import store

    real = DATA, store.DATA
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        DATA = store.DATA = root / "a"
        store.init()
        rid = store.new_id()
        store.add_recording(rid, "t", "t.wav", 1.0, [])
        store.audio_path(rid).write_bytes(b"sound")
        made = save(tmp)
        DATA = root / "b"  # an empty machine
        restore(str(made))
        assert check(DATA / "lab.db")[0] == [rid] and (DATA / "audio" / f"{rid}.ogg").read_bytes() == b"sound"
        (DATA / "lab.db").write_bytes(b"damaged")
        restore(str(made))
        assert check(DATA / "lab.db")[0] == [rid] and (DATA / "lab.db.replaced").read_bytes() == b"damaged"
        evil = root / "evil.tar"
        with tarfile.open(evil, "w") as tar:
            info = tarfile.TarInfo("../outside")
            info.size = 1
            tar.addfile(info, io.BytesIO(b"x"))
        try:
            restore(str(evil))
        except SystemExit:
            pass
        else:
            raise AssertionError("a path outside the data folder was accepted")
        assert not (root / "outside").exists()
    DATA, store.DATA = real
    print("backup.py selftest ok")


if __name__ == "__main__":
    if sys.argv[1] == "--selftest":
        selftest()
    elif sys.argv[1] == "save":
        save(sys.argv[2])
    elif sys.argv[1] == "restore":
        restore(sys.argv[2])
    else:
        raise SystemExit(__doc__)
