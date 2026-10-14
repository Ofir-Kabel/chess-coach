import httpx
import pytest

from chess_coach import chesscom, db

PGN = '[Event "Live Chess"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0'


def raw_game(uuid: str, me_white: bool = True, my_result: str = "win", rules: str = "chess"):
    me = {"username": "testuser", "rating": 600, "result": my_result}
    opp = {"username": "rival", "rating": 610, "result": "checkmated"}
    return {
        "uuid": uuid,
        "url": f"https://www.chess.com/game/live/{uuid}",
        "pgn": PGN,
        "end_time": 1000,
        "time_class": "rapid",
        "time_control": "600",
        "rated": True,
        "rules": rules,
        "white": me if me_white else opp,
        "black": opp if me_white else me,
    }


@pytest.mark.parametrize(
    ("code", "expected"),
    [("win", "win"), ("agreed", "draw"), ("stalemate", "draw"), ("resigned", "loss")],
)
def test_outcome(code: str, expected: str) -> None:
    assert chesscom.outcome(code) == expected


def test_parse_game_black_side() -> None:
    row = chesscom.parse_game(raw_game("a", me_white=False, my_result="timeout"), "testuser")
    assert row["my_color"] == "black"
    assert row["opponent"] == "rival"
    assert row["outcome"] == "loss"


def test_parse_game_skips_variants() -> None:
    assert chesscom.parse_game(raw_game("a", rules="chess960"), "testuser") is None


def test_parse_game_rejects_foreign_game() -> None:
    with pytest.raises(ValueError, match="does not include player"):
        chesscom.parse_game(raw_game("a"), "someone_else")


def test_sync_refetches_only_latest_month() -> None:
    base = "https://api.chess.com/pub/player/testuser/games"
    archives = [f"{base}/2026/09", f"{base}/2026/10"]
    pages = {archives[0]: [raw_game("old")], archives[1]: [raw_game("new")]}
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        hits.append(url)
        if url.endswith("/archives"):
            return httpx.Response(200, json={"archives": archives})
        return httpx.Response(200, json={"games": pages[url]})

    conn = db.connect(":memory:")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert chesscom.sync_games(conn, client, "testuser", now=1) == 2
        hits.clear()
        assert chesscom.sync_games(conn, client, "testuser", now=2) == 0
    assert archives[0] not in hits
    assert archives[1] in hits
    assert {g["uuid"] for g in db.list_games(conn)} == {"old", "new"}
