"""Import puzzles from the public-domain (CC0) Lichess puzzle database.

Download lichess_db_puzzle.csv.zst from https://database.lichess.org/#puzzles, then:

    python -m chess_coach.import_puzzles lichess_db_puzzle.csv.zst
"""

import argparse
import csv
import io
import json
from collections.abc import Iterable
from compression import zstd
from pathlib import Path

import chess

from .config import settings

# lichess theme -> (our category, goal)
THEMES = {
    "pawnEndgame": ("סיומי חיילים", "win"),
    "rookEndgame": ("סיומי צריחים", "win"),
    "bishopEndgame": ("סיומי רצים", "win"),
    "knightEndgame": ("סיומי פרשים", "win"),
    "queenEndgame": ("סיומי מלכה", "win"),
    "fork": ("מזלג", "win"),
    "pin": ("ריתוק", "win"),
    "skewer": ("שיפוד", "win"),
    "mateIn1": ("מט ב-1", "mate"),
    "mateIn2": ("מט ב-2", "mate"),
    "mateIn3": ("מט ב-3", "mate"),
    "mateIn4": ("מט ב-4", "mate"),
    "mateIn5": ("מט ב-5 ומעלה", "mate"),
}


def convert(row: dict, theme: str) -> dict:
    """The CSV FEN is before the opponent's move; the puzzle starts after it."""
    category, goal = THEMES[theme]
    board = chess.Board(row["FEN"])
    moves = row["Moves"].split()
    board.push_uci(moves[0])
    return {
        "id": f"li-{row['PuzzleId']}",
        "category": category,
        "level": int(row["Rating"]),
        "title": f"Lichess {row['PuzzleId']}",
        "fen": board.fen(),
        "goal": goal,
        "moves": len(moves) // 2,
        "hint": "",
        "idea": "",
    }


def select(rows: Iterable[dict], themes: list[str], per_theme: int, min_popularity: int) -> list:
    """Up to per_theme well-liked puzzles of each theme, easiest first."""
    picked: dict[str, list[dict]] = {t: [] for t in themes}
    seen: set[str] = set()
    for row in rows:
        if int(row["Popularity"]) < min_popularity:
            continue
        tags = row["Themes"].split()
        for t in themes:
            if t in tags and len(picked[t]) < per_theme and row["PuzzleId"] not in seen:
                picked[t].append(convert(row, t))
                seen.add(row["PuzzleId"])
                break
        if all(len(v) >= per_theme for v in picked.values()):
            break
    return sorted((p for v in picked.values() for p in v), key=lambda p: p["level"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv_file", type=Path)
    ap.add_argument("--themes", nargs="+", default=list(THEMES), choices=list(THEMES))
    ap.add_argument("--per-theme", type=int, default=200)
    ap.add_argument("--min-popularity", type=int, default=80)
    args = ap.parse_args()
    opener = zstd.open if args.csv_file.suffix == ".zst" else io.open
    with opener(args.csv_file, "rt", encoding="utf-8", newline="") as fh:
        puzzles = select(csv.DictReader(fh), args.themes, args.per_theme, args.min_popularity)
    out = Path(settings.puzzles_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(puzzles, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(puzzles)} puzzles to {out}. Restart the server to load them.")


if __name__ == "__main__":
    main()
