"""A nightly, consistent copy of the database on the same volume.

Fly's volume snapshots copy the disk as it is at that instant, which for a
live SQLite file can catch a write half-done. `VACUUM INTO` writes a clean,
complete copy instead; the snapshots then carry those copies off-machine.
Keeps the last KEEP nights.
"""
import glob
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

from app.db import DATA_DIR, DATABASE_URL

log = logging.getLogger("menuboard.backups")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
KEEP = 14
HOUR_UTC = 8          # 3–4 AM on the US east coast, when no shop is open


def db_path() -> str | None:
    return DATABASE_URL[len("sqlite:///"):] if DATABASE_URL.startswith("sqlite:///") else None


def back_up_now() -> str | None:
    src = db_path()
    if not src or not os.path.exists(src):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    dest = os.path.join(BACKUP_DIR, f"menuboard-{datetime.now(timezone.utc):%Y%m%d}.db")
    tmp = dest + ".partial"
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(src)
    try:
        conn.execute("VACUUM INTO ?", (tmp,))
    finally:
        conn.close()
    with sqlite3.connect(tmp) as check:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            os.remove(tmp)
            raise RuntimeError("The backup copy failed its integrity check.")
    os.replace(tmp, dest)
    for old in sorted(glob.glob(os.path.join(BACKUP_DIR, "menuboard-*.db")))[:-KEEP]:
        os.remove(old)
    return dest


def _loop():
    last_day = None
    while True:
        now = datetime.now(timezone.utc)
        if now.hour == HOUR_UTC and now.date() != last_day:
            try:
                path = back_up_now()
                log.warning("Nightly backup written: %s", path)
            except Exception:
                log.exception("Nightly backup failed")
            last_day = now.date()
        time.sleep(300)


def start_nightly():
    # A plain thread, not an asyncio task: VACUUM INTO blocks, and on the
    # event loop it would stall every TV's poll while it ran.
    threading.Thread(target=_loop, name="nightly-backup", daemon=True).start()
