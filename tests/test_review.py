import pytest

from chess_coach import pgn, review
from tests.test_pgn import SCHOLAR


def line(uci: str, score: dict, *rest: str) -> dict:
    return {"score": score, "pv": [uci, *rest]}


def test_win_pct() -> None:
    assert review.win_pct({"cp": 0}, "white") == pytest.approx(50)
    assert review.win_pct({"cp": 300}, "white") > 75
    assert review.win_pct({"cp": 300}, "black") == pytest.approx(
        100 - review.win_pct({"cp": 300}, "white")
    )
    assert review.win_pct({"mate": 2}, "white") == 100
    assert review.win_pct({"mate": -2}, "white") == 0
    assert review.win_pct({"mate": 0, "winner": "black"}, "black") == 100


@pytest.mark.parametrize(
    ("drop", "expected"),
    [(0.5, "excellent"), (3, "good"), (7, "inaccuracy"), (15, "mistake"), (40, "blunder")],
)
def test_classify_thresholds(drop: float, expected: str) -> None:
    assert review.classify(drop, is_best=False, only_move=False) == expected


def test_move_accuracy_bounds() -> None:
    assert review.move_accuracy(0) == pytest.approx(100, abs=0.1)
    assert review.move_accuracy(100) == 0


def scholar_positions() -> list[dict]:
    """Hand-made engine output for the scholar's mate: 3...Nf6?? allows Qxf7#."""
    played = ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"]
    positions = []
    for i, uci in enumerate(played):
        best = "g7g6" if uci == "g8f6" else uci
        score = {"mate": 1} if i == 6 else {"cp": 30}
        positions.append({"score": score, "lines": [line(best, score), line("a2a3", {"cp": 0})]})
    positions.append({"score": {"mate": 0, "winner": "white"}, "lines": []})
    return positions


def test_build_flags_the_blunder_and_finds_best_move() -> None:
    parsed = pgn.moves(SCHOLAR)
    rv = review.build(parsed["start_fen"], parsed["moves"], scholar_positions())
    nf6 = rv["moves"][5]
    assert nf6["san"] == "Nf6"
    assert nf6["cls"] == "blunder"
    assert nf6["best_san"] == "g6"
    assert rv["moves"][6]["cls"] == "best"  # only winning move, but a capture is not "great"
    assert rv["summary"]["black"]["counts"]["blunder"] == 1
    assert rv["summary"]["white"]["accuracy"] > rv["summary"]["black"]["accuracy"]


def test_build_rejects_mismatched_lengths() -> None:
    parsed = pgn.moves(SCHOLAR)
    with pytest.raises(ValueError, match="Expected 8 positions"):
        review.build(parsed["start_fen"], parsed["moves"], scholar_positions()[:-1])
