"""The SQLite database in data/listening.db (created on first use)."""

import sqlite3

from config import DB_PATH, SCHEMA_PATH

COLUMNS = ["played_at", "track", "artist", "album", "track_uri", "ms_played", "skipped", "shuffle", "platform", "source"]


def connect(path=None) -> sqlite3.Connection:
    path = path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA_PATH.read_text())
    return conn


def save_plays(conn, rows: list[dict]) -> int:
    """Add plays, skipping ones already saved (same time, track, artist and kind of download).
    Returns how many were new."""
    before = conn.total_changes
    conn.executemany(f"INSERT OR IGNORE INTO plays ({', '.join(COLUMNS)}) VALUES ({', '.join(':' + c for c in COLUMNS)})",
                     [{c: r.get(c) for c in COLUMNS} for r in rows])
    conn.commit()
    return conn.total_changes - before
