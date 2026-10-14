"""HTTP API."""

import sqlite3
import time
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .. import __version__, chesscom, db, pgn
from ..config import settings

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"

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


@app.get("/api/games/{uuid}/moves")
def game_moves(uuid: str, conn: Conn) -> dict:
    row = game(uuid, conn)
    return {"game": {k: v for k, v in row.items() if k != "pgn"}, **pgn.moves(row["pgn"])}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
