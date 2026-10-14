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


def test_missing_game_404(client) -> None:
    assert client.get("/api/games/nope/moves").status_code == 404


def test_index_served(client) -> None:
    assert "Chess Coach" in client.get("/").text
