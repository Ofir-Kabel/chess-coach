"""SQLite storage for games and analysis results."""

import json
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
CREATE TABLE IF NOT EXISTS analysis (
    uuid TEXT PRIMARY KEY REFERENCES games(uuid),
    depth INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    my_accuracy REAL,
    positions TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS archives (
    url TEXT PRIMARY KEY,
    fetched_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS training_attempts (
    id INTEGER PRIMARY KEY,
    puzzle_id TEXT NOT NULL,
    course TEXT NOT NULL,
    clean INTEGER NOT NULL,
    rating INTEGER NOT NULL,
    ts INTEGER NOT NULL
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
    cols = ", ".join(f"g.{c}" for c in GAME_COLUMNS if c != "pgn")
    rows = conn.execute(
        f"SELECT {cols}, a.my_accuracy AS accuracy FROM games g "
        "LEFT JOIN analysis a ON a.uuid = g.uuid "
        "ORDER BY g.end_time DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    return [dict(r) for r in rows]


def save_analysis(
    conn: sqlite3.Connection,
    uuid: str,
    depth: int,
    positions: list[dict],
    my_accuracy: float | None,
    now: int,
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO analysis (uuid, depth, created_at, my_accuracy, positions) "
        "VALUES (?, ?, ?, ?, ?)",
        (uuid, depth, now, my_accuracy, json.dumps(positions)),
    )
    conn.commit()


def get_analysis(conn: sqlite3.Connection, uuid: str) -> dict | None:
    row = conn.execute("SELECT * FROM analysis WHERE uuid = ?", (uuid,)).fetchone()
    if row is None:
        return None
    return {**dict(row), "positions": json.loads(row["positions"])}


def unanalyzed_uuids(conn: sqlite3.Connection, limit: int) -> list[str]:
    rows = conn.execute(
        "SELECT g.uuid FROM games g LEFT JOIN analysis a ON a.uuid = g.uuid "
        "WHERE a.uuid IS NULL ORDER BY g.end_time DESC LIMIT ?",
        (limit,),
    )
    return [r["uuid"] for r in rows]


def get_game(conn: sqlite3.Connection, uuid: str) -> dict | None:
    row = conn.execute("SELECT * FROM games WHERE uuid = ?", (uuid,)).fetchone()
    return dict(row) if row else None


def latest_rating(conn: sqlite3.Connection) -> int | None:
    row = conn.execute(
        "SELECT my_rating FROM games WHERE my_rating IS NOT NULL ORDER BY end_time DESC LIMIT 1"
    ).fetchone()
    return row["my_rating"] if row else None


def add_training_attempt(
    conn: sqlite3.Connection, puzzle_id: str, course: str, clean: bool, rating: int, now: int
) -> None:
    conn.execute(
        "INSERT INTO training_attempts (puzzle_id, course, clean, rating, ts) "
        "VALUES (?, ?, ?, ?, ?)",
        (puzzle_id, course, int(clean), rating, now),
    )
    conn.commit()


def training_attempts(conn: sqlite3.Connection) -> list[dict]:
    """Every finished training puzzle, oldest first."""
    return [dict(r) for r in conn.execute("SELECT * FROM training_attempts ORDER BY id")]


def last_training_rating(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT rating FROM training_attempts ORDER BY id DESC LIMIT 1").fetchone()
    return row["rating"] if row else None
