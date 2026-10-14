"""HTTP API."""

import sqlite3
import time
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

from .. import __version__, chesscom, db
from ..config import settings

app = FastAPI(title="chess-coach", version=__version__)


@lru_cache
def get_conn() -> sqlite3.Connection:
    return db.connect(settings.db_path)


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}


@app.post("/api/sync")
def sync(conn: Conn) -> dict:
    if not settings.chesscom_username:
        raise HTTPException(400, "CHESSCOM_USERNAME is not set in .env")
    with chesscom.make_client() as client:
        added = chesscom.sync_games(conn, client, settings.chesscom_username, int(time.time()))
    return {"added": added}


@app.get("/api/games")
def games(conn: Conn, limit: int = 100, offset: int = 0) -> list[dict]:
    return db.list_games(conn, limit, offset)


@app.get("/api/games/{uuid}")
def game(uuid: str, conn: Conn) -> dict:
    row = db.get_game(conn, uuid)
    if row is None:
        raise HTTPException(404, f"Game {uuid} not found")
    return row
