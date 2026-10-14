import pytest

from chess_coach import pgn

SCHOLAR = (
    '[Event "Live Chess"]\n[White "a"]\n[Black "b"]\n\n'
    "1. e4 {[%clk 0:09:58.1]} 1... e5 {[%clk 0:09:57]} 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0"
)


def test_moves_flatten_mainline() -> None:
    data = pgn.moves(SCHOLAR)
    ms = data["moves"]
    assert [m["san"] for m in ms] == ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]
    assert ms[0]["color"] == "white" and ms[1]["color"] == "black"
    assert ms[0]["from"] == "e2" and ms[0]["to"] == "e4"
    assert ms[0]["clock"] == pytest.approx(598.1)
    assert ms[-1]["check"] is True
    assert data["headers"]["White"] == "a"


def test_illegal_pgn_fails_loud() -> None:
    with pytest.raises(ValueError):
        pgn.moves("1. e4 e5 2. Ke5")
