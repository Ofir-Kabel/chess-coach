import pytest

from chess_coach import db, profile
from chess_coach.chesscom import parse_game
from tests.test_chesscom import raw_game
from tests.test_review import scholar_positions


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://www.chess.com/openings/Queens-Pawn-Opening-Chigorin-Variation-2...Nf6",
            "Queens Pawn Opening",
        ),
        ("https://www.chess.com/openings/Sicilian-Defense-Najdorf-Variation", "Sicilian Defense"),
        ("https://www.chess.com/openings/Caro-Kann-Defense", "Caro Kann Defense"),
        ("", "Unknown"),
    ],
)
def test_opening_name(url: str, expected: str) -> None:
    assert profile.opening_name(url) == expected


def test_profile_ranks_the_mate_blunder_first() -> None:
    conn = db.connect(":memory:")
    game = parse_game(raw_game("g1", me_white=False, my_result="checkmated"), "testuser")
    db.upsert_games(conn, [game])
    db.save_analysis(conn, "g1", 10, scholar_positions(), None, now=1)

    p = profile.build(conn)

    assert p["games_analyzed"] == 1
    top = p["weaknesses"][0]
    assert top["tag"] == "allowed_mate"
    assert top["examples"][0] == {
        "uuid": "g1",
        "ply": 6,
        "san": "Nf6",
        "cls": "blunder",
        "text": top["examples"][0]["text"],
    }
    assert "checkmate" in top["examples"][0]["text"]
    assert p["per_game"]["blunder"] == 1
    assert p["openings"][0]["games"] == 1


def test_empty_profile() -> None:
    p = profile.build(db.connect(":memory:"))
    assert p["games_analyzed"] == 0
    assert p["weaknesses"] == []
    assert p["rating"] == {"time_class": None, "points": []}
