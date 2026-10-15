import httpx
import pytest
from fastapi.testclient import TestClient

from chess_coach import db
from chess_coach.api.app import app, get_conn
from chess_coach.chesscom import parse_game
from tests.test_chesscom import raw_game


@pytest.fixture
def client():
    conn = db.connect(":memory:")
    db.upsert_games(conn, [parse_game(raw_game("g1"), "testuser")])
    app.dependency_overrides[get_conn] = lambda: conn
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_game_moves(client) -> None:
    data = client.get("/api/games/g1/moves").json()
    assert data["game"]["uuid"] == "g1"
    assert "pgn" not in data["game"]
    assert data["moves"][-1]["san"] == "Qxf7#"


def test_api_responses_are_not_cached(client) -> None:
    assert client.get("/api/games").headers["cache-control"] == "no-store"


def test_front_end_files_are_revalidated(client) -> None:
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


def test_missing_game_404(client) -> None:
    assert client.get("/api/games/nope/moves").status_code == 404


def test_index_served(client) -> None:
    assert "Chess Coach" in client.get("/").text


def test_explore_legal_endpoint(client) -> None:
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    assert sorted(client.get("/api/explore/legal", params={"fen": fen}).json()["dests"]["e2"]) == [
        "e3",
        "e4",
    ]
    assert client.get("/api/explore/legal", params={"fen": "nonsense"}).status_code == 400


def test_explore_move_rejects_illegal_moves(client) -> None:
    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    response = client.post("/api/explore/move", json={"fen": fen, "uci": "e2e5"})
    assert response.status_code == 400
    assert "Illegal move e2e5" in response.json()["detail"]


def test_sync_reports_an_unknown_chesscom_user(client, monkeypatch) -> None:
    from dataclasses import replace

    from chess_coach import chesscom
    from chess_coach.api import app as app_module

    monkeypatch.setattr(
        app_module, "settings", replace(app_module.settings, chesscom_username="nobody")
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    monkeypatch.setattr(chesscom, "make_client", lambda: httpx.Client(transport=transport))

    response = client.post("/api/sync")

    assert response.status_code == 404
    assert "no user named 'nobody'" in response.json()["detail"]
