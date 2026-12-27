"""Build the training library from the public-domain (CC0) Lichess puzzle database.

    python -m chess_coach.import_puzzles SOURCE [--scale 2]

SOURCE is lichess_db_puzzle.csv or .csv.zst from https://database.lichess.org/#puzzles, or a
folder of JSON files with rows of [id, fen, moves, rating, themes]. Every puzzle is checked with
Stockfish and dropped when the engine disagrees with the published solution.
"""

import argparse
import csv
import io
import json
from collections.abc import Iterable, Iterator
from compression import zstd
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chess
import chess.engine

from . import engine
from .config import settings
from .courses import COURSES
from .training import LIBRARY

# rating band -> puzzles kept per course (the low bands are what a club beginner plays through)
BANDS = ((700, 70), (1000, 80), (1400, 80), (1900, 60), (3500, 25))
LADDERS = ((3, 40), (4, 40), (5, 30))  # (mate in N, how many ladders)
SKIP = {"equality", "underPromotion"}
CHECK_DEPTH = 13
CHECK_SECONDS = 2.0
WINNING_CP = 120
MATE_SCORE = 100_000


def read_source(path: Path) -> Iterator[tuple[str, str, list[str], int, list[str]]]:
    """(id, fen before the opponent's move, moves, rating, themes) for every puzzle."""
    if path.is_dir():
        files = sorted(path.glob("r*.json"))
        if not files:
            raise FileNotFoundError(f"No r*.json puzzle files in {path}")
        for f in files:
            for pid, fen, moves, rating, themes in json.loads(f.read_text(encoding="utf-8")):
                yield pid, fen, moves.split(), int(rating), themes.split()
        return
    opener = zstd.open if path.suffix == ".zst" else io.open
    with opener(path, "rt", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if int(row["Popularity"]) >= 85 and int(row["NbPlays"]) >= 300:
                yield (
                    row["PuzzleId"],
                    row["FEN"],
                    row["Moves"].split(),
                    int(row["Rating"]),
                    row["Themes"].split(),
                )


def convert(pid: str, fen: str, moves: list[str], rating: int, themes: list[str]) -> dict:
    """The source FEN is before the opponent's move; the puzzle starts after it."""
    board = chess.Board(fen)
    board.push_uci(moves[0])
    return {
        "id": pid,
        "fen": board.fen(),
        "last": moves[0],
        "line": moves[1:],
        "rating": rating,
        "goal": "mate" if "mate" in themes else "win",
        "courses": [c.id for c in COURSES if set(c.themes) & set(themes)],
    }


def band(rating: int) -> int:
    return next(i for i, (top, _) in enumerate(BANDS) if rating < top)


def select(rows: Iterable[tuple], scale: float = 1.0) -> list[dict]:
    """Fill every course and rating band up to its quota."""
    room = {(c.id, b): int(n * scale) for c in COURSES for b, (_, n) in enumerate(BANDS)}
    picked = []
    for pid, fen, moves, rating, themes in rows:
        if SKIP & set(themes) or len(moves) < 2 or len(moves) % 2:
            continue
        b = band(rating)
        ids = [c.id for c in COURSES if set(c.themes) & set(themes)]
        if not any(room[i, b] > 0 for i in ids):
            continue
        for i in ids:
            room[i, b] -= 1
        picked.append(convert(pid, fen, moves, rating, themes))
    return picked


def numeric(score: chess.engine.PovScore, pov: chess.Color) -> int:
    return score.pov(pov).score(mate_score=MATE_SCORE)


def check(eng: chess.engine.SimpleEngine, puzzle: dict) -> dict | None:
    """The puzzle with the runner-up move at each step ("alts"), or None if it does not hold up."""
    board = chess.Board(puzzle["fen"])
    pov = board.turn
    steps = (len(puzzle["line"]) + 1) // 2
    alts = []
    limit = chess.engine.Limit(depth=CHECK_DEPTH, time=CHECK_SECONDS)
    for i, uci in enumerate(puzzle["line"]):
        move = chess.Move.from_uci(uci)
        if move not in board.legal_moves:
            return None
        if i % 2 == 0:
            if move.promotion not in (None, chess.QUEEN):
                return None  # the board always promotes to a queen
            left = steps - i // 2
            infos = eng.analyse(board, limit, multipv=2)
            scores = {info["pv"][0].uci(): numeric(info["score"], pov) for info in infos}
            mine = scores.get(uci)
            if mine is None:
                info = eng.analyse(board, limit, root_moves=[move])
                mine = numeric(info["score"], pov)
            if puzzle["goal"] == "mate":
                if mine < MATE_SCORE - left:
                    return None
            elif mine < WINNING_CP or max(scores.values()) - mine > 80 and mine < 900:
                return None
            other = next(((u, s) for u, s in scores.items() if u != uci), None)
            alts.append(other)
        board.push(move)
    if puzzle["goal"] == "mate" and not board.is_checkmate():
        return None
    return {**puzzle, "alts": alts}


def ladders(puzzles: list[dict]) -> list[dict]:
    """Forced mates cut into steps: mate in 1 first, then the same line one move earlier."""
    out = []
    for n, count in LADDERS:
        found = [p for p in puzzles if p["goal"] == "mate" and len(p["line"]) == 2 * n - 1]
        for p in sorted(found, key=lambda p: p["rating"])[:count]:
            for step in range(1, n + 1):
                skip = 2 * (n - step)
                board = chess.Board(p["fen"])
                for uci in p["line"][:skip]:
                    board.push_uci(uci)
                out.append(
                    {
                        "id": f"{p['id']}-{step}",
                        "fen": board.fen(),
                        "last": p["line"][skip - 1] if skip else p["last"],
                        "line": p["line"][skip:],
                        "rating": p["rating"],
                        "goal": "mate",
                        "courses": ["mate-ladder"],
                        "alts": p["alts"][n - step :],
                        "set": p["id"],
                        "step": step,
                    }
                )
    return out


def verify(puzzles: list[dict], workers: int) -> list[dict]:
    def run(chunk: list[dict]) -> list[dict | None]:
        eng = engine.open_engine(settings.stockfish_path, 1, 64)
        try:
            return [check(eng, p) for p in chunk]
        finally:
            eng.quit()

    chunks = [puzzles[i::workers] for i in range(workers)]
    with ThreadPoolExecutor(workers) as pool:
        return [p for part in pool.map(run, chunks) for p in part if p]


def write(puzzles: list[dict], out: Path) -> None:
    rows = sorted(puzzles, key=lambda p: (p.get("set") is not None, p["rating"], p["id"]))
    lines = ",\n".join(json.dumps(p, separators=(",", ":")) for p in rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"[\n{lines}\n]\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path)
    ap.add_argument("--scale", type=float, default=1.0, help="multiply the puzzles per course")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--bundled", action="store_true", help="overwrite the library in the package")
    args = ap.parse_args()
    chosen = select(read_source(args.source), args.scale)
    good = verify(chosen, args.workers)
    steps = ladders(good)
    out = LIBRARY if args.bundled else Path(settings.puzzles_path)
    write(good + steps, out)
    print(f"{len(good)} of {len(chosen)} puzzles passed the engine check, plus {len(steps)} steps.")
    print(f"Wrote {out}. Restart the server to load them.")


if __name__ == "__main__":
    main()
