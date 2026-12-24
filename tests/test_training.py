import chess
import pytest

from chess_coach import import_puzzles, training
from chess_coach.config import settings
from chess_coach.engine import open_engine
from chess_coach.explore import Explorer


def record(uci="a2a3", best="b2b4", color="white", after=None, drop=0.0):
    return {"uci": uci, "best_uci": best, "color": color, "eval_after": after, "drop": drop}


@pytest.mark.parametrize(
    ("goal", "rec", "remaining", "verdict"),
    [
        ("win", record(uci="b2b4", after={"cp": 10}), 1, "best"),
        ("win", record(after={"cp": 400}), 1, "good"),
        ("win", record(after={"cp": 0}, drop=30), 1, "wrong"),
        ("win", record(color="black", after={"cp": -400}), 1, "good"),
        ("mate", record(after={"mate": 2}), 3, "good"),
        ("mate", record(after={"mate": 3}), 3, "wrong"),
        ("mate", record(uci="b2b4", after={"cp": 900}), 3, "wrong"),
        ("mate", record(after={"mate": 0, "winner": "white"}), 1, "best"),
        ("mate", record(color="black", after={"mate": -1}), 2, "good"),
    ],
)
def test_judge(goal, rec, remaining, verdict):
    assert training.judge(goal, rec, remaining) == verdict


def test_bundled_puzzles_are_valid():
    puzzles = training.load()
    assert puzzles
    for p in puzzles.values():
        assert chess.Board(p["fen"]).is_valid(), p["id"]
        assert p["goal"] in training.GOALS
        assert p["moves"] >= 1
        assert "idea" not in training.public(p)


def test_import_starts_after_the_opponent_move():
    row = {
        "PuzzleId": "x1",
        "FEN": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1",
        "Moves": "g8h8 d1d8",
        "Rating": "600",
        "Popularity": "95",
        "Themes": "mateIn1 short",
    }
    (p,) = import_puzzles.select([row], ["mateIn1"], per_theme=5, min_popularity=80)
    assert (p["goal"], p["moves"]) == ("mate", 1)
    assert p["fen"].startswith("7k/")


@pytest.mark.skipif(
    not __import__("pathlib").Path(settings.stockfish_path).is_file(), reason="needs Stockfish"
)
def test_bundled_puzzles_are_solvable_by_the_engine():
    trainer = Explorer(
        lambda: open_engine(settings.stockfish_path, 2), training.DEPTH, training.MAX_SECONDS
    )
    try:
        for p in training.load().values():
            fen, color = p["fen"], "white" if p["fen"].split()[1] == "w" else "black"
            for done in range(p["moves"]):
                best = trainer._analyse(fen)["lines"][0]["pv"][0]
                res = trainer.play(fen, best, color, done + 1, None)
                remaining = p["moves"] - done
                assert training.judge(p["goal"], res["move"], remaining) != "wrong", p["id"]
                if res["over"]:
                    break
                board = chess.Board(res["fen"])
                board.push_uci(res["move"]["reply_pv"][0])
                fen = board.fen()
    finally:
        trainer.close()
