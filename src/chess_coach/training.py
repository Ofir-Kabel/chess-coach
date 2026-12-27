"""Training: the puzzle library, move verdicts, and choosing what to practise next."""

import json
import random
import sqlite3
from functools import lru_cache
from pathlib import Path

import chess

from . import courses, db

CURATED = Path(__file__).with_name("curated.json")  # hand-written lessons and basic mates
LIBRARY = Path(__file__).with_name("library.json")  # built by import_puzzles

GOALS = ("win", "mate")
# a move that is not the engine's first choice still counts when it keeps the win
WIN_CP = 150
MAX_DROP = 5.0
# engine limits per position; only moves outside the known solution need the engine
DEPTH = 24
MAX_SECONDS = 1.5

START_RATING = 700
RATING_RANGE = (400, 2800)
K_NEW, K_SETTLED, NEW_ATTEMPTS = 48, 24, 20
WINDOW = 75  # first search radius around the target rating; doubles until something is found
DAY = 86_400
# days until a failed puzzle comes back, by clean solves since the failure; then it is retired
REVIEW_DAYS = (1, 3, 7)
MIN_ATTEMPTS = 5  # before a course's success rate says anything
PIECES = {name: i for i, name in enumerate(chess.PIECE_NAMES) if name}


@lru_cache
def load(extra_path: str | None = None) -> dict[str, dict]:
    """All puzzles keyed by id. An imported library replaces the bundled one."""
    extra = Path(extra_path) if extra_path else None
    library = extra if extra and extra.is_file() else LIBRARY
    puzzles = []
    for path in (CURATED, library):
        puzzles += json.loads(path.read_text(encoding="utf-8"))
    for p in puzzles:
        if "line" not in p:
            raise ValueError(f"{library} is in an old format; run import_puzzles again")
        board = chess.Board(p["fen"])
        p["color"] = "white" if board.turn else "black"
        p["moves"] = (len(p["line"]) + 1) // 2
        p["piece"] = chess.piece_name(board.piece_type_at(chess.parse_square(p["line"][0][:2])))
    return {p["id"]: p for p in puzzles}


