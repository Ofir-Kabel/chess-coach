from pathlib import Path

import chess
import pytest

from chess_coach import explain_he, simulate, training
from chess_coach.config import settings
from chess_coach.engine import open_engine
from chess_coach.explore import Explorer


class Script:
    """Stands in for the engine: a fixed line and score, looked up by position."""

    def __init__(self, fen, line, score):
        self.at = {}
        board = chess.Board(fen)
        for i, uci in enumerate(line):
            self.at[board.fen()] = {"pv": line[i:], "score": score}
            board.push_uci(uci)
        self.end = {"pv": [], "score": score}

    def best(self, fen):
        return self.at.get(fen, self.end)


def after(fen, uci):
    board = chess.Board(fen)
    board.push_uci(uci)
    return board.fen()


def run(fen, uci, line, score):
    return simulate.run(fen, uci, Script(after(fen, uci), line, score))


def test_lost_piece_stops_the_line_right_there():
    fen = "4k3/8/8/3p4/8/8/8/2R1K3 w - - 0 1"
    res = run(fen, "c1c4", ["d5c4", "e1e2", "e8e7"], {"cp": -900})
    assert [s["san"] for s in res["steps"]] == ["dxc4"]
    assert res["steps"][0]["lost"]
    assert res["outcome"]["kind"] == "material"
    assert "איבדת צריח" in res["outcome"]["text"]


def test_an_even_exchange_is_not_a_loss():
    fen = "3rk3/8/8/8/8/8/3R4/3RK3 w - - 0 1"
    line = ["d8d5", "d1d5", "e8e7", "d5d1", "e7e6", "d1d2", "e6e5"]
    res = run(fen, "d2d5", line, {"cp": 0})
    assert res["outcome"]["kind"] == "missed"
    assert "איבדת" not in res["outcome"]["text"]


def test_mate_is_played_to_the_end():
    fen = "6k1/5ppp/8/8/8/r7/3R1PPP/6K1 w - - 0 1"
    res = run(fen, "d2d7", ["a3a1", "d7d1", "a1d1"], {"mate": -2})
    assert res["steps"][-1]["san"] == "Rxd1#"
    assert res["outcome"]["kind"] == "mated"
    assert "2 מהלכים" in res["outcome"]["text"]


def test_stalemate_has_no_steps_and_says_why():
    res = run("7k/8/6K1/8/8/8/5Q2/8 w - - 0 1", "f2f7", [], {"cp": 0})
    assert res["steps"] == []
    assert res["outcome"]["kind"] == "draw"
    assert "פט" in res["outcome"]["text"]


def test_opponent_promotion_is_reported():
    fen = "7k/8/8/8/8/8/p6K/8 w - - 0 1"
    res = run(fen, "h2h3", ["a2a1q", "h3g3"], {"cp": -900})
    assert "הכתיר רגלי למלכה" in res["outcome"]["text"]


def test_opponent_moves_are_told_from_the_players_side():
    board = chess.Board("4k3/8/8/8/8/8/r7/4K3 b - - 0 1")
    text = " ".join(explain_he.move_facts(board, chess.Move.from_uci("a2a1"), mine=False))
    assert "ולך יש" in text
    assert "ליריב" not in text


@pytest.mark.skipif(not Path(settings.stockfish_path).is_file(), reason="needs Stockfish")
def test_real_mistake_with_the_engine():
    trainer = Explorer(
        lambda: open_engine(settings.stockfish_path, 2), training.DEPTH, training.MAX_SECONDS
    )
    try:
        fen = "2k4r/ppp2Q2/8/4qp2/8/2N1pb1P/PP4P1/3R3K w - - 0 26"
        res = simulate.run(fen, "d1d6", trainer)
        assert res["outcome"]["kind"] == "mated"
        board = chess.Board(res["steps"][-1]["fen"])
        assert board.is_checkmate()
        for s in res["steps"]:
            assert s["text"]
    finally:
        trainer.close()


def test_line_ends_at_the_loss_and_not_after_a_later_even_exchange():
    fen = "8/8/1p6/8/P2k4/8/1K4P1/8 w - - 0 1"
    line = ["d4e3", "b2b3", "e3f2", "b3b4", "f2g2", "a4a5", "b6a5", "b4a5", "g2f3"]
    res = run(fen, "b2a2", ["d4e3", "a2b3", *line[2:]], {"cp": -200})
    assert res["steps"][-1]["san"] == "Kxg2"
    assert "איבדת רגלי" in res["outcome"]["text"]
