"""Training puzzles: load them and judge each move the player makes with the engine review."""

import json
from functools import lru_cache
from pathlib import Path

BUNDLED = Path(__file__).with_name("puzzles.json")

GOALS = ("win", "mate")
# engine limits per position; one move needs up to three positions
DEPTH = 24
MAX_SECONDS = 1.5
# a move that is not the engine's first choice still counts when it keeps the win
WIN_CP = 150
MAX_DROP = 5.0


@lru_cache
def load(extra_path: str | None = None) -> dict[str, dict]:
    """Bundled puzzles plus the imported ones, keyed by id."""
    puzzles = json.loads(BUNDLED.read_text(encoding="utf-8"))
    if extra_path and Path(extra_path).is_file():
        puzzles += json.loads(Path(extra_path).read_text(encoding="utf-8"))
    return {p["id"]: p for p in puzzles}


def public(puzzle: dict) -> dict:
    """What the page may see before the puzzle is solved: not the idea (a spoiler)."""
    return {k: v for k, v in puzzle.items() if k != "idea"}


def judge(goal: str, record: dict, remaining: int) -> str:
    """ "best", "good" (also reaches the goal) or "wrong".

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
    if is_best:
        return "best"
    if "winner" in score:
        return "good" if score["winner"] == record["color"] else "wrong"
    if "mate" in score:
        return "good" if score["mate"] * sign > 0 else "wrong"
    keeps = score["cp"] * sign >= WIN_CP and record["drop"] <= MAX_DROP
    return "good" if keeps else "wrong"
