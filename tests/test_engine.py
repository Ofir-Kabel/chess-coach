"""Integration tests against a real Stockfish binary; skipped when it is not installed."""

import time
from pathlib import Path

import pytest

from chess_coach import db, engine
from chess_coach.analyzer import Analyzer
from chess_coach.chesscom import parse_game
from chess_coach.config import settings
from tests.test_chesscom import raw_game

pytestmark = pytest.mark.skipif(
    not Path(settings.stockfish_path).is_file(), reason="Stockfish not installed"
)


def open_engine():
    return engine.open_engine(settings.stockfish_path, threads=1)


def test_analyse_game_returns_one_entry_per_position() -> None:
    eng = open_engine()
    try:
        positions = engine.analyse_game(eng, raw_game("x")["pgn"], depth=6, max_seconds=1.0)
    finally:
        eng.quit()
    assert len(positions) == 8
    assert positions[-1]["score"] == {"mate": 0, "winner": "white"}
    assert positions[0]["lines"][0]["pv"]


def test_analyzer_end_to_end() -> None:
    conn = db.connect(":memory:")
    db.upsert_games(conn, [parse_game(raw_game("g1"), "testuser")])
    az = Analyzer(conn, open_engine, depth=6)
    assert az.enqueue(["g1"]) == 1
    for _ in range(100):
        if az.get_status("g1")["state"] in ("done", "error"):
            break
        time.sleep(0.1)
    assert az.get_status("g1")["state"] == "done", az.get_status("g1")
    assert db.get_analysis(conn, "g1")["my_accuracy"] is not None
    assert db.list_games(conn)[0]["accuracy"] is not None


def test_missing_binary_fails_loud(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="Stockfish not found"):
        engine.open_engine(tmp_path / "nope.exe", threads=1)
