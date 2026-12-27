import random
from pathlib import Path

import chess
import pytest

from chess_coach import courses, db, explain_he, import_puzzles, training, training_play
from chess_coach.config import settings
from chess_coach.engine import open_engine
from chess_coach.explore import Explorer

needs_engine = pytest.mark.skipif(
    not Path(settings.stockfish_path).is_file(), reason="needs Stockfish"
)


def record(uci="a2a3", best="b2b4", color="white", after=None, drop=0.0):
    return {"uci": uci, "best_uci": best, "color": color, "eval_after": after, "drop": drop}


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    yield c
    c.close()


@pytest.mark.parametrize(
    ("goal", "rec", "remaining", "verdict"),
    [
        ("win", record(uci="b2b4", after={"cp": 400}), 1, "best"),
        ("win", record(uci="b2b4", after={"cp": 10}), 1, "wrong"),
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


# ---------- the library ----------


def test_every_solution_is_legal_and_reaches_its_goal():
    puzzles = training.load()
    assert len(puzzles) > 5000
    for p in puzzles.values():
        board = chess.Board(p["fen"])
        assert board.is_valid(), p["id"]
        assert p["goal"] in training.GOALS
        assert len(p["line"]) % 2 == 1, p["id"]
        assert p["courses"] and all(c in courses.BY_ID for c in p["courses"]), p["id"]
        assert len(p["alts"]) == p["moves"], p["id"]
        for uci in p["line"]:
            move = chess.Move.from_uci(uci)
            assert move in board.legal_moves, p["id"]
            board.push(move)
        assert p["goal"] != "mate" or board.is_checkmate(), p["id"]


def test_every_course_has_puzzles_and_beginner_ones():
    for course, items in training.by_course().items():
        assert len(items) >= 10, course
        assert min(p["rating"] for p in items) < 1000, course


def test_mate_ladder_steps_go_one_move_back():
    ladder = training.by_course()["mate-ladder"]
    for a, b in zip(ladder, ladder[1:], strict=False):
        if a["set"] == b["set"]:
            assert b["step"] == a["step"] + 1
            assert b["line"][2:] == a["line"]
        else:
            assert b["step"] == 1


def test_public_hides_the_solution():
    p = next(iter(training.load().values()))
    assert not {"line", "alts", "notes", "piece"} & training.public(p).keys()


# ---------- explanations ----------


def test_explanations_only_claim_what_is_on_the_board():
    for p in training.load().values():
        board = chess.Board(p["fen"])
        for uci in p["line"]:
            move = chess.Move.from_uci(uci)
            text = " ".join(explain_he.move_facts(board, move))
            them = not board.turn
            board.push(move)
            assert ("מט!" in text) == board.is_checkmate(), p["id"]
            if "(Pin)" in text:
                assert any(
                    board.is_pinned(them, s) for s in chess.SQUARES if board.color_at(s) == them
                )
            if "שח כפול" in text and not board.is_checkmate():
                assert len(board.checkers()) == 2, p["id"]
        assert all(step["text"] for step in explain_he.solution_steps(p))


def test_pin_is_not_claimed_for_a_free_piece():
    board = chess.Board("6k1/8/8/8/8/8/1P4b1/RN4K1 b - - 0 1")
    assert "Pin" not in " ".join(explain_he.move_facts(board, chess.Move.from_uci("g2e4")))


def test_real_pin_is_named():
    board = chess.Board("4k3/8/2n5/8/8/8/8/4KB2 w - - 0 1")
    assert "(Pin)" in " ".join(explain_he.move_facts(board, chess.Move.from_uci("f1b5")))


def test_hints_do_not_give_the_move():
    p = training.load()["idea-breakthrough"]
    hints = explain_he.hints(p, "רעיון", 0)
    assert len(hints) == 3
    assert "b6" not in " ".join(hints)


def test_stalemate_is_explained():
    rec = {
        "color": "white",
        "fen_before": "7k/8/6K1/8/8/8/5Q2/8 w - - 0 1",
        "fen_after": "7k/5Q2/6K1/8/8/8/8/8 b - - 1 1",
        "uci": "f2f7",
        "reply_pv": [],
        "eval_after": {"cp": 0},
    }
    assert "פט" in explain_he.why_wrong(rec, "mate", 1)[0]


# ---------- playing ----------


class NoEngine:
    def play(self, *_args):
        raise AssertionError("a known solution must not need the engine")


def test_known_solution_plays_through_without_the_engine():
    p = training.load()["idea-breakthrough"]
    fen = p["fen"]
    for done in range(p["moves"]):
        res = training_play.play(p, fen, p["line"][2 * done], done, NoEngine())
        assert res["verdict"] == "best"
        assert res["solved"] == (done == p["moves"] - 1)
        if res["reply"]:
            fen = res["reply"]["fen"]


def test_illegal_move_is_rejected():
    p = training.load()["idea-breakthrough"]
    with pytest.raises(ValueError, match="not legal"):
        training_play.play(p, p["fen"], "h2h5", 0, NoEngine())


@needs_engine
def test_wrong_and_alternative_moves_use_the_engine():
    trainer = Explorer(
        lambda: open_engine(settings.stockfish_path, 2), training.DEPTH, training.MAX_SECONDS
    )
    try:
        p = training.load()["idea-shoulder"]
        bad = training_play.play(p, p["fen"], "c2b3", 0, trainer)
        assert (bad["verdict"], bad["solved"]) == ("wrong", False)
        assert bad["reply"]["uci"] == "c5d4"
        assert bad["text"]
        p = training.load()["idea-opposition"]
        other = training_play.play(p, p["fen"], "d5d6", 0, trainer)
        assert other["verdict"] in ("good", "best")
    finally:
        trainer.close()


# ---------- rating, repetition, choice ----------


def test_rating_moves_with_results_and_only_on_the_first_try(conn):
    p = next(p for p in training.load().values() if training.rated(p))
    start = training.current_rating(conn)
    assert start == training.START_RATING
    first = training.record(conn, p, "mix", False, 0)
    assert first["change"] < 0
    assert training.record(conn, p, "mix", True, 1)["change"] == 0


def test_failed_puzzles_come_back_and_then_retire():
    day = training.DAY
    fail = {"puzzle_id": "x", "clean": 0, "ts": 0}
    assert training.due([fail], day - 1) == []
    assert training.due([fail], day) == ["x"]
    history = [fail]
    now = 0
    for wait in training.REVIEW_DAYS:
        now += wait * day
        assert training.due(history, now) == ["x"]
        history.append({"puzzle_id": "x", "clean": 1, "ts": now})
    assert training.due(history, now + 100 * day) == []


def test_next_puzzle_is_near_the_rating_and_not_repeated(conn):
    rng = random.Random(1)
    p = training.next_puzzle(conn, None, "fork", 0, rng=rng)
    assert "fork" in p["courses"]
    assert abs(p["rating"] - training.START_RATING) <= 300
    training.record(conn, p, "fork", True, 0)
    for _ in range(50):
        assert training.next_puzzle(conn, None, "fork", 0, rng=rng)["id"] != p["id"]


def test_piece_filter_and_unknown_course(conn):
    p = training.next_puzzle(conn, None, "fork", 0, piece="knight")
    assert p["piece"] == "knight"
    with pytest.raises(ValueError, match="Unknown course"):
        training.next_puzzle(conn, None, "nope", 0)


def test_ordered_course_walks_step_by_step(conn):
    first = training.next_puzzle(conn, None, "pawn-ideas", 0)
    assert first["step"] == 1
    assert training.next_puzzle(conn, None, "pawn-ideas", 0, after=first["id"])["step"] == 2


def test_overview_and_recommendation(conn):
    home = training.overview(conn, None, ["allowed_fork"], 0)
    assert home["recommended"]["course"] == "fork"
    assert home["total"] == len(training.load())
    assert all(c["total"] for c in home["courses"])


# ---------- import ----------


def test_import_starts_after_the_opponent_move():
    row = (
        "x1",
        "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1",
        ["g8h8", "d1d8"],
        600,
        ["mate", "mateIn1"],
    )
    (p,) = import_puzzles.select([row])
    assert (p["goal"], p["line"], p["last"]) == ("mate", ["d1d8"], "g8h8")
    assert p["fen"].startswith("7k/")
    assert p["courses"] == ["mate-1"]


@needs_engine
def test_import_check_drops_a_wrong_solution():
    good = {"fen": "7k/5ppp/8/8/8/8/5PPP/3R2K1 w - - 1 2", "line": ["d1d8"], "goal": "mate"}
    eng = open_engine(settings.stockfish_path, 1)
    try:
        assert import_puzzles.check(eng, good)
        assert import_puzzles.check(eng, {**good, "line": ["d1d7"]}) is None
    finally:
        eng.quit()