@lru_cache
def by_course(extra_path: str | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {c.id: [] for c in courses.COURSES}
    for p in load(extra_path).values():
        for c in p["courses"]:
            out[c].append(p)
    return out


def public(puzzle: dict) -> dict:
    """What the page may see before the puzzle is solved (no solution, no spoilers)."""
    keys = ("id", "fen", "last", "rating", "goal", "moves", "color", "courses", "step", "title")
    return {k: puzzle[k] for k in keys if k in puzzle}


def script_fen(puzzle: dict, done: int) -> str:
    """Position in the known solution after `done` player moves and their replies."""
    board = chess.Board(puzzle["fen"])
    for uci in puzzle["line"][: 2 * done]:
        board.push_uci(uci)
    return board.fen()


def judge(goal: str, record: dict, remaining: int) -> str:
    """ "best", "good" (also reaches the goal) or "wrong", for a move outside the known solution.

    record is a review.move_record(); remaining counts the player moves left, this one included.
    """
    if goal not in GOALS:
        raise ValueError(f"Unknown puzzle goal {goal!r}")
    sign = 1 if record["color"] == "white" else -1
    score = record["eval_after"]
    is_best = record["uci"] == record["best_uci"]
    if goal == "mate":
        if score.get("winner") == record["color"]:
            return "best"
        in_time = "mate" in score and 0 < score["mate"] * sign <= remaining - 1
        if not in_time:
            return "wrong"
        return "best" if is_best else "good"
    if "winner" in score:
        return "good" if score["winner"] == record["color"] else "wrong"
    if "mate" in score:
        return "good" if score["mate"] * sign > 0 else "wrong"
    if score["cp"] * sign >= WIN_CP and (is_best or record["drop"] <= MAX_DROP):
        return "best" if is_best else "good"
    return "wrong"


# ---------- rating and progress ----------


def current_rating(conn: sqlite3.Connection) -> int:
    last = db.last_training_rating(conn)
    if last is not None:
        return last
    mine = db.latest_rating(conn)
    return START_RATING if mine is None else max(500, min(1500, mine + 50))


def rated(puzzle: dict) -> bool:
    return "set" not in puzzle  # ordered steps have no measured rating of their own


def new_rating(rating: int, puzzle_rating: int, clean: bool, attempts: int) -> int:
    expected = 1 / (1 + 10 ** ((puzzle_rating - rating) / 400))
    k = K_NEW if attempts < NEW_ATTEMPTS else K_SETTLED
    low, high = RATING_RANGE
    return max(low, min(high, round(rating + k * (clean - expected))))


def record(conn: sqlite3.Connection, puzzle: dict, course: str, clean: bool, now: int) -> dict:
    """Store one finished puzzle and return the rating change."""
    before = current_rating(conn)
    history = db.training_attempts(conn)
    # repeating a puzzle is practice, so only the first try moves the rating
    seen = any(a["puzzle_id"] == puzzle["id"] for a in history)
    after = before
    if rated(puzzle) and not seen:
        after = new_rating(before, puzzle["rating"], clean, len(history))
    db.add_training_attempt(conn, puzzle["id"], course, clean, after, now)
    return {"rating": after, "change": after - before}


def due(attempts: list[dict], now: int) -> list[str]:
    """Ids of failed puzzles whose next repetition has come, longest waiting first."""
    state: dict[str, tuple[int, int]] = {}  # id -> (clean solves since the failure, last time)
    for a in attempts:  # oldest first
        pid = a["puzzle_id"]
        if not a["clean"]:
            state[pid] = (0, a["ts"])
        elif pid in state:
            state[pid] = (state[pid][0] + 1, a["ts"])
    waiting = [
        (ts + REVIEW_DAYS[n] * DAY, pid) for pid, (n, ts) in state.items() if n < len(REVIEW_DAYS)
    ]
    return [pid for when, pid in sorted(waiting) if when <= now]


def overview(
    conn: sqlite3.Connection, extra_path: str | None, weaknesses: list[str], now: int
) -> dict:
    """Everything the training home page shows."""
    attempts = db.training_attempts(conn)
    library = load(extra_path)
    solved = {a["puzzle_id"] for a in attempts if a["clean"]}
    stats: dict[str, list[int]] = {}
    for a in attempts:
        for c in library.get(a["puzzle_id"], {}).get("courses", ()):
            stats.setdefault(c, []).append(a["clean"])
    rows = []
    for c in courses.COURSES:
        items = by_course(extra_path)[c.id]
        tries = stats.get(c.id, [])
        rows.append(
            {
                "id": c.id,
                "group": c.group,
                "title": c.title,
                "idea": c.idea,
                "total": len(items),
                "solved": sum(p["id"] in solved for p in items),
                "success": round(100 * sum(tries) / len(tries)) if tries else None,
                "attempts": len(tries),
            }
        )
    return {
        "rating": current_rating(conn),
        "total": len(library),
        "solved": len(solved & library.keys()),
        "due": sum(pid in library for pid in due(attempts, now)),
        "recommended": recommend(rows, weaknesses),
        "courses": rows,
    }


def recommend(rows: list[dict], weaknesses: list[str]) -> dict:
    """The weakest trained course, else the top weakness from the player's own games."""
    tried = [r for r in rows if r["attempts"] >= MIN_ATTEMPTS and r["success"] < 60]
    if tried:
        worst = min(tried, key=lambda r: r["success"])
        return {"course": worst["id"], "why": f"הצלחת כאן ב-{worst['success']}% מהתרגילים"}
    for tag in weaknesses:
        if tag in courses.FOR_WEAKNESS:
            return {"course": courses.FOR_WEAKNESS[tag], "why": "זו חולשה שחזרה במשחקים שלך"}
    return {"course": "mate-1", "why": "הבסיס של כל טקטיקה: לזהות מט"}


def next_puzzle(
    conn: sqlite3.Connection,
    extra_path: str | None,
    course: str,
    now: int,
    offset: int = 0,
    piece: str | None = None,
    after: str | None = None,
    rng: random.Random | None = None,
) -> dict | None:
    """The next puzzle for a course, or None when nothing fits."""
    library = load(extra_path)
    attempts = db.training_attempts(conn)
    if course == courses.REVIEW:
        ids = [pid for pid in due(attempts, now) if pid in library and pid != after]
        return library[ids[0]] if ids else None
    if course == courses.MIX:
        pool = [p for p in library.values() if rated(p)]
    elif course in courses.BY_ID:
        pool = by_course(extra_path)[course]
    else:
        raise ValueError(f"Unknown course {course!r}")
    if piece:
        pool = [p for p in pool if p["piece"] == piece]
    clean = {a["puzzle_id"] for a in attempts if a["clean"]}
    if course in courses.BY_ID and courses.BY_ID[course].ordered:
        return next_step(pool, clean, after)
    seen = {a["puzzle_id"] for a in attempts}
    fresh = [p for p in pool if p["id"] not in seen and p["id"] != after]
    candidates = fresh or [p for p in pool if p["id"] != after]
    if not candidates:
        return None
    target = current_rating(conn) + offset
    width = WINDOW
    while not (near := [p for p in candidates if abs(p["rating"] - target) <= width]):
        width *= 2
    return (rng or random).choice(near)


def next_step(pool: list[dict], clean: set[str], after: str | None) -> dict | None:
    """Ordered courses: the step after `after`, else the first one not solved yet."""
    if not pool:
        return None
    ids = [p["id"] for p in pool]
    if after in ids and ids.index(after) + 1 < len(pool):
        return pool[ids.index(after) + 1]
    return next((p for p in pool if p["id"] not in clean), pool[0])
