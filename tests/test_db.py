from chess_coach import db
from chess_coach.chesscom import parse_game
from tests.test_chesscom import raw_game


def test_upsert_is_idempotent_and_get_returns_pgn() -> None:
    conn = db.connect(":memory:")
    row = parse_game(raw_game("g1"), "testuser")
    assert db.upsert_games(conn, [row]) == 1
    assert db.upsert_games(conn, [row]) == 0
    assert "pgn" not in db.list_games(conn)[0]
    assert db.get_game(conn, "g1")["pgn"].endswith("1-0")
    assert db.get_game(conn, "missing") is None
