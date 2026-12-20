import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "cache.db"


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audio_cache (
            key TEXT PRIMARY KEY,
            file_id TEXT NOT NULL,
            duration INTEGER DEFAULT 0
        )
    """)
    try:
        conn.execute("ALTER TABLE audio_cache ADD COLUMN duration INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    return conn


def _make_key(artist: str, title: str) -> str:
    return f"{artist.lower().strip()}|{title.lower().strip()}"


def get_file_id(artist: str, title: str) -> str | None:
    info = get_file_info(artist, title)
    return info["file_id"] if info else None


def get_file_info(artist: str, title: str) -> dict | None:
    key = _make_key(artist, title)
    with _conn() as conn:
        row = conn.execute(
            "SELECT file_id, duration FROM audio_cache WHERE key = ?", (key,)
        ).fetchone()
    if not row:
        return None
    return {"file_id": row[0], "duration": row[1] or 0}


def save_file_id(artist: str, title: str, file_id: str, duration: int = 0) -> None:
    key = _make_key(artist, title)
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO audio_cache (key, file_id, duration) VALUES (?, ?, ?)",
            (key, file_id, duration),
        )