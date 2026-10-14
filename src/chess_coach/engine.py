"""Run Stockfish over every position of a game and keep the raw engine output."""

from collections.abc import Callable
from pathlib import Path

import chess
import chess.engine

from . import pgn

MULTIPV = 3
PV_LENGTH = 8


def score_dict(score: chess.engine.PovScore) -> dict:
    """White-POV score as {"cp": int} or {"mate": int}. Mate 0 = side to move is mated."""
    white = score.white()
    if white.is_mate():
        return {"mate": white.mate()}
    return {"cp": white.score()}


def terminal_score(board: chess.Board) -> dict:
    if board.is_checkmate():
        # side to move is mated: sign shows who won (+ = white won)
        return {"mate": 0, "winner": "black" if board.turn == chess.WHITE else "white"}
    return {"cp": 0}


def analyse_position(
    eng: chess.engine.SimpleEngine, board: chess.Board, depth: int, max_seconds: float
) -> dict:
    if board.is_game_over(claim_draw=False):
        return {"score": terminal_score(board), "lines": []}
    infos = eng.analyse(board, chess.engine.Limit(depth=depth, time=max_seconds), multipv=MULTIPV)
    lines = [
        {"score": score_dict(i["score"]), "pv": [m.uci() for m in i["pv"][:PV_LENGTH]]}
        for i in infos
        if i.get("pv")
    ]
    if not lines:
        raise RuntimeError(f"Engine returned no lines for {board.fen()}")
    return {"score": lines[0]["score"], "lines": lines}


def analyse_game(
    eng: chess.engine.SimpleEngine,
    pgn_text: str,
    depth: int,
    max_seconds: float,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[dict]:
    """One entry per position: index 0 is the start, index i is after ply i."""
    game = pgn.parse(pgn_text)
    board = game.board()
    nodes = list(game.mainline())
    total = len(nodes) + 1
    out = [analyse_position(eng, board, depth, max_seconds)]
    if on_progress:
        on_progress(1, total)
    for k, node in enumerate(nodes, start=2):
        board.push(node.move)
        out.append(analyse_position(eng, board, depth, max_seconds))
        if on_progress:
            on_progress(k, total)
    return out


def open_engine(path: str | Path, threads: int, hash_mb: int = 128) -> chess.engine.SimpleEngine:
    if not Path(path).is_file():
        raise FileNotFoundError(
            f"Stockfish not found at {path}. Download it (see README) or set STOCKFISH_PATH."
        )
    eng = chess.engine.SimpleEngine.popen_uci(str(path))
    eng.configure({"Threads": threads, "Hash": hash_mb})
    return eng
