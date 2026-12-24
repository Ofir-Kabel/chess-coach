"""Application settings, loaded from environment variables.

In development the values come from the `.env` file at the project root.
This is the only module that reads environment variables.
"""

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = int(os.getenv("API_PORT", "8910"))
    api_key: str = os.getenv("API_KEY", "")
    http_timeout: float = float(os.getenv("HTTP_TIMEOUT", "30"))
    api_reload: bool = (
        os.getenv("API_RELOAD")
        or ("1" if os.getenv("APP_ENV", "development") == "development" else "0")
    ).lower() in ("1", "true")
    exit_on_close: bool = (os.getenv("EXIT_ON_CLOSE") or "").lower() in ("1", "true")
    chesscom_username: str = os.getenv("CHESSCOM_USERNAME", "")
    db_path: str = os.getenv("DB_PATH") or str(PROJECT_ROOT / "data" / "chess_coach.db")
    puzzles_path: str = os.getenv("PUZZLES_PATH") or str(PROJECT_ROOT / "data" / "puzzles.json")
    stockfish_path: str = os.getenv("STOCKFISH_PATH") or str(
        PROJECT_ROOT / "engine" / "stockfish.exe"
    )
    analysis_depth: int = int(os.getenv("ANALYSIS_DEPTH") or "14")
    analysis_max_seconds: float = float(os.getenv("ANALYSIS_MAX_SECONDS") or "1.0")
    engine_threads: int = int(os.getenv("ENGINE_THREADS") or max(1, (os.cpu_count() or 2) // 2))


settings = Settings()


def configure_logging(level: str | None = None) -> None:
    logging.basicConfig(
        level=level or settings.log_level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )
