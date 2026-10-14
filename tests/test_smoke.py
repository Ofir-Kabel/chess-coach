import chess_coach
from chess_coach.main import main


def test_version() -> None:
    assert chess_coach.__version__


def test_main_runs() -> None:
    assert main() == 0
