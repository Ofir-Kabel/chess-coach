from pathlib import Path

import chess
import pytest

from chess_coach import engine, explain, explore
from chess_coach.config import settings

needs_engine = pytest.mark.skipif(
    not Path(settings.stockfish_path).is_file(), reason="Stockfish not installed"
)

AFTER_F3_E5 = "rnbqkbnr/pppp1ppp/8/4p3/8/5P2/PPPPP1PP/RNBQKBNR w KQkq - 0 2"


def test_legal_dests_start_position() -> None:
    dests = explore.legal_dests(chess.STARTING_FEN)
    assert sorted(dests["e2"]) == ["e3", "e4"]
    assert sorted(dests["g1"]) == ["f3", "h3"]


def test_legal_dests_lists_promotion_square_once() -> None:
    assert explore.legal_dests("8/P7/8/8/8/8/8/k6K w - - 0 1")["a7"] == ["a8"]


def test_invalid_fen_fails_loud() -> None:
    with pytest.raises(ValueError, match="Invalid position"):
        explore.legal_dests("not a fen")


def test_illegal_move_is_rejected_before_the_engine_is_used() -> None:
    def no_engine():
        raise AssertionError("engine must not be opened for an illegal move")

    ex = explore.Explorer(no_engine, depth=6, max_seconds=0.5)
    with pytest.raises(ValueError, match="Illegal move e2e5"):
        ex.play(chess.STARTING_FEN, "e2e5", "white", 1, None)


@needs_engine
def test_play_flags_a_blunder_and_shows_where_it_leads() -> None:
    ex = explore.Explorer(
        lambda: engine.open_engine(settings.stockfish_path, 1), depth=8, max_seconds=1.0
    )
    try:
        out = ex.play(AFTER_F3_E5, "g2g4", "white", 3, None)
    finally:
        ex.close()
    rec = out["move"]
    assert rec["cls"] == "blunder"
    assert rec["reply_pv"][0] == "d8h4"  # Qh4#
    assert out["over"] is None
    assert "d8" in out["dests"]
    assert any("checkmate" in text for text in rec["explain"]["reasons"])
    assert rec["explain"]["why_best"]["reasons"]


def test_weakest_piece_names_the_passive_knight_and_better_squares() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/N3K3 w - - 0 1")
    weak = explain.weakest_piece(board, chess.WHITE, "endgame")
    assert (weak["piece"], weak["square"], weak["mobility"]) == ("knight", "a1", 2)
    assert "edge" in weak["why"]
    assert "b3" in [idea["to"] for idea in weak["ideas"]]


def test_no_weak_piece_when_everything_is_active() -> None:
    assert (
        explain.weakest_piece(chess.Board(), chess.WHITE, "opening") is not None
    )  # Ng1/Nb1/Bc1...
    board = chess.Board("4k3/8/8/3Q4/8/2N5/8/4K3 w - - 0 1")
    assert explain.weakest_piece(board, chess.WHITE, "endgame") is None


def test_why_move_explains_taking_a_free_pawn() -> None:
    board = chess.Board("4k3/8/8/3p4/8/8/8/3RK3 w - - 0 1")
    reasons = explain.why_move(
        board, chess.Move.from_uci("d1d5"), ["d1d5"], {"cp": 100}, chess.WHITE, "your", "endgame"
    )
    assert reasons[0] == "It takes the pawn on d5, which was undefended."


def test_why_move_says_when_a_pawn_move_frees_a_bishop() -> None:
    board = chess.Board("4k3/8/8/8/8/3P4/8/2B1K3 w - - 0 1")
    # c1 bishop is blocked by the d2... use b-pawn shape: pawn on d2 blocks c1-h6 diagonal
    board = chess.Board("4k3/8/8/8/8/8/3P4/2B1K3 w - - 0 1")
    reasons = explain.why_move(
        board, chess.Move.from_uci("d2d4"), ["d2d4"], {"cp": 20}, chess.WHITE, "your", "middlegame"
    )
    assert any("opens up the bishop on c1" in r for r in reasons)


def test_reply_text_names_the_opponents_checkmate() -> None:
    board = chess.Board(AFTER_F3_E5)
    board.push_uci("g2g4")
    text = explain.reply_text(board, ["d8h4"], {"mate": -1}, chess.WHITE, "opening")
    assert text == "This lets the opponent play Qh4#. Qh4# delivers checkmate."


def test_blocked_rook_is_not_called_undeveloped() -> None:
    board = chess.Board("4k3/8/8/8/8/8/P7/R3K3 w - - 0 1")
    weak = explain.weakest_piece(board, chess.WHITE, "middlegame")
    assert weak["piece"] == "rook"
    assert "own pawn" in weak["why"]
    assert "developed" not in weak["why"]
