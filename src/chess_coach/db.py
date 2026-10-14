"""SQLite storage for games and analysis results."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    uuid TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    pgn TEXT NOT NULL,
    end_time INTEGER NOT NULL,
    time_class TEXT,
    time_control TEXT,
    rated INTEGER,
    my_color TEXT NOT NULL,
    my_rating INTEGER,
    opponent TEXT,
    opponent_rating INTEGER,
    result_code TEXT,
    outcome TEXT NOT NULL,
    eco_url TEXT
);
CREATE TABLE IF NOT EXISTS archives (
    url TEXT PRIMARY KEY,
    fetched_at INTEGER NOT NULL
);
"""

GAME_COLUMNS = (
    "uuid",
    "url",
    "pgn",
    "end_time",
    "time_class",
    "time_control",
    "rated",
    "my_color",
    "my_rating",
    "opponent",
    "opponent_rating",
    "result_code",
    "outcome",
    "eco_url",
)


def connect(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def upsert_games(conn: sqlite3.Connection, games: list[dict]) -> int:
    cols = ", ".join(GAME_COLUMNS)
    marks = ", ".join("?" for _ in GAME_COLUMNS)
    before = conn.total_changes
    conn.executemany(
        f"INSERT OR IGNORE INTO games ({cols}) VALUES ({marks})",
        [tuple(g[c] for c in GAME_COLUMNS) for g in games],
    )
    conn.commit()
    return conn.total_changes - before


def fetched_archives(conn: sqlite3.Connection) -> set[str]:
    return {r["url"] for r in conn.execute("SELECT url FROM archives")}


def mark_archive(conn: sqlite3.Connection, url: str, now: int) -> None:
    conn.execute("INSERT OR REPLACE INTO archives (url, fetched_at) VALUES (?, ?)", (url, now))
    conn.commit()


def list_games(conn: sqlite3.Connection, limit: int = 100, offset: int = 0) -> list[dict]:
    cols = ", ".join(c for c in GAME_COLUMNS if c != "pgn")
    rows = conn.execute(
        f"SELECT {cols} FROM games ORDER BY end_time DESC LIMIT ? OFFSET ?", (limit, offset)
    )
    return [dict(r) for r in rows]


def get_game(conn: sqlite3.Connection, uuid: str) -> dict | None:
    row = conn.execute("SELECT * FROM games WHERE uuid = ?", (uuid,)).fetchone()
    return dict(row) if row else None
