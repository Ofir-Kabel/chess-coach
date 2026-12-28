"""Try-a-different-move mode: legal moves and on-demand engine feedback for any position."""

import contextlib
import threading
from collections.abc import Callable

import chess
import chess.engine

from . import engine, explain, review

CACHE_SIZE = 512


def legal_dests(fen: str) -> dict[str, list[str]]:
    """{from-square: [to-squares]} for the side to move, the format chessground expects."""
    board = parse_board(fen)
    dests: dict[str, list[str]] = {}
    for move in board.legal_moves:
        targets = dests.setdefault(chess.square_name(move.from_square), [])
        to = chess.square_name(move.to_square)
        if to not in targets:  # promotions give four moves to the same square
            targets.append(to)
    return dests


def parse_board(fen: str) -> chess.Board:
    try:
        return chess.Board(fen)
    except ValueError as exc:
        raise ValueError(f"Invalid position: {exc}") from exc


class Explorer:
    def __init__(
        self,
        engine_factory: Callable[[], chess.engine.SimpleEngine],
        depth: int,
        max_seconds: float,
    ) -> None:
        self.engine_factory = engine_factory
        self.depth = depth
        self.max_seconds = max_seconds
        self.lock = threading.Lock()
        self.eng: chess.engine.SimpleEngine | None = None
        self.cache: dict[str, dict] = {}

    def close(self) -> None:
        with self.lock:
            if self.eng is not None:
                # the process may already be gone, which is what we want here
                with contextlib.suppress(chess.engine.EngineError):
                    self.eng.quit()
                self.eng = None

    def _analyse(self, fen: str) -> dict:
        with self.lock:
            hit = self.cache.get(fen)
            if hit is not None:
                return hit
            if self.eng is None:
                self.eng = self.engine_factory()
            try:
                result = engine.analyse_position(
                    self.eng, chess.Board(fen), self.depth, self.max_seconds
                )
            except chess.engine.EngineTerminatedError:
                self.eng = None  # reopen on the next request
                raise
            if len(self.cache) >= CACHE_SIZE:
                self.cache.pop(next(iter(self.cache)))
            self.cache[fen] = result
            return result

    def best(self, fen: str) -> dict:
        """The engine's first line from a position that is not over: {"score", "pv"}."""
        return self._analyse(fen)["lines"][0]

    def play(self, fen: str, uci: str, my_color: str, ply: int, prev_cls: str | None) -> dict:
        board = parse_board(fen)
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as exc:
            raise ValueError(f"Invalid move {uci!r}") from exc
        if move not in board.legal_moves:
            raise ValueError(f"Illegal move {uci} in position {fen}")
        color = "white" if board.turn == chess.WHITE else "black"
        san = board.san(move)
        after = board.copy(stack=False)
        after.push(move)
        fen_after = after.fen()
        rec = review.move_record(
            ply=ply,
            color=color,
            san=san,
            uci=uci,
            fen_before=fen,
            fen_after=fen_after,
            before=self._analyse(fen),
            after=self._analyse(fen_after),
            prev_cls=prev_cls,
        )
        rec["explain"] = explain.explain_move(rec, my_color, None)
        over = None
        if after.is_checkmate():
            over = "checkmate"
        elif after.is_game_over():
            over = "draw"
        return {
            "move": rec,
            "fen": fen_after,
            "dests": legal_dests(fen_after),
            "over": over,
            "check": after.is_check(),
        }
